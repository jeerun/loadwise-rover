"""Drive the free pallet over one physical floor profile with the host C++ governor."""
import argparse
import csv
from collections import deque
import json
import math
from pathlib import Path
import secrets
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from gazebo_bridge.check_forklift import body
from gazebo_bridge.crossing_trial import Pickup
from gazebo_bridge.forklift_trial import (BINARY, CommandLog, Rover, clamp, compressed_json, digest, gz,
                                          lowest_runner, pose_vector, write_json)
from scripts.provenance import source_sha256
from sim.forklift_world import PALLET_X, PICKUP_X, loaded_parameters
from sim.parameters import SPEC
from sim.run_route import govern_curvature
from sim.terrain_world import PLAN, read_solids, terrain_world, tire_gap


def run(out, surface, step, binary):
    plan=json.loads(PLAN.read_bytes())
    fixed=plan["fixed"]
    dt=fixed["control_period_s"]
    delay=fixed["actuator_delay_s"]
    data=terrain_world(surface,step)
    world=out/"world.sdf"
    world.write_bytes(data)
    solids=read_solids(data)
    fixture=gz.TestFixture(str(world.resolve()))
    p=loaded_parameters("high")
    params=(p["mass_kg"],*p["com_m"],*p["support_half_m"],p["friction_mu"],p["drive_force_n"],
            p["brake_force_n"],delay+dt,p["com_m"][2])
    pickup=Pickup()
    order=["base","fork","load","wheel_fl","wheel_fr","wheel_rl","wheel_rr"]
    frames,rows,pending=[],[],deque()
    rover=mast=links=outcome=error=None
    applied_tick=-1
    applied=(0.,0.,2.,"SETTLE")
    curvature=force=q_ref=0.
    dock_ticks=0
    run_id="terrain-"+secrets.token_hex(8)
    with subprocess.Popen([str(binary.resolve())],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                          text=True,bufsize=1) as process:
        def exchange(line):
            process.stdin.write(line+"\n")
            process.stdin.flush()
            return process.stdout.readline()
        control=CommandLog(exchange)

        def update(info,ecm):
            nonlocal rover,mast,links,outcome,error,applied_tick,applied,curvature,force,q_ref,dock_ticks
            if outcome or error:
                return
            try:
                n=int(info.iterations)-1
                t=n*step
                if rover is None:
                    rover=Rover(ecm)
                    scene=gz.World(gz.world_entity(ecm))
                    chassis=gz.Model(scene.model_by_name(ecm,"rover"))
                    pallet=gz.Model(scene.model_by_name(ecm,"pallet"))
                    mast=gz.Joint(chassis.joint_by_name(ecm,"lift"))
                    mast.enable_position_check(ecm)
                    mast.enable_velocity_check(ecm)
                    links=[rover.base,gz.Link(chassis.link_by_name(ecm,"fork")),gz.Link(pallet.link_by_name(ecm,"load")),
                           *(wheel for _,_,_,wheel in rover.wheels)]
                if n==0 or not mast.position(ecm) or not mast.velocity(ecm):
                    if n>2:
                        raise RuntimeError("Missing lift observations")
                    return
                q,dq=mast.position(ecm)[0],mast.velocity(ecm)[0]
                if n%round(dt/step)==0:
                    tick=len(rows)
                    poses=[pose_vector(link,ecm) for link in links]
                    base,pallet_pose=poses[0],poses[2]
                    relative=body(base,[pallet_pose[:3]])[0]
                    x,y=base[:2]
                    attitude=rover.base.world_pose(ecm).rot()
                    roll,pitch,yaw=(math.degrees(v) for v in (attitude.roll(),attitude.pitch(),attitude.yaw()))
                    velocity=rover.base.world_linear_velocity(ecm)
                    speed=math.hypot(velocity.x(),velocity.y())
                    forward=math.cos(attitude.yaw())*velocity.x()+math.sin(attitude.yaw())*velocity.y()
                    nominal=pickup.update(t,x,speed,q,dq,lowest_runner(pallet_pose),*relative[:2])
                    remaining=fixed["target_x_m"]-x
                    carry=pickup.phase=="carry"
                    if carry:
                        nominal=min(fixed["nominal_transport_mps"],math.sqrt(max(0.,1.4*(remaining-fixed["reserve_before_line_m"]))))
                        dock_ticks=dock_ticks+1 if 0 < remaining <= .15 and abs(y)<=.12 and abs(yaw)<=5 and speed<=.03 else 0
                        if abs(relative[0]-(PALLET_X-PICKUP_X))>.10 or abs(relative[1])>.08:
                            outcome="pallet_displaced"
                        elif remaining<=0:
                            outcome="crossed_dock_line"
                        elif dock_ticks>=15:
                            outcome="docked"
                    if max(abs(roll),abs(pitch))>=60:
                        outcome="rollover"
                    if t>=fixed["horizon_s"] and not outcome:
                        outcome="timeout"
                    control.tick=tick
                    # Straight traversal: no upcoming turn and no terrain preview.
                    control.write("LWROUTE1 adaptive "+" ".join(format(v,".15g") for v in
                                  (speed,nominal,remaining,0,0,*params))+"\n")
                    reply=control.readline().split()
                    if len(reply)!=5 or reply[3]=="INVALID":
                        raise RuntimeError("Invalid straight-line governor reply")
                    pending.append((n+round(delay/step),tick,(float(reply[0]),float(reply[1]),float(reply[2]),reply[3])))
                    while pending and pending[0][0]<=n:
                        _,applied_tick,applied=pending.popleft()
                    target,drive,brake,reason=applied
                    prior=force/p["mass_kg"]
                    accel=clamp((target-forward)/.12,-brake,drive)
                    force=p["mass_kg"]*accel
                    curvature,steer=govern_curvature(control,"adaptive",p,speed,0.,accel,prior)
                    wheel={f"wheel_gap_{name[6:]}_m":tire_gap(pose[:3],solids,SPEC["wheel_radius_m"])
                           for name,pose in zip(order[3:],poses[3:])}
                    rows.append(dict(tick=tick,time_s=t,phase=pickup.phase,x_m=x,y_m=y,z_m=base[2],speed_mps=speed,
                                     roll_deg=roll,pitch_deg=pitch,yaw_deg=yaw,pallet_forward_m=relative[0],
                                     pallet_left_m=relative[1],pallet_height_in_chassis_m=relative[2],fork_q_m=q,
                                     pallet_lowest_world_z_m=lowest_runner(pallet_pose),nominal_mps=nominal,
                                     issued_target_mps=float(reply[0]),applied_tick=applied_tick,target_mps=target,
                                     reason=reason,steering_reason=steer,force_n=force,**wheel))
                    frames.append(dict(tick=tick,time_s=t,poses=poses))
                if pickup.phase in ("lift","carry"):
                    q_ref=min(fixed["lift_m"],q_ref+step*.15)
                fraction=clamp((q_ref-.019)/.026,0.,1.)
                mast.set_force(ecm,[clamp((6+33*fraction)*9.80665+8500*(q_ref-q)-550*dq,-750.,750.)])
                rover.apply(ecm,curvature,force,*p["support_half_m"])
            except Exception as exc:
                error=exc
        fixture.on_pre_update(update)
        fixture.finalize()
        server=fixture.server()
        for _ in range(math.ceil(fixed["horizon_s"]/.1)+2):
            if not server.run(True,round(.1/step),False):
                raise RuntimeError("Gazebo stopped")
            if error:
                raise error
            if outcome:
                break
        process.stdin.close()
    if process.returncode or not outcome:
        raise RuntimeError("Incomplete trial")
    with (out/"trace.csv").open("w",encoding="utf-8",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=rows[0],lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    compressed_json(out/"poses.json.gz",dict(schema="loadwise-terrain-poses/1",run_id=run_id,frame="world",
                    units="m",link_order=order,pose_components=["x","y","z","qx","qy","qz","qw"],sample_step_s=dt,frames=frames))
    compressed_json(out/"commands.json.gz",dict(schema="loadwise-takeover-commands/1",run_id=run_id,records=control.records))
    carry=[r for r in rows if r["phase"]=="carry"]
    if not carry:
        raise RuntimeError("Free pallet pickup did not reach transport")
    peak=max(carry,key=lambda r:abs(r["pitch_deg"]))
    maxwheel=lambda r:max(v for k,v in r.items() if k.startswith("wheel_gap_"))
    lift=max(carry,key=maxwheel)
    edge={"flat":4.25,"ramp":4.25,"seam":3.12}[surface]
    crossed=next((f["time_s"] for f in frames if min(v[0] for v in f["poses"][3:])>edge),None)
    dx=max(abs(r["pallet_forward_m"]-(PALLET_X-PICKUP_X)) for r in carry)
    dy=max(abs(r["pallet_left_m"]) for r in carry)
    source_files=("gazebo_bridge/terrain_trial.py","sim/terrain_world.py","gazebo_bridge/crossing_trial.py",
                  "gazebo_bridge/forklift_trial.py","sim/forklift_world.py","gazebo_bridge/mission.py","sim/profiles.json",
                  "src/route_governor.cpp","include/guardianlab/route_control.hpp")
    mission=dict(schema="loadwise-terrain-mission/1",run_id=run_id,surface=surface,producer="host-cpp-lockstep",
                 step_s=step,sample_step_s=dt,actuator_delay_s=delay,engine="Gazebo Sim 8 / DART",loaded_parameters=p,
                 clock="Gazebo simulation seconds since world start",outcome=outcome,terminal=rows[-1],
                 examples=dict(max_abs_pitch_s=peak["time_s"],max_signed_wheel_gap_s=lift["time_s"]),
                 all_wheels_past_feature_s=crossed,load_retained=dx<=.1 and dy<=.08,max_pallet_forward_error_m=dx,
                 max_pallet_lateral_error_m=dy,peak_abs_pitch_deg=abs(peak["pitch_deg"]),
                 peak_abs_roll_deg=max(abs(r["roll_deg"]) for r in carry),max_wheel_surface_gap_m=maxwheel(lift),
                 samples_exceeding_2mm_wheel_gap=sum(maxwheel(r)>.002 for r in carry),samples=len(rows),
                 plan_sha256=digest(PLAN),controller_sha256=digest(binary),source_revision=subprocess.check_output(
                 ["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip(),source_sha256_lf={s:source_sha256(ROOT/s) for s in source_files},
                 artifact_sha256={n:digest(out/n) for n in ("trace.csv","commands.json.gz","world.sdf","poses.json.gz")})
    write_json(out/"mission.json",mission)
    print(f"{surface}: {outcome}; {rows[-1]['time_s']:.2f} s, peak pitch {mission['peak_abs_pitch_deg']:.3f} deg, "
          f"peak gap {maxwheel(lift)*1000:.3f} mm",flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--surface",choices=("flat","ramp","seam"),required=True)
    parser.add_argument("--step",type=float,choices=(.001,.002),default=.002)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--binary",type=Path,default=BINARY)
    args=parser.parse_args()
    args.out.mkdir(parents=True,exist_ok=False)
    run(args.out,args.surface,args.step,args.binary)
