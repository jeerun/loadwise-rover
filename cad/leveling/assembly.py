"""Build three STEP assemblies from the archived free-rover world and a measured rolling pose."""
import argparse
import csv
from dataclasses import replace
import gzip
import hashlib
from importlib.metadata import version
import json
import math
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from cad.rover_step import Part, export_step, verify_step, xyz_mm

DRIVE = ROOT/"results/leveling-drive/active-2ms"
PLAN = ROOT/"results/leveling-drive/plan.json"
MECHANISM = ROOT/"results/leveling-study/plan.json"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def in_deck_axes(point, deck):
    """Conjugate of the archived unit quaternion maps world vectors into deck axes."""
    x,y,z,s = deck[3:]
    if not math.isclose(x*x+y*y+z*z+s*s,1,abs_tol=1e-9):
        raise ValueError("Invalid deck quaternion")
    a,b,c = (v-u for v,u in zip(point[:3],deck[:3]))
    return tuple(1000*v for v in (
        (1-2*(y*y+z*z))*a + 2*(x*y+s*z)*b + 2*(x*z-s*y)*c,
        2*(x*y-s*z)*a + (1-2*(x*x+z*z))*b + 2*(y*z+s*x)*c,
        2*(x*z+s*y)*a + 2*(y*z-s*x)*b + (1-2*(x*x+y*y))*c,
    ))


def inputs(drive=DRIVE, plan=PLAN, grade_name="descent"):
    mission=read(drive/"mission.json")
    paths=[drive/name for name in ("world.sdf","trace.csv","poses.json.gz")]
    if any(sha(p)!=mission["artifact_sha256"][p.name] for p in paths):
        raise ValueError("Rolling mission artifact checksum mismatch")
    if sha(PLAN)!=mission["plan_sha256"] or sha(MECHANISM)!=mission["mechanism_plan_sha256"]:
        raise ValueError("Rolling experiment plan mismatch")
    plans=[MECHANISM,PLAN]
    if grade_name=="climb":
        approach=ROOT/"results/leveling-drive-approach/plan.json"
        if (mission["terrain"]!="ascent" or sha(plan)!=mission["terrain_plan_sha256"]
                or sha(approach)!=mission["approach_plan_sha256"]
                or read(plan)["base_vehicle_plan_sha256"]!=mission["plan_sha256"]):
            raise ValueError("Climb terrain or approach plan mismatch")
        plans.extend((plan,approach))
    records=json.loads(gzip.decompress(paths[2].read_bytes()))
    if records["run_id"]!=mission["run_id"] or records["frame"]!="world" or records["units"]!="m":
        raise ValueError("Unknown pose source")
    with paths[1].open(newline="",encoding="utf-8") as f:
        trace=list(csv.DictReader(f))
    if len(trace)!=len(records["frames"]) or len(trace)!=mission["samples"]:
        raise ValueError("Pose and measurement counts differ")
    # Both axles occupy the ramp near its midpoint. No success condition is used for frame selection.
    route=read(plan)["geometry" if grade_name=="climb" else "route"]
    midpoint=(route["entry_x_m"]+route["exit_x_m"])/2
    idx=min(range(len(trace)),key=lambda i:abs(float(trace[i]["deck_x_m"])-midpoint))
    row=trace[idx]
    frame=records["frames"][idx]
    if abs(frame["time_s"]-float(row["time_s"]))>1e-8:
        raise ValueError("Pose and trace times differ")
    poses=dict(zip(records["link_order"],frame["poses"],strict=True))
    deck=poses["deck"]
    if abs(deck[0]-float(row["deck_x_m"]))>1e-8:
        raise ValueError("Recorded deck translation differs")
    model=ET.parse(paths[0]).find("./world/model[@name='rover']")
    links={link.attrib["name"]:link for link in model.findall("link")}
    if set(links)!=set(poses):
        raise ValueError("Recorded links differ from rover model")
    nominal_origin=xyz_mm(links["deck"])
    nominal=[]
    moving=[]
    for link_name,link in links.items():
        center=tuple(v-u for v,u in zip(xyz_mm(link),nominal_origin))
        measured=in_deck_axes(poses[link_name],deck)
        if not link_name.startswith("wheel_"):
            dot=sum(a*b for a,b in zip(poses[link_name][3:],deck[3:]))
            if not math.isclose(abs(dot),1,abs_tol=1e-9):
                raise ValueError("Non-spherical link rotates relative to deck")
        for coll in link.findall("collision"):
            name=coll.attrib["name"]
            visual=link.find(f"visual[@name='{name}']")
            color=tuple(map(float,visual.findtext("material/diffuse").split()[:3]))
            geometry=coll.find("geometry")[0]
            if geometry.tag not in ("box","sphere"):
                raise ValueError("Unexpected collision primitive")
            dims=geometry.findtext("radius" if geometry.tag=="sphere" else "size")
            dims=tuple(float(n)*1000 for n in dims.split())
            occurrence=link_name if name in ("tire","axle") else name
            local=xyz_mm(coll)
            nominal.append(Part(occurrence,geometry.tag,dims,tuple(v+u for v,u in zip(center,local)),color))
            moving.append(replace(nominal[-1],center_mm=tuple(v+u for v,u in zip(measured,local))))
    for end in ("front","rear"):
        n=next(p for p in nominal if p.name==end+"_axle")
        m=next(p for p in moving if p.name==end+"_axle")
        if abs(n.center_mm[2]-m.center_mm[2]-1000*float(row[end+"_q_m"]))>1e-5:
            raise ValueError(end+" independent pose disagrees with strut travel")
    inputs=[*paths,drive/"mission.json",*plans]
    evidence=dict(run_id=mission["run_id"],producer=mission["producer"],outcome=mission["outcome"],
                  frame="deck-centered, x forward y left z up, millimetres",
                  chosen_frame_zero_based=idx,selection="closest deck x to midpoint of fixed "+grade_name,
                  sim_time_s=float(row["time_s"]),deck_x_m=float(row["deck_x_m"]),
                  deck_pitch_deg=float(row["deck_pitch_deg"]),
                  front_travel_mm=1000*float(row["front_q_m"]),rear_travel_mm=1000*float(row["rear_q_m"]),
                  input_sha256={p.relative_to(ROOT).as_posix():sha(p) for p in inputs})
    return nominal,moving,evidence


