"""Independently measure rolling travel, road geometry, deck pitch, tire clearance and dock."""
import argparse
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
import statistics
import sys
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from gazebo_bridge.check_leveling import close, digest, require
from gazebo_bridge.check_terrain import sphere_gap

DATA=ROOT/"results/leveling-drive"
APPROACH=ROOT/"results/leveling-drive-approach"
TIRES=("fl","fr","rl","rr")


def solids(path,plan):
    sdf=ET.parse(path)
    road=sdf.find("world/model[@name='terrain']")
    require(road.findtext("static")=="true", "Road must be stationary")
    require(len(sdf.findall("world/model"))==2,"Unexpected extra body or road input")
    rover=sdf.find("world/model[@name='rover']")
    require(all(j.findtext("parent")!="world" for j in rover.findall("joint")),"Vehicle is tied to world")
    for name in TIRES:
        require(rover.find(f"joint[@name='spin_{name}']").get("type")=="revolute","Wheel must spin independently")
    c=plan["route"]
    pieces=[]
    for item in road.findall("link/collision"):
        x,y,z,r,p,h=[float(v) for v in item.findtext("pose").split()]
        require(r==h==y==0,"Unexpected rotation")
        dims=[float(v) for v in item.findtext("geometry/box/size").split()]
        pieces.append((item.get("name"),[x,y,z,0,math.sin(p/2),0,math.cos(p/2)],dims))
        if item.get("name")=="descent":
            for direction,ex,ez in ((-1,c["entry_x_m"],c["upper_z_m"]),(1,c["exit_x_m"],c["lower_z_m"])):
                u=direction*dims[0]/2
                w=dims[2]/2
                require(close(x+u*math.cos(p)+w*math.sin(p),ex) and close(z-u*math.sin(p)+w*math.cos(p),ez),"Descent edge mismatch")
    require({p[0] for p in pieces}=={"upper_plateau","descent","lower_plateau"},"Road pieces")
    return pieces,rover


def spatial_grid(samples,locations):
    interpolated=[]
    keys=("pitch","front","rear")
    for x in locations:
        pair=next(((a,b) for a,b in zip(samples,samples[1:]) if a["x"]<=x<b["x"]),None)
        if pair is None:
            return []
        a,b=pair
        alpha=(x-a["x"])/(b["x"]-a["x"])
        interpolated.append({k:a[k]+alpha*(b[k]-a[k]) for k in keys})
    return interpolated


