"""Extract four individually addressable, time-registered events from the distributed ground film."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

from isaac_bridge.capture_ground_freight import CASE, OUT, REPORT, read, require, sha
from isaac_bridge.check_ground_freight_optical_stage import container

EVENTS = {"brake":836, "stop":896, "restart":986, "delivery":1668}
SIZE = (1920,1080)
LIMIT = 400*1024
FIELDS = ("tick","seq","time_s","reason","x_m","y_m","yaw_rad","s_m","v_m_s",
          "command_m_s","occupied","pallet_onboard","pallet_xyz_m","release_permit")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def webp_size(data):
    require(data[:4] == b"RIFF" and data[8:12] == b"WEBP" and
            int.from_bytes(data[4:8],"little")+8 == len(data), "Malformed WebP container")
    pos=12
    while pos+8<=len(data):
        name=data[pos:pos+4];n=int.from_bytes(data[pos+4:pos+8],"little");payload=data[pos+8:pos+8+n]
        require(len(payload)==n,"Truncated WebP")
        if name==b"VP8 ":
            require(payload[3:6]==b"\x9d\x01\x2a","Invalid VP8 keyframe")
            return tuple(int.from_bytes(payload[i:i+2],"little") & 0x3fff for i in (6,8))
        pos+=8+n+(n%2)
    raise ValueError("Guide requires a static lossy WebP frame")


def sources(folder):
    camera=read(folder/"camera.json");trial=read(REPORT)
    m=camera["movie"]; film=folder/m["file"]
    require(camera["report_sha256"]==sha(REPORT) and camera["run_id"]==trial["run_id"] and camera["case"]==CASE
            and sha(film)==m["sha256"] and container(film)=={"codec":"H.264","width":1920,"height":1080,"frames":845,"fps":25,"duration_s":33.8},
            "Ground study, camera and encoded film differ")
    frames=trial["cases"][CASE]["frames"];selected={}
    for name,tick in EVENTS.items():
        i=tick//2;reference=frames[tick];shot=m["frames"][i]
        require(shot["tick"]==tick and all(shot[field]==reference[field] for field in FIELDS),"Different physical moment")
        selected[name]=dict(frame_index=i,**{field:reference[field] for field in FIELDS})
    return film,{"schema":"loadwise-ground-freight-guide/1","run_id":camera["run_id"],"case":CASE,
                 "source_movie_sha256":m["sha256"],"camera_sha256":sha(folder/"camera.json"),"report_sha256":sha(REPORT),"fps":25},selected


def images(ffmpeg,film,selected,quality=None):
    indices=[v["frame_index"] for v in selected.values()]
    expression="select="+"+".join(f"eq(n\\,{i})" for i in indices)
    raw=subprocess.check_output([str(ffmpeg),"-v","error","-nostdin","-i",str(film),"-map","0:v:0","-an","-vf",expression,
                                 "-fps_mode","passthrough","-frames:v","4","-threads","1","-pix_fmt","rgb24","-f","rawvideo","pipe:1"])
    size=SIZE[0]*SIZE[1]*3
    require(len(raw)==4*size,"Unexpected decoded sample count")
    frames={k:raw[i*size:(i+1)*size] for i,k in enumerate(selected)}
    for q in ([quality] if quality is not None else [82,78,74,70,66,62,58]):
        output={}
        for name,rgb in frames.items():
            output[name]=subprocess.check_output([str(ffmpeg),"-v","error","-nostdin","-f","rawvideo","-pix_fmt","rgb24","-s","1920x1080",
                        "-i","pipe:0","-frames:v","1","-map_metadata","-1","-c:v","libwebp","-preset","photo",
                        "-compression_level","6","-quality",str(q),"-pix_fmt","yuv420p","-threads","1","-f","webp","pipe:1"],input=rgb)
            require(webp_size(output[name])==SIZE,"Guide dimension changed")
        if sum(map(len,output.values()))<=LIMIT:
            return q,{k:digest(v) for k,v in frames.items()},output
    raise ValueError("Combined 400 KiB budget exceeded")


def check(folder,ffmpeg=None):
    guide=folder/"guide";meta=read(guide/"frames.json");film,identity,selected=sources(folder)
    require(all(meta[k]==v for k,v in identity.items()) and set(meta["views"])==set(selected) and
            meta["recipe"]["source_sha256_lf"]==sha(Path(__file__),True),"Invalid guide receipt")
    size=0
    for name,obs in selected.items():
        v=meta["views"][name];require(v["file"]==name+".webp" and all(v[k]==x for k,x in obs.items()),"Mismatched native event")
        data=(guide/v["file"]).read_bytes()
        require(webp_size(data)==tuple(v["dimensions"])==SIZE and len(data)==v["bytes"] and digest(data)==v["sha256"]
                and len(bytes.fromhex(v["source_rgb24_sha256"]))==32,"Image bytes or dimensions differ")
        size+=len(data)
    require(size==meta["total_bytes"]<=LIMIT,"Oversized guide")
    if ffmpeg:
        _,raw,encoded=images(ffmpeg,film,selected,meta["recipe"]["quality"])
        require(all(raw[k]==meta["views"][k]["source_rgb24_sha256"] and digest(v)==meta["views"][k]["sha256"]
                    for k,v in encoded.items()),"Decoder/encoder did not reproduce the signed frames")
    print("PASS",len(selected),"direct 1920×1080 shutters,",size,"bytes")


def write(folder,ffmpeg):
    film,identity,selected=sources(folder);q,raw,encoded=images(ffmpeg,film,selected)
    dest=folder/"guide";require(not dest.exists(),"Choose a fresh output guide directory")
    version=subprocess.check_output([str(ffmpeg),"-version"],text=True).splitlines()[0]
    with tempfile.TemporaryDirectory(dir=folder) as scratch:
        out=Path(scratch)/"guide";out.mkdir()
        for name,data in encoded.items():
            (out/(name+".webp")).write_bytes(data)
            selected[name].update(file=name+".webp",bytes=len(data),sha256=digest(data),dimensions=list(SIZE),source_rgb24_sha256=raw[name])
        proof={**identity,"views":selected,"total_bytes":sum(map(len,encoded.values())),
               "recipe":{"source_sha256_lf":sha(Path(__file__),True),"ffmpeg":version,"decoder":"H.264 selected by zero-based displayed frame number",
                         "intermediate":"full native 1920x1080 RGB24","encoder":"libwebp photo; yuv420p; compression level 6; single thread","quality":q}}
        (out/"frames.json").write_bytes((json.dumps(proof,indent=2)+"\n").encode());out.rename(dest)
    check(folder)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__);mode=cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write",action="store_true");mode.add_argument("--check",action="store_true")
    cli.add_argument("--out",type=Path,default=OUT,help="Folder containing the signed camera and its distribution film")
    cli.add_argument("--ffmpeg",type=Path)
    args=cli.parse_args()
    if args.write:
        if not args.ffmpeg:cli.error("--write requires --ffmpeg")
        write(args.out,args.ffmpeg)
    else:check(args.out,args.ffmpeg)