def guides(parts):
    deck=next(p for p in parts if p.name=="deck")
    upper=deck.center_mm[2]-deck.size_mm[2]/2
    guide_color=(.50,.61,.62)
    slider_color=(.87,.47,.13)
    for end in ("front","rear"):
        axle=next(p for p in parts if p.name==end+"_axle")
        x,y,z=axle.center_mm
        # Three flat guides expose the axial slider from the right. These four solids represent
        # one simulator prismatic joint; their dimensions are proposed drawing geometry.
        center_z=upper-41
        for label,dx,dy,wx,wy in [("back",0,10,34,4),("forward",15,-1,4,18),("aft",-15,-1,4,18)]:
            parts.append(Part("illustrative_"+end+"_guide_"+label,"box",(wx,wy,82),
                              (x+dx,y+dy,center_z),guide_color))
        parts.append(Part("illustrative_"+end+"_slider","box",(22,14,80),
                          (x,y,z+axle.size_mm[2]/2+40),slider_color))
    return parts


def explode(parts):
    result=[]
    for p in parts:
        x,y,z=p.center_mm
        if p.name=="secured_cargo":
            z+=150
        if "axle" in p.name or "slider" in p.name or p.name.startswith("wheel_"):
            z-=140
        if p.name.startswith("wheel_"):
            y+=math.copysign(140,y)
        result.append(replace(p,center_mm=(x,y,z)))
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dir",type=Path)
    parser.add_argument("--climb",action="store_true",help="Use the measured active climbing rover at mid-grade")
    parser.add_argument("--export",action="store_true",help="Write each STEP to an unused file")
    parser.add_argument("--report",type=Path)
    args=parser.parse_args()
    if args.climb:
        source=ROOT/"results/leveling-climb"
        nominal,measured,evidence=inputs(source/"active-2ms",source/"plan.json","climb")
        models={"mid-climb":guides(measured)}
        if not evidence["front_travel_mm"] < 0 < evidence["rear_travel_mm"]:
            raise ValueError("Selected climbing snapshot lacks the expected opposing axle response")
    else:
        nominal,measured,evidence=inputs()
        nominal=guides(nominal)
        models={"nominal":nominal,"mid-grade":guides(measured),"exploded":explode(nominal)}
    directory=args.dir or (HERE/"climb" if args.climb else HERE)
    measurements={}
    directory.mkdir(parents=True,exist_ok=True)
    if args.export and any((directory/(k+".step")).exists() for k in models):
        raise FileExistsError("Use an empty export directory")
    for config,parts in models.items():
        file=directory/(config+".step")
        title="rolling suspension "+config
        if args.export:
            export_step(file,parts,title)
        measurements[config]=verify_step(file,parts,title)
        print(f"{config}: {len(parts)} valid named solids; bounds mm {measurements[config]['assembly_bounds_mm']}")
    if args.report:
        proof=dict(schema="loadwise-rolling-suspension-cad/1",reader="Open CASCADE XDE",
                   bindings=version("cadquery-ocp-novtk"),evidence=evidence,
                   absolute_tolerance_mm=0.0001,relative_volume_tolerance=1e-8,
                   simulated_occurrences=8,illustrative_occurrences=8,configurations=measurements)
        with args.report.open("x",encoding="utf-8",newline="\n") as out:
            json.dump(proof,out,indent=2,allow_nan=False)
            out.write("\n")


if __name__=="__main__":
    main()
