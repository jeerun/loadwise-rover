"""Check climbing motion, sign of axle travel, uphill effort, terrain contacts and docking."""
import argparse
import csv
import gzip
import json
import math
from pathlib import Path
import statistics
import sys
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from gazebo_bridge.check_forklift import body, rotate, world
from gazebo_bridge.check_leveling import close, digest, require
from gazebo_bridge.check_leveling_drive import spatial_grid, TIRES
from gazebo_bridge.check_native_leveling import native_commands, rounded
from gazebo_bridge.check_terrain import sphere_gap

DATA=ROOT/"results/leveling-climb"
BASE=ROOT/"results/leveling-drive-approach"


def collision_geometry(folder, name, geometry):
    xml=ET.parse(folder/"world.sdf")
    ref=ET.parse(BASE/name/"world.sdf")
    rover=xml.find("world/model[@name='rover']")
    pose=rover.find("pose")
    require(pose is not None and close(float(pose.text.split()[2]),geometry["entry_z_m"]-geometry["exit_z_m"]), "Spawn altitude")
    rover.remove(pose)
    require(ET.tostring(rover)==ET.tostring(ref.find("world/model[@name='rover']")), "Vehicle physics differs from downhill counterpart")
    require(xml.findtext("world/physics/max_step_size")==ref.findtext("world/physics/max_step_size"),"Physics timestep mismatch")
    road=xml.find("world/model[@name='terrain']")
    require(road.findtext("static")=="true","Road must remain fixed")
    solids=[]
    endpoints={}
    for c in road.findall("link/collision"):
        x,y,z,r,p,h=map(float,c.findtext("pose").split())
        sx,sy,sz=map(float,c.findtext("geometry/box/size").split())
        require(r==h==y==0 and close(sy,geometry["width_m"]),"Wrong collision cross-section")
        pose=[x,y,z,0,math.sin(p/2),0,math.cos(p/2)]
        solids.append((c.get("name"),pose,(sx,sy,sz)))
        endpoints[c.get("name")]=world(pose,[(-sx/2,0,sz/2),(sx/2,0,sz/2)])
    require(set(endpoints)=={"lower_plateau","ascent","upper_plateau"},"Unexpected climb geometry")
    for ix,which in ((0,"entry"),(1,"exit")):
        target=[geometry[which+"_x_m"],0,geometry[which+"_z_m"]]
        lower_or_upper=endpoints["lower_plateau" if ix==0 else "upper_plateau"][1-ix]
        require(math.dist(endpoints["ascent"][ix],target)<1e-8 and math.dist(lower_or_upper,target)<1e-8,"Discontinuity at ramp edge")
    return solids


