"""Reverse the grade of the established physical rolling fixture and lower its spawn."""
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET
from sim.gazebo_world import values
from sim.leveling_drive import mobile_sdf

PLAN = Path(__file__).resolve().parents[1]/"results/leveling-climb/plan.json"


def climb_sdf(mode, step):
    road = json.loads(PLAN.read_bytes())["geometry"]
    sdf = ET.fromstring(mobile_sdf(mode,step))
    world = sdf.find("world")
    world.set("name","rolling_ascent")
    rover = world.find("model[@name='rover']")
    start_z, end_z = road["entry_z_m"], road["exit_z_m"]
    # The unchanged vehicle is assembled for the original high plateau. Shift its
    # initial model pose as one assembly to place the four tires on the lower deck.
    ET.SubElement(rover,"pose").text = values((0,0,start_z-end_z,0,0,0))
    x0, x1 = road["entry_x_m"], road["exit_x_m"]
    pitch = -math.atan2(end_z-start_z,x1-x0)
    for part in world.findall("model[@name='terrain']/link/*"):
        if part.tag not in ("visual","collision"):
            continue
        name = part.get("name")
        size = tuple(map(float,part.findtext("geometry/box/size").split()))
        x, y, _, _, _, _ = map(float,part.findtext("pose").split())
        angle = 0.
        if name=="descent":
            part.set("name","ascent")
            x = (x0+x1)/2-math.sin(pitch)*size[2]/2
            z = (start_z+end_z)/2-math.cos(pitch)*size[2]/2
            angle = pitch
        elif name=="upper_plateau":
            part.set("name","lower_plateau")
            z = start_z-size[2]/2
        elif name=="lower_plateau":
            part.set("name","upper_plateau")
            z = end_z-size[2]/2
        else:
            raise ValueError("Unexpected road segment: "+str(name))
        part.find("pose").text = values((x,y,z,0,angle,0))
    return ET.tostring(sdf,encoding="utf-8")
