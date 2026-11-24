"""Audit saved Isaac PhysX and native LW2 trials without Isaac, NumPy, a GPU, or QNX."""
import argparse
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path

from sim.parameters import SPEC, parameters

DEFAULT_PROOF = Path(__file__).resolve().parents[1]/"results/native-recheck-20261124/proof01/proof.json"
DEFAULT_STAGES = Path(__file__).resolve().parents[1]/"results/isaac-feasibility"


def rows(path):
    if path.is_file():
        with path.open(encoding="utf-8", newline="") as stream:
            return list(csv.DictReader(stream))
    with gzip.open(path.with_suffix(".csv.gz"), "rt", encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def measured_assembly(report):
    nominal = parameters(report["profile"])
    hx, hy = nominal["support_half_m"]
    masses = report["instantiated_mass_kg"][0]
    centers = []
    for link, local_com in zip(report["body_names"], report["instantiated_link_com_m"][0], strict=True):
        if link == "base":
            origin = (0., 0., 0.)
        else:
            _, corner = link.split("_")
            origin = (hx if corner[0] == "f" else -hx, hy if corner[1] == "l" else -hy, SPEC["wheel_radius_m"])
        centers.append([a+b for a,b in zip(origin, local_com)])
    mass = sum(masses)
    com = [sum(m*c[j] for m,c in zip(masses, centers)) / mass for j in range(3)]
    tensor = [[0.0]*3 for _ in range(3)]
    for m, c, inertia in zip(masses, centers, report["instantiated_link_inertias"][0], strict=True):
        r = [c[i] - com[i] for i in range(3)]
        for i in range(3):
            for j in range(3):
                tensor[i][j] += inertia[3*i+j] + m*((sum(x*x for x in r) if i == j else 0.0)-r[i]*r[j])
    errors = [abs(mass-nominal["mass_kg"]), *(abs(c-t) for c,t in zip(com,nominal["com_m"])),
              *(abs(tensor[i][j]-nominal["inertia_kg_m2"][i][j]) for i in range(3) for j in range(3))]
    return {"mass_kg":mass, "com_m_at_reset":com, "inertia_kg_m2_at_reset":tensor,
            "source":"PhysX tensor link masses, local COM and inertia composed at the declared reset joint positions",
            "within_2e-6_absolute_SI":max(errors) <= 2e-6}


def join_native_samples(trace, datagrams, report, mass):
    states, commands = {}, {}
    last_packet_wall = -1.
    for packet in datagrams:
        fields = packet["datagram"].split()
        wall = float(packet["host_s"])
        if (len(fields) < 3 or fields[0] != "LW2" or fields[2] != report["run_id"] or
                not math.isfinite(wall) or wall < last_packet_wall):
            raise ValueError("Invalid packet chronology or protocol/session")
        last_packet_wall = wall
        if (packet["direction"], fields[1]) == ("tx", "S"):
            index = states
        elif (packet["direction"], fields[1]) == ("rx", "C"):
            index = commands
        else:
            continue
        seq = int(fields[3])
        if seq in index and index[seq][1] != fields:
            raise ValueError("Conflicting duplicate packet ID")
        index.setdefault(seq, (wall, fields))

    joins = positive = powered = fallback = 0
    radius = SPEC["wheel_radius_m"]
    prev_source = prev_command = 0
    for i,row in enumerate(trace):
        reason = row["reason"]
        effort, target = float(row["wheel_torque_Nm"]), float(row["target_mps"])
        forward = float(row["forward_mps"])
        source_id, command_id = int(row["source_sample"]), int(row["command_seq"])
        if source_id < prev_source or command_id < prev_command:
            raise ValueError("Command/source-state sequence went backwards")
        prev_source, prev_command = source_id, command_id
        next_wall = float(trace[i+1]["host_s"]) if i+1 < len(trace) else report["elapsed_wall_s"]
        if reason in {"HOST_EXPIRED", "HOST_REARM", "NO_COMMAND"}:
            if (target != 0 or effort*forward > 1e-8 or
                    abs(effort) > min(2*mass,SPEC["brake_force_n"])*radius/4 + 1e-7):
                raise ValueError("Host fallback must request zero and apply bounded opposing torque")
            if reason == "HOST_EXPIRED" and command_id:
                if source_id not in states or command_id not in commands:
                    raise ValueError("Host expiry has no previous command/source-state")
                origin_tick = int(states[source_id][1][4])
                if not 1 <= origin_tick <= len(trace) or float(trace[origin_tick-1]["host_s"])+0.100 > next_wall+1e-8:
                    raise ValueError("Host expiry precedes the originating observation's lease boundary")
            fallback += 1
            continue
        if command_id not in commands or source_id not in states:
            raise ValueError("Missing command/source-state packet")
        tx_wall, state = states[source_id]
        rx_wall, command = commands[command_id]
        # Acquisition precedes the nonblocking receive, so a command may arrive
        # after this row's observation time. The next acquisition bounds application.
        if (int(state[4]) != int(command[5]) or source_id != int(command[4]) or
                int(command[5]) > int(row["tick"]) or tx_wall > rx_wall or rx_wall > next_wall or
                command[9] != reason or not math.isclose(target, float(command[8]), abs_tol=1e-9)):
            raise ValueError("Command/source-state/approved-target mismatch")
        approved = float(command[14])
        if (not math.isfinite(approved) or effort * approved < -1e-9 or
                abs(effort) > abs(approved)*mass*radius/4 + 1e-7):
            raise ValueError("Applied wheel torque exceeds or opposes the received acceleration")
        joins += 1
        positive += int(target > 0)
        powered += int(target > 0 and effort > 0)
    if not powered:
        raise ValueError("No native positive torque was applied")
    return {"native_owned_samples_joined":joins, "host_fallback_samples":fallback,
            "positive_target_samples_joined":positive, "unique_received_command_ids":len(commands),
            "joined_positive_torque_samples":powered}


def audit(folder, proof_path=DEFAULT_PROOF, stage_directory=DEFAULT_STAGES):
    report = json.loads((folder/"report.json").read_bytes())
    stage = next((p for p in stage_directory.glob("*.usda")
                  if hashlib.sha256(p.read_bytes()).hexdigest() == report["stage_sha256"]), None)
    if stage is None:
        raise ValueError("Stage digest does not match an archived USD asset")
    trace = rows(folder/"trace.csv")
    if not all(math.isfinite(float(value)) for row in trace for key,value in row.items() if key != "reason"):
        raise ValueError("Non-finite physical trace value")
    if ([int(r["tick"]) for r in trace] != list(range(1, len(trace)+1)) or
            len(trace) != round(3.3/report["sample_period_s"])):
        raise ValueError("Missing or repeated physical sample")
    assembly = measured_assembly(report)
    if not assembly["within_2e-6_absolute_SI"]:
        raise ValueError("Instantiated aggregate departs from canonical profile")
    result = {"run_id":report["run_id"], "status":report["status"], "trace_samples":len(trace),
              "mode":report["mode"], "dt_s":report["engine_dt_s"], "rtf":report["measured_rtf"],
              "assembly":assembly, "matched_stage":stage.name, "mission_scope":"straight feasibility runway"}
    if report.get("requested_curvature_per_m"):
        start = next(row for row in trace if float(row["sim_s"]) >= 0.45)
        result.update(mission_scope="open-loop signed steering calibration",
                      measured_yaw_change_rad=float(trace[-1]["yaw_rad"])-float(start["yaw_rad"]),
                      measured_lateral_displacement_m=float(trace[-1]["y_m"])-float(start["y_m"]))
    if report["mode"] != "native QNX":
        return result
    proof = json.loads(proof_path.read_bytes())
    if (proof.get("status") != "passed" or proof.get("native_suite") != "passed" or
            proof.get("guest_roundtrip_sha256", {}).get("route_governord") != report["qnx_sha256"] or
            proof.get("local_bundle_sha256", {}).get("route_governord") != report["qnx_sha256"] or
            proof.get("guest_identity") != report["guest_identity"] or
            proof.get("build_revision_declared") != report["qnx_build_revision"]):
        raise ValueError("Native run does not match the passed target proof")
    result.update(join_native_samples(trace, rows(folder/"packets.csv"), report, assembly["mass_kg"]))
    result.update(native_sha256=report["qnx_sha256"], native_revision=report["qnx_build_revision"],
                  matched_native_proof=proof["run_id"])
    fault = report.get("termination")
    if fault:
        index = next(i for i,row in enumerate(trace) if float(row["sim_s"]) >= fault["sim_s"])
        remaining = trace[index:]
        expiry = next(r for r in remaining if r["reason"] == "HOST_EXPIRED" and float(r["wheel_torque_Nm"]) < 0)
        stop = next(remaining[i] for i in range(len(remaining)-9)
                    if all(abs(float(r["forward_mps"])) < 0.05 for r in remaining[i:i+10]))
        result["fault_response"] = {"service_exit":report["native_exit"], "termination_sim_s":fault["sim_s"],
            "expiry_brake_sim_s":float(expiry["sim_s"]),
            "observation_to_expiry_brake_host_ms":1000*(float(expiry["host_s"])-float(remaining[0]["host_s"])),
            "forward_mps_at_request":fault["speed_mps"], "ten_reading_stop_start_sim_s":float(stop["sim_s"]),
            "distance_x_from_request_to_stop_m":float(stop["x_m"])-float(remaining[0]["x_m"]),
            "post_request_sim_steps":round((3.3-fault["sim_s"])/report["engine_dt_s"])}
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trials", nargs="+", type=Path)
    parser.add_argument("--proof", type=Path, default=DEFAULT_PROOF, help="Native target proof for the selected trials")
    parser.add_argument("--stage-dir", type=Path, default=DEFAULT_STAGES, help="Directory containing the trial USD stages")
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    results = [audit(t, args.proof, args.stage_dir) for t in args.trials]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(results, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    for result in results:
        print(result["run_id"], result["status"], result["trace_samples"], result.get("positive_target_samples_joined", 0))
