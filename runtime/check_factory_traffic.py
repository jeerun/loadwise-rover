"""Join the real QNX passing permits to both physical actuator inputs and both measured link poses."""
import argparse
from collections import Counter
import copy
import csv
import gzip
import json
import math
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from gazebo_bridge.native_campaign import ensure, write_json
from runtime.target_proof import sha
from scripts.provenance import source_sha256
from sim.endurance import SPEC, model_sha256

CASES=("rolling-pass","hold-release","swapped-pass","blocked-bay","rolling-fine")
BASE=ROOT/"results/endurance-v2/traffic"
BUILD=ROOT/"results/endurance-v2/traffic-build.json"


def close(a,b):
    return math.isclose(float(a),float(b),rel_tol=1e-10,abs_tol=2e-8)


def check_sample(i,rid,model,meta,packet,row,frame):
    request,reply=packet["request"].split(),packet["reply"].split()
    ensure(packet["seq"]==frame["seq"]==int(row["seq"])==i and
           close(frame["time_s"],row["time_s"]) and close(row["time_s"],(i-1)*meta["sample_period_s"]),
           "Pose/command/simulator tick mismatch")
    ensure(len(request)==15 and len(reply)==15 and request[:4]==["LWTRAFFIC1","S",rid,str(i)]
           and reply[:4]==["LWTRAFFIC1","C",rid,str(i)] and request[4]==reply[-1]==model,
           "State or command has a different vehicle or run")
    ensure(reply[11]==row["reason"] and int(request[11])==int(not meta["blocked_bay"])
           and close(request[12],meta["predicted_pass_clearance_m"]),"Different bay observation or decision")
    ensure(request[9:11]==["1","-1"] and float(packet["host_roundtrip_ms"])>0,"Wrong carriers or return clock")
    for k,label in enumerate("ab"):
        def val(name):
            return float(row[label+"_"+name])
        base=frame["poses_"+label][0]
        ensure(len(frame["poses_"+label])==9 and len(base)==7 and close(val("x_m"),base[0]) and close(val("y_m"),base[1])
               and close(float(request[5+k]),val("x_m")) and close(float(request[7+k]),abs(val("speed_mps"))),
               "State does not originate in the observed carrier")
        lane=reply[4+k]
        hold=reply[6+k]
        ensure(lane in ("main","bay") and hold in ("0","1") and
               row[label+"_state"]==lane+("-yield" if hold=="1" else "-through"),"Different reservation applied")
        permitted=float(reply[9+k])
        target=val("target_mps")
        effort=val("force_n")
        ensure(0<=permitted<=1.05 and close(permitted,val("cap_mps")) and 0<=target<=permitted+1e-12,
               "Actuator target exceeds or replaces native speed permit")
        ensure(-SPEC["brake_force_n"]-1e-10<=effort<=SPEC["drive_force_n"]+1e-10 and
               effort*(target-val("speed_mps"))>=-1e-8,"Invalid signed or unbounded wheel effort")


