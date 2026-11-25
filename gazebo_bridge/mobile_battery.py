"""Mobile Endurance battery handover with two independently free cases and bounded rollers."""
import argparse
import csv
import hashlib
import os
from pathlib import Path
import secrets
import subprocess

from gazebo_bridge.mixed_floor import compressed,write
from scripts.provenance import source_sha256
from sim import mobile_battery as rig

ROOT=rig.ROOT
LINKS={"carrier":rig.CAR_LINKS,"dock":["base","shuttle"],"outgoing":["body"],"replacement":["body"]}
PERIOD=.01
DURATION=33.
SOURCES=("sim/mobile_battery.py","sim/battery_exchange.py","gazebo_bridge/mobile_battery.py","runtime/mobile_battery_qnx.py",
         "gazebo_bridge/endurance_plant.py","sim/endurance.py","sim/endurance-v2.json")


def bounded(v,limit):
    return max(-limit,min(limit,v))


def run(out,step,wrong_id,owner=None):
    from gz import math7 as gm
    from gazebo_bridge.crossing_contacts import ContactRecorder,decode
    from gazebo_bridge.endurance_traffic import Carrier
    from gazebo_bridge.forklift_trial import gz,pose_vector
    from gazebo_bridge.leveling_trial import joint_handle
    from runtime.mobile_battery_qnx import MobileBatterySession
    out.mkdir(parents=True,exist_ok=False);world=rig.make_world(step)
    (out/"world.sdf").write_bytes(world);rid="mobile-exchange-"+secrets.token_hex(8)
    digest=hashlib.sha256(world).hexdigest();params=rig.loaded_parameters();bx=rig.DOCK_X+rig.SLOT_X;by=rig.TRACK_Y
    plan=dict(start_x_m=rig.START_X,dock_x_m=rig.DOCK_X,exit_x_m=rig.END_X,y_m=by,seat_x_local_m=rig.SLOT_X,
              approach_stop_line_x_m=rig.DOCK_X+.20,departure_stop_line_x_m=rig.END_X+.20,
              external_free_pack_kg=rig.PACK_MASS,service_deck_z_m=rig.DECK,loaded=params,roller_force_limit_n=32.,
              contact_freshness_s=.035,registered_id="M72",replacement_id="M19" if wrong_id else "M72",
              dock_max_xy_error_m=[.012,.018],dock_max_speed_mps=.023,floor_step_s=step,
              fixture="Side-loading retrofit on Endurance empty tray; separate mechanical transfer and road motion",
              auxiliary_switches="Digital isolation, replacement-tag and continuity inputs; no analogue electrical simulation")
    write(out/"plan.json",plan);os.environ["GZ_PARTITION"]=rid
    fixture=gz.TestFixture(str((out/"world.sdf").resolve()));sensor=ContactRecorder()
    car=None;links={};joints={};reads=0;positive={};frames=[];rows=[];errors=[]
    q_index=0.;q_lock=0.;force_x=0.;roller={k:0. for k in ("outgoing","replacement")}
    support={k:"" for k in roller};ready=True;isolated=False;latched=True
    previous="HOLD";duration=0.;departing=False;registered=False
    with MobileBatterySession(out,owner,rid,digest) as ctrl:
        def update(info,ecm):
            nonlocal car,reads,q_index,q_lock,force_x,ready,isolated,latched,previous,duration,departing,registered
            if errors:return
            try:
                n=int(info.iterations)-1;t=n*step
                if car is None:
                    car=Carrier(ecm,"carrier");w=gz.World(gz.world_entity(ecm))
                    for key,names in LINKS.items():
                        m=gz.Model(w.model_by_name(ecm,key))
                        links[key]=[gz.Link(m.link_by_name(ecm,link)) for link in names]
                        if key in roller:links[key][0].enable_velocity_checks(ecm)
                        if key in ("carrier","dock"):
                            axis="unlock" if key=="carrier" else "index_axis"
                            joints[axis]=joint_handle(m,axis,ecm)
                if not n or not joints["index_axis"].velocity(ecm):return
                i=joints["index_axis"].position(ecm)[0];iv=joints["index_axis"].velocity(ecm)[0]
                lock=joints["unlock"].position(ecm)[0];lv=joints["unlock"].velocity(ecm)[0]
                state=car.sample(ecm)
                if n%round(PERIOD/step)==0:
                    seq=round(t/PERIOD)
                    with sensor.lock:
                        packets=sensor.packets[reads:];reads=len(sensor.packets)
                    for packet in packets:
                        for hit in decode(packet):
                            if hit["points"]:
                                pair=tuple(sorted((hit["collision1"]["name"],hit["collision2"]["name"])))
                                positive[pair]=max(positive.get(pair,-1.),hit["sim_s"])
                    def stamp(pack,other):
                        return positive.get(tuple(sorted((pack+"::body::solid",other))),-1.)
                    def touching(pack,other):return 0<=t-stamp(pack,other)<=plan["contact_freshness_s"]
                    poses={key:[pose_vector(link,ecm) for link in bodies] for key,bodies in links.items()}
                    x,y=state["x_m"],state["y_m"];speed=state["speed_mps"]
                    old=poses["outgoing"][0];fresh=poses["replacement"][0]
                    if lock>=.067:latched=False
                    elif lock<=.003:latched=True
                    at_dock=abs(x-rig.DOCK_X)<.012 and abs(y-by)<.018 and abs(state["yaw_rad"])<.02
                    stationary=abs(speed)<.023
                    if at_dock and stationary and not departing:registered=True
                    old_stow=abs(old[1]-(by-rig.bay.STROKE))<.016 and touching("outgoing","dock::shuttle::solid")
                    aligned=abs(i-rig.bay.PITCH)<.003 and abs(iv)<.023
                    seated=(abs(fresh[0]-(x+rig.SLOT_X))<.015 and abs(fresh[1]-y)<.017 and touching("replacement","carrier::base::tray")
                            and touching("replacement","carrier::base::bay_stop"))
                    obs=dict(docked=at_dock,stationary=stationary,isolated=isolated,latched=latched,old_out=old_stow,
                             indexed=aligned,seated=seated,id_ok=not wrong_id,power_ready=ready,age_ms=0.)
                    goal=rig.END_X if departing else rig.DOCK_X
                    remaining=max(0.,goal-x)
                    want=min(.32,1.45*remaining) if (not registered or departing) and t>.6 else 0.
                    # The longitudinal lane continues past the selected stop checkpoint.
                    free=max(0.,goal+.20-x)
                    departure_request=departing
                    d=ctrl.decide(seq,t,obs,requested_mps=want,speed_mps=speed,clearance_m=free,departing=departure_request,params=params)
                    action=d["action"]
                    if action!=previous:duration=0.
                    duration+=PERIOD
                    if action=="HOLD" and previous=="INDEX":q_index=i
                    if action=="HOLD" and previous in ("UNLOCK","LATCH"):q_lock=lock
                    if action=="ISOLATE" and duration>=.12:isolated=True;ready=False
                    if action=="ENERGIZE" and duration>=.18:isolated=False;ready=True
                    if action=="UNLOCK":q_lock=min(.074,q_lock+.075*PERIOD)
                    if action=="LATCH":q_lock=max(0.,q_lock-.075*PERIOD)
                    if action=="INDEX":q_index=min(rig.bay.PITCH,q_index+.12*PERIOD)
                    if action=="DEPART":departing=True
                    previous=action
                    # Powered roller effort is applied only on observed mechanical support.
                    # Exert the equal and opposite force on that support, including the rover.
                    for key in roller:
                        on_car=touching(key,"carrier::base::tray")
                        on_dock=touching(key,"dock::shuttle::solid")
                        support[key]="carrier" if on_car else "dock" if on_dock else ""
                        roller[key]=0.
                        if not support[key] or not (at_dock and stationary):continue
                        if (key,action)==("outgoing","EXTRACT"):target=by-rig.bay.STROKE-.015
                        elif (key,action)==("replacement","INSERT"):target=y+.018
                        else:continue
                        error=target-poses[key][0][1];v=links[key][0].world_linear_velocity(ecm).y()
                        velocity=bounded(2.7*error,.15)
                        roller[key]=bounded(125*(velocity-v)+bounded(390*error,10.),32.)
                    target=d["approved_mps"];mass=params["mass_kg"]
                    force_x=mass*max(-d["brake_mps2"],min(d["advance_mps2"],7.5*(target-speed)))
                    if registered and not departing:
                        force_x+=bounded(290*(rig.DOCK_X-x),3.)
                    drive_moment=bounded(force_x,rig.SPEC["brake_force_n"])*rig.SPEC["wheel_radius_m"]/4
                    row=dict(tick=seq,time_s=round(t,6),requested_mps=want,speed_mps=speed,approved_mps=target,clearance_m=free,
                        x_m=x,y_m=y,yaw_rad=state["yaw_rad"],departure_request=int(departure_request),departing=int(departing),
                        **{k:int(v) if isinstance(v,bool) else v for k,v in obs.items()},
                        action=action,reason=d["reason"],drive_reason=d["drive_reason"],nominal_after_interlock_mps=d["nominal_after_interlock_mps"],
                        departure_latched=int(d["departure_latched"]),advance_mps2=d["advance_mps2"],brake_mps2=d["brake_mps2"],
                        index_m=i,index_target_m=q_index,lock_m=lock,lock_target_m=q_lock,drive_force_n=force_x,wheel_torque_nm=drive_moment,
                        old_roller_n=roller["outgoing"],new_roller_n=roller["replacement"],old_surface=support["outgoing"],new_surface=support["replacement"],
                        old_x_m=old[0],old_y_m=old[1],old_z_m=old[2],new_x_m=fresh[0],new_y_m=fresh[1],new_z_m=fresh[2],
                        backstop_contact_s=stamp("replacement","carrier::base::bay_stop"))
                    rows.append(row)
                    if seq%2==0:frames.append(dict(tick=seq,time_s=round(t,6),poses=poses))
                steer=bounded(2.0*(by-state["y_m"])-1.3*state["yaw_rad"],.16)
                car.apply(ecm,steer,force_x)
                joints["unlock"].set_force(ecm,[bounded(690*(q_lock-lock)-20*lv+.3*9.80665,38.)])
                joints["index_axis"].set_force(ecm,[bounded(3500*(q_index-i)-210*iv,135.)])
                for key,f in roller.items():
                    if f:
                        case=links[key][0]
                        case.add_world_force(ecm,gm.Vector3d(0,f,0),gm.Vector3d(0,0,-rig.PACK_SIZE[2]/2))
                        counter=links["carrier"][0] if support[key]=="carrier" else links["dock"][1]
                        rp=counter.world_pose(ecm);pp=case.world_pose(ecm).pos()
                        rel=rp.rot().rotate_vector_reverse(pp-gm.Vector3d(0,0,rig.PACK_SIZE[2]/2)-rp.pos())
                        counter.add_world_force(ecm,gm.Vector3d(0,-f,0),rel)
            except Exception as err:errors.append(err)
        fixture.on_pre_update(update);fixture.finalize()
        ok=fixture.server().run(True,round(DURATION/step)+1,False)
    sensor.finish(out);(out/"contacts.json").unlink()
    if errors:raise errors[0]
    if not ok or len(rows)!=round(DURATION/PERIOD):raise RuntimeError("Incomplete mobile trial")
    compressed(out/"poses.json.gz",dict(schema="loadwise-mobile-battery-poses/1",run_id=rid,link_order=LINKS,frames=frames))
    with (out/"trace.csv").open("w",newline="",encoding="utf8") as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator="\n");writer.writeheader();writer.writerows(rows)
    names=("plan.json","world.sdf","poses.json.gz","trace.csv","contact-packets.json.gz")
    captured=dict(schema="loadwise-mobile-battery/1",run_id=rid,wrong_id=wrong_id,mode="native-lockstep" if owner else "host-reference",
                  source_revision=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip(),
                  dirty=bool(subprocess.check_output(["git","status","--porcelain"],cwd=ROOT)),step_s=step,rows=len(rows),frames=len(frames),
                  sources_sha256_lf={k:source_sha256(ROOT/k) for k in SOURCES},files={k:hashlib.sha256((out/k).read_bytes()).hexdigest() for k in names})
    write(out/"trial.json",captured)
    from gazebo_bridge.mixed_floor_check import source_evidence
    source_evidence(out,captured,True)
    return captured


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",type=Path,required=True)
    p.add_argument("--step",type=float,choices=(.001,.0005),default=.001);p.add_argument("--wrong-id",action="store_true")
    p.add_argument("--owner-config",type=Path);args=p.parse_args()
    print(run(args.out,args.step,args.wrong_id,args.owner_config)["run_id"])
