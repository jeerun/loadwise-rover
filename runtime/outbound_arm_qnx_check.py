"""Join each SCARA permit to its source contacts, free part and physical transition."""
import argparse
import csv
import gzip
import json
import math
from pathlib import Path

from gazebo_bridge.outbound_arm import part_clearance
from gazebo_bridge.mixed_floor_check import near
from runtime.outbound_arm_qnx import LEASE_MS,PROOF,ROOT,SOURCE,check,parsed,read,reference,sha,source_sha256,text_sample,write
from sim import outbound_arm as rig

WORK=ROOT/"results/endurance-v2/outbound-arm"


def evaluate(folder, mutation=None):
    rec=read(folder/"native.json");trial=read(folder/"trial.json")
    rid=trial["run_id"];digest=sha(folder/"world.sdf")
    check(trial["mode"]=="native-lockstep" and trial["phase_owner"]=="QNX" and rec["status"]=="completed" and
          rec["run_id"]==rid and rec["world_sha256"]==digest and rec["build"]["world_sha256"]==digest and
          rec["guest_binary_sha256"]==rec["build"]["elf_sha256"] and rec["build"]["source_sha256_lf"]==source_sha256(SOURCE),
          "Unregistered physical plant or executable")
    check(rec["proof_sha256"]==sha(PROOF) and rec["guest_identity"]==read(PROOF)["guest_identity"] and
          rec["guest_identity"]["release"]=="8.0.0" and rec["guest_identity"]["system"]=="QNX" and
          rec["intake_pid"]!=rec["governor_pid"] and min(rec["intake_pid"],rec["governor_pid"])>1 and
          rec["ready_line"]==f"LWARM1 READY {rid} {digest} {rec['intake_pid']} {rec['governor_pid']}" and rec["process_exit"]==0,
          "Unverified receipt or guest processes")
    check(rec["host_lease_ms"]==LEASE_MS and rec["wire_sha256"]==sha(folder/"wire.jsonl.gz") and
          all(trial["files"][f]==sha(folder/f) for f in ("trace.csv","poses.json.gz","world.sdf","contact-packets.json.gz")),"Recorded bytes changed")
    with (folder/"trace.csv").open(encoding="utf8",newline="") as f:rows=list(csv.DictReader(f))
    packets=[json.loads(v) for v in gzip.decompress((folder/"wire.jsonl.gz").read_bytes()).splitlines()]
    capture=json.loads(gzip.decompress((folder/"poses.json.gz").read_bytes()))
    frames={f["tick"]:f for f in capture["frames"]}
    check(capture["run_id"]==rid and len(packets)==len(rows)==rec["samples"]==trial["control_samples"] and
          len(frames)==trial["pose_frames"] and rec["end_line"]==f"LWARM1 END {rid} {len(rows)}","Truncated native/physical stream")
    plan=read(folder/"plan.json");grants=[];blocked=0;masked=0
    if mutation=="stale-reply":packets[80]["reply"]=packets[79]["reply"]
    elif mutation=="stale-session":packets[80]["request"]=packets[80]["request"].replace(rid,"other-session")
    elif mutation=="missing-support":rows[90]["b_support"]=str(1-int(rows[90]["b_support"]))
    elif mutation=="substituted-case":frames[80]["poses"]["part"][0][0]+=.08
    elif mutation=="unapproved-transition":rows[90]["travel_permit"]=str(1-int(rows[90]["travel_permit"]))
    destination_ready=True
    leg=0;carried=False
    for i,(r,w) in enumerate(zip(rows,packets,strict=True),1):
        t=float(r["time_s"]);a,b=r["origin"],r["destination"];cmd=r["request"]
        c=float(r["clearance_m"]);al=bool(int(r["at_destination"]));active=bool(int(r[b.lower()+"_support"]))
        bilateral=bool(int(r["left_contact"])) and bool(int(r["right_contact"]))
        check(int(r["tick"])==i==w["seq"] and near(t,i*plan["control_period_s"],1e-7),"Physical IPC clock changed")
        for field in ("left","right","a","b"):
            present=(0 <= i*plan["control_period_s"]-float(r[field+"_stamp_s"]) <= plan["contact_max_age_s"])
            # Sensors and CSV use the same simulation clock, with rounding at a boundary.
            delta=t-float(r[field+"_stamp_s"])
            actual=bool(int(r[field+("_contact" if field in ("left","right") else "_support")]))
            check(present==actual or near(delta,plan["contact_max_age_s"],1e-8) or near(delta,0.,1e-8),"Expired contact reused")
        sample=w["request"].split()
        sample_t=float(sample[4])
        check(near(sample_t,t) and w["request"]==text_sample(rid,digest,i,sample_t,cmd,a,b,bilateral,c,al,active,destination_ready,0.),
              "Native observation differs from measured contact/alignment/clearance")
        if i in frames:
            pose=frames[i]["poses"]["part"][0]
            check(near(part_clearance(pose),c) and all(near(pose[j],r[k]) for j,k in enumerate(("work_x_m","work_y_m","work_z_m"))),"Free part disagrees with interlock")
        xy=[float(r[k]) for k in ("work_x_m","work_y_m")]
        check(al==(math.dist(xy,rig.NESTS[b])<=plan["release_xy_tolerance_m"]),"Wrong destination registration")
        d=parsed(rid,i,w["reply"]);expected=reference(cmd,bilateral,c,al,active,destination_ready)["reason"]
        if cmd!="IDLE" and (leg>=2 or (a,b)!=(("A","B") if leg==0 else ("B","A"))):expected="LEG_DIRECTION"
        elif cmd=="MOVE" and carried:expected="PHASE_ORDER"
        elif cmd=="OPEN" and not carried:expected="PHASE_ORDER"
        check(d["reason"]==expected,"Unexpected native interlock transition")
        if d["travel_permit"]:carried=True
        if d["release_permit"]:carried=False;leg+=1
        if (d["travel_permit"] or d["release_permit"]) and w["host_roundtrip_ns"]>LEASE_MS*1e6:
            d.update(reason="HOST_EXPIRED",travel_permit=False,release_permit=False);masked+=1
        check(d==w["applied"] and bool(int(r["travel_permit"]))==d["travel_permit"] and
              bool(int(r["release_permit"]))==d["release_permit"] and r["reason"]==d["reason"],"Decision did not reach host sequencer")
        if d["travel_permit"] or d["release_permit"]:
            check(i<len(rows) and rows[i]["stage"]==("transfer" if cmd=="MOVE" else "open"),"Approved transition not next physical stage")
            grants.append(dict(seq=i,sim_s=sample_t,request=cmd,origin=a,destination=b))
        elif cmd!="IDLE":
            blocked+=1
            check(i==len(rows) or rows[i]["stage"]==r["stage"],"Denied transition changed physical stage")
    wanted=[] if trial["open_fault"] else ["MOVE","OPEN","MOVE","OPEN"]
    check([x["request"] for x in grants]==wanted and grants==rec["transition_grants"] and
          (blocked>0 if trial["open_fault"] else True),"Unexpected production or negative-control result")
    f=rec["wire_fixtures"]
    replies=f["replies"];fixture="arm-wire-fixture"
    check(f["wrong_world_exit"]==6 and len(replies)==len(f["requests"])+2 and
          [r.split()[-1] for r in replies[1:4]+replies[-2:-1]]==["INVALID"]*4,"Missing invalid stream evidence")
    challenge=[parsed(fixture,i,r)["reason"] for i,r in enumerate(replies[4:-2],1)]
    check(challenge==["PHASE_ORDER","BILATERAL_GRIP","LIFT_CLEARANCE","STATION_OCCUPIED","STALE_SAMPLE","TRAVEL_GRANTED",
                      "ALIGNMENT","RECEIVER_SUPPORT","RELEASE_GRANTED","TRAVEL_GRANTED","RELEASE_GRANTED"],"Wrong rejected/accepted fixture sequence")
    return dict(run_id=rid,world_sha256=digest,native_sha256=sha(folder/"native.json"),trial_sha256=sha(folder/"trial.json"),
                guest_elf_sha256=rec["guest_binary_sha256"],control_samples=len(rows),physical_part_pose_joins=len(frames),
                approved_transitions=grants,denied_transition_ticks=blocked,host_expired=masked,open_fault=trial["open_fault"])


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dir",type=Path,default=WORK)
    p.add_argument("--negative",action="store_true")
    fmt=p.add_mutually_exclusive_group();fmt.add_argument("--check",action="store_true");fmt.add_argument("--write",action="store_true")
    args=p.parse_args()
    result=dict(schema="loadwise-scara-permit-audit/1",status="PASS",runs={k:evaluate(args.dir/k) for k in ("native","native-clamp-open")})
    path=args.dir/"native-audit.json"
    if args.write:write(path,result)
    if args.check:check(result==read(path),"Archived native audit mismatch")
    if args.negative:
        for kind in result["runs"]:
            for fault in ("stale-reply","stale-session","missing-support","substituted-case","unapproved-transition"):
                try:evaluate(args.dir/kind,fault)
                except ValueError:continue
                raise ValueError("Accepted corrupted sample: "+fault)
    print(json.dumps(result,indent=2))
