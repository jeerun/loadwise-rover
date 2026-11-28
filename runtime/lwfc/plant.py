"""LWFC host plant: a real-time kinematic model of the Transfer Court fleet and cells that moves only under leases.

This is a HOST KINEMATIC MODEL, not physics. It never decides a route, a permit or a cell command: it reports what it
observes (VOBS, COBS) to the factory controller over LWFC1/UDP and actuates what the controller grants (VCMD, ROUTE,
CCMD), each command only until its host receipt time plus its valid_ms on the host monotonic clock.

Rules (spec "Host plant", and the plant contract in runtime/lwfc/README.md, the same rules as tests/lwfc/plant_sim.hpp):
- 20 ms step; observations of every vehicle and every cell every 100 ms.
- Vehicles follow the ROUTE polyline of the permitted route version on site.json coordinates. GO: accelerate at
  0.5 m/s^2 up to the speed limit and never pass the corridor end node; HOLD: decelerate at 1.0 m/s^2; STOP or no
  valid VCMD: brake at 2.0 m/s^2. Without a valid GO a vehicle coasts to rest on its current edge and never enters the
  next node. A stationary vehicle within 0.05 m of a node stands at that node.
- Handling only while a valid VCMD carries PICK or PLACE (paused otherwise); durations from the browser dispatcher's
  cargoWork (forklift pick 4.0 s place 3.6 s, carrier pick 3.2 s place 4.4 s; the scout carries no load).
- Door travel 3.0 s (it does not close while obstructed), lift travel 4.0 s, conveyor stop 1.5 s; a case arrives on
  the conveyor per the shift's schedule while the belt runs. An expired CCMD holds the actuator.

Plant.step() is a pure function of the shift, the plant-side injections and the received frames with their host
receipt times, so a recorded run can be re-simulated and compared (check_lwfc.py does). The real-time loop (Loop)
only supplies receipt times and sends what step() returns. Times: step k is host time k * 20 ms after the plant
start; receipt times are host monotonic ns after the same start. Controller clocks (STATUS guest_ms) are recorded
as received and never compared with host time. Python 3.12 standard library only.
"""
import argparse
import gzip
import json
import math
from pathlib import Path
import queue
import re
import socket
import sys
import threading
import time

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from runtime.lwfc.model import CONVEYOR, DOOR, LIFT, load, num  # noqa: E402

SCHEMA = "loadwise-lwfc-plant/1"
LABEL = "host kinematic plant (real time on the host monotonic clock; not physics, not QNX)"
STEP_MS = 20
OBS_EVERY = 5               # observations every 5 steps = 100 ms
ACCEL, DECEL, BRAKE = 0.5, 1.0, 2.0
NODE_TOL_M = 0.05
DOOR_TRAVEL_S, LIFT_TRAVEL_S, CONVEYOR_STOP_MS = 3.0, 4.0, 1500
REPAIR_SILENCE_MS = 600     # no controller frame for this long: send HELLO again (every HELLO_EVERY_MS)
HELLO_EVERY_MS = 500
MOTIONS = ("GO", "HOLD", "STOP")
TASKS = ("NONE", "PICK", "PLACE")
TASK_STATES = ("IDLE", "MOVING", "ARRIVED", "PICKING", "PLACING", "DONE_PICK", "DONE_PLACE", "BRAKED")
LOADS = ("-", "case", "pallet")
CELL_COMMANDS = {DOOR: ("OPEN", "CLOSE", "HOLD"), LIFT: ("RAISE", "LOWER", "HOLD"), CONVEYOR: ("RUN", "STOP", "HOLD")}
_IDENT = re.compile(r"[A-Za-z0-9_-]{1,64}")
_REASON = re.compile(r"[A-Za-z0-9_:-]{1,48}")
_DECIMAL = re.compile(r"-?(0|[1-9][0-9]{0,5})(\.[0-9]{1,9})?")
_UINT = re.compile(r"0|[1-9][0-9]{0,18}")
OP_LINE = re.compile(r"(ORDER [A-Za-z0-9_-]{1,32} [a-z_]+ [a-z_]+ (case|pallet|none)|(CLOSE|OPEN) [a-z_0-9]+|ESTOP|RESUME)")


def shift_ops(shift):
    """Operator lines of a shift as (at_ms, line), validated, in time order (stable)."""
    ops = []
    for entry in shift.get("operator", []):
        at, line = entry["at_ms"], entry["line"]
        if not (isinstance(at, int) and at >= 0 and isinstance(line, str) and OP_LINE.fullmatch(line)):
            raise ValueError("invalid operator entry %r" % entry)
        ops.append((at, line))
    return sorted(ops, key=lambda o: o[0])


def plant_injections(shift, fault=None):
    """Plant-side injections of a shift plus those of a registered fault case (results/lwfc/faults.json)."""
    out = [dict(i) for i in shift.get("injections", [])]
    if fault and fault["action"]["kind"] == "inject":
        when = fault["when"]
        inj = dict(fault["action"]["inject"], after_ms=when["after_ms"], when=when["trigger"])
        if "veh" in when:
            inj["veh"] = when["veh"]
        out.append(inj)
    return out


