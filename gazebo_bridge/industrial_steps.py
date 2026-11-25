"""Measured factory thresholds with square vertical faces and finite wheel feedback."""
import argparse
import json
import math
import xml.etree.ElementTree as ET
from functools import partial
from pathlib import Path
from gazebo_bridge import industrial_floor_course as core
from sim import industrial_floor_course as lane
from sim import scout_industrial_pickup as rig
from sim.scout_floor_course import solid
from sim.scout_world import contact_sensor

BASE=rig.ROOT/"results/industrial-steps"
PLAN=BASE/"plan.json"
START=1.05
TREAD=.50
STEPS=[.010,.020]
LEVELS=(1,2,3,2,1)
SEGMENTS=("up_1","up_2","top_3","down_2","down_1")
EXTRA=("gazebo_bridge/industrial_steps.py",)


def plan():
    return dict(schema="loadwise-industrial-threshold-plan/1",model=rig.MODEL,risers_m=STEPS,tread_m=TREAD,first_riser_x_m=START,
                width_m=lane.WIDTH,goal_x_m=lane.GOAL,levels=LEVELS,active_wheel_torque_limit_nm=24.,
                peak_pitch_limit_deg=16.,max_terminal_error_m=.12,max_settled_speed_mps=.07,max_lateral_m=.10,
                minimum_crown_axle_height_tolerance_m=.008,max_rise_time_delta_s=1.,repeat_peak_tilt_delta_deg=3.,
                repeat_end_x_delta_m=.035,repeat="Repeat the largest passing case at 0.5 ms, or the smaller case if both fail.",
                control="The flat-course 100 Hz wheel controller follows the identical 4.50 m trajectory over 23 s.",
                airborne="At least two consecutive 100 Hz sample intervals (20 ms total) with zero positive contact of any robot link on any external surface and >2 mm signed geometric gap at both tyres. Corner and upright-face distance are included.",
                case="Empty 70.164 kg v1 Scout, neutral arms, no suspension or push-off. No applied body wrench.")


def profile(h):
    points=[(-.6,0.),(START,0.)];x=START
    for level in LEVELS:
        points.extend([(x,level*h),(x+TREAD,level*h)]);x+=TREAD
    points.extend([(x,0.),(5.2,0.)])
    return points


def world(step,h):
    document=ET.fromstring(rig.make_world(step));scene=document.find("world")
    scene.set("name","industrial_thresholds")
    for key in ("specimen","source_table"):scene.remove(scene.find(f"model[@name='{key}']"))
    floor=scene.find("model[@name='ground']/link");contact_sensor(floor,"ground")
    stub=ET.SubElement(scene,"model",name="floor_course");ET.SubElement(stub,"static").text="true"
    link=ET.SubElement(stub,"link",name="course")
    for i,(name,lvl) in enumerate(zip(SEGMENTS,LEVELS,strict=True)):
        z=h*lvl
        solid(link,name,(START+(i+.5)*TREAD,0.,z/2,0.,0.,0.),"box",{"size":(TREAD,lane.WIDTH,z)},".45 .48 .47 1")
    return ET.tostring(document,encoding="utf-8",xml_declaration=True)


def tyre_gaps(poses,h):
    p=profile(h)
    result={}
    for side in ("left","right"):
        x,y,z=poses[side][:3]
        if abs(y)>lane.WIDTH/2:raise ValueError("Transverse wheel travel exceeds the studied staircase region")
        dist=math.inf
        for (a,b),(c,d) in zip(p,p[1:]):
            px=min(max(a,x),c) if a<=c else min(max(c,x),a)
            pz=min(max(b,z),d) if b<=d else min(max(d,z),b)
            dist=min(dist,math.hypot(x-px,z-pz))
        result[side+"_surface_gap_m"]=dist-rig.WHEEL_RADIUS
    return result


