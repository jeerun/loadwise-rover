"""Compare a fresh actor export by decoded image content rather than browser-created texture UUID."""
import argparse
import base64
import hashlib
import json
import struct
from pathlib import Path

from isaac_bridge.capture_ground_freight import OUT, read, require, sha
from isaac_bridge.check_industrial import box_data


def actor_signature(path):
    model=read(path)
    textures={key:hashlib.sha256(base64.b64decode(data)).hexdigest() for key,data in model["textures"].items()}
    materials=[]
    for raw in model["materials"]:
        material=dict(raw)
        for key in ("albedo","normal","roughness_map"):
            if material.get(key):material[key]=textures[material[key]]
        materials.append(material)
    values=[model["geometry"],materials,model["instances"],model["group_order"],model["poses"]]
    encoded=json.dumps(values,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
    return hashlib.sha256(encoded).hexdigest()


def container(movie):
    track=box_data(box_data(movie.read_bytes(),b"moov"),b"trak")
    require(struct.unpack(">II",box_data(track,b"tkhd")[-8:])==(1920<<16,1080<<16),"Wrong decoded dimensions")
    media=box_data(track,b"mdia")
    table=box_data(box_data(media,b"minf"),b"stbl")
    require(box_data(table,b"stsd")[12:16]==b"avc1","Expected H.264")
    count=int.from_bytes(box_data(table,b"stsz")[8:12],"big")
    timing=box_data(table,b"stts")
    require(len(timing)==16 and int.from_bytes(timing[4:8],"big")==1,"Variable movie rate")
    timed,delta=struct.unpack(">II",timing[8:16]);mdhd=box_data(media,b"mdhd")
    require(mdhd[0]==0,"Unexpected media time version")
    scale,total=struct.unpack(">II",mdhd[12:20])
    require(timed==count and scale==25*delta and total==count*delta,"Missing or duplicate sample times")
    return {"codec":"H.264","width":1920,"height":1080,"frames":count,"fps":25,"duration_s":count/25}


def check(folder,stage=None,write=False):
    archive=folder/"optical-stage.json";camera=read(folder/"camera.json")
    proof={"schema":"loadwise-ground-freight-scene-proof/1","run_id":camera["run_id"],
           "source_actor":camera["geometry_source_sha256"],"source_report":camera["report_sha256"],
           "source_camera_sha256":sha(folder/"camera.json"),"mp4":container(folder/camera["movie"]["file"])}
    require(proof["mp4"]["frames"]==camera["movie"]["frame_count"]==len(camera["movie"]["frames"]),"Different video duration")
    if write:
        require(stage and sha(stage)==camera["stage_export_sha256"],"Original source mesh package required")
        proof["actor_geometry_materials_and_all_transforms_sha256"]=actor_signature(stage)
        archive.write_bytes((json.dumps(proof,indent=2)+"\n").encode())
    else:
        expected=read(archive)
        key="actor_geometry_materials_and_all_transforms_sha256"
        proof[key]=actor_signature(stage) if stage else expected[key]
        require(proof==expected,"Ground actor geometry, textures, world transforms, or film changed")
    print("PASS",proof["mp4"],"actor",proof["actor_geometry_materials_and_all_transforms_sha256"])


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__);cli.add_argument("--stage",type=Path)
    cli.add_argument("--out",type=Path,default=OUT)
    action=cli.add_mutually_exclusive_group(required=True);action.add_argument("--write",action="store_true")
    action.add_argument("--check",action="store_true")
    args=cli.parse_args();check(args.out,args.stage,args.write)
