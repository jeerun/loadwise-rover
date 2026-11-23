"""Two independently actuated folding ground-contact levers on the free balancing chassis."""
import json
import xml.etree.ElementTree as ET
from pathlib import Path

from sim.balancing_scout import add_shape, world_sdf
from sim.gazebo_world import inertial, values
from sim.scout_world import contact_sensor, diagonal

PLAN = Path(__file__).resolve().parents[1] / "results/scout-righting/plan.json"


def make_world(step, direction, plan):
    root = ET.fromstring(world_sdf(step))
    scene = root.find("world")
    ET.SubElement(scene, "plugin", filename="gz-sim-contact-system", name="gz::sim::systems::Contact")
    model = scene.find("model[@name='balance_scout']")
    pose = model.find("pose")
    coords = pose.text.split()
    if direction == "back":
        coords[4] = str(-float(coords[4]))
    pose.text = " ".join(coords)
    # One floor-mounted sensor reports shell, pad and tire contacts through the same topic.
    floor = scene.find("model[@name='floor']/link")
    contact_sensor(floor, "slab")
    g = plan["geometry"]
    width, length, mass = g["arm_width_m"], g["arm_length_m"], g["arm_mass_each_kg"]
    for side, sign in (("left", 1), ("right", -1)):
        name = side + "_lever"
        link = ET.SubElement(model, "link", name=name)
        ET.SubElement(link, "pose").text = values((0, sign*g["half_span_m"], g["pivot_z_m"], 0, 0, 0))
        j = mass*(length**2+width**2)/12
        link.append(ET.fromstring(inertial(mass, (0,0,length/2), diagonal(j,j,mass*width**2/6))))
        add_shape(link, "beam", f"<box><size>{values((width,width,length))}</size></box>", (0,0,length/2), ".8 .5 .14", .8)
        radius = g["tip_radius_m"]
        add_shape(link, "pad", f"<sphere><radius>{radius}</radius></sphere>", (0,0,length), ".15 .2 .23", .8)
        joint = ET.SubElement(model, "joint", name=side+"_hinge", type="revolute")
        ET.SubElement(joint, "parent").text = "body"
        ET.SubElement(joint, "child").text = name
        axis = ET.SubElement(joint, "axis")
        ET.SubElement(axis, "xyz").text = "0 1 0"
        lim = ET.SubElement(axis, "limit")
        for key, val in (("lower", -2.8), ("upper", 2.8), ("effort", plan["servo"]["limit_nm"])):
            ET.SubElement(lim, key).text = str(val)
    return ET.tostring(root, encoding="utf-8")
