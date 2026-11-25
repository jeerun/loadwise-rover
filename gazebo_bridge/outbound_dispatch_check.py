"""Reconstruct native authority, the second doorway and both measured department arrivals."""
import argparse
import csv
import gzip
import hashlib
import itertools
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET

from gazebo_bridge.check_endurance_traffic import corners,require,separation
from gazebo_bridge.check_packing_passage import box_bounds,check_links,close,native_sample,native_witness,same_element
from gazebo_bridge.mixed_floor_check import solids,bounds
from gazebo_bridge.outbound_dispatch_world import BASE,FOLDER,compose,read,run_plan,sha
from sim.endurance import MODEL_ID,SPEC,model_sha256


def one(root,common,layout,key,mutation=None,failed_folder=None):
    folder=failed_folder or root/key;trial=read(folder/"trial.json");used=read(folder/"plan.json")
    require(trial["schema"]=="loadwise-outbound-trial/1" and trial["destination"]==key
            and trial["model"]==MODEL_ID and trial["model_sha256"]==model_sha256()
            and used==run_plan(common,layout,key) and trial["layout_sha256"]==sha(root/"layout.json")
            and trial["parent_plan_sha256"]==sha(root/"plan.json"),"Unregistered destination or model")
    require(set(trial["files"])=={"world.sdf","native.json","poses.json.gz","trace.csv","wire.json.gz","plan.json"},
            "Missing physical source")
    for name,digest in trial["files"].items():require(sha(folder/name)==digest,"Changed run evidence: "+name)
    for name,digest in trial["sources_sha256_lf"].items():
        raw=gzip.decompress((root/"sources"/(Path(name).stem+"-"+digest[:16]+".gz")).read_bytes())
        require(hashlib.sha256(raw).hexdigest()==digest,"Changed captured producer")
    expected=ET.fromstring(compose(common,layout))
    actual=ET.parse(folder/"world.sdf").getroot()
    require(same_element(actual,expected),"Unmatched facility, payload or initial placement")
    world=actual.find("world");models={m.get("name"):m for m in world.findall("model")}
    dynamic={k for k,m in models.items() if m.findtext("static","false") not in ("true","1")}
    require(dynamic==set(used["spawn_xy_m"]),"Missing distinct dynamic carriers")
    for name in dynamic:
        total=sum(float(l.findtext("inertial/mass")) for l in models[name].findall("link"))
        require(close(total,61.64) and used["payload_per_carrier_kg"]==30,"Different loaded mass")
    portal,yref=layout["portal_xy_m"]
    left,right=box_bounds(models["e_jamb_south"]),box_bounds(models["e_jamb_north"])
    cap=box_bounds(models["e_lintel"])
    require(close(right[1][0]-left[1][1],layout["extension"]["entry_width_m"]) and
            close(cap[2][0],layout["extension"]["envelopes"]["portal_clear_height_m"])
            and left[0][0]<portal<left[0][1],"Closed or displaced second doorway")
    gap=box_bounds(models["e_service_east"])[0][0]-box_bounds(models["e_service_west"])[0][1]
    require(gap>0.,"Service lane sealed")
    fixtures={}
    for name,m in models.items():
        if name in dynamic or name in ("ground","lintel","e_lintel","cable-protector","receiving-deck"):continue
        extent=box_bounds(m);fixtures[name]=list(itertools.product(*extent[:2]))
    models_order={k:[link.get("name") for link in models[k].findall("link")] for k in dynamic}
    require(len(set(tuple(x) for x in models_order.values()))==1,"Mismatched carriers")
    order=models_order["transfer"];car_shapes=[solids(l) for l in models["transfer"].findall("link")]
    data=json.loads(gzip.decompress((folder/"poses.json.gz").read_bytes()));frames=data["frames"]
    run=trial["run_id"]
    require(data["run_id"]==run and data["link_order"]==order and data["model_sha256"]==model_sha256()
            and data["wheel_order"]==["fl","fr","rl","rr"] and all(
                data["vehicles"][k]==dict(profile="low_centered",role="moving" if k=="transfer" else "parked") for k in dynamic),"Invalid pose registration")
    with (folder/"trace.csv").open(newline="",encoding="utf8") as f:rows=list(csv.DictReader(f))
    require(len(rows)==len(frames)>2,"Missing independent observation/actuation samples")
    native,states,commands=native_witness(folder,run)
    gx,gy=layout["nodes"][common["destinations"][key]]
    if mutation=="wrong-destination":gx+=1.
    elif mutation=="changed-effort":frames[len(frames)//2]["wheel_torque_nm"]["transfer"][1]+=.40
    elif mutation=="parked-drive":frames[4]["wheel_torque_nm"]["standby_3"][0]=.1
    elif mutation=="expired":
        r=next(r for r in rows if int(r["source_seq"])>0);r["apply_elapsed_s"]=str(float(r["apply_elapsed_s"])+.2)
    require(close(gx,used["target_x_m"]) and close(gy,yref),"Selected station gate does not match the native target")
    applied=last_cmd=last_ref=settled=0;parked=wheel_gap=lateral=0.;applied_ids=set()
    observed_front=observed_rear=None
    min_fixture=min_jamb=min_head=min_pair=math.inf;earliest_x=None;last_active=None
    first_stop=None;masked=positive_masked=0
    stop_started=None;last_info=None
    for i,(row,frame) in enumerate(zip(rows,frames)):
        t=frame["time_s"];poses=frame["poses"];efforts=frame["wheel_torque_nm"]
        require(int(row["tick"])==frame["tick"]==i+1 and close(t,i*common["control_period_s"])
                and close(t,row["time_s"]) and set(efforts)==set(poses)==dynamic,"Four-carrier clock")
        rects={};gaps={};active=poses["transfer"][0]
        for name,links in poses.items():
            base,tire=check_links(links,order,[])
            rects[name]=corners(base);gaps[name]=max(tire.values());wheel_gap=max(wheel_gap,*(abs(n) for n in tire.values()))
            moment=float(row["force_n"])*SPEC["wheel_radius_m"]/4 if name=="transfer" else 0.
            require(len(efforts[name])==4 and all(close(v,moment) for v in efforts[name]),"Unbound drive effort")
            if name!="transfer":parked=max(parked,math.dist(base[:2],used["spawn_xy_m"][name]))
        for a,b in itertools.combinations(sorted(dynamic),2):min_pair=min(min_pair,separation(rects[a],rects[b]))
        min_fixture=min(min_fixture,*(separation(rects["transfer"],poly) for poly in fixtures.values()))
        require(close(gaps["transfer"],row["max_wheel_gap_m"]) and
                close(max(v for k,v in gaps.items() if k!="transfer"),row["parked_max_wheel_gap_m"]),"Tire elevation disagrees with independent poses")
        shape=rects["transfer"];tail=min(p[0] for p in shape);nose=max(p[0] for p in shape)
        if earliest_x is None:
            earliest_x=active[0];require(nose<portal and math.dist(active[:2],layout["nodes"][common["start_node"]])<.003,"Incorrect department of origin")
        if last_active is not None:
            require(math.dist(last_active[:2],active[:2])<(common["cruise_mps"]+.2)*common["control_period_s"],"Nonphysical discontinuity")
        last_active=active
        if nose>=left[0][0] and tail<=left[0][1]:
            if observed_front is None:observed_front=t
            min_jamb=min(min_jamb,min(p[1] for p in shape)-left[1][1],right[1][0]-max(p[1] for p in shape))
            top=max(bounds(s,p)[2][1] for parts,p in zip(car_shapes,poses["transfer"]) for s in parts)
            min_head=min(min_head,cap[2][0]-top)
        if observed_front is not None and observed_rear is None and tail>left[0][1]:observed_rear=t
        lateral=max(lateral,abs(active[1]-gy))
        valid=native_sample(row,states,commands,run,gx-active[0],accept_host_stop=bool(failed_folder))
        fallback=bool(failed_folder) and row["reason"]=="HOST_REARM"
        require(valid or applied==0 or fallback,"Guest authority expired during the nominal dispatch")
        if fallback:
            if first_stop is None:
                previous=rows[i-1]
                wall_ms=1000*(float(row["apply_elapsed_s"])-float(previous["apply_elapsed_s"]))
                prior_ms=float(previous["lease_remaining_ms"])
                require(applied>0 and wall_ms>prior_ms>0.,"No preceding expired lease")
                first_stop=dict(tick=int(row["tick"]),time_s=t,previous_lease_ms=round(prior_ms,5),
                                control_interval_ms=round(wall_ms,5),physical_speed_mps=round(float(row["speed_mps"]),7))
            masked+=1
            positive_masked+=float(commands[int(row["command_seq"])][0][8])>0
        elif first_stop is not None:
            raise ValueError("Unacknowledged host rearm on the failed run")
        if valid:
            applied+=1;applied_ids.add(int(row["command_seq"]))
            require(int(row["source_seq"])>=last_ref and int(row["command_seq"])>=last_cmd,"Replayed stale authority")
            last_ref,last_cmd=int(row["source_seq"]),int(row["command_seq"])
            if row["reason"]=="DOCK" and stop_started is None:stop_started=t
        at_gate=abs(active[0]-gx)<=common["goal_error_m"] and abs(float(row["speed_mps"]))<=common["goal_speed_mps"]
        settled=settled+1 if at_gate else 0
        last_info=(t,active,float(row["speed_mps"]))
    if failed_folder:
        t,p,speed=last_info
        require(trial["reached_pose_goal"] is False and first_stop is not None and positive_masked>0 and
                abs(speed)<common["goal_speed_mps"] and settled==0 and close(t,common["timeout_s"])
                and gx-p[0]>common["goal_error_m"] and min_fixture>0 and wheel_gap<=common["maximum_tire_gap_m"],
                "Archived failed dispatch is not supported by the physical data")
        return dict(run_id=run,status="FAILED_MISSION",audit_status="VERIFIED",first_host_latch=first_stop,
                    goal_xy_m=[gx,gy],final_xy_m=[round(v,7) for v in p[:2]],duration_s=t,final_speed_mps=round(speed,8),
                    host_masked_samples=masked,positive_native_targets_masked=positive_masked,physical_samples=len(rows),
                    native_applied_samples=applied,source_dir="attempts/"+failed_folder.name,trial_sha256=sha(folder/"trial.json"))
    require(trial["reached_pose_goal"] and settled>=common["required_settled_samples"] and last_info[0]<=common["timeout_s"]
            and observed_front is not None and observed_rear is not None and observed_front<observed_rear and applied>0
            and stop_started is not None and min_head>0 and min_jamb>=common["minimum_fixture_clearance_m"]
            and min_fixture>=common["minimum_fixture_clearance_m"] and min_pair>=common["minimum_pair_clearance_m"]
            and lateral<=common["maximum_aisle_error_m"] and wheel_gap<=common["maximum_tire_gap_m"]
            and parked<=common["maximum_parked_drift_m"],"Dispatch failed registered physical or native criteria")
    t,p,speed=last_info
    return dict(run_id=run,goal_xy_m=[gx,gy],start_xy_m=layout["nodes"][common["start_node"]],final_xy_m=[round(v,7) for v in p[:2]],
                duration_s=t,final_speed_mps=round(speed,8),minimum_fixture_clearance_m=round(min_fixture,7),
                minimum_door_side_clearance_m=round(min_jamb,7),minimum_lintel_clearance_m=round(min_head,7),
                minimum_vehicle_separation_m=round(min_pair,7),minimum_service_lane_width_m=round(gap,7),
                front_at_portal_s=observed_front,rear_clear_s=observed_rear,first_native_dock_s=stop_started,
                physical_samples=len(rows),native_applied_samples=applied,distinct_native_commands=len(applied_ids),
                final_dock_command=int(rows[-1]["command_seq"]),settled_samples=settled,max_parked_drift_m=round(parked,8),
                max_abs_geometric_tire_gap_m=round(wheel_gap,8),max_lateral_aisle_error_m=round(lateral,8),
                host_wall_span_s=round(float(rows[-1]["apply_elapsed_s"])-float(rows[0]["apply_elapsed_s"]),6),
                trial_sha256=sha(folder/"trial.json"),elf_sha256=native["elf_sha256"],guest_identity=native["guest_identity"])


def audit(root,negative=False):
    plan=read(root/"plan.json");layout=read(root/"layout.json")
    names=plan["destinations"]
    require(len(set(names.values()))==len(names)==2 and set(names)=={"outfeed","shipping"},"Unmatched destination pair")
    runs={k:one(root,plan,layout,k) for k in names}
    a,b=runs.values();distance=math.dist(a["final_xy_m"],b["final_xy_m"])
    require(distance>=plan["minimum_measured_destinations_apart_m"] and b["duration_s"]>a["duration_s"]
            and a["run_id"]!=b["run_id"] and a["elf_sha256"]==b["elf_sha256"]
            and sha(root/"shipping/world.sdf")==sha(root/"outfeed/world.sdf"),"Noncomparable dispatch approaches")
    attempts={}
    for folder in sorted((root/"attempts").glob("*")):
        if folder.is_dir():
            dest=read(folder/"trial.json")["destination"]
            attempts[folder.name.replace("-","_")]=one(root,plan,layout,dest,failed_folder=folder)
    if negative:
        for label in ("wrong-destination","changed-effort","parked-drive","expired"):
            try:one(root,plan,layout,"outfeed",mutation=label)
            except ValueError:continue
            raise ValueError("Accepted corrupted record: "+label)
    return dict(schema="loadwise-outbound-dispatch-audit/1",status="PASS",plan_sha256=sha(root/"plan.json"),
                layout_sha256=sha(root/"layout.json"),runs=runs,attempts=attempts,measured_destinations_apart_m=round(distance,7))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--dir",type=Path,default=FOLDER)
    parser.add_argument("--negative",action="store_true")
    op=parser.add_mutually_exclusive_group();op.add_argument("--check",action="store_true");op.add_argument("--write",action="store_true")
    args=parser.parse_args();result=audit(args.dir,args.negative);out=args.dir/"report.json"
    if args.write:out.write_text(json.dumps(result,indent=2)+"\n",encoding="utf8",newline="\n")
    if args.check:require(read(out)==result,"Different dispatch audit")
    print(json.dumps(result,indent=2))
