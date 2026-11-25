"""Stage the physical unloading operation at Receiving A using its genuine recorded docking pose."""
import argparse
import csv
import gzip
import json
import math
import os
from pathlib import Path
import secrets
import xml.etree.ElementTree as ET

os.environ.setdefault("GZ_IP","127.0.0.1")
os.environ.setdefault("GZ_PARTITION","factory-shelf-"+secrets.token_hex(6))
from gz import math7 as gm, sim8 as gz
from gazebo_bridge.crossing_contacts import ContactRecorder, decode
from gazebo_bridge.crossing_trial import collision_names
from gazebo_bridge.endurance_traffic import Carrier, sha, write_json
from gazebo_bridge.forklift_trial import compressed_json, pose_vector
from gazebo_bridge.leveling_trial import joint_handle
from gazebo_bridge.pose_capture import LINK_ORDER
from sim.endurance import MODEL_ID, SPEC, aggregate, model_sha256, parts
from sim.factory_destinations import station
from sim.gazebo_world import inertial, values, world_sdf
from sim.scout_hands import block, slider
from sim.scout_world import contact_sensor

ROOT=Path(__file__).resolve().parents[1]
HEADING=math.pi/2
DT=.001
CONTROL=.02
EXPERIMENTS=("low","raised","misaligned","conveyor","occupied")


def read(path):
    return json.loads(path.read_bytes())


def quat_yaw(p):
    x,y,z,w=p[3:]
    return math.atan2(2*(w*z+x*y),1-2*(y*y+z*z))


def terminal(profile,route_id):
    selected=station(route_id)
    folder=ROOT/"results/endurance-v2"/("near" if route_id=="cell-a" else "native")/(profile+"-adaptive")
    mission=read(folder/"mission.json")
    native=read(folder/"native.json")
    poses=json.loads(gzip.decompress((folder/"poses.json.gz").read_bytes()))
    files={p:sha(folder/p) for p in ("mission.json","native.json","trace.csv","poses.json.gz")}
    if (folder/"station.json").exists():
        files["station.json"]=sha(folder/"station.json")
    if not (mission["completed"] and mission.get("route_id","cell-b")==route_id and native["mission_sha256"]==files["mission.json"]
            and native["poses_sha256"]==files["poses.json.gz"] and mission["run_id"]==poses["run_id"]==native["run_id"]):
        raise ValueError("Recorded physical docking source is unavailable")
    # The original B capture predates named stations. Independently reconstruct
    # its entire observed remaining route length before attributing it to B.
    with (folder/"trace.csv").open(encoding="utf8",newline="") as f:
        rows=list(csv.DictReader(f))
    difference=max(abs(float(r["s_m"])+float(r["clearance_m"])-selected["end_s_m"]) for r in rows)
    if difference>1e-6 or native["trace_sha256"]!=files["trace.csv"]:
        raise ValueError("Physical route trace differs from the selected destination")
    reg_x,reg_y=selected["stop_line_midpoint_xy_m"]
    registered=[reg_x,reg_y-.15]
    last=poses["frames"][-1]
    p=last["poses"][0]
    if math.hypot(p[0]-mission["terminal"]["x_m"],p[1]-mission["terminal"]["y_m"])>.001:
        raise ValueError("Terminal pose or source time differs")
    return dict(run_id=mission["run_id"],route_id=route_id,route_sha256=selected["route_sha256"],
                route_samples=len(rows),max_route_length_error_m=difference,directory=folder.relative_to(ROOT).as_posix(),files=files,
                command_seq=mission["terminal"]["command_seq"],tick=last["tick"],time_s=last["time_s"],
                base_pose=p,registered_dock_xy_m=registered)


def fixed_model(scene,name,registered):
    model=ET.SubElement(scene,"model",name=name)
    ET.SubElement(model,"pose").text=values([*registered,0.,0.,0.,HEADING])
    return model


