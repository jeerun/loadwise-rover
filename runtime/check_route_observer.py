"""Verify and reduce retained QNX thread, wire and physical evidence without Gazebo or an SDK."""
import argparse
from collections import Counter
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
import re


def require(value, reason):
    if not value:
        raise ValueError(reason)


def thread_window(rows):
    first, last = rows[0], rows[-1]
    elapsed = int(last["guest_start_ns"]) - int(first["guest_start_ns"])
    cpu = int(last["thread_cpu_ns"]) - int(first["thread_cpu_ns"])
    states = Counter("SIGWAITINFO" if r["state"] == "OTHER" and r["state_id"] == "11" else r["state"] for r in rows)
    return dict(samples=len(rows), guest_wall_ms=round(elapsed / 1e6, 3), tid_cpu_ms=round(cpu / 1e6, 4),
                state_samples=dict(states))


def probe_rows(folder, receipt):
    with (folder / "threads.csv").open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    valid_by_role = {}
    for role in ("governor", "receiver"):
        samples = [r for r in rows if r["role"] == role]
        require(len(samples) > 12 and all(int(r["index"]) == i and int(r["pid"]) == receipt[role + "_pid"] and
                r["tid"] == "1" for i, r in enumerate(samples)), "Thread role, PID or sequence mismatch")
        require(all(int(a["guest_start_ns"]) <= int(a["guest_end_ns"]) < int(b["guest_start_ns"])
                    for a, b in zip(samples, samples[1:])), "Non-monotonic guest query brackets")
        require(all(r["role"] in {"governor", "receiver"} for r in rows), "Unknown observer role")
        valid = [r for r in samples if r["cpu_errno"] == r["status_errno"] == "0"]
        require(all(int(r["thread_cpu_ns"]) >= 0 and r["state"] != "UNAVAILABLE" for r in valid)
                and all(int(a["thread_cpu_ns"]) <= int(b["thread_cpu_ns"]) for a,b in zip(valid,valid[1:])),
                "Invalid TID CPU counter")
        # A termination may bisect the procfs and clock reads. Only full ESRCH + ENOENT/ESRCH
        # pairs count as absence, and only after successful observations of this exact ID.
        require(all(r["status_errno"] in {"0", "2", "3"} and r["cpu_errno"] in {"0", "3"} for r in samples),
                "Unexpected kernel error; access failure cannot establish exit")
        require(all(r["status_errno"] in {"2", "3"} and r["cpu_errno"] == "3" and not r["thread_cpu_ns"] and
                    r["state"] == "UNAVAILABLE" for r in samples[-3:]), "Missing consecutive native exit observations")
        require(all(sum(r["phase"] == p for r in valid) >= 4 for p in ("idle", "receiver_hold", "route")),
                "Insufficient observations for each phase")
        require([r["phase"] for r in valid] == sorted((r["phase"] for r in valid),
                key=("idle","receiver_hold","route").index), "Phase order differs")
        valid_by_role[role] = valid
    hold = [int(r["index"]) for r in valid_by_role["receiver"] if r["phase"] == "receiver_hold" and r["state"] == "STOPPED"]
    require(len(hold) >= 4 and hold == list(range(hold[0], hold[-1] + 1)), "No continuous sampled receiver stop")
    hold_set = set(hold)
    output = {}
    for role, valid in valid_by_role.items():
        paired = [r for r in valid if int(r["index"]) in hold_set]
        require([int(r["index"]) for r in paired] == hold, "Missing paired thread samples during hold")
        if role == "receiver":
            require(all(r["state_id"] == "3" and r["thread_cpu_ns"] == paired[0]["thread_cpu_ns"] for r in paired),
                    "Stopped receiver state or CPU counter changed")
        output[role] = {phase: thread_window([r for r in valid if r["phase"] == phase]) for phase in ("idle","route")}
        output[role]["receiver_stopped"] = thread_window(paired)
    require(output["governor"]["receiver_stopped"]["tid_cpu_ms"] > 0, "No governor CPU progress during receiver hold")
    return output


def terminal_docked(trace, mission):
    """Evaluate the registered docking window directly from measured plant samples."""
    for previous, current in zip(trace, trace[1:]):
        require(all(float(previous[key]) < float(current[key]) for key in ("time_s", "host_elapsed_s")),
                "Physical sample clocks do not advance")
    for row in trace:
        require(float(row["clearance_m"]) > 0 and
                max(abs(float(row["roll_deg"])), abs(float(row["pitch_deg"]))) < 60 and
                row["line_crossing"] == row["rollover"] == "False", "Observed line crossing or rollover")
    last = trace[-1]
    docked = (0 < float(last["clearance_m"]) <= .25 and 0 <= float(last["cross_track_m"]) <= .25 and
              0 <= float(last["speed_mps"]) <= .03)
    summary = mission["terminal"]
    require(last["complete"] == str(docked) and mission["completed"] is docked and summary["complete"] is docked and
            all(float(last[key]) == summary[key] for key in ("time_s", "speed_mps", "clearance_m", "cross_track_m")),
            "Terminal summary disagrees with measured docking window or final sample")
    return docked


