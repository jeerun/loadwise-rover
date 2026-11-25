"""Package recorded industrial impact and threshold trials for an offline review."""
import argparse
import base64
import gzip
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from operator_ui.export_endurance import STATIC,factory_hdr_loader
from runtime.scout_pivot_qnx import read,rows,require
from runtime.target_proof import sha

RET=ROOT/"results/industrial-retention"
STEPS=ROOT/"results/industrial-steps"
PUSH=ROOT/"results/industrial-push-off"
ART=ROOT/"results/scout-industrial-grip"
OUTPUT=ROOT/"submission/Recovery.html"

def packed(raw):
    return base64.b64encode(raw).decode("ascii")

def compact(doc):
    return json.dumps(doc,separators=(",",":"),allow_nan=False).encode("utf8")

def digest(data):
    return hashlib.sha256(data).hexdigest()

def record(folder,summary,kind,producer="HOST REFERENCE"):
    receipt=read(folder/"receipt.json")
    require(sha(folder/"receipt.json")==summary["receipt_sha256"],"Unregistered trial receipt")
    require(receipt["mode"]==producer and receipt["run_id"]==summary["run_id"],"Invalid producer or run")
    for filename in ("geometry.json","frames.ndjson.gz","world.sdf"):
        require(sha(folder/filename)==receipt["recorded_sha256"][filename],"Altered physical source "+filename)
    geometry=read(folder/"geometry.json")
    require(geometry["world_sha256"]==sha(folder/"world.sdf"),"Geometry does not match solved world")
    frames=rows(folder/"frames.ndjson.gz")
    links=frames[0]["links"]
    require(all(r["seq"]==i and r["session_id"]==receipt["run_id"] and r["links"]==links and
                len(r["poses"])==len(links) for i,r in enumerate(frames,1)),"Unmatched physical pose")
    def sample(r):
        t=r["telemetry"]
        if kind=="impact":
            return [r["time_s"],r["seq"],t["pitch_deg"],t["minimum_case_ground_m"],t["phase"],t["strut_angles_rad"][0],
                    t["strut_angles_rad"][1],t["wheel_torque_nm"],t["cart_vx_mps"],r["poses"]]
        if kind=="push":
            return [r["time_s"],r["seq"],t["pitch_deg"],t["min_tire_gap_m"],t["min_strut_gap_m"],t["peak_strut_nm"],
                    t["peak_shaft_w"],t["command_angle_rad"],r["poses"]]
        return [r["time_s"],r["seq"],t["pitch_deg"],r["poses"]]
    return dict(kind=kind,run_id=receipt["run_id"],step_s=receipt["step_s"],model=receipt["model"],links=links,producer=producer,
                geometry=geometry["links"],frames=[sample(r) for r in frames],summary=receipt.get("summary",receipt.get("outcome")),
                gates=receipt["gates"] if kind!="push" else {k:receipt["outcome"][k] for k in ("whole_machine_airborne","terminal_balance")},
                source=folder.relative_to(ROOT).as_posix(),receipt_sha256=sha(folder/"receipt.json"))