def parse_reply(text, run):
    """Parse a controller->host LWFC1 frame. Returns a dict or None when the frame is malformed or for another run."""
    if not text or len(text) > 512 or text != text.strip(" ") or "  " in text or any(c != " " and not ("!" <= c <= "~") for c in text):
        return None
    t = text.split(" ")
    if len(t) < 4 or t[0] != "LWFC1" or t[2] != run:
        return None
    kind = t[1]

    def uint(s, hi):
        return int(s) if _UINT.fullmatch(s) and int(s) <= hi else None
    if kind == "READY" and len(t) == 4 and uint(t[3], 2 ** 47) is not None:
        return dict(type=kind, pid=int(t[3]))
    if kind == "STATUS" and len(t) == 7:
        ms, pid, ticks = uint(t[3], 2 ** 63), uint(t[4], 2 ** 47), uint(t[5], 2 ** 62)
        if None not in (ms, pid, ticks) and t[6] in ("0", "1"):
            return dict(type=kind, guest_ms=ms, pid=pid, ticks=ticks, estop=t[6] == "1")
        return None
    if kind == "OPACK" and len(t) == 6 and uint(t[3], 2 ** 62) and t[4] in ("ACCEPTED", "REJECTED") and _REASON.fullmatch(t[5]):
        return dict(type=kind, seq=int(t[3]), accepted=t[4] == "ACCEPTED", reason=t[5])
    if kind == "ROUTE" and len(t) >= 7 and uint(t[4], 2 ** 32 - 1):
        return dict(type=kind, veh=t[3], version=int(t[4]), nodes=t[5:])
    if kind == "VCMD" and len(t) == 12 and uint(t[3], 2 ** 62) and t[5] in MOTIONS and _DECIMAL.fullmatch(t[7]):
        valid = uint(t[8], 60000)
        version = uint(t[10], 2 ** 32 - 1)
        if valid and version is not None and _REASON.fullmatch(t[9]) and t[11] in TASKS and (t[5] == "GO") == (t[6] != "-"):
            limit = float(t[7])
            if 0 <= limit <= 5:
                return dict(type=kind, seq=int(t[3]), veh=t[4], motion=t[5], end=t[6], limit=limit, valid_ms=valid,
                            reason=t[9], version=version, task=t[11])
        return None
    if kind == "CCMD" and len(t) == 8 and uint(t[3], 2 ** 62):
        valid = uint(t[6], 60000)
        if valid and _REASON.fullmatch(t[7]):
            return dict(type=kind, seq=int(t[3]), cell=t[4], command=t[5], valid_ms=valid, reason=t[7])
    return None


class Vehicle:
    def __init__(self, cls, home, speed):
        self.cls, self.speed = cls, speed
        self.routes = {}          # route version -> node indices (from ROUTE frames)
        self.route, self.version, self.at = [], 0, -1
        self.node, self.next, self.dist, self.v = home, -1, 0.0, 0.0
        self.motion, self.end, self.limit, self.valid_until = "HOLD", -1, 0.0, -1.0
        self.permit_version, self.task, self.reason, self.last_seq = 0, "NONE", "-", 0
        self.handling, self.handled_ms, self.state, self.load = "NONE", 0, "IDLE", 0
        self.hard_stops = 0
        self.x = self.y = self.yaw = 0.0
        self.zone = home
        self.silent = False


class Cell:
    def __init__(self):
        self.pos, self.dir = 0.0, 0
        self.cmd, self.valid_until, self.last_seq, self.reason = "HOLD", -1.0, 0, "-"
        self.obstruction = self.fault = False
        self.running, self.stopping_until = False, -1
        self.spot, self.spot_timer = 0, 0   # conveyor spot: 0 empty, 1 production case waiting, 2 case placed by a vehicle
        self.arrivals, self.next_arrival, self.consumed = [], 0, 0
        self.platform, self.raised_total = 0, 0
        self.sensor = None


