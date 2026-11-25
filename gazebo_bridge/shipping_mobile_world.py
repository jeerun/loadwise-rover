"""A wheeled forklift drives into one registered Shipping F shelf and returns to an open receiver."""
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET

from gazebo_bridge import shipping_pick_world as station
from sim.forklift_world import FORK, MACHINE, forklift_world
from sim.gazebo_world import values
from sim.parameters import SPEC
from sim.scout_world import contact_sensor

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results/endurance-v2/shipping-mobile-pick"
PLAN = RESULTS / "plan.json"
TAGS = ("fl","fr","rl","rr")
ORDER = {"rover":["base","mast_assembly","fork",*("knuckle_"+t for t in TAGS),*("wheel_"+t for t in TAGS)],
         "selected_carton":["parcel"]}


def plan():
    return json.loads(PLAN.read_bytes())

def registration(case):
    p=plan()
    slot_id=p["conditions"][case]
    stock=json.loads((ROOT/p["stock_record"]).read_bytes())
    slot=next(s for s in stock["slots"] if s["id"]==slot_id)
    x,y,z=slot["center_xyz_m"]
    size=slot["size_m"]
    source_bottom=z-size[2]/2
    fixtures=json.loads((ROOT/p["shipping_site"]).read_bytes())["fixtures"]
    protected=[f for f in fixtures if f["id"] in p["keepout_fixtures"]]
    half_width=max(size[0]/2,SPEC["contact_half_width_m"]+SPEC["wheel_radius_m"])
    gaps={f["id"]:abs(f["center_xy_m"][0]-x)-f["size_m"][0]/2-half_width for f in protected}
    # A prospective route starts before both obstructions. Endpoints must be clear even
    # when planning refuses that route before the first drive command.
    gap=min(gaps.values())
    start_y=p["refused_start_y_m"] if gap<p["minimum_aisle_gap_m"] else p["start_xy_m"][1]
    return dict(slot=slot_id,carton_center_m=[x,y,z],carton_size_m=size,source_bottom_m=source_bottom,
                start_xy_m=[x,start_y],receiver_xy_m=[x,p["receiver_xy_m"][1]],corridor_gap_m=gap,
                obstacle_clearances_m=gaps,obstacles=protected,
                channel_free_m=(.005 if case=="flat" else .251))


def receiver(scene,p):
    rails=p["receiver_edges"]
    parts=[]
    for side,s in (("left",-1),("right",1)):
        x=s*rails["half_width_m"]
        parts.append(("edge_"+side,2.2,(rails["width_m"],rails["length_m"],rails["height_m"]),
                      (x,0,p["support_top_m"]-rails["height_m"]/2),".34 .39 .41"))
        for end in (-1,1):
            # Each short, inward-facing bracket is carried by its own outboard post.
            tag=side+("_front" if end<0 else "_back")
            parts.append(("post_"+tag,.9,(.045,.06,.305),(s*.392,end*.31,.1525),".23 .28 .30"))
            parts.append(("bracket_"+tag,.6,(.102,.06,.027),(s*.360,end*.31,.293),".34 .39 .41"))
    station.member(station.model(scene,"receiver",(*p["receiver_xy_m"],0),True),"shelf",parts)


def world(step,case):
    if step not in (.001,.0005) or case not in plan()["conditions"]:
        raise ValueError("Choose a registered mobile forklift condition and step")
    p=plan()
    original=station.plan()
    for field in ("slot","carton_center_m","carton_size_m","carton_mass_kg","gravity_mps2","support_top_m","channel_min_m"):
        if p[field]!=original[field]:
            raise ValueError("Stock source or support registration changed: "+field)
    if not (p["wheel_radius_m"]==SPEC["wheel_radius_m"] and p["fork_mass_kg"]==sum(item[1] for item in FORK)
            and p["truck_mass_kg"]==SPEC["base"]["mass_kg"]+sum(item[1] for item in (*MACHINE,*FORK))):
        raise ValueError("Unexpected original forklift mass or wheel radius")
    reg=registration(case)
    p.update(reg)
    # The original body/joints are reused at their registered dimensions. The step field is
    # changed explicitly for the finer run; the helper's existing gate covers 1 or 2 ms.
    tree=ET.fromstring(forklift_world("low",.001))
    scene=tree.find("world")
    scene.set("name","shipping_mobile_pick")
    scene.find("physics/max_step_size").text=str(step)
    scene.remove(scene.find("model[@name='pallet']"))
    ET.SubElement(scene,"plugin",filename="gz-sim-contact-system",name="gz::sim::systems::Contact")
    truck=scene.find("model[@name='rover']")
    truck.find("pose").text=values([*p["start_xy_m"],.005,0,0,math.pi/2])
    # One floor contact sensor emits named contacts for all four independent wheel collisions.
    contact_sensor(scene.find("model[@name='ground']/link"),"ground")
    # Carton, friction and source fixtures are the same as the separately admitted V13 installation.
    shelf=dict(original,carton_center_m=p["carton_center_m"],carton_size_m=p["carton_size_m"])
    shelf["support_top_m"]=reg["source_bottom_m"]-.001
    shelf["flat_top_m"]=reg["source_bottom_m"]-.005
    shelf["channel_floor_top_m"]=reg["source_bottom_m"]-.251
    station.supports(scene,shelf,"donor",p["carton_center_m"][:2],case=="flat")
    parcel=station.member(station.model(scene,"selected_carton",p["carton_center_m"]),"parcel",
                          [("box",p["carton_mass_kg"],p["carton_size_m"],(0,0,0),".72 .49 .27")],mu=original["friction_mu"])
    contact_sensor(parcel,"box")
    receiver(scene,p)
    for fixture in reg["obstacles"]:
        w,d,h=fixture["size_m"]
        station.member(station.model(scene,fixture["id"],[*fixture["center_xy_m"],0],True),"footprint",
                       [("reserved_volume",20.,(w,d,h),(0,0,h/2),".34 .39 .41")])
    return ET.tostring(tree,encoding="utf-8",xml_declaration=True)
