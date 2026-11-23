"""Verify, compare and publish a pair of recorded takeover missions, offline."""
import argparse
import csv
import gzip
import hashlib
import json
import math
import os
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
PLAN=ROOT/"results/takeover/plan.json"


def read(path):
    return json.loads(path.read_bytes())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def load(folder):
    folder=Path(folder)
    m=read(folder/"mission.json")
    require(m["schema"]=="loadwise-takeover-trial/1" and m["plan_sha256"]==sha(PLAN),"Unknown trial or plan")
    for filename,key in (("world.sdf","world_sha256"),("trace.csv","trace_sha256"),("commands.json.gz","commands_sha256")):
        require(sha(folder/filename)==m[key],"Digest mismatch: "+filename)
    require(sha(folder/"poses.json.gz")==m["poses"]["sha256"],"Pose digest mismatch")
    with (folder/"trace.csv").open(encoding="utf-8",newline="") as f:
        trace=list(csv.DictReader(f))
    with gzip.open(folder/"commands.json.gz","rt",encoding="ascii") as f:
        journal=json.load(f)
    with gzip.open(folder/"poses.json.gz","rt",encoding="utf-8") as f:
        pose=json.load(f)
    records=journal["records"]
    require(journal["run_id"]==m["run_id"]==pose["run_id"] and pose["world_sha256"]==m["world_sha256"],"Session mismatch")
    prescribed=["base", *(part+"_"+corner for corner in ("fl","fr","rl","rr") for part in ("knuckle","wheel"))]
    require(pose["link_order"]==prescribed and pose["pose_components"]==["x","y","z","qx","qy","qz","qw"],"Unexpected link order")
    require(len(records)==2*len(trace)==m["commands"],"Incomplete command trace")
    for i,sample in enumerate(trace):
        expected="adaptive" if m["activation_tick"] is not None and i>=m["activation_tick"] else "nominal"
        pair=records[2*i:2*i+2]
        require(int(sample["tick"])==i and sample["policy"]==expected and
                all(r["tick"]==i and r["request"].split()[:2]==[op,expected]
                    for r,op in zip(pair,("LWROUTE1","LWSTEER1"))),"Wrong policy or missing request")
    frames=pose["frames"]
    stride=round(m["control_step_s"]/m["step_s"])
    require(len(frames)==(len(trace)-1)*stride+1 and all(f["step"]==i and f["tick"]==i//stride and
            len(f["poses"])==9 and abs(f["time_s"]-i*m["step_s"])<1e-12 for i,f in enumerate(frames)),
            "Incomplete physical-step trace")
    return dict(folder=folder,mission=m,trace=trace,records=records,frames=frames)


def diffs(frame_a,frame_b):
    position=rotation=0.
    for a,b in zip(frame_a["poses"],frame_b["poses"]):
        position=max(position,math.dist(a[:3],b[:3]))
        # q and -q represent the same rotation. Unit-length validation is done at capture.
        qa,qb=a[3:],b[3:]
        sign=1 if sum(x*y for x,y in zip(qa,qb))>=0 else -1
        chord=math.sqrt(sum((x-sign*y)**2 for x,y in zip(qa,qb)))
        rotation=max(rotation,4*math.asin(min(1.,chord/2)))
    return position,rotation


