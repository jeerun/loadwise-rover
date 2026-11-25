"""Register three existing factory vehicles on the surveyed packing apron."""
from pathlib import Path
import hashlib
import json
import xml.etree.ElementTree as ET
from sim.forklift_world import forklift_world
from sim.scout_shoulder_v2 import make_world as scout_world

ROOT=Path(__file__).resolve().parents[1]
PLAN=ROOT/"results/endurance-v2/mixed-floor/plan.json"
MODELS=("rover","pallet","carrier","balance_scout")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def compose(plan):
    facility=ROOT/plan["facility_source"]
    if sha(facility)!=plan["facility_sha256"] or sha(ROOT/plan["layout_source"])!=plan["layout_sha256"]:
        raise ValueError("Registered packing facility has changed")
    root=ET.parse(facility).getroot()
    world=root.find("world")
    world.set("name","mixed_packing")
    world.find("physics/max_step_size").text=str(plan["step_s"])
    carrier=world.find("model[@name='transfer']")
    for model in list(world.findall("model")):
        if model.findtext("static","false").lower() not in ("true","1"):
            world.remove(model)
    carrier.set("name","carrier")
    fork=ET.fromstring(forklift_world(plan["forklift_height"],plan["step_s"])).find("world")
    scout=ET.fromstring(scout_world(plan["step_s"])).find("world")
    world.append(scout.find("plugin[@name='gz::sim::systems::Contact']"))
    for model in (fork.find("model[@name='rover']"),fork.find("model[@name='pallet']"),
                  carrier,scout.find("model[@name='balance_scout']")):
        name=model.get("name")
        xyz=model.findtext("pose").split()
        model.find("pose").text=" ".join([*map(str,plan["spawn_xy_m"][name]),*xyz[2:]])
        for link in model.findall("link"):
            for sensor in link.findall("sensor"):link.remove(sensor)
        world.append(model)
    # The two independent tine sensors and two tire sensors publish positive DART contact witnesses.
    for name,link,collisions in (("rover","fork",("tine_left","tine_right")),
                                 ("balance_scout","left",("tire",)),("balance_scout","right",("tire",))):
        body=world.find(f"model[@name='{name}']/link[@name='{link}']")
        for key in collisions:
            sensor=ET.SubElement(body,"sensor",name="observe_"+key,type="contact")
            ET.SubElement(sensor,"always_on").text="true"
            ET.SubElement(sensor,"update_rate").text="50"
            contact=ET.SubElement(sensor,"contact")
            ET.SubElement(contact,"collision").text=key
            ET.SubElement(contact,"topic").text="/loadwise/crossing/contact"
    return ET.tostring(root,encoding="utf-8",xml_declaration=True)