def score(frames,control,events,h):
    contacts,strikes=core.joint_contacts(events)
    outside={round(t,6) for k,series in events.items() if "balance_scout::" in k and
             ("floor_course::" in k or "ground::" in k) for t in series}
    rows=[];first={};high=low=0.;longest=0.;streak=0.;last_t=0.
    for s in control:
        t=round(s["time_s"],6)
        import bisect
        high=max(high,min(s["left_surface_gap_m"],s["right_surface_gap_m"]))
        low=min(low,s["left_surface_gap_m"],s["right_surface_gap_m"])
        # Every integration tick is a candidate contact within this control interval.
        touching=any(round(t-j*.0005,6) in outside for j in range(20))
        flying=not touching and min(s["left_surface_gap_m"],s["right_surface_gap_m"])>.002
        streak=streak+.01 if flying else 0.;longest=max(longest,streak)
        if s["tick"]%4==0:
            row=dict(t=t,x=s["axle_x_m"],y=s["axle_y_m"],z=s["axle_z_m"],pitch_deg=s["pitch_deg"],
                     left_surface_gap_m=s["left_surface_gap_m"],right_surface_gap_m=s["right_surface_gap_m"])
            for side,groups in contacts.items():
                row[side]=sorted(k for k,ts in groups.items() if bisect.bisect_right(ts,last_t)<bisect.bisect_right(ts,t))
                for tag in row[side]:first.setdefault(side+"."+tag,t)
            last_t=t;rows.append(row)
    peak=max(abs(s["pitch_deg"]) for s in control)
    xfinal=control[-1]["axle_x_m"]
    apex=[s["axle_z_m"] for s in control if START+2*TREAD+.14<=s["axle_x_m"]<=START+3*TREAD-.14]
    crest=min(apex) if apex else None
    max_y=max(abs(s["axle_y_m"]) for s in control)
    vmax=max(abs(s["axle_vx_mps"]) for s in control if s["time_s"]>=lane.HORIZON-.6)
    gates=dict(reached=abs(xfinal-lane.GOAL)<=.12,settled=vmax<=.07,balanced=peak<=16.,
               all_landings=all(all(key in contacts[side] for key in (*SEGMENTS,"level")) for side in ("left","right")),
               crest=crest is not None and abs(crest-(3*h+rig.WHEEL_RADIUS))<=.008,lateral=max_y<=.10,body_clear=not strikes)
    summary=dict(riser_m=h,total_ascent_m=3*h,peak_pitch_deg=peak,final_x_m=xfinal,min_crown_axle_z_m=crest,
                 max_settled_speed_mps=vmax,maximum_abs_lateral_m=max_y,first_surface_contact_s=first,
                 peak_both_tires_geometric_gap_m=high,minimum_signed_tire_gap_m=low,
                 longest_all_links_contact_free_and_wheels_above_2mm_s=round(longest,6),airborne_20ms=longest>.019999,
                 peak_per_wheel_torque_nm=max(abs(s["per_wheel_nm"]) for s in control),non_tire_contact_pairs=strikes)
    return rows,gates,summary


def verify(folder,h):
    receipt,data=core.verify(folder,partial(world,h=h),plan_path=PLAN,evaluator=partial(score,h=h))
    frames=core.load_rows(folder/"frames.ndjson.gz")
    for f in frames:
        observed=tyre_gaps(dict(zip(f["links"],f["poses"],strict=True)),h)
        if any(abs(f["telemetry"][k]-v)>1e-9 for k,v in observed.items()):raise ValueError("Wheel geometry and pose differ")
    return receipt,data


def review():
    trials={};images={};picked=None
    for h in STEPS:
        key=f"{round(h*1000)}mm-1ms";r,frames=verify(BASE/key,h)
        trials[key]=dict(run_id=r["run_id"],gates=r["gates"],summary=r["summary"],step_s=r["step_s"],receipt_sha256=core.sha(BASE/key/"receipt.json"))
        images[key]=dict(profile_xz_m=profile(h),frames=frames)
        if all(r["gates"].values()):picked=h
    picked=picked or STEPS[0];parent=f"{round(picked*1000)}mm"
    fine=parent+"-0p5ms";r,_=verify(BASE/fine,picked)
    trials[fine]=dict(run_id=r["run_id"],gates=r["gates"],summary=r["summary"],step_s=r["step_s"],receipt_sha256=core.sha(BASE/fine/"receipt.json"))
    a=trials[parent+"-1ms"];b=trials[fine]
    deltas=dict(peak_deg=abs(a["summary"]["peak_pitch_deg"]-b["summary"]["peak_pitch_deg"]),
                final_x_m=abs(a["summary"]["final_x_m"]-b["summary"]["final_x_m"]))
    times=[abs(a["summary"]["first_surface_contact_s"][k]-v) for k,v in b["summary"]["first_surface_contact_s"].items()
           if k in a["summary"]["first_surface_contact_s"]]
    deltas["first_contact_s"]=max(times)
    return dict(schema="loadwise-industrial-threshold-review/1",model=rig.MODEL,mode="HOST REFERENCE",trials=trials,routes=images,
                repeat_parent=parent+"-1ms",repeat_deltas=deltas,repeat_pass=a["gates"]==b["gates"] and deltas["peak_deg"]<=3.
                and deltas["final_x_m"]<=.035 and deltas["first_contact_s"]<=1.)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__);cli.add_argument("--plan",action="store_true")
    cli.add_argument("--review",action="store_true");cli.add_argument("--check",action="store_true");cli.add_argument("--out",type=Path)
    cli.add_argument("--step",type=float,choices=(.0005,.001),default=.001);cli.add_argument("--riser-mm",type=int,choices=(10,20))
    args=cli.parse_args()
    if args.plan:
        BASE.mkdir(parents=True,exist_ok=True);core.write(PLAN,plan())
    elif args.review:
        r=review()
        if args.check:
            if json.loads((BASE/"review.json").read_bytes())!=json.loads(json.dumps(r)):raise ValueError("Review changed")
        else:core.write(BASE/"review.json",r)
        print(json.dumps({k:t["gates"] for k,t in r["trials"].items()}))
    else:
        if not args.out or not args.riser_mm:cli.error("A measurement needs --out and --riser-mm")
        if json.loads(PLAN.read_bytes())!=json.loads(json.dumps(plan())):raise ValueError("Changed preregistration")
        h=args.riser_mm/1000.
        core.run(args.out,args.step,world_factory=partial(world,h=h),extra_sources=EXTRA,plan_path=PLAN,
                 evaluator=partial(score,h=h),scenario="industrial-steps",observer=partial(tyre_gaps,h=h))
