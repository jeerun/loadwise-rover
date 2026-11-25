"""Recompute the ground carrier's motion, eligible handoffs and stopping margins from the guest wire."""
import argparse
from collections import Counter
import gzip
import json
import math
from pathlib import Path

from runtime.check_rail_transfer import need,read,sha
from scripts.provenance import source_sha256

ROOT=Path(__file__).resolve().parents[1]
DEFAULT=ROOT/"results/endurance-v2/ground-freight"


def verify(folder,mutation=None):
    from sim.ground_freight import pose_at
    spec=read(folder/"site.json");native=read(folder/"native.json");report=read(folder/"report.json")
    d=sha(folder/"site.json");ctrl=spec["control"];dt=ctrl["step_s"];survey=ROOT/"sim/ground_freight.json"
    need(d==sha(survey)==native["site_sha256"]==report["site_sha256"] and native["status"]=="complete"
         and native["mode"]==report["authority"]=="QNX" and native["guest_identity"]["release"]=="8.0.0" and
         native["guest_elf_sha256"]==native["build"]["elf_sha256"] and native["run_id"]==report["run_id"],"Wrong site or QNX target")
    for k,v in native["files"].items(): need(sha(folder/k)==v,"Changed native output "+k)
    for k,v in native["source_sha256_lf"].items():need(source_sha256(ROOT/k)==v,"Producer changed "+k)
    probes=native["probes"]
    need(set(probes)=={"wrong_site","wrong_request_site","invalid_input","duplicate"} and
         all(p["exit"]!=0 and sum(v.startswith("LWFRT1 C ") for v in p["reply"])==int(k=="duplicate") for k,p in probes.items()),
         "An invalid QNX input received a permit")
    wire=[json.loads(line) for line in gzip.decompress((folder/"wire.jsonl.gz").read_bytes()).splitlines()]
    need(set(report["cases"])=={"clear","occupied","off_berth_load","stale","closed_door","unreserved","unsecured"},"Missing fault scenario")
    length=spec["stations"][-1]["s_m"];tolerance=ctrl["berth_tolerance_m"];stop_v=ctrl["stopped_tolerance_mps"]
    source=spec["stations"][0]["xy_m"];registered=spec["load"]["mass_kg"];checks={};cursor=0
    for key,case in report["cases"].items():
        rows=case["frames"];carried=False;deposited=None
        s=spec["shared"]["stop_s_m"] if key=="off_berth_load" else 0.;v=0.;actions=Counter();handoffs=[];stops=[]
        rid=report["run_id"]+"-"+key;session=native["sessions"][key];ready=session["ready"].split()
        need(len(ready)==6 and ready[:4]==["LWFRT1","READY",rid,d] and min(map(int,ready[4:]))>0 and
             session["samples"]==len(rows) and session["end"]==f"LWFRT1 END {rid} {len(rows)}","Wrong guest session")
        for i,f in enumerate(rows):
            w=wire[cursor];cursor+=1
            if key=="clear" and i==50 and mutation=="pose":f["x_m"]+=.1
            if key=="occupied" and f["reason"]=="CROSSING_OCCUPIED" and mutation=="sensor":f["occupied"]=False
            if key=="off_berth_load" and i==22 and mutation=="load":f["load_accepted"]=True
            req=w["request"].split();reply=w["reply"].split();seq=i+1;t=round(i*dt,8)
            need(w["case"]==key and w["tick"]==f["tick"]==i and f["seq"]==seq and f["time_s"]==t and
                 req[:5]==["LWFRT1",rid,d,str(seq),f["request"]] and len(req)==13 and
                 reply[:4]==["LWFRT1","C",rid,str(seq)] and len(reply)==9 and w["host_roundtrip_ns"]>0,"Sequence identity differs")
            pos,vel,age,occ,door,clear,locked,kg=map(int,req[5:])
            need(pos==round(1000*s) and vel==round(1000*v) and
                 (age,occ,door,clear,locked,kg)==(f["input_age_ms"],int(f["occupied"]),int(f["door_proved_open"]),
                 int(f["route_clear"]),int(f["load_secured"]),registered),"Sensor and native query differ")
            speed=0.;op=req[4];expected="TRAVEL";stopped=abs(vel)<=round(1000*stop_v)
            if age>ctrl["max_observation_age_ms"]:expected="STALE_INPUT"
            elif op=="WAIT":expected="AWAIT_LOAD"
            elif op=="LOAD":
                if abs(pos)>round(1000*tolerance) or not stopped:expected="OFF_BERTH"
                elif not locked:expected="LOAD_UNLOCKED"
                else:expected="LOAD_ACCEPTED";carried=True
            elif not carried:expected="LOAD_REQUIRED"
            elif not locked:expected="LOAD_UNLOCKED"
            elif not clear:expected="ROUTE_BLOCKED"
            elif occ:expected="CROSSING_OCCUPIED"
            elif not door:expected="DOOR_CLOSED"
            else:
                error=round(length*1000)-pos;tol=round(1000*tolerance)
                if abs(error)<=tol:expected="ARRIVED" if stopped else "APPROACH"
                else:
                    brake=round(1000*ctrl["service_brake_mps2"]);margin=brake*dt
                    envelope=int(math.sqrt(margin**2+2*brake*max(0,abs(error)-tol//2))-margin)
                    top=round(1000*ctrl["max_speed_mps"])
                    speed=math.copysign(min(top,envelope)/1000.,error);expected="APPROACH" if envelope<top else "TRAVEL"
            release=expected=="ARRIVED";accept=expected=="LOAD_ACCEPTED"
            need(f["reason"]==reply[4]==expected and f["command_m_s"]==int(reply[5])/1000==speed and
                 f["load_accepted"]==(reply[6]=="1")==accept and f["release_permit"]==(reply[7]=="1")==release and
                 f["guest_decision_ns"]==int(reply[8])>=0,"Invalid QNX authority")
            actions[expected]+=1;x,y,yaw=pose_at(spec,s)
            for a,b in ((x,f["x_m"]),(y,f["y_m"]),(yaw,f["yaw_rad"]),(s,f["s_m"]),(v,f["v_m_s"])):
                need(abs(a-b)<6e-8,"Measured trajectory differs")
            need(f["at_pickup"]==(abs(s)<=tolerance and abs(v)<=stop_v) and
                 f["at_dropoff"]==(abs(s-length)<=tolerance and abs(v)<=stop_v),"False handoff geometry")
            if accept:
                need(f["at_pickup"] and len(handoffs)==0,"Sideloading outside pocket");handoffs.append(t)
            if release and deposited is None:
                need(f["at_dropoff"] and carried,"Released outside shipping pocket")
                deposited=(x,y,yaw);handoffs.append(t)
            aboard=carried and deposited is None
            mx,my,angle=(x,y,yaw) if aboard else deposited or (*source,0.)
            dx,dy=spec["load"]["offset_xy_m"];height=spec["load"]["transport_bottom_m"] if aboard else 0.
            xyz=[mx+math.cos(angle)*dx-math.sin(angle)*dy,my+math.sin(angle)*dx+math.cos(angle)*dy,height]
            need(aboard==f["pallet_onboard"] and (registered if aboard else 0)==f["payload_kg"] and
                 all(abs(a-b)<1e-7 for a,b in zip(xyz,f["pallet_xyz_m"],strict=True)) and height==f["pallet_bottom_m"]
                 and f["fork_top_m"]==spec["vehicle"]["fork"]["raised_top_m" if aboard else "lowered_top_m"],
                 "Pallet support configuration differs")
            if (occ or not door) and abs(v)<1e-8:stops.append(x)
            braking=abs(speed)<abs(v) or speed*v<0
            a=ctrl["emergency_brake_mps2"] if expected=="STALE_INPUT" else ctrl["service_brake_mps2"] if braking else ctrl["acceleration_mps2"]
            vnext=v+max(-a*dt,min(a*dt,speed-v));s+=.5*(v+vnext)*dt;v=vnext
        need(case["arrived"]==(deposited is not None) and case["first_release_s"]==(handoffs[1] if deposited else None),
             "False terminal state")
        if key in ("clear","occupied"):need(deposited and rows[-1]["v_m_s"]==0 and rows[-1]["release_permit"],"Missing qualified release")
        else:need(not deposited and rows[-1]["v_m_s"]==0,"Fault admitted delivery")
        gap=None
        if key in ("occupied","closed_door"):
            front=max(spec["vehicle"]["length_m"]/2,spec["load"]["offset_xy_m"][0]+spec["load"]["size_m"][0]/2)
            need(stops and max(stops)<=spec["shared"]["stop_x_m"],"Vehicle entered crossing under hold")
            gap=round(spec["shared"]["portal_x_m"]-max(stops)-front,6)
        checks[key]=dict(samples=len(rows),actions=dict(actions),accept_s=handoffs[0] if handoffs else None,
                         release_s=case["first_release_s"],stopped_blocked_s=len(stops)*dt,
                         front_gap_to_door_m=gap,last_xyz_yaw=[rows[-1][k] for k in ("x_m","y_m","yaw_rad")])
    need(len(wire)==cursor==native["samples"],"Incomplete exchange")
    return dict(schema="loadwise-ground-freight-audit/1",status="PASS",run_id=report["run_id"],site_sha256=d,
                native_decisions=cursor,load_kg=registered,cases=checks)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--dir",type=Path,default=DEFAULT)
    parser.add_argument("--check",action="store_true");parser.add_argument("--negative",action="store_true");args=parser.parse_args()
    result=verify(args.dir)
    if args.negative:
        for m in ("pose","sensor","load"):
            try:verify(args.dir,m)
            except ValueError:continue
            raise ValueError("Failed to reject altered "+m)
    out=args.dir/"audit.json"
    if args.check:need(read(out)==result,"Ground freight audit differs")
    else:out.write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8",newline="\n")
    print("PASS",result["run_id"],result["native_decisions"],"native ground freight decisions")
