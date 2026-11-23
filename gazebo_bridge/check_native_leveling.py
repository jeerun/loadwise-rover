"""Audit QNX axle references and measure the native active / host locked descent from world poses."""
import argparse
from bisect import bisect_left
import csv
import gzip
import json
import math
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gazebo_bridge.check_leveling import digest, require
from scripts.provenance import source_sha256
from scripts.evidence_compare import check_record

RESULTS = ROOT / "results"
PRIMARY = RESULTS / "leveling-native"
LOCKED = RESULTS / "leveling-drive-approach"
OUTPUT = PRIMARY / "comparison.json"
TAGS = ("front", "rear")


def near(a, b, tolerance=1e-10):
    return abs(a-b) <= tolerance


def inputs(folder):
    mission = json.loads((folder/"mission.json").read_bytes())
    for name in ("world.sdf", "trace.csv", "poses.json.gz"):
        require(digest(folder/name) == mission["artifact_sha256"][name], "Motion fingerprint: " + name)
    archive = json.loads(gzip.decompress((folder/"poses.json.gz").read_bytes()))
    with (folder/"trace.csv").open(newline="", encoding="utf-8") as f:
        trace = [{k:float(v) for k,v in row.items()} for row in csv.DictReader(f)]
    require(len(trace) == len(archive["frames"]) == mission["samples"], "Physics sample count")
    require(archive["run_id"] == mission["run_id"] and mission["outcome"] == "docked", "Motion manifest")
    require(archive["frame"] == "world" and archive["pose_components"] == ["x","y","z","qx","qy","qz","qw"], "Pose convention")
    indices = {name:i for i,name in enumerate(archive["link_order"])}
    return mission, archive["frames"], indices, trace


def native_commands(folder, mission, frames, indices, trace, cfg):
    receipt = json.loads((folder/"native.json").read_bytes())
    require(receipt["status"] == "completed" and receipt["run_id"] == mission["run_id"], "Native receipt")
    require(receipt["guest_identity"]["system"] == "QNX" and receipt["guest_identity"]["release"] == "8.0.0"
            and receipt["guest_identity"]["processor"] == "x86_64" and receipt["guest_process"] > 0, "Target identity")
    require(receipt["build"]["binary_sha256"] == receipt["downloaded_guest_elf_sha256"] and
            receipt["build"]["target"] == "gcc_ntox86_64" and
            receipt["build"]["source_lf_sha256"] == source_sha256(ROOT/"runtime/axle_reference.cpp"), "Deployed executable binding")
    expected_artifacts = {"motion/world.sdf", "motion/trace.csv", "motion/poses.json.gz", "motion/mission.json", "exchange.jsonl.gz"}
    require(set(receipt["artifact_sha256"]) == expected_artifacts, "Native artifacts")
    for name in expected_artifacts:
        require(digest(folder/name) == receipt["artifact_sha256"][name], "Native fingerprint: " + name)
    require(receipt["proof_sha256"] == digest(RESULTS/"qnx_native/trial04/proof.json"), "Native proof binding")
    require(receipt["adapter_lf_sha256"] == source_sha256(ROOT/"runtime/leveling_qnx.py"), "Native adapter binding")
    require("QNX" in mission["producer"] and mission["approach"] == "distance", "Control attribution")
    with gzip.open(folder/"exchange.jsonl.gz", "rt", encoding="ascii") as f:
        journal = [json.loads(line) for line in f]
    require(len(journal) == len(frames) == receipt["samples"], "All exchange samples")
    hold = round(cfg["control_delay_s"]/cfg["control_period_s"])
    require(hold == receipt["actuator_delay_samples"], "Declared command delay")
    limit = cfg["strut_limit_m"]
    increment = cfg["strut_reference_rate_mps"]*cfg["control_period_s"]
    issued = [0.] * hold
    largest_error = 0.
    for tick,(msg,frame,row) in enumerate(zip(journal,frames,trace), 1):
        tag,seq,zf,zr = msg["request"].split()
        reply,reply_tick,sf,sr = msg["reply"].split()
        require(tag == "LWAXLE1" and reply == "LWEXT1" and seq == reply_tick == str(tick), "Wire order")
        require(msg["host_roundtrip_ns"] > 0, "Missing host response interval")
        front_z,rear_z = (frame["poses"][indices[k+"_axle"]][2] for k in TAGS)
        require(near(float(zf),front_z) and near(float(zr),rear_z), "Observation differs from physical axle position")
        # Reconstruct the nearest legal reference in the intersection of travel and slew bounds.
        last = issued[-1]
        target = .5*(rear_z-front_z)
        expected = min(min(limit,last+increment), max(max(-limit,last-increment),target))
        front,rear = float(sf),float(sr)
        require(math.isfinite(front) and near(front,expected) and near(rear,-expected), "Native references differ from bounded law")
        largest_error = max(largest_error, abs(front-expected), abs(rear+expected))
        for axis,sign in zip(TAGS,(1,-1)):
            require(near(row[axis+"_reference_m"],sign*front) and near(row[axis+"_target_m"],sign*issued[-hold]),
                    "Host reference or applied delay differs from native reply")
        issued.append(front)
    return {"native_replies": len(journal), "max_reference_reconstruction_error_m": largest_error,
            "delay_simulation_samples": hold, "binary_sha256": receipt["build"]["binary_sha256"],
            "receipt_sha256": digest(folder/"native.json"), "target": receipt["guest_identity"],
            "guest_process_pid": receipt["guest_process"]}


