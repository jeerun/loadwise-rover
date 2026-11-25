"""Reconcile two department handoffs with free-body poses and raw Gazebo contact packets."""
import argparse
import base64
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET

from gazebo_bridge.crossing_contacts import decode
from sim.endurance import SPEC,model_sha256
from sim.factory_destinations import station

ROOT=Path(__file__).resolve().parents[1]


def read(p):
    return json.loads(p.read_bytes())


def zipped(p):
    return json.loads(gzip.decompress(p.read_bytes()))


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def check(ok,why):
    if not ok:raise ValueError(why)


def bottom(pose,dims):
    x,y,z,w=pose[3:]
    row=(2*(x*z-w*y),2*(y*z+w*x),1-2*(x*x+y*y))
    return pose[2]-sum(abs(a)*b/2 for a,b in zip(row,dims))


def inspect(folder):
    trial=read(folder/"trial.json");case=trial["case"];stage=trial["source_dock"]
    route="cell-b" if case in ("conveyor","occupied") else "cell-a"
    spec=station(route);origin=ROOT/stage["directory"]
    session=read(folder/"receipt.json")
    check(stage["route_sha256"]==spec["route_sha256"] and route in trial["run_id"] and stage["route_id"]==route,
          "Wrong physical department")
    check(session["run_id"]==trial["run_id"] and session["status"]=="passed" and
          trial["model_sha256"]==model_sha256(),"Unattested stage identity")
    for base,hashes in ((origin,stage["files"]),(folder,trial["files"])):
        for name,val in hashes.items():
            check(sha(base/name)==val,"Evidence changed: "+name)
    src=read(origin/"mission.json")
    check(src["run_id"]==stage["run_id"] and src["terminal"]["command_seq"]==stage["command_seq"] and src["completed"],
          "Wrong native arrival or terminal command")
    scene=ET.parse(folder/"world.sdf").find("world")
    rover=scene.find("model[@name='rover']");case_model=scene.find("model[@name='free_case']")
    registered=[spec["stop_line_midpoint_xy_m"][0],spec["stop_line_midpoint_xy_m"][1]-.15]
    fix=list(map(float,scene.findtext("model[@name='receiver']/pose").split()))
    check(math.dist(fix[:2],registered)<1e-9 and stage["registered_dock_xy_m"]==registered,"Receiver registration mismatch")
    check(case_model.find("joint") is None and case_model.findtext("static","false")=="false" and
          len(case_model.findall("link"))==1 and rover.find(".//collision[@name='cargo']") is None,
          "Carton must be single, free and counted once")
    calc_mass=sum(float(n.text) for n in rover.findall("link/inertial/mass"))
    check(abs(calc_mass-31.64)<1e-7 and abs(trial["instantiated"]["carrier_kg"]-calc_mass)<1e-7 and
          float(case_model.findtext("link/inertial/mass"))==trial["instantiated"]["free_case_kg"]==30.,"Mass duplicated")
    poses=zipped(folder/"poses.json.gz")
    check(poses["run_id"]==trial["run_id"] and poses["source_run"]==src["run_id"] and
          poses["link_order"][-3:]==["case","pusher","shelf"],"Pose identity mismatch")
    with (folder/"trace.csv").open(encoding="utf8",newline="") as f:
        trace=list(csv.DictReader(f))
    check(len(trace)==len(poses["frames"])==session["samples"],"Missing kinematic samples")
    journal=zipped(folder/"contacts.json.gz"); packets=zipped(folder/"contact-packets.json.gz")
    check(len(packets)==journal["message_count"] and sha(folder/"contact-packets.json.gz")==journal["packets_sha256"],"Missing contacts")
    events=[event for packet in packets for event in decode(base64.b64decode(packet,validate=True))]
    check(events==journal["contacts"],"Independent protobuf decode mismatch")
    touches={"tray":[],"rack":[],"pad":[]}
    for e in events:
        keys={journal["entities"].get(str(e[k]["id"]),e[k]["name"]) for k in ("collision1","collision2")}
        if "free_case::parcel::case" in keys and e["points"]>0:
            for pair,label in (("rover::base::tray","tray"),("receiver::shelf::support","rack"),
                               ("station_drive::pad::pusher","pad")):
                if pair in keys:touches[label].append(e["sim_s"])
    rack_times=set(touches["rack"]); last=trace[-1]; flags=[];belt=[]
    for i,(r,frame) in enumerate(zip(trace,poses["frames"])):
        check(frame["seq"]==int(r["seq"])==i+1 and len(frame["poses"])==12 and 
              abs(frame["time_s"]-float(r["time_s"]))<1e-8,"Physical sequence gap")
        pallet,pusher,shelf=frame["poses"][-3:]
        check(all(abs(sum(n*n for n in p[3:])-1)<1e-6 for p in frame["poses"]),"Unnormalized physical quaternion")
        check(max(abs(pallet[i]-float(r["case_"+s+"_m"])) for i,s in enumerate("xyz"))<1e-8,"Free carton pose mismatch")
        if r["receiver_contact"]=="True":
            stamp=float(r["solver_support_time_s"])
            check(stamp in rack_times and -.000001<=float(r["solver_time_s"])-stamp<=.055001 and
                  abs(bottom(pallet,SPEC["payload"]["dimensions_m"])-(shelf[2]+.025))<.008,"Unsupported receiving-contact signal")
        if r["belt_permit"]=="True":
            check(r["receiver_contact"]=="True" and r["phase"]=="CONVEY" and float(r["pusher_q_m"])<.06,
                  "Belt enabled outside supported outfeed")
            belt.append(r)
        if r["permit"]=="True":flags.append(r)
        check(abs(float(r["force_n"]))<=180.000001 and
              abs(float(r["belt_force_n"]))<=.22*30*SPEC["gravity_mps2"]+.000001,"Actuator limit exceeded")
    good=case not in ("misaligned","occupied")
    start=poses["frames"][0]["poses"]
    end=poses["frames"][-1]["poses"]
    lateral=start[-3][0]-end[-3][0]
    retreat=start[0][1]-end[0][1]
    check(abs(lateral-float(last["progress_m"]))<1e-7 and abs(retreat-float(last["retreat_m"]))<1e-7,"Net travel differs")
    drive=0.
    if good:
        check(bool(touches["tray"] and touches["pad"] and touches["rack"] and flags) and
              max(touches["rack"])>=float(last["solver_time_s"])-.20 and max(touches["pad"])<float(last["solver_time_s"])-1 and
              last["phase"]=="COMPLETE" and last["retained"]=="True" and
              float(last["case_speed_mps"])<.035 and retreat>.65,"No supported retained transfer")
        if case=="conveyor":
            check(bool(belt),"Conveyor not driven")
            drive=lateral-float(belt[0]["progress_m"])
            check(drive>.30 and 1.10<lateral<1.22 and float(last["belt_mps"])==0,"Missing controlled outfeed")
        else:
            check(.675<lateral<.78 and not belt,"Shelf landing differs")
    else:
        check(bool(touches["tray"]) and not flags and not belt and abs(lateral)<.02 and not touches["rack"],
              "Unsafe transfer during refusal")
    return dict(case=case,route_id=route,mode=trial["control"],run_id=trial["run_id"],source_run=src["run_id"],
                source_terminal_command=stage["command_seq"],status="PASS",transferred=good,
                frame_count=len(trace),shelf_top_m=trial["shelf_top_m"],case_displacement_m=lateral,
                belt_only_transport_m=drive,retreat_m=retreat,ending_reason=last["reason"],case_final_speed_mps=float(last["case_speed_mps"]),
                solver_contact_counts={k:len(v) for k,v in touches.items()},
                raw_packets_sha256=sha(folder/"contact-packets.json.gz"),trial_sha256=sha(folder/"trial.json"))


def review(folder):
    plan=read(folder/"plan.json")
    return dict(schema="loadwise-factory-shelf-review/1",plan_sha256=sha(folder/"plan.json"),model_sha256=model_sha256(),
                records={key:inspect(folder/key) for key in plan["trials"]})


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dir",type=Path,default=ROOT/"results/endurance-v2/shelf")
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument("--write",action="store_true")
    mode.add_argument("--case",choices=("low","raised","conveyor","misaligned","occupied"),
                      help="Inspect one recorded trial under --dir")
    args=parser.parse_args()
    if args.case:
        result=inspect(args.dir/args.case)
        check(result["case"]==args.case,"Trial directory contains a different case")
        print(json.dumps(result))
        raise SystemExit(0)
    data=review(args.dir);path=args.dir/"review.json"
    if args.write:path.write_text(json.dumps(data,allow_nan=False,indent=2)+"\n",encoding="utf8",newline="\n")
    else:check(read(path)==data,"Published physical handoff audit differs")
    print(json.dumps(data))