def measure(folder,name,plan,base,cfg,native_folder=None):
    mode=name.split("-")[0]
    m=json.loads((folder/"mission.json").read_bytes())
    require(m["terrain"]=="ascent" and m["terrain_plan_sha256"]==digest(DATA/"plan.json"),"Climb plan binding")
    require(m["plan_sha256"]==plan["base_vehicle_plan_sha256"] and m["approach_plan_sha256"]==plan["approach_plan_sha256"]
            and m["approach"]=="distance" and m["mode"]==mode,"Shared controls")
    for f in ("world.sdf","poses.json.gz","trace.csv"):
        require(digest(folder/f)==m["artifact_sha256"][f],"Incomplete physics evidence")
    frames_doc=json.loads(gzip.decompress((folder/"poses.json.gz").read_bytes()))
    frames=frames_doc["frames"]
    indices={k:i for i,k in enumerate(frames_doc["link_order"])}
    with (folder/"trace.csv").open(newline="") as f:
        rows=[{k:float(v) for k,v in r.items()} for r in csv.DictReader(f)]
    require(len(rows)==m["samples"]==len(frames) and m["run_id"]==frames_doc["run_id"],"Sample count/identity")
    g=plan["geometry"]
    solids=collision_geometry(folder,name,g)
    a=plan["acceptance"]
    x0,x1,delta=a["grade_grid_from_to_increment_m"]
    route=base["route"]
    crit=base["acceptance"]
    dt=route["control_period_s"]
    k=base["common_drive"]
    metrics=[]
    grade_torques=[]
    grade_gaps=[]
    grade_rates=[]
    all_gaps=[]
    max_stroke=max_force=max_torque=0.
    crest=None
    dock_count=0
    for i,(frame,row) in enumerate(zip(frames,rows)):
        poses=frame["poses"]
        deck=poses[indices["deck"]]
        x,y,z=deck[:3]
        require(close(frame["time_s"],row["time_s"]) and close(row["time_s"],(i+1)*dt), "Physical clock")
        require(all(close(sum(q*q for q in p[3:]),1) for p in poses),"Unit orientations")
        forward=rotate(deck[3:],(1,0,0))
        pitch=math.degrees(math.atan2(-forward[2],math.hypot(*forward[:2])))
        yaw=math.degrees(math.atan2(forward[1],forward[0]))
        require(close(pitch,row["deck_pitch_deg"]),"World pitch")
        sample={"pitch":pitch,"x":x}
        for axis in ("front","rear"):
            axle=poses[indices[axis+"_axle"]]
            stroke=-body(deck,[axle[:3]])[0][2]-cfg["neutral_axle_to_deck_m"]
            require(close(stroke,row[axis+"_joint_q_m"],.0001),"Independent joint travel")
            sample[axis]=stroke
            max_stroke=max(max_stroke,abs(stroke))
            max_force=max(max_force,abs(row[axis+"_force_n"]))
            ref=rows[i-4][axis+"_reference_m"] if i>=4 else 0.
            require(close(ref,row[axis+"_target_m"]),"Actuator delay")
        wheels=[poses[indices["wheel_"+t]] for t in TIRES]
        if crest is None and min(p[0] for p in wheels)>g["exit_x_m"]:
            crest=frame["time_s"]
        for p,tire in zip(wheels,TIRES):
            gap=sphere_gap(p[:3],solids,cfg["tire_radius_m"])
            require(close(gap,row[tire+"_gap_m"]), "Signed wheel gap from world geometry")
            all_gaps.append(gap)
            torque=row[tire+"_torque_nm"]
            max_torque=max(max_torque,abs(torque))
            if x0<=x<=x1:
                grade_gaps.append(gap)
                grade_torques.append(torque)
                grade_rates.append(row[tire+"_omega_radps"])
        left=route["dock_target_x_m"]-x
        expected=min(route["nominal_mps"],max(left,0)/(4*k["speed_time_constant_s"])) if row["time_s"]>=route["settle_s"] else 0
        require(close(expected,row["target_mps"]),"Inconsistent delivery request")
        dock_ok=(abs(left)<=route["dock_tolerance_x_m"] and abs(y)<=route["dock_tolerance_y_m"] and
                 abs(yaw)<=crit["dock_max_yaw_deg"] and row["speed_mps"]<=crit["dock_max_speed_mps"])
        dock_count=dock_count+1 if dock_ok else 0
        metrics.append(sample)
    count=1+round((x1-x0)/delta)
    grid=spatial_grid(metrics,[x0+j*delta for j in range(count)])
    last=rows[-1]
    docked=dock_count>=round(crit["dock_dwell_s"]/dt)
    require(docked==(m["outcome"]=="docked"),"Dock classification")
    xyz=[f["poses"][indices["deck"]][:3] for f in frames[-3:]]
    final_v=math.sqrt(sum(((3*q-4*p+o)/(2*dt))**2 for o,p,q in zip(*xyz)))
    require(close(final_v,last["speed_mps"],.002),"Terminal speed from poses")
    grade_rms=math.sqrt(statistics.mean(r["pitch"]**2 for r in grid)) if grid else None
    signed=statistics.mean(r["pitch"] for r in grid) if grid else None
    front=statistics.mean(r["front"] for r in grid) if grid else None
    rear=statistics.mean(r["rear"] for r in grid) if grid else None
    force=statistics.mean(grade_torques) if grade_torques else None
    checks=dict(whole_grade=len(grid)==count,all_wheels_past_crest=crest is not None,
                tire_clearance=bool(grade_gaps) and max(grade_gaps)<=a["max_grade_positive_tire_gap_m"],
                feasible_travel=max_stroke<=a["max_axle_travel_m"],
                wheel_effort_bounds=max_torque<=k["wheel_torque_limit_nm"],strut_effort_bounds=max_force<=cfg["strut_force_limit_n"],
                positive_uphill_effort=force is not None and force>0,physical_wheel_spin=bool(grade_rates) and min(grade_rates)>0)
    grade=(g["exit_z_m"]-g["entry_z_m"])/(g["exit_x_m"]-g["entry_x_m"])
    if mode=="locked":
        checks["locked_signed_pitch"]=signed is not None and abs(signed+math.degrees(math.atan(grade)))<=crit["locked_rms_tolerance_from_grade_deg"]
    else:
        checks["active_rms"]=grade_rms is not None and grade_rms<=a["max_active_grade_rms_deg"]
        checks["opposed_climb_travel"]=bool(grid) and min(-front,rear)>=a["expected_min_front_retraction_and_rear_extension_m"]
    result=dict(run_id=m["run_id"],outcome=m["outcome"],grade_rms_pitch_deg=grade_rms,grade_mean_signed_pitch_deg=signed,
                grade_mean_front_stroke_m=front,grade_mean_rear_stroke_m=rear,mean_grade_wheel_torque_nm=force,
                min_grade_wheel_spin_radps=min(grade_rates,default=None),max_abs_wheel_torque_nm=max_torque,
                max_grade_signed_wheel_gap_m=max(grade_gaps,default=None),max_signed_wheel_gap_m=max(all_gaps),
                max_abs_strut_effort_n=max_force,max_abs_stroke_m=max_stroke,peak_abs_pitch_deg=max(abs(r["pitch"]) for r in metrics),
                all_wheels_beyond_crest_s=crest,terminal_time_s=last["time_s"],terminal_x_m=last["deck_x_m"],
                terminal_residual_to_target_m=route["dock_target_x_m"]-last["deck_x_m"],terminal_speed_mps=last["speed_mps"],
                terminal_speed_from_poses_mps=final_v,terminal_dock_ticks=dock_count,dock_pass=docked,mechanism_checks=checks)
    if native_folder:
        result.update(native_commands(native_folder,m,frames,indices,rows,cfg))
    return result


