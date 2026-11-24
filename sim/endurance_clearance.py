"""Conservative geometric clearance bounds from the rigid SDF in the neutral body frame."""
import argparse
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET

from sim.endurance import CORNERS, MODEL_ID, SPEC, model_sha256, wheel_center
from sim.gazebo_world import world_sdf


def dot(a,b):
    return sum(x*y for x,y in zip(a,b))


def support_gap(box,center,axis,radius,width):
    p,half,basis=box
    delta=[v-w for v,w in zip(center,p)]
    # A positive separation on any tested plane certifies clearance. A missed
    # separating plane only reduces the reported bound.
    directions=[*basis,axis,delta]
    close=[0.,0.,0.]
    for b,h in zip(basis,half):
        projected=max(-h,min(h,dot(delta,b)))
        for i in range(3):
            close[i]+=b[i]*projected
        directions.append([b[1]*axis[2]-b[2]*axis[1],b[2]*axis[0]-b[0]*axis[2],b[0]*axis[1]-b[1]*axis[0]])
    directions.append([v-w for v,w in zip(delta,close)])
    best=-math.inf
    for vector in directions:
        mag=math.hypot(*vector)
        if mag<1e-9:
            continue
        normal=[v/mag for v in vector]
        cosine=min(1.,abs(dot(axis,normal)))
        tire_extent=width/2*cosine+radius*math.sqrt(1.-cosine*cosine)
        body_extent=sum(h*abs(dot(b,normal)) for h,b in zip(half,basis))
        best=max(best,abs(dot(delta,normal))-body_extent-tire_extent)
    return best


def inspect(profile):
    sdf=ET.fromstring(world_sdf(profile,model_id=MODEL_ID))
    body=sdf.find(".//model[@name='rover']/link[@name='base']")
    boxes={}
    for item in body.findall("collision"):
        x,y,z,rx,ry,rz=map(float,item.findtext("pose").split())
        if rx or rz:
            raise ValueError("Unexpected rigid body orientation")
        half=[float(n)/2 for n in item.findtext("geometry/box/size").split()]
        c,s=math.cos(ry),math.sin(ry)
        boxes[item.get("name")]=([x,y,z],half,[(c,0.,-s),(0.,1.,0.),(s,0.,c)])
    floor=min(p[2]-sum(h*abs(v[2]) for h,v in zip(half,basis)) for p,half,basis in boxes.values())
    radius,width,limit=SPEC["wheel_radius_m"],SPEC["wheel_width_m"],SPEC["steer_limit_rad"]
    steps=140
    padding=math.hypot(radius,width/2)*limit/steps
    best=(math.inf,None,None,None)
    for tag in CORNERS:
        pos=wheel_center(tag)
        for i in range(steps+1):
            angle=-limit+2*i*limit/steps
            axis=(-math.sin(angle),math.cos(angle),0.)
            for name,box in boxes.items():
                bound=support_gap(box,pos,axis,radius,width)-padding
                if bound<best[0]:
                    best=(bound,tag,name,angle)
    cargo=boxes.get("cargo")
    tray=boxes["tray"]
    vertical_gap=cargo[0][2]-cargo[1][2]-tray[0][2]-tray[1][2] if cargo else None
    tray_edge_margin=min(tray[1][i]-abs(cargo[0][i]-tray[0][i])-cargo[1][i] for i in (0,1)) if cargo else None
    passed=(floor>=.04499 and best[0]>0. and (not cargo or (abs(vertical_gap)<1e-9 and tray_edge_margin>=0.)))
    return dict(profile=profile,passed=passed,body_floor_clearance_m=floor,minimum_certified_sweep_clearance_m=best[0],
                limiting_wheel=best[1],limiting_component=best[2],angle_rad=best[3],
                steering_range_rad=[-limit,limit],angle_samples_per_wheel=steps+1,between_sample_padding_m=padding,
                fixed_body_colliders=len(boxes),cargo_tray_vertical_gap_m=vertical_gap,tray_edge_margin_m=tray_edge_margin)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report",type=Path,required=True)
    args=parser.parse_args()
    rows=[inspect(name) for name in SPEC["profiles"]]
    result=dict(schema="loadwise-fixed-geometry-clearance/1",model_id=MODEL_ID,model_sha256=model_sha256(),
                frames="wheel post-steer axis, all other parts in neutral vehicle frame",profiles=rows,
                scope="fixed body against each cylindrical tire across its complete steering angle; associated hub bearings excluded",
                passed=all(r["passed"] for r in rows))
    args.report.parent.mkdir(parents=True,exist_ok=True)
    args.report.write_text(json.dumps(result,indent=2)+"\n",encoding="utf8")
    print(json.dumps(rows))
    raise SystemExit(0 if result["passed"] else 1)
