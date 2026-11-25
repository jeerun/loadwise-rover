"""Run a bounded gate approach, door authorization, passage and reclosure in Gazebo DART."""
import argparse
import csv
import hashlib
import os
from pathlib import Path
import queue
import secrets
import subprocess
import threading
import time
import xml.etree.ElementTree as ET

from gazebo_bridge.mixed_floor import compressed,write
from gazebo_bridge.mixed_floor_world import sha
from runtime.shipping_door import service
from scripts.provenance import source_sha256
from sim import shipping_door as rig

SOURCES=("sim/shipping_door.py","runtime/shipping_door.cpp","runtime/shipping_door.py",
         "gazebo_bridge/shipping_door.py","gazebo_bridge/endurance_plant.py","sim/endurance_world.py","sim/endurance-v2.json")
JOINTS=(("gate","vertical_door"),("gate","lock_pin_axis"),("gate","jam_stop_axis"),("obstruction","test_stroke"))


def rotation(p,np):
    x,y,z,w=p[3:]
    return np.array(((1-2*(y*y+z*z),2*(x*y-z*w),2*(x*z+y*w)),
                     (2*(x*y+z*w),1-2*(x*x+z*z),2*(y*z-x*w)),
                     (2*(x*z-y*w),2*(y*z+x*w),1-2*(x*x+y*y))))


