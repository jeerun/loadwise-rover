"""Create uncropped, color-preserving JPEG previews from registered RTX originals."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.check_review_master import tools_for

SOURCE = ROOT/"results/endurance-review/factory-square/isaac"
OUT = SOURCE.parent/"gallery"
LENSES = ("carrier", "shift", "court", "scout", "square")
WIDTHS = (1280,192)


def sha(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def dimensions(path):
    with path.open("rb") as stream:
        if stream.read(2)!=b"\xff\xd8": raise ValueError("Expected a JPEG")
        while stream.read(1)==b"\xff":
            marker=stream.read(1)
            length=struct.unpack(">H",stream.read(2))[0]
            if marker in (b"\xc0",b"\xc1",b"\xc2"):
                bits,height,width=struct.unpack(">BHH",stream.read(5))
                if bits==8:return [width,height]
                break
            if length<2:break
            stream.seek(length-2,1)
    raise ValueError("Invalid JPEG")


def run(source,out,check,preview=False,ff=None):
    camera=json.loads((source/"camera.json").read_bytes())
    lenses=[k for k in LENSES if k in camera["views"]]
    if not {"court","scout","square"} <= set(lenses):
        raise ValueError("The signed camera receipt is incomplete")
    receipt={"schema":"loadwise-judge-photo-renditions/1","camera_sha256":sha(source/"camera.json"),
             "filter":"Full frame, Lanczos downsampling; no crop, color grade, sharpening or generative processing.",
             "photos":{}}
    ffpath=None if check else tools_for(ff)[0]
    if not check:out.mkdir(parents=True,exist_ok=True)
    for name in lenses:
        src=source/(name+".jpg")
        dims=dimensions(src)
        if (camera["views"][name]["sha256"]!=sha(src) or dims!=camera["dimensions"]
                or dims!=[3840,2160] and not (preview and dims[0]>=1280 and dims[0]*9==dims[1]*16)):
            raise ValueError("Original does not match its native 4K receipt")
        variants={}
        for width in WIDTHS:
            pic=out/f"{name}-{width}.jpg"
            height=width*9//16
            if not check:
                subprocess.run([ffpath,"-hide_banner","-loglevel","error","-y","-i",str(src),
                               "-map_metadata","-1","-vf",f"scale={width}:{height}:flags=lanczos",
                               "-frames:v","1","-q:v","3","-threads","1",str(pic)],check=True)
            if dimensions(pic)!=[width,height] or pic.stat().st_size >= src.stat().st_size:
                raise ValueError("Invalid full-field responsive image")
            variants[str(width)]={"file":pic.name,"dimensions":[width,height],"sha256":sha(pic),"bytes":pic.stat().st_size}
        receipt["photos"][name]={"source_sha256":sha(src),"variants":variants}
    file=out/"renditions.json"
    if check:
        if json.loads(file.read_bytes())!=receipt:raise ValueError("Photo rendition registration differs")
    else:
        file.write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf-8",newline="\n")
    return receipt


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",type=Path,default=SOURCE)
    p.add_argument("--out",type=Path,default=OUT)
    p.add_argument("--ffmpeg",type=Path)
    p.add_argument("--check",action="store_true")
    p.add_argument("--preview",action="store_true")
    a=p.parse_args()
    if a.preview and not a.out.resolve().is_relative_to((ROOT/"build").resolve()):
        p.error("Commissioning photos belong under build/")
    r=run(a.source,a.out,a.check,a.preview,a.ffmpeg)
    print(len(r["photos"]),"registered native photographs; 1280px screens and 192px thumbnails verified")