def verify(folder,plan,approach):
    m=json.loads((folder/"mission.json").read_bytes())
    entry=m["mode"]
    require(m["plan_sha256"]==digest(DATA/"plan.json") and m["mechanism_plan_sha256"]==digest(ROOT/"results/leveling-study/plan.json"),"Plan fingerprint")
    for name in ("world.sdf","trace.csv","poses.json.gz"):
        require(digest(folder/name)==m["artifact_sha256"][name],"Archive digest "+name)
    if approach:
        require(digest(DATA/folder.name/"world.sdf")==digest(folder/"world.sdf"),"Follow-up changed physical world")
        require(m["approach_plan_sha256"]==digest(APPROACH/"plan.json"),"Follow-up plan")
        frozen=gzip.decompress((APPROACH/"recorded-driver.py.gz").read_bytes())
    else:
        frozen=(ROOT/"gazebo_bridge/leveling_drive_v1.py").read_bytes().replace(b"\r\n",b"\n")
    # The historical samples retain the original driver under its execution-time pathname.
    current=(ROOT/"gazebo_bridge/leveling_drive.py").read_bytes().replace(b"\r\n",b"\n")
    allowed_drivers=(frozen,) if folder.parent in (DATA,APPROACH) else (frozen,current)
    require(any(hashlib.sha256(version).hexdigest()==m["source_sha256_lf"]["gazebo_bridge/leveling_drive.py"]
                for version in allowed_drivers),"Driver source fingerprint")
    archive=json.loads(gzip.decompress((folder/"poses.json.gz").read_bytes()))
    require(archive["run_id"]==m["run_id"],"Run identity")
    with (folder/"trace.csv").open(newline="") as f:
        trace=[{k:float(v) for k,v in row.items()} for row in csv.DictReader(f)]
    require(len(trace)==len(archive["frames"])==m["samples"],"Sample count")
    road,model=solids(folder/"world.sdf",plan)
    c=plan["route"]
    a=plan["acceptance"]
    grid_from,grid_to,increment=a["grade_grid_from_to_increment_m"]
    bench=json.loads((ROOT/"results/leveling-study/plan.json").read_bytes())["inputs"]
    body=model.find("link[@name='deck']")
    require(close(float(body.findtext("inertial/mass")),48.),"Secured deck mass")
    require(body.find("collision[@name='secured_cargo']") is not None,"Missing cargo")
    results=[]
    entire_gap=-math.inf
    local_gap=-math.inf
    max_torque=max_stroke=max_effort=0.
    first_traversal=None
    first_decel=None
    dock_ticks=0
    slowest_spin=math.inf
    for i,(row,frame) in enumerate(zip(trace,archive["frames"])):
        t=frame["time_s"]
        require(close(t,row["time_s"]) and close(t,(i+1)*c["control_period_s"]),"Sample timing")
        poses=dict(zip(archive["link_order"],frame["poses"]))
        require(all(close(sum(v*v for v in p[3:]),1) for p in poses.values()),"Non-unit orientation")
        deck=poses["deck"]
        x,y,z,qx,qy,qz,qw=deck
        up=(2*(qw*qy+qx*qz),2*(qy*qz-qw*qx),1-2*(qx*qx+qy*qy))
        pitch=math.degrees(math.asin(2*(qw*qy-qz*qx)))
        yaw=math.degrees(math.atan2(2*(qw*qz+qx*qy),1-2*(qy*qy+qz*qz)))
        require(close(pitch,row["deck_pitch_deg"]) and close(x,row["deck_x_m"]) and close(y,row["deck_y_m"]), "Chassis observations")
        require(close(yaw,row["deck_yaw_deg"]),"Chassis yaw")
        val=dict(x=x,pitch=pitch)
        for tag in ("front","rear"):
            q=sum((b-s)*v for b,s,v in zip(deck[:3],poses[tag+"_axle"][:3],up))-bench["neutral_axle_to_deck_m"]
            val[tag]=q
            require(close(q,row[tag+"_q_m"]) and close(q,row[tag+"_joint_q_m"],.0001),"Stroke from joint and independent poses")
            delayed=trace[i-4][tag+"_reference_m"] if i>=4 else 0.
            require(close(delayed,row[tag+"_target_m"]), "Actuator delay")
            max_stroke=max(max_stroke,abs(q))
            max_effort=max(max_effort,abs(row[tag+"_force_n"]))
        wheelposes=[poses["wheel_"+k] for k in TIRES]
        gaps=[sphere_gap(p[:3],road,bench["tire_radius_m"]) for p in wheelposes]
        for tag,gap in zip(TIRES,gaps):
            require(close(gap,row[tag+"_gap_m"]),"Wheel distance to static collision")
            max_torque=max(max_torque,abs(row[tag+"_torque_nm"]))
        if min(p[0] for p in wheelposes)>c["exit_x_m"] and first_traversal is None:
            first_traversal=t
        entire_gap=max(entire_gap,*gaps)
        if grid_from<=x<=grid_to:
            local_gap=max(local_gap,*gaps)
            slowest_spin=min(slowest_spin,*(row[tag+"_omega_radps"] for tag in TIRES))
        remaining=c["dock_target_x_m"]-x
        if t<c["settle_s"]:
            expected=0.
        else:
            expected=max(0.,remaining)/(4*plan["common_drive"]["speed_time_constant_s"]) if approach else math.sqrt(max(0.,remaining))
            expected=min(c["nominal_mps"],expected)
        require(close(expected,row["target_mps"]),"Nominal approach request")
        if x>c["exit_x_m"] and expected<c["nominal_mps"] and first_decel is None:
            first_decel=dict(time_s=t,x_m=x,speed_mps=row["speed_mps"],distance_left_m=remaining)
        dock=(abs(remaining)<=c["dock_tolerance_x_m"] and abs(y)<=c["dock_tolerance_y_m"]
              and abs(yaw)<=a["dock_max_yaw_deg"] and row["speed_mps"]<=a["dock_max_speed_mps"])
        dock_ticks=dock_ticks+1 if dock else 0
        results.append(val)
    locations=[grid_from+j*increment for j in range(1+round((grid_to-grid_from)/increment))]
    interpolated=spatial_grid(results,locations)
    require(len(interpolated)==len(locations),"Missing common grade coverage")
    rms=math.sqrt(statistics.mean(r["pitch"]**2 for r in interpolated))
    front=statistics.mean(r["front"] for r in interpolated)
    rear=statistics.mean(r["rear"] for r in interpolated)
    terminal=trace[-1]
    previous=archive["frames"][-2]["poses"][0]
    final=archive["frames"][-1]["poses"][0]
    pose_speed=math.dist(previous[:3],final[:3])/c["control_period_s"]
    require(close(pose_speed,terminal["speed_mps"],.002),"Terminal speed from finite differences")
    docked=dock_ticks>=round(a["dock_dwell_s"]/c["control_period_s"])
    require(docked==(m["outcome"]=="docked") and (docked or close(terminal["time_s"],c["horizon_s"])),"Incorrect terminal classification")
    checks=dict(all_wheels_passed_foot=first_traversal is not None,all_four_wheels_spinning_on_grade=slowest_spin>.1,
                stroke_within_limit=max_stroke<=a["max_axle_travel_m"],declared_torque=max_torque<=plan["common_drive"]["wheel_torque_limit_nm"],
                strut_effort_within_limit=max_effort<=bench["strut_force_limit_n"],grade_tire_gap=local_gap<=a["max_positive_tire_gap_in_grade_window_m"])
    if entry=="active":
        checks.update(common_grade_pitch=rms<=a["max_active_grade_rms_deg"],
                      opposed_stroke=min(front,-rear)>=a["min_front_extension_and_rear_retraction_m"])
    else:
        slope=(c["upper_z_m"]-c["lower_z_m"])/(c["exit_x_m"]-c["entry_x_m"])
        checks["locked_common_grade"]=abs(rms-math.degrees(math.atan(slope)))<=a["locked_rms_tolerance_from_grade_deg"]
    return dict(run_id=m["run_id"],outcome=m["outcome"],grade_rms_pitch_deg=rms,peak_abs_pitch_deg=max(abs(r["pitch"]) for r in results),
                grade_mean_front_stroke_m=front,grade_mean_rear_stroke_m=rear,max_abs_stroke_m=max_stroke,max_abs_strut_effort_n=max_effort,
                max_abs_wheel_torque_nm=max_torque,min_grade_wheel_spin_radps=slowest_spin,all_wheels_beyond_foot_s=first_traversal,
                max_signed_wheel_gap_m=entire_gap,max_grade_signed_wheel_gap_m=local_gap,first_terminal_decel=first_decel,
                terminal_time_s=terminal["time_s"],terminal_x_m=terminal["deck_x_m"],terminal_residual_to_target_m=c["dock_target_x_m"]-terminal["deck_x_m"],
                terminal_speed_mps=terminal["speed_mps"],terminal_speed_from_poses_mps=pose_speed,
                terminal_dock_ticks=dock_ticks,mechanism_checks=checks,dock_pass=docked)


