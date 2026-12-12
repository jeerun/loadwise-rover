"""Assemble a small, independently inspectable window on the registered Shift F fault."""
import gzip
import hashlib
import json
import re

from runtime.lwfc import inspect_stop as study
from runtime.lwfc.check_lwfc import Geometry, Model, SITE, parse_frame, read_lines
from runtime.lwfc.inspect_stop import NS_MS, RUN, require

FILES = ("actions.ndjson", "frames.ndjson.gz", "plant.ndjson.gz", "check.json",
         "controller/super.ndjson", "controller/guest/traffic.journal.gz")
FLEET = ("CV1", "CV2", "FL1", "FL2", "SC1")


def supervisor(folder, verdict):
    """Differences on the guest clock only. No time alignment with host observations."""
    guest = verdict["fault"]["guest_clock"]
    old, new = guest["killed_pid"], guest["new_pid"]
    log = [json.loads(line)["line"] for line in (folder/"controller/super.ndjson").read_bytes().splitlines()]

    def find(event, pid):
        (line, raw), = [(n, s) for n, s in enumerate(log, 1) if s.split()[3:6] == [event, "lwfc_traffic", str(pid)]]
        return dict(event=event, pid=pid, line=line, guest_ms=int(raw.split()[2]))

    death, spawn, ready = events = [find("DEATH", old), find("SPAWN", new), find("READY", new)]
    require(old != new and "status=signal:9," in log[death["line"]-1], "Death not confirmed")
    require(spawn["guest_ms"] - death["guest_ms"] == guest["death_to_spawn_ms"]
            and ready["guest_ms"] - death["guest_ms"] == guest["death_to_ready_ms"],
            "Guest restart timing mismatch")
    raw = log[ready["line"]-1]
    count = int(re.search(r"recovered_lines=(\d+)", raw)[1])
    journal = gzip.decompress((folder/"controller/guest/traffic.journal.gz").read_bytes()).splitlines()
    require("recovery=COMPLETE," in raw and len(journal) == verdict["journal"]["lines"]
            and journal[count].split()[3:7] == [b"W", b"BOOT", b"2", str(count).encode()],
            "Missing journal recovery boundary")
    return dict(events=events, restored=count, ready_ms=guest["death_to_ready_ms"])


def survey():
    model = Model()
    Geometry(model)  # checks the registered survey digest and model edges
    site = json.loads(SITE.read_bytes())
    return dict(sha256=model.site_sha256, bounds=site["bounds_xy_m"], court=site["court_bounds_xy_m"],
                halls=[d["bounds_xy_m"] for d in site["banks"]],
                departments={d["id"]: d["anchor_xy_m"] for d in site["departments"]},
                nodes={n["id"]: n["xy_m"] for n in site["nodes"]}, lanes=[[e["a"], e["b"]] for e in site["edges"]])


def records(root=study.ROOT):
    sent, expiry, last, hold, rest, resume, trace = study.trace(root)
    # trace() checks four host files, the register digest and command order. Verify
    # the two guest logs against the very same register before joining the records.
    folder = root/RUN
    hashes = {name: digest for digest, name in
              (line.split("  ", 1) for line in (root/"registered-runs.sha256").read_text().splitlines())}
    sources = {f: hashes[RUN + "/" + f] for f in FILES}
    for path in FILES[4:]:
        require(hashlib.sha256((folder/path).read_bytes()).hexdigest() == sources[path],
                f"Unregistered guest file: {path}")
    checks = json.loads((folder/"check.json").read_bytes())["checks"]
    require(all(checks[k]["ok"] for k in ("journal", "replay", "orders"))
            and checks["registration"]["registered_build"] and checks["registration"]["started_after_registration"],
            "Unverified shift")
    (fault_line, fault), = [(i, a) for i, a in enumerate(map(json.loads, (folder/"actions.ndjson").read_bytes().splitlines()), 1)
                             if a["kind"] == "fault"]
    guest = supervisor(folder, checks)
    require(guest["events"][0]["pid"] == fault["pid"] and fault["sent_ns"] == sent, "Different traffic process")
    frames = {}
    for line, packet in enumerate(read_lines(folder/"frames.ndjson.gz"), 1):
        if packet["dir"] != "rx" or packet["ch"] != "main":
            continue
        command = parse_frame(packet["f"])
        if command and command["type"] == "VCMD" and command["veh"] == "CV2":
            require(command["seq"] not in frames and command["run"] == RUN, "Duplicate or unrelated command")
            frames[command["seq"]] = dict(**command, rx_ns=packet["ns"], line=line, raw=packet["f"])

    row, = [a for a in checks["orders"]["detail"] if a["evidence"]["vehicle"] == "CV2"]
    pick, place = row["evidence"]["pick_ms"], row["evidence"]["place_ms"]
    require(row["load"] == "case" and row["verdict"] == "DONE"
            and pick < trace[0][0] < trace[-1][0] < place, "Order outside the stop window")
    series = {t: {} for t, _, _ in trace}
    trip = []
    for line, p in enumerate(read_lines(folder/"plant.ndjson.gz"), 1):
        if line == 1:
            require(p["kind"] == "header" and p["run"] == RUN and p["obs_ms"] == 100 and p["step_ms"] == 20,
                    "Unexpected plant clock")
        if p["kind"] == "veh" and p["id"] == "CV2" and pick <= p["t"] <= place:
            trip.append([p["t"], p["x"], p["y"], line])
        if p["kind"] == "veh" and p["t"] in series:
            fleet = series[p["t"]]
            require(p["id"] not in fleet, "Repeated vehicle observation")
            fleet[p["id"]] = dict(line=line, **p)

    rows = []
    for t, v, seq in trace:
        fleet = series[t]
        require(set(fleet) == set(FLEET), "Incomplete fleet observation")
        cv = fleet["CV2"]
        cmd = frames[seq]
        require(cv["v"] == v and cv["load"] == "case" and cmd["rx_ns"] <= t*NS_MS
                and cmd["end"] == (cv["end"] or "-")
                and all(cmd[k] == cv[k] for k in ("motion", "version", "reason", "task")),
                "Wrong command at observation")
        duration = cmd["rx_ns"] + cmd["valid_ms"]*NS_MS - t*NS_MS
        require(abs(duration - round(cv["lease_ms"]*NS_MS)) <= 500, "Lease time mismatch")
        rows.append(dict(t=t, seq=seq, expired=duration < 0, plant=cv,
                         others={vid: {k: fleet[vid][k] for k in ("x", "y", "yaw", "v", "state", "line")}
                                 for vid in FLEET if vid != "CV2"}))

    stopped = next(t for t, fleet in series.items() if t*NS_MS >= sent and not any(p["v"] for p in fleet.values()))
    measured = checks["fault"]["expect"]["fleet_stationary_within_ms"]["measured_ms"]
    require(stopped == rest and abs(stopped*NS_MS - sent - measured*NS_MS) < 1, "Fleet stop differs from verdict")
    require([x[0] for x in trip] == list(range(pick, place+1, 100)), "Gap in pickup-to-placement track")
    return dict(schema="loadwise-traffic-stop/1", run=RUN, register_sha256=study.REGISTER, files=sources,
                guest=guest, host=dict(fault_line=fault_line, request_ns=sent, last_go=last["seq"], expiry_ns=expiry,
                                       first_hold=hold["seq"], stopped_ms=rest, new_go=resume["seq"]),
                commands={str(s["seq"]): frames[s["seq"]] for s in rows}, samples=rows, site=survey(),
                trip_ms_x_y_line=trip, delivery=row, completed=checks["orders"]["done"], orders=checks["orders"]["orders"])
