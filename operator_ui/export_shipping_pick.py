"""Export the recorded Shipping F transfer with the original QNX and Gazebo sample identities."""
import argparse
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET

from isaac_bridge.capture_shipping_pick import verify as verify_camera

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "results/endurance-v2/shipping-pick"
OPTICS = ROOT / "results/endurance-review/shipping-pick"
PAGE = ROOT / "submission/Shipping-Pick.html"
TEMPLATE = ROOT / "operator_ui/static/shipping_pick.html"
FPS = 20


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(path):
    return json.loads(path.read_bytes())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def assets():
    base = OPTICS.relative_to(ROOT).as_posix()
    return (base+"/withdrawal.jpg",base+"/transfer.mp4")


def pose(node):
    values = [float(v) for v in node.findtext("pose","0 0 0 0 0 0").split()]
    require(len(values)==6 and all(math.isfinite(v) for v in values),"Invalid SDF pose")
    return values


def transform(xyz, frame):
    x,y,z=xyz
    rx,ry,rz=frame[3:]
    a,b,c=map(math.cos,(rx,ry,rz))
    u,v,w=map(math.sin,(rx,ry,rz))
    return [frame[0]+c*b*x+(c*v*u-w*a)*y+(c*v*a+w*u)*z,
            frame[1]+w*b*x+(w*v*u+c*a)*y+(w*v*a-c*u)*z,
            frame[2]-v*x+b*u*y+b*a*z]


def shapes(world, order):
    """Static boxes use their SDF world pose. Moving boxes use the measured link pose at playback."""
    parts=[]
    for model in ET.parse(world).getroot().find("world").findall("model"):
        name=model.get("name")
        if name not in (*order,"donor","receiver"):
            continue
        for link in model.findall("link"):
            index=order[name].index(link.get("name")) if name in order else -1
            for collision in link.findall("collision"):
                size=[float(v)/2 for v in collision.findtext("geometry/box/size").split()]
                corners=[transform((x*size[0],y*size[1],z*size[2]),pose(collision))
                         for x in (-1,1) for y in (-1,1) for z in (-1,1)]
                if index<0:
                    corners=[transform(transform(p,pose(link)),pose(model)) for p in corners]
                parts.append(dict(model=name,link=link.get("name"),i=index,part=collision.get("name"),corners=corners))
    require(set(p["model"] for p in parts)=={"station","selected_carton","donor","receiver"},
            "Missing physical workcell components")
    return parts


