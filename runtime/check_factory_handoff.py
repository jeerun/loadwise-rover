"""Audit QNX receiving permits against the free cargo, station measurements and physical drives."""
import argparse
import copy
import csv
import gzip
import json
import math
from collections import Counter
from pathlib import Path
import subprocess

from gazebo_bridge.native_campaign import ensure, write_json
from runtime.factory_handoff import BUILD, HOST, ROOT, SOURCE, arrival_binding
from runtime.target_proof import sha
from scripts.provenance import source_sha256
from sim.endurance import model_sha256

CASES=("low","raised","misaligned","conveyor","occupied")
BASE=ROOT/"results/endurance-v2/shelf"


def same(a,b,tol=1e-9):
    return math.isclose(float(a),float(b),rel_tol=1e-10,abs_tol=tol)


def flag(x):
    ensure(str(x) in ("True","False","1","0"),"Invalid boolean")
    return str(x) in ("True","1")


def packet_join(seq,packet,row,frame,trial,native,initial,previous,support_ticks):
    s,c=packet["request"].split(),packet["reply"].split()
    session,arrival,model=trial["run_id"],trial["source_dock"]["run_id"],trial["model_sha256"]
    ensure(len(s)==18 and len(c)==13 and s[:5]==["LWHANDOFF1","S",session,str(seq),str(seq)] and
           c[:5]==["LWHANDOFF1","C",session,str(seq),str(seq)] and s[5:7]==[model,arrival] and
           c[5]==arrival and c[12]==model,"Unmatched QNX decision, configuration or source arrival")
    ensure(packet["seq"]==packet["tick"]==int(row["seq"])==frame["seq"]==seq and same(row["time_s"],frame["time_s"])
           and same(row["time_s"],(seq-1)*trial["sample_period_s"]) and packet["host_roundtrip_ms"]>0,
           "Broken physics-to-command sample or clock attribution")
    base,box=frame["poses"][0],frame["poses"][9]
    x,y=native["station"]["registered_dock_xy_m"]
    ensure(len(frame["poses"])==12 and all(len(p)==7 for p in frame["poses"]) and
           same(float(s[7]),math.hypot(base[0]-x,base[1]-y),2e-8)
           and same(s[7],row["dock_error_m"]) and same(s[8],abs(float(row["chassis_speed_mps"])))
           and same(s[9],float(row["deck_z_m"])-float(row["shelf_z_m"]))
           and same(s[13],initial[0]-box[0],2e-8) and same(s[13],row["progress_m"]) and
           all(same(a,b,2e-8) for a,b in zip(box[:3],(row["case_x_m"],row["case_y_m"],row["case_z_m"]))),
           "Native interlock did not receive the matching physical sample")
    ensure(flag(s[10])==flag(s[16])==(trial["case"]!="occupied") and flag(s[11])==flag(row["receiver_contact"])
           and flag(s[12])==flag(row["retained"]) and same(s[14],0.) and
           flag(s[15])==(float(row["pusher_q_m"])<.06) and flag(s[17])==(float(s[13])>=1.12),
           "Station occupancy, support or egress sensors differ")
    if flag(s[11]):
        support=float(row["solver_support_time_s"])
        ensure(0<=float(row["solver_time_s"])-support<=.05500000001 and round(1000*support) in support_ticks,
               "Native controller was told of support without a recent solver case-to-shelf contact")
    ensure(trial["receiver"]==native["kind"] and c[6]==row["phase"] and c[9]==row["reason"] and
           flag(c[7])==flag(row["permit"])==(c[6]=="TRANSFER") and same(c[8],row["target_mps"]) and
           flag(c[10])==flag(row["belt_permit"])==(c[6]=="CONVEY") and same(c[11],row["belt_mps"]) and
           same(c[8],.13 if flag(c[7]) else 0.) and same(c[11],.11 if flag(c[10]) else 0.),
           "Different native phase or actuator cap applied")
    if flag(c[7]):
        ensure(float(s[7])<=.12 and float(s[8])<=.04 and abs(float(s[9]))<=.012 and float(s[14])<=100.,
               "Pusher allowed outside the declared dock envelope")
    if flag(c[10]):
        ensure(trial["receiver"]=="conveyor" and flag(s[11]) and flag(s[15]) and flag(s[16]) and not flag(s[17]),
               "Belt powered before clearance or after downstream arrival")
    ensure(abs(float(row["force_n"]))<=180. and abs(float(row["belt_force_n"]))<=.22*30*9.81+1e-6,
           "Unbounded applied force")
    period=trial["sample_period_s"]
    if c[6] in ("COMPLETE","CONVEY") or c[9]=="WITHDRAW_PUSHER":
        expected=max(0.,previous-.35*period)
    else:
        expected=min(.97,previous+float(c[8])*period)
    ensure(same(expected,row["pusher_ref_m"]),"Physical servo setpoint ignored the QNX pusher permit")
    return float(row["pusher_ref_m"])


