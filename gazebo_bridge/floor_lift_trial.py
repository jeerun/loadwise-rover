"""Drive onto a real guided floor platform and align the fixed cargo tray with a shelf."""
import argparse
import csv
import gzip
import hashlib
import json
import math
import os
import platform
from pathlib import Path
import secrets
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

from gazebo_bridge.mixed_floor import compressed,write
from gazebo_bridge.mixed_floor_world import sha
from runtime.floor_lift_station import service
from sim.floor_lift import ROOT,PLAN,build,settings
from sim.endurance import parameters
from scripts.provenance import source_sha256

SOURCES=("sim/floor_lift.py","runtime/floor_lift.cpp","runtime/floor_lift_station.py","gazebo_bridge/floor_lift_trial.py","gazebo_bridge/endurance_plant.py")

def run(out,case,step,owner):
    from gazebo_bridge.crossing_contacts import ContactRecorder,decode
    from gazebo_bridge.endurance_plant import EnduranceRover
    from gazebo_bridge.forklift_trial import pose_vector
    from gazebo_bridge.leveling_trial import joint_handle
    from gazebo_bridge.mission import gz,clamp
    p=settings();g=p["gates"];out.mkdir(exist_ok=False,parents=True)
    sdf=build(step);world=ET.fromstring(sdf).find("world");(out/"world.sdf").write_bytes(sdf)
    models=("rover","lift","shelf","boarding_ramp")
    order={m:[l.get("name") for l in world.find(f"model[@name='{m}']").findall("link")] for m in models}
    rid="floor-lift-"+secrets.token_hex(8);digest=hashlib.sha256(sdf).hexdigest()
    os.environ["GZ_PARTITION"]=rid
    proc,proof=service(owner,sdf,rid)
    ready=proc.stdout.readline().strip().split()
    if len(ready)!=6 or ready[:4]!=["LWFL1","READY",rid,digest]:
        raise RuntimeError("Station interlock did not start: "+" ".join(ready))
    proof.update(run_id=rid,ingress_pid=int(ready[4]),arbiter_pid=int(ready[5]))
    if owner and (proof["ingress_pid"]==proof["arbiter_pid"] or min(proof["ingress_pid"],proof["arbiter_pid"])<=0):
        raise RuntimeError("QNX interlock and intake need distinct target identities")
    fixture=gz.TestFixture(str((out/"world.sdf").resolve()));contacts=ContactRecorder()
    plant=joint=None;links={};frames=[];rows=[];wire=[];act=[];errors=[]
    request=p["request_heights_m"][case];mass=parameters(p["profile"])["mass_kg"]
    last_seen=[-99.]*4;packet_cursor=0
    cx,cy=p["platform_center_xy_m"];dx,dy,dz=p["platform_size_m"]
    stride=round(p["control_interval_s"]/step)
    target_q=0.;drive_target=0.;engaged=False;source_tick=0;phase="SETTLE";fz=fx=0.
    def update(info,ecm):
        nonlocal plant,joint,packet_cursor,target_q,drive_target,engaged,source_tick,phase,fx,fz
        if errors:return
        try:
            n=int(info.iterations)-1;t=n*step
            if plant is None:
                w=gz.World(gz.world_entity(ecm));plant=EnduranceRover(ecm)
                for name,keys in order.items():
                    m=gz.Model(w.model_by_name(ecm,name));links[name]=[gz.Link(m.link_by_name(ecm,k)) for k in keys]
                    if name=="lift":joint=joint_handle(m,"vertical_travel",ecm)
            if not n or not joint.velocity(ecm):return
            q=joint.position(ecm)[0];dq=joint.velocity(ecm)[0]
            base=plant.base;bp=base.world_pose(ecm);v=base.world_linear_velocity(ecm).x()
            if n%stride==0:
                source_tick+=1;inside=observed=0
                with contacts.lock:
                    batch=list(contacts.packets[packet_cursor:]);packet_cursor=len(contacts.packets)
                for packet in batch:
                    for hit in decode(packet):
                        names={hit["collision1"]["name"],hit["collision2"]["name"]}
                        if "lift::deck::surface" not in names or not hit["points"]:continue
                        for j,tag in enumerate(("fl","fr","rl","rr")):
                            if f"rover::wheel_{tag}::tire" in names:last_seen[j]=max(last_seen[j],hit["sim_s"])
                readings=plant.wheel_observations(ecm);margin=g["wheel_edge_margin_m"]
                surface=links["lift"][0].world_pose(ecm).pos().z()
                for j,(_,_,_,wheel) in enumerate(plant.wheels):
                    a=wheel.world_pose(ecm).pos()
                    bounded=abs(a.x()-cx)<=dx/2-margin and abs(a.y()-cy)<=dy/2-margin
                    if bounded and abs(readings[j]["gap_m"]-surface)<=g["max_tire_deck_gap_m"]:inside|=1<<j
                    if 0<=t-last_seen[j]<=g["wheel_contact_memory_s"]:observed|=1<<j
                length=cx-bp.pos().x()
                values=[f"{u:.17g}" for u in (t,length,v,q,request)]
                message=" ".join(["LWFL1",rid,digest,str(source_tick),*values,str(inside),str(observed)])
                sent=time.monotonic_ns();proc.stdin.write(message+"\n");proc.stdin.flush()
                reply=proc.stdout.readline().strip();received=time.monotonic_ns()
                tok=reply.split()
                if len(tok)!=7 or tok[:4]!=["LWFL1","C",rid,str(source_tick)]:raise ValueError("Unmatched floor station reply "+reply)
                drive_target,target_q=map(float,tok[4:6]);phase=tok[6];engaged|=phase in ("RAISE","HEIGHT_HOLD")
                wire.append(dict(request=message,command=reply,host_send_ns=sent,host_recv_ns=received))
                poses={m:[pose_vector(l,ecm) for l in ll] for m,ll in links.items()}
                frames.append(dict(tick=source_tick,time_s=t,poses=poses))
                from gz.math7 import Vector3d
                tray=bp.pos()+bp.rot().rotate_vector(Vector3d(-.070,0,p["cargo_deck_above_floor_m"]))
                rows.append(dict(tick=source_tick,time_s=t,phase=phase,x_m=bp.pos().x(),y_m=bp.pos().y(),speed_mps=v,
                    wheel_inside_mask=inside,wheel_contact_mask=observed,stroke_m=q,stroke_rate_mps=dq,
                    platform_top_m=surface,cargo_deck_top_m=tray.z(),shelf_top_m=poses["shelf"][0][2],
                    drive_target_mps=drive_target,lift_target_m=target_q,requested_shelf_m=request,
                    **{f"contact_{tag}_sim_s":last_seen[i] for i,tag in enumerate(("fl","fr","rl","rr"))}))
            # No velocity teleport. The plant applies finite horizontal wheel
            # effort and one independently bounded physical hoist force each step.
            fx=clamp((drive_target-v)*190.,-198.,132.)
            if n<stride:fx=0.
            plant.apply(ecm,0.,fx)
            fz=0.
            if engaged:
                vr=clamp(3.2*(target_q-q),-.14,.14)
                fz=clamp((mass+p["platform_mass_kg"])*9.80665+1600.*(vr-dq),-p["platform_effort_limit_n"],p["platform_effort_limit_n"])
            joint.set_force(ecm,[fz])
            act.append([n,source_tick,q,dq,v,fx,fz,*[plant.last_actuation[tag]["drive_torque_nm"] for tag in ("fl","fr","rl","rr")]])
        except Exception as exc:errors.append(exc)
    fixture.on_pre_update(update);fixture.finalize()
    try:
        if not fixture.server().run(True,round(p["duration_s"]/step)+1,False):raise RuntimeError("Gazebo stopped early")
        if errors:raise errors[0]
        proc.stdin.close();ending=proc.stdout.readline().strip()
        if proc.wait(timeout=6)!=0 or ending!=f"LWFL1 END {rid} {source_tick}":raise ValueError("Missing station exit")
        proof["end_line"]=ending
    finally:
        if proc.poll() is None:proc.terminate();proc.wait(timeout=6)
    ct=contacts.finish(out);(out/"contacts.json").unlink()
    compressed(out/"poses.json.gz",dict(schema="loadwise-floor-lift-poses/1",run_id=rid,link_order=order,frames=frames))
    compressed(out/"wire.json.gz",wire)
    compressed(out/"actuation.json.gz",dict(columns=["iteration","command_tick","stroke_m","stroke_rate_mps","chassis_vx_mps","requested_force_n","lift_force_n","wheel_fl_nm","wheel_fr_nm","wheel_rl_nm","wheel_rr_nm"],rows=act))
    with (out/"trace.csv").open("w",newline="",encoding="utf8") as f:
        c=csv.DictWriter(f,fieldnames=rows[0].keys(),lineterminator="\n");c.writeheader();c.writerows(rows)
    write(out/("native.json" if owner else "controller.json"),proof)
    names=("world.sdf","poses.json.gz","trace.csv","wire.json.gz","actuation.json.gz","contact-packets.json.gz","native.json" if owner else "controller.json")
    receipt=dict(schema="loadwise-floor-lift-trial/1",run_id=rid,case=case,step_s=step,mode="QNX 8.0 lockstep" if owner else "HOST REFERENCE",
          owner="Station C++ interlock sets final wheel speed and lift-permitted target; Gazebo host applies finite torques and hoist force.",
          git_revision=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip(),dirty=bool(subprocess.check_output(["git","status","--porcelain"],cwd=ROOT)),
          host_os=platform.platform(),python=sys.version.split()[0],plan_sha256=sha(PLAN),files={k:sha(out/k) for k in names},sources_sha256_lf={k:source_sha256(ROOT/k) for k in SOURCES},
          samples=source_tick,contact_packets=ct["message_count"],physics_steps=len(act),vehicle=parameters(p["profile"]))
    write(out/"trial.json",receipt)
    print(rid,case,receipt["mode"],"phase",rows[-1]["phase"],"stroke",rows[-1]["stroke_m"],"board",rows[-1]["x_m"],flush=True)

if __name__=="__main__":
    cli=argparse.ArgumentParser();cli.add_argument("--out",type=Path,required=True)
    cli.add_argument("--case",choices=["nominal","too-high"],required=True);cli.add_argument("--step",type=float,choices=[.001,.0005],default=.001)
    cli.add_argument("--owner-config",type=Path);a=cli.parse_args();run(a.out,a.case,a.step,a.owner_config)