def case_data(name, report, slot):
    folder=RAW/name
    trial,guest=read(folder/"trial.json"),read(folder/"native.json")
    run=trial["run_id"]
    require(trial["mode"]==guest["mode"]=="QNX" and guest["status"]=="complete" and
            run==guest["run_id"]==report["run_id"] and trial["slot"]==report["slot"]==slot and
            trial["world_sha256"]==guest["world_sha256"]==report["world_sha256"]==sha(folder/"world.sdf") and
            guest["guest_elf_sha256"]==report["control_elf_sha256"],"Changed equipment or guest")
    for path in ("world.sdf","native.json","poses.json.gz","wire.json.gz","trace.csv","actuation.json.gz"):
        require(trial["files"][path]==sha(folder/path),f"Changed trial input {name}/{path}")
    poses=json.loads(gzip.decompress((folder/"poses.json.gz").read_bytes()))
    wire=json.loads(gzip.decompress((folder/"wire.json.gz").read_bytes()))
    applied=json.loads(gzip.decompress((folder/"actuation.json.gz").read_bytes()))["rows"]
    trace=list(csv.DictReader((folder/"trace.csv").read_text(encoding="utf-8").splitlines()))
    require(len(poses["frames"])==len(wire)==len(trace)==trial["samples"]==report["samples"]==2600 and
            poses["run_id"]==run,"Trial streams have different sample counts")
    frames=[]
    stride=round(1/(FPS*trial["control_s"]))
    require(stride==5,"Sample time differs from the movie clock")
    for ix in range(0,len(trace),stride):
        row,frame,msg=trace[ix],poses["frames"][ix],wire[ix]
        command=msg["command"].split()
        obs=msg["request"].split()
        seq,t=ix+1,float(row["time_s"])
        require(seq==int(row["seq"])==msg["seq"]==frame["seq"] and t==frame["time_s"] and
                command[:5]==["LWSP1","C",run,str(seq),row["phase"]] and
                obs[:4]==["LWSP1",run,trial["world_sha256"],str(seq)] and float(obs[4])==t and obs[5]==slot,
                "Command and link poses have different registration")
        yr,zr,fy,fz=map(float,command[5:])
        step=round(t/trial["step_s"])
        require([yr,zr,fy,fz]==[float(row[key]) for key in ("reach_goal_m","mast_goal_m","reach_force_n","mast_force_n")]
                and applied[step-1]==[step,seq,fy,fz],"Applied force and QNX reply differ")
        contacts=list(map(int,obs[-4:]))
        require(contacts==[int(row[k+"_contact"]) for k in ("left","right","donor","receiver")],
                "Displayed contacts differ from the QNX observation")
        frames.append(dict(seq=seq,t=t,phase=row["phase"],yr=yr,zr=zr,fy=fy,fz=fz,contacts=contacts,
                           bottom=float(row["box_bottom_m"]),poses=frame["poses"],wire=msg["command"]))
    return dict(frames=frames,parts=shapes(folder/"world.sdf",poses["link_order"]),run=run,world=trial["world_sha256"],
                guest=guest["guest_identity"],pid=guest["pid"],toolchain=guest["build"]["compiler"].strip(),
                elf=guest["guest_elf_sha256"],wire_sha256=trial["files"]["wire.json.gz"],stats=report)


def payload():
    plan,report,camera=read(RAW/"plan.json"),read(RAW/"report.json"),read(OPTICS/"camera.json")
    slot=plan["slot"]
    require(report["plan_sha256"]==sha(RAW/"plan.json") and report["slot"]==slot=="F-N1-L1-B1","Wrong trial plan")
    verify_camera(OPTICS,RAW/"native")
    cases={name:case_data(name,report["cases"][name],slot) for name in ("native","native-flat")}
    movie,photo=camera["film"],camera["still"]
    positive=cases["native"]["frames"]
    require(camera["run_id"]==cases["native"]["run"] and movie["fps"]==FPS and movie["frames"]==len(positive)
            and all(list(sample[:2])==[f["seq"],f["t"]] for sample,f in zip(movie["source_samples"],positive,strict=True)),
            "Film is registered to a different time series")
    hero=next(i for i,f in enumerate(positive) if [f["seq"],f["t"]]==[photo["seq"],photo["time_s"]])
    return dict(schema="loadwise-shipping-pick-player/1",slot=slot,fps=FPS,hero=hero,cases=cases,
                still="../"+assets()[0],movie="../"+assets()[1],camera_sha256=sha(OPTICS/"camera.json"),
                still_sha256=photo["sha256"],movie_sha256=movie["sha256"],contact_memory_s=plan["contact_memory_s"],
                minimum_channel_m=plan["channel_min_m"],fork_thickness_m=plan["fork_thickness_m"],support_top_m=plan["support_top_m"],
                source_y=plan["carton_center_m"][1],receiver_y=plan["receiver_xy_m"][1],carton_mass_kg=plan["carton_mass_kg"])


def render():
    template=TEMPLATE.read_text(encoding="utf-8")
    require(template.count("@@DATA@@")==1,"Missing registered replay data")
    data=json.dumps(payload(),separators=(",",":"),allow_nan=False).replace("<","\\u003c")
    return template.replace("@@DATA@@",data).encode("utf-8")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check",action="store_true")
    parser.add_argument("--out",type=Path,default=PAGE)
    args=parser.parse_args()
    page=render()
    if args.check:
        require(args.out.read_bytes()==page,"Regenerate the Shipping F transfer page")
    else:
        args.out.write_bytes(page)
    print(args.out.name,len(page),"bytes",hashlib.sha256(page).hexdigest())
