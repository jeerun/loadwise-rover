"""Reconstruct the timing grid, neighbor selection and native and smaller-step repeats."""
import argparse
import json
import math
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gazebo_bridge.check_blind_corner import map_evidence, telemetry
from gazebo_bridge.check_crossing import (colliders, command_audit, digest, native_audit,
                                         near, read_gzip, read_json, require, rounded, solver_contacts)
from gazebo_bridge.check_forklift import body, extent, world

DATA = ROOT / "results/timing-sweep"
ORIGINAL = ROOT / "results/crossing/plan.json"
BLIND = ROOT / "results/blind-corner/plan.json"
FAILURES = {"contact", "reserve_breach", "incomplete"}


def folder_name(group, offset, policy):
    prefix = "m" if offset < 0 else "p" if offset > 0 else "z"
    return f"runs/{group}/{prefix}{round(1000*abs(offset)):04d}-{policy}"


def classify(contact, breach, completed, genuine_yield, cart_window, rover_window):
    if contact:
        return "contact"
    if breach:
        return "reserve_breach"
    if not completed:
        return "incomplete"
    if genuine_yield:
        return "yielded"
    cart_start, cart_clear = cart_window
    rover_start, rover_clear = rover_window
    if cart_clear is not None and rover_start is not None and cart_clear <= rover_start:
        return "passed_after_cart"
    if rover_clear is not None and cart_start is not None and rover_clear <= cart_start:
        return "passed_before_cart"
    if cart_start is None or rover_start is None:
        return "unresolved"
    return "moving_clearance"


def first_time(samples, key):
    return next((s["t"] for s in samples if s[key]), None)


def active_window(samples, key):
    """First occupied sample and first clear sample after the last occupied one."""
    indices = [i for i, s in enumerate(samples) if s[key]]
    if not indices:
        return [None,None]
    last = indices[-1]+1
    return [samples[indices[0]]["t"], samples[last]["t"] if last < len(samples) else None]


