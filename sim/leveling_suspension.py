"""Generate a constrained two-axle pitch bench with physical heave pads."""
import json
from pathlib import Path
import xml.etree.ElementTree as ET

from sim.forklift_world import properties
from sim.gazebo_world import inertial, shape, values

PLAN = Path(__file__).resolve().parents[1] / "results/leveling-study/plan.json"
AXLES = ("front", "rear")


def box(name, mass, dims, center, color):
    return name, mass, dims, center, color


def add_body(model, name, center, parts):
    link = ET.SubElement(model, "link", name=name)
    ET.SubElement(link, "pose").text = values((*center, 0, 0, 0))
    link.append(ET.fromstring(inertial(*properties(parts))))
    for part_name, _, size, offset, color in parts:
        pair = shape(part_name, f"<box><size>{values(size)}</size></box>", offset, color)
        link.extend(ET.fromstring("<pair>" + pair + "</pair>"))
    return link


def joint(model, name, kind, parent, child, axis=None, limits=None):
    item = ET.SubElement(model, "joint", name=name, type=kind)
    ET.SubElement(item, "parent").text = parent
    ET.SubElement(item, "child").text = child
    if axis is not None:
        a = ET.SubElement(item, "axis")
        ET.SubElement(a, "xyz").text = axis
        bounds = ET.SubElement(a, "limit")
        for k, val in zip(("lower", "upper", "effort"), limits):
            ET.SubElement(bounds, k).text = str(val)


def bench_sdf(policy, step):
    config = json.loads(PLAN.read_bytes())["inputs"]
    deck_z = config["nominal_pad_top_z_m"] + config["tire_radius_m"] + config["neutral_axle_to_deck_m"]
    sdf = ET.Element("sdf", version="1.9")
    world = ET.SubElement(sdf, "world", name="leveling_bench")
    ET.SubElement(world, "gravity").text = f'0 0 {-config["gravity_mps2"]}'
    solver = ET.SubElement(world, "physics", name="bench", type="ignored")
    ET.SubElement(solver, "max_step_size").text = str(step)
    ET.SubElement(solver, "real_time_factor").text = "0"
    ET.SubElement(world, "plugin", filename="gz-sim-physics-system", name="gz::sim::systems::Physics")
    model = ET.SubElement(world, "model", name="bench")
    guide = add_body(model, "guide", (0, 0, deck_z), [
        box("guide_mass", config["guide_mass_kg"], (.02, .02, .02), (0, 0, 0), ".2 .2 .2")])
    guide.remove(guide.find("collision"))
    joint(model, "heave", "prismatic", "world", "guide", "0 0 1", (-.24, .1, 3000))
    add_body(model, "deck", (0, 0, deck_z), [
        box("deck", config["deck_mass_kg"], (.82,.50,.08), (0,0,0), ".12 .30 .34"),
        box("secured_cargo", config["rigid_cargo_mass_kg"], (.38,.25,.16), (0,0,.12), ".85 .46 .10")])
    joint(model, "pitch", "revolute", "guide", "deck", "0 1 0", (-.4, .4, 300))
    for tag, sign in zip(AXLES, (1, -1)):
        x = sign * config["wheelbase_m"] / 2
        radius = config["tire_radius_m"]
        axle = add_body(model, tag + "_axle", (x, 0, deck_z-config["neutral_axle_to_deck_m"]), [
            box("axle", config["axle_mass_kg"], (.044,.49,.044), (0,0,0), ".30 .37 .38")])
        for end in (-1,1):
            parts = ET.fromstring("<pair>" + shape("tire_" + ("left" if end==1 else "right"),
                f"<sphere><radius>{radius}</radius></sphere>", (0,end*config["track_m"]/2,0), ".17 .19 .20") + "</pair>")
            # Low-friction bench plates isolate vertical road input from tire scrub.
            for item in ("mu","mu2"):
                parts.find(f"collision/surface/friction/ode/{item}").text = "0.015"
            axle.extend(parts)
        if policy == "locked":
            joint(model, tag + "_strut", "fixed", "deck", tag + "_axle")
        else:
            limit = config["strut_limit_m"]
            joint(model, tag + "_strut", "prismatic", "deck", tag + "_axle", "0 0 -1",
                  (-limit, limit, config["strut_force_limit_n"]))
        # Independent world-rooted plate. A finite force servo follows its road-height request.
        pad = ET.SubElement(world, "model", name=tag + "_platform")
        depth = .04
        add_body(pad, tag + "_pad", (x, 0, config["nominal_pad_top_z_m"]-depth/2), [
            box("contact_plate", config["pad_mass_kg"], (.35,.74,depth), (0,0,0), ".41 .43 .40")])
        joint(pad, "lift", "prismatic", "world", tag + "_pad", "0 0 1",
              (-.17,.02,config["pad_force_limit_n"]))
    return ET.tostring(sdf, encoding="utf-8")


def road(t, tag, config):
    """Equivalent travel begins when the front wheel reaches the top of the descent."""
    distance = (t - config["start_s"]) * config["speed_mps"]
    x = distance - (0 if tag == "front" else config["wheelbase_m"])
    offset = config["grade"] * max(0, min(config["run_m"], x))
    velocity = config["grade"]*config["speed_mps"] if 0 < x < config["run_m"] else 0.
    return offset, velocity
