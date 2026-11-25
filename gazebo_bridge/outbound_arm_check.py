"""Audit free-billet transfer, solver contacts and timestep sensitivity without Gazebo."""
import argparse
import csv
from functools import lru_cache
import hashlib
import json
import math
from pathlib import Path
from xml.etree import ElementTree as ET

from gazebo_bridge.check_packing_passage import same_element
from gazebo_bridge.mixed_floor import write
from gazebo_bridge.mixed_floor_check import bounds,check,contact_stamps,gzjson,solids,source_evidence
from sim import outbound_arm as rig

FOLDER=rig.ROOT/"results/endurance-v2/outbound-arm"
READ=lambda p:json.loads(p.read_bytes())
SHA=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()


@lru_cache(maxsize=4)
def inputs(folder):
    trial=READ(folder/"trial.json");plan=READ(folder/"plan.json")
    for name,digest in trial["files"].items():check(SHA(folder/name)==digest,"Changed acquisition member "+name)
    source_evidence(folder,trial,False)
    doc=ET.parse(folder/"world.sdf").getroot()
    check(same_element(doc,ET.fromstring(rig.make_world(trial["physics_step_s"]))) and SHA(rig.HALL)==plan["hall_sha256"],
          "Bench/world registration changed")
    world=doc.find("world")
    models={m.get("name"):m for m in world.findall("model")}
    check({k for k,v in models.items() if v.findtext("static","false") not in ("true","1")}=={"arm","part"}
          and not world.findall("joint") and not models["part"].findall("joint"),"Billet requires a separate free dynamic body")
    parcel=models["part"].find("link");shape=solids(parcel)
    check(len(shape)==1 and float(parcel.findtext("inertial/mass"))==rig.PART_MASS,"Unexpected specimen shape or mass")
    arm=models["arm"]
    check([(j.get("name"),j.findtext("parent"),j.findtext("child")) for j in arm.findall("joint") if j.get("type")=="fixed"]
          ==[("mount","world","base")],"Only the arm base may be fixed")
    limits={j.get("name"):float(j.findtext("axis/limit/effort")) for j in arm.findall("joint") if j.get("type")!="fixed"}
    motion=gzjson(folder/"poses.json.gz")
    check(motion["run_id"]==trial["run_id"] and motion["link_order"]=={"arm":list(rig.LINKS),"part":["body"]},"Different moving link order")
    with (folder/"trace.csv").open(encoding="utf8",newline="") as f:rows=list(csv.DictReader(f))
    check(len(rows)==2400 and len(motion["frames"])==1200,"Incomplete physical sampling")
    support,packet_count=contact_stamps(folder)
    contacts={}
    for pair,times in support.items():
        check("part::body::solid" in pair,"Unexpected sensor pair")
        contacts[next(k for k in pair if k!="part::body::solid")]=set(times)
    return trial,plan,motion["frames"],rows,shape[0],limits,contacts,packet_count


