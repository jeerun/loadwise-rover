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
from operator_ui.scout_finish_review import finish_review
from gazebo_bridge.crossing_contacts import decode
from runtime.check_scout_qnx import parse_command
from runtime.scout_pivot_qnx import read,rows,require
from runtime.target_proof import sha

RET=ROOT/"results/industrial-retention"
STEPS=ROOT/"results/industrial-steps"
PUSH=ROOT/"results/industrial-push-off"
HOP=ROOT/"results/industrial-linear-hop"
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
        if kind=="hop":
            return [r["time_s"],r["seq"],t["pitch_deg"],t["minimum_collider_z_m"],t["phase"],t["slider_m"],
                    t["slider_force_n"],t["mechanical_power_w"],r["poses"]]
        return [r["time_s"],r["seq"],t["pitch_deg"],r["poses"]]
    return dict(kind=kind,run_id=receipt["run_id"],step_s=receipt["step_s"],model=receipt["model"],links=links,producer=producer,
                geometry=geometry["links"],frames=[sample(r) for r in frames],summary=receipt.get("summary",receipt.get("outcome")),
                gates=receipt["gates"] if kind not in ("push","hop") else {k:receipt["outcome"][k] for k in ("whole_machine_airborne","terminal_balance")},
                source=folder.relative_to(ROOT).as_posix(),receipt_sha256=sha(folder/"receipt.json"))

def flight_trace(folder,trial):
    """Join every 500 Hz geometric clearance sample with intervening solver contacts."""
    receipt=read(folder/"receipt.json")
    for name in ("contact-packets.json.gz","control.ndjson.gz"):
        require(receipt["recorded_sha256"][name]==sha(folder/name),"Changed flight contact or command bytes")
    dt=trial["step_s"]
    at_tick={}
    for packet in read_gzip(folder/"contact-packets.json.gz"):
        for hit in decode(base64.b64decode(packet,validate=True)):
            if not hit["points"]:continue
            names=[hit[k]["name"] for k in ("collision1","collision2")]
            if not any("ground::" in k for k in names) or not any("balance_scout::" in k for k in names):continue
            tag=next(k for k in names if "balance_scout::" in k)
            tags={"::left::tire":1,"::right::tire":2,"::left_foot::shoe":4,"::right_foot::shoe":8}
            bit=next((value for k,value in tags.items() if tag.endswith(k)),16)
            tick=round(hit["sim_s"]/dt);at_tick[tick]=at_tick.get(tick,0)|bit
    signal=[]
    for obs in rows(folder/"control.ndjson.gz"):
        t=obs["t"]
        n=round(t/dt)
        flags=0
        for tick in range(n-round(.002/dt)+1,n+1):flags|=at_tick.get(tick,0)
        signal.append([t,obs["minimum_collider_z_m"],flags])
    require(len(signal)==receipt["control_samples"] and all(abs(r[0]-.002*(i+1))<1e-8 for i,r in enumerate(signal)),
            "Incomplete full-machine clearance timeline")
    for a,b in trial["summary"]["full_vehicle_airborne_intervals_s"]:
        require(all(r[1]>.002 and r[2]==0 for r in signal if a+1e-8<r[0]<=b),"Registered flight includes ground contact")
    return signal

def read_gzip(path):
    return json.loads(gzip.decompress(path.read_bytes()))

