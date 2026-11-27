"""Audit packet provenance, finite simulated travel, independent station grants and same-order restart."""
import argparse
import copy
import gzip
import hashlib
import json
import math
from pathlib import Path

from runtime.west_freight import (B_STATION, CASES, CARGO, HOLD_S, PROOF, RESULT, ROOT, ROUTE, SCOPE, SRC,
    b_request, b_step, factory_handoff, header, model, model_sha256, pt_request, read, registration, require,
    sha, source_sha256, step_pt)


def inspect_case(case, rows, native):
    spec=native["spec"]; reg=registration(spec); ctrl=spec["controls"]; dt=ctrl["step_s"]
    order=native["run_id"]+"-"+case+"-PT1";companion=native["run_id"]+"-"+case+"-sorterB"
    source=read(B_STATION)["source_dock"]["run_id"]
    session=native["sessions"][case]
    require(session["pt1_pid"]>1 and session["b_pid"]>1 and session["pt1_pid"]!=session["b_pid"] and
        session["pt1_channel"]>0 and session["pt1_ready"]==f'LWWEST1 READY {order} {reg} {session["pt1_pid"]} {session["pt1_channel"]}'
        and session["pt1_end"]==f"LWWEST1 END {order} {len(rows)}" and session["b_ready"]==" ".join(
        ("LWHANDOFF1","READY",companion,source,"conveyor","endurance-v2",model_sha256())),"Mismatched sessions")
    for key,identifier in (("pt1",session["pt1_pid"]),("sorter_b",session["b_pid"])):
        require(any(line.split() and line.split()[0]==str(identifier) for line in session["pidin_threads"][key]),
                "Guest process observation missing")
    events={};stops=[];loaded=False;arrived=False;leg_index=0;station_done=False; b_count=0
    x=v=peak=0.;state=(0.,0.,0.);held=0;observed_legs=set()

    for tick,row in enumerate(rows):
        seq=tick+1;t=round(tick*dt,8);locked=case=="clear" or t>=HOLD_S
        query,reply=row["pt"];f=reply.split()
        require(row["seq"]==seq and query==pt_request(order,reg,seq,x,v,locked,spec["gross_kg"]) and
                len(f)==8 and f[:5]==["LWWEST1","C",order,str(seq),CARGO],"PT1 clock, order, register or sensor mismatch")
        require(all(abs(a-b)<1e-8 for a,b in zip(row["pt_state"],(x,v),strict=True)),"PT1 plant discontinuity")
        reason=f[5];leg=int(f[6]);cmd=int(f[7]);target=cmd/1000
        require(leg==leg_index and 0<=leg<len(spec["legs"]) and
                reason in ("RESTRAINT_OPEN","LOAD_ACCEPTED","GEAR_STOP","BRAKE_TO_STOP","TRAVEL","APPROACH","AT_WEST"),
                "Unexpected control stage")
        path=spec["legs"][leg];gear=path["gear"]
        def event(label):
            events.setdefault(label, dict(time_s=t,seq=seq,reason=reason,command_mps=target,progress_m=round(x,6)))
        if not locked:
            require(not loaded and cmd==0 and x==0 and v==0 and reason=="RESTRAINT_OPEN",
                    "Unrestrained order moved")
            held+=1;event("restraint_open")
        elif not loaded:
            require(reason=="LOAD_ACCEPTED" and cmd==0 and x==v==0,"Load accepted away from stopped dock")
            loaded=True;event("load_accepted")
        elif reason in ("TRAVEL","APPROACH"):
            require(not arrived and 0<gear*target<=path["cap_mps"]+1e-9 and gear*v>=-1e-12 and
                    x <= path["end_m"]+.007, "Motion outside registered gear or leg")
            observed_legs.add(leg)
        elif reason in ("GEAR_STOP","AT_WEST","BRAKE_TO_STOP"):
            require(cmd==0 and abs(x-path["end_m"])<=.0075,"Stop outside survey tolerance")
            if reason=="GEAR_STOP":
                require(abs(v)<.00051 and leg+1<len(spec["legs"]),"Gear changed while moving")
                stops.append(dict(time_s=t,seq=seq,leg=leg,measured_mps=round(v,6),error_mm=round(
                    1000*(x-path["end_m"]),3)))
                leg_index+=1
            if reason=="AT_WEST":
                require(abs(v)<.00051 and leg==len(spec["legs"])-1 and not arrived,"Invalid release at West")
                event("at_west");arrived=True
        else:raise ValueError("Unexpected load or stop transition")
        peak=max(peak,abs(v))
        if not station_done:
            bq,br=row["b"];b=br.split();b_count+=1
            require(all(abs(a-y)<1e-8 for a,y in zip(row["b_state"],state,strict=True)) and
                    bq==b_request(companion,source,seq,state),"Station sensor or plant history differs")
            require(len(b)==13 and b[:6]==["LWHANDOFF1","C",companion,str(seq),str(seq),source]
                    and b[12]==model_sha256() and b[7] in ("0","1") and b[10] in ("0","1"),
                    "Crossed or unbounded station reply")
            branch=b[6];push=float(b[8]);belt=float(b[11]);b_reason=b[9]
            require((push>0)==(b[7]=="1")== (branch=="TRANSFER") and (belt>0)==(b[10]=="1")==(
                branch=="CONVEY") and branch in ("WAIT","TRANSFER","SETTLE","CONVEY","COMPLETE"),
                "Station command and granted actuator disagree")
            if belt:
                require(state[0]>=.675 and state[2]<.06 and b_reason=="OUTFEED_DRIVE","B moved before pad clearance")
            if branch=="COMPLETE":
                require(state[0]>=1.12 and b_reason=="OUTBOUND_RECEIVED" and push==belt==0,
                        "Station released before arrival")
                station_done=True
                events["companion_received"]=dict(time_s=t,seq=seq,reason=b_reason,
                    progress_m=round(state[0],6),pt1_progress_m=round(x,6))
            state=b_step(state,br,dt)
        else:require("b" not in row,"Unexpected station response after completion")
        new_x,new_v=step_pt(x,v,cmd,ctrl)
        require(abs(new_v-v)/dt<=max(ctrl["service_brake_mps2"],ctrl["acceleration_mps2"])+1e-9,
                "Unbounded longitudinal velocity change")
        x,v=new_x,new_v
    require(loaded and arrived and station_done and observed_legs==set(range(len(spec["legs"]))) and
            len(stops)==len(spec["legs"])-1,"Missing measured gear or destination")
    if case=="restraint_hold":
        require(held==round(HOLD_S/dt) and events["companion_received"]["time_s"]<HOLD_S and
                events["companion_received"]["pt1_progress_m"]==0 and events["load_accepted"]["time_s"]==HOLD_S,
                "Independent task not completed during the PT1 hold")
    return dict(order_id=order,companion_order_id=companion,pt1_replies=len(rows),companion_replies=b_count,
                held_replies=held,events=events,gear_stops=stops,peak_mps=round(peak,6),
                arrival_error_mm=round(1000*(x-spec["length_m"]),3))


