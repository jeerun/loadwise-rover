"""Exercise the actual guest watchdog and join authorized station actions to physical measurements."""
import argparse
import csv
import gzip
import json
import math
from pathlib import Path
import secrets
import subprocess
import time

from runtime.battery_interlock import (ACTIONS,BITS,PROOF,ROOT,SOURCE,Reference,Session,check,encode,parse,
                                       path_to_guest,read,sha,source_sha256,world_hash,write)

WORK=ROOT/"results/endurance-v2/battery-exchange"


def test_vectors(run,digest):
    base=dict.fromkeys(BITS,False);base.update(docked=True,stationary=True,latched=True,id_ok=True)
    stream=[];expected=[]
    def add(action,reason,**overrides):
        row={**base,**overrides}
        seq=len(expected)+1
        stream.append(encode(run,digest,seq,seq*.01,row));expected.append((action,reason))
    add("ISOLATE","READY");add("HOLD","STALE_OBSERVATION",age_ms=125)
    add("HOLD","VEHICLE_MOVING",stationary=False);add("HOLD","DOCK_OPEN",docked=False)
    base["isolated"]=True;add("UNLOCK","READY")
    base["latched"]=False;add("EXTRACT","READY");add("HOLD","LATCH_CLOSED",latched=True)
    base["old_out"]=True;add("INDEX","READY");base["indexed"]=True;add("INSERT","READY")
    base["seated"]=True;add("HOLD","PACK_ID",id_ok=False);add("LATCH","READY")
    base["latched"]=True;add("ENERGIZE","READY");add("HOLD","LOCK_UNCONFIRMED",latched=False)
    base["isolated"]=False;add("HOLD","SUPPLY_FEEDBACK");base["power_ready"]=True;add("DEPART","READY")
    invalid=[stream[0].replace(run,"prior-session"),stream[0].replace(digest,"0"*64),
             stream[0].replace(" 1 "," 3 ",1),stream[0].replace(" 0.01 "," nan ",1)]
    return invalid+stream+[stream[-1]],expected


def record_fixture(owner,out):
    check(not out.exists(),"Choose a new battery fixture receipt")
    digest=world_hash();target,remote,info=path_to_guest(owner,digest)
    run="battery-check-"+secrets.token_hex(6)
    stream,_=test_vectors(run,digest)
    proc=subprocess.run(target.ssh("exec "+remote+" "+run+" "+digest),input=("\n".join(stream)+"\n").encode("ascii"),
                        capture_output=True,timeout=8,check=True)
    lines=proc.stdout.decode("ascii").splitlines()
    wrong=subprocess.run(target.ssh("exec "+remote+" "+run+" "+"0"*64),capture_output=True,timeout=8)
    watchdog=run+"-watch"
    with subprocess.Popen(target.ssh("exec "+remote+" "+watchdog+" "+digest),stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL) as child:
        try:
            io=Session(child,None);ready=io.receive()
            sample=dict.fromkeys(BITS,False);sample.update(docked=True,stationary=True,latched=True,id_ok=True)
            watch_requests=[encode(watchdog,digest,i,i*.01,sample) for i in (1,2,3)]
            r1,_=io.send(watch_requests[0])
            start=time.monotonic_ns()
            time.sleep(.65)
            waited=time.monotonic_ns()-start
            r2,_=io.send(watch_requests[1]);r3,_=io.send(watch_requests[2])
            child.stdin.close();end=io.receive()
            check(child.wait(timeout=6)==0,"Guest watchdog process exit")
        finally:
            if child.poll() is None:child.terminate();child.wait(timeout=5)
    result=dict(schema="loadwise-battery-guest-fixtures/1",run_id=run,world_sha256=digest,requests=stream,replies=lines,
                wrong_digest_exit=wrong.returncode,wrong_digest_stdout_bytes=len(wrong.stdout),
                watchdog=dict(run_id=watchdog,ready=ready,requests=watch_requests,replies=[r1,r2,r3],
                              end=end,host_pause_monotonic_ns=waited,requested_pause_s=.65),**info)
    audit_fixture(result)
    write(out,result)
    return result


