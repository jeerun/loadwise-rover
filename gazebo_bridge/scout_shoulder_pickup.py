"""Operate the free-standing industrial Scout and its loose part in a single Gazebo/DART world."""
import argparse
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
import secrets

from gazebo_bridge.industrial_control import wheel_command
from gazebo_bridge.scout_shoulder_control import arm_forces, derive_plant, hinge_heights
from gazebo_bridge.scout_pivot_pickup import smooth
from gazebo_bridge.scout_place_trial import half_z
from scripts.provenance import source_sha256
from sim import scout_shoulder_v2 as rig

ROOT=Path(__file__).resolve().parents[1]
PLAN=ROOT/"results/scout-shoulder-v2/plan.json"
SOURCES=("sim/scout_industrial_pickup.py","sim/scout_shoulder_v2.py","gazebo_bridge/scout_shoulder_pickup.py","gazebo_bridge/scout_shoulder_control.py","gazebo_bridge/industrial_control.py")


def save(path,obj):
    path.write_text(json.dumps(obj,indent=2,allow_nan=False)+"\n",encoding="utf8",newline="\n")


def ramp(t,span):
    a,b,c,d=span
    return smooth(t,a,b)-smooth(t,c,d)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(out,step,session=None,mass=1.):
    from gazebo_bridge.crossing_contacts import ContactRecorder
    from gazebo_bridge.forklift_trial import gz,pose_vector
    from gazebo_bridge.leveling_trial import joint_handle
    from gazebo_bridge.scout_floor_live import bind_world_links
    from sim.scout_floor_scene import scene_from_world
    out=Path(out)
    out.mkdir(parents=True,exist_ok=False)
    world=rig.make_world(step,mass)
    plant=derive_plant(world)
    if not math.isclose(plant.masses["specimen"],mass,abs_tol=1e-10):
        raise ValueError("Industrial pickup requires the registered ballasted cargo")
    plan=json.loads(PLAN.read_bytes())
    cfg=plant.config
    path=out/"world.sdf";path.write_bytes(world)
    geometry=scene_from_world(world)
    geometry["scenarios"]=["shoulder-pickup"];geometry.pop("trajectory",None)
    save(out/"geometry.json",geometry)
    run_id="shoulder-grip-"+secrets.token_hex(8)
    if session:
        session.configure("wheels",cfg)
    # Gazebo transport partitions isolate simultaneous host studies' sensor traffic.
    os.environ["GZ_PARTITION"]=run_id
    fixture=gz.TestFixture(str(path.resolve()))
    recorder=ContactRecorder()
    samples=[];frames=[];links={};joints={};forces={};failures=[]
    arm_names=[joint+"_"+side for side in ("l","r") for joint in ("shoulder","deck_pivot","elbow","wrist_pitch","close")]
    every=round(cfg[5]/step)

    def update(info,ecm):
        if failures:return
        try:
            n=int(info.iterations)-1
            t=n*step
            if not joints:
                links.update(bind_world_links(world,ecm))
                robot=gz.Model(gz.World(gz.world_entity(ecm)).model_by_name(ecm,"balance_scout"))
                for name in ("body","left","right","specimen"):
                    links[name].enable_velocity_checks(ecm)
                for name in ("left_drive","right_drive",*arm_names):
                    joints[name]=joint_handle(robot,name,ecm)
            if not joints["left_drive"].velocity(ecm):return
            pitch=links["body"].world_pose(ecm).rot().pitch()
            arms={k:(joints[k].position(ecm)[0],joints[k].velocity(ecm)[0]) for k in arm_names}
            lift=ramp(t,plan["lift_schedule_s"]);grip=ramp(t,plan["grip_schedule_s"])
            forces.update(arm_forces(plant,arms,pitch,lift,grip))
            if n and n%every==0:
                tick=n//every
                poses={k:pose_vector(v,ecm) for k,v in links.items()}
                x=sum(poses[k][0] for k in ("left","right"))/2
                vx=sum(links[k].world_linear_velocity(ecm).x() for k in ("left","right"))/2
                omega=links["body"].world_angular_velocity(ecm).y()
                center,dim=plant.shell_shape
                shell=poses["body"][2]-center[0]*math.sin(pitch)+center[2]*math.cos(pitch)-half_z(poses["body"],dim)
                wheelgap=max(abs(poses[k][2]-plant.wheel_radius) for k in ("left","right"))
                torque=wheel_command(cfg,x,vx,pitch,omega)
                if session:
                    cmd=session.decide(tick,(t,x,vx,pitch,omega,0.,0.,pitch,shell,0.,wheelgap,0.,0.))
                    torque=cmd["wheel_torque_nm"]
                forces["left_drive"]=forces["right_drive"]=torque
                case=poses["specimen"]
                telemetry=dict(x_m=x,axle_vx_mps=vx,pitch_rad=pitch,pitch_deg=math.degrees(pitch),
                               pitch_rate_radps=omega,clearance_m=case[2]-half_z(case,plant.specimen_size)-plant.support_top,
                               wheel_torque_nm=torque,wheel_gap_m=wheelgap,shell_gap_m=shell,
                               left_angle_rad=joints["left_drive"].position(ecm)[0],
                               right_angle_rad=joints["right_drive"].position(ecm)[0],
                               hinge_center_above_lid_m={s:h-rig.DECK_Z for s,h in hinge_heights(poses).items()},
                               applied_efforts=dict(forces),**{k:q for k,(q,rate) in arms.items()})
                samples.append(dict(time_s=t,tick=tick,**telemetry))
                if tick%4==0:
                    frames.append(dict(time_s=t,seq=len(frames)+1,session_id=run_id,links=list(poses),
                                       poses=list(poses.values()),telemetry=telemetry))
            for key,effort in forces.items():
                joints[key].set_force(ecm,[effort])
        except Exception as exc:
            failures.append(exc)

    fixture.on_pre_update(update);fixture.finalize()
    done=fixture.server().run(True,round(plan["horizon_s"]/step)+1,False)
    raw=recorder.finish(out)
    if failures:raise failures[0]
    if not done or len(samples)!=round(plan["horizon_s"]/cfg[5]):raise RuntimeError("Missing industrial control ticks")
    for name,data in (("frames",frames),("control",samples)):
        with gzip.open(out/(name+".ndjson.gz"),"wt",encoding="utf8",newline="\n") as stream:
            for r in data:stream.write(json.dumps(r,allow_nan=False,separators=(",",":"))+"\n")
    collisions={}
    for event in raw["contacts"]:
        if event["points"]:
            pair=" | ".join(sorted((event["collision1"]["name"],event["collision2"]["name"])))
            collisions.setdefault(pair,set()).add(round(event["sim_s"],6))
    hits={key:sorted(ts) for key,ts in sorted(collisions.items())}
    with gzip.open(out/"contact-times.json.gz","wt",encoding="utf8") as f:json.dump(hits,f,separators=(",",":"))
    a,b=plan["hold_window_s"]
    hold=[s for s in samples if a<=s["time_s"]<=b]
    times=lambda needle:{t for key,ts in hits.items() if "specimen::" in key and needle in key for t in ts}
    pads={side:times("::pad_"+side+"::") for side in ("l","r")}
    source=times("source_table::");floor=times("ground::")
    coverage={s:sum(round(r["time_s"],6) in hit for r in hold)/len(hold) for s,hit in pads.items()}
    minimum=min(r["clearance_m"] for r in hold)
    peak=max(abs(r["pitch_deg"]) for r in samples)
    gap=max(r["wheel_gap_m"] for r in samples)
    end=[r for r in samples if r["time_s"]>=plan["return_window_s"][0]]
    returned=sum(round(r["time_s"],6) in source and all(round(r["time_s"],6) not in h for h in pads.values())
                 for r in end)/len(end)
    verdict=dict(bilateral=min(coverage.values())>=plan["min_contact_fraction"],unsupported=not any(a<=t<=b for t in source),
                 lifted=minimum>=plan["minimum_hold_clearance_m"],balanced=peak<=plan["max_pitch_deg"],
                 returned=returned>=plan["min_contact_fraction"],floor_clear=not floor,
                 wheel_contact_geometry=gap<=plan["max_wheel_gap_m"])
    swings={}
    heights={}
    for side in ("l","r"):
        key="deck_pivot_"+side
        rest=[r[key] for r in samples if .1<=r["time_s"]<=.8]
        swings[side]=min(r[key] for r in hold)-max(rest)
        heights[side]=min(r["hinge_center_above_lid_m"][side] for r in samples)-rig.HUB_RADIUS
    verdict.update(deck_hinges_articulated=min(swings.values())>=plan["min_new_hinge_hold_rad"],
                   above_deck=min(heights.values())>=plan["min_barrel_above_lid_m"])
    rec=dict(schema="loadwise-scout-shoulder-grip/1",pivot_hold_excursion_rad=swings,
             minimum_hub_edge_above_lid_m=heights,model=rig.MODEL,run_id=run_id,step_s=step,
             decision_owner="QNX wheel torque" if session else "Host reference wheel torque",
             hand_owner="Host drives finite lower shoulder, deck pivot, elbow, wrist and opposed-finger servo efforts",
             mass_g=plant.masses["specimen"]*1000,mechanics=plant.mechanics,pose_count=len(frames),control_samples=len(samples),
             minimum_hold_clearance_m=minimum,peak_pitch_deg=peak,max_wheel_floor_gap_m=gap,
             hold_contact_fraction=coverage,hold_window_s=plan["hold_window_s"],returned_contact_fraction=returned,gate=verdict,
             plan_sha256=digest(PLAN),source_sha256_lf={k:source_sha256(ROOT/k) for k in SOURCES},
             recorded_sha256={p.name:digest(p) for p in out.iterdir() if p.is_file()})
    save(out/"receipt.json",rec)
    print(json.dumps({k:rec[k] for k in ("run_id","minimum_hold_clearance_m","hold_contact_fraction","peak_pitch_deg","returned_contact_fraction","gate")}),flush=True)
    return rec


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out",required=True,type=Path)
    cli.add_argument("--step",type=float,default=.001,choices=(.001,.0005))
    cli.add_argument("--mass",type=float,default=1.,choices=rig.PAYLOADS)
    options=cli.parse_args()
    run(options.out,options.step,mass=options.mass)