def prefix(a,b):
    am,bm=a["mission"],b["mission"]
    k=am["activation_tick"]
    require(k is not None and bm["activation_tick"]>k and am["activation_observed"] and bm["activation_observed"],
            "Expected two applied takeover ticks in increasing order")
    require(am["world_sha256"]==bm["world_sha256"] and am["plan_sha256"]==bm["plan_sha256"] and
            am["producer"]==bm["producer"] and am["source_sha256"]==bm["source_sha256"],"Configuration mismatch")
    stride=round(am["control_step_s"]/am["step_s"])
    stop=k*stride+1
    require(min(len(a["frames"]),len(b["frames"]))>=stop,"Missing pre-takeover physics frames")
    commands_equal=a["records"][:k*2]==b["records"][:k*2]
    compared_fields=("target_mps","drive_limit_mps2","brake_limit_mps2","force_n","curvature_1pm")
    actuators_equal=all(all(x[f]==y[f] for f in compared_fields) for x,y in zip(a["trace"][:k],b["trace"][:k]))
    position=rotation=0.
    first_motion_difference=None
    for i,(x,y) in enumerate(zip(a["frames"],b["frames"])):
        dp,dq=diffs(x,y)
        if i<stop:
            position=max(position,dp)
            rotation=max(rotation,dq)
        elif dp>1e-8 or dq>1e-7:
            first_motion_difference=i
            break
    changes={}
    for field in ("issued_target_mps","target_mps","force_n","curvature_1pm","policy"):
        changes[field]=next((i for i,(x,y) in enumerate(zip(a["trace"],b["trace"])) if x[field]!=y[field]),None)
    return dict(verified=commands_equal and actuators_equal and position<=1e-8 and rotation<=1e-7,
                decision_ticks=k,cpp_requests_and_replies=2*k,commands_exact=commands_equal,
                applied_control_exact=actuators_equal,applied_fields=list(compared_fields),
                physics_frames=stop,links=9,transforms_compared=9*stop,includes_pre_actuation_at_switch=True,
                max_position_error_m=position,max_quaternion_angle_rad=rotation,position_tolerance_m=1e-8,
                rotation_tolerance_rad=1e-7,first_difference_control_ticks=changes,
                first_measured_postbranch_difference_step=first_motion_difference)


def compare_prefix(earlier,later):
    return prefix(load(earlier),load(later))


def native_audit(trial):
    folder=trial["folder"]
    m=trial["mission"]
    receipt=read(folder/"native-session/native.json")
    proof_file=ROOT/"results/qnx_native/trial04/proof.json"
    proof=read(proof_file)
    require(receipt["status"]=="passed" and receipt["run_id"]==m["run_id"] and
            receipt["guest_identity"]==proof["guest_identity"] and receipt["proof_sha256"]==sha(proof_file) and
            receipt["route_governor_sha256"]==proof["guest_roundtrip_sha256"]["route_governor"]==
            proof["local_bundle_sha256"]["route_governor"] and receipt["ssh_remote_exit"]==0,
            "Native receipt does not match guest deployment")
    for name in ("mission.json","commands.json.gz","world.sdf","trace.csv","poses.json.gz"):
        require(receipt["physical_artifact_sha256"][name]==sha(folder/name),"Native physical artifact mismatch: "+name)
    journal=folder/"native-session/interactions.jsonl.gz"
    require(sha(journal)==receipt["interactions_sha256"],"Native response journal hash mismatch")
    with gzip.open(journal,"rt",encoding="ascii") as f:
        rows=[json.loads(line) for line in f]
    require(len(rows)==len(trial["records"])==receipt["response_count"] and all(
            (n["request"],n["reply"])==(r["request"],r["reply"]) for n,r in zip(rows,trial["records"])),
            "Native decision journal differs from actual physics inputs")
    return dict(receipt_sha256=sha(folder/"native-session/native.json"),proof_sha256=receipt["proof_sha256"],
                controller_sha256=receipt["route_governor_sha256"],joined_decisions=len(rows))


def describe(trial,relative_to):
    m=trial["mission"]
    facts={k:m[k] for k in ("run_id","profile","producer","activation_tick","activation_s","outcome","terminal_s",
                            "world_sha256","trace_sha256","commands_sha256","min_margin_m","max_tilt_deg","max_wheel_gap_m")}
    facts.update(directory=Path(os.path.relpath(trial["folder"],relative_to)).as_posix(),
                 mission_sha256=sha(trial["folder"]/"mission.json"),poses_sha256=m["poses"]["sha256"])
    if m["producer"]=="qnx-lockstep":
        facts["native"]=native_audit(trial)
    return facts


