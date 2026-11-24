"""Audit the first applied infeasibility flags against the archived native LW2 packets."""
import argparse
import csv
import gzip
import json
import math
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gazebo_bridge.native_replicates import observed
from runtime.target_proof import sha
from sim.parameters import SPEC

CAMPAIGN = ROOT / "results/qnx_curved_replicates"
PUBLISHED = ROOT / "results/docking_diagnostics"


def load(path):
    return json.loads(path.read_bytes())


def packet_index(folder, mission):
    states, commands, probes = {}, {}, set()
    with gzip.open(folder / "packets.csv.gz", "rt", encoding="ascii", newline="") as stream:
        count = 0
        for packet in csv.DictReader(stream):
            count += 1
            f = packet["datagram_ascii"].split()
            if f[0] != "LW2" or f[2] != mission["run_id"]:
                raise ValueError("Foreign packet in capture")
            if f[1] == "S" and packet["direction"] == "tx":
                states[int(f[3])] = f
            if f[1] == "C" and packet["direction"] == "rx":
                commands[int(f[3])] = f
            if f[1] == "P" and packet["direction"] == "rx":
                probes.add(int(f[3]))
    capture = mission["wire_capture"]
    if capture["omitted"] or count != capture["records"]:
        raise ValueError("Incomplete packet capture")
    return states, commands, probes


def describe(row, packet, profiles, mission):
    states, commands, probes = packet
    cmd = commands[int(row["command_seq"])]
    obs = states[int(row["source_seq"])]
    if (cmd[4:6] != obs[3:5] or cmd[9] != row["reason"] or cmd[15] != row["steer_reason"]
            or float(cmd[8]) != float(row["target_mps"]) or float(cmd[11]) != float(row["curvature_1pm"])
            or cmd[16] != mission["policy"] or obs[12] != mission["profile"]):
        raise ValueError("Native command and applied observation do not correlate")
    probe = int(obs[5])
    if probe not in probes:
        raise ValueError("Missing source-state probe")
    # In Service::decide both neighboring C and P use the same QNX elapsed timestamp.
    # Their counters start together and increment once per paired periodic callback.
    sensor_age_ms = max(int(obs[8]), int(obs[6]) - int(obs[7])) + int(cmd[6]) - int(commands[probe][6])
    delay = (sensor_age_ms + int(cmd[7]))/1000 + mission["control_period_s"]
    p = profiles[mission["profile"]]
    v, left, nominal = map(float, obs[14:17])
    to_turn, curvature, requested = map(float, obs[18:21])
    accel, brake = p["drive_force_n"]/p["mass_kg"], float(cmd[13])
    v_delayed = v + accel * delay
    reaction_m = v * delay + 0.5 * accel * delay**2
    stop_required = reaction_m + v_delayed**2 / (2 * brake)
    dock_short = left <= 0 or stop_required > left
    corner_speed = turn_required = None
    turn_short = False
    if curvature:
        admitted = profiles.values() if mission["policy"] == "conservative" else [p]
        edge = min(q["support_half_m"][1] + math.copysign(1., curvature)*q["com_m"][1] for q in admitted)
        height = max(q["com_m"][2] for q in admitted)
        hard_lateral = min(p["friction_mu"]*SPEC["gravity_mps2"], SPEC["gravity_mps2"]*edge/height)
        corner_speed = math.sqrt(hard_lateral/abs(curvature))
        turn_required = reaction_m + max(0., v_delayed**2 - corner_speed**2) / (2 * brake)
        turn_short = v > corner_speed + 1e-6 and (to_turn <= 0 or turn_required > to_turn)
    causes = [key for key, present in (("turn", turn_short), ("stop", dock_short)) if present]
    return dict(application_tick=int(row["tick"]), application_route_time_s=float(row["time_s"]),
                command_seq=int(cmd[3]), source_seq=int(obs[3]), source_tick=int(obs[4]),
                governor_elapsed_ms=int(cmd[6]), bounded_sensor_age_ms=sensor_age_ms, delay_s=delay,
                speed_at_source_mps=v, nominal_mps=nominal, governed_target_mps=float(cmd[8]),
                requested_curvature_1pm=requested, approved_curvature_1pm=float(cmd[11]),
                command_brake_decel_mps2=brake, assumed_reaction_travel_m=reaction_m,
                required_stop_distance_m=stop_required, remaining_stop_distance_m=left,
                required_turn_entry_distance_m=turn_required, remaining_turn_distance_m=to_turn,
                hard_corner_speed_mps=corner_speed, indicated_speed_constraints=causes,
                applied_wheel_force_n=float(row["force_n"]), sampled_roll_deg=float(row["roll_deg"]),
                sampled_pitch_deg=float(row["pitch_deg"]), sampled_wheel_gap_m=float(row["max_wheel_gap_m"]))


