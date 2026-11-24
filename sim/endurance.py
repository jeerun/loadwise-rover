"""Rigid mass and support geometry of the Endurance cargo prototype in its body frame."""
import hashlib
import json
import math
from pathlib import Path

SPEC = json.loads(Path(__file__).with_name("endurance-v2.json").read_bytes())
MODEL_ID = SPEC["model_id"]
CORNERS = ("fl", "fr", "rl", "rr")


def model_sha256():
    encoded = json.dumps(SPEC, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def wheel_center(tag):
    return [SPEC["contact_half_length_m"] * (1 if tag[0] == "f" else -1),
            SPEC["contact_half_width_m"] * (1 if tag[1] == "l" else -1), SPEC["wheel_radius_m"]]


def member(name, mass, size, center, *, pitch=0.0, shape="box", link="base"):
    return dict(name=name, link=link, shape=shape, dimensions_m=list(size), center_m=list(center),
                rpy_rad=[0.0, pitch, 0.0], mass_kg=mass)


def parts(profile):
    """Every component has an equivalent solid and mass; all centers are in the floor datum."""
    cargo = SPEC["profiles"][profile]
    case_x, case_y, case_z = cargo or SPEC["profiles"]["low_centered"]
    items = [member(*row) for row in SPEC["fixed_parts"]]
    cassette = SPEC["cassette"]
    case_size = SPEC["payload"]["dimensions_m"]
    deck_size = cassette["tray_dimensions_m"]
    deck_top = case_z - case_size[2] / 2
    lower = cassette["lower_pivot_z_m"]
    upper = deck_top - deck_size[2]
    length = cassette["arm_length_m"]
    angle = math.asin((upper - lower) / length)
    pivot_x = cassette["pivot_x_m"]
    for side, sign in (("l", 1), ("r", -1)):
        for label, direction in (("forward", -1), ("aft", 1)):
            y = sign * (cassette["track_half_width_m"] + direction * cassette["arm_lane_offset_m"])
            items.append(member(f"arm_{side}_{label}", cassette["arm_mass_kg"],
                                (length, cassette["arm_width_m"], cassette["arm_depth_m"]),
                                (pivot_x, y, (lower + upper) / 2), pitch=direction * angle))
    items.append(member("tray", cassette["tray_mass_kg"], deck_size,
                        (pivot_x, 0, deck_top - deck_size[2]/2)))
    for tag in CORNERS:
        x, y, _ = wheel_center(tag)
        side = 1 if y > 0 else -1
        fore = 1 if x > 0 else -1
        latch_size = cassette["latch_dimensions_m"]
        items.append(member("latch_" + tag, cassette["latch_mass_kg"], latch_size,
                            (case_x + fore * (case_size[0]/2 + latch_size[0]/2),
                             case_y + side * case_size[1]*0.36, deck_top + latch_size[2]/2)))
        items.append(member("carrier_" + tag, SPEC["knuckle_mass_kg"], SPEC["knuckle_dimensions_m"],
                            wheel_center(tag), link="knuckle_" + tag))
        diameter = 2 * SPEC["wheel_radius_m"]
        items.append(member("tire_" + tag, SPEC["wheel_mass_kg"], (diameter, SPEC["wheel_width_m"], diameter),
                            wheel_center(tag), link="wheel_" + tag, shape="cylinder_y"))
    if cargo is not None:
        items.append(member("cargo", SPEC["payload"]["mass_kg"], case_size, cargo))
    return items


def aggregate(items):
    mass = sum(p["mass_kg"] for p in items)
    center = [sum(p["mass_kg"] * p["center_m"][i] for p in items) / mass for i in range(3)]
    tensor = [[0.0] * 3 for _ in range(3)]
    for p in items:
        m = p["mass_kg"]
        x, y, z = p["dimensions_m"]
        if p["shape"] == "cylinder_y":
            radial = m * (3 * (x/2)**2 + y*y) / 12
            xx, yy, zz = radial, m*(x/2)**2/2, radial
        else:
            xx, yy, zz = (m*(y*y+z*z)/12, m*(x*x+z*z)/12, m*(x*x+y*y)/12)
        c, s = math.cos(p["rpy_rad"][1]), math.sin(p["rpy_rad"][1])
        own = ((c*c*xx+s*s*zz, 0., c*s*(zz-xx)),
               (0., yy, 0.), (c*s*(zz-xx), 0., s*s*xx+c*c*zz))
        r = [v-origin for v,origin in zip(p["center_m"], center)]
        r2 = sum(v*v for v in r)
        for i in range(3):
            for j in range(3):
                tensor[i][j] += own[i][j] + m*((r2 if i == j else 0.) - r[i]*r[j])
    return mass, center, tensor


def parameters(profile):
    items = parts(profile)
    mass, center, tensor = aggregate(items)
    return dict(model_id=MODEL_ID, model_sha256=model_sha256(), version=SPEC["version"], profile=profile,
                mass_kg=mass, com_m=center, inertia_kg_m2=tensor,
                payload_mass_kg=sum(p["mass_kg"] for p in items if p["name"] == "cargo"),
                support_half_m=[SPEC["contact_half_length_m"], SPEC["contact_half_width_m"]],
                friction_mu=SPEC["friction_mu"], drive_force_n=SPEC["drive_force_n"],
                brake_force_n=SPEC["brake_force_n"])
