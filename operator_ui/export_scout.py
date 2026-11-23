"""Package measured scout poses and their SDF collision shapes as an offline workbench."""
import argparse
import base64
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from operator_ui.export_forklift import check, read_json
from operator_ui.export_terrain import digest

RESULTS=ROOT/"results"
OUTPUT=ROOT/"submission/Scout-Transfer.html"
STATIC=ROOT/"operator_ui/static"
SPECS={
    "dispatch":("balance-scout","dispatch","dispatch-plan.json"),"clear":("scout-transfer","clear","plan.json"),
    "refusal":("scout-transfer","refusal","plan.json"),"forced":("scout-transfer","forced","plan.json"),
    "active":("balance-scout","active","plan.json"),"off":("balance-scout","off","plan.json"),
    "both":("scout-hands","both","plan.json"),"open":("scout-hands","open","plan.json"),
    "lipped-both":("scout-hands-lipped","both","plan.json"),"lipped-open":("scout-hands-lipped","open","plan.json"),
    "transfer":("scout-place","both","plan.json"),"transfer-open":("scout-place","open","plan.json"),
    "wide-retreat":("scout-place-retreat","both","plan.json"),"wide-retreat-open":("scout-place-retreat","open","plan.json"),
    "narrow":("scout-place-slotted","both","plan.json"),"narrow-open":("scout-place-slotted","open","plan.json"),
    "pocket":("scout-place-pocket","both","plan.json"),"pocket-open":("scout-place-pocket","open","plan.json"),
    **{x:("scout-righting",x,"plan.json") for x in ("active-front","off-front","active-back","off-back")}}


def dimensions(world, links):
    parts=[]
    aliases={"scout":"body","specimen":"sample","mother":"base"}
    fixtures={"source":"source_table","receiver":"receiving_table"}
    for idx,name in enumerate(links):
        tag=aliases.get(name,name)
        path=(f"model[@name='{fixtures[name]}']/link[@name='surface']" if name in fixtures
              else f".//model/link[@name='{tag}']")
        bodies=world.findall(path)
        check(len(bodies)==1,"Cannot resolve recorded link "+name)
        for solid in bodies[0].findall("collision"):
            g=solid.find("geometry")[0]
            local=list(map(float,solid.findtext("pose","0 0 0 0 0 0").split()))
            check(local[3:]==[0,0,0],"Unimplemented collision offset rotation")
            dims=list(map(float,g.findtext("size").split())) if g.tag=="box" else [float(g.findtext("radius"))]
            check(g.tag in ("box","sphere"),"Unsupported collision shape "+g.tag)
            parts.append(dict(link=idx,solid=solid.get("name"),local=local[:3],dims=dims))
    return parts


def carrier_reference(world):
    model=world.find("model[@name='rover']")
    if model is None:return None
    wheels=[]
    for name in ("wheel_fl","wheel_fr","wheel_rl","wheel_rr"):
        el=model.find(f"link[@name='{name}']")
        wheels.append([*map(float,el.findtext("pose").split()[:3]),float(el.findtext("collision/geometry/sphere/radius"))])
    deck=model.find("link[@name='base']/collision[@name='deck']")
    cargo=model.find("link[@name='base']/collision[@name='cargo']")
    return {"wheels":wheels,"deck":list(map(float,deck.findtext("geometry/box/size").split())),
            "cargo":list(map(float,cargo.findtext("geometry/box/size").split()))}


def select_table(row,keys):
    values=[]
    for k in keys:
        if k=="phase":values.append(row[k]);continue
        value=row[k];values.append(None if value=="" else round(float(value),8))
    return values


