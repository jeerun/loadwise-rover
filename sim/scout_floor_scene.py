"""Actual SDF visual geometry, identities and route for the live factory scout."""
from pathlib import Path
import xml.etree.ElementTree as ET

from sim.scout_live_scene import scene_from_sdf

ROOT = Path(__file__).resolve().parents[1]
ALIASES = {("ground","floor"):"floor", ("rover","base"):"mother",
           ("north_wall","machine"):"north_wall", ("south_wall","machine"):"south_wall",
           ("floor_cable","surface"):"floor_cable", ("floor_ramp","surface"):"floor_ramp",
           ("cross_trolley","tray"):"trolley"}


def world_bytes(mode="dispatch",step=.002):
    if step not in (.002,.001):
        raise ValueError("Use the archived 1 or 2 ms dispatch step")
    if mode=="terrain":
        from sim.scout_floor_course import course_world
        return course_world(step,True)
    trial = "dispatch-2ms" if step==.002 else "dispatch-1ms-repeat"
    archived = (ROOT/"results/balance-scout"/trial/"world.sdf").read_bytes()
    if mode in ("crossing","straight"):
        from sim.scout_crossing import add_cart
        return add_cart(archived)
    if mode!="dispatch":
        raise ValueError(f"Unknown factory mode {mode}")
    return archived


def world_bindings(sdf):
    result = {}
    for model in ET.fromstring(sdf).findall("world/model"):
        for link in model.findall("link"):
            if not link.findall("visual"):
                continue
            pair = model.get("name"),link.get("name")
            key = ALIASES.get(pair,pair[1])
            if key in result:
                raise ValueError(f"Ambiguous link name {key}")
            result[key]=pair
    return result


def scene_from_world(sdf):
    scene = scene_from_sdf(sdf)
    visual_links = [l for l in scene["links"] if l["visuals"]]
    for key,link in zip(world_bindings(sdf),visual_links,strict=True):
        link["name"]=key
    scene["links"] = visual_links
    scene["scenarios"] = ["dispatch","terrain","crossing","straight"]
    scene["trajectory"] = {"station_x_m":2.5, "wall_interval_x_m":[1.1,1.7], "wall_gap_m":.32}
    scene["sim_step_s"] = float(ET.fromstring(sdf).findtext("world/physics/max_step_size"))
    return scene


def floor_scene(mode="dispatch",step=.002):
    return scene_from_world(world_bytes(mode,step))
