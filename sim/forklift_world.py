"""Generate the free-pallet fork experiment on the original four-wheel Gazebo plant."""
import argparse
from pathlib import Path
import xml.etree.ElementTree as ET

from sim.gazebo_world import inertial, shape, shift_term, values, world_sdf
from sim.parameters import SPEC


HEIGHTS = {"low": 0.14, "high": 0.45}  # carriage travel, metres
PALLET_X = 1.30
PICKUP_X = 0.61
# Each tuple is name, mass (kg), box dimensions (m), local center (m), RGB.
MACHINE = (
    ("counterweight", 28., (.30, .38, .22), (-.19, 0., .355), ".14 .25 .28"),
    ("mast_left", 2., (.045, .045, .78), (.307, .185, .51), ".16 .27 .29"),
    ("mast_right", 2., (.045, .045, .78), (.307, -.185, .51), ".16 .27 .29"),
)
FORK = (
    ("carriage", 3., (.055, .40, .15), (.355, 0., .115), ".97 .59 .07"),
    ("tine_left", 1.5, (.60, .065, .025), (.6625, .115, .0475), ".37 .45 .47"),
    ("tine_right", 1.5, (.60, .065, .025), (.6625, -.115, .0475), ".37 .45 .47"),
)
LOAD = (
    ("pallet_deck", 1.50, (.44, .49, .020), (0., 0., .092), ".53 .34 .19"),
    ("runner_left", .50, (.44, .035, .082), (0., .213, .041), ".63 .42 .23"),
    ("runner_center", .50, (.44, .035, .082), (0., 0., .041), ".63 .42 .23"),
    ("runner_right", .50, (.44, .035, .082), (0., -.213, .041), ".63 .42 .23"),
    ("cargo", 30., tuple(SPEC["payload"]["dimensions_m"]), (0., 0., .182), ".94 .51 .10"),
)


def properties(parts):
    mass = sum(p[1] for p in parts)
    center = [sum(p[1] * p[3][i] for p in parts) / mass for i in range(3)]
    tensor = [[0.0] * 3 for _ in range(3)]
    for _, m, dims, pos, _ in parts:
        offset = [a - b for a, b in zip(pos, center)]
        for i in range(3):
            for j in range(3):
                tensor[i][j] += m * shift_term(offset, i, j)
            tensor[i][i] += m * sum(d*d for j, d in enumerate(dims) if j != i) / 12
    return mass, center, tensor


def translated(parts, x, z):
    return [(name, mass, dims, (c[0]+x, c[1], c[2]+z), color) for name, mass, dims, c, color in parts]


def loaded_parameters(height):
    travel = HEIGHTS[height]
    base = SPEC["base"]
    base_part = ("base", base["mass_kg"], base["dimensions_m"], base["center_m"], "")
    # At rest on the tines, the deck underside meets the tine top.
    parts = [base_part, *MACHINE, *translated(FORK, 0., travel),
             *translated(LOAD, PALLET_X-PICKUP_X, travel+.060-.082)]
    mass, center, tensor = properties(parts)
    return dict(mass_kg=mass, com_m=center, inertia_kg_m2=tensor, payload_mass_kg=30.,
                support_half_m=[SPEC["contact_half_length_m"], SPEC["contact_half_width_m"]],
                friction_mu=SPEC["friction_mu"], drive_force_n=SPEC["drive_force_n"], brake_force_n=SPEC["brake_force_n"])


def add_box(link, part):
    name, _, dims, center, color = part
    xml = shape(name, f"<box><size>{values(dims)}</size></box>", center, color)
    link.extend(ET.fromstring("<pair>"+xml+"</pair>"))


def add_link(model, name, parts):
    link = ET.SubElement(model, "link", name=name)
    link.append(ET.fromstring(inertial(*properties(parts))))
    for part in parts:
        add_box(link, part)
    return link


def forklift_world(height, step=0.002):
    if height not in HEIGHTS or step not in (0.001, 0.002):
        raise ValueError("Choose a declared lift height and physics step.")
    sdf = ET.fromstring(world_sdf("empty", step))
    world = sdf.find("world")
    rover = world.find("model[@name='rover']")
    add_link(rover, "mast_assembly", MACHINE)
    fixed = ET.SubElement(rover, "joint", name="mast_mount", type="fixed")
    ET.SubElement(fixed, "parent").text = "base"
    ET.SubElement(fixed, "child").text = "mast_assembly"
    add_link(rover, "fork", FORK)
    lift = ET.SubElement(rover, "joint", name="lift", type="prismatic")
    ET.SubElement(lift, "parent").text = "base"
    ET.SubElement(lift, "child").text = "fork"
    axis = ET.SubElement(lift, "axis")
    ET.SubElement(axis, "xyz").text = "0 0 1"
    limit = ET.SubElement(axis, "limit")
    for key, value in (("lower", "0"), ("upper", ".52"), ("effort", "750"), ("velocity", ".32")):
        ET.SubElement(limit, key).text = value
    pallet = ET.SubElement(world, "model", name="pallet")
    ET.SubElement(pallet, "pose").text = f"{PALLET_X} 0 0.001 0 0 0"
    add_link(pallet, "load", LOAD)
    return ET.tostring(sdf, encoding="unicode")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--height", choices=HEIGHTS, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    with args.output.open("x", encoding="utf-8") as stream:
        stream.write(forklift_world(args.height))
