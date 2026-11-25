"""Produce the judge's 30-address, individually recorded pallet-rack desk."""
import argparse
import json
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID

from gazebo_bridge.shipping_matrix_world import RESULTS,plan
from operator_ui.export_pallet_truck import check as truck_receipt
from operator_ui.pallet_rack_record import ROOT,REVIEW,compressed,digest,read,record,require,script

PAGE=ROOT/"submission/Pallet-Rack.html"
STATIC=ROOT/"operator_ui/static"
LIB=ROOT/"operator_ui/vendor/three-r160/three.min.js"
PHOTO=("entry","carry","placed")


def relative(path):
    return "../"+path.relative_to(ROOT).as_posix()


def save_or_check(path,b,check):
    if check:require(path.is_file() and path.read_bytes()==b,"Regenerate "+str(path.relative_to(ROOT)))
    else:
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(b)


def build_records(slots,check=False):
    aggregate=read(RESULTS/"report.json")["cases"] if (RESULTS/"report.json").is_file() else {}
    for slot in slots:
        if slot in aggregate:stats=aggregate[slot]
        else:
            from gazebo_bridge.check_shipping_matrix import run
            stats=run(slot=slot)
        data=record(slot,stats)
        packed=compressed(data)
        output=script(slot,packed)
        folder=REVIEW/"slots"/slot
        receipt=dict(schema="loadwise-pallet-slot-resource/1",slot=slot,run=data["run"],world=data["world"],
                     elf=data["elf"],wire_sha256=data["wire_sha256"],poses_sha256=data["poses_sha256"],
                     script_sha256=digest(output),payload_sha256=digest(packed),samples=len(data["samples"]),
                     first=data["samples"][0][:2],last=data["samples"][-1][:2])
        save_or_check(folder/"replay.js",output,check)
        save_or_check(folder/"record.json",(json.dumps(receipt,indent=2)+"\n").encode(),check)
        print(slot,receipt["run"],receipt["samples"],"observations",len(output),"bytes",flush=True)


def assets():
    base=REVIEW.relative_to(ROOT).as_posix()
    return (base+"/rack.jpg",base+"/truck.js",base+"/slots/F-N2-L3-B5/reach.mp4",base+"/slots/F-N2-L3-B5/stability.png",*(
        f"{base}/slots/{slot}/{name}" for slot in plan()["conditions"] for name in ("replay.js",*(k+".jpg" for k in PHOTO))))


def check_stage_instance(camera,slot,seen):
    isolation=camera.get("stage_isolation",{})
    token=isolation.get("process_instance","")
    try:
        instance=UUID(token)
    except (ValueError,AttributeError,TypeError):
        raise ValueError("Missing dedicated optical process identity for "+slot) from None
    require(instance.version==4 and instance.hex==token and token not in seen and
            type(isolation.get("process_pid")) is int and isolation["process_pid"]>0 and
            isolation.get("slot")==slot and isolation.get("slots_in_process")==[slot] and
            isolation.get("carton_link_count")==30 and isolation.get("pallet_link_count")==30,
            "Optical stage was reused or bound to the wrong inventory for "+slot)
    seen.add(token)


