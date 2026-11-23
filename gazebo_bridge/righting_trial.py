"""Measure front and back self-righting with a settled fall, passive control and trace receipts."""
import argparse
import csv
import json
import math
import os
import secrets
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gazebo_bridge.balance_trial import gains
from gazebo_bridge.crossing_contacts import ContactRecorder
from gazebo_bridge.crossing_trial import collision_names
from gazebo_bridge.forklift_trial import compressed_json, digest, gz, pose_vector, write_json
from gazebo_bridge.leveling_trial import joint_handle
from scripts.provenance import source_sha256
from sim.balancing_scout import PLAN as BASE
from sim.scout_righting import PLAN, make_world


def bound(v, limit):
    return min(limit, max(-limit, v))


def up_vector(p):
    _, _, _, x, y, z, w = p
    return (2*(x*z-w*y), 2*(y*z+w*x), 1-2*(x*x+y*y))


def run(mode, direction, step, out, plan_path):
    plan = json.loads(plan_path.read_bytes())
    base = json.loads(BASE.read_bytes())
    g, servo, gate = plan["geometry"], plan["servo"], plan["gate"]
    chassis = base["geometry"]
    signs = 1 if direction == "front" else -1
    K = gains(base)
    stride = round(plan["control_s"]/step)
    out.mkdir(parents=True, exist_ok=False)
    world = out/"world.sdf"
    world.write_bytes(make_world(step, direction, plan))
    os.environ["GZ_PARTITION"] = "righting-"+secrets.token_hex(8)
    recorder = ContactRecorder()
    fixture = gz.TestFixture(str(world.resolve()))
    links, joints = {}, {}
    sides = ("left", "right")
    names = ("body", "left", "right", "left_lever", "right_lever")
    phase, command, wheel, xref = "fall", 0., 0., 0.
    rest_ticks = upright_ticks = 0
    events = dict.fromkeys(("settled_s", "wheel_catch_s", "recovered_s"))
    rows, frames = [], []
    error = None

    def observe(info, ecm):
        nonlocal phase, command, wheel, xref, rest_ticks, upright_ticks, error
        if error:
            return
        try:
            n = int(info.iterations)-1
            t = n*step
            if not links:
                scene = gz.World(gz.world_entity(ecm))
                model = gz.Model(scene.model_by_name(ecm, "balance_scout"))
                for name in names:
                    links[name] = gz.Link(model.link_by_name(ecm, name))
                    links[name].enable_velocity_checks(ecm)
                for name in ("left_drive", "right_drive", "left_hinge", "right_hinge"):
                    joints[name] = joint_handle(model, name, ecm)
                recorder.entities = collision_names(ecm, scene, world)
            if not joints["left_hinge"].velocity(ecm):
                if n > 3:
                    raise RuntimeError("Missing joint feedback")
                return
            angles = [joints[k+"_hinge"].position(ecm)[0] for k in sides]
            rates = [joints[k+"_hinge"].velocity(ecm)[0] for k in sides]
            if n % stride == 0:
                poses = [pose_vector(links[k], ecm) for k in names]
                body = poses[0]
                up = up_vector(body)
                pitch = math.atan2(-up[0], up[2])
                deg = math.degrees(pitch)
                omega = links["body"].world_angular_velocity(ecm).y()
                x = (poses[1][0]+poses[2][0])/2
                v = sum(links[k].world_linear_velocity(ecm).x() for k in sides)/2
                tire = [p[2]-chassis["wheel_radius_m"] for p in poses[1:3]]
                shell = body[2]+up[2]*chassis["com_above_axle_m"]-sum(abs(a)*b/2 for a,b in zip(up,chassis["body_size_m"]))
                pads = [p[2]+g["arm_length_m"]*up_vector(p)[2]-g["tip_radius_m"] for p in poses[3:]]
                dt = plan["control_s"]
                resting = abs(deg)>=gate["fallen_deg"] and abs(omega)<=gate["rest_rate_radps"] and shell<=gate["rest_gap_m"]
                rest_ticks = rest_ticks+1 if resting else 0
                if phase == "fall" and t>=gate["earliest_s"] and rest_ticks>=math.ceil(gate["rest_dwell_s"]/dt)+1:
                    events["settled_s"] = t
                    xref = x
                    phase = "deploy" if mode == "active" else "wheel_only"
                if phase == "deploy":
                    command = signs*min(servo["angle_limit_rad"],abs(command)+servo["swing_rate_radps"]*dt)
                    if signs*deg <= servo["catch_deg"]:
                        events["wheel_catch_s"] = t
                        phase = "wheel_catch"
                        xref = x
                if phase in ("wheel_catch","recovered"):
                    command = signs*max(0.,abs(command)-servo["retract_rate_radps"]*dt)
                if phase in ("wheel_catch","wheel_only","recovered"):
                    wheel = bound(-sum(k*a for k,a in zip(K,(x-xref,v,pitch,omega)))/2, base["controller"]["per_wheel_torque_limit_nm"])
                upright = (abs(deg)<=gate["upright_deg"] and abs(v)<=gate["stop_mps"] and
                           max(map(abs,angles))<=gate["folded_rad"] and shell>=gate["body_clearance_m"] and
                           min(pads)>=gate["pad_clearance_m"] and max(map(abs,tire))<=gate["tire_gap_abs_m"])
                upright_ticks = upright_ticks+1 if upright and events["settled_s"] is not None else 0
                if upright_ticks >= math.ceil(gate["hold_s"]/dt)+1 and events["recovered_s"] is None:
                    events["recovered_s"] = t
                    phase = "recovered"
            arm = [bound(servo["kp_nm_per_rad"]*(command-a)-servo["kd_nms_per_rad"]*r,servo["limit_nm"]) for a,r in zip(angles,rates)]
            if n % stride == 0:
                rows.append(dict(time_s=t,phase=phase,pitch_deg=deg,x_m=x,speed_mps=v,omega_y_radps=omega,
                                 left_arm_rad=angles[0],right_arm_rad=angles[1],shell_gap_m=shell,pad_gap_m=min(pads),
                                 wheel_gap_m=max(map(abs,tire)),target_arm_rad=command,each_wheel_nm=wheel,
                                 left_arm_nm=arm[0],right_arm_nm=arm[1]))
                frames.append(dict(time_s=t,poses=poses))
            for side, effort in zip(sides,arm):
                joints[side+"_drive"].set_force(ecm,[wheel])
                joints[side+"_hinge"].set_force(ecm,[effort])
        except Exception as exc:
            error = exc
    fixture.on_pre_update(observe)
    fixture.finalize()
    if not fixture.server().run(True,round(plan["horizon_s"]/step)+1,False):
        raise RuntimeError("Gazebo stopped")
    contact = recorder.finish(out)
    if error:
        raise error
    # Keep all raw solver packets in the compressed archive; summarize pair spans for the viewer.
    pairs = {}
    for hit in contact.pop("contacts"):
        parts = sorted(contact["entities"][str(hit[k]["id"])] for k in ("collision1","collision2"))
        pair = " + ".join(parts)
        record = pairs.setdefault(pair, dict(first_s=hit["sim_s"],last_s=hit["sim_s"],samples=0))
        record["last_s"] = max(record["last_s"], hit["sim_s"])
        record["samples"] += 1
    contact["pairs"] = pairs
    write_json(out/"contacts.json",contact)
    with (out/"trace.csv").open("w",encoding="utf-8",newline="") as f:
        writer = csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    compressed_json(out/"poses.json.gz",dict(links=names,format=["x","y","z","qx","qy","qz","qw"],frames=frames))
    files = ["sim/scout_righting.py","sim/balancing_scout.py","gazebo_bridge/righting_trial.py",
             "gazebo_bridge/balance_trial.py","gazebo_bridge/crossing_contacts.py"]
    receipt = dict(schema="loadwise-righting/1",name=out.name,mode=mode,direction=direction,step_s=step,
        outcome="recovered" if events["recovered_s"] is not None else "unrecovered",events=events,
        samples=len(rows),final_pitch_deg=rows[-1]["pitch_deg"],clock="Gazebo simulation seconds",
        engine="Gazebo Harmonic / DART, Windows host",source_revision=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip(),
        source_sha256_lf={k:source_sha256(ROOT/k) for k in files},plan_sha256=digest(plan_path),
        artifact_sha256={k:digest(out/k) for k in ("world.sdf","trace.csv","poses.json.gz","contacts.json","contact-packets.json.gz")})
    write_json(out/"mission.json",receipt)
    print(out.name,receipt["outcome"],events,rows[-1]["pitch_deg"],flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--mode",choices=("active","off"),required=True)
    p.add_argument("--direction",choices=("front","back"),required=True)
    p.add_argument("--step",type=float,choices=(.001,.002),required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--plan",type=Path,default=PLAN)
    opts=p.parse_args()
    run(opts.mode,opts.direction,opts.step,opts.out,opts.plan)