def run(folder,mutation=None):
    trial,plan,frames,rows,shape,limits,contacts,count=inputs(folder)
    contacts=dict(contacts)
    a="nest_a::seat::solid";b="nest_b::seat::solid";left="arm::finger_l::solid";right="arm::finger_r::solid"
    if mutation=="no-finger":contacts.pop(right,None)
    if mutation=="no-receiver":contacts.pop(b,None)
    if mutation=="false-transport":contacts[a]=set(contacts[a])|{7.12,15.84}
    if mutation=="false-release":rows=[{**r,"release_permit":"1"} if i==3 else r for i,r in enumerate(rows)]
    if mutation=="double-actuation":rows=[{**r,"shoulder_effort":2*limits["shoulder"]} if i==6 else r for i,r in enumerate(rows)]
    # A 100 Hz observation represents (t-.01,t]; both solvers can emit contact on
    # intermediate substeps rather than exactly at the observation boundary.
    sample_windows={other:{math.ceil(round(t*100,6))/100 for t in hits} for other,hits in contacts.items()}
    poses={}
    for i,(r,frame) in enumerate(zip(rows[1::2],frames,strict=True)):
        seq=2*(i+1);t=seq/100
        check(frame["tick"]==seq and abs(frame["time_s"]-t)<1e-7 and set(frame["poses"])=={"arm","part"},"Different pose time")
        arr=frame["poses"]["arm"];p=frame["poses"]["part"][0]
        check(len(arr)==7 and all(len(v)==7 and all(math.isfinite(x) for x in v) and abs(sum(x*x for x in v[3:])-1)<1e-7 for v in [*arr,p]),
              "Invalid measured moving link")
        check(math.dist(arr[0][:3],rig.BASE)<1e-9 and math.dist(p[:3],[float(r[k]) for k in ("work_x_m","work_y_m","work_z_m")])<1e-9,
              "Free object and control observation no longer agree")
        clearance=bounds(shape,p)[2][0]-rig.TOP
        check(abs(clearance-float(r["clearance_m"]))<1e-8,"Lowest physical billet corner disagrees with observation")
        poses[seq]=(p,clearance)
    for seq,r in enumerate(rows,1):
        check(int(r["tick"])==seq and abs(float(r["time_s"])-seq/100)<1e-7 and
              all(abs(float(r[k+"_effort"]))<=v+1e-8 for k,v in limits.items()),"Clock or actuator limit changed")
    grants=[(r["request"],r["origin"],r["destination"],float(r["time_s"])) for r in rows if int(r["travel_permit"]) or int(r["release_permit"])]
    fault=trial["open_fault"]
    result=dict(run_id=trial["run_id"],mode=trial["mode"],step_s=trial["physics_step_s"],part_mass_kg=rig.PART_MASS,
                samples=len(rows),frames=len(poses),contact_packets=count,transition_grants=grants,legs=[])
    if fault:
        check(not grants and all(r["stage"] not in {"transfer","open","done"} for r in rows)
              and any(float(r["requested_grip_m"])>.029 for r in rows) and all(float(r["applied_grip_target_m"])==0 for r in rows),
              "Open clamp must prevent transfer")
        max_motion=max(math.dist(p[:2],rig.NESTS["A"]) for p,_ in poses.values())
        check(max_motion<.002 and len(contacts.get(b,set()))==0 and all(t/100 in sample_windows.get(a,set()) for t in range(2350,2401)),
              "Unsecured specimen moved from A")
        return dict(result,mission="HELD AT A",max_planar_motion_m=max_motion,blocked_attempts=sum(r["request"]=="MOVE" for r in rows))
    check([g[:3] for g in grants]==[("MOVE","A","B"),("OPEN","A","B"),("MOVE","B","A"),("OPEN","B","A")],
          "Travel and release must receive four ordered grants")
    for leg,(origin,destination) in enumerate((("A","B"),("B","A")),1):
        travel=[r for r in rows if int(r["leg"])==leg and r["stage"]=="transfer"]
        retract=[r for r in rows if int(r["leg"])==leg and r["stage"]=="retract"]
        times={float(r["time_s"]) for r in travel}
        observed=[poses[int(r["tick"])] for r in travel if int(r["tick"]) in poses]
        # Require truly simultaneous bilateral contacts within each sample window.
        simultaneous=contacts.get(left,set()) & contacts.get(right,set())
        bilateral=times & {math.ceil(round(t*100,6))/100 for t in simultaneous}
        extraneous=set().union(*(s for k,s in sample_windows.items() if k not in (left,right)))
        gap=min(h for _,h in observed)
        check(len(times)>=200 and len(bilateral)/len(times)>=plan["required_bilateral_fraction"]
              and not extraneous.intersection(times) and gap>=plan["transfer_min_clearance_m"],"Inadequate jaw-only load support")
        start_xyz=observed[0][0][:3];end_xyz=observed[-1][0][:3]
        check(math.dist(start_xyz[:2],rig.NESTS[origin])<.015 and math.dist(end_xyz[:2],rig.NESTS[destination])<.015,
              "The airborne specimen failed to cross the bench")
        seat=a if destination=="A" else b
        window=retract[-round(plan["supported_window_s"]*100):]
        check(len(window)>=16 and all(float(r["time_s"]) in sample_windows.get(seat,set())
              and all(float(r["time_s"]) not in v for k,v in sample_windows.items() if k!=seat)
              and max(abs(float(r[k])) for k in ("grip_l","grip_r"))<.002 for r in window),
              "Nest must independently support the released specimen")
        last=window[-1]
        xy=[float(last[k]) for k in ("work_x_m","work_y_m")]
        check(math.dist(xy,rig.NESTS[destination])<=plan["terminal_error_m"],"Destination registration exceeded")
        result["legs"].append(dict(origin=origin,destination=destination,min_carry_clearance_m=gap,
            bilateral_fraction=len(bilateral)/len(times),carried_planar_m=math.dist(start_xyz[:2],end_xyz[:2]),
            carry_samples=len(times),seated_ungripped_samples=len(window),released_xy_m=xy,
            target_error_m=math.dist(xy,rig.NESTS[destination]),release_s=grants[2*leg-1][3]))
    check(rows[-1]["stage"]=="done","Station failed to finish")
    return dict(result,mission="A TO B TO A")


def report(root):
    cases={name:run(root/name) for name in ("native","native-clamp-open","host-1ms","host-0p5ms")}
    source=cases["native"];fine=cases["host-0p5ms"]
    dg=max(abs(a["min_carry_clearance_m"]-b["min_carry_clearance_m"]) for a,b in zip(source["legs"],fine["legs"]))
    dp=max(math.dist(a["released_xy_m"],b["released_xy_m"]) for a,b in zip(source["legs"],fine["legs"]))
    dt=max(abs(a[3]-b[3]) for a,b in zip(source["transition_grants"],fine["transition_grants"]))
    check(dg<=.004 and dp<=.012 and dt<=.1,"Smaller step changed a registered outcome beyond tolerance")
    return dict(schema="loadwise-outbound-arm-audit/1",status="PASS",run_id=source["run_id"],runs=cases,
           step_comparison=dict(max_carry_height_change_m=dg,max_setdown_xy_change_m=dp,max_transition_time_change_s=dt,
           bounds_m_m_s=[.004,.012,.1]),native_audit_sha256=SHA(root/"native-audit.json"))


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root",type=Path,default=FOLDER)
    group=cli.add_mutually_exclusive_group(required=True)
    group.add_argument("--write",action="store_true");group.add_argument("--check",action="store_true")
    cli.add_argument("--negative",action="store_true")
    args=cli.parse_args()
    result=report(args.root);output=args.root/"report.json"
    if args.negative:
        for fault in ("no-finger","no-receiver","false-transport","false-release","double-actuation"):
            try:run(args.root/"native",fault)
            except ValueError:continue
            raise ValueError("Corrupt evidence accepted: "+fault)
    if args.write:write(output,result)
    elif json.loads(json.dumps(result))!=READ(output):raise ValueError("Recorded physics report is stale")
    print(json.dumps(result["step_comparison"]),result["status"],result["run_id"])
