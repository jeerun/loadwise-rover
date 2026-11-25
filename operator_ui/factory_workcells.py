"""Measured cargo and inspection jobs presented on the dispatch floor."""
import csv
import gzip
import json
from pathlib import Path
import xml.etree.ElementTree as ET

from operator_ui.endurance_records import ARCHIVE, ROOT, digest, require
from sim.endurance import model_sha256, SPEC

def read(path):
    return json.loads(path.read_bytes())

def shape(node, link, color):
    geometry=node.find("geometry")[0]
    packed=dict(link=link,shape=geometry.tag,color=color,
                pose=list(map(float,node.findtext("pose","0 0 0 0 0 0").split())))
    for field in ("size","radius","length"):
        value=geometry.findtext(field)
        if value is not None:
            packed[field]=list(map(float,value.split())) if field=="size" else float(value)
    return packed

def scout_record(course,summary):
    folder=course/"obstacles-1ms"
    mission=read(folder/"mission.json")
    for name,sha in mission["artifact_sha256"].items():
        require(digest(folder/name)==sha,"Scout fixture evidence changed")
    poses=json.loads(gzip.decompress((folder/"poses.json.gz").read_bytes()))
    world=ET.parse(folder/"world.sdf").find("world")
    meshes=[]
    for name,color in (("north_wall",0x617676),("south_wall",0x617676),("floor_cable",0x222b2d),
                       ("floor_ramp",0x9d7845),("balance_scout",0xc78837)):
        item=world.find(f"model[@name='{name}']")
        for link in item.findall("link"):
            for node in link.findall("visual"):
                meshes.append(shape(node,link.get("name") if name=="balance_scout" else None,
                                    0x232c2e if link.get("name") in ("left","right") else color))
    wheel_nodes=world.findall("model[@name='balance_scout']/link")
    wheel_outer=[abs(float(l.findtext("pose").split()[1]))+float(l.findtext("collision/geometry/sphere/radius"))
                 for l in wheel_nodes if l.get("name") in ("left","right")]
    width=sum(wheel_outer)
    cargo_width=2*SPEC["contact_half_width_m"]+SPEC["wheel_width_m"]
    require(0 < width < summary["gap_m"] < cargo_width,"Scout dispatch width criterion not met")
    frames=[[f["time_s"],[[round(v,8) for v in a] for a in f["poses"]]] for f in poses["frames"]]
    return dict(**summary,frames=frames,links=poses["links"],meshes=meshes,scout_width_m=width,carrier_width_m=cargo_width,
                mission=folder.relative_to(ROOT).as_posix(),source_revision=mission["source_revision"])

def station_records(trials):
    records=[]
    base=ARCHIVE.parent/"shelf"
    deployment=read(ARCHIVE.parent/"handoff-build.json")
    for key in ("low","raised","conveyor","misaligned","occupied"):
        folder=base/key
        trial,proof=read(folder/"trial.json"),read(folder/"receipt.json")
        source=trial["source_dock"]
        parent=next(x for x in trials if x["run_id"]==source["run_id"])
        require(parent["station"]==source["route_id"]==proof["station"]["station_id"] and source["route_sha256"]==proof["station"]["route_sha256"] and trial["run_id"]==proof["run_id"]
                and proof["arrival_run_id"]==parent["run_id"] and proof["status"]=="passed"
                and proof["model_sha256"]==trial["model_sha256"]==model_sha256()
                and proof["guest_binary_sha256"]==deployment["local_elf_sha256"] and trial["status"]=="PASS",
                "Station record and native arrival disagree")
        for name,sha in trial["files"].items():
            require(digest(folder/name)==sha,"Station physical artifact changed")
        for name,sha in source["files"].items():
            require(digest(ROOT/source["directory"]/name)==sha,"Station setup source changed")
        require(digest(folder/"exchange.ndjson.gz")==proof["exchange_sha256"],"Station wire capture changed")
        poses=json.loads(gzip.decompress((folder/"poses.json.gz").read_bytes()))
        links=poses["link_order"]
        require(poses["run_id"]==proof["run_id"] and links[-3:]==["case","pusher","shelf"],"Case free-body pose is missing")
        samples=[];frames=[]
        with (folder/"trace.csv").open(encoding="utf8",newline="") as stream, gzip.open(folder/"exchange.ndjson.gz","rt") as wire:
            for row,frame,line in zip(csv.DictReader(stream),poses["frames"],wire,strict=True):
                pair=json.loads(line);reply=pair["reply"].split()
                t=float(row["time_s"]);seq=int(row["seq"])
                require(frame["seq"]==pair["seq"]==seq and frame["time_s"]==t and reply[6]==row["phase"]
                        and reply[9]==row["reason"] and float(reply[8])==float(row["target_mps"])
                        and float(reply[11])==float(row["belt_mps"]),"Station actuation/pose time mismatch")
                xyz=frame["poses"][links.index("case")][:3]
                require(all(abs(v-float(row["case_"+ax+"_m"]))<1e-7 for v,ax in zip(xyz,"xyz")),
                        "Free cargo pose disagrees with observation")
                samples.append([t,row["phase"],row["reason"],float(row["target_mps"]),float(row["belt_mps"]),
                                row["receiver_contact"]=="True",float(row["retreat_m"]),float(row["progress_m"]),seq])
                frames.append([t,[[round(v,7) for v in p] for p in frame["poses"]]])
        require(len(samples)==trial["frames"],"Incomplete station replay")
        world=ET.parse(folder/"world.sdf").find("world")
        fixture=[]
        for model,link,color in (("receiver","shelf",0x52696a),("station_drive","pad",0x4f655f)):
            node=world.find(f"model[@name='{model}']/link[@name='{link}']")
            for visual in node.findall("visual"):
                fixture.append(shape(visual,"pusher" if link=="pad" else link,color))
        # These are link-local surfaces. A possible fixed obstacle has its own SDF world pose.
        obstacle=world.find("model[@name='queued_crate']")
        if obstacle is not None:
            shelf_link=world.find("model[@name='receiver']/link[@name='shelf']")
            queue_link=obstacle.find("link")
            require(obstacle.findtext("pose")==world.find("model[@name='receiver']").findtext("pose"),
                    "Queue and receiver need an explicit common coordinate frame")
            a,b=(list(map(float,l.findtext("pose").split())) for l in (shelf_link,queue_link))
            require(a[3:]==b[3:]==[0,0,0],"Unexpected fixture link rotation")
            # Register the queued case to the recorded shelf link. The physical source
            # uses the same parent station pose and aligned axes for both fixtures.
            queued=shape(queue_link.find("visual"),"shelf",0xb57c46)
            queued["pose"][:3]=[v+y-x for v,x,y in zip(queued["pose"][:3],a,b)]
            fixture.append(queued)
        shelf=frames[0][1][links.index("shelf")];cargo=frames[0][1][links.index("case")]
        center=[(shelf[0]+cargo[0])/2,(shelf[1]+cargo[1])/2,.34 if key=="raised" else .23]
        records.append(dict(key=key,profile=trial["profile"],run_id=proof["run_id"],station=parent["station"],
                arrival=source["run_id"],arrival_policy=parent["policy"],source=folder.relative_to(ROOT).as_posix(),
                receipt_sha256=digest(folder/"receipt.json"),binary=proof["guest_binary_sha256"],samples=samples,
                poses=frames,links=links,fixture=fixture,camera_center=center,height_m=trial["shelf_top_m"],
                complete=trial["transfer_completed"],complete_s=trial["first_complete_s"],last=trial["last"],
                contacts=trial["shelf_contact_events"],source_sha256=trial["files"]))
    return records
