"""Drive the empty shoulder-v2 Scout between the two registered E cabinets."""
import argparse
import csv
import gzip
import hashlib
import math
import os
from pathlib import Path
import secrets
import subprocess
import xml.etree.ElementTree as ET

from gazebo_bridge.mixed_floor import compressed, write
from gazebo_bridge.mixed_floor_world import ROOT, read, sha
from gazebo_bridge.scout_shoulder_control import arm_forces, derive_plant
from gazebo_bridge.industrial_control import wheel_command
from scripts.provenance import source_sha256
from sim.scout_shoulder_v2 import make_world

FOLDER=ROOT/"results/endurance-v2/outbound-service"
PLAN=FOLDER/"plan.json"
MODEL="balance_scout"
ARMS=tuple(f"{part}_{side}" for side in ("l","r") for part in ("shoulder","deck_pivot","elbow","wrist_pitch","close"))
SOURCES=("gazebo_bridge/outbound_service.py","runtime/outbound_service_qnx.py","gazebo_bridge/scout_shoulder_control.py",
         "gazebo_bridge/industrial_control.py","sim/scout_shoulder_v2.py","sim/scout_industrial_pickup.py")


def world_and_plant(p):
    hall=ROOT/p["hall_world"]
    if sha(hall)!=p["hall_sha256"] or sha(ROOT/p["layout"])!=p["layout_sha256"]:
        raise ValueError("Frozen E hall changed")
    result=ET.parse(hall).getroot()
    world=result.find("world")
    world.set("name","outbound_scout_service")
    for m in list(world.findall("model")):
        if m.findtext("static","false").lower() not in ("1","true"):
            world.remove(m)
    rig=ET.fromstring(make_world(p["step_s"]))
    rig.find("world/gravity").text=world.findtext("gravity")
    plant=derive_plant(ET.tostring(rig))
    robot=rig.find(f"world/model[@name='{MODEL}']")
    z=robot.findtext("pose").split()[2]
    x,y=p["start_xy_m"]
    robot.find("pose").text=f"{x} {y} {z} 0 0 {p['heading_rad']}"
    for link in robot.findall("link"):
        for sensor in link.findall("sensor"):
            link.remove(sensor)
    world.append(robot)
    world.append(rig.find("world/plugin[@name='gz::sim::systems::Contact']"))
    for side in ("left","right"):
        link=robot.find(f"link[@name='{side}']")
        sensor=ET.SubElement(link,"sensor",name="observe_ground",type="contact")
        ET.SubElement(sensor,"always_on").text="true"
        ET.SubElement(sensor,"update_rate").text="100"
        hit=ET.SubElement(sensor,"contact")
        ET.SubElement(hit,"collision").text="tire"
        ET.SubElement(hit,"topic").text="/loadwise/crossing/contact"
    return ET.tostring(result,encoding="utf-8",xml_declaration=True),plant


def reference(t,p):
    # Quintic point-to-point reference, including zero initial/final velocity and acceleration.
    distance=math.dist(p["start_xy_m"],p["goal_xy_m"])
    duration=p["travel_schedule_s"]
    u=max(0.,min(1.,(t-p["departure_s"])/duration))
    return distance*u**3*(10-15*u+6*u*u),distance*30*u*u*(1-u)**2/duration


