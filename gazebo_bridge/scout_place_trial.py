"""Pick, raise, transfer, open and withdraw on a free two-wheel Gazebo chassis."""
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
from gazebo_bridge.forklift_trial import clamp,compressed_json,digest,gz,pose_vector,write_json
from gazebo_bridge.hands_trial import half_z
from gazebo_bridge.leveling_trial import joint_handle
from scripts.provenance import source_sha256
from sim.scout_hands import BASE
from sim.scout_place import HANDS, ORDER, PLAN, make_world


def ease(t,start,end):
    u=clamp((t-start)/(end-start),0.,1.)
    return u**3*(10-15*u+6*u*u),30*u*u*(1-u)**2/(end-start)


def targets(t,plan,h,case):
    a=plan["times_s"];lift=plan["carriage"]
    first,_=ease(t,a["raise"],a["reach"]);raise_item,_=ease(t,a["lift"],a["lift_end"])
    deposit,_=ease(t,a["lower"],a["lower_end"]);fold,_=ease(t,a["withdraw_end"],a["settle"])
    height=(lift["level_m"]*first+lift["lift_m"]*raise_item-(lift["lift_m"]+lift["lower_below_level_m"])*deposit)*(1-fold)
    extend,_=ease(t,a["reach"],a["grasp"]-.25);withdraw,_=ease(t,a["withdraw"],a["withdraw_end"])
    reach=h["reach_m"]*extend*(1-withdraw)
    grip=h["closure_m"] if case=="both" and a["grasp"]<=t<a["release"] else 0.
    s,v=ease(t,a["transfer"],a["transfer_end"])
    phase=next((p for p in ("settle","withdraw","release","lower","transfer","lift","grasp","reach","raise") if t>=a[p]),"recover")
    return phase,reach,grip,height,s*plan["travel_m"],v*plan["travel_m"]