def audit(folder, native):
    plan=json.loads((DATA/"plan.json").read_bytes())
    base=json.loads((ROOT/"results/leveling-drive/plan.json").read_bytes())
    cfg=json.loads((ROOT/"results/leveling-study/plan.json").read_bytes())["inputs"]
    runs={}
    for name in plan["runs"]:
        use_native=native is not None and name.startswith("active")
        target=Path(native[0 if name.endswith("2ms") else 1]) if use_native else None
        runs[name]=measure(target/"motion" if target else folder/name,name,plan,base,cfg,target)
    require(len({r["run_id"] for r in runs.values()})==len(runs),"Run identities must be unique")
    a=plan["acceptance"]
    reduction={}
    for step in ("1ms","2ms"):
        l=runs["locked-"+step]["grade_rms_pitch_deg"]
        v=runs["active-"+step]["grade_rms_pitch_deg"]
        reduction[step]=1-v/l if l and v is not None else None
    spread={}
    for mode in ("locked","active"):
        pair=[runs[mode+"-"+step]["grade_rms_pitch_deg"] for step in ("1ms","2ms")]
        spread[mode]=abs(pair[0]-pair[1]) if None not in pair else None
    passes=all(all(r["mechanism_checks"].values()) for r in runs.values())
    passes=passes and all(v is not None and v>=a["min_rms_reduction_fraction"] for v in reduction.values())
    passes=passes and all(v is not None and v<=a["max_interstep_rms_change_deg"] for v in spread.values())
    return rounded(dict(schema="loadwise-climb-audit/1",active_source="QNX" if native else "host",terrain_plan_sha256=digest(DATA/"plan.json"),
                        runs=runs,grade_rms_reduction_fraction=reduction,step_difference_deg=spread,mechanism_pass=passes,
                        all_four_docked=all(r["dock_pass"] for r in runs.values())))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--runs",type=Path,default=DATA)
    p.add_argument("--native",nargs=2,type=Path,metavar=("2MS_RECEIPT_DIRECTORY","1MS_RECEIPT_DIRECTORY"))
    p.add_argument("--out",type=Path)
    p.add_argument("--check",action="store_true")
    a=p.parse_args()
    out=a.out or ((a.native[0]/"comparison.json") if a.native else a.runs/"audit.json")
    r=audit(a.runs,a.native)
    if a.check:
        require(json.loads(out.read_bytes())==r,"Archived climb audit differs")
    else:
        out.write_bytes((json.dumps(r,indent=2,allow_nan=False)+"\n").encode())
    print(f"{r['active_source']} ascent: mechanism={r['mechanism_pass']}, all docked={r['all_four_docked']}")
