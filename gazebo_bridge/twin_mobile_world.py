"""Mobile version of the two 33 kg pallet bays, on a common flat factory floor."""
import json
import xml.etree.ElementTree as ET

from gazebo_bridge import twin_forklift_world as stationary
from sim.forklift_world import PALLET_X, PICKUP_X
from sim.scout_world import contact_sensor

ROOT = stationary.ROOT
RESULTS = ROOT / "results/endurance-v2/twin-mobile-pick"
PLAN = RESULTS / "plan.json"
ACCEPTANCE = RESULTS / "acceptance.json"
BAYS = stationary.BAYS
TAGS = ("fl", "fr", "rl", "rr")
sha = stationary.sha


def plan():
    return json.loads(PLAN.read_bytes())


def world(step, offset=False):
    p = plan()
    if step not in p["physics_steps_s"] or not isinstance(offset, bool):
        raise ValueError("Unsupported mobile bay world")
    original = stationary.plan()
    if (p["lanes_y_m"] != original["lanes_y_m"] or p["second_pallet_offset_m"] != original["second_pallet_offset_m"]
            or p["pallet_x_m"] != PALLET_X or p["pick_x_m"] != PICKUP_X):
        raise ValueError("Pallet and fork geometry differ from the registered twin bays")
    tree = ET.fromstring(stationary.world(step, offset))
    scene = tree.find("world")
    scene.set("name", "twin_mobile_transfer")
    for bay, y in zip(BAYS, p["lanes_y_m"]):
        truck = scene.find(f"model[@name='forklift_{bay}']")
        truck.find("pose").text = f"{p['start_x_m']} {y} .005 0 0 0"
    # The ground sensor observes both trucks' tires and both unrestrained loads.
    # The inherited four tine sensors observe contact with each pallet deck.
    contact_sensor(scene.find("model[@name='ground']/link"), "ground")
    return ET.tostring(tree, encoding="utf-8", xml_declaration=True)
