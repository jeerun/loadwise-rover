"""Physical factory scout with the lipped grasp mechanism and two outboard righting levers."""
import json
import math
import xml.etree.ElementTree as ET
from copy import deepcopy
from functools import lru_cache

from sim.balancing_scout import add_shape
from sim.gazebo_world import inertial, shift_term, values
from sim.scout_floor_handling import handling_world
from sim.scout_righting import PLAN as RIGHTING_PLAN, make_world as righting_world
from sim.scout_scale import set_payload_mass
from sim.scout_world import box, contact_sensor


# Model coordinates in metres, relative to the wheel axle. Each side of the
# lowered pivot clears its tire and the table's 100.5 mm underside at level rest.
PIVOT_Y_M = .113
PIVOT_Z_M = .006
LEVER_NAMES = ("left_lever", "right_lever")
HINGE_NAMES = ("left_hinge", "right_hinge")


def righting_plan():
    plan = json.loads(RIGHTING_PLAN.read_bytes())
    plan["geometry"].update(half_span_m=PIVOT_Y_M, pivot_z_m=PIVOT_Z_M)
    return plan


@lru_cache(maxsize=1)
def _servo():
    return righting_plan()["servo"]


def hinge_effort(target_rad, measured_rad, rate_radps):
    """Original bounded hinge PD law, in Nm. Joint geometry carries the hard travel limits."""
    if not all(math.isfinite(v) for v in (target_rad, measured_rad, rate_radps)):
        raise ValueError("Hinge feedback must be finite")
    servo = _servo()
    effort = servo["kp_nm_per_rad"]*(target_rad-measured_rad) - servo["kd_nms_per_rad"]*rate_radps
    return max(-servo["limit_nm"], min(servo["limit_nm"], effort))


def _mount(model, side, sign):
    name = side + "_mount"
    link = ET.SubElement(model, "link", name=name)
    # Three abutting rectangular members. The inboard shoulder attaches to
    # the chassis at 36 mm above the axle, above its 24 mm-radius spherical tire.
    # The cheek turns down beyond the tire's outermost 104 mm from centerline.
    boxes = [
        ("shoulder", (0, sign*.0855, .036), (.009, .049, .004)),
        ("cheek", (0, sign*.10775, .021), (.009, .0045, .026)),
        ("bearing", (0, sign*.110, .006), (.006, .008, .004)),
    ]
    density = 900.0  # kg/m³, declared rigid simulation material
    pieces = []
    for label, center, size in boxes:
        mass = density*math.prod(size)
        pieces.append((mass, center, size))
        add_shape(link, label, box(size), center, ".32 .43 .42", .8)
    total = sum(m for m, _, _ in pieces)
    com = tuple(sum(m*c[i] for m,c,_ in pieces)/total for i in range(3))
    tensor = [[0.]*3 for _ in range(3)]
    for mass, center, size in pieces:
        delta = tuple(center[i]-com[i] for i in range(3))
        for i in range(3):
            tensor[i][i] += mass*sum(size[j]**2 for j in range(3) if j!=i)/12
            for j in range(3):
                tensor[i][j] += mass*shift_term(delta,i,j)
    link.insert(0, ET.fromstring(inertial(total,com,tensor)))
    fixed = ET.SubElement(model, "joint", name=name+"_fixed", type="fixed")
    ET.SubElement(fixed,"parent").text = "body"
    ET.SubElement(fixed,"child").text = name


def combined_world(step=.001, mass_g=4):
    """Return standalone SDFormat bytes. All dynamics and specimen contacts stay in one world."""
    root = ET.fromstring(set_payload_mass(handling_world(step), mass_g))
    scene = root.find("world")
    scene.set("name", "factory_handling_righting")
    scout = scene.find("model[@name='balance_scout']")
    base = ET.fromstring(righting_world(step, "front", righting_plan())).find("world/model[@name='balance_scout']")
    for side, sign in (("left",1), ("right",-1)):
        _mount(scout,side,sign)
        name = side+"_lever"
        lever = deepcopy(base.find(f"link[@name='{name}']"))
        lever.find("pose").text = values((0,sign*PIVOT_Y_M,PIVOT_Z_M,0,0,0))
        contact_sensor(lever,"pad")
        scout.append(lever)
        hinge = deepcopy(base.find(f"joint[@name='{side}_hinge']"))
        hinge.find("parent").text = side+"_mount"
        scout.append(hinge)
    contact_sensor(scout.find("link[@name='body']"),"shell")
    return ET.tostring(root, encoding="utf-8")
