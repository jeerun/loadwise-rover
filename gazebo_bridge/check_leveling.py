"""Reconstruct the physical bench inputs, strut movement and deck response from archives."""
import argparse
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
import statistics
import xml.etree.ElementTree as ET

DATA = Path(__file__).resolve().parents[1]/"results/leveling-study"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def close(a,b,tol=1e-7):
    return abs(a-b)<=tol


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def measure(folder, plan, plan_hash):
    motion = json.loads(gzip.decompress((folder/"poses.json.gz").read_bytes()))
    mission = json.loads((folder/"mission.json").read_bytes())
    with (folder/"trace.csv").open(newline="") as f:
        trace = [{k:float(v) for k,v in r.items()} for r in csv.DictReader(f)]
    sdf = ET.parse(folder/"world.sdf")
    deck = sdf.find("world/model[@name='bench']")
    c, limits = plan["inputs"], plan["acceptance"]
    require(mission["mode"]==folder.name.split("-")[0] and
            close(mission["step_s"],float(folder.name.split("-")[1][:-2])/1000),"Folder/manifest disagreement")
    require(close(float(sdf.findtext("world/physics/max_step_size")),mission["step_s"]), "Solver step")
    require(motion["run_id"]==mission["run_id"] and mission["plan_sha256"]==plan_hash, "Provenance")
    for name,checksum in mission["artifact_sha256"].items():
        require(digest(folder/name)==checksum, "Archive checksum: "+name)
    require(len(trace)==len(motion["frames"])==mission["samples"]==round(c["horizon_s"]/c["control_period_s"]), "Sample count")
    require(close(float(deck.findtext("link[@name='deck']/inertial/mass")),c["deck_mass_kg"]+c["rigid_cargo_mass_kg"]),"Deck and cargo mass")
    require(deck.find("joint[@name='heave']").get("type")=="prismatic" and deck.find("joint[@name='pitch']").get("type")=="revolute","Bench degrees of freedom")
    mode=mission["mode"]
    tags=("front","rear")
    radius, half_depth, anchor = {}, {}, {}
    for tag in tags:
        strut=deck.find(f"joint[@name='{tag}_strut']")
        require(strut.get("type")==("fixed" if mode=="locked" else "prismatic"), "Strut type")
        if mode=="active":
            require(close(float(strut.findtext("axis/limit/upper")),c["strut_limit_m"]) and
                    close(float(strut.findtext("axis/limit/lower")),-c["strut_limit_m"]), "Joint stops")
        link=deck.find(f"link[@name='{tag}_axle']")
        anchor[tag]=float(link.findtext("pose").split()[0])
        spheres=link.findall("collision/geometry/sphere/radius")
        require(len(spheres)==2 and all(close(float(s.text),c["tire_radius_m"]) for s in spheres),"Tire shapes")
        radius[tag]=float(spheres[0].text)
        shape=sdf.find(f"world/model[@name='{tag}_platform']/link/collision/geometry/box/size")
        half_depth[tag]=float(shape.text.split()[2])/2
    require(close(anchor["front"]-anchor["rear"],c["wheelbase_m"]), "Bench wheelbase")
    data=[]
    last_reference=[0.,0.]
    delay_ticks=round(c["control_delay_s"]/c["control_period_s"])
    for idx,(row,frame) in enumerate(zip(trace,motion["frames"])):
        t=(idx+1)*c["control_period_s"]
        require(close(row["time_s"],t) and close(frame["time_s"],t), "Sample alignment")
        poses=dict(zip(motion["link_order"],frame["poses"]))
        for pose in poses.values():
            require(all(math.isfinite(v) for v in pose) and close(sum(v*v for v in pose[3:]),1), "World quaternion")
        x,y,z,qx,qy,qz,qw=poses["deck"]
        pitch=math.asin(max(-1,min(1,2*(qw*qy-qz*qx))))
        require(close(row["deck_pitch_deg"],math.degrees(pitch)), "World pitch")
        actual=dict(time_s=t,pitch_deg=math.degrees(pitch))
        for i,tag in enumerate(tags):
            axle=poses[tag+"_axle"]
            pad=poses[tag+"_pad"]
            pos=(t-c["start_s"])*c["speed_mps"] - (c["wheelbase_m"] if i else 0)
            requested_z=c["nominal_pad_top_z_m"] + c["grade"]*max(0,min(c["run_m"],pos))
            require(close(requested_z,row[tag+"_pad_target_z_m"]), "Road input")
            # Deck's local +z axis in world. Project relative wheel center onto it.
            up=(2*(qx*qz+qw*qy), 2*(qy*qz-qw*qx), 1-2*(qx*qx+qy*qy))
            displacement=sum((a-b)*u for a,b,u in zip((x,y,z),axle[:3],up))-c["neutral_axle_to_deck_m"]
            require(close(displacement,row[tag+"_q_m"]) and close(displacement,row[tag+"_joint_q_m"],.0001), "Stroke from pose and joint")
            top=pad[2]+half_depth[tag]
            require(close(top,row[tag+"_pad_top_z_m"]) and close(axle[2]-radius[tag]-top,row[tag+"_tire_gap_m"]), "Tire gap")
            target=row[tag+"_target_m"]
            ref=row[tag+"_reference_m"]
            require(close(target,trace[idx-delay_ticks][tag+"_reference_m"] if idx>=delay_ticks else 0.), "Four-tick delay")
            require(abs(ref-last_reference[i])<=c["strut_reference_rate_mps"]*c["control_period_s"]+1e-12, "Reference slew")
            last_reference[i]=ref
            actual[tag+"_stroke_m"]=displacement
            actual[tag+"_tracking_m"]=abs(top-requested_z)
            actual[tag+"_gap_m"]=axle[2]-radius[tag]-top
            actual[tag+"_force_n"]=abs(row[tag+"_force_n"])
            require(abs(target)<=c["strut_limit_m"] and actual[tag+"_force_n"]<=c["strut_force_limit_n"],"Command bounds")
            require(abs(row[tag+"_pad_force_n"])<=c["pad_force_limit_n"], "Platform force")
        data.append(actual)
    def window(key):
        a,b=limits[key]
        return [r for r in data if a-1e-9<=r["time_s"]<=b+1e-9]
    grade=window("window_s")
    rms=math.sqrt(statistics.mean(r["pitch_deg"]**2 for r in grade))
    require(close(rms,mission["grade_rms_pitch_deg"]), "RMS cross-check")
    result=dict(grade_rms_pitch_deg=rms,peak_abs_pitch_deg=max(abs(r["pitch_deg"]) for r in data),
                peak_at_s=max(data,key=lambda r:abs(r["pitch_deg"]))["time_s"],
                max_rest_pitch_deg=max(abs(r["pitch_deg"]) for r in window("rest_window_s")),
                max_exit_pitch_deg=max(abs(r["pitch_deg"]) for r in window("exit_window_s")),
                max_pad_tracking_error_m=max(r[tag+"_tracking_m"] for r in data for tag in tags),
                max_signed_tire_gap_m=max(r[tag+"_gap_m"] for r in data for tag in tags),
                min_signed_tire_gap_m=min(r[tag+"_gap_m"] for r in data for tag in tags),
                max_abs_travel_m=max(abs(r[tag+"_stroke_m"]) for r in data for tag in tags),
                max_abs_strut_effort_n=max(r[tag+"_force_n"] for r in data for tag in tags),
                grade_mean_front_stroke_m=statistics.mean(r["front_stroke_m"] for r in grade),
                grade_mean_rear_stroke_m=statistics.mean(r["rear_stroke_m"] for r in grade))
    checked=dict(rest_and_exit=max(result["max_rest_pitch_deg"],result["max_exit_pitch_deg"])<=limits["max_rest_or_exit_pitch_deg"],
                 pad_tracking=result["max_pad_tracking_error_m"]<=limits["max_pad_tracking_error_m"],
                 tire_gap=result["max_signed_tire_gap_m"]<=limits["max_tire_gap_m"],
                 physical_travel=result["max_abs_travel_m"]<=c["strut_limit_m"]+limits["max_travel_excess_m"])
    if mode=="locked":
        checked["locked_grade_response"]=abs(rms-math.degrees(math.atan(abs(c["grade"]))))<=limits["locked_grade_pitch_tolerance_deg"]
    else:
        checked["common_grade_pitch"]=rms<=limits["max_active_grade_rms_deg"]
        checked["opposing_travel"]=min(result["grade_mean_front_stroke_m"],-result["grade_mean_rear_stroke_m"])>=limits["min_opposite_travel_m"]
    return dict(run_id=mission["run_id"], **result, checks=checked)


