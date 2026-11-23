"""Physical guided trolley crossing the scout route after the machine passage."""
import xml.etree.ElementTree as ET

from sim.gazebo_world import inertial, shape
from sim.scout_world import contact_sensor

CART_X = 2.16
START_Y = .54
START_S = 5.3
SPEED = .16
BODY = (.105, .105, .10)


def add_cart(world):
    sdf = ET.fromstring(world)
    model = ET.SubElement(sdf.find("world"), "model", name="cross_trolley")
    ET.SubElement(model, "pose").text = f"{CART_X} {START_Y} .058 0 0 0"
    link = ET.SubElement(model, "link", name="tray")
    mass = .6
    x, y, z = BODY
    inertia = [[mass*(y*y+z*z)/12, 0, 0], [0, mass*(x*x+z*z)/12, 0], [0, 0, mass*(x*x+y*y)/12]]
    link.append(ET.fromstring(inertial(mass, (0, 0, 0), inertia)))
    geom = "<box><size>" + " ".join(map(str, BODY)) + "</size></box>"
    link.extend(ET.fromstring("<parts>" + shape("trolley_shell", geom, (0, 0, 0), ".72 .23 .10") + "</parts>"))
    contact_sensor(link, "trolley_shell")
    joint = ET.SubElement(model, "joint", name="guide", type="prismatic")
    ET.SubElement(joint, "parent").text = "world"
    ET.SubElement(joint, "child").text = "tray"
    axis = ET.SubElement(joint, "axis")
    ET.SubElement(axis, "xyz").text = "0 1 0"
    limit = ET.SubElement(axis, "limit")
    for field, value in (("lower", "-1.09"), ("upper", ".01"), ("effort", ".65")):
        ET.SubElement(limit, field).text = value
    return ET.tostring(sdf, encoding="utf-8")