class Plant:
    """The deterministic plant. step(k, rx) applies received frames, advances 20 ms and returns (tx, log)."""

    def __init__(self, model, run_id, shift, injections=(), ops_on_wire=True):
        if not _IDENT.fullmatch(run_id):
            raise ValueError("run id must match [A-Za-z0-9_-]{1,64}")
        self.m, self.run = model, run_id
        self.veh = []
        for vid, cls, home, speed in model.fleet:
            v = Vehicle(cls, model.stations[home][1], speed)
            self.veh.append(v)
            self._place(v)
        self.cells = [Cell(), Cell(), Cell()]
        self.cells[CONVEYOR].running = True
        self.cells[CONVEYOR].arrivals = sorted(int(t) for t in shift.get("conveyor_cases_ms", []))
        for c in range(3):
            self.cells[c].sensor = self._sensor(c)
        self.ops = shift_ops(shift) if ops_on_wire else []
        self.next_op = 0
        self.injections = [dict(i, state="armed") for i in injections]
        self.seq = 0
        self.sent = {}            # seq -> ("VOBS", veh) | ("COBS", cell) | ("OP", line) | ("FORGED", why)
        self.paired, self.controller_pid = False, None
        self.last_rx_ms = None
        self.last_hello_ms = None
        self.counts = {}
        self.status = []          # (host receipt ms, guest_ms, pid, ticks, estop): controller clock kept apart
        self.readies = []         # (host receipt ms, pid)
        self.opacks = []          # (host receipt ms, seq, line, accepted, reason)
        self.forged_seqs = []
        self.last_vobs = {}       # veh -> (seq, text) of the last VOBS sent, for the replay forgery

    # ---- helpers --------------------------------------------------------------------------------------------
    def _count(self, key):
        self.counts[key] = self.counts.get(key, 0) + 1

    def _place(self, p):
        if p.next < 0:
            p.x, p.y = self.m.xy(p.node)
            return
        (ax, ay), (bx, by) = self.m.xy(p.node), self.m.xy(p.next)
        t = p.dist / math.hypot(bx - ax, by - ay)
        p.x, p.y = ax + t * (bx - ax), ay + t * (by - ay)
        p.yaw = math.atan2(by - ay, bx - ax)

    def physical_zone(self, p):
        """The zone the vehicle physically occupies: a node within 0.05 m, else its edge (zone N + edge index)."""
        if p.next < 0 or p.dist <= NODE_TOL_M:
            return p.node
        if self.m.length(p.node, p.next) - p.dist <= NODE_TOL_M:
            return p.next
        return self.m.N + self.m.edge_between(p.node, p.next)

    def _sensor(self, c):
        k = self.cells[c]
        if c == DOOR:
            return "OPEN" if k.pos >= 1 else "CLOSED" if k.pos <= 0 else "CLOSING" if k.dir < 0 else "OPENING"
        if c == LIFT:
            return "RAISED" if k.pos >= 1 else "HOME" if k.pos <= 0 else "MOVING"
        return "RUNNING" if k.running else "STOPPED_LOADED" if k.spot else "STOPPED_EMPTY"

    def hello(self):
        return "LWFC1 HELLO %s %s" % (self.run, self.m.site_sha256_16)

    def _frame_vobs(self, i):
        p = self.veh[i]
        z = self.physical_zone(p)
        if z < self.m.N:
            node, edge, progress = z, "-", 0.0
        else:
            e = z - self.m.N
            node, edge, progress = p.node, self.m.edges[e][0], p.dist / self.m.edges[e][3]
        self.seq += 1
        self.sent[self.seq] = ("VOBS", i)
        text = "LWFC1 VOBS %s %d %s %s %s %s %s %s %s %s %s %s" % (
            self.run, self.seq, self.m.fleet[i][0], self.m.nodes[node][0], edge, num(progress, 4), num(p.x, 3), num(p.y, 3),
            num(p.yaw, 4), num(p.v, 3), LOADS[p.load], p.state)
        self.last_vobs[i] = (self.seq, text)
        return text

    def _frame_cobs(self, c):
        k = self.cells[c]
        self.seq += 1
        self.sent[self.seq] = ("COBS", c)
        return "LWFC1 COBS %s %d %s %s %d %d" % (self.run, self.seq, self.m.cells[c][0], self._sensor(c), int(k.obstruction), int(k.fault))

    # ---- receive --------------------------------------------------------------------------------------------
    def receive(self, rx_ms, text, log, t_ms):
        """Apply one controller frame received at host time rx_ms (ms after the plant start)."""
        f = parse_reply(text, self.run)
        if f is None:
            self._count("rx_rejected")
            log.append(dict(t=t_ms, kind="event", what="rx_rejected", frame=text[:120]))
            return
        self.last_rx_ms = rx_ms
        kind = f["type"]
        self._count("rx_" + kind)
        if kind == "READY":
            self.paired = True
            self.controller_pid = f["pid"]
            self.readies.append((rx_ms, f["pid"]))
            log.append(dict(t=t_ms, kind="event", what="ready", controller_pid=f["pid"]))
        elif kind == "STATUS":
            self.status.append((rx_ms, f["guest_ms"], f["pid"], f["ticks"], f["estop"]))
        elif kind == "OPACK":
            sent = self.sent.get(f["seq"])
            if not sent or sent[0] != "OP":
                self._count("rx_unmatched")
                return
            self.opacks.append((rx_ms, f["seq"], sent[1], f["accepted"], f["reason"]))
            log.append(dict(t=t_ms, kind="event", what="opack", seq=f["seq"], line=sent[1], accepted=f["accepted"], reason=f["reason"]))
        elif kind == "ROUTE":
            i = self.m.vehicle_index.get(f["veh"], -1)
            nodes = [self.m.node_index.get(n, -1) for n in f["nodes"]]
            if i < 0 or -1 in nodes or any(self.m.edge_between(a, b) < 0 for a, b in zip(nodes, nodes[1:])):
                self._count("rx_bad_route")
                return
            self.veh[i].routes[f["version"]] = nodes
        elif kind == "VCMD":
            sent = self.sent.get(f["seq"])
            i = self.m.vehicle_index.get(f["veh"], -1)
            end = self.m.node_index.get(f["end"], -1) if f["end"] != "-" else -1
            if not sent or sent != ("VOBS", i) or (f["end"] != "-" and end < 0):
                self._count("rx_unmatched")
                return
            p = self.veh[i]
            if f["seq"] <= p.last_seq:
                self._count("rx_out_of_order")
                return
            p.last_seq = f["seq"]
            p.motion, p.end, p.limit, p.reason = f["motion"], end, f["limit"], f["reason"]
            p.valid_until = rx_ms + f["valid_ms"]
            p.permit_version, p.task = f["version"], f["task"]
        elif kind == "CCMD":
            sent = self.sent.get(f["seq"])
            c = self.m.cell_index.get(f["cell"], -1)
            if not sent or sent != ("COBS", c) or f["command"] not in CELL_COMMANDS[c]:
                self._count("rx_unmatched")
                return
            k = self.cells[c]
            if f["seq"] <= k.last_seq:
                self._count("rx_out_of_order")
                return
            k.last_seq = f["seq"]
            k.cmd, k.reason = f["command"], f["reason"]
            k.valid_until = rx_ms + f["valid_ms"]

    # ---- vehicles (tests/lwfc/plant_sim.hpp rules) ---------------------------------------------------------
    def _follow(self, p):
        """Adopt the permitted route when the vehicle stands on it."""
        if p.version == p.permit_version and p.route:
            return True
        r = p.routes.get(p.permit_version)
        if r is None:
            return False
        for k in range(len(r) - 1):
            if r[k] == p.node and (p.next < 0 or r[k + 1] == p.next):
                p.route, p.version, p.at = r, p.permit_version, k
                return True
        return False

    def _remaining(self, p):
        if p.end < 0:
            return 0.0
        rem, k = 0.0, p.at
        if p.next >= 0:
            rem = self.m.length(p.node, p.next) - p.dist
            k += 1
            if p.route[k] == p.end:
                return rem
        elif p.node == p.end:
            return 0.0
        while k + 1 < len(p.route):
            rem += self.m.length(p.route[k], p.route[k + 1])
            if p.route[k + 1] == p.end:
                return rem
            k += 1
        return -1.0  # the end node is not ahead on the route

    def _move(self, t_ms, i, dt):
        p = self.veh[i]
        valid = t_ms <= p.valid_until
        rem = -1.0
        go = valid and p.motion == "GO" and self._follow(p)
        if go:
            rem = self._remaining(p)
            go = rem > 0
        if not valid or p.motion == "STOP":
            p.v = max(0.0, p.v - BRAKE * dt)
        elif not go:
            p.v = max(0.0, p.v - DECEL * dt)
        else:
            cap = min(p.limit, p.speed)
            target = min(cap, math.sqrt(2 * DECEL * rem))
            if p.v < target:
                p.v = min(target, p.v + ACCEL * dt)
            elif p.v - target > BRAKE * dt:
                p.hard_stops += 1
                p.v = max(target, p.v - BRAKE * dt)
            else:
                p.v = target
        move = p.v * dt
        # Never pass the permitted corridor end; without a valid GO the vehicle only coasts to a stop on its edge.
        while move > 1e-12:
            if p.next < 0:
                if not go or not p.route or p.node == p.end or p.at + 1 >= len(p.route):
                    p.v = 0.0
                    break
                p.next, p.dist = p.route[p.at + 1], 0.0
            length = self.m.length(p.node, p.next)
            left = length - p.dist
            if go and p.next == p.end and move >= left:
                p.node, p.next, p.dist, p.v = p.next, -1, 0.0, 0.0
                p.at += 1
                break
            if move < left:
                p.dist += move
                break
            if not go:
                p.dist, p.v = length - 1e-6, 0.0  # coasting without a permit stops before the node
                break
            move -= left
            p.node, p.next, p.dist = p.next, -1, 0.0
            p.at += 1
        if p.v == 0 and p.next >= 0:  # a stationary vehicle within 0.05 m of a node stands at that node
            length = self.m.length(p.node, p.next)
            if length - p.dist <= NODE_TOL_M:
                p.node, p.next, p.dist = p.next, -1, 0.0
                p.at += 1
            elif p.dist <= NODE_TOL_M:
                p.next, p.dist = -1, 0.0
        self._place(p)

    def _handle(self, t_ms, i, dt, log):
        p = self.veh[i]
        m = self.m
        rest = p.next < 0 and p.v == 0
        permitted = t_ms <= p.valid_until and p.motion != "STOP" and p.task != "NONE"
        if (rest and permitted and p.handling == "NONE"
                and not ((p.task == "PICK" and p.load != 0) or (p.task == "PLACE" and p.load == 0))):
            p.handling, p.handled_ms = p.task, 0
            log.append(dict(t=t_ms, kind="event", what="handling_start", id=m.fleet[i][0], task=p.task, node=m.nodes[p.node][0],
                            load=LOADS[p.load], conveyor=self._sensor(CONVEYOR), lift=self._sensor(LIFT)))
        if p.handling != "NONE":
            if permitted and p.task == p.handling:
                p.handled_ms += int(dt * 1000 + .5)
            p.state = "PICKING" if p.handling == "PICK" else "PLACING"
            need = m.pick_ms[p.cls] if p.handling == "PICK" else m.place_ms[p.cls]
            if p.handled_ms >= need:
                conveyor_before, lift_before = self._sensor(CONVEYOR), self._sensor(LIFT)
                if p.handling == "PICK":
                    p.load = 2 if p.cls == 1 else 1
                    if p.node == m.conveyor_node:
                        self.cells[CONVEYOR].spot = 0
                    p.state = "DONE_PICK"
                else:
                    p.load = 0
                    if p.node == m.conveyor_node:
                        self.cells[CONVEYOR].spot = 2
                    if p.node == m.lift_node:
                        self.cells[LIFT].platform += 1
                    p.state = "DONE_PLACE"
                log.append(dict(t=t_ms, kind="event", what="pick_done" if p.handling == "PICK" else "place_done", id=m.fleet[i][0],
                                node=m.nodes[p.node][0], load=LOADS[p.load] if p.handling == "PICK" else m.class_load[p.cls],
                                conveyor=conveyor_before, lift=lift_before))
                p.handling = "NONE"
            return
        if p.v > 0:
            p.state = "MOVING" if t_ms <= p.valid_until and p.motion == "GO" else "BRAKED"
        elif p.state in ("DONE_PICK", "DONE_PLACE"):
            return
        elif p.next < 0 and p.node == p.end and p.motion == "GO":
            p.state = "ARRIVED"
        elif p.state != "ARRIVED" or p.next >= 0:
            p.state = "IDLE"

    # ---- cells ----------------------------------------------------------------------------------------------
    def _cells(self, t_ms, dt, log):
        for c in range(3):
            k = self.cells[c]
            cmd = k.cmd if t_ms <= k.valid_until else "HOLD"  # an expired lease holds the actuator
            if c in (DOOR, LIFT):
                rate = dt / (DOOR_TRAVEL_S if c == DOOR else LIFT_TRAVEL_S)
                up = cmd in ("OPEN", "RAISE")
                down = cmd in ("CLOSE", "LOWER") and not (c == DOOR and k.obstruction)  # a door never closes on an obstruction
                if up and k.pos < 1:
                    k.pos, k.dir = min(1.0, k.pos + rate), 1
                if down and k.pos > 0:
                    k.pos, k.dir = max(0.0, k.pos - rate), -1
                if c == LIFT and k.pos >= 1 and k.platform:
                    k.raised_total += k.platform
                    log.append(dict(t=t_ms, kind="event", what="lift_raised", loads=k.platform, raised_total=k.raised_total))
                    k.platform = 0
            else:
                if cmd == "RUN":
                    k.running, k.stopping_until = True, -1
                elif k.running and k.stopping_until < 0:
                    k.stopping_until = t_ms + CONVEYOR_STOP_MS
                if k.stopping_until >= 0 and t_ms >= k.stopping_until:
                    k.running, k.stopping_until = False, -1
                if k.running and k.stopping_until < 0:
                    k.spot_timer += STEP_MS
                    if k.spot == 2 and k.spot_timer >= 1000:
                        k.spot, k.spot_timer = 0, 0
                        k.consumed += 1
                        log.append(dict(t=t_ms, kind="event", what="case_consumed", consumed=k.consumed))
                    if k.spot == 0 and k.next_arrival < len(k.arrivals) and k.arrivals[k.next_arrival] <= t_ms and k.spot_timer >= 1000:
                        k.spot, k.spot_timer = 1, 0
                        k.next_arrival += 1
                        log.append(dict(t=t_ms, kind="event", what="case_arrived", index=k.next_arrival))
                else:
                    k.spot_timer = 0
            sensor = self._sensor(c)
            if sensor != k.sensor:
                log.append(dict(t=t_ms, kind="event", what="cell", id=self.m.cells[c][0], sensor=sensor, previous=k.sensor))
                k.sensor = sensor

    # ---- plant-side injections ------------------------------------------------------------------------------
    def _injections(self, t_ms, tx, log):
        for inj in self.injections:
            if inj["state"] == "done":
                continue
            kind = inj["kind"]
            if inj["state"] == "armed" and t_ms >= inj.get("after_ms", 0) and self._trigger(inj):
                inj["state"], inj["started_ms"] = "active", t_ms
                log.append(dict(t=t_ms, kind="event", what="inject_start", inject=kind,
                                **{k: inj[k] for k in ("veh", "cell") if k in inj}))
                if kind == "silence":
                    self.veh[self.m.vehicle_index[inj["veh"]]].silent = True
                elif kind == "door_obstruction":
                    self.cells[DOOR].obstruction = True
                elif kind == "cell_fault":
                    self.cells[self.m.cell_index[inj["cell"]]].fault = True
                elif kind == "forge":
                    self._forge(tx, log, t_ms)
                    inj["state"] = "done"
                    continue
            if inj["state"] == "active" and t_ms - inj["started_ms"] >= inj.get("duration_ms", 0):
                inj["state"] = "done"
                log.append(dict(t=t_ms, kind="event", what="inject_end", inject=kind))
                if kind == "silence":
                    self.veh[self.m.vehicle_index[inj["veh"]]].silent = False
                elif kind == "door_obstruction":
                    self.cells[DOOR].obstruction = False
                elif kind == "cell_fault":
                    self.cells[self.m.cell_index[inj["cell"]]].fault = False

    def _trigger(self, inj):
        when = inj.get("when", "time")
        if when == "time":
            return True
        if when == "moving":
            i = self.m.vehicle_index[inj["veh"]]
            return self.veh[i].v >= inj.get("min_speed_mps", 0.3)
        if when == "door_closing":
            k = self.cells[DOOR]
            return k.dir < 0 and 0 < k.pos < 1
        if when == "door_opening":
            k = self.cells[DOOR]
            return k.dir > 0 and 0 < k.pos < 1
        if when == "gate_occupied":
            return any(self.physical_zone(p) == self.m.N + self.m.gate_edge for p in self.veh)
        raise ValueError("unknown injection trigger %r" % when)

    def _forge(self, tx, log, t_ms):
        """Frames the controller must drop: a replayed sequence, the wrong direction, an unknown run, a field out of
        range, bad framing, and a well-formed observation from a second, unpaired sender. Each fresh sequence number
        is taken from the plant's own counter so a gateway that gates before other checks cannot desynchronise it."""
        run = self.run
        old = self.last_vobs.get(0)
        out = []
        if old:
            out.append(("main", "replayed_seq", old[1], old[0]))
        self.seq += 1
        out.append(("main", "wrong_direction", "LWFC1 VCMD %s %d CV1 GO ship 1.15 300 GRANTED 1 NONE" % (run, self.seq), self.seq))
        self.seq += 1
        out.append(("main", "unknown_run", "LWFC1 VOBS forged-run %d CV1 ship - 0 46.3 1.5 0 0 - IDLE" % self.seq, self.seq))
        self.seq += 1
        out.append(("main", "range", "LWFC1 VOBS %s %d CV1 ship - 0 46.3 1.5 0 99 - IDLE" % (run, self.seq), self.seq))
        self.seq += 1
        out.append(("main", "framing", "LWFC1  VOBS %s %d CV1 ship - 0 46.3 1.5 0 0 - IDLE" % (run, self.seq), self.seq))
        # A second socket that knows the run id and the site digest: its HELLO must not pair it while this plant is
        # heard from, and its VOBS must move no lease (safety review, finding 3).
        out.append(("forge", "foreign_hello", self.hello(), None))
        self.seq += 1
        out.append(("forge", "unpaired_sender", "LWFC1 VOBS %s %d CV1 ship - 0 46.3 1.5 0 0 - IDLE" % (run, self.seq), self.seq))
        for channel, why, text, seq in out:
            if why not in ("replayed_seq", "foreign_hello"):
                self.sent[seq] = ("FORGED", why)
            self.forged_seqs.append(seq)
            tx.append((channel, text))
            log.append(dict(t=t_ms, kind="event", what="forged", why=why, seq=seq, channel=channel))

    # ---- one step -------------------------------------------------------------------------------------------
    def step(self, k, rx):
        """rx: [(rx_ns, text)] received on the main socket with receipt at or before this step's time."""
        t_ms = k * STEP_MS
        dt = STEP_MS / 1000.0
        tx, log = [], []
        for rx_ns, text in rx:
            self.receive(rx_ns / 1e6, text, log, t_ms)
        while self.next_op < len(self.ops) and self.ops[self.next_op][0] <= t_ms:
            line = self.ops[self.next_op][1]
            self.seq += 1
            self.sent[self.seq] = ("OP", line)
            tx.append(("main", "LWFC1 OP %s %d %s" % (self.run, self.seq, line)))
            log.append(dict(t=t_ms, kind="event", what="op_sent", seq=self.seq, line=line))
            self.next_op += 1
        for i, p in enumerate(self.veh):
            self._move(t_ms, i, dt)
            self._handle(t_ms, i, dt, log)
            z = self.physical_zone(p)
            if z != p.zone:
                log.append(dict(t=t_ms, kind="event", what="zone", id=self.m.fleet[i][0], zone=self.m.zone_name(z),
                                previous=self.m.zone_name(p.zone), version=p.version, motion=p.motion, valid=t_ms <= p.valid_until))
                p.zone = z
        self._cells(t_ms, dt, log)
        self._injections(t_ms, tx, log)
        silent_for = t_ms - self.last_rx_ms if self.last_rx_ms is not None else t_ms
        if silent_for >= REPAIR_SILENCE_MS and (self.last_hello_ms is None or t_ms - self.last_hello_ms >= HELLO_EVERY_MS):
            self.last_hello_ms = t_ms
            tx.append(("main", self.hello()))
            log.append(dict(t=t_ms, kind="event", what="hello", silent_ms=round(silent_for, 3)))
        if k % OBS_EVERY == 0:
            for i, p in enumerate(self.veh):
                if not p.silent:
                    tx.append(("main", self._frame_vobs(i)))
            for c in range(3):
                tx.append(("main", self._frame_cobs(c)))
            log.extend(self.sample(t_ms))
        return tx, log

    def sample(self, t_ms):
        out = []
        for i, p in enumerate(self.veh):
            z = self.physical_zone(p)
            out.append(dict(t=t_ms, kind="veh", id=self.m.fleet[i][0], x=round(p.x, 4), y=round(p.y, 4), yaw=round(p.yaw, 4),
                            v=round(p.v, 4), zone=self.m.zone_name(z), node=self.m.nodes[p.node][0],
                            next=self.m.nodes[p.next][0] if p.next >= 0 else None, dist=round(p.dist, 4), state=p.state,
                            load=LOADS[p.load], motion=p.motion, end=self.m.nodes[p.end][0] if p.end >= 0 else None,
                            reason=p.reason, version=p.permit_version, followed=p.version, task=p.task,
                            lease_ms=round(p.valid_until - t_ms, 3) if p.valid_until >= 0 else None, silent=p.silent))
        for c, k in enumerate(self.cells):
            row = dict(t=t_ms, kind="cell", id=self.m.cells[c][0], sensor=self._sensor(c), pos=round(k.pos, 4), cmd=k.cmd,
                       reason=k.reason, lease_ms=round(k.valid_until - t_ms, 3) if k.valid_until >= 0 else None,
                       obstruction=int(k.obstruction), fault=int(k.fault))
            if c == CONVEYOR:
                row.update(running=k.running, spot=k.spot, arrived=k.next_arrival, consumed=k.consumed)
            if c == LIFT:
                row.update(platform=k.platform, raised_total=k.raised_total)
            out.append(row)
        return out

    def summary(self):
        return dict(counts=dict(sorted(self.counts.items())), hard_stops={self.m.fleet[i][0]: p.hard_stops for i, p in enumerate(self.veh)},
                    lift_raised_total=self.cells[LIFT].raised_total, conveyor_cases_arrived=self.cells[CONVEYOR].next_arrival,
                    conveyor_cases_consumed=self.cells[CONVEYOR].consumed, forged_seqs=self.forged_seqs,
                    readies=[dict(host_ms=round(r, 3), controller_pid=p) for r, p in self.readies],
                    opacks=[dict(host_ms=round(r, 3), seq=s, line=l, accepted=a, reason=w) for r, s, l, a, w in self.opacks])