def trial(out,case,step,study=PLAN,reference=targets,source_extras=(),world_factory=make_world):
    p=json.loads(study.read_bytes());b=json.loads(BASE.read_bytes());hp=json.loads(HANDS.read_bytes())
    h=hp["hands"];lift=p["carriage"];g=b["geometry"];period=p["control_period_s"];K=gains(b)
    limit=b["controller"]["per_wheel_torque_limit_nm"]
    out.mkdir(parents=True,exist_ok=False);sdf=out/"world.sdf";sdf.write_bytes(world_factory(step))
    run_id="place-"+secrets.token_hex(8);os.environ["GZ_PARTITION"]=run_id
    recorder=ContactRecorder();fixture=gz.TestFixture(str(sdf.resolve()))
    links,joints,efforts={},{},{};rows,frames=[],[];error=None

    def update(info,ecm):
        nonlocal error
        if error:return
        try:
            n=int(info.iterations)-1;t=n*step
            if not links:
                world=gz.World(gz.world_entity(ecm))
                models={key:gz.Model(world.model_by_name(ecm,key)) for key in ("balance_scout","specimen","source_table","receiving_table")}
                others={"specimen":("specimen","sample"),"source":("source_table","surface"),"receiver":("receiving_table","surface")}
                for key in ORDER:
                    model,name=others.get(key,("balance_scout",key))
                    links[key]=gz.Link(models[model].link_by_name(ecm,name))
                    if key in ("body","left","right","specimen"):links[key].enable_velocity_checks(ecm)
                keys=["left_drive","right_drive"]+[axis+"_"+side for side in ("l","r") for axis in ("raise","extend","close")]
                for key in keys:
                    joints[key]=joint_handle(models["balance_scout"],key,ecm);efforts[key]=0.
                recorder.entities=collision_names(ecm,world,sdf)
            if not joints["left_drive"].velocity(ecm):
                if n>2:raise RuntimeError("Encoders unavailable")
                return
            if n%round(period/step)==0:
                poses=[pose_vector(links[k],ecm) for k in ORDER];body,left,right=poses[:3];obj,source,receiver=poses[-3:]
                x=(left[0]+right[0])/2;y=(left[1]+right[1])/2
                vx=sum(links[k].world_linear_velocity(ecm).x() for k in ("left","right"))/2
                rot=links["body"].world_pose(ecm).rot();pitch=rot.pitch();omega=links["body"].world_angular_velocity(ecm).y()
                phase,reach,grip,height,xref,vref=reference(t,p,h,case)
                torque=clamp(-sum(k*v for k,v in zip(K,(x-xref,vx-vref,pitch,omega)))/2,-limit,limit)
                efforts["left_drive"]=efforts["right_drive"]=torque
                _,_,z,qx,qy,qz,qw=body
                shell=z+(1-2*(qx*qx+qy*qy))*g["com_above_axle_m"]-half_z(body,g["body_size_m"])
                velocity=links["specimen"].world_linear_velocity(ecm)
                row=dict(time_s=t,phase=phase,axle_x_m=x,axle_y_m=y,axle_vx_mps=vx,pitch_deg=math.degrees(pitch),
                    pitch_rate_radps=omega,roll_deg=math.degrees(rot.roll()),yaw_deg=math.degrees(rot.yaw()),shell_floor_gap_m=shell,
                    target_x_m=xref,target_vx_mps=vref,left_torque_nm=torque,right_torque_nm=torque,
                    left_omega_radps=joints["left_drive"].velocity(ecm)[0],right_omega_radps=joints["right_drive"].velocity(ecm)[0],
                    desired_lift_m=height,desired_reach_m=reach,desired_closure_m=grip,obj_x_m=obj[0],obj_y_m=obj[1],obj_z_m=obj[2],
                    obj_low_m=obj[2]-half_z(obj,hp["specimen"]["size_m"]),obj_speed_mps=math.sqrt(velocity.x()**2+velocity.y()**2+velocity.z()**2),
                    source_top_m=source[2]+half_z(source,p["source"]["size_m"]),receiver_top_m=receiver[2]+half_z(receiver,p["receiver"]["size_m"]))
                for side in ("l","r"):
                    for name,field,target,kp,kd,maximum,ff in (
                        ("extend","extension",reach,h["reach_k_npm"],h["reach_d_nspm"],h["reach_limit_n"],0.),
                        ("close","closure",grip,h["grip_k_npm"],h["grip_d_nspm"],h["closure_limit_n"],0.),
                        ("raise","lift",height,lift["stiffness_npm"],lift["damping_nspm"],lift["max_force_n"],lift["preload_n"])):
                        key=name+"_"+side;q=joints[key].position(ecm)[0];v=joints[key].velocity(ecm)[0]
                        efforts[key]=clamp(ff+kp*(target-q)-kd*v,-maximum,maximum)
                        row[f"{field}_{side}_m"]=q;row[f"{field}_{side}_force_n"]=efforts[key]
                rows.append(row);frames.append(dict(time_s=t,poses=poses))
            for key,joint in joints.items():joint.set_force(ecm,[efforts[key]])
        except Exception as exc:error=exc

    fixture.on_pre_update(update);fixture.finalize()
    if not fixture.server().run(True,round(p["horizon_s"]/step)+1,False):raise RuntimeError("Gazebo did not step")
    if error:raise error
    if len(rows)!=round(p["horizon_s"]/period):raise RuntimeError("Incomplete physical observation")
    journal=recorder.finish(out)
    with (out/"trace.csv").open("w",newline="",encoding="utf8") as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator="\n");writer.writeheader();writer.writerows(rows)
    compressed_json(out/"poses.json.gz",dict(schema="loadwise-pick-place-poses/1",run_id=run_id,frame="world",
        pose_components=["x","y","z","qx","qy","qz","qw"],link_order=ORDER,frames=frames))
    files=("world.sdf","trace.csv","poses.json.gz","contacts.json","contact-packets.json.gz")
    sources=("sim/scout_place.py","gazebo_bridge/scout_place_trial.py","sim/scout_hand_tips.py","sim/scout_hands.py","sim/scout_world.py",
             "gazebo_bridge/hands_trial.py","sim/balancing_scout.py","gazebo_bridge/balance_trial.py","sim/gazebo_world.py",
             "gazebo_bridge/crossing_contacts.py","gazebo_bridge/crossing_trial.py","gazebo_bridge/forklift_trial.py","gazebo_bridge/leveling_trial.py",*source_extras)
    record=dict(schema="loadwise-pick-place/1",case=case,step_s=step,run_id=run_id,samples=len(rows),
        measured_by="host Gazebo Sim 8 / DART",producer="Windows host",python=platform.python_version(),
        source_revision=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip(),gains_total_torque=K,
        plan_sha256=digest(study),base_plan_sha256=digest(BASE),hands_plan_sha256=digest(HANDS),
        source_sha256_lf={n:source_sha256(ROOT/n) for n in sources},artifact_sha256={n:digest(out/n) for n in files})
    write_json(out/"mission.json",record)
    print(json.dumps(dict(run_id=run_id,case=case,step_s=step,last_sample=[rows[-1][k] for k in ("obj_x_m","obj_y_m","obj_low_m")],
        max_pitch_deg=max(abs(r["pitch_deg"]) for r in rows),packets=journal["message_count"])),flush=True)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--case",choices=("both","open"),required=True);cli.add_argument("--step",choices=(.001,.002),type=float,required=True)
    cli.add_argument("--out",type=Path,required=True);opt=cli.parse_args();trial(opt.out,opt.case,opt.step)
