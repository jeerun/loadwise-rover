"""Verify simultaneous free-load motion, actual tine contacts, and both applied QNX channels."""
import argparse
import base64
from collections import defaultdict
import csv
import gzip
import json
import math
from pathlib import Path
import statistics
import xml.etree.ElementTree as ET

from gazebo_bridge.check_forklift import body, corners, world as transform
from gazebo_bridge.check_lift_cycle import matches
from gazebo_bridge.crossing_contacts import decode
from gazebo_bridge.mixed_floor import write
from gazebo_bridge.twin_forklift_world import ROOT, RESULTS, BAYS, PLAN, plan, sha, world
from runtime.check_scout_arm import PROOF
from scripts.provenance import source_sha256


def check(ok, label):
    if not ok:
        raise ValueError(label)


def uncompress(path):
    return json.loads(gzip.decompress(path.read_bytes()))


def close(x,y,tol=1e-8):
    return math.isfinite(x) and math.isfinite(y) and abs(x-y)<=tol


def read_case(folder, corruption=None):
    p=plan()
    trial=json.loads((folder/"trial.json").read_bytes())
    rid,step=trial["run_id"],trial["step_s"]
    offset=trial["case"]=="offset-b"
    native=trial["mode"]=="QNX"
    engine_file="native.json" if native else "controller.json"
    expected={"poses.json.gz","trace.csv","wire.json.gz","actuation.json.gz","world.sdf","contact-packets.json.gz",engine_file}
    check(set(trial["files"])==expected and all(sha((folder/k).read_bytes())==v for k,v in trial["files"].items()),"Evidence digest")
    check(all(source_sha256(ROOT/k)==s for k,s in trial["source_sha256_lf"].items()) and trial["plan_sha256"]==sha(PLAN.read_bytes()),"Producer and plan")
    sdf=(folder/"world.sdf").read_bytes()
    check(sdf==world(step,offset),"World registration")
    scene=ET.fromstring(sdf).find("world")
    rig=json.loads((folder/engine_file).read_bytes())
    src=rig["build"]
    check(rig["status"]=="complete" and rig["world_sha256"]==sha(sdf) and sha(sdf) in src["world_hashes"]
          and rig["wrong_world_exit"]==6 and src["source_sha256_lf"]==source_sha256(ROOT/"runtime/twin_forklift.cpp")
          and src["plan_sha256"]==sha(PLAN.read_bytes()) and rig["end"]==f"LWTWIN1 END {rid} 1100","Controller attestation")
    if native:
        check(rig["guest_identity"]["system"]=="QNX" and rig["guest_identity"]["release"]=="8.0.0"
              and src["target"]=="QNX x86_64" and rig["pid"]>1 and rig["guest_elf_sha256"]==src["elf_sha256"]
              and rig["proof_sha256"]==sha(PROOF.read_bytes()),"Guest registration")
    poses=uncompress(folder/"poses.json.gz")
    wire=uncompress(folder/"wire.json.gz")
    actuator=uncompress(folder/"actuation.json.gz")["rows"]
    packet=uncompress(folder/"contact-packets.json.gz")
    with (folder/"trace.csv").open(encoding="utf-8",newline="") as stream:
        rows=list(csv.DictReader(stream))
    obs=poses["frames"]
    check(poses["run_id"]==rid and len(rows)==len(wire)==len(obs)==trial["samples"]==round(p["duration_s"]/p["control_s"]),"Sample count")
    check(len(actuator)==round(p["duration_s"]/step)==trial["physics_steps"],"Applied sample count")
    check(len(packet)==trial["contact_packets"],"Raw contact count")
    order=poses["link_order"]
    dyn={m.get("name"):m for m in scene.findall("model") if m.get("name") in order}
    check(set(dyn)=={f"{m}_{k}" for k in BAYS for m in ("forklift","pallet")} and not scene.findall("joint"),"Two independent physical agents")
    for name,m in dyn.items():
        check(m.findtext("static")!="true" and [l.get("name") for l in m.findall("link")]==order[name],"All dynamic links")
        if name.startswith("pallet"):
            check(not m.findall("joint") and float(m.findtext("link/inertial/mass"))==33.,"Free 33 kg load")
        else:
            check(float(m.findtext("joint[@name='lift']/axis/limit/effort"))==p["max_effort_n"],"Finite mast")
    contacts=defaultdict(set)
    for payload in packet:
        for hit in decode(base64.b64decode(payload,validate=True)):
            if not hit["points"] or not p["steady_s"][0]<=hit["sim_s"]<=p["steady_s"][1]:continue
            pair={hit["collision1"]["name"],hit["collision2"]["name"]}
            for k in BAYS:
                for side in ("left","right"):
                    if pair=={f"forklift_{k}::fork::tine_{side}",f"pallet_{k}::load::pallet_deck"}:
                        contacts[(k,side)].add(round(hit["sim_s"],6))
    runners=[corners(c) for c in dyn["pallet_a"].findall("link/collision") if c.get("name").startswith("runner_")]
    previous=None
    both=longest=0
    summary={k:dict(peak_bottom_m=-100.,peak_effort_n=0.,max_drift_m=0.,hold_mast=[],hold_bottom=[],floor_bottom=[]) for k in BAYS}
    if corruption=="swapped force":actuator[len(actuator)//4][2]+=10.
    if corruption=="frozen pallet":
        obs[300]["poses"]["pallet_a"][0]=obs[120]["poses"]["pallet_a"][0]
    if corruption=="crossed reply":
        item=wire[335];v=item["command"].split();item["command"]=" ".join(v[:4]+v[7:10]+v[4:7])
    for i,(row,fr,msg) in enumerate(zip(rows,obs,wire),1):
        t=fr["time_s"]
        check(fr["seq"]==int(row["seq"])==msg["seq"]==i and close(t,i*p["control_s"]) and close(float(row["time_s"]),t),"Common clock")
        request=msg["request"].split();output=msg["command"].split()
        check(request[:4]==["LWTWIN1",rid,sha(sdf),str(i)] and len(request)==13 and close(float(request[4]),t)
            and output[:4]==["LWTWIN1","C",rid,str(i)] and len(output)==10 and msg["host_roundtrip_ns"]>0,"Wire registration")
        bottoms=[]
        for lane,k in enumerate(BAYS):
            name=f"forklift_{k}";group=fr["poses"][name]
            check(len(group)==len(order[name]) and all(len(v)==7 and all(map(math.isfinite,v)) and close(sum(x*x for x in v[3:]),1.) for v in group),"Measured link pose")
            base=group[order[name].index("base")];fork=group[order[name].index("fork")]
            load=fr["poses"]["pallet_"+k][0]
            check(len(load)==7 and all(map(math.isfinite,load)) and close(sum(x*x for x in load[3:]),1.),"Measured load pose")
            mast=body(base,[fork[:3]])[0][2]
            dx,dy,_=body(base,[load[:3]])[0]
            bottom=min(z for vertices in runners for x,y,z in transform(load,vertices))
            obsq,dq,wire_dx,wire_dy=map(float,request[5+4*lane:9+4*lane])
            check(close(obsq,float(row[k+"_q_m"])) and close(dq,float(row[k+"_dq_mps"])) and close(obsq,mast,.002)
                and close(dx,wire_dx) and close(dy,wire_dy) and close(float(row[k+"_bottom_m"]),bottom),"Physical state join")
            reason,goal,effort=output[4+3*lane:7+3*lane]
            goal,effort=float(goal),float(effort)
            admitted=abs(dx-.69)<=p["longitudinal_tolerance_m"] and abs(dy)<=p["lateral_tolerance_m"]
            check(admitted==(not(offset and k=="b")) and reason==row[k+"_reason"]==("ALIGNED" if admitted else "OFFSET_HOLD"),"Lane-specific clearance denial")
            expected=max(0.,min(1.,(t-p["start_s"][lane])/p["rise_duration_s"],1.-(t-p["lower_start_s"][lane])/p["rise_duration_s"]))*p["height_m"][lane] if admitted else obsq
            support=min(1.,max(0.,(expected-.019)/.026)) if admitted else 0.
            computed=max(-750.,min(750.,(6.+33.*support)*9.80665+8500.*(expected-obsq)-550.*dq))
            check(close(expected,goal) and close(computed,effort) and close(float(row[k+"_force_n"]),effort) and close(float(row[k+"_target_m"]),goal),"QNX output join")
            d=summary[k]
            drift=math.dist(base[:2],obs[0]["poses"][name][order[name].index("base")][:2])
            d["max_drift_m"]=max(d["max_drift_m"],drift)
            d["peak_effort_n"]=max(d["peak_effort_n"],abs(effort))
            d["peak_bottom_m"]=max(d["peak_bottom_m"],bottom)
            bottoms.append(bottom)
            if p["steady_s"][0]<=t<=p["steady_s"][1]:
                check(abs(mast-(p["height_m"][lane] if admitted else 0.))<=p["max_joint_error_m"],"Mast plateau")
                d["hold_mast"].append(mast);d["hold_bottom"].append(bottom)
            if t>=p["floor_s"][0]:
                check(abs(bottom)<=p["max_return_floor_error_m"],"Floor setdown")
                d["floor_bottom"].append(bottom)
        if previous is not None:
            rising=all((now-old)/p["control_s"]>=p["min_rising_speed_mps"] for now,old in zip(bottoms,previous))
            both=both+1 if rising else 0
            longest=max(both,longest)
        previous=bottoms
    stride=round(p["control_s"]/step)
    for n,(iteration,seq,fa,fb) in enumerate(actuator,1):
        check(n==iteration and seq==n//stride,"Physics sample identity")
        cmd=wire[seq-1]["command"].split() if seq else None
        check([fa,fb]==([float(cmd[6]),float(cmd[9])] if seq else [0.,0.]),"Actuator force replay")
    for lane,k in enumerate(BAYS):
        d=summary[k]
        d["steady_tine_contact_samples"]={side:len(contacts[k,side]) for side in ("left","right")}
        check(d["max_drift_m"]<=p["max_stationary_drift_m"] and d["peak_effort_n"]<=p["max_effort_n"],"Stationary bounded plant")
        if offset and k=="b":
            check(d["peak_bottom_m"]<p["max_blocked_rise_m"] and not any(d["steady_tine_contact_samples"].values()),"Denied load remained on floor")
        else:
            check(min(d["hold_bottom"])>=p["min_loaded_rise_m"][lane] and min(d["steady_tine_contact_samples"].values())>=p["min_seated_samples_each_tine"],"Positive loaded support on both tines")
        for field in ("hold_mast","hold_bottom","floor_bottom"):
            d[field+"_mean_m"]=statistics.mean(d.pop(field))
    overlap=longest*p["control_s"]
    check(overlap==0 if offset else overlap>=p["min_both_loads_rising_s"],"Concurrent upward payload motion")
    return dict(run_id=rid,step_s=step,case=trial["case"],mode=trial["mode"],source_samples=len(wire),forces_replayed=2*len(actuator),
        longest_simultaneous_loaded_ascent_s=overlap,lanes=summary)


def verify(negative=False, out=RESULTS):
    cases={d:read_case(out/d) for d in ("host-2ms","native","native-offset")}
    delta=max(abs(cases["native"]["lanes"][k]["hold_bottom_mean_m"]-cases["host-2ms"]["lanes"][k]["hold_bottom_mean_m"]) for k in BAYS)
    rejected=[]
    if negative:
        for mutation in ("frozen pallet","swapped force","crossed reply"):
            try:read_case(out/"native",mutation)
            except ValueError as exc:rejected.append([mutation,str(exc)])
            else:raise ValueError("Mutation escaped: "+mutation)
    return dict(schema="loadwise-twin-forklift-audit/1",cases=cases,primary_vs_2ms_max_mean_clearance_difference_m=delta,
                rejected_mutations=rejected)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root",type=Path,default=RESULTS,help="Folder containing all three recorded cases")
    mode=cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write",action="store_true");mode.add_argument("--check",action="store_true")
    args=cli.parse_args()
    audit=verify(negative=True,out=args.root)
    path=args.root/"report.json"
    if args.write:write(path,audit)
    else:check(matches(audit,json.loads(path.read_bytes())),"Published audit")
    for name,r in audit["cases"].items():print(name,r["run_id"],r["longest_simultaneous_loaded_ascent_s"],"seconds simultaneous ascent")
