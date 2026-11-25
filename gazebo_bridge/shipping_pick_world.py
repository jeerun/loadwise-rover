"""Two-axis guided transfer from one surveyed Shipping F carton into a separate receiver."""
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET

from sim.balancing_scout import add_shape
from sim.forklift_world import properties
from sim.gazebo_world import inertial, values
from sim.scout_hands import slider
from sim.scout_world import box, contact_sensor

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results/endurance-v2/shipping-pick"
PLAN = RESULTS / "plan.json"


def plan():
    return json.loads(PLAN.read_bytes())


def sha(data):
    return hashlib.sha256(data).hexdigest()


def model(scene, name, center, fixed=False):
    m = ET.SubElement(scene, "model", name=name)
    ET.SubElement(m, "pose").text = values([*center, 0, 0, 0])
    if fixed:
        ET.SubElement(m, "static").text = "true"
    return m


def member(parent, name, parts, height=0., mu=.8):
    link = ET.SubElement(parent, "link", name=name)
    ET.SubElement(link, "pose").text = values([0, 0, height, 0, 0, 0])
    link.append(ET.fromstring(inertial(*properties(parts))))
    for tag, _, size, center, colour in parts:
        add_shape(link, tag, box(size), center, colour, mu)
    return link


def supports(scene, p, name, xy, flat):
    """Three parallel slats leave the two tine paths open above low crossbars."""
    top = p["flat_top_m"] if flat else p["support_top_m"]
    paint, steel = ".31 .38 .40", ".26 .29 .30"
    parts = []
    if flat:
        parts.append(("flat", 5, (.72, .81, .03), (0, 0, top-.015), ".56 .38 .22"))
    else:
        for tag, x, width in (("left", -.262, .145), ("mid", 0., .100), ("right", .262, .145)):
            parts.append(("strip_"+tag, 2.3, (width, .81, .035), (x, 0, top-.0175), paint))
    for sign, label in ((-1, "front"), (1, "rear")):
        y = sign*.34
        parts.append(("tie_"+label, 1.2, (.72, .055, .045),
                      (0, y, p["channel_floor_top_m"]-.0225), steel))
        for i, x in enumerate((-.262, 0., .262)):
            parts.append((f"post_{label}_{i}", .7, (.045, .05, top-.035),
                          (x, y, (top-.035)/2), steel))
    member(model(scene, name, (*xy, 0), True), "shelf", parts, mu=p["friction_mu"])


def channel_clearance(sdf):
    """Measure the channel below the declared stock and above the nearest obstruction in each tine lane."""
    p = plan()
    heights = []
    for coll in ET.fromstring(sdf).findall("world/model[@name='donor']/link/collision"):
        x, _, z, *_ = map(float, coll.findtext("pose").split())
        w, _, h = map(float, coll.findtext("geometry/box/size").split())
        if any(abs(x - s*p["fork_half_track_m"]) < (w+p["fork_width_m"])/2 for s in (-1, 1)):
            heights.append(z+h/2)
    return p["carton_center_m"][2]-p["carton_size_m"][2]/2-max(heights)


def world(step, case):
    if case not in ("adapter", "flat") or step not in (.001, .002, .0005):
        raise ValueError("Unsupported Shipping F pick configuration")
    p = plan()
    slot = next(row for row in json.loads((ROOT/p["optical_source"]).read_bytes())["slots"] if row["id"] == p["slot"])
    if any(abs(x-y) > .00001 for key, prop in (("carton_center_m", "center_xyz_m"), ("carton_size_m","size_m"))
           for x,y in zip(p[key],slot[prop],strict=True)):
        raise ValueError("Workcell and photographed stock dimensions or position differ")
    scene_root = ET.Element("sdf", version="1.9")
    scene = ET.SubElement(scene_root, "world", name="shipping_f_guided_pick")
    ET.SubElement(scene, "gravity").text = values([0, 0, -p["gravity_mps2"]])
    physics = ET.SubElement(scene, "physics", name="dart", type="ignored")
    ET.SubElement(physics, "max_step_size").text = str(step)
    ET.SubElement(physics, "real_time_factor").text = "0"
    ET.SubElement(scene, "plugin", filename="gz-sim-physics-system", name="gz::sim::systems::Physics")
    ET.SubElement(scene, "plugin", filename="gz-sim-contact-system", name="gz::sim::systems::Contact")
    x, y, z = p["carton_center_m"]
    home_y = y-p["reach_source_m"]
    member(model(scene, "ground", (x, 6, 0), True), "floor",
           [("concrete", 400, (6, 9, .1), (0,0,-.05), ".46 .47 .45")])
    supports(scene, p, "donor", (x,y), case=="flat")
    supports(scene, p, "receiver", p["receiver_xy_m"], False)
    # The two reach rails straddle the support posts. Their crosshead remains south of the
    # receiver even at full reach. The posts are inside the tine channels, above the low ties.
    station = model(scene, "station", (x, home_y, 0))
    carriage = [("crosshead", 4, (.33,.095,.045), (0,-2.14,0), ".19 .25 .28")]
    fork = []
    for label, s in (("left",-1),("right",1)):
        xx = s*p["fork_half_track_m"]
        carriage.append(("rail_"+label,(p["carriage_mass_kg"]-4)/2,(.046,2.20,.048),(xx,-1.065,0),".25 .28 .30"))
        fork.append(("tine_"+label,2.,(p["fork_width_m"],p["fork_length_m"],p["fork_thickness_m"]),
                     (xx,0,0),".35 .39 .40"))
        fork.append(("stem_"+label,(p["fork_mass_kg"]-4)/2,(.038,.07,.166),(xx,-.025,-.09),".41 .45 .44"))
    member(station,"travel",carriage,.152)
    member(station,"fork",fork,p["home_fork_top_m"]-p["fork_thickness_m"]/2,mu=p["friction_mu"])
    slider(station,"reach","world","travel",(0,1,0),-.015,2.22,p["reach_force_limit_n"])
    slider(station,"mast","travel","fork",(0,0,1),-.002,.120,p["mast_force_limit_n"])
    parcel = member(model(scene,"selected_carton",(x,y,z)),"parcel",
                    [("box",p["carton_mass_kg"],p["carton_size_m"],(0,0,0),".72 .49 .27")],mu=p["friction_mu"])
    contact_sensor(parcel,"box")
    ET.SubElement(parcel.find("sensor"),"update_rate").text = "100"
    return ET.tostring(scene_root, encoding="utf-8", xml_declaration=True)
