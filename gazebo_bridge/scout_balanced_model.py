"""The scout with guided hands, dynamically balanced.

The lift column of gazebo_bridge/scout_arm_model.py stands on one side of the scout. Its aft trim puts
the centre of mass back on the centre plane, and the scout then stands and falls as it should. The
mass is still not mirror symmetric: the second moments  sum x*y dm  and  sum y*z dm  of the scout are
not zero, so pitching is coupled to roll and yaw. The scout has no heading control, both wheels get
the same torque. In a pilot of the whole factory transfer the pickup left it turning at 0.07 degrees
a second. After one metre it was 17 mm off its line and its left hand came down on the receiving
support.

Two equal steel weights inside the shell remove the coupling: one high on the left, one low on the
right, at mirrored positions along the scout. They leave the centre of mass where it is and bring
both second moments to zero. Mass, centre of mass and inertia are then those of a mirror-symmetric
vehicle, and the two hands were mirror images already. Coordinates are metres above the axle.
"""
import xml.etree.ElementTree as ET

from gazebo_bridge.scout_arm_model import arm_world
from sim.scout_hands import block

STEEL_KG_M3 = 7850.0
SECTION_M = (.006, .006)                # Each weight is a bar of this section. Its length follows from its mass.
SIDE_M, HIGH_M, LOW_M = .050, .062, .012    # Left and high for one weight, right and low for the other.
SHELL_HALF_M, SHELL_Z_M = (.038, .064), (.004, .070)


def _numbers(text, count):
    numbers = [float(value) for value in text.split()]
    if len(numbers) != count:
        raise ValueError("Unexpected vector in the scout model")
    return numbers


def moments(scout):
    """Mass, first moments along x and y, and the second moments  sum x*y dm  and  sum y*z dm  of the scout as built."""
    mass = along = across = pxy = pyz = 0.
    for link in scout.findall("link"):
        at = _numbers(link.findtext("pose", "0 0 0 0 0 0"), 6)
        inertial = link.find("inertial")
        centre = _numbers(inertial.findtext("pose", "0 0 0 0 0 0"), 6)
        if any(at[3:]) or any(centre[3:]):
            raise ValueError("Expected unrotated link and inertial frames")
        own = float(inertial.findtext("mass"))
        x, y, z = (at[i] + centre[i] for i in range(3))
        mass += own
        along += own*x
        across += own*y
        # An off-diagonal entry of the inertia tensor is minus the link's own product moment.
        pxy += own*x*y - float(inertial.findtext("inertia/ixy"))
        pyz += own*y*z - float(inertial.findtext("inertia/iyz"))
    return mass, along, across, pxy, pyz


def balanced_world(step=.001, mass_g=4):
    """Standalone SDFormat bytes of the guided scout with its two balance weights, and what changed."""
    world, record = arm_world(step, mass_g)
    root = ET.fromstring(world)
    scout = root.find("world/model[@name='balance_scout']")
    mass, along, across, pxy, pyz = moments(scout)
    if abs(across) > 1e-12:
        raise ValueError("Expected the guided scout with its centre of mass on the centre plane")
    # Two masses m at (+x, +SIDE, HIGH) and (-x, -SIDE, LOW) add nothing to the first moments,
    # m*SIDE*(HIGH - LOW) to sum y*z dm and 2*m*x*SIDE to sum x*y dm.
    weight = -pyz/(SIDE_M*(HIGH_M - LOW_M))
    forward = -pxy/(2*SIDE_M*weight)
    length = weight/(STEEL_KG_M3*SECTION_M[0]*SECTION_M[1])
    if not (0 < weight < .01 and abs(forward) + SECTION_M[0]/2 <= SHELL_HALF_M[0] and SIDE_M + SECTION_M[1]/2 <= SHELL_HALF_M[1]
            and LOW_M - length/2 >= SHELL_Z_M[0] and HIGH_M + length/2 <= SHELL_Z_M[1]):
        raise ValueError("The balance weights do not fit inside the shell")
    positions = {"balance_high": (forward, SIDE_M, HIGH_M), "balance_low": (-forward, -SIDE_M, LOW_M)}
    for name, position in positions.items():
        block(scout, name, position, (*SECTION_M, length), weight, ".55 .56 .58", .8, "weight")
        joint = ET.SubElement(scout, "joint", name="fixed_" + name, type="fixed")
        ET.SubElement(joint, "parent").text = "body"
        ET.SubElement(joint, "child").text = name
    after = moments(scout)
    if (abs(after[0] - mass - 2*weight) > 1e-15 or abs(after[1] - along) > 1e-15 or abs(after[2]) > 1e-12
            or abs(after[3]) > 1e-15 or abs(after[4]) > 1e-15):
        raise ValueError("The balance weights did not cancel the coupling")
    return ET.tostring(root, encoding="utf-8"), record | dict(
        balance_weight_kg=weight, balance_weight_size_m=(*SECTION_M, length), balance_positions_m=positions,
        product_moments_before_kg_m2=dict(xy=pxy, yz=pyz), product_moments_after_kg_m2=dict(xy=after[3], yz=after[4]),
        guided_total_mass_kg=mass, total_mass_kg=after[0])


def model_facts(mass_g=4):
    """The numbers above in grams and millimetres, for a plan or a report."""
    record = balanced_world(.001, mass_g)[1]
    mm = lambda values: [round(value*1000, 4) for value in values]
    return dict(balance_weight_g=round(record["balance_weight_kg"]*1000, 4), balance_weight_size_mm=mm(record["balance_weight_size_m"]),
                balance_positions_mm={name: mm(position) for name, position in record["balance_positions_m"].items()},
                product_moments_before_g_mm2={key: round(value*1e9, 2) for key, value in record["product_moments_before_kg_m2"].items()},
                product_moments_after_g_mm2={key: round(value*1e9, 6) for key, value in record["product_moments_after_kg_m2"].items()},
                guided_total_mass_g=round(record["guided_total_mass_kg"]*1000, 4), total_mass_g=round(record["total_mass_kg"]*1000, 4),
                grip_slide_friction_n=round(record["grip_slide_friction_n"], 6))
