"""Register the two independent stationary forklift bays in one Gazebo world."""
import copy
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET

from sim.forklift_world import PALLET_X, PICKUP_X, forklift_world

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results/endurance-v2/twin-forklift"
PLAN = RESULTS / "plan.json"
BAYS = ("a", "b")


def plan():
    return json.loads(PLAN.read_bytes())


def world(step, offset=False):
    config = plan()
    tree = ET.fromstring(forklift_world("low", step))
    scene = tree.find("world")
    scene.set("name", "twin_forklift_workcell")
    original_truck = scene.find("model[@name='rover']")
    original_pallet = scene.find("model[@name='pallet']")
    scene.remove(original_truck)
    scene.remove(original_pallet)
    for lane, y in zip(BAYS, config["lanes_y_m"]):
        truck, pallet = copy.deepcopy(original_truck), copy.deepcopy(original_pallet)
        truck.set("name", "forklift_"+lane)
        pallet.set("name", "pallet_"+lane)
        truck.find("pose").text = f"{PICKUP_X} {y} .005 0 0 0"
        load_y = y + (config["second_pallet_offset_m"] if offset and lane=="b" else 0.)
        pallet.find("pose").text = f"{PALLET_X} {load_y} .001 0 0 0"
        for side in ("left", "right"):
            fork = truck.find("link[@name='fork']")
            sensor = ET.SubElement(fork, "sensor", name="loaded_"+side, type="contact")
            ET.SubElement(sensor, "always_on").text = "true"
            ET.SubElement(sensor, "update_rate").text = "50"
            contact = ET.SubElement(sensor, "contact")
            ET.SubElement(contact, "collision").text = "tine_"+side
            ET.SubElement(contact, "topic").text = "/loadwise/crossing/contact"
        scene.extend([truck, pallet])
    ET.SubElement(scene,"plugin",name="gz::sim::systems::Contact",filename="gz-sim-contact-system")
    return ET.tostring(tree, encoding="utf-8", xml_declaration=True)


def sha(data):
    return hashlib.sha256(data).hexdigest()
