"""Join GPU requests to native packets, wheel actuation and observed poses using standard Python."""
import argparse
import gzip
import hashlib
import json
import math
import statistics
from pathlib import Path

from isaac_bridge.audit import audit, rows
from isaac_bridge.gpu_proposal import CANDIDATES, Sample, curvature, preview, reference
from sim.parameters import parameters


def evaluate(folder):
    receipt = json.loads((folder/"report.json").read_bytes())
    snapshot = folder/"probe.py.gz"
    if snapshot.is_file() and hashlib.sha256(gzip.decompress(snapshot.read_bytes())).hexdigest() != receipt["source_sha256"]:
        raise ValueError("Archived runtime source digest differs from the measured trial")
    native = audit(folder)
    native["mission_scope"] = "short GPU-proposed bend and stop"
    gpu = receipt["gpu_planner"]
    if gpu["device"] != "cuda:0" or "NVIDIA" not in gpu["device_name"] or gpu["candidates"] != CANDIDATES:
        raise ValueError("Unexpected runtime device or search configuration")
    kernel = Path(__file__).with_name("gpu_proposal_warp.py")
    if hashlib.sha256(kernel.read_bytes()).hexdigest() != gpu["kernel_sha256"]:
        raise ValueError("CUDA kernel source digest differs from the runtime receipt")
    trace = rows(folder/"trace.csv")
    proposals = rows(folder/"proposals.csv")
    packets = rows(folder/"packets.csv")
    states = {int(p[3]):p for row in packets if row["direction"] == "tx"
              and (p:=row["datagram"].split())[1] == "S"}
    observations = {int(s[4]):s for s in states.values()}
    selected = {}
    timings = []
    for p in proposals:
        tick, index = int(p["tick"]), int(p["winner"])
        state = trace[tick-1]
        if (int(state["tick"]) != tick or tick in selected or
                any(float(p[k]) != float(state[k]) for k in ("x_m", "y_m", "yaw_rad")) or
                float(p["source_wall"]) != float(state["host_s"])):
            raise ValueError("GPU input does not match the measured originating pose")
        if tick in observations and not math.isclose(float(p["speed_mps"]),float(observations[tick][14]),abs_tol=1e-9):
            raise ValueError("GPU input speed differs from its measured LW2 observation")
        local = preview(Sample(tick,float(p["source_wall"]),float(p["x_m"]),float(p["y_m"]),
                               float(p["yaw_rad"]),float(p["speed_mps"])))
        if any(not math.isclose(a,float(p[b]),abs_tol=1e-9) for a,b in zip(local,
                            ("waypoint_forward_m","waypoint_left_m","preview_m","progress_m"))):
            raise ValueError("GPU preview does not correspond to the sensed runway pose")
        idx, costs = reference(*local[:3])
        if not 0 <= index < CANDIDATES or (idx != index and costs[index]-costs[idx] > 2e-7):
            raise ValueError("GPU winner is inconsistent with independent CPU arc integration")
        if not math.isclose(float(p["squared_error_m2"]), costs[index], abs_tol=1e-5) or curvature(index) != float(p["curvature_per_m"]):
            raise ValueError("CUDA cost or curvature differs from CPU quadrature")
        selected[tick] = p
        timings.append(float(p["dispatch_readback_us"]))
    if not timings:
        raise ValueError("No executed CUDA proposals")
    commands = {int(p[3]):p for row in packets if row["direction"] == "rx"
                and (p:=row["datagram"].split())[1] == "C"}
    constrained_speed = constrained_steer = active = 0
    example = None
    hx,hy=parameters(receipt["profile"])["support_half_m"]
    for row in trace:
        native_curvature = float(row["approved_curvature_per_m"])
        if row["reason"].startswith("HOST_") or row["reason"] == "NO_COMMAND":
            if native_curvature != 0:
                raise ValueError("Host fallback retained a steering command")
            continue
        packet = commands[int(row["command_seq"])]
        state = states[int(row["source_sample"])]
        observation = trace[int(state[4])-1]
        if not math.isclose(native_curvature,float(packet[11]),abs_tol=1e-9):
            raise ValueError("Applied steering did not come from native QNX")
        request = float(state[-2])
        if float(state[16]) > 0:
            plan = selected[int(observation["gpu_source_tick"])]
            age = float(observation["host_s"])-float(plan["source_wall"])
            if not -1e-9 <= age <= gpu["source_limit_s"]+1e-8:
                raise ValueError("Applied proposal passed its source-age limit")
            if not (math.isclose(float(plan["curvature_per_m"]),request,abs_tol=1e-9) and
                    math.isclose(request,float(observation["requested_curvature_per_m"]),abs_tol=1e-9)):
                raise ValueError("Sent native request differs from CUDA result for its source")
            if abs(native_curvature) > abs(request)+1e-9 or native_curvature*request < 0:
                raise ValueError("Native command increases or reverses requested curvature")
            active += 1
            constrained_speed += int(float(state[16])-float(packet[8]) > 0.10 and float(packet[8])>0)
            constrained_steer += int(abs(request)-abs(native_curvature) > 0.05 and abs(native_curvature)>0)
            reduction = abs(request)-abs(native_curvature)
            if (float(packet[8]) > 0 and abs(native_curvature) > 0 and
                    abs(float(row["wheel_torque_Nm"])) > 0.001 and
                    (example is None or reduction > example["curvature_reduction_per_m"])):
                example = {"gpu_source_tick":int(plan["tick"]), "gpu_winner_index":int(plan["winner"]),
                           "observation_tick":int(state[4]), "source_sample":int(state[3]),
                           "native_command_seq":int(packet[3]), "actuator_tick":int(row["tick"]),
                           "actuator_sim_s":float(row["sim_s"]), "requested_speed_mps":float(state[16]),
                           "approved_speed_mps":float(packet[8]), "requested_curvature_per_m":request,
                           "approved_curvature_per_m":native_curvature, "curvature_reduction_per_m":reduction,
                           "native_speed_reason":packet[9], "native_steer_reason":packet[15],
                           "actual_forward_mps_before_step":float(row["forward_mps"]),
                           "applied_torque_per_wheel_Nm":float(row["wheel_torque_Nm"]),
                           "fl_target_rad":float(row["steer_target_rad_fl"]),
                           "fl_measured_rad_after_step":float(row["post_steer_rad_fl"])}
        for corner,a,b in (("fl",hx,hy),("fr",hx,-hy),("rl",-hx,hy),("rr",-hx,-hy)):
            if not math.isclose(math.atan2(native_curvature*a,1-native_curvature*b),
                                float(row["steer_target_rad_"+corner]),abs_tol=1e-8):
                raise ValueError("Wheel targets do not implement the approved native curvature")
    if not active or not constrained_speed or receipt["status"] != "PASS":
        raise ValueError("Missing measured native intervention or motion")
    timings.sort()
    cruise = [r for r in trace if 0.60 <= float(r["sim_s"]) < 1.85]
    first_motion = next(i for i,r in enumerate(cruise) if float(r["target_mps"]) > 0)
    interrupted = next((r for r in cruise[first_motion:] if float(r["target_mps"]) == 0), None)
    scheduled = dict(requested_stop_sim_s=1.85, last_cruise_sample_sim_s=float(cruise[-1]["sim_s"]),
                     first_motion_approval_sim_s=float(cruise[first_motion]["sim_s"]),
                     first_early_zero_sim_s=float(interrupted["sim_s"]) if interrupted else None,
                     first_early_zero_reason=interrupted["reason"] if interrupted else None,
                     reached_scheduled_brake=interrupted is None and receipt["checks"]["bounded_brake"])
    stop = None
    if "planner_stop" in receipt:
        fault = receipt["planner_stop"]
        after = [r for r in trace if float(r["sim_s"]) >= fault["sim_s"]]
        expired = next(r for r in after if r["reason"] in {"INVALID","STALE_PLANNER"} and float(r["wheel_torque_Nm"])<0)
        stop = dict(event=fault["kind"], shutdown_sim_s=fault["sim_s"], shutdown_forward_mps=fault["forward_mps"],
                    first_native_stop_sim_s=float(expired["sim_s"]), first_native_reason=expired["reason"],
                    first_native_stop_effort_Nm=float(expired["wheel_torque_Nm"]), final_speed_mps=receipt["final_speed_mps"],
                    post_shutdown_physics_steps=round((3.3-fault["sim_s"])/receipt["dt"]))
    return {"status":"PASS", "mode":"CUDA proposal / QNX final command / CPU PhysX", "example":example,
            "scheduled_cruise":scheduled, "worker_shutdown":stop,
            "run_id":receipt["run_id"], "device":gpu["device_name"], "warp":gpu["warp_version"],
            "candidates_per_proposal":CANDIDATES, "cpu_checked_proposals":len(timings),
            "applied_active_rows_joined_to_gpu_and_qnx":active,
            "native_speed_reductions_over_0p10_mps":constrained_speed,
            "native_curvature_reductions_over_0p05_per_m":constrained_steer,
            "measured_yaw_change_rad":float(trace[-1]["yaw_rad"])-float(trace[0]["yaw_rad"]),
            "measured_lateral_displacement_m":float(trace[-1]["y_m"])-float(trace[0]["y_m"]),
            "dispatch_readback_us":{"p50":statistics.median(timings), "p95":timings[math.ceil(.95*len(timings))-1],
                                    "max":timings[-1]}, "native_evidence":native,
            "input_sha256":{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.iterdir()
                            if p.name=="report.json" or ".csv" in p.suffixes}}


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trial", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args=parser.parse_args()
    result=evaluate(args.trial)
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n", encoding="utf-8")
    print(result["run_id"], result["status"], result["cpu_checked_proposals"], "CUDA proposals checked")