def analyze():
    plan = load(CAMPAIGN / "plan.json")
    profiles = {}
    for entry in plan["order"]:
        p = load(CAMPAIGN / entry["directory"] / "mission.json")["profile_parameters"]
        if profiles.setdefault(p["profile"], p) != p:
            raise ValueError("Physical parameters changed across treatments")
    runs = []
    for entry in plan["order"]:
        folder = CAMPAIGN / entry["directory"]
        verified = observed(entry, CAMPAIGN, plan["proof"])
        if not verified["verified"]:
            raise ValueError(f"Unverified native receipt for {folder.name}")
        mission = load(folder / "mission.json")
        packet = packet_index(folder, mission)
        first_speed = first_steer = None
        counts = Counter()
        with (folder / "trace.csv").open(encoding="ascii", newline="") as stream:
            for row in csv.DictReader(stream):
                speed = row["reason"] == "INFEASIBLE"
                steer = row["steer_reason"] == "STEER_REQUEST_INFEASIBLE"
                if not (speed or steer):
                    continue
                evidence = describe(row, packet, profiles, mission)
                if speed:
                    label = "+".join(evidence["indicated_speed_constraints"]) or "unresolved"
                    counts[label] += 1
                    if first_speed is None:
                        first_speed = evidence
                if steer:
                    counts["steer"] += 1
                    if first_steer is None:
                        first_steer = evidence
        if sum(counts.values()) - counts["steer"] != verified["infeasible_samples"] or counts["steer"] != verified["steer_infeasible_samples"]:
            raise ValueError("Native mission flags disagree with the trace")
        runs.append(dict(block=entry["block"], profile=entry["profile"], policy=entry["policy"],
                         scenario=entry["scenario"], run_id=verified["run_id"], receipt_sha256=verified["receipt_sha256"],
                         native_record=folder.resolve().relative_to(ROOT).as_posix()+"/native.json",
                         observed_outcome=verified["outcome"], terminal_clearance_m=verified["clearance_m"],
                         terminal_route_time_s=verified["terminal_sim_s"], applied_sample_counts=dict(counts),
                         first_speed=first_speed, first_steer=first_steer))
    return dict(schema="loadwise-docking-diagnostics/1", campaign_plan_sha256=sha(CAMPAIGN/"plan.json"), runs=runs)


def report(data):
    rows = ["# What triggered the native infeasibility flag?", "",
            "Each row joins the first applied speed flag to its originating state and QNX command. "
            "The speed cap can request braking before a turn while the dock still leaves enough distance to stop. "
            "The terminal outcome comes from subsequent physical samples.", "",
            "| Block | Payload / policy | Scenario | First applied speed flag (route s) | Cause | Stop required / available (m) | First applied steer flag (route s) | Outcome |",
            "| ---: | --- | --- | ---: | --- | ---: | ---: | --- |"]
    for r in data["runs"]:
        speed, steer = r["first_speed"], r["first_steer"]
        time_s = f"{speed['application_route_time_s']:.2f}" if speed else "—"
        cause = ("+".join(speed["indicated_speed_constraints"]) or "unresolved") if speed else "—"
        distance = f"{speed['required_stop_distance_m']:.2f} / {speed['remaining_stop_distance_m']:.2f}" if speed else "—"
        steer_s = f"{steer['application_route_time_s']:.2f}" if steer else "—"
        rows.append(f"| {r['block']} | {r['profile']} / {r['policy']} | {r['scenario']} | {time_s} | "
                    f"{cause} | {distance} | {steer_s} | [{r['observed_outcome']}](../../{r['native_record']}) |")
    rows += ["", "The host-side audit reconstructs reaction travel under continued drive acceleration and "
             "adds the distance to brake from the delayed speed at the command's returned deceleration. "
             "The turn calculation uses the unshrunk support edge, the requested route curvature and the "
             "limiting admitted profile for each policy. These distances describe the controller's assumptions. "
             "The steering flag concerns the separately requested tracking curvature.",
             "", "The LW2 probe and same-numbered command share a governor-local issue time in "
             "`Service::decide`. Only differences within that clock contribute to the age bound. First "
             "application time is the host's route simulation time after settling. [diagnostics.json](diagnostics.json) "
             "retains both IDs, physical observations, force, approved steering and per-run counts. "
             "Subsequent speed flags can have a different cause. Multiple application samples may hold the same command.",
             "", "From repository root, run `python gazebo_bridge/docking_diagnostics.py --check` using standard Python.",
             ""]
    return "\n".join(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--out", type=Path, help="Write the audit to an empty directory")
    group.add_argument("--check", action="store_true", help="Verify both published outputs from the archived packet and pose traces")
    args = parser.parse_args()
    data = analyze()
    outputs = {"diagnostics.json": json.dumps(data, indent=2, allow_nan=False)+"\n", "report.md": report(data)}
    folder = args.out or PUBLISHED
    if args.out:
        folder.mkdir(parents=True, exist_ok=True)
        if any(folder.iterdir()):
            parser.error("Use an empty output directory")
    for name, content in outputs.items():
        if args.check:
            if (folder/name).read_text(encoding="utf-8") != content:
                raise ValueError(f"{name} differs from the audited traces")
        else:
            (folder/name).write_text(content, encoding="utf-8")
    print(f"{len(data['runs'])} native mission receipts and packet captures audited.")


if __name__ == "__main__":
    main()
