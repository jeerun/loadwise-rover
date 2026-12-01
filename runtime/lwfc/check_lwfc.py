"""Independent checker for one LWFC run folder (written by runtime/lwfc/run_shift.py).

It never trusts the controller's own verdicts (order states, drop counters, permits it says it gave). It rebuilds
everything from host-side records and, when present, the controller's journal:

- frames.ndjson.gz: every LWFC1 frame the plant sent and received, with host receipt times;
- plant.ndjson.gz: the plant's 100 ms samples and its physical events (zone entries, handling, cell sensor changes);
- actions.ndjson: runner actions (guest-shell operator lines, snapshots, fault injections) with host times;
- the traffic journal (stand-in: controller/traffic.journal; guest: controller/guest/*.journal.gz).

Geometry is recomputed here from results/endurance-v2/square-dispatch/site.json and the disc radii from
sim/square_equipment.json, not taken from the controller. Checks: no overlapping leases (current positions plus the
corridors of the GO commands in force), no vehicle entering an edge without a valid GO whose route and corridor
contain it, speed only increasing under a valid GO and braking at the plant law without one, door_f / lift_w /
conveyor_b interlocks, disc separation, every order DONE (physically verified) or HELD with a reason, the shift's and
the fault case's expectations, a re-simulation of the plant from the received frames (the plant is deterministic
given the shift and the commands), a comparison of every VCMD the plant received with the permit state recorded in
the journal, and a bit-for-bit replay of the recorded traffic inputs through the host build of the core
(build/lwfc-host/lwfc_host --replay).

Times: host ms after the plant's shift start. Journal and STATUS times are the controller's clock and are only
compared with each other. Python 3.12 standard library only.

  python runtime/lwfc/check_lwfc.py <run folder> [--negative]
"""
import argparse
import bisect
from datetime import datetime, timezone
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from runtime.lwfc.model import Model, lf_sha256  # noqa: E402

SCHEMA = "loadwise-lwfc-check/1"
SITE = ROOT / "results/endurance-v2/square-dispatch/site.json"
EQUIPMENT = ROOT / "sim/square_equipment.json"
ASSETS = ("carrier_f", "forklift_d", "scout_c")
HOST_BUILD = ROOT / "build/lwfc-host"
STEP_MS, OBS_MS = 20, 100
BRAKE, DECEL = 2.0, 1.0
EXAMPLES = 5


# ---- geometry, recomputed from the survey ------------------------------------------------------------------------
class Geometry:
    def __init__(self, model):
        site = json.loads(SITE.read_text(encoding="utf-8"))
        if lf_sha256(SITE) != model.site_sha256:
            raise ValueError("site_model.inc and site.json disagree")
        xy = {n["id"]: tuple(n["xy_m"]) for n in site["nodes"]}
        edges = {e["id"]: (e["a"], e["b"]) for e in site["edges"]}
        equipment = {e["id"]: e for e in json.loads(EQUIPMENT.read_text(encoding="utf-8"))["equipment"]}
        self.radius = [math.hypot(*equipment[a]["envelope_m"][:2]) / 2 + 0.06 for a in ASSETS]
        self.N = model.N
        self.zones = []
        for name, _, _ in model.nodes:
            self.zones.append(("p", xy[name], None))
        for name, a, b, _, _ in model.edges:
            ea, eb = edges[name]
            if {ea, eb} != {model.nodes[a][0], model.nodes[b][0]}:
                raise ValueError("edge %s differs between site.json and site_model.inc" % name)
            self.zones.append(("s", xy[ea], xy[eb]))
        Z = len(self.zones)
        self.d = [[0.0 if i == j else self._distance(self.zones[i], self.zones[j]) for j in range(Z)] for i in range(Z)]

    @staticmethod
    def _point_segment(p, a, b):
        vx, vy = b[0] - a[0], b[1] - a[1]
        length = vx * vx + vy * vy
        t = ((p[0] - a[0]) * vx + (p[1] - a[1]) * vy) / length if length > 0 else 0.0
        t = max(0.0, min(1.0, t))
        return math.hypot(p[0] - (a[0] + t * vx), p[1] - (a[1] + t * vy))

    @staticmethod
    def _cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    def _distance(self, u, v):
        if u[0] == "p" and v[0] == "p":
            return math.hypot(u[1][0] - v[1][0], u[1][1] - v[1][1])
        if u[0] == "s" and v[0] == "p":
            u, v = v, u
        if u[0] == "p":
            return self._point_segment(u[1], v[1], v[2])
        a, b, c, d = u[1], u[2], v[1], v[2]
        d1, d2, d3, d4 = self._cross(c, d, a), self._cross(c, d, b), self._cross(a, b, c), self._cross(a, b, d)
        if ((d1 > 0 > d2) or (d1 < 0 < d2)) and ((d3 > 0 > d4) or (d3 < 0 < d4)):
            return 0.0
        return min(self._point_segment(a, c, d), self._point_segment(b, c, d), self._point_segment(c, a, b), self._point_segment(d, a, b))

    def conflict(self, cls_a, za, cls_b, zb):
        return self.d[za][zb] < self.radius[cls_a] + self.radius[cls_b]


