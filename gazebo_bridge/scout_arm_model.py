"""Factory scout whose three hand slides have physical guides.

The earlier model joins each hand to the body by three prismatic joints and nothing else: the lift
carriage rises 110 mm above the body with no member under it, and the pickup bracket passes through
that gap when the scout drives off. Here every slide has a rigid guide that collides and is sensed:

    lift      one column on the right lever mount, from inside the body to above the highest carriage
              position, and a cross-arm that joins both carriages to it
    reach     a tail on each forearm rail, so the rail still spans the carriage at full reach
    grip      a cross rod on each pad, so the pad still spans the forearm tip when fully closed

The pickup and receiving brackets reach in from the scout's left, 6.5 mm above its body. A column on
the left would have to pass through them. The single column therefore stands on the right, and the
left hand hangs from the cross-arm above the bracket.

Mass. The column is new mass on the body: its volume at the declared density of the lever mounts.
The members that ride on a hand do not add mass. Each hand link keeps its registered mass, and the
guide takes its share of it, again by volume at that density. The lift servo's weight preload and
its force limit were registered for that hand mass, and a heavier hand sags 0.6 mm at the pickup and
has less force left to lift. Because no moving mass changes, the scout's centre of mass moves with
the hands exactly as it did before, and the aft trim link corrects the column once, for every pose:
it gains mass and moves sideways until the resting centre of mass is where it was.

Friction. With frictionless grip slides the two pads and the specimen between them can drift sideways
as one: each pad pushes with the same saturated force, so nothing restrains the three of them. The
earlier model never showed it because it is mirror symmetric and never leans sideways. A column on
one side ends that symmetry. Each grip slide therefore gets the sliding friction of a dry guide: a
declared coefficient of 0.25 under the weight a holding slide carries, the pad and half the specimen.
The lift and reach slides stay frictionless as registered.

The joints, their limits, the servos and the registered balance gains are unchanged. Coordinates are
metres in each link's own frame.
"""
import xml.etree.ElementTree as ET

from gazebo_bridge.scout_combined_flush import combined_world_flush_trim
from sim.balancing_scout import add_shape
from sim.gazebo_world import inertial, shift_term, values
from sim.scout_world import box, contact_sensor

DENSITY_KG_M3 = 900.0   # The declared rigid simulation material of the lever mounts.
LIFT_TRAVEL_M, REACH_TRAVEL_M, GRIP_TRAVEL_M = .110, .0345, .0215
HAND_Y_M = .035         # Each carriage sits this far from the centreline.
GRIP_SLIDE_MU = .25     # Declared sliding coefficient of a grip guide.
# name, centre, size, colour. `side` is +1 on the robot's left and -1 on its right.
COLUMN = ("column", (.017, -HAND_Y_M, .093), (.004, .006, .126), ".27 .32 .35")
ARM = lambda side: ("arm", (-.008, -side*HAND_Y_M/2, 0.), (.004, HAND_Y_M, .004), ".27 .32 .35")
TAIL = ("tail", (-.031, 0., 0.), (.022, .004, .004), ".71 .46 .14")
CROSS = lambda side: ("cross", (0., side*.012, 0.), (.004, .024, .004), ".16 .32 .38")
# Shapes of the earlier hand. They gain a contact sensor only.
WATCHED = {"carriage": ("slide",), "forearm": ("rail",), "pad": ("face", "ledge")}
HAND_LINKS = ("carriage", "forearm", "pad")


def _numbers(text, count):
    numbers = [float(value) for value in text.split()]
    if len(numbers) != count:
        raise ValueError("Unexpected vector in the scout model")
    return numbers


def _solid(size, mass):
    """Inertia of a uniform box about its own centre."""
    return [[mass*sum(size[k]*size[k] for k in range(3) if k != i)/12 if i == j else 0. for j in range(3)] for i in range(3)]


def _read(link):
    """Mass, centre and inertia tensor of a link as declared."""
    old = link.find("inertial")
    pose = _numbers(old.findtext("pose"), 6)
    if any(pose[3:]):
        raise ValueError("Expected an inertial frame aligned with its link")
    tensor = [[0.]*3 for _ in range(3)]
    for (i, j), name in (((0, 0), "ixx"), ((1, 1), "iyy"), ((2, 2), "izz"), ((0, 1), "ixy"), ((0, 2), "ixz"), ((1, 2), "iyz")):
        tensor[i][j] = tensor[j][i] = float(old.findtext("inertia/" + name))
    return float(old.findtext("mass")), tuple(pose[:3]), tensor


