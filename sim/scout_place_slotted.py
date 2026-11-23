"""The two static tables retain a narrow waist beside the closed support lips."""
import json
from pathlib import Path
import xml.etree.ElementTree as ET
from sim.gazebo_world import values
from sim.scout_place import make_world
from sim.scout_world import contact_sensor

PLAN=Path(__file__).resolve().parents[1]/"results/scout-place-slotted/plan.json"


def slotted_world(step):
    plan=json.loads(PLAN.read_bytes())
    root=ET.fromstring(make_world(step))
    for key,model in (("source","source_table"),("receiver","receiving_table")):
        link=root.find(f"world/model[@name='{model}']/link[@name='surface']")
        for kind in ("visual","collision"):
            link.find(f"{kind}[@name='support']/geometry/box/size").text=values(plan[key]["size_m"])
            stand=link.find(f"{kind}[@name='stand_off']/geometry/box/size")
            dims=list(map(float,stand.text.split()));dims[1]=plan[key+"_standoff_width_m"];stand.text=values(dims)
        contact_sensor(link,"support")
    return ET.tostring(root,encoding="utf-8")