def load(k,ms,preview):
    family,case,pname=SPECS[k]
    base=RESULTS/family
    dirname=f"{case}-{ms}ms"
    if k=="dispatch" and ms==1:dirname+="-repeat"
    folder=base/dirname
    if preview and not (folder/"mission.json").is_file():return None
    mission=read_json(folder/"mission.json")
    check(mission["step_s"]==ms/1000,"Physics step differs")
    for name,h in mission["artifact_sha256"].items():check(digest(folder/name)==h,"Changed "+str(folder/name))
    if "plan_sha256" in mission:check(digest(base/pname)==mission["plan_sha256"],"Changed plan")
    frames=json.loads(gzip.decompress((folder/"poses.json.gz").read_bytes()))
    links=frames.get("links",frames.get("link_order"))
    world=ET.parse(folder/"world.sdf").find("world")
    parts=dimensions(world,links)
    with (folder/"trace.csv").open(encoding="utf-8",newline="") as f:
        raw=list(csv.DictReader(f))
    fields=[n for n in raw[0] if n not in ("time_s","phase")]
    entries=[];previous=-1
    for row,frame in zip(raw,frames["frames"],strict=True):
        t=float(row["time_s"]);check(t==frame["time_s"] and t>previous,"Pose/trace clock mismatch")
        previous=t;poses=frame["poses"]
        check(len(poses)==len(links) and all(len(p)==7 and abs(sum(v*v for v in p[3:])-1)<1.e-6 for p in poses),"Pose format")
        entries.append([t,row["phase"],[[round(v,7) for v in p] for p in poses],select_table(row,fields)])
    check(len(entries)==mission["samples"],"Pose count mismatch")
    stats={}
    audit=base/"audit.json"
    if audit.is_file():
        groups=read_json(audit).get("runs",{})
        stats=groups.get(dirname,groups.get(f"{case}-{ms}ms",{}))
    outcome=mission.get("outcome")
    if not outcome and "passed" in stats:outcome="passed" if stats["passed"] else "criteria missed"
    if "held" in stats:outcome="held during proof" if stats["held"] else "grip criteria missed"
    is_place=family.startswith("scout-place")
    if is_place:
        if not preview:
            check(type(stats.get("placed")) is bool,"Pick-and-place outcome needs its independent audit")
        if stats.get("placed") is True:outcome="placed and withdrawn"
        elif stats.get("placed") is False:
            checks=stats["checks"]
            if checks["supported_at_destination"]:
                missed=[title for flag,title in (("lifted","lift"),("settled","settling"),("withdrawn","withdrawal"))
                        if not checks[flag]]
                outcome="deposited · "+(" and ".join(missed)+" missed" if missed else "criteria missed")
            else:outcome="placement criteria missed"
        else:outcome="audit pending"
    # The reference test deliberately disables recovery feedback. Showing the physical fall is informative.
    if family=="balance-scout" and mission.get("fall_s") is not None:outcome="fell"
    if not outcome:outcome="recorded"
    tags={k:v for k,v in mission.get("events",{}).items() if isinstance(v,(int,float))}
    if mission.get("fall_s") is not None:tags["fall_s"]=mission["fall_s"]
    ident=mission.get("run_id",mission.get("name",dirname))
    guides={}
    if is_place:
        for side in ("l","r"):
            carriage=world.find(f"model[@name='balance_scout']/link[@name='carriage_{side}']")
            check(carriage is not None,"Missing lift joint child frame")
            guides[side]=[float(v) for v in carriage.findtext("pose").split()[:3]]
    return dict(family=family,case=case,ms=ms,run_id=ident,src=folder.relative_to(ROOT).as_posix(),
                sha=digest(folder/"mission.json"),world_sha=digest(folder/"world.sdf"),parts=parts,links=links,fields=fields,
                carrier=carrier_reference(world),guides=guides,rows=entries,outcome=outcome,events=tags,stats=stats)


def build(preview=False):
    runs={}
    for k in SPECS:
        for ms in (2,1):
            r=load(k,ms,preview)
            if r:runs[f"{k}-{ms}"]=r
    plans={k:read_json(RESULTS/f/p) for k,(f,_,p) in SPECS.items() if (RESULTS/f/p).exists()}
    bundle=dict(schema="loadwise-scout-view/1",runs=runs,plans=plans)
    packed=json.dumps(bundle,separators=(",",":"),allow_nan=False,ensure_ascii=True).encode("ascii")
    template=(STATIC/"scout.html").read_text(encoding="utf-8")
    for name,ext in (("STYLE","css"),("SCRIPT","js")):
        template=template.replace("{{"+name+"}}",(STATIC/("scout."+ext)).read_text(encoding="utf-8"))
    left,right=template.split("{{DATA}}")
    return left,packed,right,len(runs)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check",action="store_true");cli.add_argument("--out",type=Path,default=OUTPUT)
    cli.add_argument("--preview",action="store_true",help="Use currently complete archives in a local review file")
    args=cli.parse_args()
    if args.preview and args.out.resolve()==OUTPUT:cli.error("Choose a separate review file with --out")
    a,p,b,n=build(args.preview)
    if args.check:
        saved=args.out.read_text(encoding="utf-8")
        check(saved.startswith(a) and saved.endswith(b) and gzip.decompress(base64.b64decode(saved[len(a):-len(b)],validate=True))==p,
              "Packaged measurements or viewer source differs")
    else:
        args.out.write_bytes(a.encode()+base64.b64encode(gzip.compress(p,mtime=0))+b.encode())
    print(f"{args.out.name}: {n} host Gazebo trajectories, SHA-256 {digest(args.out)}")