def producer_loss_outcome(trace, mission, receipt):
    event, = mission["termination"]
    require(event["pid"] == receipt["governor_pid"] and event["kind"] == "requested_native_route_governord_termination",
            "Missing owned moving-producer loss")
    event_index = next((i for i, row in enumerate(trace) if float(row["time_s"]) == event["active_sim_ms"] / 1000), None)
    require(event_index is not None and event_index > 0, "Termination sample missing")
    kill = trace[event_index]
    require(float(kill["speed_mps"]) == event["speed_mps"] > .5 and float(kill["lease_remaining_ms"]) > 0 and
            float(trace[event_index-1]["host_elapsed_s"]) <= event["host_elapsed_s"] <= float(kill["host_elapsed_s"]),
            "Termination does not match moving plant sample")
    first = next((i for i in range(event_index + 1, len(trace)) if trace[i]["reason"] == "HOST_EXPIRED"), None)
    require(first is not None and float(trace[first-1]["host_elapsed_s"]) < mission["host_expiry_s"] <=
            float(trace[first]["host_elapsed_s"]), "Host expiry outside observed transition")
    tail = trace[first:]
    require(len(tail) >= 8 and all(r["reason"] == "HOST_EXPIRED" and float(r["lease_remaining_ms"]) == 0 and
            float(r["target_mps"]) == 0 for r in tail), "Host brake did not retain authority until the final sample")
    require(float(tail[0]["speed_mps"]) > .5 and any(float(r["force_n"]) < -1 for r in tail) and
            all(0 <= float(r["speed_mps"]) <= .03 for r in tail[-8:]), "Missing finite braking and sustained stop")
    return dict(docked=False, kill_mps=event["speed_mps"], terminal_mps=float(tail[-1]["speed_mps"]),
                terminal_sim_s=float(tail[-1]["time_s"]), expiry_after_stop_request_host_ms=round(
                1000 * (mission["host_expiry_s"] - event["host_elapsed_s"]), 3))


def decisions(folder, mission, receipt):
    with gzip.open(folder / "packets.csv.gz", "rt", encoding="ascii", newline="") as stream:
        packets = list(csv.DictReader(stream))
    commands, states = {}, {}
    for packet in packets:
        parts = packet["datagram_ascii"].split()
        require(parts[0] == "LW2" and parts[2] == mission["run_id"], "Datagram belongs to another run")
        if parts[1] == "C" and packet["direction"] == "rx":
            commands[int(parts[3])] = parts
        if parts[1] == "S" and packet["direction"] == "tx":
            states[int(parts[3])] = parts, float(packet["host_elapsed_s"])
    with (folder / "trace.csv").open(newline="") as stream:
        trace = list(csv.DictReader(stream))
    require(len(trace) > 1, "Insufficient physical samples")
    docked = terminal_docked(trace, mission)
    kept = []
    for r in trace:
        if float(r["target_mps"]) <= 0:
            continue
        cmd = commands[int(r["command_seq"])]
        state, sent = states[int(r["source_seq"])]
        age = 1000 * (float(r["host_elapsed_s"]) - sent)
        require(cmd[4:6] == state[3:5] and r["source_seq"] == cmd[4] and r["governor_elapsed_ms"] == cmd[6] and
                0 < float(r["lease_remaining_ms"]) <= int(cmd[7]) and 0 <= age <= int(cmd[7]) + .1 and
                all(math.isclose(float(r[k]), float(cmd[n]), abs_tol=1e-10) for k,n in
                    (("target_mps",8), ("curvature_1pm",11), ("accel_command_mps2",14))) and
                r["reason"] == cmd[9] and math.isfinite(float(r["force_n"])), "Applied sample differs from wire or lease")
        kept.append((r, state))
    require(len(kept) == receipt["packet_audit"]["positive_target_samples_joined"] and kept, "Unmatched applied records")
    if mission["scenario"] == "mission":
        turns = [entry for entry in kept if entry[0]["reason"] == "TURN"]
        require(turns and docked, "Missing physical turn and docking")
        exemplar, state = min(turns, key=lambda entry: abs(float(entry[0]["time_s"]) - 3.8))
        outcome = dict(docked=True, terminal_sim_s=float(trace[-1]["time_s"]))
    else:
        require(not docked, "Producer loss unexpectedly completed the mission")
        outcome = producer_loss_outcome(trace, mission, receipt)
        request_time = mission["termination"][0]["host_elapsed_s"]
        exemplar, state = [entry for entry in kept if float(entry[0]["host_elapsed_s"]) < request_time][-1]
    exemplar = {k: exemplar[k] for k in ("time_s","source_seq","command_seq","target_mps","speed_mps","force_n","reason","lease_remaining_ms")}
    exemplar["originating_nominal_mps"] = float(state[16])
    return dict(applied_positive_records=len(kept), example=exemplar, outcome=outcome)


