"""Execute the three-vehicle packing-apron trial with native or host forklift control."""
import argparse
from collections import deque
from contextlib import contextmanager
import csv
import gzip
import json
import math
import os
import secrets
import subprocess
from pathlib import Path
import xml.etree.ElementTree as ET

from gazebo_bridge.mixed_floor_world import ROOT, PLAN, MODELS, compose, read, sha
from scripts.provenance import source_sha256


def write(path, obj):
    path.write_text(json.dumps(obj,indent=2,allow_nan=False)+"\n",encoding="utf-8",newline="\n")


def compressed(path, obj):
    raw=json.dumps(obj,separators=(",",":"),allow_nan=False).encode()
    path.write_bytes(gzip.compress(raw,compresslevel=6,mtime=0))


@contextmanager
def host_route(binary):
    with subprocess.Popen([str(binary.resolve())],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True) as proc:
        def exchange(message):
            proc.stdin.write(message+"\n")
            proc.stdin.flush()
            return proc.stdout.readline()
        try:yield exchange
        finally:proc.stdin.close()


def simulate(out, plan, run_id, exchange, mode):
    from gazebo_bridge.crossing_contacts import ContactRecorder
    from gazebo_bridge.endurance_traffic import Carrier
    from gazebo_bridge.forklift_trial import lowest_runner, pose_vector, speed_command
    from gazebo_bridge.leveling_trial import joint_handle
    from gazebo_bridge.mission import Rover, clamp, gz
    from gazebo_bridge.industrial_control import wheel_command
    from gazebo_bridge.scout_shoulder_control import arm_forces, derive_plant
    from gazebo_bridge.takeover_trial import CommandLog
    from sim.forklift_world import HEIGHTS,loaded_parameters
    from sim.scout_shoulder_v2 import make_world as scout_world
    from sim.parameters import SPEC
    from sim.run_route import DELAY, govern_curvature

    dt=plan["step_s"]
    period=round(plan["control_period_s"]/dt)
    scout_period=round(plan["scout_control_period_s"]/dt)
    params=loaded_parameters(plan["forklift_height"])
    scout=derive_plant(scout_world(dt))
    target=HEIGHTS[plan["forklift_height"]]
    os.environ["GZ_PARTITION"]=run_id
    world=compose(plan)
    (out/"world.sdf").write_bytes(world)
    scene=ET.fromstring(world).find("world")
    order={name:[l.get("name") for l in scene.find(f"model[@name='{name}']").findall("link")] for name in MODELS}
    fixture=gz.TestFixture(str((out/"world.sdf").resolve()))
    contact=ContactRecorder()
    drive=CommandLog(exchange)
    arms=[key+"_"+side for side in ("l","r") for key in ("shoulder","deck_pivot","elbow","wrist_pitch","close")]
    links={};joints={};pending=deque();rows=[];frames=[];scout_commands=[];errors=[]
    truck=parked=mast=None
    phase="settle";consecutive=0;reference=0.;force=0.;curve=0.;efforts={}
    accepted=(-1,0.,0.,2.,"SETTLE")

    def update(info,ecm):
        nonlocal truck,parked,mast,consecutive,phase,reference,force,curve,accepted,efforts
        if errors:return
        try:
            n=int(info.iterations)-1;t=n*dt
            if truck is None:
                mapped=gz.World(gz.world_entity(ecm))
                models={k:gz.Model(mapped.model_by_name(ecm,k)) for k in MODELS}
                for key,names in order.items():links[key]={k:gz.Link(models[key].link_by_name(ecm,k)) for k in names}
                truck=Rover(ecm);parked=Carrier(ecm,"carrier");mast=joint_handle(models["rover"],"lift",ecm)
                for name in ["body","left","right"]:links["balance_scout"][name].enable_velocity_checks(ecm)
                for name in [*arms,"left_drive","right_drive"]:joints[name]=joint_handle(models["balance_scout"],name,ecm)
            if n==0 or not joints["left_drive"].velocity(ecm) or not mast.position(ecm):return
            rig=links["balance_scout"];body=rig["body"];pitch=body.world_pose(ecm).rot().pitch()
            q,dq=mast.position(ecm)[0],mast.velocity(ecm)[0]
            joint_state={k:(joints[k].position(ecm)[0],joints[k].velocity(ecm)[0]) for k in arms}
            efforts.update(arm_forces(scout,joint_state,pitch,0.,0.))
            if n%scout_period==0:
                x=sum(rig[k].world_pose(ecm).pos().x() for k in ("left","right"))/2
                vx=sum(rig[k].world_linear_velocity(ecm).x() for k in ("left","right"))/2
                omega=body.world_angular_velocity(ecm).y()
                tau=wheel_command(scout.config,x,vx,pitch,omega,xref=plan["spawn_xy_m"]["balance_scout"][0])
                efforts["left_drive"]=efforts["right_drive"]=tau
                scout_commands.append(dict(time_s=round(t,6),axle_x_m=x,axle_vx_mps=vx,pitch_rad=pitch,
                                           pitch_rate_radps=omega,efforts=efforts.copy()))
            if n%period==0:
                tick=len(rows);drive.tick=tick
                poses={k:[pose_vector(links[k][name],ecm) for name in names] for k,names in order.items()}
                truck_pose=poses["rover"][0]
                x,y=truck_pose[:2]
                heading=truck.base.world_pose(ecm).rot().yaw()
                v=truck.base.world_linear_velocity(ecm)
                speed=math.hypot(v.x(),v.y());forward=math.cos(heading)*v.x()+math.sin(heading)*v.y()
                if phase=="settle" and t>=.5:phase="insert"
                error=plan["forklift_insert_x_m"]-x
                if phase=="insert":
                    consecutive=consecutive+1 if abs(error)<=.015 and speed<=.018 else 0
                    if consecutive>=10:phase="lift"
                if phase=="lift" and abs(q-target)<.010 and abs(dq)<.02:phase="hold"
                nominal=clamp(1.5*error,0.,.22) if phase=="insert" else 0.
                clearance=plan["forklift_stop_line_x_m"]-x
                decision=speed_command(drive,params,speed,nominal,clearance,0.)
                pending.append((n+round(DELAY/dt),(tick,*decision)))
                while pending and pending[0][0]<=n:_,accepted=pending.popleft()
                source,approved,advance,brake,reason=accepted
                previous_accel=force/params["mass_kg"]
                accel=clamp((approved-forward)/.12,-brake,advance)
                force=params["mass_kg"]*accel
                curve,steer_reason=govern_curvature(drive,"adaptive",params,speed,0.,accel,previous_accel)
                row=dict(tick=tick,time_s=round(t,6),phase=phase,drive_source_tick=source,steer_source_tick=tick,
                         forklift_x_m=x,forklift_y_m=y,forklift_speed_mps=speed,forward_mps=forward,
                         nominal_mps=nominal,approved_mps=approved,drive_reason=reason,curvature_1pm=curve,steer_reason=steer_reason,
                         force_n=force,per_wheel_drive_nm=force*SPEC["wheel_radius_m"]/4.,fork_q_m=q,fork_dq_mps=dq,
                         pallet_lowest_m=lowest_runner(poses["pallet"][0]),scout_pitch_rad=pitch,
                         scout_per_wheel_nm=efforts["left_drive"],carrier_drive_nm=0.)
            if phase in ("lift","hold"):reference=min(target,reference+dt*.15)
            load_share=clamp((reference-.019)/.026,0.,1.)
            mast_n=clamp((6.+33.*load_share)*9.80665 + 8500*(reference-q)-550*dq,-750.,750.)
            mast.set_force(ecm,[mast_n]);truck.apply(ecm,curve,force,*params["support_half_m"])
            parked.apply(ecm,0.,0.)
            for name,effort in efforts.items():joints[name].set_force(ecm,[effort])
            if n%period==0:
                row.update(mast_reference_m=reference,mast_force_n=mast_n)
                rows.append(row);frames.append(dict(tick=tick,time_s=row["time_s"],poses=poses))
        except Exception as exc:errors.append(exc)

    fixture.on_pre_update(update);fixture.finalize()
    if not fixture.server().run(True,round(plan["horizon_s"]/dt)+1,False):raise RuntimeError("Gazebo did not complete")
    if errors:raise errors[0]
    contacts=contact.finish(out)
    # Keep the original solver protobuf packets; the verbose independent decoder output is reproducible.
    (out/"contacts.json").unlink()
    with (out/"trace.csv").open("w",newline="",encoding="utf-8") as file:
        table=csv.DictWriter(file,fieldnames=list(rows[0]),lineterminator="\n")
        table.writeheader();table.writerows(rows)
    compressed(out/"poses.json.gz",dict(schema="loadwise-mixed-floor-poses/1",run_id=run_id,link_order=order,frames=frames))
    compressed(out/"commands.json.gz",dict(schema="loadwise-takeover-commands/1",run_id=run_id,records=drive.records))
    compressed(out/"scout-control.json.gz",dict(run_id=run_id,config=scout.config,records=scout_commands))
    write(out/"mission.json",dict(run_id=run_id,producer=mode,schema="loadwise-mixed-floor-mission/1",
          samples=len(frames),source_contact_packets=contacts["message_count"],world_sha256=sha(out/"world.sdf")))


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out",type=Path,required=True)
    who=cli.add_mutually_exclusive_group(required=True)
    who.add_argument("--owner-config",type=Path)
    who.add_argument("--host-binary",type=Path)
    cli.add_argument("--proof",type=Path,default=ROOT/"results/native-recheck-20261124/proof02/proof.json")
    args=cli.parse_args();p=read(PLAN);out=args.out
    out.mkdir(parents=True,exist_ok=False);(out/"plan.json").write_bytes(PLAN.read_bytes())
    rid="mixed-"+secrets.token_hex(8)
    if args.owner_config:
        from runtime.takeover_qnx import NativeRoute
        mode="qnx-lockstep"
        with NativeRoute(args.owner_config,args.proof,out/"native-session",rid) as native:
            native.receipt.update(schema="loadwise-mixed-floor-native/1",forklift_authority="speed and steering",
                                  mast_authority="host finite servo",scout_authority="host finite balance and arm servos")
            simulate(out,p,rid,native.exchange,mode)
            native.bind_trial(out)
    else:
        mode="host-reference"
        with host_route(args.host_binary) as exchange:simulate(out,p,rid,exchange,mode)
    sources=["gazebo_bridge/mixed_floor.py","gazebo_bridge/mixed_floor_world.py","gazebo_bridge/forklift_trial.py",
             "gazebo_bridge/scout_shoulder_control.py","gazebo_bridge/industrial_control.py","sim/scout_shoulder_v2.py",
             "sim/forklift_world.py","sim/scout_industrial_pickup.py","gazebo_bridge/endurance_traffic.py","sim/run_route.py"]
    source_rev=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip()
    write(out/"trial.json",dict(schema="loadwise-mixed-floor-trial/1",run_id=rid,producer=mode,source_revision=source_rev,
          dirty=bool(subprocess.check_output(["git","status","--porcelain"],cwd=ROOT)),
          sources_sha256_lf={n:source_sha256(ROOT/n) for n in sources},
          files={p.relative_to(out).as_posix():sha(p) for p in sorted(out.rglob("*")) if p.is_file()}))
    print(rid,mode,flush=True)


if __name__=="__main__":main()
