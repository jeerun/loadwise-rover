"""Apply a measured downhill wheel-height input to locked or active physical struts."""
import argparse
from collections import deque
import csv
import json
import math
from pathlib import Path
import platform
import secrets
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gazebo_bridge.forklift_trial import clamp, compressed_json, digest, gz, pose_vector, write_json
from scripts.provenance import source_sha256
from sim.leveling_suspension import AXLES, PLAN, bench_sdf, road


def joint_handle(model, name, ecm):
    joint = gz.Joint(model.joint_by_name(ecm, name))
    joint.enable_position_check(ecm)
    joint.enable_velocity_check(ecm)
    return joint


def run(out, policy, step):
    plan = json.loads(PLAN.read_bytes())
    cfg = plan["inputs"]
    period = cfg["control_period_s"]
    stride = round(period/step)
    out.mkdir(parents=True, exist_ok=False)
    world = out / "world.sdf"
    world.write_bytes(bench_sdf(policy, step))
    fixture = gz.TestFixture(str(world.resolve()))
    names = ["deck","front_axle","rear_axle","front_pad","rear_pad"]
    links, pad_joints, struts = {}, {}, {}
    records, frames = [], []
    delay = deque([0.] * round(cfg["control_delay_s"]/period))
    reference = applied = 0.
    error = None
    g = cfg["gravity_mps2"]
    static_load = (cfg["deck_mass_kg"] + cfg["rigid_cargo_mass_kg"] + cfg["guide_mass_kg"])*g/2

    def update(info, ecm):
        nonlocal error, reference, applied
        if error:
            return
        try:
            n = int(info.iterations)-1
            t = n*step
            if not links:
                scene = gz.World(gz.world_entity(ecm))
                bench = gz.Model(scene.model_by_name(ecm,"bench"))
                links["deck"] = gz.Link(bench.link_by_name(ecm,"deck"))
                for tag in AXLES:
                    platform_model = gz.Model(scene.model_by_name(ecm,tag+"_platform"))
                    links[tag+"_axle"] = gz.Link(bench.link_by_name(ecm,tag+"_axle"))
                    links[tag+"_pad"] = gz.Link(platform_model.link_by_name(ecm,tag+"_pad"))
                    pad_joints[tag] = joint_handle(platform_model,"lift",ecm)
                    if policy == "active":
                        struts[tag] = joint_handle(bench,tag+"_strut",ecm)
            if not pad_joints["front"].position(ecm):
                if n>2:
                    raise RuntimeError("Missing pad joint position")
                return
            sample = n%stride == 0
            if sample:
                poses = [pose_vector(links[k],ecm) for k in names]
                if policy == "active":
                    half_difference = (poses[2][2] - poses[1][2])/2
                    bound = cfg["strut_limit_m"]
                    target = clamp(half_difference,-bound,bound)
                    delta = cfg["strut_reference_rate_mps"]*period
                    reference += clamp(target-reference,-delta,delta)
                    delay.append(reference)
                    applied = delay.popleft()
                attitude = links["deck"].world_pose(ecm).rot()
                row = dict(time_s=t, equivalent_distance_m=(t-cfg["start_s"])*cfg["speed_mps"],
                           deck_pitch_deg=math.degrees(attitude.pitch()),deck_z_m=poses[0][2],
                           front_reference_m=reference,rear_reference_m=-reference)
            for idx,tag in enumerate(AXLES):
                pad = pad_joints[tag]
                pad_ref, pad_vel = road(t,tag,cfg)
                q = pad.position(ecm)[0]
                v = pad.velocity(ecm)[0]
                pad_force = (cfg["pad_mass_kg"]+cfg["axle_mass_kg"])*g + static_load
                pad_force += cfg["pad_kp_npm"]*(pad_ref-q) + cfg["pad_kd_ns_per_m"]*(pad_vel-v)
                limit = cfg["pad_force_limit_n"]
                pad_force = clamp(pad_force,-limit,limit)
                pad.set_force(ecm,[pad_force])
                target = applied if idx==0 else -applied
                force = q_strut = v_strut = 0.
                if policy == "active":
                    strut = struts[tag]
                    q_strut = strut.position(ecm)[0]
                    v_strut = strut.velocity(ecm)[0]
                    limit = cfg["strut_force_limit_n"]
                    force = clamp(static_load+cfg["strut_kp_npm"]*(target-q_strut)-cfg["strut_kd_ns_per_m"]*v_strut,
                                  -limit,limit)
                    strut.set_force(ecm,[force])
                if sample:
                    axle_pose = poses[idx+1]
                    pad_top = poses[idx+3][2] + .02
                    observed_q = ((poses[0][0]-axle_pose[0])*math.sin(attitude.pitch())
                                 +(poses[0][2]-axle_pose[2])*math.cos(attitude.pitch())-cfg["neutral_axle_to_deck_m"])
                    for suffix,val in (
                        ("q_m",observed_q),("joint_q_m",q_strut),("joint_v_mps",v_strut),("target_m",target),
                        ("force_n",force),("pad_force_n",pad_force),("pad_top_z_m",pad_top),
                        ("pad_target_z_m",cfg["nominal_pad_top_z_m"]+pad_ref),
                        ("tire_gap_m",axle_pose[2]-cfg["tire_radius_m"]-pad_top)):
                        row[tag+"_"+suffix] = val
            if sample:
                records.append(row)
                frames.append(dict(time_s=t,poses=poses))
        except Exception as exc:
            error = exc

    fixture.on_pre_update(update)
    fixture.finalize()
    server = fixture.server()
    for _ in range(round(cfg["horizon_s"]/.1)+1):
        if not server.run(True, round(.1/step), False):
            raise RuntimeError("Gazebo stopped before the end of the road profile")
        if error:
            raise error
    records = [r for r in records if r["time_s"] <= cfg["horizon_s"]]
    frames = frames[:len(records)]
    run_id = "leveling-"+secrets.token_hex(8)
    with (out/"trace.csv").open("w",encoding="utf-8",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=records[0].keys(),lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)
    compressed_json(out/"poses.json.gz", dict(schema="loadwise-leveling-poses/1",run_id=run_id,
                    link_order=names,pose_components=["x","y","z","qx","qy","qz","qw"],frames=frames,
                    frame="world",units="m",sample_step_s=period))
    lo,hi = plan["acceptance"]["window_s"]
    common = [r for r in records if lo<=r["time_s"]<=hi]
    files = ["sim/leveling_suspension.py","gazebo_bridge/leveling_trial.py","sim/gazebo_world.py",
             "sim/forklift_world.py","gazebo_bridge/forklift_trial.py","gazebo_bridge/mission.py"]
    summary = dict(schema="loadwise-leveling-mission/1",run_id=run_id,mode=policy,step_s=step,samples=len(records),
                   producer="Windows host Python / Gazebo Sim 8 DART",host=platform.platform(),python=platform.python_version(),
                   clock="Gazebo simulation seconds",grade_rms_pitch_deg=math.sqrt(sum(r["deck_pitch_deg"]**2 for r in common)/len(common)),
                   peak_abs_pitch_deg=max(abs(r["deck_pitch_deg"]) for r in records),plan_sha256=digest(PLAN),
                   source_revision=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip(),
                   source_sha256_lf={s:source_sha256(ROOT/s) for s in files},
                   artifact_sha256={n:digest(out/n) for n in ("trace.csv","poses.json.gz","world.sdf")})
    write_json(out/"mission.json",summary)
    print(f"{policy} {step:g}s: grade RMS {summary['grade_rms_pitch_deg']:.5f} deg, peak {summary['peak_abs_pitch_deg']:.5f} deg",flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode",choices=("locked","active"),required=True)
    parser.add_argument("--step",type=float,choices=(.001,.002),required=True)
    parser.add_argument("--out",type=Path,required=True)
    opts=parser.parse_args()
    run(opts.out,opts.mode,opts.step)
