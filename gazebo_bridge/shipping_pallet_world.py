"""Reconstruct the original Shipping F rack and place a free forkable pallet on its intact board."""
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET

from gazebo_bridge import shipping_mobile_world as truck
from gazebo_bridge import shipping_pick_world as station
from sim.gazebo_world import values
from sim.scout_world import contact_sensor

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT/"results/endurance-v2/shipping-pallet-pick"
PLAN = RESULTS/"plan.json"
TAGS = truck.TAGS


def plan():
    return json.loads(PLAN.read_bytes())


def registration(case):
    p = plan()
    survey = json.loads((ROOT/p["stock_record"]).read_bytes())
    stock = next(s for s in survey["slots"] if s["id"] == p["conditions"][case])
    x,y,_ = stock["center_xyz_m"]
    present = case == "pallet"
    base = p["support_top_m"]+.001
    underside = base+p["runner_height_m"]+p["deck_thickness_m"]+.001 if present else stock["bottom_m"]
    fixtures = json.loads((ROOT/p["shipping_site"]).read_bytes())["fixtures"]
    obstacles = []
    for original in fixtures:
        if original["id"] not in ("f_manifest","f_sort_bed"):
            continue
        pos = original["center_xy_m"]
        if original["id"] == "f_manifest":
            pos = [v+d for v,d in zip(pos,p["bench_delta_xy_m"])]
        obstacles.append(dict(original,center_xy_m=pos))
    # Conservative union of chassis, free pallet and carton swept by the straight program.
    low_y = p["retire_base_y_m"]-.4
    high_y = y+.405
    gaps = {}
    for f in obstacles:
        fx,fy = f["center_xy_m"]
        w,d,_ = f["size_m"]
        dx = max(abs(fx-x)-.34-w/2,0.)
        dy = max(low_y-(fy+d/2),(fy-d/2)-high_y,0.)
        gaps[f["id"]] = math.hypot(dx,dy)
    return dict(slot=stock["id"],carton_size_m=stock["size_m"],survey_center_m=stock["center_xyz_m"],
                carton_center_m=[x,y,underside+stock["size_m"][2]/2],initial_carton_bottom_m=underside,
                source_bottom_m=underside,pallet_bottom_m=base if present else underside,pallet_present=present,
                start_xy_m=p["start_xy_m"],receiver_xy_m=p["receiver_xy_m"],obstacles=obstacles,
                obstacle_clearances_m=gaps,corridor_gap_m=min(gaps.values()),
                channel_free_m=p["runner_height_m"] if present else stock["bottom_m"]-p["support_top_m"])


def rack(scene, p):
    fixtures = json.loads((ROOT/p["shipping_site"]).read_bytes())["fixtures"]
    n1 = next(f for f in fixtures if f["id"] == "f_rack_n1")
    w,d,h = n1["size_m"]
    parts = []
    for level,z in enumerate((.24,1.41,2.61),1):
        parts.append((f"board_L{level}",8.,(w-.14,d-.11,.040),(0,0,z+.076),".60 .44 .29"))
        for sy,label in ((-1,"front"),(1,"rear")):
            parts.append((f"beam_{label}_L{level}",4.,(w,.085,.125),(0,sy*(d/2-.053),z),".81 .29 .08"))
    for i,sx in enumerate((-1,1)):
        for j,sy in enumerate((-1,1)):
            parts.append((f"post_{i}_{j}",3.,(.095,.08,h),(sx*(w/2-.06),sy*(d/2-.04),h/2),".21 .31 .32"))
    cx,cy=n1["center_xy_m"]
    stock=json.loads((ROOT/p["stock_record"]).read_bytes())["slots"]
    for s in stock:
        if s["rack_id"]==n1["id"] and s["id"]!=p["slot"]:
            x,y,z = s["center_xyz_m"]
            parts.append(("stock_"+s["id"].replace("-","_"),12.,s["size_m"],(x-cx,y-cy,z),".65 .5 .32"))
    support=station.member(station.model(scene,"donor",(cx,cy,0),True),"shelf",parts)
    contact_sensor(support,"board_L1")


def world(step,case):
    p=plan()
    r=registration(case)
    tree=ET.fromstring(truck.world(step,"east"))
    scene=tree.find("world")
    scene.set("name","shipping_pallet_pick")
    for name in ("donor","selected_carton","receiver","f_manifest","f_sort_bed"):
        scene.remove(scene.find(f"model[@name='{name}']"))
    scene.find("model[@name='rover']/pose").text=values([*p["start_xy_m"],.005,0,0,math.pi/2])
    rack(scene,p)
    truck.receiver(scene,p)
    for label in ("left","right"):
        contact_sensor(scene.find("model[@name='receiver']/link"),"edge_"+label)
        contact_sensor(scene.find("model[@name='rover']/link[@name='fork']"),"tine_"+label)
    for ob in r["obstacles"]:
        w,d,h=ob["size_m"]
        station.member(station.model(scene,ob["id"],[*ob["center_xy_m"],0],True),"footprint",
                       [("reserved_volume",20.,(w,d,h),(0,0,h/2),".32 .39 .40")])
    x,y,z=r["carton_center_m"]
    if r["pallet_present"]:
        h,t=p["runner_height_m"],p["deck_thickness_m"]
        parts=[("deck",2.2,(.68,.79,t),(0,0,h+t/2),".66 .50 .34")]
        for name,dx in (("left",-.320),("center",0.),("right",.320)):
            parts.append(("runner_"+name,.60,(.045,.79,h),(dx,0,h/2),".47 .34 .22"))
        pallet=station.member(station.model(scene,"pallet",(x,y,r["pallet_bottom_m"])),"load",parts)
        for name,*_ in parts:
            contact_sensor(pallet,name)
    parcel=station.member(station.model(scene,"selected_carton",(x,y,z)),"parcel",
                          [("box",p["carton_mass_kg"],r["carton_size_m"],(0,0,0),".72 .52 .32")])
    contact_sensor(parcel,"box")
    for model in scene.findall("model"):
        if model.findtext("static") != "true":
            ET.SubElement(model,"allow_auto_disable").text="false"
        if model.get("name") in ("pallet","selected_carton"):
            ET.SubElement(model.find("link"),"gravity").text="false"
    return ET.tostring(tree,encoding="utf-8",xml_declaration=True)
