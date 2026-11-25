"""Audit the surveyed bend, rigid deck, native speed envelope and all reconstructed samples."""
import argparse
from collections import Counter
import copy
import gzip
import hashlib
import json
import math
from pathlib import Path

from runtime.check_rail_transfer import need,read,sha
from scripts.provenance import source_sha256

ROOT=Path(__file__).resolve().parents[1]
FOLDER=ROOT/"results/endurance-v2/rail-curve"


def at_station(model,s):
    arc=model["segments"][1]; ctl=model["control"];a,b=ctl["curve_entry_s_m"],ctl["curve_exit_s_m"]
    if s<a:return (model["stations"][0]["xy_m"][0]+s,model["stations"][0]["xy_m"][1],0.)
    if s>b:return (model["segments"][2]["start_xy_m"][0],model["segments"][2]["start_xy_m"][1]+s-b,math.pi/2)
    x,y=arc["center_xy_m"];r=arc["radius_m"];heading=(s-a)/r
    return x+r*math.sin(heading),y-r*math.cos(heading),heading


def expected(p,s,v,age,block,goal,latched):
    if latched:return "OVERSPEED",0
    if age>p["age"]:return "STALE_INPUT",0
    if block:return "OCCUPIED",0
    if not -p["tol"]<=s<=p["north"]+p["tol"]:return "LIMIT",0
    inside=p["lo"]<=s<=p["hi"]
    if inside and abs(v)>p["curve"]+2:return "OVERSPEED",0
    ds=goal-s
    if abs(ds)<=p["tol"]:return ("ARRIVED" if abs(v)<=p["stop"] else "BERTH_APPROACH"),0
    direction=1 if ds>0 else -1
    def braking(d,cap):
        start=p["b"]*p["dt"]
        return max(cap,int(math.sqrt(start**2+cap**2+2*p["b"]*max(0,d))-start))
    speed,reason=p["top"],"LINE"
    distance=p["lo"]-s if direction>0 else s-p["hi"]
    if inside:speed,reason=p["curve"],"CURVE_LIMIT"
    elif distance>0 and (limit:=braking(distance-50,p["curve"]))<speed:speed,reason=limit,"BRAKE_FOR_CURVE"
    if (bound:=braking(abs(ds)-p["tol"]//2,0))<speed:speed,reason=bound,"BERTH_APPROACH"
    return reason,direction*speed


def evaluate(spec,rail,report,wire,native):
    ctl=spec["control"];base=rail["control"];C=ctl["curve_entry_s_m"];D=ctl["curve_exit_s_m"];r=spec["segments"][1]["radius_m"]
    cap=math.floor(1000*min(base["max_speed_mps"],ctl["curve_speed_mps"],math.sqrt(r*ctl["max_lateral_acceleration_mps2"])))
    mm=lambda value:round(1000*value)
    p=dict(curve=cap,top=mm(base["max_speed_mps"]),b=mm(base["service_brake_mps2"]),dt=base["step_s"],
          lo=math.floor(1000*(C-ctl["protection_margin_m"])),hi=math.ceil(1000*(D+ctl["protection_margin_m"])),
          north=mm(spec["stations"][-1]["s_m"]),tol=mm(base["berth_tolerance_m"]),stop=mm(base["stopped_tolerance_mps"]),age=base["max_observation_age_ms"])
    need(report["schema"]=="loadwise-rail-curve-review/1" and report["curve_speed_m_s"]==cap/1000
         and report["sample_period_s"]==p["dt"] and report["guard_s_m"]==[p["lo"]/1000,p["hi"]/1000],"Changed registered curve limits")
    keys=("corner_north","corner_west","obstructed","stale","overspeed")
    need(set(report["cases"])==set(keys),"Missing native tests")
    audit={};seq=0;latched=False
    for key in keys:
        case=report["cases"][key]; rows=case["frames"];dest=case["destination"];g=p["north"] if dest=="north" else 0
        eastward=key!="corner_west";peak=0.;bias=0.;arrived=[];counts=Counter();before=None;within=None;last_curve=None
        need((case["origin"],dest)==(("north","west") if not eastward else ("curve_fixture" if key=="overspeed" else "west","north")),
             "Unregistered route endpoints")
        for i,f in enumerate(rows):
            seq+=1;s=f["s_m"];v=f["v_m_s"];n=wire[seq-1];q=n["request"].split();a=n["reply"].split()
            need(f["tick"]==n["tick"]==i and f["seq"]==seq and n["case"]==key and abs(f["time_s"]-i*p["dt"])<1e-8
                 and q[:5]==["LWCURVE1",native["run_id"],native["site_sha256"],str(seq),dest]
                 and a[:4]==["LWCURVE1","C",native["run_id"],str(seq)] and len(q)==9 and len(a)==8,"Mismatched native sample")
            S,V,age,occ=map(int,q[5:])
            need(abs(S-s*1000)<=.500002 and abs(V-v*1000)<=.500002 and (age,occ)==(f["input_age_ms"],int(f["obstructed"])),"Mismatched observation")
            reason,limit=expected(p,S,V,age,occ,g,latched)
            if reason=="OVERSPEED":latched=True
            counts[reason]+=1;command=limit/1000
            need(a[4]==f["reason"]==reason and int(a[5])==limit and f["command_m_s"]==command and
                 int(a[6])==int(f["release_permit"])==int(reason=="ARRIVED") and f["guest_decision_ns"]==int(a[7])>=0
                 and n["host_roundtrip_ns"]>0 and f["payload_kg"]==sum(load["design_loaded_kg"] for load in rail["car"]["pallets"]),
                 "Native speed, load, release or timing mismatch")
            center=at_station(spec,s);rear,front=f["bogies"]
            need(math.dist(center[:2],(f["path_x_m"],f["path_y_m"]))<1e-7,"Nominal track centre differs")
            for bg in (rear,front):
                bp=at_station(spec,bg["s_m"])
                need(math.dist((bg["x_m"],bg["y_m"],bg["yaw_rad"]),bp)<1e-8,"Swivelling bogie has left the track")
            rx,ry=rear["x_m"],rear["y_m"];fx,fy=front["x_m"],front["y_m"]
            span=rail["car"]["bogie_center_offsets_x_m"][-1]-rail["car"]["bogie_center_offsets_x_m"][0]
            need(abs(math.hypot(fx-rx,fy-ry)-span)<1e-6 and min(rear["s_m"],front["s_m"])<=s<=max(rear["s_m"],front["s_m"])
                 and math.dist(((rx+fx)/2,(ry+fy)/2,math.atan2(fy-ry,fx-rx)),(f["x_m"],f["y_m"],f["yaw_rad"]))<1e-7,
                 "Rendered deck differs from its rigid bogie chord")
            bias=max(bias,math.dist(center[:2],(f["x_m"],f["y_m"])))
            on_arc=any(C<=b["s_m"]<=D for b in (rear,front))
            if on_arc:
                if within is None:within=i
                last_curve=i;peak=max(peak,abs(v))
                if key!="overspeed":need(abs(v)<=cap/1000+1e-8,"A bogie entered the bend above its engineering speed")
            if before is None and reason=="BRAKE_FOR_CURVE":before=i
            if reason=="ARRIVED":arrived.append(f["time_s"])
            if i+1<len(rows):
                decel=base["emergency_brake_mps2"] if reason in ("OCCUPIED","STALE_INPUT","OVERSPEED","LIMIT") else base["service_brake_mps2"]
                acc=decel if abs(command)<abs(v) or command*v<0 else base["acceleration_mps2"]
                v1=v+max(-acc*p["dt"],min(acc*p["dt"],command-v))
                need(abs(v1-rows[i+1]["v_m_s"])<2e-8 and abs(s+.5*(v+v1)*p["dt"]-rows[i+1]["s_m"])<2e-8,
                     "The finite longitudinal plant step differs")
        success=key in ("corner_north","corner_west","obstructed")
        need(case["arrived"]==bool(arrived)==success and rows[-1]["v_m_s"]==0,"Invalid final outcome")
        if success:
            need(before is not None and within is not None and before<within<last_curve and counts["CURVE_LIMIT"] and
                 len(arrived)>=20 and abs(rows[-1]["s_m"]-g/1000)<=base["berth_tolerance_m"] and
                 case["first_release_s"]==arrived[0],"Approach, curve or berth observation failed")
            need(abs(rows[0]["yaw_rad"]-rows[-1]["yaw_rad"])>1.56 and bias>.2,"Curve did not rotate the registered platform")
        if key=="obstructed":need(any(f["obstructed"] and f["v_m_s"]==0 for f in rows),"Did not stop inside the bend")
        if key=="overspeed":need(counts=={"OVERSPEED":len(rows)} and rows[0]["v_m_s"]>cap/1000 and latched,"No latched overspeed brake")
        if key=="stale":need(counts=={"STALE_INPUT":len(rows)} and all(f["s_m"]==0 for f in rows),"Stale train moved")
        audit[key]=dict(samples=len(rows),first_release_s=case["first_release_s"],first_preview_tick=before,
                        first_bogie_on_arc_tick=within,last_bogie_on_arc_tick=last_curve,max_speed_while_bogie_on_arc_mps=peak,
                        max_deck_to_centerline_m=round(bias,9),reason_counts=dict(counts))
    need(len(wire)==native["samples"]==seq and native["end"]==f"LWCURVE1 END {native['run_id']} {seq}","Incomplete session")
    return dict(schema="loadwise-rail-curve-audit/1",run_id=native["run_id"],status="PASS",native_decisions=seq,
                site_sha256=native["site_sha256"],max_allowed_on_curve_mps=cap/1000,cases=audit)


def check(folder,negative=False):
    model=read(folder/"site.json");rail=read(ROOT/"sim/square_rail.json");n=read(folder/"native.json");report=read(folder/"report.json")
    need(n["schema"]=="loadwise-rail-curve-native/1" and n["mode"]==report["authority"]=="QNX" and n["exit_code"]==0
         and n["run_id"]==report["run_id"] and n["guest_identity"]["release"]=="8.0.0" and n["guest_identity"]["system"]=="QNX"
         and n["pid"]>0 and n["channel"]>0 and n["guest_elf_sha256"]==n["build"]["binary_sha256"]
         and n["site_sha256"]==report["site_sha256"]==sha(folder/"site.json")==sha(ROOT/"sim/square_rail_curve.json")
         and model["parent_rail_sha256_lf"]==source_sha256(ROOT/"sim/square_rail.json"),"Unregistered deployment")
    for file,h in n["files"].items():need(sha(folder/file)==h,"Source file changed")
    for file,h in n["source_sha256_lf"].items():need(source_sha256(ROOT/file)==h,"Producer changed: "+file)
    for key,(exit_code,count) in {"wrong_site":(6,0),"wrong_row":(3,0),"duplicate":(3,1),"malformed":(3,0)}.items():
        test=n["probes"][key]
        need(test["exit"]==exit_code and sum(l.startswith("LWCURVE1 C ") for l in test["output"])==count,"Invalid inputs granted")
    wire=[json.loads(row) for row in gzip.decompress((folder/"wire.jsonl.gz").read_bytes()).splitlines()]
    outcome=evaluate(model,rail,report,wire,n)
    if negative:
        case=report["cases"]["corner_north"];f=case["frames"][outcome["cases"]["corner_north"]["first_bogie_on_arc_tick"]]
        for obj,key,value in [(f,"v_m_s",1.25),(f["bogies"][0],"yaw_rad",.40),(f,"x_m",58),(f,"release_permit",True)]:
            prev=obj[key];obj[key]=value
            try:evaluate(model,rail,report,wire,n)
            except ValueError:pass
            else:raise ValueError("Corrupted curve evidence accepted: "+key)
            obj[key]=prev
    return outcome


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__);cli.add_argument("--check",action="store_true");cli.add_argument("--negative",action="store_true")
    cli.add_argument("--dir",type=Path,default=FOLDER);args=cli.parse_args();res=check(args.dir,args.negative);dest=args.dir/"audit.json"
    if args.check:need(read(dest)==res,"Stored audit differs")
    else:dest.write_text(json.dumps(res,indent=2)+"\n",encoding="utf-8",newline="\n")
    print(res["status"],res["run_id"],res["native_decisions"],"native decisions; loaded 90-degree spur",res["max_allowed_on_curve_mps"],"m/s")
