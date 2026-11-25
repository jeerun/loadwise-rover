"""Open, level pad for a loaded turn using the recorded third-tier reach truck."""
from functools import lru_cache
import gzip
import hashlib
import json
import math
import xml.etree.ElementTree as ET

from gazebo_bridge.shipping_matrix_world import RESULTS
from sim.gazebo_world import values

SLOT = "F-N2-L3-B5"
SEED = RESULTS / SLOT
SEED_RUN = "matrix-pick-6b9d0d6f8e5bd174"
SEED_SEQUENCE = 1743
HEIGHTS = {"low": 0.455, "high": 2.8317}


def sha256(data):
    return hashlib.sha256(data).hexdigest()


@lru_cache(maxsize=1)
def seed():
    receipt = json.loads((SEED / "trial.json").read_bytes())
    source_world = (SEED / "world.sdf").read_bytes()
    recorded = (SEED / "poses.json.gz").read_bytes()
    if (receipt["run_id"] != SEED_RUN or sha256(source_world) != receipt["world_sha256"]
            or sha256(recorded) != receipt["files"]["poses.json.gz"]):
        raise ValueError("The registered reach truck and loaded fork observation are required")
    track = json.loads(gzip.decompress(recorded))
    frame = next(row for row in track["frames"] if row["seq"] == SEED_SEQUENCE)
    return source_world, track["link_order"], frame


def orientation(x, y, z, w):
    return (math.atan2(2*(w*x+y*z), 1-2*(x*x+y*y)),
            math.asin(max(-1., min(1., 2*(w*y-z*x)))),
            math.atan2(2*(w*z+x*y), 1-2*(y*y+z*z)))


def world(height, step):
    if height not in HEIGHTS or step not in (0.001, 0.0005):
        raise ValueError("Select a registered lift height and solver timestep")
    raw, order, observation = seed()
    tree = ET.fromstring(raw)
    scene = tree.find("world")
    scene.set("name", "shipping_loaded_turn")
    scene.find("physics/max_step_size").text = str(step)
    retained = {"rover", "pallet", "selected_carton", "ground"}
    for model in list(scene.findall("model")):
        if model.get("name") not in retained:
            scene.remove(model)
    rover = scene.find("model[@name='rover']")
    q0 = HEIGHTS[height]
    ground_gap = .005
    initial_yaw = float(rover.findtext("pose").split()[5])
    rover.find("pose").text = values((0, 0, ground_gap, 0, 0, initial_yaw))
    # The physical fork starts at q0, but the SDF joint is zero at assembly.
    # Translate its two stops equally so the physical 0..2.90 m stroke is intact.
    fork = rover.find("link[@name='fork']")
    ET.SubElement(fork, "pose").text = values((0, 0, q0, 0, 0, 0))
    limits = rover.find("joint[@name='lift']/axis/limit")
    for bound in ("lower", "upper"):
        node = limits.find(bound)
        node.text = format(float(node.text) - q0, ".12g")
    poses = observation["poses"]
    fork_origin = poses["rover"][order["rover"].index("fork")][:3]
    for name in ("pallet", "selected_carton"):
        pose = poses[name][0]
        x, y, z = (pose[i] - fork_origin[i] for i in range(3))
        scene.find(f"model[@name='{name}']/pose").text = values(
            (x, y, ground_gap + q0 + z, *orientation(*pose[3:])))
    return ET.tostring(tree, encoding="utf-8", xml_declaration=True)