def read_rows(folder,case,native):
    journal=native["journals"][case];path=folder/(case+".jsonl.gz")
    require(journal["file"]==path.name and journal["sha256"]==sha(path),"Wire journal hash mismatch")
    with gzip.open(path,"rt",encoding="ascii") as stream:
        rows=[json.loads(line) for line in stream]
    require(len(rows)==journal["ticks"],"Truncated journal")
    return rows


def review(folder):
    native=read(folder/"native.json");spec=model();built=native["pt1_build"];b=read(factory_handoff.BUILD)
    require(native["schema"]=="loadwise-west-commissioning/1" and native["authority"]=="QNX" and
            native["guest_identity"]==read(PROOF)["guest_identity"]==b["guest_identity"] and
            native["owner_proof_sha256_lf"]==source_sha256(PROOF) and native["spec"]==spec and
            source_sha256(folder/"route.json")==source_sha256(ROUTE)==spec["route_sha256"] and
            built["model_sha256"]==registration(spec) and built["header_sha256"]==hashlib.sha256(header(spec)).hexdigest() and
            built["source_sha256_lf"]==source_sha256(SRC) and native["b_build_sha256_lf"]==source_sha256(factory_handoff.BUILD)
            and native["b_dock_trial_sha256_lf"]==source_sha256(B_STATION) and
            native["b_elf_sha256"]==b["guest_roundtrip_sha256"] and native["scope"]==SCOPE,
            "Controller, archive or plant registration differs")
    sources=("runtime/west_freight.py","runtime/west_freight.cpp","runtime/factory_handoff.cpp","runtime/rail_transfer.py")
    require(native["source_sha256_lf"]=={k:source_sha256(ROOT/k) for k in sources}
            and set(native["sessions"])==set(native["journals"])==set(CASES),"Acquisition source or trial register changed")
    expected={"old_model":(6,[]),"duplicate":(3,["LOAD_ACCEPTED"]),"wrong_order":(3,[]),
              "unknown_carton":(0,["WRONG_CARGO"]),"incorrect_gross":(0,["WRONG_MASS"]),
              "expired":(0,["STALE_INPUT"]),"no_lane":(0,["ROUTE_UNRESERVED"]),
              "closed_door":(0,["DOOR_CLOSED"]),"rolling_load":(0,["OFF_PICKUP"])}
    for name,(code,reasons) in expected.items():
        p=native["negative_probes"][name];decisions=[line.split() for line in p["responses"] if line.startswith("LWWEST1 C ")]
        require(p["exit"]==code and [f[5] for f in decisions]==reasons and all(f[7]=="0" for f in decisions),
                "Fault probe admitted motion")
    cases={key:inspect_case(key,read_rows(folder,key,native),native) for key in CASES}
    normal,held=(cases[k]["events"]["at_west"]["time_s"] for k in CASES)
    require(math.isclose(held-normal,HOLD_S,abs_tol=1e-8),"Clear and resumed travel differ")
    return dict(schema="loadwise-west-freight-review/1", run_id=native["run_id"],authority="QNX",
        guest_identity=native["guest_identity"],model_sha256=registration(spec),route_sha256=spec["route_sha256"],
        elf_sha256=built["elf_sha256"],companion_elf_sha256=native["b_elf_sha256"],carton_id=CARGO,
        carton_net_kg=spec["net_kg"],gross_kg=spec["gross_kg"],route_length_m=spec["length_m"],
        scope=SCOPE,cases=cases)


def negatives(folder):
    native=read(folder/"native.json");rows=read_rows(folder,"restraint_hold",native)
    mutations=[(0,"pt",1,"PT1","PT2"),(0,"pt",1,"RESTRAINT_OPEN","TRAVEL"),
               (0,"b",1,"DOCK_SETTLING","OUTBOUND_RECEIVED")]
    for i,stream,col,old,new in mutations:
        fixture=copy.deepcopy(rows)
        if stream=="b":fixture[i][stream][col]=fixture[i][stream][col].replace("WAIT","COMPLETE")
        f=fixture[i][stream][col];require(old in f,"Missing audit mutation");fixture[i][stream][col]=f.replace(old,new)
        try:inspect_case("restraint_hold",fixture,native)
        except ValueError:continue
        raise ValueError("Accepted tampered journal")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--out",type=Path,default=RESULT)
    parser.add_argument("--negative",action="store_true");a=parser.parse_args()
    report=review(a.out);require(read(a.out/"report.json")==report,"Published review differs from evidence")
    if a.negative:negatives(a.out)
    print(report["run_id"],[(k,v["pt1_replies"],v["companion_replies"],v["events"]["at_west"]["time_s"])
                            for k,v in report["cases"].items()])
