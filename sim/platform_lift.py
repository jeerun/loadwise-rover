"""Onboard elevating deck on the four-wheel cargo chassis, SI / body frame."""
import xml.etree.ElementTree as ET

from sim.forklift_world import add_box, properties
from sim.gazebo_world import inertial, values, world_sdf
from sim.parameters import SPEC, parameters

STROKES = {"low": 0., "high": .50}
GUIDE = ("guide", 2., (.44, .32, .030), (0., -.06, .275), ".22 .25 .26")
TRAY = ("platform", 2., (.48, .37, .032), (0., -.06, .364), ".28 .31 .30")
CARGO = ("cargo", SPEC["payload"]["mass_kg"], SPEC["payload"]["dimensions_m"], (0., -.13, .460), ".93 .52 .08")
MOVING_KG = TRAY[1] + CARGO[1]


def load_at(stroke):
    body = SPEC["base"]
    parts = [("base", body["mass_kg"], body["dimensions_m"], body["center_m"], ""), GUIDE]
    for name, mass, size, (x, y, z), color in (TRAY, CARGO):
        parts.append((name, mass, size, (x, y, z + stroke), color))
    mass, com, tensor = properties(parts)
    return {**parameters("empty"), "mass_kg": mass, "com_m": com, "inertia_kg_m2": tensor,
            "payload_mass_kg": CARGO[1], "profile": "onboard-platform"}


def platform_world(step):
    sdf = ET.fromstring(world_sdf("empty", step))
    model = sdf.find(".//model[@name='rover']")
    for name, mass, size, pos, color in (GUIDE, TRAY, CARGO):
        link = ET.SubElement(model, "link", name=name)
        ET.SubElement(link, "pose").text = values(pos) + " 0 0 0"
        shape = (name, mass, size, (0., 0., 0.), color)
        link.append(ET.fromstring(inertial(*properties([shape]))))
        add_box(link, shape)
    for name, kind, parent, child in (("mount", "fixed", "base", "guide"),
                                      ("elevator", "prismatic", "guide", "platform"),
                                      ("retainer", "fixed", "platform", "cargo")):
        joint = ET.SubElement(model, "joint", name=name, type=kind)
        ET.SubElement(joint, "parent").text = parent
        ET.SubElement(joint, "child").text = child
        if kind == "prismatic":
            joint.append(ET.fromstring("<axis><xyz>0 0 1</xyz><limit><lower>-0.001</lower>"
                                       "<upper>0.501</upper><effort>650</effort></limit></axis>"))
    return ET.tostring(sdf, encoding="utf-8", xml_declaration=True)