def sample_geometry(folder, mission, rows, poses, fixed):
    # Use the SDF collision vertices, including the fork carriage and free load.
    xml = ET.parse(folder/"world.sdf")
    rover = xml.find(".//model[@name='rover']")
    def boxes(model, link):
        return colliders(model.find("link[@name='"+link+"']"))
    fork = boxes(rover,"fork")
    pallet = xml.find(".//model[@name='pallet']")
    require(pallet.find("joint") is None and pallet.findtext("static") != "true","Pallet was attached")
    load = boxes(pallet,"load")
    cart = boxes(xml.find(".//model[@name='cross_cart']"),"cart")
    def flatten(shapes):
        return [v for corners in shapes.values() for v in corners]
    vehicle = flatten(boxes(rover,"base"))+flatten(boxes(rover,"mast_assembly"))
    wheels = {l.get("name"):float(l.findtext("collision/geometry/sphere/radius"))
              for l in rover.findall("link") if l.get("name").startswith("wheel_")}
    require(len(wheels)==4 and len(fork)==3 and len(cart)==1 and len(load)==5,"Wrong collision geometry")
    fork_shapes, cart_shapes = flatten(fork),flatten(cart)
    runners = flatten({k:v for k,v in load.items() if k.startswith("runner")})
    cargo = flatten(load)
    spec = read_json(ORIGINAL)["cart"]
    samples = []
    low_floor, max_forward, max_lateral = math.inf,0.,0.
    held = False
    clears = 0
    for i,(r,frame) in enumerate(zip(rows,poses["frames"],strict=True)):
        t=rounded(float(r["time_s"]))
        require(i==frame["tick"]==int(r["tick"]) and near(t,frame["time_s"]) and near(t,(i+1)*mission["control_step_s"]),
                "Missing sample or inconsistent physics time")
        transforms = dict(zip(poses["link_order"],frame["poses"],strict=True))
        require(all(len(p)==7 and near(sum(q*q for q in p[3:]),1,1e-6) for p in transforms.values()),"Invalid transform")
        obstacle,base,load_pose = (transforms[k] for k in ("cart","base","load"))
        cart_vertices = world(obstacle,cart_shapes)
        cx,cxmax = extent(cart_vertices,0)
        cy,cymax = extent(cart_vertices,1)
        loaded = world(transforms["fork"],fork_shapes)+world(load_pose,cargo)
        fxlo,fxhi = extent(loaded,0)
        fylo,fyhi = extent(loaded,1)
        signed_gap = cx-fxhi
        side = max(cy-fyhi,fylo-cymax)
        require(near(base[0],float(r["x_m"])) and near(base[1],float(r["y_m"])) and
                near(obstacle[0],float(r["cart_x_m"])) and near(obstacle[1],float(r["cart_y_m"])) and
                near(signed_gap,float(r["front_gap_m"])) and near(side,float(r["lateral_gap_m"])) and
                near(math.hypot(max(0.,side),max(0.,signed_gap,fxlo-cxmax)),float(r["gap_m"])),
                "Reported range or pose differs from collision transforms")
        carry = r["phase"]=="carry"
        lateral = carry and base[0] < spec["x_m"] and abs(float(r["yaw_deg"]))<2 and side<=0
        in_range = lateral and signed_gap <= fixed["visibility_m"]
        visible = carry and signed_gap<=fixed["visibility_m"] and base[0]<=spec["x_m"]+1.
        occupied = visible and abs(obstacle[1])<=spec["approach_band_center_abs_y_m"]
        release = False
        if occupied:
            held,clears=True,0
        elif visible and held:
            clears+=1
            if clears>=fixed["rearm_clear_samples"]:
                held,release=False,True
        require(visible==(r["sensor_visible"]=="True") and occupied==(r["occupied"]=="True") and
                held==(r["hold"]=="True") and clears==int(r["clear_samples"]),"Observation, hold or rearm mismatch")
        speed=float(r["speed_mps"])
        s=dict(t=t,x=base[0],y=base[1],cart_y=obstacle[1],cart_bounds=(cy,cymax),front=signed_gap,inside=in_range,
               breached=lateral and signed_gap<fixed["forward_reserve_m"],detected=occupied,
               reply=held and r["issued_reason"] in ("INFEASIBLE","DOCK") and
               float(r["issued_target_mps"]) < float(r["nominal_mps"])-.005,
               applied=held and r["reason"] in ("INFEASIBLE","DOCK") and
               float(r["target_mps"]) < float(r["nominal_mps"])-.005,
               stopped=held and speed<=fixed["stop_threshold_mps"], release=release,speed=speed,rover_lane=False,
               genuine_stop=in_range and occupied and held and speed<=fixed["stop_threshold_mps"])
        if carry:
            vertices = world(base,vehicle)+loaded
            x0,x1 = extent(vertices,0)
            y0,y1 = extent(vertices,1)
            for wheel,radius in wheels.items():
                wx,wy=transforms[wheel][:2]
                x0,x1=min(x0,wx-radius),max(x1,wx+radius)
                y0,y1=min(y0,wy-radius),max(y1,wy+radius)
            s["rover_lane"] = x1>=cx and x0<=cxmax
            s["width"] = (y0,y1)
            floor = min(v[2] for v in world(load_pose,runners))
            require(near(floor,float(r["pallet_bottom_m"])),"Recorded pallet clearance differs from runner corners")
            forward,left,_=body(base,[load_pose[:3]])[0]
            low_floor=min(low_floor,floor)
            max_forward=max(max_forward,abs(forward-.69))
            max_lateral=max(max_lateral,abs(left))
        samples.append(s)
    lane = next(s["width"] for s in samples if "width" in s)
    for s in samples:
        low,high=s["cart_bounds"]
        s["cart_lane"] = high>=lane[0] and low<=lane[1]
    criteria = read_json(ORIGINAL)["declared_criteria"]
    retained = (low_floor>=criteria["minimum_carry_runner_floor_m"] and
                max_lateral<=criteria["max_lateral_load_displacement_m"] and
                max_forward<=criteria["max_longitudinal_load_displacement_m"])
    last=dict(zip(poses["link_order"],poses["frames"][-1]["poses"]))
    x,y,_=last["base"][:3]
    qx,qy,qz,qw=last["base"][3:]
    yaw=math.degrees(math.atan2(2*(qw*qz+qx*qy),1-2*(qy*qy+qz*qz)))
    docked=(0 < 4.15-y <=.25 and abs(x-6.06)<=.25 and 82<=yaw<=98 and samples[-1]["speed"]<=.03)
    require(retained==mission["checks"]["load_retained"] and docked==mission["checks"]["docked"],
            "Delivery or load-retention flag differs from measured physical state")
    return samples,retained,docked,rounded(low_floor)