def physical_metrics(mission, frames, indices, trace, plan, cfg, locations):
    route = plan["route"]
    criteria = plan["acceptance"]
    samples = []
    centers = []
    times = []
    end_of_ramp = None
    for tick,(frame,row) in enumerate(zip(frames,trace), 1):
        t = frame["time_s"]
        require(near(t,row["time_s"]) and near(t,tick*route["control_period_s"]), "Physical clock")
        deck = frame["poses"][indices["deck"]]
        x,y,z,qx,qy,qz,qw = deck
        require(near(sum(a*a for a in deck[3:]),1), "Deck orientation normalization")
        forward = (1-2*(qy*qy+qz*qz), 2*(qx*qy+qw*qz), 2*(qx*qz-qw*qy))
        up = (2*(qx*qz+qw*qy), 2*(qy*qz-qw*qx), 1-2*(qx*qx+qy*qy))
        pitch = math.degrees(math.atan2(-forward[2], math.hypot(*forward[:2])))
        yaw = math.degrees(math.atan2(forward[1],forward[0]))
        sample = dict(x_m=x,pitch_deg=pitch)
        for axis in TAGS:
            axle = frame["poses"][indices[axis+"_axle"]]
            travel = sum((a-b)*v for a,b,v in zip(deck[:3],axle[:3],up))-cfg["neutral_axle_to_deck_m"]
            require(near(travel,row[axis+"_joint_q_m"],.0001), "Arm movement disagrees with physical joint")
            sample[axis+"_travel_m"] = travel
        if end_of_ramp is None and all(frame["poses"][indices["wheel_"+j]][0] > route["exit_x_m"] for j in ("fl","fr","rl","rr")):
            end_of_ramp = t
        samples.append(sample)
        centers.append((x,y,z,yaw))
        times.append(t)
    # Use monotonic first-pass positions, so startup jitter cannot create a second bracket.
    forward = []
    for sample in samples:
        if not forward or sample["x_m"] > forward[-1]["x_m"]:
            forward.append(sample)
    xs = [s["x_m"] for s in forward]
    grid = []
    for x in locations:
        i = bisect_left(xs,x)
        require(0 < i < len(xs), "Incomplete descent station coverage")
        a,b = forward[i-1],forward[i]
        w = (x-a["x_m"])/(b["x_m"]-a["x_m"])
        grid.append({k:a[k]*(1-w)+b[k]*w for k in ("pitch_deg","front_travel_m","rear_travel_m")})
    # A centered difference estimates sampled center speed while decelerating. At the
    # last frame use a second-order backward derivative, which shares its time origin.
    dt = route["control_period_s"]
    dock_count = 0
    observed_speed = 0.
    for i in range(1,len(centers)):
        if i+1<len(centers):
            velocity = [(centers[i+1][j]-centers[i-1][j])/(2*dt) for j in range(3)]
        else:
            velocity = [(3*centers[i][j]-4*centers[i-1][j]+centers[i-2][j])/(2*dt) for j in range(3)]
        observed_speed = math.sqrt(sum(v*v for v in velocity))
        x,y,_,yaw = centers[i]
        dock = (abs(x-route["dock_target_x_m"]) <= route["dock_tolerance_x_m"] and abs(y)<=route["dock_tolerance_y_m"]
                and abs(yaw)<=criteria["dock_max_yaw_deg"] and observed_speed<=criteria["dock_max_speed_mps"])
        dock_count = dock_count+1 if dock else 0
    require(dock_count >= round(criteria["dock_dwell_s"]/dt) and end_of_ramp is not None, "Pose-only docking or descent check")
    return dict(run_id=mission["run_id"], sample_count=len(frames), completed_descent_s=end_of_ramp,
                grade_rms_pitch_deg=math.sqrt(statistics.mean(r["pitch_deg"]**2 for r in grid)),
                peak_route_abs_pitch_deg=max(abs(r["pitch_deg"]) for r in samples),
                grade_mean_front_travel_m=statistics.mean(r["front_travel_m"] for r in grid),
                grade_mean_rear_travel_m=statistics.mean(r["rear_travel_m"] for r in grid),
                terminal_sim_s=times[-1], terminal_residual_to_center_m=route["dock_target_x_m"]-centers[-1][0],
                terminal_pose_speed_mps=observed_speed, terminal_reported_speed_mps=trace[-1]["speed_mps"],
                pose_only_terminal_dock_samples=dock_count), grid