def build():
    review=read(RET/"review.json")
    trials={}
    for key,item in review["trials"].items():
        trials[key]=record(RET/key,item,"impact")
    ablation=RET/"contact-ablation"
    loss=read(ablation/"receipt.json")
    require(loss["keeper"]=="contact-ablation" and not loss["gates"]["contained"] and
            loss["summary"]["case_floor_contact_steps"]>0,"Unconfirmed crate-loss negative control")
    trials["contact-ablation"]=record(ablation,dict(run_id=loss["run_id"],receipt_sha256=sha(ablation/"receipt.json")),"impact")
    plan=read(RET/"plan.json")
    steps=read(STEPS/"review.json")
    qnx_path=STEPS/"native-10mm"
    proof=read(qnx_path/"review.json")
    guest=read(qnx_path/"native.json")
    motion=qnx_path/"motion"
    require(proof["mode"]=="RECORDED REPLAY" and proof["run_id"]==guest["run_id"] and
            proof["native_receipt_sha256"]==sha(qnx_path/"native.json") and
            proof["pose_sha256"]==sha(motion/"frames.ndjson.gz") and
            proof["commands"]==proof["matched_both_wheels"]==proof["cpp_replay_equal"]==2300 and
            proof["commands"]==guest["guest_ipc"]["samples"] and guest["status"]=="completed",
            "QNX threshold replay differs from the verified physical session")
    q=record(motion,dict(run_id=proof["run_id"],receipt_sha256=guest["artifact_sha256"]["motion/receipt.json"]),"steps","LIVE QNX")
    require(len(proof["frames"])==len(q["frames"]) and all(
        round(r["t"]/.04)==f[1] and abs(r["t"]-f[0])<1e-9 for r,f in zip(proof["frames"],q["frames"],strict=True)),
        "Native terrain samples differ")
    q.update(route=proof["frames"],profile=proof["profile_xz_m"],native=dict(commands=proof["commands"],
             owner=proof["decision_owner"],rtt_p50_ms=proof["host_roundtrip_ms"]["p50"],receipt_sha256=proof["native_receipt_sha256"]))
    trials["native-10mm"]=q
    for key,route in steps["routes"].items():
        trial=record(STEPS/key,steps["trials"][key],"steps")
        require(len(route["frames"])==len(trial["frames"]) and all(abs(row["t"]-f[0])<1e-9 for row,f in
                zip(route["frames"],trial["frames"],strict=True)),"Threshold elevation and link poses differ")
        trial.update(route=route["frames"],profile=route["profile_xz_m"])
        trials[key]=trial
    push=read(PUSH/"review.json")
    for key,trial in push["trials"].items():
        trials["push-"+key]=record(PUSH/key,trial,"push")
    optical=read(ART/"native/motion/geometry.json")
    mechanism=json.loads(gzip.decompress((ART/"mechanism.json.gz").read_bytes()))
    require(mechanism["source_geometry_sha256"]==sha(ART/"native/motion/geometry.json") and
            mechanism["source_world_sha256"]==optical["world_sha256"],"Industrial optical source changed")
    baseline={l["name"]:l["visuals"] for l in optical["links"]}
    common=set.intersection(*(set(r["links"]) for r in trials.values()))
    # The larger impact build mounts its case in a different cradle. Retain the
    # shared physical robot surfaces only. Incoming cart, feet, specimen and
    # new retainer panels are always displayed from their solved-world geometry.
    ids={k for k in common if k not in ("specimen","floor") and k in baseline}
    for t in trials.values():
        actual={l["name"]:l["visuals"] for l in t["geometry"]}
        for k in ids:
            require(all(v in actual[k] for v in baseline[k]),"Optical mount differs from recorded geometry: "+k)
    mechanism["instances"]=[x for x in mechanism["instances"] if x["link"] in ids]
    data=dict(schema="loadwise-recovery-desk/1",mode="RECORDED REPLAY",trials=trials,plan=plan,
              steps_plan=read(STEPS/"plan.json"),optical_surfaces={k:[v["name"] for v in baseline[k]] for k in sorted(ids)},
              sources={p.relative_to(ROOT).as_posix():sha(p) for p in (RET/"review.json",STEPS/"review.json",PUSH/"review.json",ART/"mechanism.json.gz")})
    vendor=ROOT/"operator_ui/vendor/three-r160"
    data["camera"]=None
    image=b""
    if (RET/"recovery-camera.json").is_file():
        photo=read(RET/"recovery-camera.json")
        image=(RET/photo["file"]).read_bytes()
        hero=trials["active-1ms"]
        frame=hero["frames"][photo["seq"]-1]
        require(photo["run_id"]==hero["run_id"] and photo["time_s"]==frame[0] and
                photo["mode"]=="HOST REFERENCE" and photo["sha256"]==digest(image) and
                (photo["width"],photo["height"])==(3840,2160) and photo["pose_sha256"]==digest(compact(frame[-1])),
                "Recovery photograph does not match the actual physical sample")
        data["camera"]={k:photo[k] for k in ("file","run_id","seq","time_s","width","height","sha256","renderer")}
    assets={"records":compact(data),"mesh":compact(mechanism),"threeSource":(vendor/"three.min.js").read_bytes()}
    html=(STATIC/"recovery.html").read_text("utf8")
    values={f"<!-- {k} -->":packed(gzip.compress(v,compresslevel=6,mtime=0)) for k,v in assets.items()}
    values.update({"/* STYLE */":(STATIC/"recovery.css").read_text("utf8"),"<!-- PHOTO -->":packed(image),"<!-- HDR -->":packed((ROOT/"assets/factory-optics/machine_shop_01_1k.hdr").read_bytes()),
                   "/* APP */":"\n".join([factory_hdr_loader()]+[(STATIC/k).read_text("utf8") for k in
                                    ("factory_shop_light.js","factory_gripper_mechanism.js","recovery_stage.js","recovery.js")]),
                   "<!-- THREE LICENSE -->":"<!-- "+(vendor/"LICENSE").read_text("utf8")+" -->"})
    for tag,value in values.items():
        require(html.count(tag)==1,"Template field missing: "+tag)
        html=html.replace(tag,value)
    return html.encode("utf8")

def comparable(data):
    import re
    def normalize(match):
        return match[1]+digest(gzip.decompress(base64.b64decode(match[2],validate=True))).encode()
    return re.sub(rb'(<script type="application/octet-stream" id="(?:records|mesh|threeSource)">)([A-Za-z0-9+/=]+)',normalize,data)

if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out",type=Path,default=OUTPUT)
    cli.add_argument("--check",action="store_true")
    args=cli.parse_args();data=build()
    if args.check:require(comparable(data)==comparable(args.out.read_bytes()),"Regenerate the recovery review")
    else:args.out.write_bytes(data)
    print(f"{args.out.name} | warehouse recovery and threshold replay | {len(data):,} bytes")