ROOT = Path(__file__).resolve().parents[1]
ARCHIVED_PROOF = ROOT / "results/native-recheck-20261124/proof02/proof.json"


def verify(folder, proof_path=ARCHIVED_PROOF):
    receipt = json.loads((folder / "receipt.json").read_bytes())
    rid = receipt["run_id"]
    require(re.fullmatch(r"curve-[0-9a-f]{16}", rid) and receipt["status"] == "passed" and receipt["observer_exit"] == 0 and
            receipt["invalid_pid_exit"] == 2 and receipt["guest_identity"]["system"] == "QNX", "Invalid native receipt")
    g, r = receipt["governor_pid"], receipt["receiver_pid"]
    require(g != r and min(g,r) > 1 and re.fullmatch(r"READY [0-9]+ " + rid + f" qnx-pulse governor={g} receiver={r}",
            receipt["ready_line"]) and receipt["service_wait_status"] in {143,271} and
            receipt["exit_line"] == f"LWEXIT {rid} {g} {receipt['service_wait_status']} request", "Native owner or exit mismatch")
    proof_bytes = proof_path.read_bytes()
    proof = json.loads(proof_bytes)
    require(hashlib.sha256(proof_bytes).hexdigest() == receipt["proof_sha256"] and
            proof["run_id"] == receipt["proof_run_id"] and proof["guest_identity"] == receipt["guest_identity"] and
            proof["status"] == proof["native_suite"] == "passed" and receipt["route_governord_sha256"] ==
            proof["guest_roundtrip_sha256"]["route_governord"] == proof["local_bundle_sha256"]["route_governord"],
            "Guest or deployed governor provenance mismatch")
    for name, key in (("route_observer.cpp", "observer_source_sha256_lf"),("run_route_observer.py","runner_source_sha256_lf")):
        text = (ROOT / "runtime" / name).read_bytes().replace(b"\r\n", b"\n")
        require(hashlib.sha256(text).hexdigest() == receipt[key], "Recorded observer source differs: " + name)
    for name in ("threads.csv","trace.csv","packets.csv.gz","world.sdf","mission.json"):
        require(hashlib.sha256((folder / name).read_bytes()).hexdigest() == receipt["artifacts"][name], "Digest mismatch: " + name)
    mission = json.loads((folder / "mission.json").read_bytes())
    require(mission["run_id"] == rid and mission["scenario"] == folder.name == receipt["scenario"] and
            mission["policy"] == "adaptive" and mission["profile"] == "raised_offset" and
            mission["adapter"] == "qnx-pulse" and all(mission["torque_checks"].values()), "Invalid mission identity or checks")
    require(mission["world_sha256"] == receipt["artifacts"]["world.sdf"] and
            mission["wire_capture"]["sha256"] == receipt["artifacts"]["packets.csv.gz"] and
            mission["wire_capture"]["omitted"] == 0, "Gazebo capture provenance mismatch")
    pacing = mission["physics_step_pacing"]["interval_capture"]
    require(pacing["file"] == "physics_step_timing.csv.gz" and
            hashlib.sha256((folder / pacing["file"]).read_bytes()).hexdigest() == pacing["sha256"], "Physics timing digest mismatch")
    return dict(run_id=rid, threads=probe_rows(folder, receipt), **decisions(folder, mission, receipt))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("trials", type=Path)
    p.add_argument("--proof", type=Path, default=ARCHIVED_PROOF)
    p.add_argument("--json", action="store_true")
    args = p.parse_args()
    summaries = {name: verify(args.trials / name, args.proof) for name in ("mission", "producer-loss")}
    require(len({trial["run_id"] for trial in summaries.values()}) == 2, "Duplicate run ID")
    if args.trials.resolve() == ROOT / "results/qnx-route-observer/trials":
        report = args.trials.parent
        build = json.loads((report / "build.json").read_bytes())
        require(build["exit"] == 0 and build["binary_sha256"] == build["independent_rebuild_sha256"],
                "Observer rebuild mismatch")
        for name in summaries:
            receipt = json.loads((args.trials / name / "receipt.json").read_bytes())
            require(receipt["observer_sha256"] == build["binary_sha256"] and
                    receipt["observer_source_sha256_lf"] == build["source_sha256_lf"], "Observer ELF build mismatch")
        require(summaries == json.loads((report / "audit.json").read_bytes()), "Archived summary differs from raw evidence")
    if args.json:
        print(json.dumps(summaries, indent=2))
    else:
        for name, summary in summaries.items():
            print("PASS", name, summary["run_id"], summary["applied_positive_records"], "positive-target records matched")


if __name__ == "__main__":
    main()