def run(out,p,session=None):
    from gazebo_bridge.crossing_contacts import ContactRecorder
    from gazebo_bridge.forklift_trial import gz, pose_vector
    from gazebo_bridge.industrial_floor_native import clearance_inputs, wire_values
    from gazebo_bridge.leveling_trial import joint_handle
    out.mkdir(parents=True,exist_ok=False)
    world,plant=world_and_plant(p)
    order=[l.get("name") for l in ET.fromstring(world).find(f"world/model[@name='{MODEL}']").findall("link")]
    (out/"world.sdf").write_bytes(world)
    (out/"plan.json").write_bytes(PLAN.read_bytes())
    rid="scout-service-"+secrets.token_hex(8)
    os.environ["GZ_PARTITION"]=rid
    fixture=gz.TestFixture(str((out/"world.sdf").resolve()))
    contacts=ContactRecorder()
    steps=round(p["control_interval_s"]/p["step_s"])
    camera_stride=round(p["pose_interval_s"]/p["control_interval_s"])
    if session:
        session.configure("wheels",plant.config)
    links={};joints={};applied={};frames=[];rows=[];errors=[]
    flat=((-100.,0.),(100.,0.))
    def update(info,ecm):
        if errors:return
        try:
            n=int(info.iterations)-1
            if not links:
                model=gz.Model(gz.World(gz.world_entity(ecm)).model_by_name(ecm,MODEL))
                for k in order:links[k]=gz.Link(model.link_by_name(ecm,k))
                for k in ("left","right","body"):links[k].enable_velocity_checks(ecm)
                for k in (*ARMS,"left_drive","right_drive"):joints[k]=joint_handle(model,k,ecm)
            if not n or not joints["left_drive"].velocity(ecm):return
            # Robot +X points down hall -Y. Robot +Y pitch axis points along hall +X.
            body=links["body"]
            pitch=body.world_pose(ecm).rot().pitch()
            joint_state={k:(joints[k].position(ecm)[0],joints[k].velocity(ecm)[0]) for k in ARMS}
            applied.update(arm_forces(plant,joint_state,pitch,0.,0.))
            if n%steps==0:
                seq=n//steps
                t=n*p["step_s"]
                poses={k:pose_vector(links[k],ecm) for k in order}
                x,y,z=[(poses["left"][i]+poses["right"][i])/2 for i in range(3)]
                progress=p["start_xy_m"][1]-y
                speed=-sum(links[k].world_linear_velocity(ecm).y() for k in ("left","right"))/2
                omega=body.world_angular_velocity(ecm).x()
                xr,vr=reference(t,p)
                shell,wheel=clearance_inputs(poses,plant,profile=flat)
                values=wire_values(t,progress,speed,pitch,omega,xr,vr,shell,wheel)
                tau=session.decide(seq,values)["wheel_torque_nm"] if session else wheel_command(plant.config,progress,speed,pitch,omega,xr,vr)
                applied.update(left_drive=tau,right_drive=tau)
                row=dict(tick=seq,time_s=t,axle_x_m=x,axle_y_m=y,axle_z_m=z,progress_m=progress,speed_mps=speed,
                         pitch_rad=pitch,pitch_rate_radps=omega,reference_m=xr,reference_mps=vr,shell_gap_m=shell,wheel_gap_m=wheel,**applied)
                rows.append(row)
                if seq%camera_stride==0:
                    frames.append(dict(tick=seq,time_s=t,poses={MODEL:list(poses.values())}))
            for k,force in applied.items():joints[k].set_force(ecm,[force])
        except Exception as exc:errors.append(exc)
    fixture.on_pre_update(update)
    fixture.finalize()
    if not fixture.server().run(True,round(p["duration_s"]/p["step_s"])+1,False):
        raise RuntimeError("Gazebo simulation ended prematurely")
    if errors:raise errors[0]
    ct=contacts.finish(out)
    (out/"contacts.json").unlink()
    compressed(out/"poses.json.gz",dict(schema="loadwise-outbound-service-poses/1",run_id=rid,link_order={MODEL:order},frames=frames))
    with (out/"trace.csv").open("w",encoding="utf8",newline="") as output:
        table=csv.DictWriter(output,fieldnames=list(rows[0]),lineterminator="\n")
        table.writeheader()
        table.writerows(rows)
    files=("plan.json","world.sdf","poses.json.gz","trace.csv","contact-packets.json.gz")
    trial=dict(schema="loadwise-outbound-service-trial/1",run_id=rid,mode="native-lockstep" if session else "host-reference",
               wheel_owner="QNX" if session else "host",arm_owner="host neutral finite joint servos",
               simulation="Gazebo Harmonic / DART",source_revision=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip(),
               dirty=bool(subprocess.check_output(["git","status","--porcelain"],cwd=ROOT)),config=plant.config,
               sources_sha256_lf={k:source_sha256(ROOT/k) for k in SOURCES},physical_control_samples=len(rows),
               link_frames=len(frames),contact_messages=ct["message_count"],files={k:sha(out/k) for k in files})
    write(out/"trial.json",trial)
    from gazebo_bridge.mixed_floor_check import source_evidence
    source_evidence(out,trial,True)
    return trial


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out",required=True,type=Path)
    cli.add_argument("--owner-config",type=Path)
    args=cli.parse_args()
    if args.owner_config:
        from runtime.outbound_service_qnx import acquire
        receipt=acquire(args.out,args.owner_config)
    else:receipt=run(args.out,read(PLAN))
    print(receipt["run_id"],flush=True)