def audit(folder,approach):
    plan=json.loads((DATA/"plan.json").read_bytes())
    cases={n:verify(folder/n,plan,approach) for n in plan["runs"]}
    require(len({v["run_id"] for v in cases.values()})==4,"Repeated run identity")
    a=plan["acceptance"]
    reduction={t:1-cases["active-"+t]["grade_rms_pitch_deg"]/cases["locked-"+t]["grade_rms_pitch_deg"] for t in ("1ms","2ms")}
    change={p:abs(cases[p+"-1ms"]["grade_rms_pitch_deg"]-cases[p+"-2ms"]["grade_rms_pitch_deg"]) for p in ("active","locked")}
    achieved=(all(all(v["mechanism_checks"].values()) for v in cases.values()) and
              min(reduction.values())>=a["min_pitch_rms_reduction_fraction"] and
              max(change.values())<=a["max_step_change_in_grade_rms_deg"])
    return dict(schema="loadwise-leveling-drive-audit/1",approach="distance" if approach else "original",
                spatial_grid_m=a["grade_grid_from_to_increment_m"],runs=cases,grade_rms_reduction_fraction=reduction,
                step_difference_deg=change,mechanism_pass=achieved,all_four_docked=all(v["dock_pass"] for v in cases.values()))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--approach",choices=("original","distance"),default="original")
    p.add_argument("--runs",type=Path)
    p.add_argument("--out",type=Path)
    p.add_argument("--check",action="store_true")
    args=p.parse_args()
    distance=args.approach=="distance"
    folder=args.runs or (APPROACH if distance else DATA)
    out=args.out or folder/"audit.json"
    report=audit(folder,distance)
    if args.check:
        require(report==json.loads(out.read_bytes()),"Stored audit changed from reconstructed measurements")
    else:
        out.write_bytes((json.dumps(report,indent=2,allow_nan=False)+"\n").encode())
    print(report["approach"],"mechanism",report["mechanism_pass"],"all four docked",report["all_four_docked"])
