"""Qualify a live factory delivery using Gazebo contacts, independent link poses and actual wheel travel."""
import argparse
import base64
from collections import defaultdict
import gzip
import hashlib
import json
import math
from pathlib import Path
import sys
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from gazebo_bridge.check_scout_hands import require
from gazebo_bridge.check_scout_place import bounds, gap, near_fraction, upper_gap
from gazebo_bridge.crossing_contacts import decode
from scripts.evidence_compare import check_record
from scripts.recorded_source import source_matches
from scripts.provenance import source_sha256
from sim.scout_floor_handling import PLAN, handling_world

BASE = PLAN.parent
ITEM = "specimen::specimen::loose"
SOURCE = "source_table::source::support"
RECEIVER = "receiving_table::receiver::support"
PADS = ("balance_scout::pad_l::", "balance_scout::pad_r::")


def loaded(path):
    return json.loads(path.read_bytes())


def captured_bytes(folder, name):
    path=folder/name
    return path.read_bytes() if path.exists() else gzip.decompress((folder/(name+".gz")).read_bytes())


def check_sources(folder, meta):
    for name,digest in meta["source_sha256_lf"].items():
        current=source_sha256(ROOT/name)
        if current!=digest and name=="gazebo_bridge/scout_handling_live.py":
            current=hashlib.sha256(gzip.decompress((BASE/"scout_handling_2g.py.gz").read_bytes()).replace(b"\r\n",b"\n")).hexdigest()
        require(current==digest or source_matches(ROOT/name,digest),"physical producer changed: "+name)
    for name,digest in meta["artifact_sha256"].items():
        require(hashlib.sha256(captured_bytes(folder,name)).hexdigest()==digest,"changed "+name)


def contact_witness(folder, count):
    packets=json.loads(gzip.decompress((folder/"contact-packets.json.gz").read_bytes()))
    require(len(packets)==count,"solver packet count")
    names=defaultdict(set)
    wall=0
    for raw in packets:
        for event in decode(base64.b64decode(raw,validate=True)):
            if not event["points"]:
                continue
            pair={event[k]["name"] for k in ("collision1","collision2")}
            if ITEM in pair:
                names[round(event["sim_s"],9)].update(pair-{ITEM})
            if any(v.startswith(("north_wall::","south_wall::")) for v in pair) and any(
                    v==ITEM or v.startswith("balance_scout::") for v in pair):
                wall+=1
    return names,wall


def solid_list(scout):
    values=[]
    for link in scout.findall("link"):
        for c in link.findall("collision"):
            xyzrpy=list(map(float,c.findtext("pose","0 0 0 0 0 0").split()))
            require(all(v==0 for v in xyzrpy[3:]),"geometry needs an additional local rotation")
            geom=c.find("geometry")[0]
            if geom.tag=="box":
                shape=(xyzrpy[:3],list(map(float,geom.findtext("size").split())))
            elif geom.tag=="sphere":
                require(xyzrpy[:3]==[0.,0.,0.],"sphere offset")
                shape=float(geom.findtext("radius"))
            else:
                raise ValueError("unsupported moving collision "+geom.tag)
            values.append((link.get("name"),shape))
    return values


def crossing(frames, value, field):
    for i in range(1,len(frames)):
        prev,now=frames[i-1],frames[i]
        a,b=prev["telemetry"][field],now["telemetry"][field]
        if a<value<=b:
            return prev["time_s"]+(value-a)/(b-a)*(now["time_s"]-prev["time_s"])
    return None


