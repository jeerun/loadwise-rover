"""Small end returns contain the loose specimen longitudinally while both hands close."""
import json
from pathlib import Path
import xml.etree.ElementTree as ET
from sim.balancing_scout import add_shape
from sim.gazebo_world import values
from sim.scout_hand_tips import combined_inertia
from sim.scout_place import HANDS
from sim.scout_place_slotted import slotted_world
from sim.scout_world import box

PLAN=Path(__file__).resolve().parents[1]/"results/scout-place-pocket/plan.json"


def pocket_world(step):
    plan=json.loads(PLAN.read_bytes());h=json.loads(HANDS.read_bytes())["hands"]
    tab=plan["pocket"];root=ET.fromstring(slotted_world(step))
    receiver=root.find("world/model[@name='receiving_table']/link")
    for kind in ("visual","collision"):
        receiver.find(f"{kind}[@name='support']/geometry/box/size").text=values(plan["receiver"]["size_m"])
        stand=receiver.find(f"{kind}[@name='stand_off']/geometry/box/size")
        dims=list(map(float,stand.text.split()));dims[1]=plan["receiver_standoff_width_m"];stand.text=values(dims)
    for tag,side in (("l",1),("r",-1)):
        pad=root.find(f"world/model[@name='balance_scout']/link[@name='pad_{tag}']")
        inner=-side*tab["ledge_inner_center_m"];center=[0,inner,h["tip_center_z_m"]]
        for kind in ("visual","collision"):
            ledge=pad.find(f"{kind}[@name='ledge']")
            ledge.find("pose").text=values((*center,0,0,0))
            ledge.find("geometry/box/size").text=values(tab["ledge_size_m"])
        tip_mass=h["tip_share_of_pad_mass_kg"];end_mass=tab["end_mass_kg"]
        parts=[(h["pad_mass_each_kg"]-tip_mass,[0,0,0],h["pad_size_m"]),(tip_mass-2*end_mass,center,tab["ledge_size_m"])]
        for name,sgn in (("heel",-1),("toe",1)):
            pos=[sgn*tab["return_x_m"],inner,tab["return_center_z_m"]]
            add_shape(pad,name,box(tab["return_size_m"]),pos,".16 .42 .45",h["pad_friction_mu"])
            parts.append((end_mass,pos,tab["return_size_m"]))
        pad.remove(pad.find("inertial"));pad.append(combined_inertia(parts))
    return ET.tostring(root,encoding="utf-8")