def check_trial(folder,build,negative=False):
    meta=json.loads((folder/"trial.json").read_bytes())
    native=json.loads((folder/"receipt.json").read_bytes())
    model=build["model_sha256"]
    rid=meta["run_id"]
    ensure(native["status"]=="passed" and native["execution"]=="LIVE QNX" and
           native["run_id"]==rid and native["model_sha256"]==meta["model_sha256"]==model and
           native["guest_identity"]==build["guest_identity"] and native["guest_identity"]["system"]=="QNX" and
           native["guest_binary_sha256"]==build["guest_roundtrip_sha256"]==build["local_elf_sha256"] and
           native["traffic_deployment_sha256"]==sha(BUILD) and native["source_sha256_lf"]==build["traffic_source_sha256_lf"]
           and native["process_exit"]==0 and native["guest_pid"]>1 and
           any(line.lstrip().startswith(str(native["guest_pid"])+" ") for line in native["pidin_threads"]),
           "Native process, kernel identity or copied executable is unverified")
    ensure(native["ready"]=="LWTRAFFIC1 READY "+rid+" endurance-v2 "+model and
           all(sha(folder/name)==value for name,value in meta["files"].items()) and
           sha(folder/"exchange.ndjson.gz")==native["exchange_sha256"],"Archive hash or live native READY mismatch")
    with gzip.open(folder/"exchange.ndjson.gz","rt") as stream:
        packets=[json.loads(line) for line in stream]
    with (folder/"trace.csv").open(newline="") as stream:
        rows=list(csv.DictReader(stream))
    with gzip.open(folder/"poses.json.gz","rt") as stream:
        content=json.load(stream)
    frames=content["frames"]
    ensure(len(packets)==len(rows)==len(frames)==meta["total_samples"]==native["responses"] and
           content["run_id"]==rid and content["model_sha256"]==model and len(content["link_order"])==9,
           "Incomplete joint-state journal")
    for i,(p,r,f) in enumerate(zip(packets,rows,frames),1):
        check_sample(i,rid,model,meta,p,r,f)
    rejected=[]
    if negative:
        for label in ("ungoverned_target","changed_lane","mismatched_state","reused_command","detached_carrier"):
            p,r,f=copy.deepcopy((packets[0],rows[0],frames[0]))
            if label=="ungoverned_target":
                r["a_target_mps"]=2.
            elif label=="changed_lane":
                r["a_state"]="other"
            elif label=="mismatched_state":
                s=p["request"].split();s[5]="-100";p["request"]=" ".join(s)
            elif label=="reused_command":
                s=p["reply"].split();s[3]="2";p["reply"]=" ".join(s)
            else:
                f["poses_b"][0][0]+=.1
            try:
                check_sample(1,rid,model,meta,p,r,f)
            except ValueError:
                rejected.append(label)
            else:
                raise ValueError("Accepted a corrupted traffic witness: "+label)
    return dict(run_id=rid,profile=meta["profile"],mode=meta["mode"],priority=meta["priority"],
                bay_blocked=meta["blocked_bay"],joined_native_commands=len(rows),
                joined_vehicle_actuations=2*len(rows),joined_vehicle_poses=2*len(rows),
                native_reason_counts=dict(Counter(row["reason"] for row in rows)),guest_pid=native["guest_pid"],
                guest_identity=native["guest_identity"],roundtrip_ms=native["host_roundtrip_ms"],
                trial_result=meta["status"],dock_times_s=meta["dock_times_s"],makespan_s=meta["makespan_s"],
                min_measured_clearance_m=meta["min_clearance_m"],encounter_min_mps=meta["encounter_min_mps"],
                coupler=native["coupling"],native_sha256=sha(folder/"receipt.json"),
                physical_trial_sha256=sha(folder/"trial.json"),negative_rejections=rejected)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--folder",type=Path,default=BASE)
    ap.add_argument("--case",choices=CASES)
    ap.add_argument("--negative",action="store_true")
    ap.add_argument("--check",action="store_true",help="Require the rebuilt complete audit to match its recorded JSON")
    args=ap.parse_args()
    build=json.loads(BUILD.read_bytes())
    ensure(build["model_sha256"]==model_sha256() and build["traffic_source_sha256_lf"]==source_sha256(
        ROOT/"runtime/factory_traffic.cpp"),"Current arbiter or physical calibration differs")
    result={k:check_trial(args.folder/k,build,args.negative) for k in ([args.case] if args.case else CASES)}
    for label,r in result.items():
        print(label,r["joined_native_commands"],"native decisions /",r["joined_vehicle_actuations"],"actuator joins")
    if not args.case:
        data=dict(schema="loadwise-factory-native-permit-audit/1",native_elf_sha256=build["guest_roundtrip_sha256"],
                  model_sha256=build["model_sha256"],coupling="Synchronous QNX decision before each 20 ms physical control update",
                  trials=result)
        out=args.folder/"native-audit.json"
        if args.check:
            ensure(json.loads(out.read_bytes())==data,"Saved audit differs from independent reconstruction")
        else:
            write_json(out,data)


if __name__=="__main__":
    main()
