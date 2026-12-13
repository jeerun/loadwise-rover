"""Rigid footprints at the Shipping F handoff. All distances on the plot are in mm.

The deck is a rectangle in PT1 pallet space, with +x across the 1200 mm end,
+y along its short axis. The source load is rotated 180 degrees relative to
that deck. A hypothetical offset is a separate drawing and has no effect on
the optical frames. This test cannot infer contact, slip, damage or restraint.
"""
import math
from xml.etree import ElementTree as ET

from isaac_bridge.reach_delivery import GEOMETRY, GATE, require, sha, studio
from operator_ui.export_freight_orders import ARCHIVE
from operator_ui.rack_order_edition import PLAN


def box(node):
    origin = [float(v) for v in node.findtext("pose").split()]
    size = [float(v) for v in node.findtext("geometry/box/size").split()]
    require(len(origin) == 6 and origin[3:] == [0., 0., 0.] and len(size) == 3 and
            all(math.isfinite(v) for v in origin+size) and min(size) > 0, "Expected axis-aligned SDF box")
    return [round(n*1000, 9) for n in origin[:3]+size]


def geometry(unit):
    plan = studio.read(PLAN)
    require(unit in plan["conditions"], "Unknown rack address")
    case = PLAN.parent/unit
    trial = studio.read(case/"trial.json")
    require(trial["slot"] == unit and trial["world_sha256"] == sha(case/"world.sdf")
            and trial["plan_sha256"] == sha(PLAN), "Unregistered pallet dimensions")
    scene = ET.parse(case/"world.sdf")
    rack = scene.find(".//model[@name='pallet']/link")
    pallet = [box(c) for c in rack.findall("collision")]
    require(pallet == [box(c) for c in rack.findall("visual")] and len(pallet) == 4,
            "Inspect runner, deck or collision changes")
    load = box(scene.find(".//model[@name='selected_carton']/link/collision"))
    berth = ET.parse(ARCHIVE/"world.sdf")
    deck = box(berth.find(".//model[@name='freight']/link[@name='pallet']/collision[@name='top_board']"))
    base = studio.read(GEOMETRY)["load"]["size_m"]
    require(deck[:2] == [0, 0] and deck[3:5] == [1000*base[1], 1000*base[0]],
            "The PT1 deck no longer matches the operator map")
    require(pallet[0][:2] == [0, 0] and load[:3] == [0, 0, 0] and load[3:5] == pallet[0][3:5],
            "Verify the carton in the rack-pallet frame")
    bottom = pallet[0][2]-pallet[0][5]/2
    require(all(c[2]*2 == c[5] == bottom for c in pallet[1:]), "Invalid foot height")
    # The box outline is contained in the projected deck. The outer runners
    # extend a little farther on both sides, so check each separately.
    return dict(deck=deck[3:5], boards=[[x,y,w,h] for x,y,_,w,h,_ in pallet],
                stack_z=deck[2]+deck[5]/2+bottom+pallet[0][5]+load[5]/2,
                rack_world=trial["world_sha256"], base_world=sha(ARCHIVE/"world.sdf"))


def margins(spec, dx=0., dy=0., degrees=0.):
    """Transform all sixteen corners and return the four signed edge distances."""
    require(all(math.isfinite(v) for v in (dx, dy, degrees)), "Nonfinite offset")
    u, v = (n/2 for n in spec["deck"])
    a = math.radians(degrees)
    c, s = math.cos(a), math.sin(a)
    edges = [math.inf]*4
    for x0, y0, w, h in spec["boards"]:
        for x in (x0-w/2, x0+w/2):
            for y in (y0-h/2, y0+h/2):
                px, py = dx+c*x-s*y, dy+s*x+c*y
                edges = list(map(min, edges, [u+px, u-px, v+py, v-py]))
    return edges


def fit_report(track, ticket):
    spec = geometry(ticket["unit_id"])
    actual = margins(spec)
    require(track["id"] == ticket["unit_id"] and track["frames"][GATE]["phase"] == "check"
            and min(actual) > 0 and abs(min(actual)-ticket["deck_edge_margin_m"]*1000) < 1e-8,
            "The proposed deck margins differ from the job")
    samples = []
    for n, row in enumerate(track["frames"]):
        if not row["seated"]:
            continue
        p, b, heading = row["poses"]["package"], row["board"], row["board_yaw"]
        dx, dy = (p[0]-b[0])*1000, (p[1]-b[1])*1000
        require(all(math.isfinite(v) for v in [*p, *b, heading]) and
                abs(1000*(p[2]-b[2])-spec["stack_z"]) < 1e-6 and
                abs(p[3])+abs(p[4]) < 1e-8 and abs(math.hypot(p[5], p[6])-1) < 1e-8,
                "The loaded board, fork height or upright pose changed")
        yaw = 2*math.atan2(p[5], p[6])-heading
        require(abs(math.remainder(yaw-math.pi, math.tau)) < 1e-8, "Unexpected cargo angle")
        c, s = math.cos(heading), math.sin(heading)
        gaps = margins(spec, dx*c+dy*s, dy*c-dx*s, math.degrees(yaw))
        require(math.dist(gaps, actual) < 1e-5, f"Registration moved at frame {n}")
        samples.append(n)
    require(samples == list(range(1112, len(track["frames"]))) and GATE in samples, "Missing seated poses")
    return dict(**spec, edges=actual, samples=len(samples))
