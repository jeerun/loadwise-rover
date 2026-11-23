"""Build the small factory passage and floor-launched differential scout."""
import json
from pathlib import Path
import xml.etree.ElementTree as ET

from sim.gazebo_world import inertial, shape, values, world_sdf

PLAN = Path(__file__).resolve().parents[1] / "results/scout-transfer/plan.json"
LINKS = ("mother", "scout", "wheel_l", "wheel_r", "caster")


def box(dims):
    return f"<box><size>{values(dims)}</size></box>"


def sphere(radius):
    return f"<sphere><radius>{radius}</radius></sphere>"


def diagonal(ix, iy, iz):
    return [[ix, 0, 0], [0, iy, 0], [0, 0, iz]]


def contact_sensor(link, collision):
    sensor = ET.SubElement(link, "sensor", name="monitor_" + collision, type="contact")
    ET.SubElement(sensor, "always_on").text = "true"
    config = ET.SubElement(sensor, "contact")
    ET.SubElement(config, "collision").text = collision
    ET.SubElement(config, "topic").text = "/loadwise/crossing/contact"


def geometry(link, name, geom, position, color):
    pair = ET.fromstring("<parts>" + shape(name, geom, position, color) + "</parts>")
    link.extend(pair)


def make_world(case, step):
    plan = json.loads(PLAN.read_bytes())
    g = plan["geometry"]
    root = ET.fromstring(world_sdf(plan["mother_profile"], step))
    scene = root.find("world")
    ET.SubElement(scene, "plugin", filename="gz-sim-contact-system", name="gz::sim::systems::Contact")
    contact_sensor(scene.find("model[@name='rover']/link[@name='base']"), "deck")
    inner = plan["cases"][case]["opening_m"] / 2
    for name, side in (("north_wall", 1), ("south_wall", -1)):
        wall = ET.SubElement(scene, "model", name=name)
        ET.SubElement(wall, "static").text = "true"
        link = ET.SubElement(wall, "link", name="machine")
        start, end, edge, h = (g[k] for k in ("wall_from_x_m", "wall_to_x_m", "wall_outside_y_m", "wall_height_m"))
        geometry(link, "housing", box([end-start, edge-inner, h]), [(start+end)/2, side*(edge+inner)/2, h/2], ".24 .41 .40")
        contact_sensor(link, "housing")
    robot = ET.SubElement(scene, "model", name="scout")
    ET.SubElement(robot, "pose").text = values((0, 0, g["initial_drop_m"], 0, 0, 0))

    def link(name, pos, mass, tensor, solid, color):
        el = ET.SubElement(robot, "link", name=name)
        ET.SubElement(el, "pose").text = values((*pos, 0, 0, 0))
        el.append(ET.fromstring(inertial(mass, (0,0,0), tensor)))
        geometry(el, "shell" if name == "body" else "tire", solid, (0,0,0), color)
        return el

    dx, dy, dz = g["scout_body_size_m"]
    mass = g["body_mass_kg"]
    link("body", [0,0,g["scout_body_center_z_m"]], mass, diagonal(
        mass*(dy*dy+dz*dz)/12, mass*(dx*dx+dz*dz)/12, mass*(dx*dx+dy*dy)/12),
        box((dx,dy,dz)), ".83 .55 .16")
    for name, pos, radius, mass in (
        ("wheel_l",[g["wheel_x_m"],g["wheel_half_track_m"],g["wheel_radius_m"]],g["wheel_radius_m"],g["wheel_mass_kg"]),
        ("wheel_r",[g["wheel_x_m"],-g["wheel_half_track_m"],g["wheel_radius_m"]],g["wheel_radius_m"],g["wheel_mass_kg"]),
        ("caster",[g["caster_x_m"],0,g["caster_radius_m"]],g["caster_radius_m"],g["caster_mass_kg"])):
        inertia = .4*mass*radius*radius
        link(name, pos, mass, diagonal(inertia,inertia,inertia), sphere(radius), ".13 .17 .18")
        joint = ET.SubElement(robot, "joint", name="spin_"+name, type="ball" if name=="caster" else "revolute")
        ET.SubElement(joint,"parent").text="body"
        ET.SubElement(joint,"child").text=name
        if name!="caster":
            axis = ET.SubElement(joint,"axis")
            ET.SubElement(axis,"xyz").text="0 1 0"
            limit = ET.SubElement(axis, "limit")
            ET.SubElement(limit,"lower").text="-1e16"
            ET.SubElement(limit,"upper").text="1e16"
            ET.SubElement(limit,"effort").text=str(plan["control"]["wheel_torque_limit_nm"])
    return ET.tostring(root, encoding="utf-8")