def audit(folder):
    meta=loaded(folder/"handling.json")
    receipt=loaded(folder/"receipt.json")
    plan=loaded(PLAN)
    require(meta["session_id"]==receipt["session_id"] and receipt["status"]==meta["status"]=="complete","session identity")
    require(meta["base_plan_sha256_lf"]==source_sha256(PLAN),"registered plan")
    check_sources(folder,meta)
    world=(folder/"world.sdf").read_bytes()
    require(world==handling_world(meta["step_s"]),"canonical integrated world")
    scene=ET.fromstring(world).find("world")
    models={m.get("name"):m for m in scene.findall("model")}
    scout, specimen=models["balance_scout"],models["specimen"]
    require(not specimen.findall("joint") and specimen.findtext("static","false")=="false" and
            float(specimen.findtext("link/inertial/mass"))==.002,"loose specimen mass and constraints")
    require(all(j.findtext("parent")!="world" and j.findtext("child")!="world" for j in scout.findall("joint")),"free two-wheel chassis")
    for arm in ("l","r"):
        for joint,member in (("raise","carriage"),("extend","forearm"),("close","pad")):
            require(scout.findtext(f"joint[@name='{joint}_{arm}']/child")==member+"_"+arm,"missing coupled hand joint")
    a=plan["acceptance"]
    item_dimensions=list(map(float,specimen.findtext("link/collision/geometry/box/size").split()))
    item_shape=((0,0,0),item_dimensions)
    moving=solid_list(scout)+[("specimen",item_shape)]
    data=[json.loads(line) for line in gzip.decompress((folder/"control.ndjson.gz").read_bytes()).splitlines()]
    require(len(data)==meta["high_rate_samples"]==round(plan["horizon_s"]/plan["control_period_s"]),"100 Hz samples")
    display=[json.loads(line) for line in captured_bytes(folder,"frames.ndjson").splitlines()]
    for f in display:
        ref=data[round(f["time_s"]*100)-1]
        require(f["session_id"]==meta["session_id"] and all(f[k]==ref[k] for k in ("poses","links","telemetry","phase")),"live frame mismatch")
    events,wall=contact_witness(folder,meta["contact_packets"])
    bilateral=[t for t,ns in events.items() if all(n.startswith(PADS) for n in ns) and
               all(any(n.startswith(prefix) for n in ns) for prefix in PADS)]
    def subset(lo,hi):
        return [f for f in data if lo-1e-9<=f["time_s"]<=hi+1e-9]
    windows={key:subset(*v) for key,v in plan["windows_s"].items()}
    start,lift,carry,final=(windows[k] for k in ("initial","lift_proof","carry_proof","placed_proof"))
    age=a["contact_event_max_age_s"]
    def nonpad(lo,hi):
        return any(any(not n.startswith(PADS) for n in ns) for t,ns in events.items() if lo-1e-9<=t<=hi+1e-9)
    source_frac=near_fraction([t for t,ns in events.items() if ns=={SOURCE}],start,age)
    receiver_frac=near_fraction([t for t,ns in events.items() if ns=={RECEIVER}],final,age)
    lift_frac=near_fraction(bilateral,lift,age)
    carry_frac=near_fraction(bilateral,carry,age)
    enter,exit=plan["factory"]["gate_stations_x_m"]
    s0,s1=plan["factory"]["required_free_item_x_stations_m"]
    tms=[crossing(data,x,field) for x,field in ((enter,"axle_x_m"),(exit,"axle_x_m"),(s0,"obj_x_m"),(s1,"obj_x_m"))]
    full_cross=all(t is not None for t in tms) and tms[0]<tms[1] and tms[2]<tms[3]
    gate_interval=(min(tms[0],tms[2]),max(tms[1],tms[3])) if full_cross else None
    gf=near_fraction(bilateral,subset(*gate_interval),age) if full_cross else None
    gate_clear=not nonpad(*gate_interval) if full_cross else None
    initial_bottom=sum(f["telemetry"]["obj_low_m"] for f in start)/len(start)
    initial_x=sum(f["telemetry"]["obj_x_m"] for f in start)/len(start)
    clearance=min(f["telemetry"]["obj_low_m"]-f["telemetry"]["source_top_m"] for f in lift)
    rise=min(f["telemetry"]["obj_low_m"] for f in lift)-initial_bottom
    net=min(f["telemetry"]["obj_x_m"]-initial_x for f in final)
    late_speed=max(f["telemetry"]["obj_speed_mps"] for f in final)
    late_axle=max(abs(f["telemetry"]["axle_vx_mps"]) for f in final)
    closest_pad,upper,minimum_wall,shell=math.inf,math.inf,math.inf,math.inf
    footprint=True
    z_gap=0
    key_index={n:i for i,n in enumerate(data[0]["links"])}
    hand_spec=loaded(ROOT/plan["base_plans"][1])["hands"]
    arm_metrics={s:{k:[] for k in ("lift","extension","closure")} for s in ("l","r")}
    max_joint_pose_difference=0.
    limits={"lift":plan["carriage"]["max_force_n"],"extension":hand_spec["reach_limit_n"],"closure":hand_spec["closure_limit_n"]}
    wheel_limit=loaded(ROOT/plan["base_plans"][0])["controller"]["per_wheel_torque_limit_nm"]
    final_points=[]
    fixed={n:data[0]["poses"][key_index[n]] for n in ("source","receiver","north_wall","south_wall")}
    for index,f in enumerate(data):
        r=f["telemetry"];t=f["time_s"];poses=f["poses"]
        require(abs(t-(index+1)*.01)<1e-9 and len(poses)==len(key_index) and f["links"]==data[0]["links"],"ECM tick or link order")
        require(all(all(math.isfinite(v) for v in p) and abs(sum(q*q for q in p[3:])-1)<1e-7 for p in poses),"finite poses")
        for k,origin in fixed.items():
            require(poses[key_index[k]]==origin,"fixture moved")
        item=poses[key_index["specimen"]];body=poses[key_index["body"]];rx=poses[key_index["receiver"]]
        ax=sum(poses[key_index[k]][0] for k in ("left","right"))/2
        require(abs(ax-r["axle_x_m"])<1e-9 and math.dist(item[:3],[r["obj_x_m"],r["obj_y_m"],r["obj_z_m"]])<1e-9,"measured positions")
        item_box=bounds(item,item_shape)
        require(abs(item_box[2][0]-r["obj_low_m"])<1e-8,"specimen lower edge")
        qx,qy,qz,qw=body[3:]
        # Independent body-frame slide travel from Gazebo links. The carriage moves
        # along local Z, its forearm along X, and the two wrists close in opposite Y.
        axes=((1-2*(qy*qy+qz*qz),2*(qx*qy+qw*qz),2*(qx*qz-qw*qy)),
              (2*(qx*qy-qw*qz),1-2*(qx*qx+qz*qz),2*(qy*qz+qw*qx)),
              (2*(qx*qz+qw*qy),2*(qy*qz-qw*qx),1-2*(qx*qx+qy*qy)))
        for key in ("left_torque_nm","right_torque_nm"):
            require(abs(r[key])<=wheel_limit+1e-9,"wheel torque limit")
        for side,sign in (("l",-1),("r",1)):
            car,arm,pad=(poses[key_index[k+"_"+side]] for k in ("carriage","forearm","pad"))
            for channel,p,q,axis,sgn,offset in (("lift",car,body,2,1,hand_spec["arm_origin_m"][2]),
                    ("extension",arm,car,0,1,0.),("closure",pad,arm,1,sign,0.)):
                travel=sgn*sum((p[i]-q[i])*axes[axis][i] for i in range(3))-offset
                arm_metrics[side][channel].append(travel)
                max_joint_pose_difference=max(max_joint_pose_difference,abs(travel-r[f"{channel}_{side}_m"]))
                require(abs(r[f"{channel}_{side}_force_n"])<=limits[channel]+1e-9,"arm force limit")
        pitch=math.degrees(math.asin(max(-1,min(1,2*(qw*qy-qz*qx)))))
        require(abs(pitch-r["pitch_deg"])<1e-6,"pitch from chassis quaternion")
        for link,shape in moving:
            p=poses[key_index[link]]
            box=[(v-shape,v+shape) for v in p[:3]] if isinstance(shape,float) else bounds(p,shape)
            if box[0][0]<=s1 and box[0][1]>=s0:
                minimum_wall=min(minimum_wall,.16-box[1][1],box[1][0]+.16)
            if link=="body":
                shell=min(shell,box[2][0])
            if final[0]["time_s"]<=t<=final[-1]["time_s"] and link in ("pad_l","pad_r"):
                lower=gap(item_box,box)
                closest_pad=min(closest_pad,lower)
                if lower<a["min_withdrawn_pad_separation_m"]:
                    upper=min(upper,upper_gap(p,shape,item,item_shape))
        if final[0]["time_s"]<=t<=final[-1]["time_s"]:
            for j in (0,1):
                footprint &= abs(item[j]-rx[j])<=plan["receiver"]["size_m"][j]/2
            z_gap=max(z_gap,abs(r["obj_low_m"]-r["receiver_top_m"]))
            final_points.append(item[:3])
    late_speed=max(late_speed,max(math.dist(a1,b1)/.01 for a1,b1 in zip(final_points,final_points[1:])))
    drift=max(math.dist(p,final_points[0]) for p in final_points)
    peak=max(abs(f["telemetry"]["pitch_deg"]) for f in data)
    upright=peak<=a["max_abs_scout_pitch_deg"] and shell>=a["min_shell_floor_gap_m"]
    supported=source_frac>=a["min_final_receiver_evidence_fraction"]
    initially_lifted=(supported and rise>=a["min_upward_sample_motion_m"] and clearance>=a["min_lift_clearance_m"] and
                      lift_frac>=a["min_bilateral_evidence_fraction"] and not nonpad(*plan["windows_s"]["lift_proof"]))
    passage=bool(full_cross and gf>=a["min_bilateral_evidence_fraction"] and gate_clear and minimum_wall>=a["min_wall_gap_m"] and wall==0)
    receiver_only=all(ns=={RECEIVER} for t,ns in events.items() if final[0]["time_s"]<=t<=final[-1]["time_s"])
    deposited=bool(net>=a["min_transfer_x_m"] and footprint and receiver_frac>=a["min_final_receiver_evidence_fraction"] and receiver_only
                   and z_gap<=a["max_placed_gap_abs_m"] and upright)
    full=bool(initially_lifted and passage and deposited and carry_frac>=a["min_bilateral_evidence_fraction"] and
              not nonpad(*plan["windows_s"]["carry_proof"]) and closest_pad>=a["min_withdrawn_pad_separation_m"] and
              late_speed<=a["max_placed_center_speed_mps"] and drift<=a["max_placed_drift_m"] and late_axle<=a["max_late_axle_speed_mps"])
    floor_times=[t for t,ns in events.items() if any(n.startswith("ground::") for n in ns)]
    return dict(session_id=meta["session_id"],mode=meta["mode"],step_s=meta["step_s"],control_samples=len(data),display_samples=len(display),
                positive_contact_packets=meta["contact_packets"],initial_source_fraction=source_frac,lift_bilateral_fraction=lift_frac,
                carry_bilateral_fraction=carry_frac,gate_bilateral_fraction=gf,axle_gate_entry_exit_s=tms[:2],item_gate_entry_exit_s=tms[2:],
                gate_exclusively_on_pads=gate_clear,minimum_wall_clearance_m=minimum_wall,robot_item_wall_positive_events=wall,
                minimum_lift_rise_m=rise,minimum_lift_clearance_m=clearance,net_specimen_transfer_m=net,
                first_specimen_floor_contact_s=min(floor_times,default=None),terminal_specimen_world_xyz_m=final_points[-1],
                receiver_only_fraction=receiver_frac,receiver_only_throughout_final=receiver_only,final_center_over_receiver=bool(footprint),
                maximum_final_gap_m=z_gap,peak_specimen_speed_mps=late_speed,final_drift_m=drift,maximum_final_axle_speed_mps=late_axle,
                pad_withdrawal_lower_bound_m=closest_pad,pad_withdrawal_upper_witness_m=upper if math.isfinite(upper) else None,
                actual_slide_pose_ranges_m={s:{k:[min(v),max(v)] for k,v in channels.items()} for s,channels in arm_metrics.items()},
                max_slide_encoder_pose_difference_m=max_joint_pose_difference,
                maximum_abs_body_pitch_deg=peak,min_shell_clearance_m=shell,registered_lift=bool(initially_lifted),
                through_door_while_holding=passage,physical_deposit=deposited,fully_qualified=full)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--write",action="store_true")
    args=cli.parse_args()
    result={"schema":"loadwise-handling-audit/1","base_plan_sha256_lf":source_sha256(PLAN),"runs":{}}
    for mode in ("handling","handling-open"):
        for step in ("2ms","1ms"):
            name=f"{mode}-{step}"
            row=result["runs"][name]=audit(BASE/name)
            print(name,{k:row[k] for k in ("registered_lift","through_door_while_holding","physical_deposit","fully_qualified")},flush=True)
    file=BASE/"audit.json"
    if args.write:
        file.write_bytes((json.dumps(result,indent=2,allow_nan=False)+"\n").encode())
    else:
        check_record(loaded(file),result)