def rounded(obj):
    if isinstance(obj,dict):
        return {k:rounded(v) for k,v in obj.items()}
    if isinstance(obj,list):
        return [rounded(v) for v in obj]
    return round(obj,10) if isinstance(obj,float) else obj


def compare():
    plan = json.loads((RESULTS/"leveling-drive/plan.json").read_bytes())
    cfg = json.loads((RESULTS/"leveling-study/plan.json").read_bytes())["inputs"]
    start,end,delta = plan["acceptance"]["grade_grid_from_to_increment_m"]
    locations = [start+i*delta for i in range(1+round((end-start)/delta))]
    report = dict(schema="loadwise-native-leveling-comparison/1", stations_x_m=locations, pairs={})
    for name,folder,step in (("2ms",PRIMARY,.002),("1ms",RESULTS/"leveling-native-1ms",.001)):
        measured = {}
        station_values = {}
        for policy,motion in (("host_locked",LOCKED/("locked-"+name)),("native_active",folder/"motion")):
            mission,frames,indices,trace = inputs(motion)
            require(mission["step_s"] == step and mission["plan_sha256"] == digest(RESULTS/"leveling-drive/plan.json"), "Matched solver step or plan")
            require(mission["mechanism_plan_sha256"] == digest(RESULTS/"leveling-study/plan.json") and
                    mission["approach_plan_sha256"] == digest(LOCKED/"plan.json"), "Matched mechanism and approach")
            require(mission["mode"] == ("locked" if policy=="host_locked" else "active"), "Mechanism identity")
            metrics,grid = physical_metrics(mission,frames,indices,trace,plan,cfg,locations)
            if policy=="native_active":
                require(digest(motion/"world.sdf") == digest(LOCKED/("active-"+name)/"world.sdf"), "Matched active collision world")
                metrics.update(native_commands(folder,mission,frames,indices,trace,cfg))
            measured[policy] = metrics
            station_values[policy] = grid
        measured["grade_rms_reduction_fraction"] = 1-measured["native_active"]["grade_rms_pitch_deg"]/measured["host_locked"]["grade_rms_pitch_deg"]
        measured["station_values"] = station_values
        report["pairs"][name] = measured
    unique = {result[policy]["run_id"] for result in report["pairs"].values() for policy in ("host_locked","native_active")}
    require(len(unique)==4, "Use four distinct physical runs")
    return rounded(report)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check",action="store_true")
    args=parser.parse_args()
    result=compare()
    if args.check:
        check_record(json.loads(OUTPUT.read_bytes()), result)
    else:
        OUTPUT.write_bytes((json.dumps(result,indent=2,allow_nan=False)+"\n").encode())
    print("Verified two QNX runs, two host locked controls, 41 stations and both delayed actuator references.")
