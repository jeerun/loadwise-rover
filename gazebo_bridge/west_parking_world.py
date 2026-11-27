"""Registered West parking footprints and a four-contact, differential-drive PT1 proposal."""
import math
from xml.etree import ElementTree as ET

from gazebo_bridge.freight_berth_world import X, Y, make_world
from sim import shipping_west_route as west
from sim import west_apron_study as pocket
from sim.forklift_world import add_link
from sim.gazebo_world import inertial, shape, values
from sim.scout_world import contact_sensor
from sim.square_rail import ROOT, read

OUT = ROOT / "results/endurance-v2/west-parking-contact"
STUDY = ROOT / "results/endurance-v2/west-apron-study"
ROUTES = {"baseline": west.ROUTE, "alternative": STUDY/"route.json"}
HEAD_MASS, CARRIAGE_MASS, TINE_MASS = 82., 7., 4.
POWER_MASS, ROLLER_MASS = 2., .48
INITIAL_RISE = .001
MU = .65


def wheel_layout():
    # Same metric centres, roller width and radii as the editable PT1 appearance.
    vehicle = read(west.GROUND)["vehicle"]
    fork = vehicle["fork"]
    center = (-vehicle["length_m"]/2 + fork["heel_x_m"]-.037)/2
    wheels = {}
    for side, sign in (("l", 1), ("r", -1)):
        wheels["r"+side] = (center-.106, sign*(vehicle["width_m"]/2-.082), .085, .119, POWER_MASS)
        wheels["f"+side] = (fork["heel_x_m"]+fork["length_m"]*.777,
                            sign*max(fork["center_y_m"]), .0325, fork["width_m"]-.058, ROLLER_MASS)
    return wheels


def local_solids(name):
    feeder = read(west.GROUND)
    all_fixed = west.obstacles(feeder) if name == "baseline" else pocket.candidate_obstacles(feeder)
    # Include every oriented box touching the 12 x 10 m station window.
    selected = {}
    for key, box in all_fixed.items():
        x, y, hx, hy, c, s = box
        if abs(x-X) <= 6 + abs(c)*hx + abs(s)*hy and abs(y-Y) <= 5 + abs(s)*hx + abs(c)*hy:
            selected[key] = box
    return selected


def element(parent, tag, value):
    ET.SubElement(parent, tag).text = str(value)


def box_model(scene, name, box, bottom, top):
    x, y, hx, hy, c, s = box
    node = ET.SubElement(scene, "model", name=name)
    element(node, "static", "true")
    element(node, "pose", values((x, y, 0, 0, 0, math.atan2(s,c))))
    link = ET.SubElement(node, "link", name="fixed")
    geom = "<box><size>" + values((2*hx,2*hy,top-bottom)) + "</size></box>"
    link.extend(ET.fromstring("<parts>"+shape("surface",geom,(0,0,(bottom+top)/2),".3 .4 .4")+"</parts>"))


def world(name, step, start):
    from gazebo_bridge.west_setdown_world import cargo_parts
    if name not in ROUTES or step not in (.001, .0005):
        raise ValueError("Unknown layout or physics step")
    tree = ET.fromstring(make_world(step))
    scene = tree.find("world")
    scene.set("name", "west_pt1_parking")
    # Preserve the pit and lift collision at the surveyed height. Freeze the lift
    # in its floor-level parked state, outside the driving envelope.
    for node in list(scene.findall("model")):
        if node.get("name") not in ("pit_floor", "lift"):
            scene.remove(node)
    lift = scene.find("model[@name='lift']")
    element(lift, "static", "true")
    for j in list(lift.findall("joint")):
        lift.remove(j)
    for key, box in local_solids(name).items():
        if not key.startswith("lift/"):
            box_model(scene, "fixed_"+key.replace("/","_").replace(".","p"), box, 0, 1.3)
    # Include the driven part of the continuous factory floor up to the edge of
    # the original apron, leaving the surveyed 10 mm seam south of the lift.
    edge = Y-.54
    box_model(scene,"apron",(X,(edge+5)/2,8.,(edge-5)/2,1.,0.),-.11,0.)
    robot = ET.SubElement(scene, "model", name="pt1")
    element(robot, "pose", values((*start[:2],INITIAL_RISE,0,0,start[2])))
    vehicle = read(west.GROUND)["vehicle"]
    f = vehicle["fork"]
    tail = -vehicle["length_m"]/2
    nose = f["heel_x_m"]-.037
    parts = [("power_head", HEAD_MASS, (nose-tail, vehicle["width_m"]-.15,.56),
              ((tail+nose)/2,0,.43), ".2 .3 .3"),
             ("carriage", CARRIAGE_MASS,(.055,.78,.18),(f["heel_x_m"]-.0275,0,.24),".3 .4 .4")]
    for side, y in zip(("right","left"), sorted(f["center_y_m"])):
        parts.append(("tine_"+side,TINE_MASS,(f["length_m"],f["width_m"],f["thickness_m"]),
                      (f["heel_x_m"]+f["length_m"]/2,y,f["raised_top_m"]-f["thickness_m"]/2),".3 .3 .3"))
    base = add_link(robot, "base", parts)
    for col in base.findall("collision"):
        contact_sensor(base,col.get("name"))
    for tag,(x,y,r,width,mass) in wheel_layout().items():
        link = ET.SubElement(robot,"link",name="wheel_"+tag)
        element(link,"pose",values((x,y,r,0,0,0)))
        axial = mass*r*r/2
        transverse = mass*(3*r*r+width*width)/12
        link.append(ET.fromstring(inertial(mass,(0,0,0),((transverse,0,0),(0,axial,0),(0,0,transverse)))))
        geom = f"<cylinder><radius>{r}</radius><length>{width}</length></cylinder>"
        for part in ET.fromstring("<parts>"+shape("tire",geom,(0,0,0),".15 .15 .15")+"</parts>"):
            part.find("pose").text = values((0,0,0,math.pi/2,0,0))
            link.append(part)
        contact_sensor(link,"tire")
        joint = ET.SubElement(robot,"joint",name="spin_"+tag,type="revolute")
        element(joint,"parent","base")
        element(joint,"child","wheel_"+tag)
        axis = ET.SubElement(joint,"axis")
        element(axis,"xyz","0 1 0")
        lim = ET.SubElement(axis,"limit")
        element(lim,"lower","-1e16")
        element(lim,"upper","1e16")
    feeder = read(west.GROUND)
    dx,dy = feeder["load"]["offset_xy_m"]
    c,s = math.cos(start[2]),math.sin(start[2])
    load = ET.SubElement(scene,"model",name="freight")
    element(load,"pose",values((start[0]+dx*c-dy*s,start[1]+dx*s+dy*c,
            feeder["load"]["transport_bottom_m"]+2*INITIAL_RISE,0,0,start[2])))
    free = add_link(load,"secured_unit",cargo_parts())
    element(free,"gravity","false")
    # Explicit weight at the measured COM uses the team's calibrated free-body method.
    for col in tree.findall(".//collision"):
        ode=col.find("surface/friction/ode")
        if ode is not None:
            for key in ("mu","mu2"):
                ode.find(key).text=str(MU)
    return ET.tostring(tree,encoding="utf-8",xml_declaration=True)
