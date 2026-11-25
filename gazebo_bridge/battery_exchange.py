"""Advance the physical two-pack exchange fixture under one sequenced controller."""
import argparse
from contextlib import nullcontext
import csv
import hashlib
import os
from pathlib import Path
import secrets
import subprocess

from gazebo_bridge.mixed_floor import compressed,write
from scripts.provenance import source_sha256
from sim import battery_exchange as rig

ROOT=rig.ROOT
PERIOD=.01
DURATION=18.
LINKS={"station":("base","shuttle","outgoing","replacement"),"dock_lock":("post","bolt")}
AXES=("index_axis","withdraw","insert","unlock")
# Independent position references advance at a finite rate in the permitted direction.
MOVES={"UNLOCK":("unlock",rig.LIFT,.075),"EXTRACT":("withdraw",rig.STROKE,.165),
       "INDEX":("index_axis",rig.PITCH,.19),"INSERT":("insert",rig.STROKE+.0025,.165),
       "LATCH":("unlock",0.,.075)}
SOURCES=("sim/battery_exchange.py","sim/outbound_arm.py","gazebo_bridge/battery_exchange.py",
         "runtime/battery_interlock.py","runtime/battery_interlock.cpp","sim/endurance-v2.json")


def run(out,step,wrong_id,owner=None):
    from gazebo_bridge.crossing_contacts import ContactRecorder,decode
    from gazebo_bridge.forklift_trial import gz,pose_vector
    from gazebo_bridge.leveling_trial import joint_handle
    from runtime.battery_interlock import BatterySession,Reference
    out.mkdir(parents=True,exist_ok=False)
    world=rig.make_world(step)
    model_sha=hashlib.sha256(world).hexdigest()
    (out/"world.sdf").write_bytes(world)
    rid="exchange-"+secrets.token_hex(8)
    mass,dim,z=rig.pack_spec()
    outgoing="PACK-OUT-61"; incoming="PACK-BLUE-19" if wrong_id else "PACK-ORANGE-72"
    plan=dict(schema="loadwise-dock-exchange-plan/1",mode="stationary dock fixture",origin_xyz_m=rig.BASE,
              active_pack_mass_kg=mass,spare_pack_mass_kg=mass,pack_size_m=dim,seat_center_z_m=z,
              pack_id={"outgoing":outgoing,"replacement":incoming,"registered_replacement":"PACK-ORANGE-72"},
              actual_docked_fixture=True,stroke_m=rig.STROKE,index_pitch_m=rig.PITCH,bolt_lift_m=rig.LIFT,
              min_unlock_m=.067,max_closed_m=.003,stowed_m=rig.STROKE-.003,indexed_m=rig.PITCH-.0025,
              seating_xy_tolerance_m=.004,contact_age_limit_s=.040,force_limits_n=rig.CAPS,
              standing_switch="Rigidly grounded surveyed cell",electrical_switches="Simulated isolation and continuity acknowledgements, 120 and 180 ms",
              hall_world="results/endurance-v2/outbound-dispatch/outfeed/world.sdf",hall_sha256=hashlib.sha256(rig.HALL.read_bytes()).hexdigest())
    write(out/"plan.json",plan)
    os.environ["GZ_PARTITION"]=rid
    fixture=gz.TestFixture(str((out/"world.sdf").resolve()));contacts=ContactRecorder()
    links={}; joints={}; frames=[]; rows=[]; errors=[]
    stamp=-1.;received=0; isolated=False;ready=True;latched=True;request_age=0.;last=None
    reference={k:0. for k in AXES}; efforts={k:0. for k in AXES}
    kp={"index_axis":3900.,"withdraw":2500.,"insert":2500.,"unlock":690.}
    kd={"index_axis":410.,"withdraw":104.,"insert":104.,"unlock":20.}
    native=BatterySession(out,owner,rid,model_sha) if owner else nullcontext(Reference())
    with native as ctrl:
        def update(info,ecm):
            nonlocal received,stamp,isolated,ready,latched,request_age,last
            if errors:return
            try:
                n=int(info.iterations)-1;t=n*step
                if not links:
                    w=gz.World(gz.world_entity(ecm))
                    for name,order in LINKS.items():
                        m=gz.Model(w.model_by_name(ecm,name))
                        links[name]=[gz.Link(m.link_by_name(ecm,k)) for k in order]
                        for axis in (AXES[:3] if name=="station" else AXES[3:]):joints[axis]=joint_handle(m,axis,ecm)
                if n<=0 or not joints["withdraw"].velocity(ecm):return
                q={k:j.position(ecm)[0] for k,j in joints.items()}
                dq={k:j.velocity(ecm)[0] for k,j in joints.items()}
                if n%round(PERIOD/step)==0:
                    seq=round(t/PERIOD)
                    with contacts.lock:
                        new=contacts.packets[received:];received=len(contacts.packets)
                    for packet in new:
                        for hit in decode(packet):
                            if hit["points"] and {hit["collision1"]["name"],hit["collision2"]["name"]}=={"dock_seat::backstop::solid","station::replacement::solid"}:
                                stamp=max(stamp,hit["sim_s"])
                    poses={name:[pose_vector(v,ecm) for v in handles] for name,handles in links.items()}
                    ox,oy,oz=poses["station"][2][:3];x,y,fz=poses["station"][3][:3]
                    if q["unlock"]>=plan["min_unlock_m"]:latched=False
                    elif q["unlock"]<=plan["max_closed_m"]:latched=True
                    seated=(abs(x-rig.BASE[0])<=plan["seating_xy_tolerance_m"] and abs(y-rig.BASE[1])<=plan["seating_xy_tolerance_m"]
                            and 0<=t-stamp<=plan["contact_age_limit_s"] and abs(dq["insert"])<.025)
                    obs=dict(docked=True,stationary=True,isolated=isolated,latched=latched,
                             old_out=q["withdraw"]>=plan["stowed_m"] and abs(dq["withdraw"])<.023,
                             indexed=q["index_axis"]>=plan["indexed_m"] and abs(dq["index_axis"])<.023,
                             seated=seated,id_ok=incoming==plan["pack_id"]["registered_replacement"],power_ready=ready,age_ms=0.)
                    decision=ctrl.decide(seq,t,obs);act=decision["action"]
                    if act!=last:request_age=0.
                    request_age+=PERIOD
                    if act=="HOLD" and last in MOVES:
                        k=MOVES[last][0];reference[k]=q[k]
                    if act in MOVES:
                        k,goal,speed=MOVES[act]
                        error=goal-reference[k]
                        reference[k]+=max(-speed*PERIOD,min(speed*PERIOD,error))
                    elif act=="ISOLATE" and request_age>=.12:isolated=True;ready=False
                    elif act=="ENERGIZE" and request_age>=.18:isolated=False;ready=True
                    elif act not in ("HOLD","DEPART","ISOLATE","ENERGIZE"):raise ValueError("Unrecognized station action "+act)
                    last=act
                    row=dict(tick=seq,time_s=round(t,6),action=act,reason=decision["reason"],**{k:int(v) if isinstance(v,bool) else v for k,v in obs.items()},
                             seat_contact_s=stamp,outgoing_x_m=ox,outgoing_y_m=oy,outgoing_z_m=oz,replacement_x_m=x,replacement_y_m=y,replacement_z_m=fz)
                    for k in AXES:row.update({k:q[k],k+"_mps":dq[k],k+"_target":reference[k],k+"_effort":efforts[k]})
                    rows.append(row)
                    if seq%2==0:frames.append(dict(tick=seq,time_s=round(t,6),poses=poses))
                for k,j in joints.items():
                    gravity=.30*9.80665 if k=="unlock" else 0.
                    efforts[k]=max(-rig.CAPS[k],min(rig.CAPS[k],kp[k]*(reference[k]-q[k])-kd[k]*dq[k]+gravity))
                    j.set_force(ecm,[efforts[k]])
            except Exception as err:errors.append(err)
        fixture.on_pre_update(update);fixture.finalize();ok=fixture.server().run(True,round(DURATION/step)+1,False)
    contacts.finish(out)
    (out/"contacts.json").unlink()
    if errors:raise errors[0]
    if not ok or len(rows)!=round(DURATION/PERIOD):raise RuntimeError("Incomplete battery exchange")
    compressed(out/"poses.json.gz",dict(schema="loadwise-battery-exchange-poses/1",run_id=rid,link_order=LINKS,frames=frames))
    with (out/"trace.csv").open("w",newline="",encoding="utf8") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator="\n");w.writeheader();w.writerows(rows)
    files=("world.sdf","plan.json","trace.csv","poses.json.gz","contact-packets.json.gz")
    trial=dict(schema="loadwise-battery-exchange/1",run_id=rid,mode="native-lockstep" if owner else "host-reference",
          controller="QNX 8.0" if owner else "host commission reference",actuator_owner="host bounded force servos",
          simulation="Gazebo Harmonic / DART",step_s=step,wrong_id=wrong_id,physical_samples=len(rows),pose_frames=len(frames),
          source_revision=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip(),
          dirty=bool(subprocess.check_output(["git","status","--porcelain"],cwd=ROOT)),
          sources_sha256_lf={p:source_sha256(ROOT/p) for p in SOURCES},
          files={p:hashlib.sha256((out/p).read_bytes()).hexdigest() for p in files})
    write(out/"trial.json",trial)
    from gazebo_bridge.mixed_floor_check import source_evidence
    source_evidence(out,trial,True)
    return trial


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",required=True,type=Path);p.add_argument("--owner-config",type=Path)
    p.add_argument("--step",type=float,choices=(.001,.0005),default=.001);p.add_argument("--wrong-id",action="store_true")
    args=p.parse_args();print(run(args.out,args.step,args.wrong_id,args.owner_config)["run_id"])
