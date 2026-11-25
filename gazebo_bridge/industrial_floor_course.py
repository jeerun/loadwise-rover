"""Run and audit the unloaded factory-scale Scout over a covered cable and two inclines."""
import argparse
import bisect
import gzip
import hashlib
import json
import math
import os
import platform
import secrets
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path

from gazebo_bridge.industrial_control import arm_forces, derive_plant, wheel_command
from scripts.provenance import source_sha256
from sim import industrial_floor_course as course
from sim import scout_industrial_pickup as rig


SOURCES = ("sim/industrial_floor_course.py","sim/scout_industrial_pickup.py","gazebo_bridge/industrial_floor_course.py",
           "gazebo_bridge/industrial_control.py","gazebo_bridge/crossing_contacts.py")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path,doc):
    path.write_text(json.dumps(doc,indent=2,allow_nan=False)+"\n",encoding="utf8",newline="\n")


def save_rows(path,rows):
    data="".join(json.dumps(r,separators=(",",":"),allow_nan=False)+"\n" for r in rows).encode()
    path.write_bytes(gzip.compress(data,compresslevel=6,mtime=0))


def load_rows(path):
    return [json.loads(row) for row in gzip.decompress(path.read_bytes()).splitlines()]


def pairs(raw):
    events=defaultdict(set)
    for event in raw:
        if event["points"]>0:
            names=sorted([event["collision1"]["name"],event["collision2"]["name"]])
            events[" | ".join(names)].add(round(event["sim_s"],6))
    return {k:sorted(v) for k,v in sorted(events.items())}


def joint_contacts(names):
    by_side={"left":{},"right":{}}
    unwanted={}
    for pair,times in names.items():
        a,b=pair.split(" | ")
        for robot,other in ((a,b),(b,a)):
            if "balance_scout::" not in robot:continue
            if not any(s in other for s in ("floor_course::","ground::")):continue
            part=robot.split("::")[-2:]
            if part[0] in by_side and part[1]=="tire":
                label="level" if "ground::" in other else other.split("::")[-1]
                by_side[part[0]][label]=times
            else:unwanted[pair]=len(times)
    return by_side,unwanted


def evaluate(frames,control,contact_times):
    by_side,unwanted=joint_contacts(contact_times)
    rows=[];prev=0.
    for frame in frames:
        tm=round(frame["time_s"],6)
        r=frame["telemetry"]
        out=dict(t=tm,x=r["axle_x_m"],y=r["axle_y_m"],z=r["axle_z_m"],pitch_deg=r["pitch_deg"])
        for side,labels in by_side.items():
            out[side]=sorted(tag for tag,times in labels.items() if bisect.bisect_right(times,prev)<bisect.bisect_right(times,tm))
        prev=tm;rows.append(out)
    lim=course.GATES
    end=[r for r in control if r["time_s"]>=course.HORIZON-lim["settled_duration_s"]]
    crest_positions=[r["axle_z_m"] for r in control if 2.40<=r["axle_x_m"]<=2.76]
    achieved={s:sorted(labels) for s,labels in by_side.items()}
    end_x=rows[-1]["x"]
    maximum_y=max(abs(r["axle_y_m"]) for r in control)
    pitch=max(abs(r["pitch_deg"]) for r in control)
    end_speed=max(abs(r["axle_vx_mps"]) for r in end)
    ascent=min(crest_positions) if crest_positions else None
    all_required=all(all(tag in labels for tag in ("level","cover_up","cover_top","cover_down","ramp_up","crown","ramp_down"))
                     for labels in achieved.values())
    gates=dict(reached=abs(end_x-course.GOAL)<=lim["max_terminal_error_m"],
               settled=end_speed<=lim["max_settled_speed_mps"],balanced=pitch<=lim["max_pitch_deg"],
               crest_observed=ascent is not None and ascent>=lim["min_crown_axle_z_m"],both_tires=all_required,
               stayed_in_lane=maximum_y<=lim["max_axle_lateral_error_m"],no_reported_body_strike=not unwanted)
    summary=dict(final_x_m=end_x,peak_pitch_deg=pitch,minimum_crown_axle_z_m=ascent,
                 max_settled_speed_mps=end_speed,max_axle_lateral_error_m=maximum_y,
                 maximum_absolute_wheel_torque_nm=max(abs(r["per_wheel_nm"]) for r in control),
                 contacted_surfaces=achieved,non_tire_contact_pairs=unwanted,physics_frames=len(frames),
                 first_crown_s=next((r["t"] for r in rows if "crown" in r["left"] and "crown" in r["right"]),None),
                 first_cover_s=next((r["t"] for r in rows if any(k.startswith("cover") for k in r["left"])),None))
    return rows,gates,summary