def _write(link, bodies):
    """Replace the inertial of a link with that of rigidly joined bodies, each (mass, centre, own inertia)."""
    total = sum(m for m, _, _ in bodies)
    com = tuple(sum(m*c[i] for m, c, _ in bodies)/total for i in range(3))
    whole = [[0.]*3 for _ in range(3)]
    for m, centre, own in bodies:
        delta = tuple(centre[i]-com[i] for i in range(3))
        for i in range(3):
            for j in range(3):
                whole[i][j] += own[i][j] + m*shift_term(delta, i, j)
    link.remove(link.find("inertial"))
    link.insert(0, ET.fromstring(inertial(total, com, whole)))
    return total


def _piece(link, piece, friction):
    name, centre, size, colour = piece
    add_shape(link, name, box(size), centre, colour, friction)
    contact_sensor(link, name)
    return DENSITY_KG_M3*size[0]*size[1]*size[2]


def augment(link, piece, friction=.8):
    """Add one rigid box, with its own mass, to a link that stays on the body. Returns the added mass."""
    mass, centre, tensor = _read(link)
    extra = _piece(link, piece, friction)
    _write(link, [(mass, centre, tensor), (extra, piece[1], _solid(piece[2], extra))])
    return extra


def share(link, piece, friction=.8):
    """Add one rigid box to a moving hand link inside the link's registered mass. Returns the guide's share.

    The shapes that were there keep their mass distribution and give up the guide's share in proportion.
    """
    mass, centre, tensor = _read(link)
    guide = _piece(link, piece, friction)
    rest = (mass - guide)/mass
    if not 0 < rest < 1:
        raise ValueError("A guide is heavier than the hand link that carries it")
    _write(link, [(mass*rest, centre, [[value*rest for value in row] for row in tensor]), (guide, piece[1], _solid(piece[2], guide))])
    # The sum of the two shares can differ from the registered mass in the last bit. State the registered number.
    link.find("inertial/mass").text = f"{mass:.12g}"
    return guide


def grip_friction(root, scout):
    """Give both grip slides the friction of a dry guide under the load it carries when holding. Returns newtons."""
    gravity = _numbers(root.findtext("world/gravity"), 3)
    if gravity[:2] != [0., 0.] or gravity[2] >= 0:
        raise ValueError("Expected gravity along -z")
    specimen = float(root.findtext("world/model[@name='specimen']/link/inertial/mass"))
    force = GRIP_SLIDE_MU*-gravity[2]*(float(scout.findtext("link[@name='pad_l']/inertial/mass")) + specimen/2)
    for letter in "lr":
        axis = scout.find(f"joint[@name='close_{letter}']/axis")
        if axis.find("dynamics") is not None:
            raise ValueError("The grip slide already declares its dynamics")
        ET.SubElement(ET.SubElement(axis, "dynamics"), "friction").text = f"{force:.12g}"
    return force


def first_moments(scout):
    """Mass and its first moments along x and y, for the model as built: every joint at zero, link frames unrotated."""
    mass = along = across = 0.
    for link in scout.findall("link"):
        at = _numbers(link.findtext("pose", "0 0 0 0 0 0"), 6)
        centre = _numbers(link.findtext("inertial/pose", "0 0 0 0 0 0"), 6)
        if any(at[3:]) or any(centre[3:]):
            raise ValueError("Expected unrotated link and inertial frames")
        own = float(link.findtext("inertial/mass"))
        mass += own
        along += own*(at[0] + centre[0])
        across += own*(at[1] + centre[1])
    return mass, along, across


def retrim(scout, target_x, target_y):
    """Grow the aft trim link, a solid box, and slide it sideways until the resting centre of mass is at the target.

    Returns the added mass and the sideways shift.
    """
    trim = scout.find("link[@name='trim']")
    pose = _numbers(trim.findtext("pose"), 6)
    if any(_numbers(trim.findtext("inertial/pose", "0 0 0 0 0 0"), 6)):
        raise ValueError("Expected the trim's centre of mass at its link origin")
    mass, along, across = first_moments(scout)
    extra = (target_x*mass - along)/(pose[0] - target_x)
    old = float(trim.findtext("inertial/mass"))
    if not 0 <= extra <= old:
        raise ValueError("The trim correction is outside what the same box can hold")
    scale = (old + extra)/old
    trim.find("inertial/mass").text = f"{old + extra:.12g}"
    for entry in trim.find("inertial/inertia"):
        entry.text = f"{float(entry.text)*scale:.12g}"
    # With the new mass in place, the sideways position that brings the lateral moment back.
    shift = (target_y*(mass + extra) - (across + extra*pose[1]))/(old + extra)
    if abs(shift) > .040:
        raise ValueError("The trim would have to leave the shell")
    pose[1] += shift
    trim.find("pose").text = values(pose)
    return extra, shift