def build_world(profile,case,source):
    root=ET.fromstring(world_sdf(profile,DT,model_id=MODEL_ID)); scene=root.find("world")
    ET.SubElement(scene,"plugin",filename="gz-sim-contact-system",name="gz::sim::systems::Contact")
    rover=scene.find("model[@name='rover']");base=rover.find("link[@name='base']")
    pose=source["base_pose"];yaw=quat_yaw(pose)
    rover.find("pose").text=values([pose[0],pose[1],0.,0.,0.,yaw])
    for tag in ("visual","collision"):
        base.remove(base.find(f"{tag}[@name='cargo']"))
    base.remove(base.find("inertial"))
    # Latch release is a staged precondition. The retainers' mass remains aboard;
    # their contact bodies retract underneath the deck before the free case is placed.
    for tag in ("fl","fr","rl","rr"):
        for role in ("visual","collision"):
            node=base.find(f"{role}[@name='latch_{tag}']/pose")
            xyzr=[float(n) for n in node.text.split()];xyzr[2]-=.025;node.text=values(xyzr)
    items=[p for p in parts(profile) if p["link"]=="base" and p["name"]!="cargo"]
    for p in items:
        if p["name"].startswith("latch_"):
            p["center_m"][2]-=.025
    base.append(ET.fromstring(inertial(*aggregate(items))))
    # Low-friction transfer facing is a workcell assumption local to this stage.
    for f in base.findall("collision[@name='tray']/surface/friction/ode/*"):
        f.text=".09"
    x,y,z=SPEC["profiles"][profile]
    deck=z-SPEC["payload"]["dimensions_m"][2]/2
    model=ET.SubElement(scene,"model",name="free_case")
    ET.SubElement(model,"pose").text=values([pose[0]+math.cos(yaw)*x-math.sin(yaw)*y,
                                            pose[1]+math.sin(yaw)*x+math.cos(yaw)*y,z,0.,0.,yaw])
    body=block(model,"parcel",[0,0,0],SPEC["payload"]["dimensions_m"],30,".95 .26 .03",.08,"case")
    contact_sensor(body,"case")
    body.find("sensor").append(ET.fromstring("<update_rate>100</update_rate>"))
    ztop=deck+(.09 if case=="misaligned" else -.001)
    registered=source["registered_dock_xy_m"]
    shelf=fixed_model(scene,"receiver",registered);ET.SubElement(shelf,"static").text="true"
    span=1.32 if case in ("conveyor","occupied") else .90
    block(shelf,"shelf",[-.07,.27+span/2,ztop-.025],[.68,span,.05],25,".32 .42 .45",.10,"support")
    if case=="occupied":
        m=fixed_model(scene,"queued_crate",registered);ET.SubElement(m,"static").text="true"
        block(m,"queue",[-.07,1.15,ztop+.08],[.38,.25,.16],30,".4 .4 .4",.12,"occupied")
    actuator=fixed_model(scene,"station_drive",registered)
    block(actuator,"pad",[-.07,-.245,deck+.054],[.27,.025,.075],1.2,".26 .36 .38",.14,"pusher")
    slider(actuator,"extension","world","pad",(0,1,0),0.,.99,180.)
    return ET.tostring(root,encoding="unicode")


