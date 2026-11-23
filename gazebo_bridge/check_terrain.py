"""Verify the physical surface cross-section, measured poses, straight drive and docking."""
import argparse
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from gazebo_bridge.check_forklift import body, world

DATA=ROOT/"results/terrain-study"


def require(fact, message):
    if not fact:
        raise ValueError(message)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def close(a,b):
    return math.isclose(a,b,abs_tol=1e-8,rel_tol=1e-10)


def solids(folder, surface, profile):
    sdf=ET.parse(folder/"world.sdf")
    loaded=[]
    for model in sdf.findall("world/model"):
        if model.findtext("static")!="true":
            continue
        for item in model.findall("link/collision"):
            x,y,z,r,p,h=map(float,item.findtext("pose").split())
            require(r==0 and h==0, "Unexpected rotated floor orientation")
            dims=[float(v) for v in item.findtext("geometry/box/size").split()]
            loaded.append((item.get("name"),[x,y,z,0,math.sin(p/2),0,math.cos(p/2)],dims))
    names={x[0] for x in loaded}
    required={"flat":{"ground"},"ramp":{"ground","incline","plateau"},"seam":{"ground","joint"}}
    require(names==required[surface], "Unexpected static collision surface")
    sections={"incline":(1,2),"plateau":(2,3),"joint":(2,3)}
    for name,pose,(sx,sy,sz) in loaded:
        if name=="ground":
            require(close(pose[2]+sz/2,0), "Reference floor height differs")
            continue
        require(close(sy,2.), "Terrain width differs from the plan")
        ends=world(pose,[(-sx/2,0,sz/2),(sx/2,0,sz/2)])
        for end,ix in zip(ends,sections[name]):
            require(close(end[0],profile[ix][0]) and close(end[2],profile[ix][1]),
                    "Solver surface top differs from the declared profile")
    radii=[float(sdf.findtext(f"world/model[@name='rover']/link[@name='wheel_{s}']/collision/geometry/sphere/radius"))
           for s in ("fl","fr","rl","rr")]
    require(all(close(r,.08) for r in radii),"Unexpected tire collision radius")
    return loaded,radii


def sphere_gap(center, parts, radius):
    # Clamp a point in each oriented box frame and measure the shortest Euclidean distance.
    # All recorded wheel centers are on or outside the solid in this study.
    closest=math.inf
    for _,pose,size in parts:
        p=body(pose,[center])[0]
        edge=[max(-s/2,min(v,s/2)) for v,s in zip(p,size)]
        distance=math.dist(p,edge)
        require(distance>0, "A wheel center is buried inside an obstacle")
        closest=min(closest,distance-radius)
    return closest


