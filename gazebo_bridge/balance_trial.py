"""Matched Gazebo runs of a free two-wheel inverted pendulum."""
import argparse
import csv
import itertools
import json
import math
from pathlib import Path
import platform
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from gazebo_bridge.forklift_trial import compressed_json,digest,gz,pose_vector,write_json
from gazebo_bridge.leveling_trial import joint_handle
from scripts.provenance import source_sha256
from sim.balancing_scout import PLAN,world_sdf


def gains(plan):
    g=plan["geometry"];m=g["body_mass_kg"];w=g["wheel_mass_each_kg"]
    l=g["com_above_axle_m"];r=g["wheel_radius_m"];dx,_,dz=g["body_size_m"]
    M=m+2*w+2*.4*w
    H=m*l;J=m*(dx*dx+dz*dz)/12+m*l*l
    det=M*J-H*H
    a=-H*H*g["gravity_mps2"]/det;b=(J/r+H)/det
    c=M*H*g["gravity_mps2"]/det;d=(-H/r-M)/det
    roots=[-v for v in plan["controller"]["poles_per_s"]]
    s3,s2,s1,s0=[sum(math.prod(q) for q in itertools.combinations(roots,n)) for n in range(1,5)]
    kx=s0/(a*d-b*c);kv=s1/(a*d-b*c)
    return [kx,kv,(s2+c-b*kx)/d,(s3-b*kv)/d]


def reference(t,route):
    start,end,back,done=(route[k] for k in ("outbound_start_s","outbound_end_s","return_start_s","return_end_s"))
    station=route["station_x_m"]
    if t<start:return "recovery",0.,0.
    if end<=t<back:return "station",station,0.
    if t>=done:return "stop",0.,0.
    outward=t<end
    t0,t1=(start,end) if outward else (back,done)
    u=(t-t0)/(t1-t0);s=u**3*(10-15*u+6*u*u);v=30*u*u*(1-u)**2/(t1-t0)
    return ("outbound",station*s,station*v) if outward else ("return",station*(1-s),-station*v)


def trial(out,mode,step,*,study_plan=PLAN,world=None,additional_sources=(),observer=None):
    plan=json.loads(study_plan.read_bytes());g=plan["geometry"]
    period=plan["control_period_s"];stride=round(period/step);limit=plan["controller"]["per_wheel_torque_limit_nm"]
    out.mkdir(parents=True,exist_ok=False);sdf=out/"world.sdf";sdf.write_bytes(world if world is not None else world_sdf(step))
    fixture=gz.TestFixture(str(sdf.resolve()));links={};joints={};rows=[];frames=[]
    K=gains(plan);effort=0.;err=None;dim=g["body_size_m"]
    def update(info,ecm):
        nonlocal effort,err
        if err:return
        try:
            n=int(info.iterations)-1;t=n*step
            if not links:
                scene=gz.World(gz.world_entity(ecm));model=gz.Model(scene.model_by_name(ecm,"balance_scout"))
                for name in ("body","left","right"):
                    links[name]=gz.Link(model.link_by_name(ecm,name));links[name].enable_velocity_checks(ecm)
                for name in ("left","right"):joints[name]=joint_handle(model,name+"_drive",ecm)
            if not joints["left"].velocity(ecm):
                if n>2:raise RuntimeError("Wheel encoder missing")
                return
            if n%stride==0 and t<=plan["horizon_s"]+1e-9:
                poses=[pose_vector(link,ecm) for link in links.values()]
                x,y,z=[(poses[1][i]+poses[2][i])/2 for i in range(3)]
                speed=sum(links[k].world_linear_velocity(ecm).x() for k in ("left","right"))/2
                rot=links["body"].world_pose(ecm).rot();pitch=rot.pitch()
                omega=links["body"].world_angular_velocity(ecm).y()
                phase,xref,vref=reference(t,plan["trajectory"])
                u=-sum(k*val for k,val in zip(K,(x-xref,speed-vref,pitch,omega))) if mode=="active" else 0.
                effort=max(-limit,min(limit,u/2))
                _,_,bz,qx,qy,qz,qw=poses[0]
                up=(2*(qx*qz-qw*qy),2*(qy*qz+qw*qx),1-2*(qx*qx+qy*qy))
                shell_gap=bz+up[2]*g["com_above_axle_m"]-sum(abs(u)*d/2 for u,d in zip(up,dim))
                row=dict(time_s=t,phase=phase,x_m=x,y_m=y,axle_z_m=z,pitch_deg=math.degrees(pitch),roll_deg=math.degrees(rot.roll()),yaw_deg=math.degrees(rot.yaw()),
                         speed_mps=speed,pitch_rate_radps=omega,target_x_m=xref,target_speed_mps=vref,shell_ground_gap_m=shell_gap)
                for i,k in enumerate(("left","right")):
                    row[k+"_torque_nm"]=effort;row[k+"_omega_radps"]=joints[k].velocity(ecm)[0]
                    row[k+"_angle_rad"]=joints[k].position(ecm)[0];row[k+"_floor_gap_m"]=poses[i+1][2]-g["wheel_radius_m"]
                if observer:observer(ecm,poses,row)
                rows.append(row);frames.append({"time_s":t,"poses":poses})
            for joint in joints.values():joint.set_force(ecm,[effort])
        except Exception as exc:err=exc
    fixture.on_pre_update(update);fixture.finalize()
    if not fixture.server().run(True,round(plan["horizon_s"]/step)+1,False):raise RuntimeError("Gazebo stopped")
    if err:raise err
    if len(rows)!=round(plan["horizon_s"]/period):raise RuntimeError(f"Incomplete sample archive: {len(rows)}")
    with (out/"trace.csv").open("w",encoding="utf-8",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    compressed_json(out/"poses.json.gz",{"links":["body","left","right"],"format":["x","y","z","qx","qy","qz","qw"],"frames":frames})
    files=["sim/balancing_scout.py","gazebo_bridge/balance_trial.py","sim/gazebo_world.py","gazebo_bridge/leveling_trial.py","gazebo_bridge/forklift_trial.py",*additional_sources]
    fall=next((r["time_s"] for r in rows if abs(r["pitch_deg"])>=plan["acceptance"]["fall_pitch_deg"]),None)
    record={"schema":"loadwise-balance-trial/1","name":out.name,"mode":mode,"step_s":step,"samples":len(rows),"control_producer":"Windows host, 100 Hz",
            "engine":"Gazebo Sim 8, gz-physics-dartsim-plugin","clock":"Gazebo simulation seconds; row is observation before next held torque",
            "fall_s":fall,"gains_total_torque":K,"plan_sha256":digest(study_plan),"host":platform.platform(),"python":platform.python_version(),
            "source_revision":subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip(),
            "source_sha256_lf":{name:source_sha256(ROOT/name) for name in files},"artifact_sha256":{name:digest(out/name) for name in ("world.sdf","trace.csv","poses.json.gz")}}
    write_json(out/"mission.json",record)
    print(f"{out.name} frames {len(rows)}, first lean beyond threshold {fall}, final x {rows[-1]['x_m']:.4f} m",flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode",choices=("active","off"),required=True);parser.add_argument("--step",type=float,choices=(.001,.002),required=True)
    parser.add_argument("--out",type=Path,required=True);opts=parser.parse_args();trial(opts.out,opts.mode,opts.step)
