"""Export the expanded factory and its measured Shipping F door experiments."""
import argparse
import base64
import csv
import gzip
import hashlib
import json
import math
import re
import sys
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from operator_ui.export_endurance import factory_hdr_loader
from operator_ui.export_mobile_battery import shapes

UI=ROOT/"operator_ui"
ARCHIVE=ROOT/"results/endurance-v2/shipping-door"
OUT=ROOT/"submission/Shipping-F.html"


def read(file):
    content=file.read_bytes()
    return json.loads(gzip.decompress(content) if file.suffix==".gz" else content)


def digest(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def check(condition,message):
    if not condition:
        raise ValueError(message)


def carrier():
    original=read(UI/"static/endurance-v2.json.gz")
    nose=read(UI/"static/carrier-front.json.gz")
    check(original["canonical_sha256"]==nose["model_sha256"],"Carrier body and wheels belong to different models")
    groups=dict(original["profiles"]["raised_centered"])
    groups["base"]=nose["bases"]["raised_centered"]
    for name,refs in nose["trim"].items():
        groups[name]=groups[name]+refs
    sources={**original["geometry"],**nose["geometry"]}
    used={ref:sources[ref] for ref in sorted({k for refs in groups.values() for k in refs})}
    mats={**original["materials"],**nose["materials"]}
    return dict(geometry=used,groups=groups,materials={k:mats[k] for k in sorted({v["material"] for v in used.values()})})


def hall_inventory():
    survey=read(ROOT/"results/factory-studio/layout.json.gz")
    filters=set(survey["cameras"])
    instances=[item for item in survey["instances"] if set(item["views"])==filters]
    check(len(instances)==2257,"Original A–C survey changed")
    return dict(anchors=survey["anchors"],geometry={k:survey["geometry"][k] for k in sorted({r["geometry"] for r in instances})},
                materials={k:survey["materials"][k] for k in sorted({r["material"] for r in instances})},
                instances=[{k:r[k] for k in ("geometry","material","matrix")} for r in instances])


def recording(folder,site):
    trial=read(folder/"trial.json");poses=read(folder/"poses.json.gz");wire=read(folder/"wire.json.gz")
    control_file=folder/"native.json"
    if not control_file.exists():
        control_file=folder/"controller.json"
    control=read(control_file)
    check(poses["run_id"]==control["run_id"]==trial["run_id"],"QNX and physical session differ")
    files={n:digest(folder/n) for n in ("poses.json.gz","trace.csv","world.sdf","wire.json.gz","trial.json",control_file.name)}
    check(control["world_sha256"]==files["world.sdf"],"Controller world registration changed")
    for name,expected in trial.get("files",{}).items():
        check(digest(folder/name)==expected,"Archived producer file changed: "+name)
    if control["mode"]=="QNX":
        check(control["guest_identity"]["system"]=="QNX" and control["verified_elf_sha256"]==control["build"]["elf_sha256"],
              "QNX did not execute the registered gate controller")
    check(site["door"]["center_xy_m"]==[42.6,1.5] and set(poses["link_order"]["gate"])=={"frame","leaf","jam_stop","lock_pin"},
          "Gate registration incomplete")
    sources=shapes(folder/"world.sdf",{m:links for m,links in poses["link_order"].items() if m!="rover"})
    rows=list(csv.DictReader((folder/"trace.csv").read_text("utf8").splitlines()))
    samples=[];events={};gx=site["door"]["center_xy_m"][0];half=site["door"]["panel_size_m"][0]/2
    for i,(frame,row,interaction) in enumerate(zip(poses["frames"],rows,wire,strict=True)):
        inp=interaction["request"].split();out=interaction["command"].split()
        check(len(inp)==16 and inp[:3]==["LWDOOR1",poses["run_id"],files["world.sdf"]] and
              out[:3]==["LWDOOR1","C",poses["run_id"]] and len(out)==9 and int(out[3])==int(inp[3]),
              "Wire sample identity differs")
        _,t,x,speed,front,rear,top,left,right,stroke,rate,pin,external=map(float,inp[3:])
        check(abs(frame["time_s"]-t)<1e-8 and abs(float(row["x_m"])-x)<1e-6,"QNX decision time or position join failed")
        leaf=frame["poses"]["gate"][poses["link_order"]["gate"].index("leaf")]
        bottom=leaf[2]-site["door"]["panel_size_m"][2]/2
        check(abs(bottom-float(row["leaf_bottom_m"]))<.002 and abs(frame["poses"]["rover"][0][0]-x)<.001,"Door edge or carrier pose changed")
        for name,group in frame["poses"].items():
            check(len(group)==len(poses["link_order"][name]) and all(len(p)==7 and all(map(math.isfinite,p)) for p in group),"Incomplete measured pose")
        phase=out[7];events.setdefault(phase,i)
        occupied=(front>=gx-half and rear<=gx+half)
        if occupied:events.setdefault("ENTERED",i)
        if rear>gx+half:events.setdefault("CLEARED",i)
        if int(external):events.setdefault("OBSTRUCTION",i)
        samples.append([int(inp[3]),phase,float(out[4]),float(out[5]),float(out[6]),x,speed,bottom,top,pin,int(external),occupied,front,rear,int(row["latch_engaged"])])
    return dict(source=folder.relative_to(ROOT).as_posix(),kind=trial.get("case",folder.name),poses=poses,
                gate_shapes=sources.pop("gate"),aux_shapes=sources,samples=samples,events=events,mode=control["mode"],
                verified_elf=control.get("verified_elf_sha256"),guest=control.get("guest_identity"),files=files,
                seconds=poses["frames"][-1]["time_s"],protocol="LWDOOR1")


def payload(runs,site):
    return dict(schema="shipping-f-review/1",site=site,original=hall_inventory(),vehicle=carrier(),
                outbound=read(UI/"mixed_dispatch.json")["extension"],packing=read(UI/"factory_annex.json"),runs=runs)


def compile_page(folders):
    site=read(ROOT/"sim/shipping_f.json");raw=payload([recording(p,site) for p in folders],site)
    data=json.dumps(raw,separators=(",",":"),allow_nan=False).encode()
    encode=lambda b:base64.b64encode(b).decode("ascii")
    static=UI/"static";assets=ROOT/"assets/factory-optics";vendor=UI/"vendor/three-r160"
    template=(static/"shipping_door.html").read_text("utf8")
    items={"DATA":encode(gzip.compress(data,compresslevel=9,mtime=0)),"THREE":(vendor/"three.min.js").read_text("utf8"),
           "MIT":(vendor/"LICENSE").read_text("utf8"),"CSS":(static/"shipping_door.css").read_text("utf8"),
           "HDR":encode((assets/"machine_shop_01_1k.hdr").read_bytes()),"GROUND":encode((assets/"concrete_floor_02_diff_1k.jpg").read_bytes()),
           "GRAIN":encode((assets/"concrete_floor_02_nor_gl_1k.jpg").read_bytes()),"VIS":(static/"shipping_door.js").read_text("utf8"),
           "LOOK":(static/"shipping_f_optics.js").read_text("utf8"),
           "SHARED":"\n".join([factory_hdr_loader()]+[(static/p).read_text("utf8") for p in
                 ("factory_shop_light.js","factory_interior.js","factory_annex.js","outbound_hall.js","shipping_f_van.js")])}
    for k,v in items.items():
        marker="@@"+k+"@@";check(template.count(marker)==1,"Shipping template missing "+k);template=template.replace(marker,v)
    return template.encode("utf8")


def unpack_page(raw):
    found=re.search(rb'(<script id="records" type="text/plain">)([A-Za-z0-9+/=]+)(</script>)',raw)
    check(found is not None,"Shipping page data missing")
    a,b=found.span(2);return raw[:a],gzip.decompress(base64.b64decode(raw[a:b],validate=True)),raw[b:]


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--check",action="store_true");p.add_argument("--out",type=Path,default=OUT)
    p.add_argument("--preview",type=Path);args=p.parse_args()
    if args.preview:
        check(args.out.resolve()!=OUT,"Use a build directory for commissioning")
    folders=[args.preview.resolve()] if args.preview else [ARCHIVE/n for n in ("nominal","jammed","obstruction")]
    if not args.preview:
        for folder in folders:
            check(read(folder/"trial.json")["case"]==folder.name and read(folder/"native.json")["mode"]=="QNX",
                  "Missing registered QNX condition "+folder.name)
    check(bool(folders),"No completed physical trial");result=compile_page(folders)
    if args.check:
        check(unpack_page(args.out.read_bytes())==unpack_page(result),"Regenerate Shipping F")
    else:
        args.out.parent.mkdir(parents=True,exist_ok=True);args.out.write_bytes(result)
    print("Shipping F |",args.out.stat().st_size,"bytes |",digest(args.out))
