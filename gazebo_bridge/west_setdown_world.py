"""West deck handoff bench. The registered PT1 fork aligns with a locked pit lift."""
import math
from xml.etree import ElementTree as ET

from gazebo_bridge import freight_berth_world as berth
from sim.battery_exchange import anchor
from sim.forklift_world import add_link
from sim.outbound_arm import model, solid
from sim.scout_pivot_grip import joint, numbers, text
from sim.shipping_west_route import GROUND, ROOT, ROUTE, read

TRIAL = ROOT / "results/endurance-v2/west-freight-transfer/report.json"
ORDER = read(TRIAL)
CARTON_WORLD = ROOT / "results/endurance-v2/shipping-pallet-matrix" / ORDER["carton_id"] / "world.sdf"
FEEDER = read(GROUND)
FORK = FEEDER["vehicle"]["fork"]
STAGING = read(ROUTE)["west_pose"]
LOAD = FEEDER["load"]
TRAVEL = berth.Y - STAGING[1] - LOAD["offset_xy_m"][0]
DROP = FORK["raised_top_m"] - FORK["lowered_top_m"]
TINES = ("tine_left", "tine_right")
RUNNERS = ("runner_left", "runner_center", "runner_right")
FORK_MASS = 12.
DRIVE_CAP_N, LIFT_CAP_N = 200., 900.


def cargo_parts():
    """Repack the secured Shipping F carton on the existing 20 kg freight pallet; local +X faces the pocket."""
    carton = ET.parse(CARTON_WORLD).find(".//world/model[@name='selected_carton']/link")
    width, length, height = map(float, carton.findtext("collision/geometry/box/size").split())
    # The shelf fixture used a uniform 12 kg test carton. This order carries the
    # later freight manifest's net mass inside that same surveyed outer box.
    net = ORDER["carton_net_kg"]
    pallet = []
    for part, runner in zip(berth.PALLET[:4], (*RUNNERS, "pallet_deck")):
        _, mass, (dx, dy, dz), (x, y, z) = part
        pallet.append((runner, mass, (dy, dx, dz), (y, -x, z), ".61 .42 .25"))
    if sum(p[1] for p in pallet) + net != ORDER["gross_kg"]:
        raise ValueError("Repacked freight unit differs from the order gross mass")
    board_top = pallet[-1][3][2] + pallet[-1][2][2] / 2
    return [*pallet, ("carton", net, (length, width, height), (0, 0, board_top + height / 2), ".70 .49 .30")]


def contact(link, collision):
    sensor = ET.SubElement(link, "sensor", name=collision + "_contact", type="contact")
    text(sensor, "always_on", "true")
    text(sensor, "update_rate", 100)
    source = ET.SubElement(sensor, "contact")
    text(source, "collision", collision)
    text(source, "topic", "/loadwise/crossing/contact")


def make_world(step):
    if not math.isclose(STAGING[0], berth.X) or not math.isclose(STAGING[2], math.pi / 2):
        raise ValueError("Stationary test rig requires a registered south approach")
    doc = ET.fromstring(berth.make_world(step))
    world = doc.find("world")
    world.set("name", "west_setdown")
    world.remove(world.find("model[@name='freight']"))
    # A mechanically parked station keeps its original collision faces, deck friction and pit.
    lift = world.find("model[@name='lift']")
    for connection in lift.findall("joint"):
        lift.remove(connection)
    text(lift, "static", "true")
    car = model(world, "handling_rig", (*STAGING[:2], 0))
    car.find("pose").text = numbers((*STAGING[:2], 0, 0, 0, STAGING[2]))
    for name in ("guide", "slide"):
        link = solid(car, name, (-.4, 0, .30), (.42, .55, .35), 120., ".19 .26 .28 1")
        # Only the tines are under test. The horizontal guide carries the unmodeled chassis reaction.
        link.remove(link.find("collision"))
        if name == "guide":
            link.remove(link.find("visual"))
    anchor(car, "floor_datum", "guide")
    joint(car, "drive", "guide", "slide", "1 0 0", -.02, TRAVEL + .025, DRIVE_CAP_N, 10., "prismatic")
    tines = [(name, FORK_MASS/2, (FORK["length_m"], FORK["width_m"], FORK["thickness_m"]),
              (FORK["heel_x_m"] + FORK["length_m"]/2, y, FORK["raised_top_m"] - FORK["thickness_m"]/2),
              ".42 .46 .43") for name, y in zip(TINES, sorted(FORK["center_y_m"], reverse=True))]
    fork = add_link(car, "fork", tines)
    for name in TINES:
        contact(fork, name)
    joint(car, "mast", "slide", "fork", "0 0 1", -DROP-.006, .006, LIFT_CAP_N, 20., "prismatic")
    cargo = model(world, "freight", (STAGING[0], STAGING[1] + LOAD["offset_xy_m"][0], LOAD["transport_bottom_m"]))
    cargo.find("pose").text = numbers((*map(float, cargo.findtext("pose").split()[:3]), 0, 0, STAGING[2]))
    pallet = add_link(cargo, "pallet", cargo_parts())
    for runner in RUNNERS:
        contact(pallet, runner)
    # Match the original rail-freight contact surfaces.
    for item in pallet.findall("collision"):
        for tag in ("mu", "mu2"):
            item.find("surface/friction/ode/" + tag).text = ".22"
    contact(lift.find("link[@name='pusher']"), "solid")
    return ET.tostring(doc, encoding="utf-8", xml_declaration=True)