def verify(folder, plan, surface, step):
    m=json.loads((folder/"mission.json").read_bytes())
    require(m["plan_sha256"]==sha(DATA/"plan.json") and m["surface"]==surface and m["step_s"]==step
            and m["producer"]=="host-cpp-lockstep", "Terrain mission provenance differs")
    for name in ("commands.json.gz","poses.json.gz","trace.csv","world.sdf"):
        require(sha(folder/name)==m["artifact_sha256"][name], "Invalid digest: "+name)
    with gzip.open(folder/"poses.json.gz","rt") as f:
        motion=json.load(f)
    with gzip.open(folder/"commands.json.gz","rt") as f:
        controller=json.load(f)
    with (folder/"trace.csv").open(newline="") as f:
        rows=list(csv.DictReader(f))
    require(motion["run_id"]==m["run_id"]==controller["run_id"] and
            len(rows)==m["samples"]==len(motion["frames"])==len(controller["records"])//2,
            "Pose, mission and control clocks differ")
    parts,radii=solids(folder,surface,plan["surfaces"][surface]["profile_xz_m"])
    qualify=0
    first_crossed=None
    maxpitch=maxroll=dx=dy=0.
    maxgap=-math.inf
    gap_count=0
    edge=3.12 if surface=="seam" else 4.25
    for i,(r,frame) in enumerate(zip(rows,motion["frames"],strict=True)):
        require(frame["tick"]==int(r["tick"])==i and close(frame["time_s"],(i+1)*.02),"Physics frame missing")
        poses=frame["poses"]
        require(len(poses)==7 and all(close(sum(q*q for q in p[3:]),1) for p in poses),"Invalid link pose")
        x,y,_=poses[0][:3]
        qx,qy,qz,qw=poses[0][3:]
        pitch=math.degrees(math.asin(max(-1,min(1,2*(qw*qy-qz*qx)))))
        roll=math.degrees(math.atan2(2*(qw*qx+qy*qz),1-2*(qx*qx+qy*qy)))
        require(close(x,float(r["x_m"])) and close(y,float(r["y_m"])) and
                close(pitch,float(r["pitch_deg"])) and close(roll,float(r["roll_deg"])),
                "Telemetry differs from chassis pose")
        replies=controller["records"]
        speed,steer=replies[2*i:2*i+2]
        require(speed["tick"]==steer["tick"]==i and speed["request"].startswith("LWROUTE1 adaptive ")
                and steer["request"].startswith("LWSTEER1 adaptive ") and int(r["applied_tick"])==max(-1,i-4)
                and close(float(r["issued_target_mps"]),float(speed["reply"].split()[0]))
                and close(float(r["target_mps"]),0. if i<4 else float(replies[2*(i-4)]["reply"].split()[0])),
                "Native-host command or delayed actuation does not match")
        if r["phase"]!="carry":
            continue
        gaps=[sphere_gap(p[:3],parts,rad) for p,rad in zip(poses[3:],radii)]
        require(all(close(gap,float(r["wheel_gap_"+tag+"_m"])) for gap,tag in zip(gaps,("fl","fr","rl","rr"))),
                "Recorded wheel gap differs from independently transformed SDF solids")
        relative=body(poses[0],[poses[2][:3]])[0]
        dx=max(dx,abs(relative[0]-.69))
        dy=max(dy,abs(relative[1]))
        maxpitch,maxroll=max(maxpitch,abs(pitch)),max(maxroll,abs(roll))
        if max(gaps)>maxgap:
            maxgap=max(gaps)
            gap_peak=(frame["time_s"],motion["link_order"][3+gaps.index(maxgap)])
        gap_count+=max(gaps)>.002
        if first_crossed is None and min(wheel[0] for wheel in poses[3:])>edge:
            first_crossed=frame["time_s"]
        yaw=math.degrees(math.atan2(2*(qw*qz+qx*qy),1-2*(qy*qy+qz*qz)))
        qualifies=0<5.60-x<=.15 and abs(y)<=.12 and abs(yaw)<=5 and float(r["speed_mps"])<=.03
        qualify=qualify+1 if qualifies else 0
    require((qualify>=15)==(m["outcome"]=="docked") and (dx<=.10 and dy<=.08)==m["load_retained"] and
            all(close(a,b) for a,b in ((dx,m["max_pallet_forward_error_m"]),(dy,m["max_pallet_lateral_error_m"]),
                (maxpitch,m["peak_abs_pitch_deg"]),(maxroll,m["peak_abs_roll_deg"]),(maxgap,m["max_wheel_surface_gap_m"]))),
            "Recorded outcome or peak differs from poses")
    require(first_crossed==m["all_wheels_past_feature_s"] and gap_count==m["samples_exceeding_2mm_wheel_gap"],
            "Surface crossing or geometric gap indicator differs")
    return dict(run_id=m["run_id"],outcome=m["outcome"],terminal_s=round(m["terminal"]["time_s"],6),
                final_base_x_m=round(x,8),final_base_y_m=round(y,8),final_base_z_m=round(poses[0][2],8),
                peak_abs_pitch_deg=round(maxpitch,6),peak_abs_roll_deg=round(maxroll,6),passed_surface_s=first_crossed,
                max_wheel_gap_m=round(maxgap,8),peak_gap_wheel=gap_peak[1],peak_gap_s=gap_peak[0],
                gap_exceedance_samples=gap_count,retained_load=m["load_retained"],
                max_longitudinal_pallet_shift_m=round(dx,8),max_lateral_pallet_shift_m=round(dy,8))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check",action="store_true")
    mode.add_argument("--out",type=Path)
    args=parser.parse_args()
    plan=json.loads((DATA/"plan.json").read_bytes())
    trials={}
    for case in plan["order"]:
        surface,time=case.split("-")
        trials[case]=verify(DATA/case,plan,surface,.001 if time=="1ms" else .002)
    result=dict(schema="loadwise-terrain-audit/1",plan_sha256=sha(DATA/"plan.json"),trials=trials)
    if args.check:
        require(json.loads((DATA/"audit.json").read_bytes())==result,"Archived terrain audit differs")
    else:
        args.out.write_bytes((json.dumps(result,indent=2,allow_nan=False)+"\n").encode())
    print(f"Verified {len(trials)} floor traversals against physical SDF geometry, motion and control records.")