def run(out,step,session=None,world_factory=course.make_world,extra_sources=(),*,plan_path=None,evaluator=evaluate,scenario="industrial-floor",observer=None,native_clearance=None):
    from gazebo_bridge.crossing_contacts import ContactRecorder
    from gazebo_bridge.forklift_trial import gz,pose_vector
    from gazebo_bridge.leveling_trial import joint_handle
    from gazebo_bridge.scout_floor_live import bind_world_links
    from sim.scout_floor_scene import scene_from_world
    if plan_path is None:plan_path=course.DEST/"plan.json"
    if plan_path==course.DEST/"plan.json" and json.loads(plan_path.read_bytes())!=json.loads(json.dumps(course.document())):
        raise ValueError("Course preregistration differs from source")
    out.mkdir(parents=True,exist_ok=False)
    run_id="industrial-floor-"+secrets.token_hex(8)
    os.environ["GZ_PARTITION"]=run_id
    world=world_factory(step)
    template=rig.make_world(step)
    robot_path="world/model[@name='balance_scout']"
    def links_joints(sdf):
        root=ET.fromstring(sdf).find(robot_path)
        for link in root.findall("link"):
            for sensor in link.findall("sensor"):link.remove(sensor)
        return ET.tostring(root)
    if links_joints(world)!=links_joints(template):
        raise ValueError("Course altered the physical Scout")
    plant=derive_plant(template)
    if session is not None:session.configure("wheels",plant.config)
    path=out/"world.sdf";path.write_bytes(world)
    geometry=scene_from_world(world)
    geometry["scenarios"]=[scenario];geometry.pop("trajectory",None)
    write(out/"geometry.json",geometry)
    fixture=gz.TestFixture(str(path.resolve()))
    recorder=ContactRecorder()
    links={};joints={};forces={};frames=[];samples=[];errors=[]
    arm_names=[n+"_"+s for s in ("l","r") for n in ("shoulder","elbow","wrist_pitch","close")]
    every=round(.01/step)
    def update(info,ecm):
        if errors:return
        try:
            n=int(info.iterations)-1;t=n*step
            if not links:
                links.update(bind_world_links(world,ecm))
                model=gz.Model(gz.World(gz.world_entity(ecm)).model_by_name(ecm,"balance_scout"))
                for k in ("body","left","right"):links[k].enable_velocity_checks(ecm)
                for k in ("left_drive","right_drive",*arm_names):joints[k]=joint_handle(model,k,ecm)
            if not joints["left_drive"].velocity(ecm):return
            body=links["body"]
            pitch=body.world_pose(ecm).rot().pitch()
            arm_state={k:(joints[k].position(ecm)[0],joints[k].velocity(ecm)[0]) for k in arm_names}
            forces.update(arm_forces(plant,arm_state,pitch,lift=0.,grip=0.))
            if n and n%every==0:
                tick=n//every
                poses={k:pose_vector(link,ecm) for k,link in links.items()}
                x,y,z=[(poses["left"][i]+poses["right"][i])/2 for i in (0,1,2)]
                vx=sum(links[k].world_linear_velocity(ecm).x() for k in ("left","right"))/2
                omega=body.world_angular_velocity(ecm).y()
                xref,vref=course.reference(t)
                # Explicit native sessions own wheel authority. The reference
                # branch is used only in the independently registered host runs.
                diagnostics={}
                if observer is not None:diagnostics.update(observer(poses))
                if session is not None:
                    from gazebo_bridge.industrial_floor_native import clearance_inputs, wire_values
                    shell,wheel=(native_clearance or clearance_inputs)(poses,plant)
                    sample=wire_values(t,x,vx,pitch,omega,xref,vref,shell,wheel)
                    decision=session.decide(tick,sample)
                    torque=decision["wheel_torque_nm"]
                    diagnostics.update(wire_shell_m=shell,wire_wheel_gap_m=wheel,command_tick=decision["tick"])
                else:
                    torque=wheel_command(plant.config,x,vx,pitch,omega,xref,vref)
                forces["left_drive"]=forces["right_drive"]=torque
                telemetry=dict(axle_x_m=x,axle_y_m=y,axle_z_m=z,axle_vx_mps=vx,pitch_deg=math.degrees(pitch),
                               pitch_rad=pitch,pitch_rate_radps=omega,target_x_m=xref,target_vx_mps=vref,
                               per_wheel_nm=torque,efforts=dict(forces),**diagnostics)
                samples.append(dict(tick=tick,time_s=t,**telemetry))
                if tick%4==0:
                    frames.append(dict(time_s=t,seq=len(frames)+1,session_id=run_id,links=list(poses),
                                       poses=list(poses.values()),telemetry=telemetry))
            for k,value in forces.items():joints[k].set_force(ecm,[value])
        except Exception as err:errors.append(err)
    fixture.on_pre_update(update);fixture.finalize()
    done=fixture.server().run(True,round(course.HORIZON/step)+1,False)
    raw=recorder.finish(out)
    if errors:raise errors[0]
    if not done or len(samples)!=round(course.HORIZON/.01):raise RuntimeError("Truncated course")
    contacts=pairs(raw["contacts"])
    (out/"contact-times.json.gz").write_bytes(gzip.compress(json.dumps(contacts,separators=(",",":")).encode(),mtime=0))
    # The raw gz-msgs packet archive is retained losslessly. The second expanded JSON
    # written by the shared contact reader is redundant and very large for every step.
    (out/"contacts.json").unlink()
    save_rows(out/"frames.ndjson.gz",frames);save_rows(out/"control.ndjson.gz",samples)
    rows,gates,summary=evaluator(frames,samples,contacts)
    packages={}
    for pattern in ("gz-sim8-*.json","dartsim-cpp-*.json","gz-physics7-*.json"):
        for file in (Path(sys.prefix)/"conda-meta").glob(pattern):
            d=json.loads(file.read_bytes());packages[d["name"]]=[d["version"],d["build"]]
    receipt=dict(schema="loadwise-industrial-floor-run/1",model=rig.MODEL,run_id=run_id,step_s=step,
                 mode="LIVE QNX" if session is not None else "HOST REFERENCE",control_samples=len(samples),
                 hand_owner="Host finite neutral-angle limb servos; empty grippers remain open.",
                 simulation="Gazebo Sim 8, DART",host=platform.platform(),packages=packages,payload_kg=0.,
                 empty_mass_kg=plant.mechanics["unloaded_mass_kg"],summary=summary,gates=gates,
                 ground_truth="World poses and gz.msgs.Contacts from opposing cylinders and plate colliders.",
                 plan_sha256=sha(plan_path),source_sha256_lf={k:source_sha256(course.ROOT/k) for k in (*SOURCES,*extra_sources)},
                 recorded_sha256={p.name:sha(p) for p in out.iterdir() if p.is_file()})
    write(out/"receipt.json",receipt)
    print(json.dumps(dict(run_id=run_id,**summary,gates=gates)),flush=True)
    return receipt