def audit_fixture(r):
    digest=world_hash();rid=r["run_id"]
    stream,expected=test_vectors(rid,digest)
    check(r["world_sha256"]==digest and r["proof_sha256"]==sha(PROOF) and r["guest_identity"]==read(PROOF)["guest_identity"] and
          r["build"]["source_sha256_lf"]==source_sha256(SOURCE) and r["guest_elf_sha256"]==r["build"]["elf_sha256"] and
          r["wrong_digest_exit"]==6 and r["wrong_digest_stdout_bytes"]==0,"Different target, ELF, world or source")
    lines=r["replies"];pre=4
    check(r["requests"]==stream and len(lines)==len(stream)+2 and
          all(v.startswith(f"LWBAT1 DENY {rid} ") and v.endswith(" INVALID") for v in lines[1:pre+1]+lines[-2:-1]),"Malformed fixture accepted")
    for seq,(a,b) in enumerate(expected,1):
        reply=parse(rid,seq,lines[pre+seq]);check((reply["action"],reply["reason"])==(a,b),"Wrong fixture decision")
    w=r["watchdog"];run=w["run_id"]
    results=[parse(run,i,line) for i,line in enumerate(w["replies"],1)]
    obs=dict.fromkeys(BITS,False);obs.update(docked=True,stationary=True,latched=True,id_ok=True)
    check(w["requests"]==[encode(run,digest,i,i*.01,obs) for i in (1,2,3)] and
          w["host_pause_monotonic_ns"]>=650_000_000 and w["requested_pause_s"]==.65 and
          results[0]["action"]=="ISOLATE" and all(q["action"]=="HOLD" and q["reason"]=="GUEST_TIMEOUT" for q in results[1:])
          and results[1]["guest_pulses"]-results[0]["guest_pulses"]>=10 and w["end"].startswith(f"LWBAT1 END {run} 3 "),
          "Independent periodic guest watchdog not observed or failed to latch")
    return dict(native_semantic_cases=len(expected),invalid_wire_cases=pre+1,wrong_world_exit=r["wrong_digest_exit"],
                paused_host_ms=round(w["host_pause_monotonic_ns"]/1e6,4),
                guest_pulses_during_pause=results[1]["guest_pulses"]-results[0]["guest_pulses"],
                resumed_reason=results[1]["reason"],subsequent_reason=results[2]["reason"])


