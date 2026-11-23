"""Bundle true-scale side elevations from the measured terrain runs and SDF solids."""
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
from gazebo_bridge.check_forklift import body
from operator_ui.export_forklift import check, read_json, shape_list

DATA=ROOT/"results/terrain-study"
STATIC=ROOT/"operator_ui/static"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def floor_edges(xml):
    """Take the actual upper corners of each box in the plane y=0."""
    terrain=xml.find(".//model[@name='terrain']")
    if terrain is None:
        return []
    check(terrain.findtext("static")=="true","Floor must be static")
    faces=[]
    for box in terrain.findall("link/collision"):
        x,y,z,roll,pitch,yaw=map(float,box.findtext("pose").split())
        dx,dy,dz=map(float,box.findtext("geometry/box/size").split())
        check(roll==yaw==0 and abs(y)<dy/2,"Floor section is not a planar centered box")
        corners=[]
        for lx,lz in ((-dx/2,-dz/2),(-dx/2,dz/2),(dx/2,dz/2),(dx/2,-dz/2)):
            corners.append([round(x+lx*math.cos(pitch)+lz*math.sin(pitch),8),
                            round(z-lx*math.sin(pitch)+lz*math.cos(pitch),8)])
        faces.append(dict(name=box.get("name"),corners=corners))
    return faces


def read_trial(name,plan):
    folder=DATA/name
    mission=read_json(folder/"mission.json")
    surface,step=name.split("-")
    with gzip.open(folder/"poses.json.gz","rt",encoding="utf-8") as source:
        poses=json.load(source)
    check(poses["run_id"]==mission["run_id"] and mission["producer"]=="host-cpp-lockstep"
          and mission["surface"]==surface and mission["plan_sha256"]==digest(DATA/"plan.json")
          and math.isclose(mission["step_s"],int(step[:-2])*.001),"Mismatched terrain run")
    with (folder/"trace.csv").open(encoding="utf-8",newline="") as f:
        rows=list(csv.DictReader(f))
    hashes={n:digest(folder/n) for n in ("world.sdf","trace.csv","poses.json.gz","mission.json")}
    check(all(mission["artifact_sha256"][key]==hashes[key] for key in ("poses.json.gz","trace.csv","world.sdf")),
          "Playback artifacts differ from the simulator receipt")
    geom=ET.parse(folder/"world.sdf")
    shapes=shape_list(folder/"world.sdf",poses["link_order"])
    for model_name in ("rover","pallet"):
        for link in geom.findall(".//model[@name='"+model_name+"']/link"):
            for col in link.findall("collision"):
                # The drawing uses the SDF visual and its corresponding collision primitive.
                vis=next((item for item in link.findall("visual") if item.get("name")==col.get("name")),None)
                check(vis is not None and vis.findtext("pose")==col.findtext("pose") and
                      ET.tostring(vis.find("geometry")).strip()==ET.tostring(col.find("geometry")).strip(),
                      "Visual and collision geometry differ")
    panels=floor_edges(geom)
    line=plan["surfaces"][surface]["profile_xz_m"]
    expected=[(a,b) for a,b in zip(line,line[1:]) if a[0]<b[0] and max(a[1],b[1])>0]
    check(len(expected)==len(panels),"Wrong number of elevated surfaces")
    for (a,b),panel in zip(expected,panels,strict=True):
        check(all(math.dist(s,t)<2e-6 for s,t in zip((a,b),panel["corners"][1:3])),"SDF top differs from the trial plan")
    frames=[]
    carry=None
    reference=None
    for i,(r,frame) in enumerate(zip(rows,poses["frames"],strict=True)):
        t=float(r["time_s"])
        check(math.isclose(t,frame["time_s"]) and i==int(r["tick"])==frame["tick"],"Pose/trace time differs")
        parts=frame["poses"]
        base=parts[poses["link_order"].index("base")]
        load=parts[poses["link_order"].index("load")]
        qx,qy,qz,qw=base[3:]
        pitch=math.degrees(math.asin(max(-1.,min(1.,2*(qw*qy-qz*qx)))))
        check(math.isclose(pitch,float(r["pitch_deg"]),abs_tol=1e-7),"Recorded pitch differs from base quaternion")
        forward,lateral,_=body(base,[load[:3]])[0]
        check(abs(forward-float(r["pallet_forward_m"]))<1e-8 and abs(lateral-float(r["pallet_left_m"]))<1e-8,
              "Pallet displacement differs from measured body poses")
        if carry is None and r["phase"]=="carry":
            carry,reference=i,(forward,lateral)
        shift=math.dist((forward,lateral),reference) if reference is not None else None
        frames.append([t,parts,round(pitch,8),None if shift is None else round(shift,9),r["phase"]])
    check(carry is not None and frames,"No carrying phase")
    peak=max(range(carry,len(frames)),key=lambda i:abs(frames[i][2]))
    return dict(surface=surface,step_s=mission["step_s"],run_id=mission["run_id"],terminal=mission["outcome"],
                retained=mission["load_retained"],all_wheels_past_feature_s=mission["all_wheels_past_feature_s"],
                goal_x_m=plan["fixed"]["target_x_m"],frames=frames,order=poses["link_order"],parts=shapes,solids=panels,
                line=line,carry_index=carry,peak_index=peak,peak_abs_pitch_deg=abs(frames[peak][2]),
                max_planar_cargo_shift_m=max(row[3] for row in frames[carry:]),digests=hashes)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check",action="store_true")
    p.add_argument("--out",type=Path,default=ROOT/"submission/Floor-Trials.html")
    args=p.parse_args()
    plan=read_json(DATA/"plan.json")
    runs={key:read_trial(key,plan) for key in plan["order"]}
    data={"schema":"loadwise-floor-playback/1","runs":runs,"plan_sha256":digest(DATA/"plan.json")}
    template=(STATIC/"terrain.html").read_text(encoding="utf-8")
    for slot,suffix in (("CSS","css"),("JS","js")):
        template=template.replace("{{"+slot+"}}",(STATIC/("terrain."+suffix)).read_text(encoding="utf-8"))
    a,b=template.split("{{DATA}}")
    if args.check:
        shipped=args.out.read_text(encoding="utf-8")
        check(shipped.startswith(a) and shipped.endswith(b),"Floor playback templates differ")
        embedded=json.loads(gzip.decompress(base64.b64decode(shipped[len(a):-len(b)],validate=True)))
        check(embedded==data,"Embedded floor motion or receipt differs")
    else:
        raw=json.dumps(data,separators=(",",":"),allow_nan=False).encode()
        encoded=base64.b64encode(gzip.compress(raw,mtime=0)).decode()
        args.out.write_text(a+encoded+b,encoding="utf-8",newline="\n")
    print(f"{args.out.name}: {len(runs)} terrain trials; {digest(args.out)}")


if __name__=="__main__":
    main()