def scored_contacts(folder, mission, terminal):
    # A step batch can finish after the last controller sample. Verify the complete
    # transport stream, but score only messages dated inside the mission itself.
    solver_contacts(folder,mission)
    record=mission["contacts"]
    pairs={}
    excluded=0
    for event in record["contacts"]:
        names=tuple(sorted(record["entities"].get(str(event[k]["id"])) or event[k]["name"]
                           for k in ("collision1","collision2")))
        if "cross_cart::cart::cart_body" not in names or not any(n.startswith(("rover::","pallet::")) for n in names):
            continue
        if event["sim_s"] > terminal + 1e-9:
            excluded+=1
        else:
            pairs.setdefault(names,[]).append(event["sim_s"])
    return [dict(links=list(names),sim_s=rounded(min(times)),last_s=rounded(max(times)),count=len(times))
            for names,times in sorted(pairs.items())],excluded


def audit_run(folder, plan, offset, group, policy):
    mission=read_json(folder/"mission.json")
    fixed=plan["fixed"]
    require(near(mission["cart_start_s"],plan["original_start_s"]+offset) and mission["timing_offset_s"]==offset and
            mission["timing_plan_sha256"]==digest(DATA/"plan.json") and mission["blind_plan_sha256"]==digest(BLIND)
            and mission["blind_strategy"]==policy and mission["profile"]=="high" and mission["scenario"]=="late",
            "Incorrect timing plan, profile or run conditions")
    is_native=group=="qnx-2ms"
    require(mission["producer"]==("qnx-lockstep" if is_native else "host-cpp-lockstep") and
            mission["step_s"]==(.001 if group=="host-1ms" else .002) and
            mission["control_step_s"]==fixed["control_period_s"] and mission["drive_command_delay_s"]==fixed["speed_queue_s"]
            and mission["reveal_gap_m"]==fixed["visibility_m"] and mission["loaded_parameters"]["mass_kg"]==fixed["mass_kg"]
            and mission["loaded_parameters"]["payload_mass_kg"]==fixed["cargo_kg"],"Fixed trial parameters changed")
    for name,h in mission["artifact_sha256"].items():
        require(digest(folder/name)==h,"Recorded artifact differs: "+name)
    rows=telemetry(folder)
    poses=read_gzip(folder/"poses.json.gz")
    wire=read_gzip(folder/"commands.json.gz")
    require(poses["run_id"]==wire["run_id"]==mission["run_id"] and len(rows)==mission["samples"]
            and len(wire["records"])==mission["commands"],"Inconsistent run identity or inventory")
    native_count=native_audit(folder,mission,wire["records"])
    command_audit(rows,wire["records"],mission["control_step_s"],mission["drive_command_delay_s"])
    map_start,map_end=fixed["mapped_route_interval_m"]
    mapped=map_evidence(rows,policy=="zoned",map_start,map_end,fixed["mapped_cap_mps"])
    samples,retained,docked,floor=sample_geometry(folder,mission,rows,poses,fixed)
    contacts,excluded_contacts=scored_contacts(folder,mission,samples[-1]["t"])
    cart_contact=min((d["sim_s"] for d in contacts),default=None)
    observed_motion=next((s["t"] for s in samples if s["cart_y"]>samples[0]["cart_y"]+.001),None)
    require(observed_motion is not None and mission["cart_start_s"] < observed_motion <= mission["cart_start_s"]+.20,
            "Measured rail departure does not follow the scheduled launch")
    cart=active_window(samples,"cart_lane")
    rover=active_window(samples,"rover_lane")
    release=first_time(samples,"release")
    stop=first_time(samples,"genuine_stop")
    resumed=next((s["t"] for s in samples if release is not None and s["t"]>=release and s["speed"]>.05),None)
    breach=first_time(samples,"breached")
    qualified = stop is not None and release is not None and resumed is not None and stop<release<=resumed
    classification=classify(cart_contact is not None,breach is not None,docked and retained,qualified,cart,rover)
    pose_stop=next((b["t"] for a,b in zip(samples,samples[1:]) if a["genuine_stop"] and b["genuine_stop"] and
                    math.hypot(b["x"]-a["x"],b["y"]-a["y"])/(b["t"]-a["t"]) <= fixed["stop_threshold_mps"]),None)
    require(classification!="yielded" or pose_stop is not None,"No independent stopped-pose witness for the yield")
    inside=[s for s in samples if s["inside"]]
    events=dict(detected_s=first_time(samples,"detected"),reply_s=first_time(samples,"reply"),
                applied_brake_s=first_time(samples,"applied"),stopped_s=first_time(samples,"stopped"),
                overlap_stop_s=stop,pose_confirmed_overlap_stop_s=pose_stop,release_s=release,resumed_s=resumed,contact_s=cart_contact,breach_s=breach,
                docked_s=samples[-1]["t"] if docked else None,zone_entry_s=mapped["first_zone_s"] if policy=="zoned" else None,
                restored_request_s=mapped["first_unrestricted_nominal_after_exit_s"] if policy=="zoned" else None)
    require(all((recorded is None and actual is None) or (recorded is not None and actual is not None and near(recorded,actual))
                for k,actual in [("detect",events["detected_s"]),("brake",events["applied_brake_s"]),("stop",events["stopped_s"]),
                                 ("clear",release),("resume",resumed),("overrun",breach),("dock",events["docked_s"])]
                for recorded in [mission["events"][k]]),"Recorded event differs from its reconstructed trigger")
    return dict(folder=folder_name(group,offset,policy),run_id=mission["run_id"],offset_s=offset,
                policy=policy,backend="qnx" if is_native else "host",step_s=mission["step_s"],classification=classification,
                physical_terminal=mission["outcome"],terminal_s=samples[-1]["t"],docked=docked,retained_load=retained,
                min_approach_gap_m=rounded(min((s["front"] for s in inside),default=None)),stop_during_occupancy=stop is not None,
                overlap_samples=len(inside),minimum_runner_clearance_m=floor,native_reply_count=native_count or 0,
                contacts=contacts,contact_events_after_terminal_excluded=excluded_contacts,
                events=events,cart_lane_interval_s=cart,rover_lane_interval_s=rover,
                first_cart_displacement_over_1mm_s=observed_motion,source_revision=mission["source_revision"],
                controller_sha256=mission["controller_sha256"],poses_sha256=mission["artifact_sha256"]["poses.json.gz"],
                mission_sha256=digest(folder/"mission.json"))