def verify_motion(folder, mutation=None):
    from gazebo_bridge.battery_exchange import AXES,MOVES,PERIOD
    from gazebo_bridge.mixed_floor_check import near,source_evidence
    from sim import battery_exchange as rig
    rec=read(folder/"native.json");trial=read(folder/"trial.json");p=read(folder/"plan.json")
    digest=sha(folder/"world.sdf");rid=trial["run_id"];n=trial["physical_samples"]
    source_evidence(folder,trial,False)
    check(trial["mode"]=="native-lockstep" and trial["controller"]=="QNX 8.0" and rec["status"]=="complete" and
          rec["run_id"]==rid and rec["world_sha256"]==rec["build"]["world_sha256"]==digest==world_hash()
          and rec["guest_elf_sha256"]==rec["build"]["elf_sha256"] and rec["build"]["source_sha256_lf"]==source_sha256(SOURCE),
          "Battery model, guest ELF or session mismatch")
    check(rec["proof_sha256"]==sha(PROOF) and rec["guest_identity"]==read(PROOF)["guest_identity"] and
          rec["guest_identity"]["release"]=="8.0.0" and rec["guest_identity"]["system"]=="QNX" and
          rec["intake_pid"]!=rec["governor_pid"] and min(rec["intake_pid"],rec["governor_pid"])>1 and
          rec["pulse_interval_ms"]==50 and rec["watchdog_ms"]==500 and rec["host_lease_ms"]==100 and rec["exit_code"]==0 and
          rec["ready"]==f"LWBAT1 READY {rid} {digest} {rec['intake_pid']} {rec['governor_pid']}" and
          rec["end"]==f"LWBAT1 END {rid} {n} {rec['guest_pulses']}","Unverified battery decision owners or clocks")
    check(rec["wire_sha256"]==sha(folder/"wire.jsonl.gz") and
          all(sha(folder/f)==v for f,v in trial["files"].items()),"Battery journal changed")
    with (folder/"trace.csv").open(encoding="utf8",newline="") as f:rows=list(csv.DictReader(f))
    wire=[json.loads(l) for l in gzip.decompress((folder/"wire.jsonl.gz").read_bytes()).splitlines()]
    poses=json.loads(gzip.decompress((folder/"poses.json.gz").read_bytes()))
    frames={f["tick"]:f for f in poses["frames"]}
    check(len(wire)==len(rows)==n==rec["samples"] and len(frames)==trial["pose_frames"] and poses["run_id"]==rid,"Truncated battery stream")
    if mutation=="stale-reply":wire[90]["reply"]=wire[89]["reply"]
    elif mutation=="stale-session":wire[80]["request"]=wire[80]["request"].replace(rid,"other")
    elif mutation=="missing-id":rows[390]["id_ok"]=str(1-int(rows[390]["id_ok"]))
    elif mutation=="changed-target":rows[80]["withdraw_target"]="3.0"
    elif mutation=="displaced-pack":frames[80]["poses"]["station"][3][1]+=.1
    ref=Reference();last=None;targets=dict.fromkeys(AXES,0.);latch=True
    pulses=masked=denied=0;timeline=[]
    for i,(r,w) in enumerate(zip(rows,wire,strict=True),1):
        t=float(r["time_s"]); fields=w["request"].split();native_t=float(fields[4])
        check(near(t,i*PERIOD) and near(native_t,t) and int(r["tick"])==i==w["seq"],"Stale battery control tick")
        obs={b:bool(int(r[b])) for b in BITS};obs["age_ms"]=float(r["age_ms"])
        check(w["request"]==encode(rid,digest,i,native_t,obs),"Wrong physical sensor observation")
        check(obs["stationary"] and obs["docked"] and obs["id_ok"]==
              (p["pack_id"]["replacement"]==p["pack_id"]["registered_replacement"]),"Identity or stationary interlock mismatch")
        q={k:float(r[k]) for k in AXES};dq={k:float(r[k+"_mps"]) for k in AXES}
        if q["unlock"]>=p["min_unlock_m"]:latch=False
        elif q["unlock"]<=p["max_closed_m"]:latch=True
        check(obs["latched"]==latch and obs["old_out"]==(q["withdraw"]>=p["stowed_m"] and abs(dq["withdraw"])<.023)
              and obs["indexed"]==(q["index_axis"]>=p["indexed_m"] and abs(dq["index_axis"])<.023),
              "Position switches disagree with physical axes")
        stamp=float(r["seat_contact_s"]);tol=p["seating_xy_tolerance_m"]
        replacement=[float(r["replacement_"+k+"_m"]) for k in ("x","y","z")]
        ok=all(abs(x-y)<=tol for x,y in zip(replacement[:2],rig.BASE[:2])) and abs(dq["insert"])<.025
        check(obs["seated"]==(ok and 0<=native_t-stamp<=p["contact_age_limit_s"]),"Pack seat mismatch")
        if i in frames:
            order=poses["link_order"]["station"];current=frames[i]["poses"]["station"]
            for key in ("outgoing","replacement"):
                check(all(near(x,float(r[f"{key}_{v}_m"])) for x,v in zip(current[order.index(key)][:3],"xyz")),"Wrong measured pack")
        decision=parse(rid,i,w["reply"]);now=decision["guest_pulses"]
        check(now>=pulses,"Regressing periodic pulse")
        pulses=now
        expected=ref.decide(i,native_t,obs)
        check((decision["action"],decision["reason"])==(expected["action"],expected["reason"]),
              "Guest sequencer disagrees with physical prerequisites")
        if decision["action"]!="HOLD" and w["host_roundtrip_ns"]/1e6+obs["age_ms"]>rec["host_lease_ms"]:
            decision.update(action="HOLD",reason="HOST_LEASE_EXPIRED");masked+=1
        act=decision["action"]
        check(decision==w["applied"] and act==r["action"] and decision["reason"]==r["reason"],"Final station permit changed")
        if act!=last:timeline.append(dict(seq=i,t=t,action=act,reason=decision["reason"]))
        if act=="HOLD":
            if decision["reason"]=="PACK_ID":denied+=1
            if last in MOVES:axis=MOVES[last][0];targets[axis]=q[axis]
        if act in MOVES:
            axis,goal,rate=MOVES[act];err=goal-targets[axis]
            targets[axis]+=max(-rate*PERIOD,min(rate*PERIOD,err))
        check(all(near(targets[k],r[k+"_target"]) and abs(float(r[k+"_effort"]))<=p["force_limits_n"][k] for k in AXES),
              "Bounded actuator setpoint or effort is inconsistent with the permit")
        last=act
    wrong=trial["wrong_id"]
    actions=[x["action"] for x in timeline]
    check((denied>0 and last=="HOLD" and "DEPART" not in actions and "ENERGIZE" not in actions) if wrong else
          (last=="DEPART" and set(ACTIONS)<=set(actions)),"Incorrect physical battery outcome")
    return dict(run_id=rid,native_sha256=sha(folder/"native.json"),trial_sha256=sha(folder/"trial.json"),wrong_id=wrong,
                inputs_and_permits=n,physical_pack_pose_joins=len(frames)*2,guest_periodic_pulses=rec["guest_pulses"],pack_id_denials=denied,
                host_expired=masked,last_action=last,changes=timeline)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--fixture",type=Path,default=WORK/"native-fixtures.json")
    p.add_argument("--owner-config",type=Path)
    p.add_argument("--dir",type=Path,default=WORK)
    modes=p.add_mutually_exclusive_group();modes.add_argument("--check",action="store_true");modes.add_argument("--write",action="store_true")
    p.add_argument("--negative",action="store_true")
    a=p.parse_args()
    r=record_fixture(a.owner_config,a.fixture) if a.owner_config else read(a.fixture)
    result=audit_fixture(r)
    if a.check or a.write:
        result=dict(schema="loadwise-battery-native-audit/1",status="PASS",fixture_sha256=sha(a.fixture),fixture=result,
                    runs={k:verify_motion(a.dir/k) for k in ("native","native-wrong-id")})
        dest=a.dir/"native-audit.json"
        if a.write:write(dest,result)
        if a.check:check(result==read(dest),"Portable battery audit mismatch")
        if a.negative:
            for k in result["runs"]:
                for change in ("stale-reply","stale-session","missing-id","changed-target","displaced-pack"):
                    try:verify_motion(a.dir/k,change)
                    except ValueError:continue
                    raise ValueError("Accepted corrupted battery decision or plant: "+change)
    print(json.dumps(result,indent=2))
