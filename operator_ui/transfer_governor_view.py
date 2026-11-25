"""Build the offline QNX transfer inspector from independently driven physical recordings."""
import argparse
from bisect import bisect_left
import gzip
import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "results/shoulder-transfer/native"
TEMPLATE = ROOT / "operator_ui/static/transfer_governor.html"
FIELDS = ("time", "command", "owner", "left", "right", "grip", "lift", "case_x",
          "case_z", "axle_x", "clearance", "pitch", "goal_x", "contact")
OWNERS = ("awaiting-first-command", "governor", "host-expiry-brake")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def rows(data):
    return [json.loads(line) for line in gzip.decompress(data).splitlines()]


def experiment(folder):
    native = json.loads((folder/"controller/native.json").read_bytes())
    motion = json.loads((folder/"motion/receipt.json").read_bytes())
    run = native["run_id"]
    require(run == motion["run_id"] and native["mode"] == "qnx" and motion["mode"] == "LIVE QNX",
            "Expected matching physical and native QNX sessions")
    require(native["ipc"] == "neutrino-msg" and native["governor_pid"] != native["intake_pid"]
            and native["guest_identity"]["system"] == "QNX", "Missing independent Neutrino processes")
    require(native["status"]=="completed" and native["downloaded_guest_elf_sha256"]==native["build"]["binary_sha256"],
            "Native capture or binary readback is incomplete")
    clamp_fault=folder.name=="clamp-open"
    blobs = {name:(folder/name).read_bytes() for name in (
        "motion/control.ndjson.gz","motion/contact-times.json.gz","authority.ndjson.gz","controller/exchange.jsonl.gz")}
    for name in ("control.ndjson.gz","contact-times.json.gz"):
        require(digest(blobs["motion/"+name]) == motion["files_sha256"][name],"Changed physical "+name)
    require(digest(blobs["controller/exchange.jsonl.gz"]) == native["exchange_sha256"],"Changed native exchange")
    controls = rows(blobs["motion/control.ndjson.gz"])
    events = rows(blobs["authority.ndjson.gz"])
    raw = {q["tick"]:q for q in rows(blobs["controller/exchange.jsonl.gz"])}
    approvals = {}
    for evt in events:
        if evt["event"] != "accepted":
            continue
        tick = evt["tick"]
        reply = raw[tick]["reply"]
        fields = reply.split()
        require(tick not in approvals and fields[:5] == ["LWXFER1","C",run,str(tick),str(native["lease_ms"])]
                and fields[5:7] == [evt["phase"],evt["reason"]],"Unbound QNX approval")
        torque,grip,lift,goal,_ = map(float,fields[7:])
        require((torque,grip,lift) == (evt["torque_nm"],evt["grip_fraction"],evt["lift_fraction"])
                and evt["deadline_ns"] - evt["source_sample_ns"] == native["lease_ms"] * 1_000_000,
                "Mismatched native effort, arm targets or lease")
        approvals[tick] = (reply,torque,grip,lift,goal)
    require(len(approvals) == motion["authority"]["accepted"], "Incomplete approval journal")
    hits=json.loads(gzip.decompress(blobs["motion/contact-times.json.gz"]))
    contact_sets=[]
    for selector in ("::pad_l::face","::pad_r::face","source_table::","receiver_table::receiver::support","ground::"):
        contact_sets.append({round(t,6) for k,times in hits.items() if "specimen::" in k and selector in k for t in times})
    journal=[]
    for i, c in enumerate(controls,1):
        t=round(c["time_s"],6)
        require(c["tick"] == i and abs(t-i*.01)<1e-7,"Nonmonotonic control observation")
        source=OWNERS.index(c["wheel_authority"])
        effort=[c["applied_efforts"][key] for key in ("left_drive","right_drive")]
        tick=c["command_tick"]
        if source==1:
            _,torque,grip,lift,goal=approvals[tick]
            applied_grip=0.0 if clamp_fault else grip
            require(0<tick<=i and effort==[torque,torque] and (applied_grip,lift)==(c["grip_fraction"],c["lift_fraction"])
                    and math.isclose(goal,c["axle_goal_m"],abs_tol=1e-12),"Native command did not produce the displayed actuation")
        else:
            require(tick is None and c["axle_goal_m"] is None,"Host fallback credited to the guest")
        mask=sum(1<<j for j,values in enumerate(contact_sets) if t in values)
        full=[t,tick,source,*effort,c["grip_fraction"],c["lift_fraction"],c["case_x_m"],c["case_xyz_m"][2],
              c["axle_x_m"],c["case_clearance_m"],c["pitch_deg"],c["axle_goal_m"],mask]
        require(len(full)==len(FIELDS) and all(v is None or math.isfinite(v) for v in full),"Non-finite plot value")
        journal.append([round(v,7) if isinstance(v,float) else v for v in full])
    require(len(journal)==motion["control_samples"],"Truncated plotted recording")
    markers=[]
    previous=None
    for i,row in enumerate(journal):
        phase=approvals[row[1]][0].split()[5] if row[2]==1 else None
        if phase and phase!=previous:
            markers.append(dict(kind="phase",name=phase,time_s=row[0],index=i))
        previous=phase
    fault={}
    ts=[r[0] for r in journal]
    for evt in events:
        if evt["event"] not in ("terminate_requested","lease_expired"):
            continue
        kind=evt["event"]
        at=min(len(journal)-1,bisect_left(ts,evt["time_s"]-1e-8))
        item=dict(kind=kind,name="Termination requested" if kind=="terminate_requested" else "Host command expired",
                  time_s=evt["time_s"],index=at,tick=evt["tick"])
        if kind=="lease_expired":
            item["age_host_ms"]=(evt["host_ns"]-evt["sample_ns"])/1e6
            require(item["age_host_ms"]>=native["lease_ms"] and all(r[2]==2 for r in journal[at:]),
                    "Displayed expiry does not latch the independent brake")
        else:
            item["axle_speed_mps"]=evt["axle_speed_mps"]
        fault[kind]=item
        markers.append(item)
    gates=motion["gates"]
    require((motion["status"]=="PASS")==all(gates.values()),"Delivery outcome disagrees with its declared gates")
    term=native.get("termination",{})
    killed=term.get("signal_exit")==0 and term.get("post_live")==[False,False]
    actual_fault=bool(motion["authority"]["fault"])
    require(actual_fault==(folder.name=="loss"),"Swapped experiment inputs")
    sources={k:digest(v) for k,v in blobs.items()}
    sources.update({k:digest((folder/k).read_bytes()) for k in ("motion/receipt.json","controller/native.json")})
    in_transit=[i for i,row in enumerate(controls) if row["phase"]=="TRANSPORT"]
    default=max(in_transit,key=lambda i:abs(controls[i]["axle_speed_mps"]),default=0)
    if "lease_expired" in fault:
        default=fault["lease_expired"]["index"]
    interlock=None
    if clamp_fault:
        proof_bytes=(folder/"interlock.json").read_bytes()
        interlock=json.loads(proof_bytes)
        tick=interlock["first_interlock_tick"]
        default=tick-1
        held=[s for s in journal if s[1] is not None and approvals[s[1]][0].split()[5:7]==["INTERLOCK","LOW_CLEARANCE"]]
        require(interlock["run_id"]==run and interlock["interlock_verified"]
                and interlock["motion_sha256"]==sources["motion/receipt.json"]
                and interlock["authority_sha256"]==sources["authority.ndjson.gz"]
                and interlock["controller_sha256"]==sources["controller/native.json"]
                and held[0][1]==tick and len(held)==interlock["held_command_count"]
                and len(held)==len(journal)-default and all(s[5]==0 for s in journal)
                and approvals[tick][2]==1 and interlock["terminal_source_contact_fraction"]==1.0,
                "Open-clamp findings do not match physical and native evidence")
        sources["interlock.json"]=digest(proof_bytes)
    return dict(run=run,source=folder.relative_to(ROOT).as_posix(),sources=sources,default=default,
                guest=native["guest_identity"],processes=[native["governor_pid"],native["intake_pid"]],
                elf=native["downloaded_guest_elf_sha256"],lease_ms=native["lease_ms"],
                completed=all(gates.values()),gates=gates,metrics=motion["metrics"],
                rate=motion["authority"]["measured_sim_per_wall"],intended_rate=motion["authority"]["intended_sim_per_wall"],
                fault=fault,interlock=interlock,terminated=killed,accepted=len(approvals),
                terminal_axle_speed_mps=controls[-1]["axle_speed_mps"],
                markers=sorted(markers,key=lambda m:m["time_s"]),samples=journal,
                commands={k:v[0] for k,v in approvals.items()})