def run(out,case,step,owner):
    import numpy as np
    from gazebo_bridge.crossing_contacts import ContactRecorder
    from gazebo_bridge.endurance_plant import EnduranceRover
    from gazebo_bridge.forklift_trial import pose_vector
    from gazebo_bridge.leveling_trial import joint_handle
    from gazebo_bridge.mission import clamp,gz
    d=rig.site()["door"];gx,gy=d["center_xy_m"]
    out.mkdir(parents=True,exist_ok=False)
    sdf=rig.world(step);(out/"world.sdf").write_bytes(sdf);(out/"site.json").write_bytes(rig.SITE.read_bytes())
    rid="shipping-door-"+secrets.token_hex(8);os.environ["GZ_PARTITION"]=rid;digest=hashlib.sha256(sdf).hexdigest()
    s=ET.fromstring(sdf).find("world")
    order={name:[v.get("name") for v in s.findall(f"model[@name='{name}']/link")] for name in ("rover","gate","obstruction")}
    solids=[np.asarray(v) for v in rig.corners(sdf).values()]
    width=d["panel_size_m"][2];period=rig.PERIOD;stride=round(period/step);samples=0
    links={};joints=[];plant=None;frames=[];rows=[];wire=[];forces=[];errors=[]
    proc,proof=service(owner,sdf,rid)
    ready=proc.stdout.readline().strip().split()
    if len(ready)!=6 or ready[:4]!=["LWDOOR1","READY",rid,digest]:raise RuntimeError("Door intake did not open: "+str(ready))
    proof.update(ingress_pid=int(ready[4]),arbiter_pid=int(ready[5]),ready=" ".join(ready),host_lease_ms=100.)
    if owner and (min(proof["ingress_pid"],proof["arbiter_pid"])<=0 or proof["ingress_pid"]==proof["arbiter_pid"]):raise RuntimeError("Missing native IPC peers")
    replies=queue.Queue()
    def receive():
        for line in proc.stdout:replies.put(line.strip())
        replies.put("")
    reader=threading.Thread(target=receive,daemon=True);reader.start()
    fixture=gz.TestFixture(str((out/"world.sdf").resolve()));contacts=ContactRecorder()
    drive=door=pin=0.;phase="APPROACH";loss=None;last_requested=0;intrude=None
    def update(info,ecm):
        nonlocal plant,samples,drive,door,pin,phase,loss,last_requested,intrude
        if errors:return
        try:
            n=int(info.iterations)-1;t=n*step
            if plant is None:
                plant=EnduranceRover(ecm);w=gz.World(gz.world_entity(ecm));models={}
                for name,names in order.items():
                    m=gz.Model(w.model_by_name(ecm,name));models[name]=m
                    links[name]=[gz.Link(m.link_by_name(ecm,k)) for k in names]
                joints[:]=[joint_handle(models[k],j,ecm) for k,j in JOINTS]
            if not n or not joints[0].velocity(ecm):return
            q=[j.position(ecm)[0] for j in joints];vel=[j.velocity(ecm)[0] for j in joints]
            speed=plant.base.world_linear_velocity(ecm).x()
            if n%stride==0:
                samples+=1
                poses={k:[pose_vector(link,ecm) for link in group] for k,group in links.items()}
                corners=np.concatenate([local@rotation(p,np).T+p[:3] for local,p in zip(solids,poses["rover"],strict=True)])
                rear,right,_=corners.min(0).tolist();front,left,top=corners.max(0).tolist()
                x,y=poses["rover"][0][:2];bottom=poses["gate"][1][2]-width/2
                external=int(abs(poses["obstruction"][0][0]-gx)<=.10+.085)
                beam=int(front>=gx-.10 and rear<=gx+.10 or external)
                obs=[t,x,speed,front,rear,top,left,right,q[0],vel[0],q[1]]
                msg=f"LWDOOR1 {rid} {digest} {samples} "+" ".join(f"{v:.17g}" for v in obs)+f" {external}"
                sent=time.monotonic_ns();reply="";guest=0;received=sent
                if loss is None:
                    try:
                        proc.stdin.write(msg+"\n");proc.stdin.flush();last_requested=samples
                        reply=replies.get(timeout=.100);received=time.monotonic_ns();tokens=reply.split()
                        if received-sent>100_000_000:loss="HOST_EXPIRED"
                        elif len(tokens)!=9 or tokens[:4]!=["LWDOOR1","C",rid,str(samples)]:loss="HOST_NO_MATCH"
                        else:
                            drive,door,pin=map(float,tokens[4:7]);phase=tokens[7];guest=int(tokens[8])
                    except (BrokenPipeError,queue.Empty):
                        received=time.monotonic_ns();loss="HOST_EXPIRED"
                if loss:
                    drive=0.;door=q[0];pin=q[1];phase=loss
                if case=="obstruction" and intrude is None and phase=="CLOSE" and q[0]<1.58:intrude=t
                wire.append(dict(request=msg if last_requested==samples else None,command=reply or None,
                                 host_send_ns=sent,host_recv_ns=received,applied_source="HOST" if loss else "CONTROLLER"))
                frames.append(dict(tick=samples,time_s=round(t,6),poses=poses))
                rows.append(dict(tick=samples,time_s=round(t,6),x_m=x,y_m=y,speed_mps=speed,phase=phase,
                    drive_target_mps=drive,door_target_m=door,pin_target_m=pin,leaf_bottom_m=bottom,gate_x_m=gx,
                    vehicle_front_m=front,vehicle_rear_m=rear,vehicle_top_m=top,vehicle_left_m=left,vehicle_right_m=right,
                    beam_occupied=beam,external_beam=external,latch_engaged=int(q[1]>=rig.PIN_STROKE-.010),door_stroke_m=q[0],
                    door_rate_mps=vel[0],pin_m=q[1],jam_stop_m=q[2],test_bar_m=q[3],guest_decision_ns=guest,
                    authority="HOST_FALLBACK" if loss else "QNX" if owner else "HOST_REFERENCE"))
            fx=clamp((drive-speed)*195.,-198.,132.) if samples else 0.
            plant.apply(ecm,0.,fx)
            # Counterbalance torque is represented by the constant weight term.
            # The hoist, locking pin and both independent test fixtures exert finite force.
            fz=clamp(d["panel_mass_kg"]*9.80665+1000*(clamp(4.0*(door-q[0]),-.46,.48)-vel[0]),-420.,950.)
            pin_force=clamp(1550*(pin-q[1])-65*vel[1],-130.,130.)
            jam=rig.JAM_STROKE if case=="jammed" else 0.
            jam_force=clamp(2200*(jam-q[2])-62*vel[2],-130.,130.)
            test=rig.CLIP_STROKE if intrude is not None and 0<=t-intrude<2.5 else 0.
            test_force=clamp(850*(test-q[3])-80*vel[3],-115.,115.)
            for j,f in zip(joints,(fz,pin_force,jam_force,test_force),strict=True):j.set_force(ecm,[f])
            forces.append([n,samples,fx,fz,pin_force,jam_force,test_force,*[plant.last_actuation[tag]["drive_torque_nm"] for tag in ("fl","fr","rl","rr")]])
        except Exception as e:errors.append(e)
    fixture.on_pre_update(update);fixture.finalize()
    try:
        ok=fixture.server().run(True,round(rig.DURATION/step)+1,False)
        if errors:raise errors[0]
        if not ok or samples!=round(rig.DURATION/period):raise RuntimeError("Truncated physical gate trial")
        proc.stdin.close();reader.join(timeout=6);buffer=[]
        while not replies.empty():buffer.append(replies.get())
        code=proc.wait(timeout=8);ending=f"LWDOOR1 END {rid} {last_requested}"
        if loss is None and (code!=0 or ending not in buffer):raise RuntimeError("Missing controller termination "+str(buffer))
        proof.update(exit_code=code,end_line=ending if ending in buffer else None,host_fallback=loss,samples=samples,
                     decision_clock="QNX CLOCK_MONOTONIC around arbiter decision" if owner else "host steady_clock")
    finally:
        if proc.poll() is None:proc.terminate();proc.wait(timeout=6)
    proof_file="native.json" if owner else "controller.json";write(out/proof_file,proof)
    ct=contacts.finish(out);(out/"contacts.json").unlink()
    compressed(out/"poses.json.gz",dict(schema="loadwise-shipping-door-poses/1",run_id=rid,link_order=order,frames=frames))
    compressed(out/"wire.json.gz",wire)
    compressed(out/"actuation.json.gz",dict(columns=["iteration","command_tick","drive_n","hoist_n","latch_n","jam_fixture_n","test_fixture_n",
                                                     "wheel_fl_nm","wheel_fr_nm","wheel_rl_nm","wheel_rr_nm"],rows=forces))
    with (out/"trace.csv").open("w",encoding="ascii",newline="") as f:
        w=csv.DictWriter(f,fieldnames=rows[0],lineterminator="\n");w.writeheader();w.writerows(rows)
    files=("world.sdf","site.json","trace.csv","poses.json.gz","wire.json.gz","actuation.json.gz","contact-packets.json.gz",proof_file)
    receipt=dict(schema="loadwise-shipping-door/1",run_id=rid,case=case,step_s=step,mode=proof["mode"],samples=samples,
        contact_packets=ct["message_count"],physics_steps=len(forces),profile=rig.PROFILE,control_period_s=period,
        sources_sha256_lf={k:source_sha256(rig.ROOT/k) for k in SOURCES},files={k:sha(out/k) for k in files})
    write(out/"trial.json",receipt)
    from gazebo_bridge.mixed_floor_check import source_evidence
    source_evidence(out,receipt,True)
    events={};last=None
    for row in rows:
        if row["phase"]!=last:events[str(row["time_s"])]=row["phase"];last=row["phase"]
    print(rid,case,events,rows[-1]["x_m"],rows[-1]["leaf_bottom_m"],ct["message_count"],flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",type=Path,required=True)
    p.add_argument("--case",choices=("nominal","jammed","obstruction"),required=True)
    p.add_argument("--step",choices=(.001,.0005),type=float,default=.001);p.add_argument("--owner-config",type=Path)
    args=p.parse_args();run(args.out,args.case,args.step,args.owner_config)