def payload():
    from isaac_bridge.capture_pallet_rack import verify
    from operator_ui.pallet_rack_camera import payload as camera_rack
    p=plan()
    report=read(RESULTS/"report.json")
    isolation=read(REVIEW/"isolation.json")
    require(isolation.get("schema")=="loadwise-isolated-pallet-shutters/1" and
            isolation.get("addresses")==isolation.get("independent_capture_processes")==30 and
            isolation.get("shutters")==90 and set(isolation.get("cases",{}))==set(p["conditions"]) and
            set(isolation.get("rejected_controls",[]))=={"foreign_sku","extra_deposit"},
            "Run the independent carton and depth audit before exporting")
    require(report["plan_sha256"]==digest((RESULTS/"plan.json").read_bytes()) and set(report["cases"])==set(p["conditions"]),
            "Expected thirty independently audited native addresses")
    verify(SimpleNamespace(out=REVIEW,slots=None))
    rack=camera_rack()
    items={s["id"]:s for s in rack["slots"]}
    require(set(items)==set(p["conditions"]),"New pallet survey and native address book differ")
    verify(SimpleNamespace(out=REVIEW,slots=p["conditions"]))
    truck=truck_receipt()
    slots=[]
    stage_instances=set()
    for slot in p["conditions"]:
        folder=REVIEW/"slots"/slot
        rec=read(folder/"record.json")
        optic=read(folder/"camera.json")
        check_stage_instance(optic,slot,stage_instances)
        optical_audit=isolation["cases"][slot]
        require(optical_audit["camera_sha256"]==digest((folder/"camera.json").read_bytes()) and
                optical_audit["process_instance"]==optic["stage_isolation"]["process_instance"] and
                optical_audit["run_id"]==optic["run_id"],"Shutter audit refers to another capture: "+slot)
        trial=read(RESULTS/slot/"trial.json")
        stats=report["cases"][slot]
        require(rec["slot"]==stats["slot"]==trial["slot"]==optic["slot"]==slot and
                rec["run"]==stats["run_id"]==trial["run_id"]==optic["run_id"] and
                rec["world"]==stats["world_sha256"]==trial["world_sha256"]==optic["world_sha256"] and
                rec["elf"]==stats["control_elf_sha256"] and rec["poses_sha256"]==optic["poses_sha256"]==trial["files"]["poses.json.gz"] and
                rec["wire_sha256"]==trial["files"]["wire.json.gz"] and rec["script_sha256"]==digest((folder/"replay.js").read_bytes()),
                "Registered photos, browser geometry and actual native trial differ for "+slot)
        shots={}
        for key in PHOTO:
            exposure=optic["photos"][key]
            require(exposure["seq"]%2==1 and exposure["file"]==key+".jpg","Unregistered pickup shutter")
            depth=exposure.get("depth_file","")
            require(depth and Path(depth).name==depth and (folder/depth).is_file() and
                    digest((folder/depth).read_bytes())==exposure.get("depth_sha256")==optical_audit["shutters"][key]["depth_sha256"] and
                    exposure["sha256"]==optical_audit["shutters"][key]["rgb_sha256"],
                    "Missing or changed optical depth for "+slot+"/"+key)
            shots[key]=dict(exposure,url=relative(folder/exposure["file"]))
        short={k:stats[k] for k in ("transferred","samples","carton_mass_kg","pallet_mass_kg","measured_horizontal_travel_m",
                                     "source_bottom_m","original_board_top_m","board_level","truck_mass_kg","maximum_mast_travel_m")}
        if stats["transferred"]:
            short.update({k:stats[k] for k in ("receiver_center_error_m","postrelease_chassis_withdrawal_m",
                         "minimum_loaded_wheel_contact_count","minimum_rack_clearance_while_lowering_m")})
        film=optic.get("film")
        stability=None
        require(bool(film)==(slot=="F-N2-L3-B5"),"Unexpected primary movie address")
        if film:
            require(film["fps"]==25 and film["playback_rate"]==4 and film["seq"]==list(range(1,film["seq"][-1]+1,8)) and
                    film["file"]=="reach.mp4" and film["sha256"]==digest((folder/film["file"]).read_bytes()),
                    "Unregistered movie sample sequence")
            film=dict(film,url=relative(folder/film["file"]))
            chart=folder/"stability.png"
            png=chart.read_bytes()
            require(png[:8]==bytes.fromhex("89504e470d0a1a0a") and int.from_bytes(png[16:20],"big")>=1600 and
                    int.from_bytes(png[20:24],"big")>=900,"Missing full-resolution wheel and fork-height figure")
            stability=dict(url=relative(chart),sha256=digest(png),run=rec["run"],seq=shots["carry"]["seq"],
                           traceSha256=trial["files"]["trace.csv"])
        slots.append(dict(items[slot],run=rec["run"],world=rec["world"],elf=rec["elf"],photos=shots,film=film,stability=stability,summary=short,
                          dataPath=relative(folder/"replay.js"),dataSha256=rec["payload_sha256"],
                          wireSha256=rec["wire_sha256"],posesSha256=rec["poses_sha256"]))
    require(len({s["run"] for s in slots})==len({s["world"] for s in slots})==30,"Shared independent trial identities")
    return dict(schema="loadwise-pallet-rack-desk/1",slots=slots,photo=relative(REVIEW/"rack.jpg"),
                photoSha256=rack["photo_sha256"],truck=relative(REVIEW/"truck.js"),truckSha256=truck["payload_sha256"],
                model=p["model_id"],reportSha256=digest((RESULTS/"report.json").read_bytes()),
                planSha256=report["plan_sha256"],isolationSha256=digest((REVIEW/"isolation.json").read_bytes()),
                w=rack["w"],h=rack["h"])


def render():
    html=(STATIC/"pallet_rack.html").read_text(encoding="utf8")
    index=json.dumps(payload(),separators=(",",":"),allow_nan=False).replace("<","\\u003c")
    for marker,value in (("INDEX",index),("THREE",LIB.read_text(encoding="utf8")),
                         ("ORBIT",(STATIC/"pallet_rack_orbit.js").read_text(encoding="utf8")),
                         ("DESK",(STATIC/"pallet_rack_viewer.js").read_text(encoding="utf8"))):
        require(html.count("@@"+marker+"@@")==1,"Missing "+marker)
        html=html.replace("@@"+marker+"@@",value)
    return html.encode()


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check",action="store_true")
    parser.add_argument("--records",nargs="*",help="build or verify lazy replay files for the named slots (default all)")
    parser.add_argument("--out",default=PAGE,type=Path)
    args=parser.parse_args()
    if args.records is not None:build_records(args.records or plan()["conditions"],args.check)
    else:
        b=render()
        save_or_check(args.out,b,args.check)
        print(args.out.name,len(b),"bytes",digest(b))
