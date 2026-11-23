"""Drive both arms, support shelf and the free-pitch scout using bounded efforts."""
import argparse
import csv
import json
import math
import os
from pathlib import Path
import platform
import secrets
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from gazebo_bridge.balance_trial import gains
from gazebo_bridge.crossing_contacts import ContactRecorder
from gazebo_bridge.crossing_trial import collision_names
from gazebo_bridge.forklift_trial import clamp, compressed_json, digest, gz, pose_vector, write_json
from gazebo_bridge.leveling_trial import joint_handle
from scripts.provenance import source_sha256
from sim.scout_hands import BASE, ORDER, PLAN, make_world


def half_z(pose,size):
    _,_,_,qx,qy,qz,qw=pose
    heights=(2*(qx*qz-qw*qy),2*(qy*qz+qw*qx),1-2*(qx*qx+qy*qy))
    return sum(abs(k)*d/2 for k,d in zip(heights,size))


def run(case,step,out,study=PLAN,world_factory=make_world,extra_sources=()):
    plan=json.loads(study.read_bytes());base=json.loads(BASE.read_bytes())
    h,s,obj=plan["hands"],plan["shelf"],plan["specimen"]
    times=plan["schedule_s"];g=base["geometry"];dt=plan["period_s"];stride=round(dt/step)
    out.mkdir(parents=True,exist_ok=False);sdf=out/"world.sdf";sdf.write_bytes(world_factory(step))
    run_id="hands-"+secrets.token_hex(8)
    os.environ["GZ_PARTITION"]=run_id
    recorder=ContactRecorder()
    fixture=gz.TestFixture(str(sdf.resolve()))
    links,joints,efforts={},{},{}
    rows,frames=[],[];error=None
    K=gains(base);wheel_limit=base["controller"]["per_wheel_torque_limit_nm"]

    def update(info,ecm):
        nonlocal error
        if error:return
        try:
            n=int(info.iterations)-1;t=n*step
            if not links:
                world=gz.World(gz.world_entity(ecm))
                scout=gz.Model(world.model_by_name(ecm,"balance_scout"))
                sample=gz.Model(world.model_by_name(ecm,"specimen"))
                platform=gz.Model(world.model_by_name(ecm,"test_fixture"))
                for key in ORDER:
                    model,name=(sample,"sample") if key=="specimen" else (platform,"shelf") if key=="shelf" else (scout,key)
                    links[key]=gz.Link(model.link_by_name(ecm,name))
                    if key in ("body","left","right"):links[key].enable_velocity_checks(ecm)
                for key in ("left_drive","right_drive","extend_l","close_l","extend_r","close_r","lower"):
                    joints[key]=joint_handle(platform if key=="lower" else scout,key,ecm)
                    efforts[key]=0.
                recorder.entities=collision_names(ecm,world,sdf)
            if not joints["lower"].velocity(ecm):
                if n>2:raise RuntimeError("Missing effort feedback")
                return
            if n%stride==0:
                poses=[pose_vector(links[k],ecm) for k in ORDER]
                body,left,right,*_=poses
                x=(left[0]+right[0])/2;speed=sum(links[k].world_linear_velocity(ecm).x() for k in ("left","right"))/2
                rot=links["body"].world_pose(ecm).rot();pitch=rot.pitch();omega=links["body"].world_angular_velocity(ecm).y()
                wheel=clamp(-sum(k*v for k,v in zip(K,(x,speed,pitch,omega)))/2,-wheel_limit,wheel_limit)
                efforts["left_drive"]=efforts["right_drive"]=wheel
                phase=next((k for k in ("release","proof_to","proof_from","lower_support","close","reach") if t>=times[k]),"recover")
                reach=h["reach_m"] if t>=times["reach"] else 0.
                close=h["closure_m"] if case=="both" and times["close"]<=t<times["release"] else 0.
                _,_,bz,qx,qy,qz,qw=body
                shell_bottom=bz+(1-2*(qx*qx+qy*qy))*g["com_above_axle_m"]-half_z(body,g["body_size_m"])
                row=dict(time_s=t,phase=phase,pitch_deg=math.degrees(pitch),roll_deg=math.degrees(rot.roll()),scout_x_m=x,
                    speed_mps=speed,pitch_rate_radps=omega,shell_floor_gap_m=shell_bottom,left_torque_nm=wheel,right_torque_nm=wheel)
                for tag in ("l","r"):
                    for joint,field,target,kp,kd,limit in (
                        ("extend","extension",reach,h["reach_k_npm"],h["reach_d_nspm"],h["reach_limit_n"]),
                        ("close","closure",close,h["grip_k_npm"],h["grip_d_nspm"],h["closure_limit_n"])):
                        key=joint+"_"+tag
                        q=joints[key].position(ecm)[0];v=joints[key].velocity(ecm)[0]
                        efforts[key]=clamp(kp*(target-q)-kd*v,-limit,limit)
                        row[field+"_"+tag+"_m"]=q
                        row[field+"_"+tag+"_force_n"]=efforts[key]
                target=-s["lowering_m"]*clamp((t-times["lower_support"])/s["lower_time_s"],0.,1.)
                q=joints["lower"].position(ecm)[0];v=joints["lower"].velocity(ecm)[0]
                efforts["lower"]=clamp(s["mass_kg"]*g["gravity_mps2"]+s["k_npm"]*(target-q)-s["d_nspm"]*v,-s["force_limit_n"],s["force_limit_n"])
                p,ped=poses[-2:]
                top=ped[2]+half_z(ped,s["size_m"]);bottom=p[2]-half_z(p,obj["size_m"])
                row.update(obj_x_m=p[0],obj_y_m=p[1],obj_z_m=p[2],obj_low_m=bottom,shelf_top_m=top,
                    obj_shelf_gap_m=bottom-top,shelf_force_n=efforts["lower"],shelf_target_displacement_m=target)
                rows.append(row);frames.append(dict(time_s=t,poses=poses))
            for key,joint in joints.items():
                joint.set_force(ecm,[efforts[key]])
        except Exception as exc:error=exc

    fixture.on_pre_update(update);fixture.finalize()
    if not fixture.server().run(True,round(plan["horizon_s"]/step)+1,False):raise RuntimeError("Gazebo did not step")
    if error:raise error
    if len(rows)!=round(plan["horizon_s"]/dt):raise RuntimeError("Missing sample")
    contacts=recorder.finish(out)
    with (out/"trace.csv").open("w",encoding="utf8",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator="\n");writer.writeheader();writer.writerows(rows)
    compressed_json(out/"poses.json.gz",dict(schema="loadwise-two-hand-poses/1",run_id=run_id,link_order=ORDER,
        pose_components=["x","y","z","qx","qy","qz","qw"],frames=frames))
    files=("world.sdf","trace.csv","poses.json.gz","contacts.json","contact-packets.json.gz")
    sources=("sim/scout_hands.py","gazebo_bridge/hands_trial.py","sim/balancing_scout.py","gazebo_bridge/balance_trial.py",
        "sim/scout_world.py","sim/gazebo_world.py","gazebo_bridge/crossing_contacts.py","gazebo_bridge/crossing_trial.py",
        "gazebo_bridge/forklift_trial.py","gazebo_bridge/leveling_trial.py","gazebo_bridge/takeover_trial.py",*extra_sources)
    record=dict(schema="loadwise-two-hand-trial/1",case=case,step_s=step,run_id=run_id,samples=len(rows),
        engine="Gazebo Sim 8 / DART",producer="Windows host",python=platform.python_version(),source_revision=subprocess.check_output(
            ["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip(),gains_total_torque=K,plan_sha256=digest(study),
        base_plan_sha256=digest(BASE),artifact_sha256={k:digest(out/k) for k in files},source_sha256_lf={k:source_sha256(ROOT/k) for k in sources})
    write_json(out/"mission.json",record)
    during=[r for r in rows if times["proof_from"]<=r["time_s"]<=times["proof_to"]]
    note=dict(case=case,step_s=step,gap_m=min(r["obj_shelf_gap_m"] for r in during),pitch_deg=max(abs(r["pitch_deg"]) for r in rows),packets=contacts["message_count"])
    print(json.dumps(note))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--case",choices=("both","open"),required=True)
    p.add_argument("--step",choices=(.002,.001),required=True,type=float)
    p.add_argument("--out",required=True,type=Path)
    p.add_argument("--tips",choices=("flat","lipped"),default="flat")
    args=p.parse_args()
    if args.tips=="lipped":
        from sim.scout_hand_tips import PLAN as TIPS_PLAN,lipped_world
        run(args.case,args.step,args.out,TIPS_PLAN,lipped_world,("sim/scout_hand_tips.py",))
    else:
        run(args.case,args.step,args.out)