def native_hop():
    """Associate wheel commands shown in the desk with the measured tire torques."""
    folder=HOP/"native"
    motion=folder/"motion"
    proof=read(folder/"review.json")
    guest=read(folder/"native.json")
    require(guest["status"]=="completed" and guest["run_id"]==proof["run_id"] and
            proof["native_sha256"]==sha(folder/"native.json") and
            guest["wire_sha256"]==sha(folder/"exchange.jsonl.gz") and
            guest["motion_sha256"]==sha(motion/"receipt.json") and
            guest["build"]["binary_sha256"]==guest["guest_readback_sha256"],
            "Linear-foot native evidence does not match its verified motion")
    trial=record(motion,dict(run_id=guest["run_id"],receipt_sha256=guest["motion_sha256"]),"hop","LIVE QNX")
    receipt=read(motion/"receipt.json")
    require(sha(motion/"wheel-applications.ndjson.gz")==receipt["recorded_sha256"]["wheel-applications.ndjson.gz"],
            "Linear-foot wheel actuation changed")
    wire=rows(folder/"exchange.jsonl.gz")
    applied=rows(motion/"wheel-applications.ndjson.gz")
    require(len(wire)==len(applied)==int(guest["guest_stats"]["ipc_samples"])==proof["paired_wheel_decisions"],
            "Native sample count differs from the applied wheel commands")
    wheel=[]
    for index,(packet,action) in enumerate(zip(wire,applied,strict=True),1):
        command=parse_command(packet["reply"])
        torque=command["wheel_torque_nm"]
        require(command["tick"]==packet["tick"]==action["tick"]==index and
                torque==action["left_drive_nm"]==action["right_drive_nm"] and
                abs(action["t"]-.01*index)<1e-8,"Native wheel output lost its physics sample")
        wheel.append([action["t"],torque,action["tire_gap_m"]>.002])
    require(all(torque==0 for _,torque,coast in wheel if coast) and
            sum(1 for _,_,coast in wheel if coast)==proof["native_airborne_coast_samples"],
            "Invalid native coasting record")
    trial["signal"]=flight_trace(motion,trial)
    trial["wheel"]=wheel
    trial["native"]=dict(owner="QNX 8.0 · wheel torque",commands=len(wheel),coast=proof["native_airborne_coast_samples"],
                         rtt_p50_ms=sorted(p["host_roundtrip_ns"] for p in wire)[(len(wire)-1)//2]/1e6,
                         receipt_sha256=sha(folder/"native.json"))
    return trial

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
    hop=read(HOP/"review.json")
    for key,report in hop["trials"].items():
        folder=HOP/key
        trial=record(folder,report,"hop")
        trial["signal"]=flight_trace(folder,trial)
        trials["hop-"+key]=trial
    trials["hop-qnx"]=native_hop()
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
    linear=read_gzip(HOP/"production-mechanism.json.gz")
    source=HOP/"active-1ms"
    require(linear["source_geometry_sha256"]==sha(source/"geometry.json") and
            linear["source_world_sha256"]==sha(source/"world.sdf") and
            linear["source_poses_sha256"]==sha(source/"frames.ndjson.gz"),
            "Linear-foot hardware finish is registered to another plant")
    for tr in trials.values():
        if tr["kind"]=="hop":
            require(tr["model"]==linear["model_id"] and
                    {l["name"]:[v["name"] for v in l["visuals"]] for l in tr["geometry"] if l["name"]!="floor"}==linear["replaces"] and
                    read(ROOT/tr["source"]/"geometry.json")["links"]==read(source/"geometry.json")["links"],
                    "Articulated finish does not match the selected linear-foot world")
    data=dict(schema="loadwise-recovery-desk/1",mode="RECORDED REPLAY",trials=trials,plan=plan,
              steps_plan=read(STEPS/"plan.json"),optical_surfaces={k:[v["name"] for v in baseline[k]] for k in sorted(ids)},
              sources={p.relative_to(ROOT).as_posix():sha(p) for p in (RET/"review.json",STEPS/"review.json",PUSH/"review.json",HOP/"review.json",ART/"mechanism.json.gz")})
    vendor=ROOT/"operator_ui/vendor/three-r160"
    data["cameras"]={}
    photos=[]
    for tag,base,filename,case in (("recovery",RET,"recovery-camera.json","active-1ms"),("apex",HOP,"apex-camera.json","hop-active-1ms")):
        require((base/filename).is_file(),"Missing the registered "+tag+" camera receipt")
        photo=read(base/filename)
        image=(base/photo["file"]).read_bytes()
        hero=trials[case]
        frame=hero["frames"][photo["seq"]-1]
        require(photo["run_id"]==hero["run_id"] and abs(photo["time_s"]-frame[0])<1e-9 and
                photo["mode"]=="HOST REFERENCE" and photo["sha256"]==digest(image) and
                (photo["width"],photo["height"])==(3840,2160) and photo["pose_sha256"]==digest(compact(frame[-1])),
                "UHD photograph does not match the actual physical sample")
        data["cameras"][case]={k:photo[k] for k in ("file","run_id","seq","time_s","width","height","sha256","renderer")}
        data["cameras"][case]["id"]="photo-"+tag
        photos.append(f'<script type="application/octet-stream" id="photo-{tag}">{packed(image)}</script>')
        upgraded=HOP/"production/production-camera.json"
        if tag=="apex":
            require(upgraded.is_file(),"Missing the registered production camera receipt")
            production=read(upgraded)
            require(all(production[k]==photo[k] for k in ("run_id","seq","time_s","pose_sha256","width","height")) and
                    production["mechanism_sha256"]==sha(HOP/"production-mechanism.json.gz") and
                    production["sequence"]["frames"]==photo["sequence"]["frames"],"Revised production plates differ from the source poses")
            photo=production
            base=upgraded.parent
            data["cameras"][case].update(id="photo-production-apex",sha256=photo["sha256"],file=photo["file"])
        if "sequence" in photo:
            seq=photo["sequence"]
            strip=(base/seq["file"]).read_bytes()
            require(digest(strip)==seq["sha256"] and seq["width"]==3840 and seq["height"]==720
                    and len(seq["frames"])==3,"Different action strip")
            for row in seq["frames"]:
                sample=hero["frames"][row["seq"]-1]
                require(abs(sample[0]-row["time_s"])<1e-9 and digest(compact(sample[-1]))==row["pose_sha256"],
                        "Action strip contains a different physical pose")
            data["cameras"][case]["sequence"]=dict(id="strip-"+tag,sha256=seq["sha256"],
                         frames=[{k:v[k] for k in ("seq","time_s")} for v in seq["frames"]])
            photos.append(f'<script type="application/octet-stream" id="strip-{tag}">{packed(strip)}</script>')
    data["camera"]=data["cameras"].get("active-1ms")
    from isaac_bridge.capture_self_right import verify as verify_self_right
    film_folder=RET/"motion"
    movie=verify_self_right(film_folder)
    data["self_right_film"]={k:movie[k] for k in ("run_id","width","height","frame_count","fps","sha256","events_s")}
    data["self_right_film"]["floor_contact_bits"]=[f["floor_contact_bits"] for f in movie["frames"]]
    film_bytes=(film_folder/movie["file"]).read_bytes()
    photos.append(f'<script type="application/octet-stream" id="selfRightFile">{packed(film_bytes)}</script>')
    finish_root=ROOT/"assets/factory-optics/rover-finish-v1"
    data["surface_spec"]=read(finish_root/"materials.json")
    require(set(data["surface_spec"]["bindings"])<=set(linear["materials"]),"Surface finish bound to an unknown part")
    for kind,profile in data["surface_spec"]["finishes"].items():
        for role in ("normal","roughness"):
            item=profile[role];file=finish_root/item["file"]
            require(file.parent==finish_root and sha(file)==item["sha256"],"Frozen Scout texture changed")
            photos.append(f'<script type="application/octet-stream" id="finish-{kind}-{role}">{packed(file.read_bytes())}</script>')
    assets={"records":compact(data),"mesh":compact(mechanism),"linearMesh":compact(linear),"threeSource":(vendor/"three.min.js").read_bytes()}
    html=(STATIC/"recovery.html").read_text("utf8")
    values={f"<!-- {k} -->":packed(gzip.compress(v,compresslevel=6,mtime=0)) for k,v in assets.items()}
    for tag,filename in (("concreteAlbedo","concrete_floor_02_diff_1k.jpg"),("concreteNormal","concrete_floor_02_nor_gl_1k.jpg")):
        tex=(ROOT/"assets/factory-optics"/filename).read_bytes()
        photos.append(f'<script type="application/octet-stream" id="{tag}">{packed(tex)}</script>')
    values.update({"/* STYLE */":(STATIC/"recovery.css").read_text("utf8"),"<!-- PHOTOS -->":"".join(photos),"<!-- HDR -->":packed((ROOT/"assets/factory-optics/machine_shop_01_1k.hdr").read_bytes()),
                   "/* APP */":"\n".join([factory_hdr_loader()]+[(STATIC/k).read_text("utf8") for k in
                                    ("factory_shop_light.js","factory_gripper_mechanism.js","recovery_finishes.js","recovery_stage.js","recovery.js")]),
                   "<!-- THREE LICENSE -->":"<!-- "+(vendor/"LICENSE").read_text("utf8")+" -->"})
    values['<!-- FINISH REVIEW -->']=finish_review(HOP)
    for tag,value in values.items():
        require(html.count(tag)==1,"Template field missing: "+tag)
        html=html.replace(tag,value)
    return html.encode("utf8")

def comparable(data):
    import re
    def normalize(match):
        return match[1]+digest(gzip.decompress(base64.b64decode(match[2],validate=True))).encode()
    return re.sub(rb'(<script type="application/octet-stream" id="(?:records|mesh|linearMesh|threeSource)">)([A-Za-z0-9+/=]+)',normalize,data)

if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out",type=Path,default=OUTPUT)
    cli.add_argument("--check",action="store_true")
    args=cli.parse_args();data=build()
    if args.check:require(comparable(data)==comparable(args.out.read_bytes()),"Regenerate the recovery review")
    else:args.out.write_bytes(data)
    print(f"{args.out.name} | warehouse recovery and threshold replay | {len(data):,} bytes")