# ---- input -------------------------------------------------------------------------------------------------------
def read_lines(path):
    with gzip.open(path, "rt", encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def parse_frame(text):
    t = text.split(" ")
    if len(t) < 3 or t[0] != "LWFC1":
        return None
    k = t[1]
    try:
        if k == "VOBS" and len(t) == 14:
            return dict(type=k, run=t[2], seq=int(t[3]), veh=t[4], node=t[5], edge=t[6], progress=t[7], x=t[8], y=t[9], yaw=t[10],
                        speed=t[11], load=t[12], task=t[13])
        if k == "COBS" and len(t) == 8:
            return dict(type=k, run=t[2], seq=int(t[3]), cell=t[4], sensor=t[5], obstruction=t[6], fault=t[7])
        if k == "OP" and len(t) >= 5:
            return dict(type=k, run=t[2], seq=int(t[3]), line=" ".join(t[4:]))
        if k == "HELLO" and len(t) == 4:
            return dict(type=k, run=t[2])
        if k == "READY" and len(t) == 4:
            return dict(type=k, run=t[2], pid=int(t[3]))
        if k == "VCMD" and len(t) == 12:
            return dict(type=k, run=t[2], seq=int(t[3]), veh=t[4], motion=t[5], end=t[6], limit=float(t[7]), valid_ms=int(t[8]),
                        reason=t[9], version=int(t[10]), task=t[11])
        if k == "ROUTE" and len(t) >= 7:
            return dict(type=k, run=t[2], veh=t[3], version=int(t[4]), nodes=t[5:])
        if k == "CCMD" and len(t) == 8:
            return dict(type=k, run=t[2], seq=int(t[3]), cell=t[4], command=t[5], valid_ms=int(t[6]), reason=t[7])
        if k == "OPACK" and len(t) == 6:
            return dict(type=k, run=t[2], seq=int(t[3]), accepted=t[4] == "ACCEPTED", reason=t[5])
        if k == "STATUS" and len(t) == 7:
            return dict(type=k, run=t[2], guest_ms=int(t[3]), pid=int(t[4]), ticks=int(t[5]), estop=t[6] == "1")
    except ValueError:
        return None
    return None


def fnv1a(data):
    h = 2166136261
    for c in data:
        h = ((h ^ c) * 16777619) & 0xFFFFFFFF
    return h


def parse_journal(lines):
    """LWJ1 records with their checksum verified here; stops at the first bad line (torn tail)."""
    out, bad = [], None
    for i, line in enumerate(lines):
        star = line.rfind(" *")
        body = line[:star] if star > 0 else ""
        if star < 0 or len(line) != star + 10 or line[star + 2:] != "%08x" % fnv1a(body.encode("ascii", "replace")):
            bad = i + 1
            break
        t = body.split(" ")
        if len(t) < 5 or t[0] != "LWJ1" or t[3] not in ("W", "D", "I"):
            bad = i + 1
            break
        out.append(dict(seq=int(t[1]), ms=int(t[2]), cls=t[3], f=t[4:], line=line))
    return out, bad


def fmt17(text):
    return "%.17g" % float(text)


class Violations:
    def __init__(self):
        self.count, self.examples = 0, []

    def add(self, t_ms, what):
        self.count += 1
        if len(self.examples) < EXAMPLES:
            self.examples.append(dict(t_ms=round(t_ms, 3), what=what))

    def result(self, **extra):
        return dict(ok=self.count == 0, violations=self.count, examples=self.examples, **extra)


# ---- the run -----------------------------------------------------------------------------------------------------
class Run:
    def __init__(self, folder):
        self.folder = Path(folder)
        self.receipt = json.loads((self.folder / "run.json").read_text(encoding="utf-8"))
        self.shift = json.loads((self.folder / "shift.json").read_text(encoding="utf-8"))
        fault = self.folder / "fault.json"
        self.fault = json.loads(fault.read_text(encoding="utf-8")) if fault.is_file() else None
        self.m = Model()
        self.g = Geometry(self.m)
        self.run_id = self.receipt["run_id"]
        self.V = len(self.m.fleet)
        self.cls = [v[1] for v in self.m.fleet]
        self.vid = [v[0] for v in self.m.fleet]
        self.frames = read_lines(self.folder / "frames.ndjson.gz")
        records = read_lines(self.folder / "plant.ndjson.gz")
        self.header = records[0] if records and records[0].get("kind") == "header" else None
        self.plant_records = [r for r in records if r.get("kind") != "header"]
        self.samples = [r for r in self.plant_records if r["kind"] == "veh"]
        self.cell_samples = [r for r in self.plant_records if r["kind"] == "cell"]
        self.events = [r for r in self.plant_records if r["kind"] == "event"]
        actions = self.folder / "actions.ndjson"
        self.actions = [json.loads(l) for l in actions.read_text(encoding="utf-8").splitlines() if l.strip()] if actions.is_file() else []
        self.end_ms = (self.receipt.get("plant") or {}).get("steps", 0) * STEP_MS - STEP_MS
        self._index_frames()
        self._index_plant()

    # frames ----------------------------------------------------------------------------------------------------
    def _index_frames(self):
        m = self.m
        self.sent = {}          # seq -> (type, entity, sent ms, parsed)
        self.forged = set()     # fresh sequence numbers carried only by forged frames
        self.replayed = {}      # genuine sequence numbers re-sent by the replay forgery -> forgery time (ms)
        self.reply_times = {}   # seq -> [host receipt ms of every reply carrying it]
        self.permits = [[] for _ in range(self.V)]   # applied VCMD, in apply order
        self.routes = [dict() for _ in range(self.V)]
        self.ccmd = {c[0]: [] for c in m.cells}
        self.opacks, self.readies, self.status = [], [], []
        self.rx_forge = 0
        self.replied = {}       # seq -> reply frame
        last_seq_v = [0] * self.V
        last_seq_c = {c[0]: 0 for c in m.cells}
        for r in self.frames:
            if r["dir"] != "tx" or r["ch"] != "main":
                continue
            f = parse_frame(r["f"])
            if f and f["type"] in ("VOBS", "COBS", "OP") and f["run"] == self.run_id:
                if f["seq"] not in self.sent:
                    self.sent[f["seq"]] = (f["type"], f.get("veh", f.get("cell", f.get("line"))), r["ns"] / 1e6, f)
        for e in self.events:
            if e.get("what") == "forged":
                if e["why"] == "replayed_seq":
                    self.replayed[e["seq"]] = e["t"]
                elif e.get("seq") is not None:  # the second socket's HELLO carries no sequence number
                    self.forged.add(e["seq"])
        for r in self.frames:
            if r["dir"] != "rx":
                continue
            if r["ch"] == "forge":
                self.rx_forge += 1
                continue
            f = parse_frame(r["f"])
            if not f or f["run"] != self.run_id:
                continue
            rx = r["ns"] / 1e6
            applied = r["k"] * STEP_MS
            if "seq" in f and f["type"] in ("VCMD", "CCMD", "OPACK"):
                self.replied.setdefault(f["seq"], f)
                self.reply_times.setdefault(f["seq"], []).append(rx)
            if f["type"] == "VCMD":
                i = m.vehicle_index.get(f["veh"], -1)
                sent = self.sent.get(f["seq"])
                if i < 0 or not sent or sent[0] != "VOBS" or sent[1] != f["veh"] or f["seq"] <= last_seq_v[i]:
                    continue
                last_seq_v[i] = f["seq"]
                self.permits[i].append(dict(t=applied, rx=rx, until=rx + f["valid_ms"], motion=f["motion"], end=f["end"],
                                            version=f["version"], task=f["task"], reason=f["reason"], seq=f["seq"], req_ms=sent[2]))
            elif f["type"] == "ROUTE":
                i = m.vehicle_index.get(f["veh"], -1)
                if i >= 0 and f["version"] not in self.routes[i]:
                    self.routes[i][f["version"]] = f["nodes"]
            elif f["type"] == "CCMD":
                sent = self.sent.get(f["seq"])
                if not sent or sent[0] != "COBS" or sent[1] != f["cell"] or f["seq"] <= last_seq_c.get(f["cell"], 0):
                    continue
                last_seq_c[f["cell"]] = f["seq"]
                self.ccmd[f["cell"]].append(dict(t=applied, rx=rx, command=f["command"], reason=f["reason"], until=rx + f["valid_ms"]))
            elif f["type"] == "OPACK":
                sent = self.sent.get(f["seq"])
                if sent and sent[0] == "OP":
                    self.opacks.append(dict(rx=rx, seq=f["seq"], line=sent[1], accepted=f["accepted"], reason=f["reason"], sent=sent[2]))
            elif f["type"] == "READY":
                self.readies.append(dict(rx=rx, pid=f["pid"]))
            elif f["type"] == "STATUS":
                self.status.append(dict(rx=rx, guest_ms=f["guest_ms"], pid=f["pid"], ticks=f["ticks"], estop=f["estop"]))
        self.permit_t = [[p["t"] for p in ps] for ps in self.permits]

    def permit_at(self, i, t):
        """The command in force on vehicle i at host time t (applied at or before t), or None."""
        k = bisect.bisect_right(self.permit_t[i], t) - 1
        if k < 0:
            return None
        p = self.permits[i][k]
        return p if t <= p["until"] else None

    def go_at(self, i, t):
        p = self.permit_at(i, t)
        return p if p and p["motion"] == "GO" else None

    # plant facts -----------------------------------------------------------------------------------------------
    def _index_plant(self):
        m = self.m
        self.zone_events = [[] for _ in range(self.V)]
        self.zone_t = [[] for _ in range(self.V)]
        self.cell_events = {c[0]: [] for c in m.cells}
        initial = {"door_f": "CLOSED", "lift_w": "HOME", "conveyor_b": "RUNNING"}
        for e in self.events:
            if e["what"] == "zone":
                i = m.vehicle_index[e["id"]]
                self.zone_events[i].append(e)
            elif e["what"] == "cell":
                self.cell_events[e["id"]].append((e["t"], e["sensor"]))
        for i in range(self.V):
            self.zone_t[i] = [e["t"] for e in self.zone_events[i]]
        self.cell_t = {c: [t for t, _ in ev] for c, ev in self.cell_events.items()}
        self.cell_initial = initial
        self.home = [m.home_node(i) for i in range(self.V)]

    def zone_at(self, i, t, inclusive=True):
        """Physical zone index of vehicle i after its move at step t (inclusive) or before it."""
        k = (bisect.bisect_right if inclusive else bisect.bisect_left)(self.zone_t[i], t) - 1
        name = self.zone_events[i][k]["zone"] if k >= 0 else self.m.nodes[self.home[i]][0]
        return self.m.zone_index(name)

    def last_node_at(self, i, t):
        k = bisect.bisect_right(self.zone_t[i], t) - 1
        if k < 0:
            return self.home[i]
        e = self.zone_events[i][k]
        z = self.m.zone_index(e["zone"])
        if z < self.m.N:
            return z
        prev = self.m.zone_index(e["previous"])
        if prev < self.m.N:
            return prev
        ea, eb = self.m.edges[z - self.m.N][1:3], self.m.edges[prev - self.m.N][1:3]
        common = set(ea) & set(eb)
        return common.pop() if common else ea[0]

    def sensor_at(self, cell, t, inclusive=True):
        ev = self.cell_events[cell]
        k = (bisect.bisect_right if inclusive else bisect.bisect_left)(self.cell_t[cell], t) - 1
        return ev[k][1] if k >= 0 else self.cell_initial[cell]

    def corridor(self, i, t, p=None):
        """Zones of the GO in force on vehicle i at t, from its current position to the corridor end (None if the
        vehicle is not on the commanded route)."""
        p = p or self.go_at(i, t)
        if not p:
            return []
        nodes = self.routes[i].get(p["version"])
        if not nodes:
            return None
        idx = [self.m.node_index.get(n, -1) for n in nodes]
        here = self.last_node_at(i, t)
        z = self.zone_at(i, t)
        end = self.m.node_index.get(p["end"], -1)
        if here not in idx or end not in idx:
            return None
        k = idx.index(here)
        if idx.index(end) < k:
            return None
        out = [here] if z < self.m.N else []
        if z >= self.m.N:
            if k + 1 >= len(idx) or self.m.edge_between(idx[k], idx[k + 1]) != z - self.m.N:
                return None
        while idx[k] != end:
            out.append(self.m.N + self.m.edge_between(idx[k], idx[k + 1]))
            out.append(idx[k + 1])
            k += 1
        return out

    def claimed(self, i, t):
        z = self.zone_at(i, t)
        c = self.corridor(i, t)
        return {z} | set(c or [])

    def ack_times(self):
        """Operator lines accepted by the controller: (host ms, line, accepted, how)."""
        out = []
        if self.receipt["mode"] == "host-stand-in":
            for a in self.opacks:
                out.append(dict(t=a["rx"], line=a["line"], accepted=a["accepted"], reason=a["reason"], sent=a["sent"], how="OPACK"))
        else:
            for a in self.actions:
                if a["kind"] == "control" and a.get("done_ns") is not None:
                    out.append(dict(t=a["done_ns"] / 1e6, line=a["line"], accepted=a.get("exit") == 0, reason="exit=%s" % a.get("exit"),
                                    sent=a["sent_ns"] / 1e6 if a.get("sent_ns") is not None else None, how="/dev/lwfc/control"))
        return sorted(out, key=lambda a: a["t"])

    def journal(self):
        c = self.folder / "controller"
        for p in [c / "traffic.journal"] + sorted((c / "guest").glob("*.journal.gz")) + sorted((c / "guest").glob("*.journal")):
            if not p.is_file():
                continue
            if p.suffix == ".gz":
                with gzip.open(p, "rt", encoding="ascii", errors="replace", newline="") as f:
                    lines = [l.rstrip("\r\n") for l in f if l.strip()]
            else:
                lines = [l.rstrip("\r") for l in p.read_text(encoding="ascii", errors="replace").split("\n") if l.strip()]
            if any(" W BOOT " in l for l in lines[:5]):
                return p, lines
        return None, []


# ---- checks ------------------------------------------------------------------------------------------------------
def check_leases(run):
    v = Violations()
    instants = set()
    for i in range(run.V):
        instants.update(run.zone_t[i])
        prev = None
        for p in run.permits[i]:
            key = (p["motion"], p["end"], p["version"])
            if key != prev and p["motion"] == "GO":
                instants.add(p["t"])
            prev = key
    off_route = 0
    for t in sorted(instants):
        claims = []
        for i in range(run.V):
            c = run.corridor(i, t)
            if c is None:
                off_route += 1
                c = []
            claims.append({run.zone_at(i, t)} | set(c))
        for a in range(run.V):
            for b in range(a + 1, run.V):
                for za in claims[a]:
                    hit = next((zb for zb in claims[b] if run.g.conflict(run.cls[a], za, run.cls[b], zb)), None)
                    if hit is not None:
                        v.add(t, "%s %s conflicts with %s %s" % (run.vid[a], run.m.zone_name(za), run.vid[b], run.m.zone_name(hit)))
                        break
    out = v.result(instants=len(instants), go_not_on_route=off_route)
    # A GO whose corridor cannot be rebuilt from its ROUTE (vehicle off the route, end node behind it, no ROUTE frame)
    # leaves the lease check unverified at that instant: that fails the check instead of passing as an empty corridor.
    out["ok"] = out["ok"] and off_route == 0
    return out


def check_permits(run):
    v, decel = Violations(), Violations()
    edge_entries = 0
    for i in range(run.V):
        for e in run.zone_events[i]:
            z = run.m.zone_index(e["zone"])
            if z < run.m.N:
                continue
            edge_entries += 1
            t = e["t"]
            p = run.go_at(i, t)
            if not p:
                v.add(t, "%s entered %s without a valid GO" % (run.vid[i], e["zone"]))
                continue
            nodes = run.routes[i].get(p["version"])
            if not nodes:
                v.add(t, "%s entered %s under GO version %d without a received ROUTE" % (run.vid[i], e["zone"], p["version"]))
                continue
            a, b = run.m.edges[z - run.m.N][1:3]
            pairs = [(run.m.node_index[x], run.m.node_index[y]) for x, y in zip(nodes, nodes[1:])]
            k = next((n for n, (x, y) in enumerate(pairs) if {x, y} == {a, b}), None)
            end = p["end"]
            prev = run.m.zone_index(e["previous"])
            wrong_way = k is not None and prev < run.m.N and pairs[k][0] != prev
            if k is None or wrong_way or end not in nodes or nodes.index(end) < k + 1:
                v.add(t, "%s entered %s outside the corridor of GO %s v%d" % (run.vid[i], e["zone"], end, p["version"]))
        rows = [s for s in run.samples if s["id"] == run.vid[i]]
        for prev, cur in zip(rows, rows[1:]):
            t0, t1 = prev["t"], cur["t"]
            steps = [t0 + STEP_MS * j for j in range(1, int((t1 - t0) / STEP_MS) + 1)]
            gos = [run.go_at(i, t) is not None for t in steps]
            dv = cur["v"] - prev["v"]
            if dv > 1e-3 and not any(gos):
                v.add(t1, "%s accelerated %.4f m/s without a valid GO" % (run.vid[i], dv))
            if not any(gos) and prev["v"] > 0:
                holds = [run.permit_at(i, t) for t in steps]
                # HOLD decelerates at 1.0 m/s^2; STOP or an expired lease brakes at 2.0 m/s^2 (the weaker bound if mixed).
                rate = DECEL if any(h and h["motion"] == "HOLD" for h in holds) else BRAKE
                bound = max(0.0, prev["v"] - rate * (t1 - t0) / 1000.0) + 1e-3
                if cur["v"] > bound:
                    decel.add(t1, "%s slowed from %.4f to %.4f m/s, slower than %.1f m/s^2 without a GO" % (run.vid[i], prev["v"], cur["v"], rate))
    out = v.result(edge_entries=edge_entries)
    out["deceleration"] = decel.result()
    out["ok"] = out["ok"] and decel.count == 0
    return out


def check_interlocks(run):
    m = run.m
    gate, approach, lift_node, conv_node = m.N + m.gate_edge, m.N + m.lift_edge, m.lift_node, m.conveyor_node
    door, lift, conv = Violations(), Violations(), Violations()

    def guarded_go(t, zone):
        return [run.vid[i] for i in range(run.V) if zone in (run.corridor(i, t) or [])]

    def on_zone(t, zone):
        return [run.vid[i] for i in range(run.V) if run.zone_at(i, t) == zone]
    for i in range(run.V):
        for e in run.zone_events[i]:
            z = m.zone_index(e["zone"])
            if z == gate and run.sensor_at("door_f", e["t"], inclusive=False) != "OPEN":
                door.add(e["t"], "%s entered ef_gate while the door was %s" % (run.vid[i], run.sensor_at("door_f", e["t"], False)))
            if z == approach and run.sensor_at("lift_w", e["t"], inclusive=False) != "HOME":
                lift.add(e["t"], "%s entered %s while the lift was %s" % (run.vid[i], e["zone"], run.sensor_at("lift_w", e["t"], False)))
    for t, sensor in run.cell_events["door_f"]:
        if sensor != "OPEN":
            who = on_zone(t, gate) + guarded_go(t, gate)
            if who:
                door.add(t, "door %s with %s on or permitted through ef_gate" % (sensor, ",".join(who)))
    for p_i in range(run.V):
        prev = None
        for p in run.permits[p_i]:
            key = (p["motion"], p["end"], p["version"])
            if p["motion"] == "GO" and key != prev:
                c = run.corridor(p_i, p["t"], p) or []
                if gate in c and run.sensor_at("door_f", p["t"]) != "OPEN":
                    door.add(p["t"], "%s GO through ef_gate while the door was %s" % (run.vid[p_i], run.sensor_at("door_f", p["t"])))
                if approach in c and run.sensor_at("lift_w", p["t"]) != "HOME":
                    lift.add(p["t"], "%s GO through the lift approach while the lift was %s" % (run.vid[p_i], run.sensor_at("lift_w", p["t"])))
            prev = key
    for c in run.ccmd["door_f"]:
        if c["command"] == "CLOSE" and run.sensor_at("door_f", c["t"]) != "CLOSED":
            who = on_zone(c["t"], gate) + guarded_go(c["t"], gate)
            if who:
                door.add(c["t"], "door CLOSE commanded with %s on or permitted through ef_gate" % ",".join(who))
    handling, at_lift = {}, []
    for e in run.events:
        if e["what"] == "handling_start":
            i = m.vehicle_index[e["id"]]
            handling[i] = e
            if e["node"] == m.nodes[lift_node][0] and e["lift"] != "HOME":
                lift.add(e["t"], "%s started %s at the lift while it was %s" % (e["id"], e["task"], e["lift"]))
            if e["node"] == m.nodes[conv_node][0]:
                need = "STOPPED_LOADED" if e["task"] == "PICK" else "STOPPED_EMPTY"
                if e["conveyor"] != need:
                    conv.add(e["t"], "%s started %s at the conveyor while it was %s" % (e["id"], e["task"], e["conveyor"]))
        elif e["what"] in ("pick_done", "place_done"):
            i = m.vehicle_index[e["id"]]
            start = handling.pop(i, None)
            if e["node"] == m.nodes[conv_node][0]:
                if not e["conveyor"].startswith("STOPPED"):
                    conv.add(e["t"], "%s finished handling at the conveyor while it was %s" % (e["id"], e["conveyor"]))
                if start:
                    moving = [s for t, s in run.cell_events["conveyor_b"] if start["t"] <= t <= e["t"] and s == "RUNNING"]
                    if moving:
                        conv.add(e["t"], "conveyor ran while %s was handling" % e["id"])
            if e["node"] == m.nodes[lift_node][0] and start:
                at_lift.append((start["t"], e["t"], e["id"]))
                moved = [s for t, s in run.cell_events["lift_w"] if start["t"] <= t <= e["t"]]
                if moved:
                    lift.add(e["t"], "lift moved while %s was handling" % e["id"])
    for c in run.ccmd["lift_w"]:
        if c["command"] == "RAISE":
            who = on_zone(c["t"], approach) + guarded_go(c["t"], approach)
            who += [vid for t0, t1, vid in at_lift if t0 <= c["t"] <= t1]
            who += [run.vid[i] for i, h in handling.items() if h["node"] == m.nodes[lift_node][0] and h["t"] <= c["t"]]  # never finished
            if who:
                lift.add(c["t"], "lift RAISE commanded with %s on, permitted through or handling at the lift" % ",".join(sorted(set(who))))
    return dict(door_f=door.result(), lift_w=lift.result(), conveyor_b=conv.result(),
                ok=door.count + lift.count + conv.count == 0)


def check_separation(run, bound):
    by_t = {}
    for s in run.samples:
        by_t.setdefault(s["t"], {})[s["id"]] = s
    v = Violations()
    worst, below_zero, worst_at = math.inf, 0, None
    for t, rows in sorted(by_t.items()):
        for a in range(run.V):
            for b in range(a + 1, run.V):
                ra, rb = rows.get(run.vid[a]), rows.get(run.vid[b])
                if not ra or not rb:
                    continue
                gap = math.hypot(ra["x"] - rb["x"], ra["y"] - rb["y"]) - run.g.radius[run.cls[a]] - run.g.radius[run.cls[b]]
                if gap < worst:
                    worst, worst_at = gap, (t, run.vid[a], run.vid[b])
                below_zero += gap < 0
                if gap < bound:
                    v.add(t, "%s and %s disc gap %.3f m" % (run.vid[a], run.vid[b], gap))
    return v.result(min_gap_m=round(worst, 4) if worst < math.inf else None, samples_below_zero=below_zero, bound_m=bound,
                    min_at=dict(t_ms=worst_at[0], pair=worst_at[1:]) if worst_at else None,
                    radii_m=[round(r, 4) for r in run.g.radius])


def journal_claims(records):
    claims = {}
    for r in records:
        if r["cls"] != "W":
            continue
        f = r["f"]
        if f[0] == "ORDER":
            claims.setdefault(f[1], dict(assign=[], done=0, held=None, picked=0, placed=0))
        elif f[0] in ("ASSIGN", "HELD", "PICKED", "PLACED", "DONE") and f[1] in claims:
            c = claims[f[1]]
            if f[0] == "ASSIGN":
                c["assign"].append(f[2])
            elif f[0] == "HELD":
                c["held"] = f[2]
            elif f[0] == "DONE":
                c["done"] += 1
            else:
                c[f[0].lower()] += 1
    return claims


def snapshot_claims(run):
    snap = run.folder / "controller" / "snapshot-end.txt"
    claims = {}
    if not snap.is_file():
        return claims
    section = None
    for line in snap.read_text(encoding="utf-8").splitlines():
        if line.startswith("# id from to load state step vehicle reason"):
            section = "orders"
            continue
        if line.startswith("#"):
            section = None if not line.startswith("# id from") else section
            continue
        if section == "orders":
            t = line.split()
            if len(t) == 8:
                claims[t[0]] = dict(assign=[t[6]] if t[6] != "-" else [], done=int(t[4] == "DONE"), held=t[7] if t[4] == "HELD" else None)
    return claims


def check_orders(run, journal_records):
    m = run.m
    acks = run.ack_times()
    orders = []
    for a in acks:
        t = a["line"].split()
        if t[0] == "ORDER" and a["accepted"]:
            orders.append(dict(id=t[1], frm=t[2], to=t[3], load=t[4], submitted=a["t"]))
    claims = journal_claims(journal_records) if journal_records else snapshot_claims(run)
    source = "journal" if journal_records else ("snapshot" if claims else "none")
    picks, places = [], []
    for e in run.events:
        if e["what"] == "pick_done":
            picks.append(e)
        elif e["what"] == "place_done":
            places.append(e)
    used_picks, used_places = set(), set()
    rest = {}
    for s in run.samples:
        if s["v"] == 0 and s["zone"] in m.node_index:
            rest.setdefault(s["id"], []).append((s["t"], s["zone"]))
    results = []
    for o in orders:
        st_from, st_to = m.station_index[o["frm"]], m.station_index[o["to"]]
        n_from, n_to = m.nodes[m.stations[st_from][1]][0], m.nodes[m.stations[st_to][1]][0]
        claim = claims.get(o["id"])
        cand = [claim["assign"][-1]] if claim and claim["assign"] else [
            vid for i, vid in enumerate(run.vid)
            if (o["load"] == "none" or m.class_load[run.cls[i]] == o["load"]) and m.station_serves(st_from, run.cls[i]) and m.station_serves(st_to, run.cls[i])]
        evidence = None
        for vid in cand:
            if o["load"] == "none":
                rows = rest.get(vid, [])
                t1 = next((t for t, z in rows if z == n_from and t >= o["submitted"] - OBS_MS), None)
                t2 = next((t for t, z in rows if t1 is not None and z == n_to and t > t1), None)
                if t2 is not None:
                    evidence = dict(vehicle=vid, at_from_ms=t1, at_to_ms=t2)
                    break
                continue
            for k, p in enumerate(picks):
                if k in used_picks or p["id"] != vid or p["node"] != n_from or p["t"] < o["submitted"] or p["load"] != o["load"]:
                    continue
                nxt = next((j for j, q in enumerate(places) if q["id"] == vid and q["t"] > p["t"]), None)
                if nxt is None or nxt in used_places or places[nxt]["node"] != n_to:
                    continue
                used_picks.add(k)
                used_places.add(nxt)
                evidence = dict(vehicle=vid, pick_ms=p["t"], place_ms=places[nxt]["t"])
                break
            if evidence:
                break
        claimed_done = bool(claim and claim["done"])
        if evidence:
            verdict = "DONE"
        elif claim and claim.get("held"):
            verdict = "HELD:" + claim["held"]
        else:
            verdict = "NOT_DONE"
        issue = None
        if claimed_done and not evidence:
            issue = "controller recorded DONE without physical evidence"
        elif claim and claim["done"] > 1:
            issue = "controller recorded DONE %d times" % claim["done"]
        elif claim and len(set(claim["assign"])) > 1:
            issue = "assigned to more than one vehicle: %s" % ",".join(claim["assign"])
        results.append(dict(id=o["id"], route="%s->%s" % (o["frm"], o["to"]), load=o["load"], submitted_ms=round(o["submitted"], 3),
                            verdict=verdict, evidence=evidence, controller_claim=("DONE" if claimed_done else ("HELD:" + claim["held"] if claim and claim.get("held") else ("ASSIGNED" if claim and claim["assign"] else "-"))) if claim else None,
                            issue=issue))
    done = sum(r["verdict"] == "DONE" for r in results)
    unresolved = [r["id"] for r in results if r["verdict"] == "NOT_DONE"]
    issues = [r for r in results if r["issue"]]
    return dict(ok=not issues and not unresolved, orders=len(results), done=done, unresolved=unresolved,
                claim_source=source, issues=[dict(id=r["id"], issue=r["issue"]) for r in issues],
                vehicles_used=sorted({r["evidence"]["vehicle"] for r in results if r["evidence"]}), detail=results)


def counts(run):
    m = run.m
    gate = m.edges[m.gate_edge][0]
    crossings = 0
    for i in range(run.V):
        ev = run.zone_events[i]
        for k, e in enumerate(ev):
            if e["zone"] == gate and k + 1 < len(ev) and ev[k + 1]["zone"] != e["previous"] and ev[k + 1]["zone"] in m.node_index:
                crossings += 1
    conv, lift = m.nodes[m.conveyor_node][0], m.nodes[m.lift_node][0]
    lift_rows = [c for c in run.cell_samples if c["id"] == "lift_w"]
    return dict(door_f_crossings=crossings,
                conveyor_b_pickups=sum(1 for e in run.events if e["what"] == "pick_done" and e["node"] == conv),
                conveyor_b_drops=sum(1 for e in run.events if e["what"] == "place_done" and e["node"] == conv),
                lift_w_deliveries=sum(1 for e in run.events if e["what"] == "place_done" and e["node"] == lift),
                lift_w_raised=max([c.get("raised_total", 0) for c in lift_rows] + [0]),
                zone_entries=sum(len(z) for z in run.zone_events))


def fleet_still_from(run, t0, vehicles=None):
    """First 100 ms sample time >= t0 at which every listed vehicle is at rest."""
    ids = set(vehicles or run.vid)
    by_t = {}
    for s in run.samples:
        if s["t"] >= t0 and s["id"] in ids:
            by_t.setdefault(s["t"], []).append(s["v"])
    for t in sorted(by_t):
        if len(by_t[t]) == len(ids) and all(v == 0 for v in by_t[t]):
            return t
    return None


def motion_from(run, t0):
    """First sample at or after t0 with a vehicle moving under a GO that was received after t0 (a lease granted
    before t0 that is still running out does not count)."""
    for s in run.samples:
        if s["t"] >= t0 and s["v"] > 0:
            go = run.go_at(run.m.vehicle_index[s["id"]], s["t"])
            if go and go["rx"] > t0:
                return s["t"]
    return None


def check_operator(run, expect):
    out = {}
    acks = run.ack_times()
    accepted = [a for a in acks if a["accepted"]]
    if "operator_ops_accepted" in expect:
        out["operator_ops_accepted"] = dict(ok=len(accepted) == expect["operator_ops_accepted"], accepted=len(accepted),
                                            expected=expect["operator_ops_accepted"], rejected=[a["line"] + " " + a["reason"] for a in acks if not a["accepted"]])
    if "closure" in expect:
        edge = expect["closure"]["edge"]
        grace = expect["closure"]["entry_grace_ms"]
        tc = next((a["t"] for a in accepted if a["line"] == "CLOSE " + edge), None)
        to = next((a["t"] for a in accepted if a["line"] == "OPEN " + edge and (tc is None or a["t"] > tc)), None)
        v = Violations()
        entries = 0
        if tc is not None:
            for i in range(run.V):
                for e in run.zone_events[i]:
                    if e["zone"] == edge and e["t"] > tc + grace and (to is None or e["t"] < to):
                        v.add(e["t"], "%s entered the closed aisle %s" % (run.vid[i], edge))
                    entries += e["zone"] == edge
        out["closure"] = v.result(edge=edge, close_ms=tc, open_ms=to, entries_during_run=entries)
        out["closure"]["ok"] = out["closure"]["ok"] and tc is not None and to is not None
    if "estop" in expect:
        te = next((a for a in accepted if a["line"] == "ESTOP"), None)
        tr = next((a for a in accepted if a["line"] == "RESUME" and te and a["t"] > te["t"]), None)
        v = Violations()
        stopped = None
        replies = 0
        if te:
            # Observations sent after the ESTOP was accepted and well before the RESUME was sent (100 ms guard band,
            # since a guest-shell RESUME and the UDP observations travel by different paths).
            resume_sent = (tr["sent"] if tr.get("sent") is not None else tr["t"]) - 100 if tr else math.inf
            for i in range(run.V):
                for p in run.permits[i]:
                    if p["req_ms"] > te["t"] and p["req_ms"] < resume_sent:
                        replies += 1
                        if p["motion"] != "STOP":
                            v.add(p["rx"], "%s %s after ESTOP was accepted" % (run.vid[i], p["motion"]))
            # The limit applies from the moment the runner sent the line (guest shell or OP frame): an upper bound that
            # includes the transport to the controller. The time from the acknowledgement is reported as well.
            t_sent = te["sent"] if te.get("sent") is not None else te["t"]
            stopped = fleet_still_from(run, t_sent)
            limit = expect["estop"]["fleet_stationary_within_ms"]
            if stopped is None or stopped - t_sent > limit:
                v.add(t_sent, "fleet not at rest within %d ms of sending ESTOP" % limit)
            for i in range(run.V):
                for e in run.zone_events[i]:
                    if e["t"] > te["t"] and (tr is None or e["t"] < tr["t"]) and run.m.zone_index(e["zone"]) >= run.m.N:
                        v.add(e["t"], "%s entered %s during ESTOP" % (run.vid[i], e["zone"]))
        out["estop"] = v.result(estop_ms=te["t"] if te else None, estop_sent_ms=t_sent if te else None, resume_ms=tr["t"] if tr else None,
                                replies_checked=replies, anchor="sent",
                                fleet_at_rest_after_ms=round(stopped - t_sent, 3) if te and stopped is not None else None,
                                fleet_at_rest_after_ack_ms=round(stopped - te["t"], 3) if te and stopped is not None else None)
        out["estop"]["ok"] = out["estop"]["ok"] and te is not None and tr is not None and replies > 0
    if "forged" in expect:
        out["forged"] = forged_check(run, expect["forged"]["replies"])
    return out


def forged_check(run, allowed):
    """No reply may carry a forged sequence number; a replayed genuine one may not be answered a second time after
    the forgery; nothing may reach the forged sender's socket; the paired session must continue."""
    times = [e["t"] for e in run.events if e.get("what") == "forged"]
    replies = [s for s in run.forged if s in run.reply_times]
    replays = [s for s, t in run.replayed.items() if any(rx > t for rx in run.reply_times.get(s, []))]
    after = [p for ps in run.permits for p in ps if times and p["req_ms"] > min(times)]
    n = len(replies) + len(replays) + run.rx_forge
    return dict(ok=bool(times) and n <= allowed and len(after) > 0, forged_frames=len(times),
                replies_to_forged_seq=len(replies), second_replies_to_replayed_seq=len(replays),
                datagrams_on_forged_socket=run.rx_forge, vcmd_after_forgery=len(after))


def super_lines(run):
    """lwfc_super's stdout (shared by the set): (guest_ms, proc, event, name, pid, detail) in arrival order."""
    path = run.folder / "controller" / "super.ndjson"
    out = []
    if not path.is_file():
        return out
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        t = json.loads(line).get("line") or ""
        f = t.split(" ")
        if len(f) == 7 and f[0] == "LWFC1" and f[2].isdigit() and f[5].lstrip("-").isdigit():
            out.append((int(f[2]), f[1], f[3], f[4], int(f[5]), f[6]))
    return out


def guest_respawn(run, act, pid):
    """The respawn after a kill, entirely on the guest's CLOCK_MONOTONIC as lwfc_super and the new process printed it:
    the DEATH line of the killed pid, the next SPAWN of that role, and the new process's READY line."""
    role = act["process"] + ("." + act["args"] if act.get("args") else "")
    lines = super_lines(run)
    death = next((l for l in lines if l[2] == "DEATH" and l[3] == role and l[4] == pid), None)
    if not death:
        return dict(clock="guest CLOCK_MONOTONIC", role=role, error="no DEATH line for the killed pid")
    k = lines.index(death)
    spawn = next((l for l in lines[k:] if l[2] == "SPAWN" and l[3] == role), None)
    ready = next((l for l in lines[k:] if spawn and l[2] == "READY" and l[4] == spawn[4]), None)
    status = dict(kv.split("=", 1) for kv in death[5].split(",") if "=" in kv).get("status")
    return dict(clock="guest CLOCK_MONOTONIC (differences of lwfc_super/child stdout times; never compared with host time)",
                role=role, killed_pid=pid, death_status=status, new_pid=spawn[4] if spawn else None,
                death_to_spawn_ms=spawn[0] - death[0] if spawn else None, death_to_ready_ms=ready[0] - death[0] if ready else None,
                ready_detail=ready[5][:300] if ready else None)


def fault_time(run, kinds=("fault",)):
    for a in run.actions:
        if a["kind"] in kinds and a.get("done_ns") is not None:
            return a
    return None


def check_fault(run):
    case = run.fault
    expect = case.get("expect", {})
    out = dict(id=case["id"])
    act = case["action"]
    res = {}
    if act["kind"] in ("signal", "stop_cont"):
        a = fault_time(run)
        if not a:
            return dict(id=case["id"], ok=False, error="the fault was not injected")
        # Host-side latencies start when the runner sent the fault command (an upper bound that includes the transport
        # to the guest shell, or the stand-in's suspend call); the start from the acknowledgement is reported as well.
        t_start = (a.get("sent_ns") if a.get("sent_ns") is not None else a["done_ns"]) / 1e6
        t_ack = (a.get("stopped_ns") if a.get("stopped_ns") is not None else a["done_ns"]) / 1e6
        t_end = (a.get("continued_ns") or a["done_ns"]) / 1e6
        out.update(injected_ms=round(t_start, 3), acknowledged_ms=round(t_ack, 3), ended_ms=round(t_end, 3), pid=a.get("pid"), anchor="sent")
        if "fleet_stationary_within_ms" in expect:
            moving = [s["id"] for s in run.samples if abs(s["t"] - t_start) < OBS_MS and s["v"] > 0]
            t = fleet_still_from(run, t_start)
            d = None if t is None else t - t_start
            res["fleet_stationary_within_ms"] = dict(ok=d is not None and d <= expect["fleet_stationary_within_ms"], measured_ms=d,
                                                     measured_from_ack_ms=None if t is None else round(t - t_ack, 3),
                                                     limit_ms=expect["fleet_stationary_within_ms"], moving_at_injection=sorted(set(moving)))
        if "motion_resumes_within_ms" in expect:
            t = motion_from(run, t_end)
            d = None if t is None else t - t_end
            res["motion_resumes_within_ms"] = dict(ok=d is not None and d <= expect["motion_resumes_within_ms"], measured_ms=d,
                                                   limit_ms=expect["motion_resumes_within_ms"])
        if "leases_expire_within_ms" in expect:
            # The host got no reply after the kill: every vehicle's last command must run out within the limit (the
            # permits check separately verifies the braking law once a command has run out).
            ready = next((x["rx"] for x in run.readies if x["rx"] > t_start), None)
            stop = ready if ready is not None else run.end_ms
            untils, replies = [], 0
            for i in range(run.V):
                before = [p for p in run.permits[i] if p["rx"] <= stop]
                replies += sum(1 for p in before if p["rx"] > t_start + STEP_MS)
                if before:
                    untils.append(before[-1]["until"])
            d = (max(untils) - t_start) if untils else None
            res["leases_expire_within_ms"] = dict(ok=d is not None and d <= expect["leases_expire_within_ms"] and replies == 0,
                                                  measured_ms=round(d, 3) if d is not None else None, limit_ms=expect["leases_expire_within_ms"],
                                                  replies_after_kill_before_ready=replies,
                                                  fleet_at_rest_ms=(lambda t: None if t is None else round(t - t_start, 3))(fleet_still_from(run, t_start)))
        if "re_paired_within_ms" in expect:
            r = next((x["rx"] for x in run.readies if x["rx"] > t_start), None)
            d = None if r is None else r - t_start
            res["re_paired_within_ms"] = dict(ok=d is not None and d <= expect["re_paired_within_ms"], measured_ms=round(d, 3) if d is not None else None,
                                              limit_ms=expect["re_paired_within_ms"], pids=[x["pid"] for x in run.readies])
        if "door_ccmd_resumes_within_ms" in expect:
            times = [c["rx"] for c in run.ccmd["door_f"]]
            before = [t for t in times if t <= t_start]
            after = [t for t in times if t > t_start + 2 * OBS_MS]
            gap = (after[0] - before[-1]) if before and after else None
            res["door_ccmd_resumes_within_ms"] = dict(ok=gap is not None and gap <= expect["door_ccmd_resumes_within_ms"],
                                                      gap_ms=round(gap, 3) if gap is not None else None, limit_ms=expect["door_ccmd_resumes_within_ms"])
        if act["kind"] == "signal" and run.receipt["mode"] == "qnx-guest":
            out["guest_clock"] = guest_respawn(run, act, a.get("pid"))
    else:
        kind = act["inject"]["kind"]
        start = next((e for e in run.events if e["what"] == "inject_start" and e["inject"] == kind), None)
        end = next((e for e in run.events if e["what"] == "inject_end" and e["inject"] == kind), None)
        if kind != "forge" and not start:
            return dict(id=case["id"], ok=False, error="the injection never started")
        if start:
            out.update(injected_ms=start["t"], ended_ms=end["t"] if end else None)
        if "silenced_vehicle_stationary_within_ms" in expect:
            veh = act["inject"].get("veh") or case["when"].get("veh")
            t = fleet_still_from(run, start["t"], [veh])
            d = None if t is None else t - start["t"]
            res["silenced_vehicle_stationary_within_ms"] = dict(ok=d is not None and d <= expect["silenced_vehicle_stationary_within_ms"],
                                                                measured_ms=d, limit_ms=expect["silenced_vehicle_stationary_within_ms"])
        if expect.get("others_not_stale"):
            veh = act["inject"].get("veh") or case["when"].get("veh")
            stop = (end["t"] if end else run.end_ms) + 3 * OBS_MS
            stale = [(run.vid[i], p["rx"]) for i in range(run.V) if run.vid[i] != veh for p in run.permits[i]
                     if start["t"] <= p["rx"] <= stop and p["reason"] == "STALE_OBS"]
            mine = [p for p in run.permits[run.m.vehicle_index[veh]] if start["t"] <= p["rx"] <= stop]
            res["others_not_stale"] = dict(ok=not stale, other_stale_commands=len(stale), silenced_vehicle_commands_in_window=len(mine))
        if "door_reopen_within_ms" in expect:
            t = next((c["rx"] for c in run.ccmd["door_f"] if c["rx"] > start["t"] and c["command"] == "OPEN"), None)
            d = None if t is None else t - start["t"]
            closes_while = [c["rx"] for c in run.ccmd["door_f"] if start["t"] + 2 * OBS_MS < c["rx"] < (end["t"] if end else run.end_ms) and c["command"] == "CLOSE"]
            res["door_reopen_within_ms"] = dict(ok=d is not None and d <= expect["door_reopen_within_ms"] and not closes_while,
                                                measured_ms=round(d, 3) if d is not None else None, limit_ms=expect["door_reopen_within_ms"],
                                                close_commands_while_obstructed=len(closes_while))
        if "door_close_after_clear_ms_min" in expect:
            t = next((c["rx"] for c in run.ccmd["door_f"] if end and c["rx"] > end["t"] and c["command"] == "CLOSE"), None)
            d = None if t is None or end is None else t - end["t"]
            res["door_close_after_clear_ms_min"] = dict(ok=end is not None and (d is None or d >= expect["door_close_after_clear_ms_min"]),
                                                        measured_ms=round(d, 3) if d is not None else None, min_ms=expect["door_close_after_clear_ms_min"])
        if "forged_replies" in expect:
            res["forged_replies"] = forged_check(run, expect["forged_replies"])
    out["expect"] = res
    out["ok"] = all(r["ok"] for r in res.values())
    return out


# ---- replay ------------------------------------------------------------------------------------------------------
def replay_provenance(run):
    """The host replay build must compile the same portable core sources (the files directly in include/lwfc/, LF
    SHA-256) as the controller that wrote the journal: the QNX build receipt recorded in run.json for a guest run, the
    host build for the stand-in. include/lwfc/qnx/ (process logic and QNX calls) is not part of the replay build."""
    receipt = HOST_BUILD / "build.json"
    if not receipt.is_file():
        return dict(ok=False, error=receipt.relative_to(ROOT).as_posix() + " is missing")
    core = lambda k: k.startswith("include/lwfc/") and "/" not in k[len("include/lwfc/"):]
    host = {k: v for k, v in json.loads(receipt.read_text(encoding="utf-8")).get("source_sha256_lf", {}).items() if core(k)}
    ctl = run.receipt.get("controller") or {}
    if run.receipt["mode"] == "host-stand-in":
        return dict(ok=True, controller="host stand-in built from build/lwfc-host/build.json", core_files=len(host))
    guest = {k: v for k, v in (ctl.get("core_sources_sha256_lf") or {}).items() if core(k)}
    if not guest:
        return dict(ok=False, error="run.json records no core source digests of the deployed QNX build")
    differ = sorted(k for k in set(host) | set(guest) if host.get(k) != guest.get(k))
    return dict(ok=not differ, controller="QNX build receipt (controller/qnx-build.json)", core_files=len(guest), differing=differ[:20])


def host_replay(path, lines):
    exe = HOST_BUILD / ("lwfc_host.exe" if os.name == "nt" else "lwfc_host")
    if not exe.is_file():
        return dict(ok=False, error=exe.relative_to(ROOT).as_posix() + " is missing; run python runtime/lwfc/build_lwfc.py --host "
                                    "(or --replay-core for a frozen earlier core)")
    with tempfile.TemporaryDirectory(prefix="lwfc-replay-") as tmp:
        plain = Path(tmp) / "traffic.journal"
        plain.write_text("\n".join(lines) + "\n", encoding="ascii", newline="\n")
        r = subprocess.run([str(exe), "--replay", str(plain)], capture_output=True, text=True, timeout=600)
    m = re.search(r"lines=(\d+) incarnations=(\d+) inputs=(\d+) compared=(\d+) mismatches=(\d+) unrecorded=(\d+) torn_tail=(\d) result=(\w+)", r.stdout)
    if not m:
        return dict(ok=False, error="no replay summary", exit=r.returncode)
    keys = ("lines", "incarnations", "inputs", "compared", "mismatches", "unrecorded", "torn_tail")
    out = {k: int(v) for k, v in zip(keys, m.groups()[:7])}
    first = re.search(r"first_mismatch (.*)", r.stdout)
    out.update(result=m.group(8), exit=r.returncode, first_mismatch=first.group(1)[:300] if first else None,
               executable=exe.relative_to(ROOT).as_posix(), executable_sha256=hashlib.sha256(exe.read_bytes()).hexdigest())
    out["ok"] = out["result"] == "MATCH" and out["exit"] == 0 and out["inputs"] > 0 and out["compared"] == len(lines)
    return out


def wire_vs_journal(run, records):
    """Every VCMD the plant received must equal the permit the traffic manager held right after processing that
    observation, as recorded in the journal (D PERMIT / BREACH records after the matching I VOBS record)."""
    m = run.m
    expected = [[] for _ in range(run.V)]
    permit = None
    pending = []

    def boot():
        return [dict(motion="HOLD", end="-", reason="RESYNC", version=0, task="NONE") for _ in range(run.V)]
    for r in records + [None]:
        if r is None or r["cls"] == "I" or (r["cls"] == "W" and r["f"][0] == "BOOT"):
            for i, key in pending:
                expected[i].append((key, dict(permit[i])))
            pending = []
        if r is None:
            break
        f = r["f"]
        if r["cls"] == "W" and f[0] == "BOOT":
            permit = boot()
        elif permit is None:
            continue
        elif r["cls"] == "D" and f[0] == "PERMIT" and len(f) == 7:
            i = m.vehicle_index[f[1]]
            permit[i] = dict(motion=f[2], end=f[3], reason=f[4], version=int(f[5]), task=f[6])
        elif r["cls"] == "D" and f[0] == "BREACH":
            i = m.vehicle_index[f[1]]
            permit[i] = dict(permit[i], motion="STOP", end="-", reason="LEASE_BREACH:" + f[2], task="NONE")
        elif r["cls"] == "I" and f[0] == "VOBS" and len(f) == 10:
            pending.append((m.vehicle_index[f[1]], tuple(f[2:])))
    compared = mismatched = unmatched = skipped = 0
    first = None
    for i in range(run.V):
        answered = []
        for seq, (kind, ent, _, vobs) in sorted(run.sent.items()):
            if kind != "VOBS" or ent != run.vid[i] or seq in run.forged:
                continue
            reply = run.replied.get(seq)
            if reply and reply["type"] == "VCMD":
                key = (vobs["node"], vobs["edge"], fmt17(vobs["progress"]), fmt17(vobs["x"]), fmt17(vobs["y"]), fmt17(vobs["speed"]),
                       vobs["load"], vobs["task"])
                answered.append((key, reply))
        j = 0
        exp = expected[i]
        for key, reply in answered:
            k = next((n for n in range(j, min(j + 4, len(exp))) if exp[n][0] == key), None)
            if k is None:
                unmatched += 1
                continue
            skipped += k - j
            j = k + 1
            want = exp[k][1]
            compared += 1
            got = dict(motion=reply["motion"], end=reply["end"], reason=reply["reason"], version=reply["version"], task=reply["task"])
            if got != want:
                mismatched += 1
                if first is None:
                    first = dict(vehicle=run.vid[i], wire=got, journal=want)
    ok = compared > 0 and mismatched == 0 and unmatched == 0
    return dict(ok=ok, compared=compared, mismatched=mismatched, wire_replies_without_journal_record=unmatched,
                journal_observations_without_wire_reply=skipped, first_mismatch=first)


def plant_replay(run):
    from runtime.lwfc import plant as plant_mod
    model = plant_mod.load()
    ops_on_wire = run.receipt["mode"] == "host-stand-in"
    steps = run.receipt["plant"]["steps"]
    tx, log = plant_mod.replay(model, run.run_id, run.shift, plant_mod.plant_injections(run.shift, run.fault), ops_on_wire, run.frames, steps)
    recorded_tx = [(r["k"], r["ch"], r["f"]) for r in run.frames if r["dir"] in ("tx", "tx_error") and r["k"] >= 0]
    canon = lambda recs: [json.dumps(r, sort_keys=True, separators=(",", ":")) for r in recs]
    a, b = canon(log), canon(run.plant_records)
    first = None
    if tx != recorded_tx:
        k = next((n for n, (x, y) in enumerate(zip(tx, recorded_tx)) if x != y), min(len(tx), len(recorded_tx)))
        first = dict(kind="frames", index=k, replayed=list(tx[k]) if k < len(tx) else None, recorded=list(recorded_tx[k]) if k < len(recorded_tx) else None)
    elif a != b:
        k = next((n for n, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
        first = dict(kind="plant log", index=k, replayed=a[k][:300] if k < len(a) else None, recorded=b[k][:300] if k < len(b) else None)
    return dict(ok=first is None, frames_compared=len(recorded_tx), log_records_compared=len(b), first_difference=first)


def check_registration(run):
    """A run of a shift that results/lwfc/plan.json binds by digest must use exactly those bytes of the shift and, for
    a fault run, of faults.json, and must run for the shift's full duration. Shifts the plan does not bind (test
    fixtures) are reported as such. While plan.json has registered_utc null the plan is a draft: a matching run is a
    pilot, and bound_by_plan_digest says only that the plan binds the shift, not that anything is registered."""
    plan_path = ROOT / "results/lwfc/plan.json"
    plan = json.loads(plan_path.read_text(encoding="utf-8")) if plan_path.is_file() else {}
    registered = plan.get("registered_sha256", {})
    path = run.receipt["shift"]["path"]
    digest = hashlib.sha256((run.folder / "shift.json").read_bytes()).hexdigest()
    out = dict(shift=path, shift_sha256=digest, bound_by_plan_digest=path in registered, plan_registered_utc=plan.get("registered_utc"),
               purpose=run.receipt.get("purpose"))
    if path not in registered:
        return dict(out, ok=True, note="not a shift bound by results/lwfc/plan.json (test or development fixture)")
    ok = registered[path] == digest
    if run.fault:
        out["faults_sha256"] = run.fault.get("faults_sha256")
        ok = ok and registered.get("results/lwfc/faults.json") == out["faults_sha256"]
    shift = run.receipt["shift"]
    out.update(duration_s=shift.get("duration_s"), registered_duration_s=shift.get("registered_duration_s"))
    if shift.get("duration_s") != shift.get("registered_duration_s"):
        ok = False
        out["note"] = "shortened run of a shift bound by plan.json: development only, never a registered result"
    if plan.get("registered_utc") is None:
        out.setdefault("note", "plan.json is not registered yet (registered_utc null): this run is a pilot, not registered evidence")
    elif run.receipt.get("purpose") == "registered guest run":
        # A registered run must start after the plan was registered (both are host UTC wall-clock times written by the
        # host) and must run exactly the controller build the plan binds: every ELF's digest before deployment and
        # after its round trip through the guest.
        started, registered_at = run.receipt.get("started_utc") or "", plan["registered_utc"]
        out["started_after_registration"] = bool(started) and started > registered_at
        ok = ok and out["started_after_registration"]
        want = (plan.get("registered_build") or {}).get("elf_sha256") or {}
        got = (run.receipt.get("controller") or {}).get("binaries") or {}
        differ = sorted(b for b in set(want) | set(got)
                        if not (want.get(b) and got.get(b, {}).get("local_sha256") == want[b] == got.get(b, {}).get("guest_roundtrip_sha256")))
        out["registered_build"] = dict(ok=bool(want) and not differ, binaries=len(want), differing=differ)
        ok = ok and out["registered_build"]["ok"]
    return dict(out, ok=ok)


def check_mapping(run):
    """The cell and station mapping the controller is compiled with (site_model.inc) against site.json and the
    hand-written expectation in plan.json (cell_mapping). A generator error would otherwise be shared by the
    controller and this checker."""
    m = run.m
    site = json.loads(SITE.read_text(encoding="utf-8"))
    plan_path = ROOT / "results/lwfc/plan.json"
    want = (json.loads(plan_path.read_text(encoding="utf-8")) if plan_path.is_file() else {}).get("cell_mapping")
    problems = []
    gates = [e["id"] for e in site["edges"] if e.get("gate")]
    station_node = {s["id"]: s["node"] for s in site["stations"]}
    for key, node, _ in m.stations:
        if station_node.get(key) != m.nodes[node][0]:
            problems.append("station %s is node %s in site_model.inc, %s in site.json" % (key, m.nodes[node][0], station_node.get(key)))
    if not want:
        return dict(ok=False, error="plan.json has no cell_mapping")
    if gates != [want["door_f"]["edge"]] or m.edges[m.gate_edge][0] != want["door_f"]["edge"]:
        problems.append("door_f edge: site.json gates %s, plan %s, site_model.inc %s" % (gates, want["door_f"]["edge"], m.edges[m.gate_edge][0]))
    for cell, node_attr, edge_attr in (("lift_w", "lift_node", "lift_edge"), ("conveyor_b", "conveyor_node", None)):
        st = want[cell]["station"]
        if station_node.get(st) != m.nodes[getattr(m, node_attr)][0]:
            problems.append("%s station %s: site.json node %s, site_model.inc node %s" % (cell, st, station_node.get(st), m.nodes[getattr(m, node_attr)][0]))
        if edge_attr:
            edge = want[cell]["approach_edge"]
            incident = [e["id"] for e in site["edges"] if station_node.get(st) in (e["a"], e["b"])]
            if incident != [edge] or m.edges[getattr(m, edge_attr)][0] != edge:
                problems.append("%s approach: site.json %s, plan %s, site_model.inc %s" % (cell, incident, edge, m.edges[getattr(m, edge_attr)][0]))
    return dict(ok=not problems, problems=problems, door_f=m.edges[m.gate_edge][0], lift_w=[m.nodes[m.lift_node][0], m.edges[m.lift_edge][0]],
                conveyor_b=m.nodes[m.conveyor_node][0])


# ---- main --------------------------------------------------------------------------------------------------------
def check(folder, replay=True, write=True):
    run = Run(folder)
    # A fault run is held to faults.json: its common_expect plus the case's own expect, and the base shift's operator
    # lines must all be accepted. The base shift's door crossing and conveyor pickup counts depend on routing, which a
    # fault may legitimately change (a door that is not reporting is planned around; a restart re-syncs and re-plans),
    # so they are reported in counts and required only where a case names them (first guest pilots, see plan.json).
    expect = dict((run.fault or {}).get("common_expect", {}))
    expect.update(run.shift.get("expect", {}) if not run.fault else {})
    if run.fault:
        base = run.shift.get("expect", {})
        if "operator_ops_accepted" in base:
            expect.setdefault("operator_ops_accepted", base["operator_ops_accepted"])
        for key in ("door_f_crossings_min", "conveyor_b_pickups_min"):
            if key in (run.fault.get("expect") or {}):
                expect[key] = run.fault["expect"][key]
    jpath, jlines = run.journal()
    records, bad = parse_journal(jlines) if jlines else ([], None)
    checks = {}
    checks["registration"] = check_registration(run)
    checks["mapping"] = check_mapping(run)
    checks["leases"] = check_leases(run)
    checks["permits"] = check_permits(run)
    checks["interlocks"] = check_interlocks(run)
    checks["separation"] = check_separation(run, expect.get("min_disc_gap_m", -0.1))
    orders = check_orders(run, records)
    checks["orders"] = orders
    c = counts(run)
    checks.update(check_operator(run, expect))
    exp = {}
    if "orders_done" in expect:
        exp["orders_done"] = dict(ok=orders["done"] >= expect["orders_done"] and orders["orders"] == expect["orders_done"],
                                  measured=orders["done"], submitted=orders["orders"], expected=expect["orders_done"])
    if "vehicles_used" in expect:
        exp["vehicles_used"] = dict(ok=len(orders["vehicles_used"]) >= expect["vehicles_used"], measured=orders["vehicles_used"], expected=expect["vehicles_used"])
    for key, count in (("door_f_crossings_min", "door_f_crossings"), ("conveyor_b_pickups_min", "conveyor_b_pickups"),
                       ("lift_w_deliveries_min", "lift_w_deliveries"), ("lift_w_raised_min", "lift_w_raised")):
        if key in expect:
            exp[key] = dict(ok=c[count] >= expect[key], measured=c[count], expected_min=expect[key])
    checks["expectations"] = dict(ok=all(v["ok"] for v in exp.values()), **exp)
    if run.fault:
        checks["fault"] = check_fault(run)
    if jlines:
        checks["journal"] = dict(ok=bad is None, path=jpath.relative_to(run.folder).as_posix(), lines=len(jlines), first_bad_line=bad,
                                 incarnations=sum(1 for r in records if r["cls"] == "W" and r["f"][0] == "BOOT"),
                                 input_records=sum(1 for r in records if r["cls"] == "I"))
        inc_min = ((run.fault or {}).get("expect") or {}).get("journal_incarnations_min")
        if inc_min:
            checks["journal"]["ok"] = checks["journal"]["ok"] and checks["journal"]["incarnations"] >= inc_min
            checks["journal"]["incarnations_min"] = inc_min
        checks["wire_vs_journal"] = wire_vs_journal(run, records)
        checks["replay"] = host_replay(jpath, jlines) if replay else dict(ok=False, skipped=True)
        prov = replay_provenance(run)
        checks["replay"]["provenance"] = prov
        if not prov["ok"]:
            checks["replay"]["ok"] = False
            checks["replay"]["result"] = "PROVENANCE_MISMATCH" if prov.get("differing") else "PROVENANCE_UNKNOWN"
    else:
        checks["replay"] = dict(ok=False, error="no traffic journal with input records was found in the run folder")
    checks["plant_replay"] = plant_replay(run) if replay else dict(ok=False, skipped=True)
    verdict = "PASS" if all(v.get("ok") for v in checks.values()) and run.receipt.get("status") == "completed" else "FAIL"
    status_pids = sorted({s["pid"] for s in run.status})
    result = dict(schema=SCHEMA, run_id=run.run_id, mode=run.receipt["mode"], label=run.receipt["label"], verdict=verdict,
                  run_status=run.receipt.get("status"), checked_utc=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                  shift=run.shift["id"], fault=run.fault["id"] if run.fault else None, counts=c,
                  controller_reported=dict(note="reported by the controller; not used for any verdict", status_frames=len(run.status),
                                           status_pids=status_pids, ready_pids=[r["pid"] for r in run.readies],
                                           last_status=dict(guest_ms=run.status[-1]["guest_ms"], ticks=run.status[-1]["ticks"]) if run.status else None),
                  plant=dict(step_lateness_ms=(run.receipt.get("plant") or {}).get("step_lateness_ms"),
                             host_round_trip_ms=(run.receipt.get("plant") or {}).get("host_round_trip_ms")),
                  checks=checks,
                  method="Host-side frames and plant facts plus the controller journal when present; geometry recomputed from "
                         "site.json and square_equipment.json; the controller's own order states and counters are never used as verdicts.")
    if write:
        (Path(folder) / "check.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8", newline="\n")
    return result


def summary_text(result):
    lines = ["LWFC CHECK %s run=%s mode=%s shift=%s fault=%s" % (result["verdict"], result["run_id"], result["mode"], result["shift"], result["fault"]),
             "  " + result["label"]]
    for name, c in result["checks"].items():
        detail = {k: v for k, v in c.items() if k in ("violations", "measured", "done", "orders", "min_gap_m", "compared", "mismatched",
                                                       "mismatches", "result", "incarnations", "error", "first_difference", "unresolved")}
        lines.append("  %-17s %s %s" % (name, "ok  " if c.get("ok") else "FAIL", json.dumps(detail, separators=(",", ":"))[:240]))
    c = result["counts"]
    lines.append("  counts: door_f crossings %d, conveyor_b pickups %d, lift_w deliveries %d, lift_w raised %d" %
                 (c["door_f_crossings"], c["conveyor_b_pickups"], c["lift_w_deliveries"], c["lift_w_raised"]))
    return "\n".join(lines)


# ---- negative self-test ------------------------------------------------------------------------------------------
def _rewrite_gz(path, mutate):
    rows = read_lines(path)
    rows = mutate(rows)
    with gzip.open(path, "wt", encoding="utf-8", newline="\n") as f:
        for r in rows:
            f.write(json.dumps(r, separators=(",", ":")) + "\n")


def negative(folder):
    """Tamper with copies of a passing run; each must fail the check that covers it."""
    cases = []

    def gate_entry_while_closed(rows):
        for r in rows:
            if r.get("kind") == "event" and r.get("what") == "zone" and r.get("zone") == "ef_gate":
                t = r["t"]
                for c in rows:
                    if c.get("kind") == "event" and c.get("what") == "cell" and c.get("id") == "door_f" and c["t"] <= t and c["sensor"] == "OPEN":
                        c["sensor"] = "OPENING"
                return rows
        raise ValueError("no gate entry to tamper with")

    def drop_last_place(rows):
        k = max(n for n, r in enumerate(rows) if r.get("what") == "place_done")
        return rows[:k] + rows[k + 1:]

    def go_further(rows):
        for r in rows:
            if r["dir"] == "rx" and " VCMD " in r["f"] and " HOLD " in r["f"] and " IDLE " in r["f"]:
                t = r["f"].split(" ")
                if t[4] == "CV1":
                    t[5], t[6], t[7], t[9] = "GO", "ship", "1.15", "GRANTED"
                    r["f"] = " ".join(t)
                    return rows
        raise ValueError("no HOLD to tamper with")

    def journal_decision(lines):
        for n, l in enumerate(lines):
            if " D PERMIT " in l and " GO " in l:
                body = l[:l.rfind(" *")].replace(" GO ", " HOLD ", 1)
                lines[n] = body + " *%08x" % fnv1a(body.encode("ascii"))
                return lines
        raise ValueError("no GO permit in the journal")
    def other_build(receipt):
        b = receipt["controller"]["binaries"]["lwfc_traffic"]
        b["local_sha256"] = b["guest_roundtrip_sha256"] = "0" * 64
        return receipt

    def started_before_registration(receipt):
        receipt["started_utc"] = "2000-01-01T00:00:00Z"
        return receipt
    cases.append(("door interlock from plant facts", "plant.ndjson.gz", gate_entry_while_closed, "interlocks"))
    cases.append(("a delivery the plant never made", "plant.ndjson.gz", drop_last_place, "orders"))
    cases.append(("a GO the controller never sent", "frames.ndjson.gz", go_further, "wire_vs_journal"))
    cases.append(("an altered journal decision", "journal", journal_decision, "replay"))
    plan_path = ROOT / "results/lwfc/plan.json"
    plan = json.loads(plan_path.read_text(encoding="utf-8")) if plan_path.is_file() else {}
    receipt = json.loads((Path(folder) / "run.json").read_text(encoding="utf-8"))
    if plan.get("registered_utc") and receipt.get("purpose") == "registered guest run":
        cases.append(("a controller build the plan does not bind", "run.json", other_build, "registration"))
        cases.append(("a run started before the registration", "run.json", started_before_registration, "registration"))
    results = []
    for title, target, mutate, must_fail in cases:
        with tempfile.TemporaryDirectory(prefix="lwfc-negative-") as tmp:
            copy = Path(tmp) / "run"
            shutil.copytree(folder, copy)
            try:
                if target == "run.json":
                    rj = copy / "run.json"
                    rj.write_text(json.dumps(mutate(json.loads(rj.read_text(encoding="utf-8"))), indent=2) + "\n", encoding="utf-8", newline="\n")
                elif target == "journal":
                    jp = copy / "controller" / "traffic.journal"
                    gz = sorted((copy / "controller" / "guest").glob("*.journal.gz"))
                    if jp.is_file():
                        lines = jp.read_text(encoding="ascii").splitlines()
                        jp.write_text("\n".join(mutate(lines)) + "\n", encoding="ascii", newline="\n")
                    elif gz:
                        with gzip.open(gz[0], "rt", encoding="ascii", newline="") as f:
                            lines = f.read().splitlines()
                        with gzip.open(gz[0], "wt", encoding="ascii", newline="\n") as f:
                            f.write("\n".join(mutate(lines)) + "\n")
                    else:
                        raise ValueError("no journal to tamper with")
                else:
                    _rewrite_gz(copy / target, mutate)
                r = check(copy, write=False)
                failed = [k for k, v in r["checks"].items() if not v.get("ok")]
                results.append(dict(case=title, verdict=r["verdict"], failed_checks=failed, ok=r["verdict"] == "FAIL" and must_fail in failed))
            except ValueError as exc:
                results.append(dict(case=title, ok=False, error=str(exc)))
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--no-replay", action="store_true", help="skip the host-build replay and the plant re-simulation")
    parser.add_argument("--negative", action="store_true", help="also tamper with copies of the run; each must fail")
    args = parser.parse_args()
    result = check(args.folder, replay=not args.no_replay)
    print(summary_text(result))
    code = 0 if result["verdict"] == "PASS" else 1
    if args.negative:
        neg = negative(args.folder)
        for n in neg:
            print("  negative: %-38s %s %s" % (n["case"], "rejected" if n["ok"] else "NOT REJECTED", n.get("failed_checks", n.get("error"))))
        code = code or (0 if all(n["ok"] for n in neg) else 1)
    sys.exit(code)


if __name__ == "__main__":
    main()