def make_pair(earlier,later,earlier_again,later_again,out,search,middle=None,middle_again=None):
    args=[earlier,later,earlier_again,later_again]
    trials=[load(p) for p in args]
    e,l,er,lr=trials
    checks=[prefix(a,b) for a,b in ((e,l),(er,lr),(e,lr),(er,l))]
    expected=read(search)["selection"]
    descriptors=[describe(t,out.parent) for t in trials]
    for a,b,outcome,tick in ((e,er,"docked",expected["earlier_tick"]),(l,lr,"rollover",expected["later_tick"])):
        require(a["mission"]["outcome"]==b["mission"]["outcome"]==outcome and
                a["mission"]["activation_tick"]==b["mission"]["activation_tick"]==tick,"Chosen outcome failed in repeat")
    require(all(c["verified"] for c in checks),"Common prefix failed")
    require(len({r["run_id"] for r in descriptors})==4,"Repeats must be separate runs")
    if e["mission"]["producer"]=="qnx-lockstep":
        require(len({r["native"]["controller_sha256"] for r in descriptors})==1,"Native binary changed")
    else:
        require(len({t["mission"]["host_controller_sha256"] for t in trials})==1,"Host binary changed")
    repeats=[]
    for a,b in ((e,er),(l,lr)):
        poses_equal=(a["frames"]==b["frames"])
        repeats.append(dict(activation_tick=a["mission"]["activation_tick"], commands_exact=a["records"]==b["records"],
                            trace_rows_exact=a["trace"]==b["trace"],full_pose_frames_exact=poses_equal,
                            terminal_times_s=[a["mission"]["terminal_s"],b["mission"]["terminal_s"]]))
    result=dict(schema="loadwise-takeover-pair/1",verified=True,profile=e["mission"]["profile"],producer=e["mission"]["producer"],
                physics_step_s=e["mission"]["step_s"],control_step_s=e["mission"]["control_step_s"],delay_s=e["mission"]["delay_s"],
                plan_sha256=sha(PLAN),search_sha256=sha(search),earlier=descriptors[0],later=descriptors[1],
                repeats=descriptors[2:],common_prefix=checks[0],repeated_prefix_checks=checks[1:],repeatability=repeats)
    if middle is not None or middle_again is not None:
        require(middle is not None and middle_again is not None,"Both intermediate replicates are required")
        mid,mr=load(middle),load(middle_again)
        first,second=describe(mid,out.parent),describe(mr,out.parent)
        require(first["activation_tick"]==second["activation_tick"] and first["outcome"]==second["outcome"] and
                first["run_id"]!=second["run_id"] and all(x["run_id"] not in {first["run_id"],second["run_id"]} for x in descriptors),
                "Intermediate repeats must be independent and preserve the observed outcome")
        comparisons=[prefix(a,b) for a,b in ((e,mid),(mid,l),(er,mr),(mr,lr))]
        require(all(c["verified"] for c in comparisons),"Intermediate branch prefix failed")
        result["intervening"]=[first,second]
        result["intervening_prefix_checks"]=comparisons
        result["intervening_repeatability"]=dict(commands_exact=mid["records"]==mr["records"],
            trace_rows_exact=mid["trace"]==mr["trace"],full_pose_frames_exact=mid["frames"]==mr["frames"])
    return result


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    for arg in ("earlier","later","earlier-again","later-again","out","search"):
        ap.add_argument("--"+arg,type=Path,required=True)
    ap.add_argument("--middle",type=Path)
    ap.add_argument("--middle-again",type=Path)
    args=ap.parse_args()
    if args.out.exists():
        ap.error("Choose a new pair report path")
    result=make_pair(args.earlier,args.later,args.earlier_again,args.later_again,args.out,args.search,args.middle,args.middle_again)
    args.out.write_bytes((json.dumps(result,indent=2,allow_nan=False)+"\n").encode())
    print(result["producer"],result["common_prefix"])
