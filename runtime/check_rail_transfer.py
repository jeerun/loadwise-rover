"""Recompute the court shuttle's native permissions, finite motion and occupied-block clearance."""
import argparse
from collections import Counter
import copy
import gzip
import hashlib
import json
import math
from pathlib import Path
import statistics

ROOT=Path(__file__).resolve().parents[1]
DEFAULT=ROOT/"results/endurance-v2/rail-transfer"
CASES=("eastbound","westbound","obstruction","stale","unsecured","overload","emergency","bridge_loss")


def need(ok,message):
    if not ok: raise ValueError(message)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def oracle(query,control,model,stations):
    pos,vel,age,occupied,secured,stop,load=map(int,query[5:12])
    if stop: return "EMERGENCY_STOP",0
    if age>control["max_observation_age_ms"]: return "STALE_INPUT",0
    if occupied: return "OCCUPIED",0
    if not secured: return "LOAD_UNLOCKED",0
    if load>model["car"]["design_payload_limit_kg"]: return "OVERLOAD",0
    tolerance=round(1000*control["berth_tolerance_m"])
    low,high=(round(1000*stations[k]) for k in ("west","east"))
    if not low-tolerance<=pos<=high+tolerance: return "LIMIT",0
    delta=round(1000*stations[query[4]])-pos
    if abs(delta)<=tolerance:
        return ("ARRIVED" if abs(vel)<=round(1000*control["stopped_tolerance_mps"]) else "APPROACH"),0
    brake=1000*control["service_brake_mps2"]
    v_at_delay=brake*control["step_s"]
    bound=int(math.sqrt(v_at_delay*v_at_delay+2*brake*(abs(delta)-tolerance//2))-v_at_delay)
    ceiling=round(control["max_speed_mps"]*1000)
    return ("APPROACH" if bound<ceiling else "TRAVEL"),min(bound,ceiling)*(1 if delta>0 else -1)


def evaluate(site,report,wire,native):
    rid=native["run_id"]
    cfg=site["control"]; dt=cfg["step_s"]
    stations={s["id"]:s["x_m"] for s in site["stations"]}
    need(report["schema"]=="loadwise-rail-transfer-review/1" and report["run_id"]==rid and
         report["sample_period_s"]==dt and set(report["cases"])==set(CASES),"Rail source identity or schedule differs")
    result={};idx=0;observed_times=[]
    for name in CASES:
        case=report["cases"][name]
        points=case["frames"];expected_origin,expected_destination=("east","west") if name=="westbound" else ("west","east")
        start=stations[expected_origin];target=stations[expected_destination]
        need((case["origin"],case["destination"])==(expected_origin,expected_destination) and
             points[0]["x_m"]==start and points[0]["v_m_s"]==0 and len(points)>10,"Wrong start: "+name)
        counts=Counter();min_gap=None;arrivals=[];stopped_in_block=False
        for i,f in enumerate(points):
            x=f["x_m"];v=f["v_m_s"];reason=f["reason"]
            need(f["tick"]==i and math.isclose(f["time_s"],i*dt,abs_tol=1e-9)
                 and abs(v)<=cfg["max_speed_mps"]+1e-6,"Invalid position sample: "+name)
            counts[reason]+=1
            if reason=="HOST_DISCONNECTED":
                need(name=="bridge_loss" and all(f[k] is None for k in ("seq","command_m_s","guest_decision_ns"))
                     and not f["release_permit"] and idx==len(wire),"Host fallback was attributed to QNX")
                command=0
            else:
                need(idx<len(wire),"Sample has no native exchange")
                exchange=wire[idx];idx+=1
                packet=exchange["request"].split();answer=exchange["reply"].split()
                need(exchange["case"]==name and exchange["tick"]==i and len(packet)==12 and len(answer)==8
                     and packet[:5]==["LWRAIL1",rid,native["site_sha256"],str(idx),expected_destination]
                     and answer[:4]==["LWRAIL1","C",rid,str(idx)] and f["seq"]==idx,"Exchange identity differs")
                px,pv,age,occ,secured,stop,load=map(int,packet[5:])
                need(abs(px-x*1000)<=.500002 and abs(pv-v*1000)<=.500002 and
                     (age,occ,secured,stop,load)==(f["input_age_ms"],int(f["obstructed"]),int(f["load_secured"]),
                        int(f["emergency_stop"]),f["payload_kg"]),"Native observations differ from plant")
                rule,bound=oracle(packet,cfg,site,stations)
                need(answer[4]==reason==rule and int(answer[5])==bound and f["command_m_s"]==bound/1000
                     and int(answer[6])==int(f["release_permit"])==int(reason=="ARRIVED")
                     and int(answer[7])==f["guest_decision_ns"]>=0 and exchange["host_roundtrip_ns"]>0,
                     "Native response/control envelope differs")
                observed_times.append(int(answer[7]));command=bound/1000
            if f["release_permit"]:
                need(abs(x-target)<=cfg["berth_tolerance_m"]+.00051 and abs(v)<=cfg["stopped_tolerance_mps"]+.00051,
                     "Berth released before position and speed thresholds")
                arrivals.append(round(i*dt,6))
            if f["obstructed"]:
                gap=case["obstruction_center_limit_x_m"]-x
                min_gap=gap if min_gap is None else min(min_gap,gap)
                stopped_in_block |= abs(v)<.000001
            if i+1<len(points):
                brake=cfg["emergency_brake_mps2"] if reason not in ("TRAVEL","APPROACH","ARRIVED") else cfg["service_brake_mps2"]
                limit=brake if abs(command)<abs(v) or command*v<0 else cfg["acceleration_mps2"]
                v1=v+max(-limit*dt,min(limit*dt,command-v))
                x1=x+(v+v1)*dt*.5
                need(abs(v1-points[i+1]["v_m_s"])<2e-8 and abs(x1-points[i+1]["x_m"])<2e-8,
                     "Position was not integrated from the actual bounded command: "+name)
        last=points[-1]
        good=name in ("westbound","eastbound","obstruction")
        need(case["arrived"]==good and last["v_m_s"]==0 and bool(arrivals)==good,"Incorrect terminal state: "+name)
        if good:
            need(case["first_release_s"]==arrivals[0] and arrivals[-1]-arrivals[0]>=.4-1e-9 and
                 abs(last["x_m"]-target)<=cfg["berth_tolerance_m"] and counts["TRAVEL"] and counts["APPROACH"],
                 "Berth did not settle through the observation window")
        if name=="obstruction":
            need(min_gap is not None and min_gap>0 and abs(min_gap-case["minimum_clearance_m"])<1e-8
                 and stopped_in_block and counts["OCCUPIED"]>50,"Block was not held to rest and cleared before recovery")
            blocked=[i for i,f in enumerate(points) if f["obstructed"]]
            need(any(f["reason"]=="TRAVEL" and f["v_m_s"]>0 for f in points[blocked[-1]+1:]),"No resumed native transfer")
        if name in ("stale","unsecured","overload"):
            rule={"stale":"STALE_INPUT","unsecured":"LOAD_UNLOCKED","overload":"OVERLOAD"}[name]
            need(counts=={rule:len(points)} and all(f["x_m"]==start for f in points),"Rejected input produced travel")
        if name in ("emergency","bridge_loss"):
            stop="EMERGENCY_STOP" if name=="emergency" else "HOST_DISCONNECTED"
            cut=next(i for i,f in enumerate(points) if f["reason"]==stop)
            need(points[cut]["v_m_s"]>1 and points[cut]["x_m"]<last["x_m"]<target and
                 all(f["reason"]==stop for f in points[cut:]),"Missing finite stop after intervention")
        result[name]=dict(samples=len(points),first_release_s=case["first_release_s"],terminal_x_m=last["x_m"],
                          terminal_v_m_s=last["v_m_s"],minimum_clearance_m=min_gap,reason_counts=dict(counts))
    need(idx==len(wire)==native["samples"] and native["end"]==f"LWRAIL1 END {rid} {idx}" and native["exit_code"]==0,
         "Unexpected native sequence after transport teardown")
    return dict(schema="loadwise-rail-transfer-audit/1",run_id=rid,site_sha256=native["site_sha256"],
                status="PASS",native_decisions=idx,cases=result,guest_decision_ns=dict(
                  median=statistics.median(observed_times),maximum=max(observed_times)))


def audit(folder,negative):
    site=read(folder/"site.json");native=read(folder/"native.json");report=read(folder/"report.json")
    wire=[json.loads(row) for row in gzip.decompress((folder/"wire.jsonl.gz").read_bytes()).splitlines()]
    need(native["schema"]=="loadwise-rail-transfer-native/1" and native["mode"]==report["authority"]=="QNX"
         and native["guest_identity"]["system"]=="QNX" and native["guest_identity"]["release"]=="8.0.0"
         and native["guest_elf_sha256"]==native["build"]["binary_sha256"] and native["pid"]>0 and native["channel"]>0
         and native["site_sha256"]==report["site_sha256"]==sha(folder/"site.json")==sha(ROOT/"sim/square_rail.json"),
         "QNX target, model or scene registration differs")
    for name,h in native["files"].items():need(sha(folder/name)==h,"Changed recorded file "+name)
    for name,h in native["source_sha256_lf"].items():
        need(hashlib.sha256((ROOT/name).read_bytes().replace(b"\r\n",b"\n")).hexdigest()==h,"Changed producer "+name)
    for key,(code,answers) in {"wrong_site":(6,0),"wrong_row_site":(3,0),"duplicate":(3,1),"malformed":(3,0)}.items():
        p=native["probes"][key]
        need(p["exit"]==code and sum(row.startswith("LWRAIL1 C ") for row in p["output"])==answers,"Broken protocol rejection")
    result=evaluate(site,report,wire,native)
    if negative:
        bad=copy.deepcopy(report)
        mutations=[(bad["cases"]["eastbound"]["frames"][100],"x_m",40),
                   (bad["cases"]["obstruction"]["frames"][401],"obstructed",False),
                   (bad["cases"]["bridge_loss"]["frames"][-1],"seq",7),
                   (bad["cases"]["unsecured"]["frames"][0],"command_m_s",1.25)]
        for obj,key,value in mutations:
            previous=obj[key];need(previous!=value,"Ineffective mutation")
            obj[key]=value
            try:evaluate(site,bad,wire,native)
            except ValueError:pass
            else:raise ValueError("Altered "+key+" accepted")
            obj[key]=previous
    return result


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dir",type=Path,default=DEFAULT)
    parser.add_argument("--check",action="store_true")
    parser.add_argument("--negative",action="store_true")
    a=parser.parse_args();result=audit(a.dir,a.negative);dest=a.dir/"audit.json"
    if a.check:need(read(dest)==result,"Saved rail audit differs")
    else:dest.write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8",newline="\n")
    print(result["status"],result["run_id"],result["native_decisions"],"native decisions; eight registered cases")
