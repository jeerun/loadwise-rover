"""Publish the surveyed carton inventory and the independent wheeled forklift recordings."""
import argparse
import csv
import gzip
import hashlib
import json
from pathlib import Path

from isaac_bridge.capture_mobile_shipping import FPS,verify as camera_verify
from operator_ui.export_rack_camera import payload as rack_payload

ROOT=Path(__file__).resolve().parents[1]
RAW=ROOT/"results/endurance-v2/shipping-mobile-pick"
OPTICS=ROOT/"results/endurance-review/shipping-mobile-pick"
PALLET_RAW=ROOT/"results/endurance-v2/shipping-pallet-pick"
PALLET_OPTICS=ROOT/"results/endurance-review/shipping-pallet-pick"
PAGE=ROOT/"submission/Shipping-Forklift.html"
TEMPLATE=ROOT/"operator_ui/static/mobile_shipping.html"
PHOTOGRAPHED=("native","native-east")
NATIVE=(*PHOTOGRAPHED,"native-flat","native-upper","native-blocked")
COLUMNS=("seq","t","phase","x","y","speed","mast","bottom","drive","lift","left","right","donor","receiver","wheels","wire","cartonY","palletBottom","palletY","cartonOnPallet")


def read(path):
    return json.loads(path.read_bytes())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(condition,why):
    if not condition:
        raise ValueError(why)


def assets():
    folders=(*(OPTICS/key for key in PHOTOGRAPHED),PALLET_OPTICS/"native")
    return tuple((folder/file).relative_to(ROOT).as_posix() for folder in folders for file in ("forklift.jpg","pickup.mp4"))


def recorded_case(name,stats):
    intact=name in ("pallet","bare")
    raw=PALLET_RAW if intact else RAW
    run_folder={"pallet":"native","bare":"native-bare"}.get(name,name)
    folder=raw/run_folder
    prefix="LWPP1" if intact else "LWMP1"
    trial,guest=read(folder/"trial.json"),read(folder/"native.json")
    require(trial["mode"]==guest["mode"]=="QNX" and guest["status"]=="complete" and
            trial["run_id"]==guest["run_id"]==stats["run_id"] and trial["slot"]==stats["slot"] and
            trial["world_sha256"]==guest["world_sha256"]==stats["world_sha256"]==sha(folder/"world.sdf") and
            guest["guest_elf_sha256"]==stats["control_elf_sha256"],"Native source or model changed")
    for file in ("trace.csv","wire.json.gz","poses.json.gz","actuation.json.gz","native.json"):
        require(trial["files"][file]==sha(folder/file),f"Changed physical recording {name}/{file}")
    wire=json.loads(gzip.decompress((folder/"wire.json.gz").read_bytes()))
    poses=json.loads(gzip.decompress((folder/"poses.json.gz").read_bytes()))
    actuation=json.loads(gzip.decompress((folder/"actuation.json.gz").read_bytes()))["rows"]
    with (folder/"trace.csv").open(encoding="utf8",newline="") as source:
        trace=list(csv.DictReader(source))
    require(len(wire)==len(trace)==len(poses["frames"])==stats["samples"]==trial["samples"] and
            poses["run_id"]==trial["run_id"],"Different time series")
    stride=round(1/(trial["control_s"]*FPS))
    require(abs(stride*FPS*trial["control_s"]-1)<1e-9,"Nonintegral camera sample stride")
    frames=[]
    radius=read(raw/"plan.json")["wheel_radius_m"]
    for i in range(0,len(wire),stride):
        msg,row,pose=wire[i],trace[i],poses["frames"][i]
        seq,t=int(row["seq"]),float(row["time_s"])
        obs,cmd=msg["request"].split(),msg["command"].split()
        require(seq==i+1==msg["seq"]==pose["seq"] and t==pose["time_s"] and
                obs[:4]==[prefix,trial["run_id"],trial["world_sha256"],str(seq)] and
                float(obs[4])==t and obs[5]==row["slot"]==trial["slot"] and
                cmd[:5]==[prefix,"C",trial["run_id"],str(seq),row["phase"]],"Misregistered slot or command")
        x,y,speed,mast,bottom,drive,lift,carton_y=[float(row[k]) for k in (
            "base_x_m","base_y_m","forward_mps","mast_m","box_bottom_m","drive_force_n","mast_force_n","box_y_m")]
        contacts=[int(row[k+"_contact"]) for k in ("left","right","donor","receiver")]
        wheels=int(row["wheel_mask"])
        require([x,y,speed,mast,bottom,carton_y]==[float(obs[n]) for n in (7,8,9,11,24 if intact else 15,14)] and
                [*contacts,wheels]==list(map(int,obs[16:21])) and [drive,lift]==list(map(float,cmd[-2:]))
                and pose["poses"]["rover"][0][:2]==[x,y] and pose["poses"]["selected_carton"][0][1]==carton_y,
                "Native observation disagrees with recorded physics")
        step=round(t/trial["step_s"])
        packet=actuation[step-1]
        require(packet[:2]==[step,seq] and packet[2:6]==[drive*radius/4]*4 and packet[-1]==lift,
                "Displayed effort differs from actual finite wheel and mast actuation")
        pallet_fields=[None,None,None]
        if intact:
            pallet_bottom,pallet_x,pallet_y=(float(row[k]) for k in ("pallet_bottom_m","pallet_x_m","pallet_y_m"))
            on_pallet=int(row["carton_on_pallet"])
            require([pallet_bottom,on_pallet,pallet_x,pallet_y]==[float(obs[j]) for j in (15,21,22,23)],
                    "Pallet telemetry differs from the native observation")
            if name=="pallet":
                require(pose["poses"]["pallet"][0][:2]==[pallet_x,pallet_y],"Wrong free pallet pose")
                pallet_fields=[pallet_bottom,pallet_y,on_pallet]
            else:
                require("pallet" not in pose["poses"] and not on_pallet,"Pallet in bare comparison")
        frames.append([seq,t,row["phase"],x,y,speed,mast,bottom,drive,lift,*contacts,wheels,msg["command"],carton_y,*pallet_fields])
    result=dict(run=trial["run_id"],slot=trial["slot"],world=trial["world_sha256"],elf=guest["guest_elf_sha256"],
                guest=guest["guest_identity"],pid=guest["pid"],stats=stats,frames=frames,
                wire_sha256=trial["files"]["wire.json.gz"],hero=0)
    return result


