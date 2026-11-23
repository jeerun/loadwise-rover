"""Generate the registered rigid cable and low wedge on the two-wheel scout dispatch route."""
import math
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
CABLE_X, CABLE_RADIUS = .88, .003
RAMP_START, RAMP_PEAK, RAMP_END = 1.83, 2.01, 2.19
RAMP_RISE, WIDTH, PLATE_THICKNESS = .009, .44, .006


def numbers(values):
    return " ".join(format(v, ".15g") for v in values)


def surface(world, name):
    model = ET.SubElement(world, "model", name=name)
    ET.SubElement(model, "static").text = "true"
    return ET.SubElement(model, "link", name="surface")


def solid(link, name, pose, primitive, dimensions, color):
    for kind in ("collision", "visual"):
        shape = ET.SubElement(link, kind, name=name)
        ET.SubElement(shape, "pose").text = numbers(pose)
        geom = ET.SubElement(ET.SubElement(shape, "geometry"), primitive)
        for key, value in dimensions.items():
            ET.SubElement(geom, key).text = numbers(value)
        if kind == "collision":
            ode = ET.SubElement(ET.SubElement(ET.SubElement(shape, "surface"), "friction"), "ode")
            for key in ("mu", "mu2"):
                ET.SubElement(ode, key).text = ".8"
        else:
            material = ET.SubElement(shape, "material")
            for key in ("ambient", "diffuse"):
                ET.SubElement(material, key).text = color
    sensor = ET.SubElement(link, "sensor", name="monitor_"+name, type="contact")
    ET.SubElement(sensor, "always_on").text = "true"
    contact = ET.SubElement(sensor, "contact")
    ET.SubElement(contact, "collision").text = name
    ET.SubElement(contact, "topic").text = "/loadwise/crossing/contact"


def course_world(step, obstacles=True):
    if step not in (.001, .002):
        raise ValueError("Use the registered 1 ms or 2 ms physics step.")
    data = (ROOT/"results/balance-scout"/f"dispatch-{round(step*1000)}ms"/"world.sdf").read_bytes()
    if not obstacles:
        return data
    root = ET.fromstring(data)
    world = root.find("world")
    cable = surface(world, "floor_cable")
    solid(cable, "jacket", (CABLE_X, 0, 0, math.pi/2, 0, 0), "cylinder",
          {"radius": (CABLE_RADIUS,), "length": (WIDTH,)}, ".18 .16 .11 1")
    ramp = surface(world, "floor_ramp")
    segments = (("up", RAMP_START, 0., RAMP_PEAK, RAMP_RISE),
                ("down", RAMP_PEAK, RAMP_RISE, RAMP_END, 0.))
    for name, xa, za, xb, zb in segments:
        pitch = -math.atan2(zb-za, xb-xa)
        # Top-face midpoint = box origin + rotated (0, 0, thickness/2).
        x = (xa+xb)/2 - math.sin(pitch)*PLATE_THICKNESS/2
        z = (za+zb)/2 - math.cos(pitch)*PLATE_THICKNESS/2
        solid(ramp, name, (x, 0, z, 0, pitch, 0), "box",
              {"size": (math.hypot(xb-xa, zb-za), WIDTH, PLATE_THICKNESS)}, ".52 .37 .17 1")
    return ET.tostring(root, encoding="utf-8")