def verify(folder,world_factory=course.make_world,*,plan_path=None,evaluator=evaluate):
    r=json.loads((folder/"receipt.json").read_bytes())
    if plan_path is None:plan_path=course.DEST/"plan.json"
    if any(sha(folder/k)!=h for k,h in r["recorded_sha256"].items()) or sha(plan_path)!=r["plan_sha256"]:
        raise ValueError("Changed course evidence")
    if (folder/"world.sdf").read_bytes()!=world_factory(r["step_s"]):raise ValueError("Changed physical scene")
    frames=load_rows(folder/"frames.ndjson.gz")
    control=load_rows(folder/"control.ndjson.gz")
    events=json.loads(gzip.decompress((folder/"contact-times.json.gz").read_bytes()))
    from gazebo_bridge.crossing_contacts import decode
    import base64
    packets=json.loads(gzip.decompress((folder/"contact-packets.json.gz").read_bytes()))
    actual=pairs(event for p in packets for event in decode(base64.b64decode(p,validate=True)))
    if actual!=events:raise ValueError("Condensed contact events disagree with solver packets")
    if len(control)!=2300 or len(frames)!=575 or any(f["session_id"]!=r["run_id"] for f in frames):
        raise ValueError("Source clock or session mismatch")
    for f in frames:
        if f["telemetry"]!={k:v for k,v in control[f["seq"]*4-1].items() if k not in ("tick","time_s")}:
            raise ValueError("Pose/control mismatch")
        for i,key in enumerate(("axle_x_m","axle_y_m","axle_z_m")):
            actual=sum(f["poses"][f["links"].index(s)][i] for s in ("left","right"))/2
            if not math.isclose(f["telemetry"][key],actual,abs_tol=1e-9):raise ValueError("Axle pose mismatch")
    rows,gates,summary=evaluator(frames,control,events)
    if gates!=r["gates"] or summary!=r["summary"]:raise ValueError("Archived verdict disagrees with physical observations")
    return r,rows