def audit(folder):
    plan=json.loads((DATA/"plan.json").read_bytes())
    key=digest(DATA/"plan.json")
    results={name:measure(folder/name,plan,key) for name in plan["runs"]}
    require(len({r["run_id"] for r in results.values()})==4,"Distinct Gazebo runs required")
    a=plan["acceptance"]
    reductions={}
    for step in ("1ms","2ms"):
        locked=results["locked-"+step]["grade_rms_pitch_deg"]
        active=results["active-"+step]["grade_rms_pitch_deg"]
        reductions[step]=1-active/locked
    differences={p:abs(results[p+"-1ms"]["grade_rms_pitch_deg"]-results[p+"-2ms"]["grade_rms_pitch_deg"]) for p in ("locked","active")}
    passes=all(all(r["checks"].values()) for r in results.values()) and min(reductions.values())>=a["min_pitch_rms_reduction_fraction"] and max(differences.values())<=a["max_step_change_in_grade_rms_deg"]
    return dict(schema="loadwise-leveling-audit/1",plan_sha256=key,runs=results,grade_rms_reduction_fraction=reductions,
                step_difference_deg=differences,passes_declared_criteria=passes)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs",type=Path,default=DATA)
    parser.add_argument("--out",type=Path,default=DATA/"audit.json")
    parser.add_argument("--check",action="store_true")
    args=parser.parse_args()
    report=audit(args.runs)
    if args.check:
        require(report==json.loads(args.out.read_bytes()), "Archived audit differs from reconstruction")
    else:
        args.out.write_bytes((json.dumps(report,indent=2,allow_nan=False)+"\n").encode())
    print("Verified 4 independent Gazebo runs. Declared mechanism criteria:",report["passes_declared_criteria"])
