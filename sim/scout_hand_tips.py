"""An inward lower lip on each moving wrist, with measured clearance to a narrower shelf."""
import json
from pathlib import Path
import xml.etree.ElementTree as ET

from sim.balancing_scout import add_shape
from sim.gazebo_world import inertial, values
from sim.scout_world import box
from sim.scout_hands import make_world

PLAN=Path(__file__).resolve().parents[1]/"results/scout-hands-lipped/plan.json"


def combined_inertia(parts):
    mass=sum(m for m,_,_ in parts)
    center=[sum(m*p[i] for m,p,_ in parts)/mass for i in range(3)]
    I=[[0.]*3 for _ in range(3)]
    for m,pos,size in parts:
        d=[p-c for p,c in zip(pos,center)]
        for i in range(3):
            for j in range(3):
                if i==j:I[i][j]+=m*sum(size[k]**2/12+d[k]**2 for k in range(3) if k!=i)
                else:I[i][j]-=m*d[i]*d[j]
    return ET.fromstring(inertial(mass,center,I))


def lipped_world(step):
    root=ET.fromstring(make_world(step))
    plan=json.loads(PLAN.read_bytes())
    h=plan["hands"];mass=h["pad_mass_each_kg"];tip_mass=h["tip_share_of_pad_mass_kg"]
    tip=h["tip_size_m"]
    for side,sgn in (("l",1),("r",-1)):
        pad=root.find(f"world/model[@name='balance_scout']/link[@name='pad_{side}']")
        pos=[0,-sgn*h["tip_inner_center_m"],h["tip_center_z_m"]]
        add_shape(pad,"ledge",box(tip),pos,".15 .40 .45",h["pad_friction_mu"])
        pad.remove(pad.find("inertial"))
        pad.append(combined_inertia([(mass-tip_mass,[0,0,0],h["pad_size_m"]),(tip_mass,pos,tip)]))
    shelf=root.find("world/model[@name='test_fixture']/link[@name='shelf']")
    size=plan["shelf"]["size_m"]
    for shape in shelf.findall("*/geometry/box/size"):shape.text=values(size)
    shelf.remove(shelf.find("inertial"))
    shelf.append(combined_inertia([(plan["shelf"]["mass_kg"],[0,0,0],size)]))
    return ET.tostring(root,encoding="utf-8")
