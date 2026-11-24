"""Build a Gazebo test world with a nine-link Endurance assembly and real wheel contact geometry."""
import math
import xml.etree.ElementTree as ET

from sim.endurance import CORNERS, SPEC, aggregate, parts, wheel_center
from sim.gazebo_world import inertial, values, world_sdf


def field(node, name, text):
    ET.SubElement(node, name).text = str(text)


def geometry(link, part, origin):
    center = [a-b for a,b in zip(part["center_m"], origin)]
    rpy = list(part["rpy_rad"])
    wheel = part["shape"] == "cylinder_y"
    if wheel:
        rpy[0] = math.pi/2  # SDFormat cylinders use the local Z axis.
    color = "0.91 0.31 0.04" if part["name"] == "cargo" else "0.12 0.15 0.16"
    for kind in ("collision", "visual"):
        item = ET.SubElement(link, kind, name="tire" if wheel and part["link"] == link.get("name") else part["name"])
        field(item, "pose", values([*center, *rpy]))
        geom = ET.SubElement(item, "geometry")
        if wheel:
            cylinder = ET.SubElement(geom, "cylinder")
            field(cylinder, "radius", part["dimensions_m"][0]/2)
            field(cylinder, "length", part["dimensions_m"][1])
        else:
            field(ET.SubElement(geom, "box"), "size", values(part["dimensions_m"]))
        if kind == "collision":
            ode = ET.SubElement(ET.SubElement(ET.SubElement(item, "surface"), "friction"), "ode")
            for key in ("mu", "mu2"):
                field(ode, key, SPEC["friction_mu"])
        else:
            field(ET.SubElement(item, "material"), "diffuse", color + " 1")


def world(profile, dt, locked):
    if not math.isfinite(dt) or not 0 < dt <= 0.02:
        raise ValueError("The physical integration step must be in (0, 0.02] s")
    # Keep the identical floor, solver and source-independent startup condition.
    base_world = ET.fromstring(world_sdf("empty", dt))
    scene = base_world.find("world")
    scene.find("gravity").text = f"0 0 -{SPEC['gravity_mps2']}"
    for tag in ("mu", "mu2"):
        scene.find(f"model[@name='ground']//{tag}").text = str(SPEC["friction_mu"])
    scene.remove(scene.find("model[@name='rover']"))
    model = ET.SubElement(scene, "model", name="rover")
    field(model, "pose", values([0, 0, SPEC["initial_floor_gap_m"], 0, 0, 0]))
    items = parts(profile)
    names = ["base"] if locked else ["base", *(name+"_"+tag for tag in CORNERS for name in ("knuckle", "wheel"))]
    for name in names:
        link = ET.SubElement(model, "link", name=name)
        origin = [0.,0.,0.] if name == "base" else wheel_center(name[-2:])
        field(link, "pose", values([*origin, 0, 0, 0]))
        attached = items if locked else [p for p in items if p["link"] == name]
        mass, center, tensor = aggregate(attached)
        link.append(ET.fromstring(inertial(mass, [a-b for a,b in zip(center, origin)], tensor)))
        for item in attached:
            geometry(link, item, origin)
    if not locked:
        for tag in CORNERS:
            for kind, parent, child, direction, limit, effort in (
                    ("steer", "base", "knuckle_"+tag, "0 0 1", SPEC["steer_limit_rad"], SPEC["steer_effort_nm"]),
                    ("spin", "knuckle_"+tag, "wheel_"+tag, "0 1 0", 1e16,
                     max(SPEC["drive_force_n"], SPEC["brake_force_n"])*SPEC["wheel_radius_m"]/4)):
                joint = ET.SubElement(model, "joint", name=kind+"_"+tag, type="revolute")
                field(joint, "parent", parent)
                field(joint, "child", child)
                axis = ET.SubElement(joint, "axis")
                field(axis, "xyz", direction)
                bounds = ET.SubElement(axis, "limit")
                for key,value in (("lower", -limit), ("upper", limit), ("effort", effort)):
                    field(bounds, key, value)
                if kind == "steer":
                    field(bounds, "velocity", SPEC["steer_rate_rad_s"])
    return ET.tostring(base_world, encoding="unicode")