def add_camera(result,camera_dir,trial_dir):
    camera=camera_verify(camera_dir,trial_dir)
    film,still=camera["film"],camera["still"]
    require((camera_dir/film["file"]).stat().st_size<=24*1024*1024,
            "Registered film exceeds the site asset limit; generate a verified streaming rendition for "+result["slot"])
    frames=result["frames"]
    require(result["run"]==camera["run_id"] and result["slot"]==camera["slot"] and
            len(frames)==len(film["observations"]) and
            all(f[:2]==opt[:2] for f,opt in zip(frames,film["observations"],strict=True)),
            "Physical and optical recordings differ")
    result["hero"]=next(i for i,f in enumerate(frames) if f[:2]==still["observation"][:2])
    rel="../"+camera_dir.relative_to(ROOT).as_posix()+"/"
    result.update(still=rel+still["file"],movie=rel+film["file"],still_sha256=still["sha256"],
                  movie_sha256=film["sha256"],camera_sha256=sha(camera_dir/"camera.json"))


def payload():
    audit=read(RAW/"report.json")
    pallet_audit=read(PALLET_RAW/"report.json")
    plan=read(RAW/"plan.json")
    pallet_plan=read(PALLET_RAW/"plan.json")
    require(audit["plan_sha256"]==sha(RAW/"plan.json") and pallet_audit["plan_sha256"]==sha(PALLET_RAW/"plan.json") and
            plan["contact_memory_s"]==pallet_plan["contact_memory_s"] and plan["control_s"]==pallet_plan["control_s"],
            "Different experiment plan")
    rack=rack_payload()
    view=rack["views"][0]
    slots=[{k:row[k] for k in ("id","rack","level","bay","bottom_m","hit")} for row in view["spots"]]
    for slot,row in zip(slots,view["spots"],strict=True):
        if row.get("beam_hit"):
            slot["beam_hit"]=row["beam_hit"]
    require(len(slots)==30 and len({s["id"] for s in slots})==30,"Expected 30 registered addresses")
    data={k:recorded_case(k,audit["cases"][k]) for k in NATIVE}
    for name,folder in (("pallet","native"),("bare","native-bare")):
        data[name]=recorded_case(name,pallet_audit["cases"][folder])
    require(len({v["run"] for v in data.values()})==len(data),"Reused recording")
    for name in PHOTOGRAPHED:
        add_camera(data[name],OPTICS/name,RAW/name)
    add_camera(data["pallet"],PALLET_OPTICS/"native",PALLET_RAW/"native")
    return dict(schema="loadwise-mobile-shipping-player/2",fps=FPS,columns=COLUMNS,slots=slots,cases=data,
                photo=view["image"],photo_sha256=view["sha256"],picks_sha256=rack["picks_sha256"],
                audit_sha256=sha(RAW/"report.json"),pallet_audit_sha256=sha(PALLET_RAW/"report.json"),
                bench_delta_xy_m=pallet_plan["bench_delta_xy_m"],period_s=plan["control_s"],contact_memory_s=plan["contact_memory_s"])


def render():
    from operator_ui.shipping_pocket import render as pocket_diagram
    template=TEMPLATE.read_text(encoding="utf8")
    require(template.count("@@DATA@@")==1 and template.count("@@POCKET@@")==1,"Missing replay data or diagram marker")
    encoded=json.dumps(payload(),separators=(",",":"),allow_nan=False).replace("<","\\u003c")
    return template.replace("@@DATA@@",encoded).replace("@@POCKET@@",pocket_diagram()).encode("utf8")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check",action="store_true")
    parser.add_argument("--out",type=Path,default=PAGE)
    args=parser.parse_args()
    content=render()
    if args.check:
        require(args.out.read_bytes()==content,"Rebuild the mobile Shipping F page")
    else:
        args.out.write_bytes(content)
    print(args.out.name,len(content),"bytes",hashlib.sha256(content).hexdigest())