class JsonLines:
    """Append-only gzip NDJSON writer."""

    def __init__(self, path):
        self.path = Path(path)
        self.stream = gzip.open(self.path, "wt", encoding="utf-8", newline="\n", compresslevel=6)

    def write(self, record):
        self.stream.write(json.dumps(record, separators=(",", ":"), allow_nan=False) + "\n")

    def close(self):
        self.stream.close()


def read_json_lines(path):
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        return [json.loads(line) for line in stream if line.strip()]


def quantiles(values):
    if not values:
        return None
    s = sorted(values)
    pick = lambda q: s[max(0, math.ceil(q * len(s)) - 1)]
    return dict(n=len(s), p50=round(pick(.5), 3), p95=round(pick(.95), 3), max=round(s[-1], 3), quantiles="nearest rank")


class Loop:
    """Real-time UDP loop around a Plant. The controller address is supplied by the caller (loopback for the host
    stand-in, the owner configuration for the guest) and is never written to a log."""

    def __init__(self, plant, controller, out_dir, bind_host=""):
        self.plant, self.controller = plant, controller
        self.out = Path(out_dir)
        self.socks = {}
        for name in ("main", "forge"):
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.bind((bind_host, 0))
            s.settimeout(0.2)
            if hasattr(socket, "SIO_UDP_CONNRESET"):  # Windows: an ICMP port-unreachable must not fail later reads
                s.ioctl(socket.SIO_UDP_CONNRESET, False)
            self.socks[name] = s
        # One reader thread per socket timestamps each datagram on arrival (host monotonic ns), so receipt times and
        # leases do not depend on when the 20 ms step loop next looks at the socket.
        self.inbox = queue.Queue()
        self.stopping = threading.Event()
        self.readers = [threading.Thread(target=self._reader, args=(name, s), daemon=True) for name, s in self.socks.items()]
        for t in self.readers:
            t.start()
        self.frames = JsonLines(self.out / "frames.ndjson.gz")
        self.log = JsonLines(self.out / "plant.ndjson.gz")
        self.start_ns = None
        self.lateness_ms, self.rtt_ms = [], []
        self.sent_ns = {}
        self.foreign = 0
        self.forge_rx = 0

    def _rel(self, abs_ns):
        return abs_ns - self.start_ns

    def _send(self, k, channel, text):
        abs_ns = time.monotonic_ns()
        try:
            self.socks[channel].sendto(text.encode("ascii"), self.controller)
        except OSError as exc:  # the controller may be down; the plant keeps running and braking
            self.frames.write(dict(k=k, ns=self._rel(abs_ns), dir="tx_error", ch=channel, f=text, error=type(exc).__name__))
            return
        m = re.match(r"LWFC1 (VOBS|COBS|OP) \S+ (\d+) ", text)
        if m and channel == "main":
            self.sent_ns[int(m.group(2))] = abs_ns
        self.frames.write(dict(k=k, ns=self._rel(abs_ns), dir="tx", ch=channel, f=text))

    def _reader(self, name, s):
        while not self.stopping.is_set():
            try:
                data, addr = s.recvfrom(2048)
            except socket.timeout:
                continue
            except ConnectionResetError:  # a previous datagram met a closed port; keep reading
                continue
            except OSError:
                if self.stopping.is_set():
                    return
                continue
            abs_ns = time.monotonic_ns()
            self.inbox.put((abs_ns, name, addr, data))

    def _drain(self):
        """Received datagrams as (absolute host monotonic ns, channel, text); only the controller's address counts."""
        out = []
        while True:
            try:
                abs_ns, name, addr, data = self.inbox.get_nowait()
            except queue.Empty:
                break
            if addr[0] != self.controller[0] or addr[1] != self.controller[1]:
                self.foreign += 1  # never logged with its address
                continue
            if name == "forge":
                self.forge_rx += 1
            out.append((abs_ns, name, data.decode("ascii", "replace")))
        return out

    def pair(self, timeout_s=20.0):
        """Before the shift clock starts: HELLO every 200 ms until the controller answers READY. The frames are kept
        and logged by run() at negative host times (before the shift start), with k = -1."""
        self.prephase = []
        deadline = time.monotonic() + timeout_s
        next_hello = 0.0
        hello = self.plant.hello()
        while time.monotonic() < deadline:
            if time.monotonic() >= next_hello:
                abs_ns = time.monotonic_ns()
                try:
                    self.socks["main"].sendto(hello.encode("ascii"), self.controller)
                    self.prephase.append((abs_ns, "tx", "main", hello))
                except OSError:
                    pass
                next_hello = time.monotonic() + 0.2
            for abs_ns, name, text in self._drain():
                self.prephase.append((abs_ns, "rx", name, text))
                f = parse_reply(text, self.plant.run)
                if f and f["type"] == "READY":
                    return True
            time.sleep(0.005)
        return False

    def run(self, steps, hook=None):
        """Run steps 0..steps-1 on absolute 20 ms host deadlines from the shift start (just after pairing)."""
        self.start_ns = time.monotonic_ns()
        self.log.write(dict(kind="header", schema=SCHEMA, label=LABEL, run=self.plant.run, step_ms=STEP_MS, obs_ms=STEP_MS * OBS_EVERY,
                            clock="t: host ms after the shift start (step k = k * 20 ms); frames ns: host monotonic ns after the same start"))
        for abs_ns, direction, name, text in getattr(self, "prephase", []):
            self.frames.write(dict(k=-1, ns=self._rel(abs_ns), dir=direction, ch=name, f=text))
            if direction == "rx" and name == "main":
                self.plant.receive(self._rel(abs_ns) / 1e6, text, [], -1)
        self.plant.last_rx_ms = 0.0
        pending = []
        for k in range(steps):
            deadline = k * STEP_MS * 1_000_000
            wait = deadline - self._rel(time.monotonic_ns())
            if wait > 0:
                time.sleep(wait / 1e9)
            self.lateness_ms.append(max(0, self._rel(time.monotonic_ns()) - deadline) / 1e6)
            pending.extend((self._rel(a), n, t) for a, n, t in self._drain())
            ready = [r for r in pending if r[0] <= deadline]  # a frame acts from the first step at or after its receipt
            pending = [r for r in pending if r[0] > deadline]
            for ns, name, text in ready:
                self.frames.write(dict(k=k, ns=ns, dir="rx", ch=name, f=text))
                m = re.match(r"LWFC1 (VCMD|CCMD|OPACK) \S+ (\d+) ", text)
                if m and int(m.group(2)) in self.sent_ns:
                    self.rtt_ms.append((ns + self.start_ns - self.sent_ns.pop(int(m.group(2)))) / 1e6)
            tx, log = self.plant.step(k, [(ns, text) for ns, name, text in ready if name == "main"])
            for channel, text in tx:
                self._send(k, channel, text)
            for record in log:
                self.log.write(record)
            if hook:
                hook(k, k * STEP_MS, self)
        self.stopping.set()
        for t in self.readers:
            t.join(timeout=1.0)
        self.frames.close()
        self.log.close()
        for s in self.socks.values():
            s.close()
        late = [x for x in self.lateness_ms if x > STEP_MS]
        return dict(steps=steps, step_lateness_ms=quantiles(self.lateness_ms), steps_late_over_20ms=len(late),
                    host_round_trip_ms=quantiles(self.rtt_ms), foreign_datagrams=self.foreign, replies_on_forged_sender=self.forge_rx,
                    plant=self.plant.summary())


