"""Fixed pickup and receiving fixtures beside a 320 mm factory passage for a free two-wheel scout."""
import json
from pathlib import Path
import xml.etree.ElementTree as ET

from sim.scout_place import make_world

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT/"results/scout-live/handling/plan.json"


def handling_world(step):
    if step not in (.001, .002):
        raise ValueError("Use the registered 1 ms or 2 ms step")
    plan = json.loads(PLAN.read_bytes())
    factory = plan["factory"]
    source = ROOT/"results/balance-scout"/f"dispatch-{round(step*1000)}ms"/"world.sdf"
    floor = ET.fromstring(source.read_bytes()).find("world")
    root = ET.fromstring(make_world(step))
    world = root.find("world")
    world.set("name", "factory_handling")
    world.remove(world.find("model[@name='floor']"))
    world.insert(0, floor.find("model[@name='ground']"))
    mother = floor.find("model[@name='rover']")
    pose = mother.find("pose")
    parts = pose.text.split()
    parts[1] = str(factory["carrier_y_m"])
    pose.text = " ".join(parts)
    world.append(mother)
    for name in ("north_wall","south_wall"):
        wall = floor.find(f"model[@name='{name}']")
        # Original housing solids are centered at x=1.4 in their link coordinates.
        ET.SubElement(wall, "pose").text = f"{factory['housing_translation_x_m']} 0 0 0 0 0"
        world.append(wall)
    tables = {"source_table":"source", "receiving_table":"receiver"}
    for model, key in tables.items():
        link = world.find(f"model[@name='{model}']/link")
        link.set("name", key)
        origin = link.find("pose")
        fields = origin.text.split()
        fields[0] = str(plan[key]["x_m"])
        origin.text = " ".join(fields)
    world.find("model[@name='specimen']/link").set("name","specimen")
    return ET.tostring(root, encoding="utf-8")