def read_trial(folder,build,negative,replay):
    trial=json.loads((folder/"trial.json").read_bytes())
    native=json.loads((folder/"receipt.json").read_bytes())
    ensure(trial["model_sha256"]==native["model_sha256"]==build["model_sha256"]==model_sha256()
           and trial["run_id"]==native["run_id"] and
           trial["source_dock"]["run_id"]==native["arrival_run_id"] and native["execution"]=="LIVE QNX" and
           native["guest_identity"]==build["guest_identity"] and native["guest_identity"]["system"]=="QNX" and
           native["guest_binary_sha256"]==build["guest_roundtrip_sha256"]==build["local_elf_sha256"] and
           native["handoff_deployment_sha256"]==sha(BUILD) and native["source_sha256_lf"]==build["source_sha256_lf"]
           and native["status"]=="passed" and native["process_exit"]==0 and native["guest_pid"]>1 and
           any(line.lstrip().startswith(str(native["guest_pid"])+" ") for line in native["pidin_threads"]),
           "Native executable, guest, process, vehicle or source arrival is unverified")
    source_dir=ROOT/trial["source_dock"]["directory"]
    category="near" if native["kind"]=="shelf" else "native"
    binding=arrival_binding(native["arrival_run_id"],native["kind"])
    ensure(native["station"]==binding and native["run_id"].startswith("handoff-"+binding["station_id"]+"-") and
           all(same(a,b) for a,b in zip(binding["registered_dock_xy_m"],trial["source_dock"]["registered_dock_xy_m"]))
           and source_dir.resolve().parent==(ROOT/"results/endurance-v2"/category).resolve() and
           all(sha(source_dir/key)==value for key,value in trial["source_dock"]["files"].items()) and
           all(sha(folder/key)==value for key,value in trial["files"].items()) and
           sha(folder/"exchange.ndjson.gz")==native["exchange_sha256"],"Altered source or recording")
    with gzip.open(folder/"exchange.ndjson.gz","rt") as f:
        packets=[json.loads(line) for line in f]
    with gzip.open(folder/"poses.json.gz","rt") as f:
        poses=json.load(f)
    with gzip.open(folder/"contacts.json.gz","rt") as f:
        journal=json.load(f)
    support_ticks={round(1000*e["sim_s"]) for e in journal["contacts"] if e["points"] and
                   {journal["entities"][str(e[k]["id"])] for k in ("collision1","collision2")}
                   =={"free_case::parcel::case","receiver::shelf::support"}}
    with (folder/"trace.csv").open(newline="") as f:
        rows=list(csv.DictReader(f))
    frames=poses["frames"]
    ensure(poses["run_id"]==trial["run_id"] and poses["source_run"]==trial["source_dock"]["run_id"]
           and poses["model_sha256"]==model_sha256() and poses["link_order"][9:]==["case","pusher","shelf"] and
           len(packets)==len(rows)==len(frames)==native["samples"]==trial["frames"] and len(rows)>1,"Selected trial is incomplete")
    initial=frames[0]["poses"][9]
    previous=0.
    for i,(p,r,f) in enumerate(zip(packets,rows,frames),1):
        previous=packet_join(i,p,r,f,trial,native,initial,previous,support_ticks)
    if replay:
        ref=subprocess.run([str(replay),native["run_id"],native["arrival_run_id"],native["kind"]],
                           input="".join(p["request"]+"\n" for p in packets),capture_output=True,text=True,
                           check=True,timeout=10)
        ensure(ref.stdout.splitlines()==[native["ready"]]+[p["reply"] for p in packets],"Host and QNX station decisions differ")
    rejected=[]
    if negative:
        for action in ("detached_case","wrong_origin","false_extension","replayed_command","false_outfeed"):
            p,r,f=copy.deepcopy((packets[0],rows[0],frames[0]))
            if action=="detached_case":
                f["poses"][9][0]+=.16
            elif action=="false_extension":
                r["pusher_ref_m"]=.40
            elif action=="false_outfeed":
                r["belt_permit"]=not flag(r["belt_permit"])
            else:
                fields=p["reply"].split()
                fields[5 if action=="wrong_origin" else 3]="2" if action=="replayed_command" else "another-arrival"
                p["reply"]=" ".join(fields)
            try:
                packet_join(1,p,r,f,trial,native,initial,0.,support_ticks)
            except ValueError:
                rejected.append(action)
            else:
                raise ValueError("Accepted corrupted native actuator witness: "+action)
    return dict(run_id=trial["run_id"],station_id=binding["station_id"],route_sha256=binding["route_sha256"],
                source_arrival=native["arrival_run_id"],guest_pid=native["guest_pid"],
                joined_decisions=len(rows),phases=dict(Counter(r["phase"] for r in rows)),
                reasons=dict(Counter(r["reason"] for r in rows)),physical_outcome=trial["status"],
                deposited=trial["transfer_completed"],first_complete_s=trial["first_complete_s"],
                final_box_progress_m=trial["last"]["progress_m"],final_empty_retreat_m=trial["last"]["retreat_m"],
                solver_shelf_contact_packets=trial["shelf_contact_events"],host_roundtrip_ms=native["roundtrip_ms"],
                native_sha256=sha(folder/"receipt.json"),physical_sha256=sha(folder/"trial.json"),negative_rejections=rejected)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--folder",type=Path,default=BASE)
    ap.add_argument("--case",choices=CASES)
    ap.add_argument("--negative",action="store_true")
    ap.add_argument("--check",action="store_true")
    ap.add_argument("--replay-host",action="store_true",help="Also run a built host reference against every raw native input")
    args=ap.parse_args()
    build=json.loads(BUILD.read_bytes())
    ensure(build["source_sha256_lf"]==source_sha256(SOURCE) and build["model_sha256"]==model_sha256()
           and build["fixture_exit"]==0,"Different interlock source, model or build")
    trials={k:read_trial(args.folder/k,build,args.negative,HOST if args.replay_host else None) for k in ([args.case] if args.case else CASES)}
    for k,t in trials.items():
        print(k,t["joined_decisions"],t["phases"],t["physical_outcome"])
    if not args.case:
        report=dict(schema="loadwise-station-interlock-audit/1",trials=trials,
                    guest_elf_sha256=build["guest_roundtrip_sha256"],deployment_sha256=sha(BUILD))
        dest=args.folder/"native-audit.json"
        if args.check:
            ensure(json.loads(dest.read_bytes())==report,"The native station audit differs from the recording")
        else:
            write_json(dest,report)


if __name__=="__main__":
    main()