def select_pair(runs,offsets):
    ranking=[]
    for left,right in zip(offsets,offsets[1:]):
        changes=boundary=0
        for policy in ("ordinary","zoned"):
            a,b=(runs[folder_name("host-2ms",v,policy)]["classification"] for v in (left,right))
            changes+=a!=b
            boundary+=(a in FAILURES)!=(b in FAILURES)
        ranking.append(dict(offsets_s=[left,right],failure_boundary_count=boundary,class_changes=changes))
    def key(row):
        a,b=row["offsets_s"]
        return row["failure_boundary_count"],row["class_changes"],a!=0 and b!=0,-(b-a),-a
    return dict(selected_offsets_s=max(ranking,key=key)["offsets_s"],adjacent_pairs=ranking)


def classification_probes():
    common=dict(contact=False,breach=False,completed=True,genuine_yield=False)
    probes = [
        (common,[1.,2.],[3.,4.],"passed_after_cart"),
        (common,[3.,4.],[1.,2.],"passed_before_cart"),
        (common,[1.,3.],[2.,4.],"moving_clearance"),
        (common,[None,None],[2.,4.],"unresolved"),
        (dict(common,contact=True,genuine_yield=True),[1.,3.],[2.,4.],"contact"),
        (dict(common,breach=True,genuine_yield=True),[1.,3.],[2.,4.],"reserve_breach"),
        (dict(common,completed=False,genuine_yield=True),[1.,3.],[2.,4.],"incomplete")]
    for options,cart,rover,expected in probes:
        require(classify(**options,cart_window=cart,rover_window=rover)==expected,"Classification probe failed")
    return len(probes)


