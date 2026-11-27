"""Replay each native berth decision against its contemporaneous Gazebo observation."""
import argparse
import csv
import gzip
import hashlib
import json
from pathlib import Path

from runtime.freight_berth import FLAGS, ROOT, SRC, Reference, fixture_samples, sample_line
from scripts.provenance import source_sha256

BASE=ROOT/"results/endurance-v2/freight-berth"


def need(ok,message):
    if not ok: raise ValueError(message)


def rawsha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def audit(folder,mutation=None):
    native=json.loads((folder/"native.json").read_bytes());trial=json.loads((folder/"trial.json").read_bytes())
    digest=rawsha(folder/"world.sdf");rid=trial["run_id"]
    need(native["mode"]==trial["mode"]=="QNX" and native["status"]=="complete" and native["exit_code"]==0 and
         rid==native["run_id"] and digest==native["world_sha256"]==trial["world_sha256"] and
         digest in native["build"]["registered_world_sha256"] and native["guest_identity"]["release"]=="8.0.0" and
         native["guest_elf_sha256"]==native["build"]["elf_sha256"] and
         native["build"]["source_sha256_lf"]==source_sha256(SRC) and
         native["adapter_sha256_lf"]==source_sha256(ROOT/"runtime/freight_berth.py"),"Guest or workcell identity differs")
    need(native["wire_sha256"]==rawsha(folder/"wire.jsonl.gz")==trial["files"]["wire.jsonl.gz"]
         and trial["files"]["native.json"]==rawsha(folder/"native.json")
         and trial["files"]["trace.csv"]==rawsha(folder/"trace.csv"),"Motion or wire bytes differ")
    ready=native["ready"].split()
    need(len(ready)==6 and ready[:4]==["LWBERTH1","READY",rid,digest] and min(map(int,ready[4:]))>1 and
         ready[4]!=ready[5] and native["ipc_deadline_ms"]==100,"Guest IPC identities missing")
    fx=native["fixtures"]; fixture=fixture_samples()
    need(fx["wrong_world_exit"]==6 and len(fx["requests"])==len(fixture)+6 and
         all(row.startswith("LWBERTH1 STOP berth-probe ") for row in fx["replies"][1:6]+fx["replies"][-2:-1]),
         "Guest admitted an invalid observation")
    for i,(o,action,reason) in enumerate(fixture,1):
        need(fx["requests"][4+i]==sample_line("berth-probe",digest,i,i*.01,o)
             and fx["replies"][5+i]==f"LWBERTH1 C berth-probe {i} {action} {reason}","Native boundary test differs")
    ref=Reference();events={};last=None
    with gzip.open(folder/"wire.jsonl.gz","rt",encoding="ascii") as wire,(folder/"trace.csv").open(newline="") as trace:
        for seq,(packet,row) in enumerate(zip(wire,csv.DictReader(trace),strict=True),1):
            w=json.loads(packet); t=float(row["time_s"]);o={k:int(row[k]) for k in FLAGS}
            o.update(load_kg=float(row["load_kg"]),age_ms=float(row["age_ms"]))
            if seq==1 and mutation=="dock": o["docked"]=1-o["docked"]
            words=w["request"].split();expected=sample_line(rid,digest,seq,t,o).split()
            need(len(words)==len(expected) and words[:4]==expected[:4] and
                 all(float(a)==float(b) for a,b in zip(words[4:],expected[4:],strict=True))
                 and w["seq"]==int(row["seq"])==seq and abs(t-seq*.01)<1e-8,"Native sensor sample differs")
            action,reason=ref.step(o)
            want=f"LWBERTH1 C {rid} {seq} {action} {reason}"
            if seq==1 and mutation=="sequence": want=want.replace(f" {seq} ",f" {seq+1} ")
            need(w["reply"]==want and w["host_roundtrip_ns"]>0,"Native response disagrees with observed guards")
            applied=w["applied"];a,k=(action,reason) if w["host_roundtrip_ns"]<=100000000 else ("HOLD","HOST_EXPIRED")
            need((applied["action"],applied["reason"],applied["seq"],applied["run_id"])==(a,k,seq,rid) and
                 (row["action"],row["reason"])==(a,k),"Host applied a different command")
            events.setdefault(a,dict(first_s=t,samples=0))["samples"]+=1
            last=seq
    need(last==trial["control_samples"]==native["samples"] and native["end"]==f"LWBERTH1 END {rid} {last}","Incomplete native session")
    if trial["offset_m"]==0:
        need({"RAISE","FEED","RETRACT","LOWER","COMPLETE"}<=events.keys() and trial["last_action"]=="COMPLETE","Incomplete native transfer")
    else:
        need(set(events)=={"HOLD"} and trial["last_action"]=="HOLD","Misaligned receiver admitted")
    return dict(run_id=rid,world_sha256=digest,guest_elf_sha256=native["guest_elf_sha256"],samples=last,
                actions=events,wire_sha256=native["wire_sha256"])


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root",type=Path,default=BASE)
    parser.add_argument("--check",action="store_true");parser.add_argument("--negative",action="store_true")
    a=parser.parse_args();records={}
    for f in sorted(a.root.glob("*/native.json")):
        schema=json.loads(f.read_bytes()).get("schema")
        if schema=="loadwise-rail-loading-native/1":
            continue  # The downstream roller controller has its own journals and decoder.
        need(schema=="loadwise-freight-berth-control/1","Unknown native workcell receipt: "+str(f))
        records[f.parent.name]=audit(f.parent)
        if a.negative:
            for k in ("dock","sequence"):
                try: audit(f.parent,k)
                except ValueError: continue
                raise ValueError("Admitted mutated native record: "+k)
    need(len(records)==2 and sum("COMPLETE" in r["actions"] for r in records.values())==1,"Expected positive and offset native cases")
    output=a.root/"native-audit.json";data=dict(schema="loadwise-freight-berth-native-audit/1",status="PASS",cases=records)
    if a.check: need(json.loads(output.read_bytes())==data,"Freight native audit differs")
    else: output.write_text(json.dumps(data,indent=2)+"\n",encoding="utf-8",newline="\n")
    print("PASS",sum(x["samples"] for x in records.values()),"native freight-berth decisions")