def review(dest):
    p,rows=verify(dest/"1ms");q,_=verify(dest/"0p5ms")
    deltas={}
    for key,cap in (("final_x_m","repeat_goal_delta_m"),("peak_pitch_deg","repeat_peak_pitch_delta_deg"),
                    ("minimum_crown_axle_z_m","repeat_crown_height_delta_m")):
        a,b=p["summary"][key],q["summary"][key]
        delta=abs(a-b) if a is not None and b is not None else None
        deltas[key]=dict(delta=delta,tolerance=course.GATES[cap],passed=delta is not None and delta<=course.GATES[cap])
    result=dict(schema="loadwise-industrial-floor-review/1",model=rig.MODEL,run_id=p["run_id"],mode=p["mode"],step_s=p["step_s"],
                goal_x_m=course.GOAL,width_m=course.WIDTH,profile_xz_m=course.PROFILE,frames=rows,gates=p["gates"],summary=p["summary"],
                repeat=dict(run_id=q["run_id"],step_s=q["step_s"],gates=q["gates"],summary=q["summary"],deltas=deltas),
                receipts={name:sha(dest/name/"receipt.json") for name in ("1ms","0p5ms")},
                passed=all(p["gates"].values()) and all(q["gates"].values()) and all(d["passed"] for d in deltas.values()))
    return result


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out",type=Path)
    cli.add_argument("--step",type=float,choices=(.001,.0005),default=.001)
    cli.add_argument("--review",type=Path)
    cli.add_argument("--check",action="store_true")
    args=cli.parse_args()
    if args.review:
        r=review(args.review);path=args.review/"review.json"
        if args.check:
            if json.loads(path.read_bytes())!=json.loads(json.dumps(r)):raise ValueError("Changed course review")
        else:write(path,r)
        print(json.dumps(dict(passed=r["passed"],primary=r["summary"],repeat=r["repeat"]["deltas"])),flush=True)
    elif args.out:run(args.out,args.step)
    else:cli.error("Supply --out or --review")