def generate(runs_root, selection_file, primary_only=False):
    plan=read_json(DATA/"plan.json")
    offsets=plan["offsets_s"]
    require(sorted(set(offsets))==offsets and len(offsets)==7 and 0 in offsets,"Timing grid is incomplete")
    runs={}
    def directory(key):
        return runs_root/Path(key).relative_to("runs")
    def read_group(group,values):
        for offset in values:
            for policy in ("ordinary","zoned"):
                name=folder_name(group,offset,policy)
                runs[name]=audit_run(directory(name),plan,offset,group,policy)
    read_group("host-2ms",offsets)
    selection=select_pair(runs,offsets)
    if primary_only:
        return selection
    chosen=selection["selected_offsets_s"]
    require(selection==read_json(selection_file),"Selected neighbors differ from the predeclared ranking")
    for group in ("host-1ms","qnx-2ms"):
        read_group(group,chosen)
    require(len({r["run_id"] for r in runs.values()})==len(runs),"Two resets shared a run ID")
    repeat=[]
    for offset in chosen:
        for policy in ("ordinary","zoned"):
            values=[runs[folder_name(g,offset,policy)] for g in ("host-2ms","host-1ms","qnx-2ms")]
            repeat.append(dict(offset_s=offset,policy=policy,classifications=[r["classification"] for r in values],
                               all_agree=len({r["classification"] for r in values})==1))
    for backend in ("host","qnx"):
        require(len({r["controller_sha256"] for r in runs.values() if r["backend"]==backend})==1,
                "Controller binary changed within a backend")
    fingerprints=set()
    for name in runs:
        m=read_json(directory(name)/"mission.json")
        fingerprints.add(json.dumps([m["loaded_parameters"],m["source_sha256_lf"]],sort_keys=True))
    require(len(fingerprints)==1, "Per-run physical configuration or implementation changed during the grid")
    for step in (.001,.002):
        hashes={read_json(directory(k)/"mission.json")["artifact_sha256"]["world.sdf"] for k,v in runs.items() if v["step_s"]==step}
        require(len(hashes)==1,"World geometry changed between same-step runs")
    folder=directory(folder_name("qnx-2ms",chosen[0],"ordinary"))
    rows=telemetry(folder)
    rows[0]["cart_y_m"]=str(float(rows[0]["cart_y_m"])+.1)
    try:
        sample_geometry(folder,read_json(folder/"mission.json"),rows,read_gzip(folder/"poses.json.gz"),plan["fixed"])
    except ValueError as error:
        require(str(error)=="Reported range or pose differs from collision transforms","Unexpected mutation failure")
    else:
        raise ValueError("A forged observation was accepted")
    return dict(schema="loadwise-timing-sweep-audit/1",plan_sha256=digest(DATA/"plan.json"),
                offsets_s=offsets,selected_offsets_s=chosen,runs=runs,repeats=repeat,
                classification_probes=classification_probes(),falsified_cart_telemetry_rejected=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    choice=parser.add_mutually_exclusive_group(required=True)
    choice.add_argument("--select",action="store_true",help="Score fourteen primary drives and record selected neighbors")
    choice.add_argument("--check",action="store_true",help="Recompute the complete checked-in report")
    choice.add_argument("--write",action="store_true",help="Write the audit report from the recorded trials")
    parser.add_argument("--runs",type=Path,default=DATA/"runs",help="Directory containing the host and native run groups")
    parser.add_argument("--selection",type=Path,default=DATA/"selection.json",help="Selected primary neighbor record")
    parser.add_argument("--out",type=Path,default=DATA/"report.json",help="Report to check or write")
    args=parser.parse_args()
    report=generate(args.runs,args.selection,args.select)
    filename=args.selection if args.select else args.out
    if args.check:
        require(read_json(filename)==report,"Timing report differs from the raw evidence")
    else:
        filename.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf-8",newline="\n")
    print("Selected offsets:",*report["selected_offsets_s"])
    if not args.select:
        print(f"Checked {len(report['runs'])} independent runs and {report['classification_probes']} classification probes.")

