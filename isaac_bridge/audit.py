"""Audit saved Isaac PhysX and native LW2 trials without Isaac, NumPy, a GPU, or QNX."""
import argparse
import csv
import gzip
import json
import math
from pathlib import Path

from sim.parameters import SPEC, parameters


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


def audit(folder):
    report = json.loads((folder/"report.json").read_bytes())
    trace = rows(folder/"trace.csv")
    if len(trace) != len({int(row["tick"]) for row in trace}) or len(trace) != round(3.3/report["sample_period_s"]):
        raise ValueError("Missing or repeated physical sample")
    assembly = measured_assembly(report)
    if not assembly["within_2e-6_absolute_SI"]:
        raise ValueError("Instantiated aggregate departs from canonical profile")
    result = {"run_id":report["run_id"], "status":report["status"], "trace_samples":len(trace),
              "mode":report["mode"], "dt_s":report["engine_dt_s"], "rtf":report["measured_rtf"],
              "assembly":assembly, "mission_scope":"straight feasibility runway"}
    if report["mode"] != "native QNX":
        return result
    sent, returned = {}, {}
    for packet in rows(folder/"packets.csv"):
        fields = packet["datagram"].split()
        if fields[:1] != ["LW2"] or fields[2] != report["run_id"]:
            raise ValueError("Wrong protocol/session in packet evidence")
        if packet["direction"] == "tx" and fields[1] == "S":
            sent[int(fields[3])] = int(fields[4])
        if packet["direction"] == "rx" and fields[1] == "C":
            returned[int(fields[3])] = fields
    positive = [row for row in trace if float(row["target_mps"]) > 0]
    if not positive:
        raise ValueError("No positive applied commands")
    for row in positive:
        seq, cid = int(row["source_sample"]), int(row["command_seq"])
        packet = returned[cid]
        if (sent[seq] != int(packet[5]) or seq != int(packet[4]) or
                not math.isclose(float(row["target_mps"]), float(packet[8]), abs_tol=1e-9)):
            raise ValueError("Command/source-state/approved-target mismatch")
    result.update(positive_target_samples_joined=len(positive), unique_received_command_ids=len(returned),
                  joined_positive_torque_samples=sum(float(r["wheel_torque_Nm"]) > 0 for r in positive),
                  native_sha256=report["qnx_sha256"], native_revision=report["qnx_build_revision"])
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
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    results = [audit(t) for t in args.trials]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(results, indent=2, allow_nan=False)+"\n", encoding="utf-8")
    for result in results:
        print(result["run_id"], result["status"], result["trace_samples"], result.get("positive_target_samples_joined", 0))