def transfer_record():
    cases={name:experiment(SOURCE/name) for name in ("nominal","loss","clamp-open")}
    audit_file=SOURCE/"review.json"
    audit_bytes=audit_file.read_bytes()
    audit=json.loads(audit_bytes)
    for name in ("nominal","loss"):
        case=cases[name]
        result=audit[name]
        require(result["run_id"]==case["run"] and result["physical"]["gates"]==case["gates"]
                and result["physical"]["metrics"]==case["metrics"]
                and all(result["files_sha256"][key]==value for key,value in case["sources"].items())
                and result["fault_verified"]==case["terminated"],
                "Independent audit does not match the physical or fault record")
        case["audit"]=dict(file=audit_file.relative_to(ROOT).as_posix(),sha256=digest(audit_bytes),
                           fault_verified=result["fault_verified"])
    require(len({c["run"] for c in cases.values()})==len(cases),"Experiments must use independent trajectories")
    require(len({c["elf"] for c in cases.values()})==1,"Experiments used different governor builds")
    return dict(schema="loadwise-native-transfer-inspector/1",fields=FIELDS,owners=OWNERS,cases=cases)


def transfer_governor_view():
    template=TEMPLATE.read_text(encoding="utf8")
    require(template.count("__NATIVE_TRANSFER_DATA__")==1,"Missing inspector data slot")
    payload=json.dumps(transfer_record(),separators=(",",":"),ensure_ascii=True,allow_nan=False)
    return template.replace("__NATIVE_TRANSFER_DATA__",payload.replace("<","\\u003c"))


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--output",type=Path,help="Write a standalone inspection page to this path")
    args=ap.parse_args()
    if args.output:
        args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_text('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>QNX transfer inspector</title>'+transfer_governor_view()+'</html>',encoding="utf8")
    else:
        data=transfer_record()
        print(json.dumps({k:{p:c[p] for p in ("run","accepted","completed","terminated","fault")} for k,c in data["cases"].items()}))
