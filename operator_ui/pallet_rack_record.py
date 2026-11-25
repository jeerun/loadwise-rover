"""Verify and pack an individual reach-truck recording for local or HTTP playback."""
import array
import base64
import csv
import gzip
import hashlib
import io
import json
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

from gazebo_bridge.shipping_matrix_world import RESULTS,plan

ROOT=Path(__file__).resolve().parents[1]
REVIEW=ROOT/"results/endurance-review/pallet-rack"
COLUMNS=("seq","time_s","phase","speed_mps","mast_m","carton_bottom_m","pallet_bottom_m","drive_n","mast_n",
         "left","right","donor","receiver","carton_on_pallet","wheels","reply")
FPS=25


def require(ok,why):
    if not ok:
        raise ValueError(why)


def read(path):
    return json.loads(path.read_bytes())


def digest(data):
    return hashlib.sha256(data).hexdigest()


def compressed(data):
    # Explicitly set the gzip OS byte, timestamp and filename on all platforms.
    stream=io.BytesIO()
    with gzip.GzipFile(fileobj=stream,mode="wb",filename="",mtime=0,compresslevel=6) as encoder:
        encoder.write(json.dumps(data,separators=(",",":"),allow_nan=False).encode())
    return stream.getvalue()


def values(node,key,default="0 0 0 0 0 0"):
    return list(map(float,node.findtext(key,default).split()))


def geometry(xml):
    model_rows=[]
    for model in ET.fromstring(xml).findall("world/model"):
        model_name=model.get("name")
        if model_name=="ground":
            continue
        links=[]
        for link in model.findall("link"):
            parts=[]
            for shape in link.findall("visual"):
                solid=shape.find("geometry")[0]
                if solid.tag=="box":
                    dim=values(solid,"size")
                elif solid.tag=="sphere":
                    dim=values(solid,"radius")
                else:
                    raise ValueError("Unregistered rendering primitive "+solid.tag)
                parts.append([shape.get("name"),solid.tag,dim,values(shape,"pose"),values(shape,"material/diffuse")[:3]])
            links.append([link.get("name"),values(link,"pose"),parts])
        model_rows.append([model_name,values(model,"pose"),links])
    return model_rows


def record(slot,stats):
    d=RESULTS/slot
    trial,native=read(d/"trial.json"),read(d/"native.json")
    xml=(d/"world.sdf").read_bytes()
    require(trial["slot"]==slot==stats["slot"] and trial["run_id"]==stats["run_id"]==native["run_id"] and
            trial["world_sha256"]==digest(xml)==native["world_sha256"]==stats["world_sha256"] and
            trial["mode"]==native["mode"]=="QNX" and native["status"]=="complete" and
            native["pid"]>1 and native["guest_elf_sha256"]==stats["control_elf_sha256"],"Unregistered native pickup")
    frozen={}
    for name in ("wire.json.gz","poses.json.gz","actuation.json.gz","trace.csv","native.json"):
        b=(d/name).read_bytes()
        require(digest(b)==trial["files"][name],f"Changed {slot}/{name}")
        if name.endswith(".gz"):
            frozen[name]=json.loads(gzip.decompress(b))
        elif name.endswith(".csv"):
            frozen[name]=list(csv.DictReader(io.StringIO(b.decode())))
    wire,poses,actuation,trace=(frozen[n] for n in ("wire.json.gz","poses.json.gz","actuation.json.gz","trace.csv"))
    require(len(wire)==len(poses["frames"])==len(trace)==trial["samples"]==stats["samples"] and
            poses["run_id"]==trial["run_id"],"Missing recorded command or pose")
    order=[(model,name,i) for model,names in poses["link_order"].items() for i,name in enumerate(names)]
    require({m for m,_,_ in order}=={"rover","selected_carton","pallet"},"Unknown dynamic bodies")
    packed=array.array("d")
    samples=[]
    stride=round(1/(FPS*trial["control_s"]))
    require(abs(stride*FPS*trial["control_s"]-1)<1e-9,"Invalid replay sample stride")
    radius=plan()["wheel_radius_m"]
    for i in range(0,len(wire),stride):
        source,f,row=wire[i],poses["frames"][i],trace[i]
        seq,t=int(row["seq"]),float(row["time_s"])
        obs,cmd=source["request"].split(),source["command"].split()
        require(seq==f["seq"]==source["seq"]==i+1 and t==f["time_s"] and
                obs[:4]==["LWPM1",trial["run_id"],trial["world_sha256"],str(seq)] and len(obs)==25 and
                float(obs[4])==t and obs[5]==row["slot"]==slot and
                cmd[:5]==["LWPM1","C",trial["run_id"],str(seq),row["phase"]],"Command and motion clocks differ")
        speed,mast,bottom,pallet_z,drive,lift=map(float,(row[k] for k in
            ("forward_mps","mast_m","box_bottom_m","pallet_bottom_m","drive_force_n","mast_force_n")))
        contacts=[int(row[k]) for k in ("left_contact","right_contact","donor_contact","receiver_contact",
                                        "carton_on_pallet","wheel_mask")]
        require([speed,mast,bottom,pallet_z]==[float(obs[k]) for k in (9,11,24,15)] and
                contacts==[int(obs[k]) for k in (16,17,18,19,21,20)] and
                f["poses"]["rover"][0][:2]==list(map(float,obs[7:9])) and
                f["poses"]["selected_carton"][0][:2]==list(map(float,obs[13:15])) and
                f["poses"]["pallet"][0][:2]==list(map(float,obs[22:24])) and
                [drive,lift]==list(map(float,cmd[-2:])),"Displayed forklift data differs from native observation")
        step=round(t/trial["step_s"])
        effort=actuation["rows"][step-1]
        require(effort[:2]==[step,seq] and effort[2:6]==[drive*radius/4]*4 and effort[-1]==lift,
                "Displayed efforts differ from host application")
        samples.append([seq,t,row["phase"],speed,mast,bottom,pallet_z,drive,lift,*contacts,source["command"]])
        for model,_,n in order:
            values_at_t=f["poses"][model][n]
            require(len(values_at_t)==7,"Malformed recorded link transform")
            packed.extend(values_at_t)
    if sys.byteorder!="little":
        packed.byteswap()
    return dict(schema="loadwise-rack-slot/1",slot=slot,run=trial["run_id"],world=trial["world_sha256"],
                elf=native["guest_elf_sha256"],guest=native["guest_identity"],pid=native["pid"],
                columns=COLUMNS,samples=samples,order=[m+"/"+name for m,name,_ in order],
                poses=base64.b64encode(packed).decode("ascii"),models=geometry(xml),fps=FPS,
                wire_sha256=trial["files"]["wire.json.gz"],poses_sha256=trial["files"]["poses.json.gz"])


def script(slot,packed):
    encoded=base64.b64encode(packed).decode("ascii")
    return ("window.LoadWiseRackRun("+json.dumps(slot)+",\""+encoded+"\");\n").encode("ascii")