def run(args):
    from runtime.factory_handoff import HandoffSession
    case=args.case
    conveyor=case in ("conveyor","occupied")
    profile="raised_centered" if case=="raised" else "low_centered"
    out=args.out.resolve()
    if out.exists() and any(out.iterdir()):
        raise ValueError("Choose a new output directory")
    out.mkdir(parents=True,exist_ok=True)
    route_id="cell-b" if conveyor else "cell-a"
    source=terminal(profile,route_id)
    registration=source["registered_dock_xy_m"]
    file=out/"world.sdf"
    file.write_text(build_world(profile,case,source),encoding="utf8",newline="\n")
    fixture=gz.TestFixture(str(file)); contacts=ContactRecorder()
    links={};frames=[];rows=[];car=None;axis=None;err=None
    force=pusher_target=belt_force=wheel_force=0.
    complete_at=None;initial=None;mass_readback={};shelf_top=0.
    observed_packets=0;last_solver_support=-1.
    session_opts={k:getattr(args,k) for k in ("owner_config","deployment","proof","handoff_build") if getattr(args,k)}
    with HandoffSession(output=out,source_run=source["run_id"],kind="conveyor" if conveyor else "shelf",
                        station_id=route_id,**session_opts) as interlock:
        def update(info,ecm):
            nonlocal car,axis,err,force,pusher_target,belt_force,wheel_force,complete_at,initial,shelf_top
            nonlocal observed_packets,last_solver_support
            if err:
                return
            try:
                n=info.iterations-1
                if car is None:
                    world=gz.World(gz.world_entity(ecm))
                    car=Carrier(ecm,"rover")
                    for key,model_id,link_id in (("case","free_case","parcel"),("pusher","station_drive","pad"),("shelf","receiver","shelf")):
                        model=gz.Model(world.model_by_name(ecm,model_id))
                        links[key]=gz.Link(model.link_by_name(ecm,link_id))
                        links[key].enable_velocity_checks(ecm)
                        if key=="pusher":
                            axis=joint_handle(model,"extension",ecm)
                    contacts.entities=collision_names(ecm,world,file)
                    shelf_top=links["shelf"].world_pose(ecm).pos().z()+.025
                    mass_readback.update(carrier_kg=sum(q.world_inertial(ecm).mass_matrix().mass() for q in car.links),
                                         free_case_kg=links["case"].world_inertial(ecm).mass_matrix().mass())
                q,dq=axis.position(ecm),axis.velocity(ecm)
                if not q or not dq:
                    return
                if n>=500 and (n-500)%20==0:
                    seq=len(rows)+1;t=(seq-1)*CONTROL
                    body=car.sample(ecm);parcel=pose_vector(links["case"],ecm)
                    v=links["case"].world_linear_velocity(ecm);speed=v.length()
                    if initial is None:
                        initial=dict(x=parcel[0],y=parcel[1],cx=body["x_m"],cy=body["y_m"])
                    progress=initial["x"]-parcel[0]
                    gap=parcel[2]-.08-shelf_top
                    side=registration[0]-parcel[0]
                    with contacts.lock:
                        packets=contacts.packets[observed_packets:]
                        observed_packets+=len(packets)
                    for packet in packets:
                        for event in decode(packet):
                            names={contacts.entities.get(str(event[k]["id"]),"") for k in ("collision1","collision2")}
                            if names=={"receiver::shelf::support","free_case::parcel::case"} and event["points"]:
                                last_solver_support=max(last_solver_support,event["sim_s"])
                    contact=(side>.27-.125 and abs(gap)<.006 and abs(parcel[1]-(registration[1]-.07))<.18
                             and 0<=n*DT-last_solver_support<=.055)
                    retained=contact and progress>=.675 and speed<.032
                    err_pos=math.hypot(body["x_m"]-registration[0],body["y_m"]-registration[1])
                    deck=SPEC["profiles"][profile][2]-.08+car.base.world_pose(ecm).pos().z()
                    blocked=bool(gz.World(gz.world_entity(ecm)).model_by_name(ecm,"queued_crate"))
                    ret=initial["cy"]-body["y_m"]
                    decision=interlock.decide(seq,seq,err_pos,abs(body["speed_mps"]),deck-shelf_top,
                        not blocked,contact,retained,progress,0.,pusher_clear=q[0]<.06,
                        downstream_clear=not blocked,downstream_received=progress>=1.12)
                    target=decision["target_mps"]
                    phase=decision["phase"]
                    pullback=phase in ("COMPLETE","CONVEY") or decision["reason"]=="WITHDRAW_PUSHER"
                    if pullback:
                        pusher_target=max(0.,pusher_target-.35*CONTROL)
                    else:
                        pusher_target=min(.97,pusher_target+target*CONTROL)
                    # At station completion, retreat under measured wheel speed feedback.
                    if phase=="COMPLETE" and complete_at is None:
                        complete_at=t
                    retreat_target=-min(.28,max(0.,(.75-ret)*1.8)) if complete_at is not None else 0.
                    wheel_force=max(-90.,min(90.,300*(retreat_target-body["speed_mps"])))
                    belt_speed=decision.get("belt_mps",0.)
                    belt_force=0.
                    if conveyor and contact and (decision.get("belt_permit") or (complete_at is not None and not blocked)):
                        # Equivalent belt traction at the case/support interface. The
                        # static bed supplies vertical support; no prescribed case pose.
                        belt_force=max(-.22*30*SPEC["gravity_mps2"],min(.22*30*SPEC["gravity_mps2"],
                                       700*(belt_speed+v.x())+(.11*30*SPEC["gravity_mps2"] if belt_speed>0 else 0.)))
                    row=dict(time_s=round(t,6),solver_time_s=n*DT,seq=seq,phase=phase,reason=decision["reason"],
                             permit=decision.get("permit",False),target_mps=target,belt_mps=belt_speed,
                             belt_permit=bool(decision.get("belt_permit")),belt_force_n=belt_force,
                             progress_m=progress,case_x_m=parcel[0],case_y_m=parcel[1],case_z_m=parcel[2],case_speed_mps=speed,
                             deck_z_m=deck,shelf_z_m=shelf_top,receiver_contact=contact,retained=retained,
                             solver_support_time_s=last_solver_support,
                             dock_error_m=err_pos,chassis_speed_mps=body["speed_mps"],retreat_m=ret,
                             pusher_q_m=q[0],pusher_ref_m=pusher_target,force_n=force)
                    rows.append(row)
                    compact=lambda v:[round(a,9) for a in v]
                    frames.append(dict(seq=seq,time_s=row["time_s"],poses=car.pose_array(ecm)+
                                       [compact(pose_vector(links[k],ecm)) for k in ("case","pusher","shelf")]))
                force=max(-180.,min(180.,3200*(pusher_target-q[0])-95*dq[0]))
                axis.set_force(ecm,[force]);car.apply(ecm,0.,wheel_force)
                if belt_force:
                    links["case"].add_world_force(ecm,gm.Vector3d(-belt_force,0.,0.),gm.Vector3d(0.,0.,-.08))
            except Exception as e:
                err=e
        fixture.on_pre_update(update);fixture.finalize()
        horizon=3.5 if case in ("misaligned","occupied") else 23.5 if conveyor else 16.5
        if not fixture.server().run(True,round(horizon/DT)+1,False) or err:
            raise err or RuntimeError("Gazebo runtime stopped")
        run_id=interlock.run_id
    journal=contacts.finish(out)
    # Preserve the original solver packets. The large redundant raw JSON is
    # represented by compressed lossless data for this high-cadence cargo sensor.
    (out/"contacts.json.gz").write_bytes(gzip.compress((out/"contacts.json").read_bytes(),mtime=0))
    (out/"contacts.json").unlink()
    with (out/"trace.csv").open("w",newline="",encoding="utf8") as f:
        w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
    compressed_json(out/"poses.json.gz",dict(schema="loadwise-factory-shelf-poses/1",run_id=run_id,
                    source_run=source["run_id"],model_id=MODEL_ID,model_sha256=model_sha256(),
                    link_order=LINK_ORDER+["case","pusher","shelf"],frames=frames))
    last=rows[-1];shelf_events=[];tray_events=[]
    for event in journal["contacts"]:
        names={journal["entities"].get(str(event[k]["id"]),"") for k in ("collision1","collision2")}
        if "free_case::parcel::case" in names and event["points"]:
            if "receiver::shelf::support" in names:shelf_events.append(event["sim_s"])
            if "rover::base::tray" in names:tray_events.append(event["sim_s"])
    mass_ok=abs(mass_readback["carrier_kg"]-31.64)<1e-6 and abs(mass_readback["free_case_kg"]-30)<1e-6
    allowed=case not in ("misaligned","occupied")
    success=(bool(shelf_events) and max(shelf_events)>horizon-.20 and bool(tray_events) and
             complete_at is not None and last["retreat_m"]>.65 and last["case_speed_mps"]<.035 and
             .675<last["progress_m"]<(.78 if not conveyor else 1.22) and
             (not conveyor or (last["progress_m"]>=1.1 and any(r["belt_permit"] and r["belt_force_n"]>0 for r in rows))))
    protected=not any(r["permit"] or r["belt_permit"] for r in rows) and abs(last["progress_m"])<.02
    passed=bool(mass_ok and (success if allowed else protected))
    names=("world.sdf","poses.json.gz","trace.csv","contacts.json.gz","contact-packets.json.gz")
    result=dict(schema="loadwise-factory-shelf/1",case=case,receiver="conveyor" if conveyor else "shelf",
                control="QNX 8.0" if args.owner_config else "HOST REFERENCE",run_id=run_id,model_id=MODEL_ID,
                model_sha256=model_sha256(),profile=profile,source_dock=source,step_s=DT,sample_period_s=CONTROL,
                frames=len(rows),instantiated=mass_readback,stage="Post-dock experiment reinitialized level and at rest",
                shelf_top_m=shelf_top,status="PASS" if passed else "FAIL",transfer_completed=bool(success),
                last=last,first_complete_s=complete_at,shelf_contact_events=len(shelf_events),tray_contact_events=len(tray_events),
                final_shelf_contact_solver_s=max(shelf_events,default=None),files={k:sha(out/k) for k in names})
    write_json(out/"trial.json",result)
    print(json.dumps({k:result[k] for k in ("case","status","first_complete_s","shelf_contact_events","tray_contact_events","last")}))
    return 0 if passed else 1


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--case",required=True,choices=EXPERIMENTS)
    p.add_argument("--out",required=True,type=Path)
    for arg in ("owner-config","deployment","proof","handoff-build"):
        p.add_argument("--"+arg,type=Path)
    raise SystemExit(run(p.parse_args()))