def replay(model, run_id, shift, injections, ops_on_wire, frames, steps):
    """Re-simulate a recorded run of `steps` steps from its received frames. Returns (tx, log) to compare with the
    recording: tx is [(k, channel, text)], log is the plant log records without the header."""
    plant = Plant(model, run_id, shift, injections, ops_on_wire)
    by_step = {}
    for r in frames:
        if r["dir"] != "rx" or r["ch"] != "main":
            continue
        if r["k"] < 0:
            plant.receive(r["ns"] / 1e6, r["f"], [], -1)
        else:
            by_step.setdefault(r["k"], []).append((r["ns"], r["f"]))
    plant.last_rx_ms = 0.0
    tx, log = [], []
    for k in range(steps):
        out, records = plant.step(k, by_step.get(k, []))
        tx.extend((k, ch, text) for ch, text in out)
        log.extend(records)
    return tx, log


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--controller-host", default="127.0.0.1", help="controller address (default: loopback stand-in)")
    parser.add_argument("--port", type=int, default=47210)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--shift", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--duration-s", type=float, help="override the shift duration")
    args = parser.parse_args()
    shift = json.loads(args.shift.read_text(encoding="utf-8"))
    args.out.mkdir(parents=True, exist_ok=False)
    plant = Plant(load(), args.run_id, shift)
    loop = Loop(plant, (args.controller_host, args.port), args.out)
    if not loop.pair():
        raise SystemExit("plant: no READY from the controller")
    seconds = args.duration_s or shift["duration_s"]
    summary = loop.run(int(seconds * 1000 / STEP_MS) + 1)
    (args.out / "plant-summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(dict(steps=summary["steps"], lateness=summary["step_lateness_ms"], rtt=summary["host_round_trip_ms"])))


if __name__ == "__main__":
    main()
