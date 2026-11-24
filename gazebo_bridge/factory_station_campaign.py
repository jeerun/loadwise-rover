"""Run the shorter factory receiving route through QNX and verify the station in every UDP observation."""
import argparse
import csv
import gzip
import json
import math
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from gazebo_bridge.endurance_campaign import DEFAULT_PLAN, native_target
from gazebo_bridge.endurance_review import trial_record
from gazebo_bridge.native_campaign import ensure, trial, write_json
from runtime.target_proof import sha
from runtime.takeover_qnx import safe_error
from scripts.provenance import source_sha256
from sim.factory_destinations import station

PLAN=ROOT/"results/endurance-v2/near-plan.json"


def station_audit(folder, selected):
    m=json.loads((folder/"mission.json").read_bytes())
    n=json.loads((folder/"native.json").read_bytes())
    ensure(m["route_sha256"]==n["route_sha256"]==selected["route_sha256"] and
           m["route_id"]==n["route_id"]==selected["route_id"],"Run or native receipt identifies the wrong station")
    with (folder/"trace.csv").open(newline="") as stream:
        rows={int(r["tick"]):r for r in csv.DictReader(stream)}
    checked=0
    max_delta=0.
    with gzip.open(folder/"packets.csv.gz","rt",encoding="ascii",newline="") as stream:
        for packet in csv.DictReader(stream):
            fields=packet["datagram_ascii"].split()
            if packet["direction"]!="tx" or fields[1]!="S":
                continue
            ensure(fields[0]=="LW3" and fields[2]==m["run_id"] and fields[-1]==m["model_sha256"],
                   "State session/vehicle mismatch")
            measured=rows[int(fields[4])]
            clearance=selected["end_s_m"]-float(measured["s_m"])
            nominal=min(3.15,math.sqrt(max(0.,2*2.6*(clearance-.15))))
            max_delta=max(max_delta,abs(float(fields[15])-clearance))
            ensure(abs(float(fields[16])-nominal)<1e-8 and int(fields[3])==int(measured["state_seq"]),
                   "Incorrect station proposal or source sequence")
            checked+=1
    ensure(checked and max_delta<=1e-6,"Transmitted state clearance differs from selected station")
    final=m["terminal"]
    within=0<float(final["clearance_m"])<=.25 and float(final["cross_track_m"])<=.25 and float(final["speed_mps"])<=.03
    ensure(within==m["completed"],"Reported docking differs from measured terminal state")
    result=dict(schema="loadwise-factory-station-audit/1",run_id=m["run_id"],route_id=selected["route_id"],
                route_sha256=selected["route_sha256"],model_sha256=m["model_sha256"],checked_state_packets=checked,
                max_clearance_disagreement_m=max_delta,end_s_m=selected["end_s_m"],
                stop_line_midpoint_xy_m=selected["stop_line_midpoint_xy_m"],dock_predicates_met=within,
                source_native_sha256=sha(folder/"native.json"),packet_sha256=sha(folder/"packets.csv.gz"))
    write_json(folder/"station.json",result)
    return result


def summary(args,plan,selected):
    deployment=json.loads(args.deployment.read_bytes())
    records={}
    for profile in plan["placements"]:
        for policy in plan["policies"]:
            key=profile+"-"+policy
            path=args.out/key
            candidate=trial_record(path,deployment,plan)
            candidate["station"]=station_audit(path,selected)
            records[key]=candidate
    ranking={}
    for profile in plan["placements"]:
        admissible=[r for r in records.values() if r["profile"]==profile and r["outcome"]=="docked"
                    and r["integration_status"]=="passed"]
        ranking[profile]=[{"policy":r["policy"],"run_id":r["run_id"],"duration_s":r["duration_s"]}
                          for r in sorted(admissible,key=lambda r:r["duration_s"])]
    write_json(args.out/"review.json",dict(schema="loadwise-factory-station-review/1",model_id="endurance-v2",
               model_sha256=deployment["model_sha256"],route_id=selected["route_id"],route=selected,
               plan_sha256_lf=source_sha256(PLAN),deployment_sha256=sha(args.deployment),records=records,
               ranked_docked_policies=ranking))


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--owner-config",type=Path,required=True)
    ap.add_argument("--deployment",type=Path,required=True)
    ap.add_argument("--proof",type=Path,default=ROOT/"results/native-recheck-20261124/proof02/proof.json")
    ap.add_argument("--out",type=Path,required=True)
    ap.add_argument("--profile",choices=("low_centered","raised_centered","raised_offset"))
    ap.add_argument("--policy",choices=("nominal","conservative","adaptive"))
    ap.add_argument("--summary-only",action="store_true")
    args=ap.parse_args()
    plan=json.loads(DEFAULT_PLAN.read_bytes())
    station_plan=json.loads(PLAN.read_bytes())
    selected=station(station_plan["route"])
    if args.summary_only:
        summary(args,plan,selected)
        return 0
    if args.profile or args.policy:
        ensure(args.profile and args.policy,"Both placement and policy are required for a single trial")
        target,build=native_target(args)
        ensure(build["model_sha256"]==station_plan["model_sha256"],"Station plan uses a different calibration")
        args.out=args.out/(args.profile+"-"+args.policy)
        args.scenario="mission"
        args.capture_poses=True
        try:
            return trial(args,target=target,model_id="endurance-v2",step_s=plan["simulation"]["step_s"],
                         build_proof=build,route=selected)
        finally:
            if (args.out/"mission.json").is_file():
                station_audit(args.out,selected)
    args.out.mkdir(parents=True,exist_ok=False)
    (args.out/".gitattributes").write_bytes(b"* -text\n")
    results=[]
    for policy in ("adaptive","conservative","nominal"):
        for profile in plan["placements"]:
            code=subprocess.run([sys.executable,str(Path(__file__).resolve()),"--owner-config",str(args.owner_config.resolve()),
                                 "--proof",str(args.proof.resolve()),"--deployment",str(args.deployment.resolve()),
                                 "--out",str(args.out.resolve()),"--profile",profile,"--policy",policy],timeout=100).returncode
            results.append(dict(profile=profile,policy=policy,exit=code))
            write_json(args.out/"campaign.json",dict(route=selected["route_id"],trials=results))
            if code and not (args.out/(profile+"-"+policy)/"mission.json").is_file():
                return 1
    summary(args,plan,selected)
    return int(any(r["exit"]!=0 for r in results))


if __name__=="__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        sys.exit(safe_error(exc))