def arm_world(step=.001, mass_g=4):
    """Standalone SDFormat bytes and what changed. A step other than 1 or 2 ms rewrites only the solver step."""
    registered = step if step in (.001, .002) else .001
    root = ET.fromstring(combined_world_flush_trim(registered, mass_g))
    if step != registered:
        physics = root.find("world/physics/max_step_size")
        if physics is None or float(physics.text) != registered or not 0 < step < registered:
            raise ValueError("Only a finer solver step than the registered one can be requested")
        physics.text = values((step,))
    scout = root.find("world/model[@name='balance_scout']")
    if scout.findtext("self_collide") not in (None, "false", "0"):
        raise ValueError("The guides overlap their own slides and need self-collision off")
    mass, along, across = first_moments(scout)
    hand = {name: scout.findtext(f"link[@name='{name}_l']/inertial/mass") for name in HAND_LINKS}
    added = {"column": augment(scout.find("link[@name='right_mount']"), COLUMN)}
    shares = {}
    for letter, side in (("l", 1), ("r", -1)):
        shares["carriage_" + letter] = share(scout.find(f"link[@name='carriage_{letter}']"), ARM(side))
        shares["forearm_" + letter] = share(scout.find(f"link[@name='forearm_{letter}']"), TAIL)
        shares["pad_" + letter] = share(scout.find(f"link[@name='pad_{letter}']"), CROSS(side))
        for part, shapes in WATCHED.items():
            link = scout.find(f"link[@name='{part}_{letter}']")
            for shape in shapes:
                if link.find(f"collision[@name='{shape}']") is None:
                    raise ValueError("The arm shapes changed: " + shape)
                contact_sensor(link, shape)
            if float(link.findtext("inertial/mass")) != float(hand[part]):
                raise ValueError("A hand link changed mass: " + part)
    added["trim"], sideways = retrim(scout, along/mass, across/mass)
    friction = grip_friction(root, scout)
    after = first_moments(scout)
    if abs(after[1]/after[0] - along/mass) > 1e-12 or abs(after[2]/after[0] - across/mass) > 1e-12:
        raise ValueError("The trim did not restore the centre of mass")
    # Every guide has to span the whole travel of its slide, and the two half arms have to meet at the column.
    tail, cross, arm = TAIL, CROSS(1), ARM(1)
    if not (COLUMN[1][2] - COLUMN[2][2]/2 <= .037 and COLUMN[1][2] + COLUMN[2][2]/2 >= .037 + LIFT_TRAVEL_M + .004
            and -tail[1][0] + tail[2][0]/2 >= REACH_TRAVEL_M + .006 and cross[2][1] >= GRIP_TRAVEL_M
            and arm[2][1] == HAND_Y_M and abs(.025 + arm[1][0] - COLUMN[1][0]) < 1e-12):
        raise ValueError("A guide is shorter than the travel of its slide")
    return ET.tostring(root, encoding="utf-8"), dict(added_mass_kg=added, guide_share_kg=shares,
                                                      hand_link_mass_kg={name: float(value) for name, value in hand.items()},
                                                      trim_sideways_m=sideways, total_mass_kg=after[0], earlier_total_mass_kg=mass,
                                                      grip_slide_friction_n=friction)


def model_facts(mass_g=4):
    """The numbers above in grams and millimetres, for a plan or a report."""
    record = arm_world(.001, mass_g)[1]
    grams = lambda table: {name: round(value*1000, 4) for name, value in table.items()}
    return dict(added_mass_g=grams(record["added_mass_kg"]), guide_share_of_hand_link_g=grams(record["guide_share_kg"]),
                hand_link_mass_g=grams(record["hand_link_mass_kg"]), trim_sideways_mm=round(record["trim_sideways_m"]*1000, 4),
                total_mass_g=round(record["total_mass_kg"]*1000, 4), earlier_total_mass_g=round(record["earlier_total_mass_kg"]*1000, 4),
                grip_slide_friction_n=round(record["grip_slide_friction_n"], 6))
