"""One physically addressed pallet among thirty surveyed shipping positions."""
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET

from gazebo_bridge import shipping_mobile_world as mobile
from gazebo_bridge import shipping_pick_world as station
from sim.forklift_world import MACHINE, add_link, forklift_world
from sim.gazebo_world import values
from sim.scout_world import contact_sensor

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results/endurance-v2/shipping-pallet-matrix"
PLAN = RESULTS / "plan.json"
TAGS = mobile.TAGS


def plan():
    return json.loads(PLAN.read_bytes())


def stock(p):
    rows = json.loads((ROOT / p["stock_record"]).read_bytes())["slots"]
    if [s["id"] for s in rows] != p["conditions"]:
        raise ValueError("Surveyed stock differs from the matrix registration")
    return rows


def board_top(p, level):
    return p["beam_centers_z_m"][level-1] + p["board_offset_from_beam_m"] + p["board_thickness_m"]/2


def registration(case):
    p = plan()
    row = next((s for s in stock(p) if s["id"] == case), None)
    if row is None:
        raise ValueError(f"Unknown selected stock address {case}")
    x, y, _ = row["center_xyz_m"]
    tier = int(case.split("-")[2][1:])
    top = board_top(p, tier)
    bottom = top + .001
    carton = bottom + p["runner_height_m"] + p["deck_thickness_m"] + .001
    fixtures = json.loads((ROOT/p["shipping_site"]).read_bytes())["fixtures"]
    obstacles = []
    clearance = {}
    for f in fixtures:
        if f["kind"] == "rack":
            continue
        xy = p["relocated_fixtures_xy_m"].get(f["id"], f["center_xy_m"])
        obstacles.append(dict(f, center_xy_m=xy, original_center_xy_m=f["center_xy_m"]))
        width, depth, _ = f["size_m"]
        fx, fy = xy
        dx = max(abs(fx-x)-.3425-width/2, 0.)
        dy = max((p["retire_base_y_m"]-.4)-(fy+depth/2), fy-depth/2-(y+.395), 0.)
        clearance[f["id"]] = math.hypot(dx,dy)
    return dict(slot=case, tier=tier, rack_id=row["rack_id"], board_top_m=top,
                rack_front_y_m=p["rack_front_y_m"], survey_center_m=row["center_xyz_m"],
                carton_size_m=row["size_m"], carton_center_m=[x,y,carton+row["size_m"][2]/2],
                pallet_bottom_m=bottom, initial_carton_bottom_m=carton, source_bottom_m=carton,
                channel_free_m=p["runner_height_m"], pallet_present=True,
                approach_mast_m=top+p["pocket_entry_relative_to_board_m"],
                carry_mast_m=top+p["lifting_relative_to_board_m"], travel_mast_m=p["travel_mast_m"],
                release_mast_m=p["release_mast_m"], start_xy_m=[x,p["start_base_y_m"]],
                receiver_xy_m=[x,p["receiver_y_m"]], obstacles=obstacles, obstacle_clearances_m=clearance,
                corridor_gap_m=min(clearance.values()))


def pallet_parts(p):
    height, thick = p["runner_height_m"], p["deck_thickness_m"]
    parts = [("deck",2.2,(.68,.79,thick),(0.,0.,height+thick/2),".66 .50 .34")]
    for name, x in (("left",-.32),("center",0.),("right",.32)):
        parts.append(("runner_"+name,.6,(.045,.79,height),(x,0,height/2),".47 .34 .22"))
    return parts


def rack(scene, p, reg, fixture, rows):
    selected = reg["rack_id"] == fixture["id"]
    width, depth, height = fixture["size_m"]
    cx, cy = fixture["center_xy_m"]
    parts = []
    for level, z in enumerate(p["beam_centers_z_m"],1):
        parts.append((f"board_L{level}",8.,(width-.14,depth-.11,p["board_thickness_m"]),
                      (0,0,z+p["board_offset_from_beam_m"]),".60 .44 .29"))
        for side,sign in (("front",-1),("rear",1)):
            parts.append((f"beam_{side}_L{level}",4.,(width,.085,.125),(0,sign*(depth/2-.053),z),".81 .29 .08"))
    for i,sx in enumerate((-1,1)):
        for j,sy in enumerate((-1,1)):
            parts.append((f"post_{i}_{j}",3.,(.095,.08,height),(sx*(width/2-.06),sy*(depth/2-.04),height/2),".21 .31 .32"))
    for row in rows:
        if row["rack_id"] != fixture["id"] or row["id"] == reg["slot"]:
            continue
        x,y,_ = row["center_xyz_m"]
        size = row["size_m"]
        top = board_top(p,int(row["id"].split("-")[2][1:]))
        name = row["id"].replace("-","_")
        for part,mass,dims,(dx,dy,dz),color in pallet_parts(p):
            parts.append(("pallet_"+name+"_"+part,mass,dims,(x-cx+dx,y-cy+dy,top+dz),color))
        parts.append(("stock_"+name,p["carton_mass_kg"],size,
                      (x-cx,y-cy,top+p["runner_height_m"]+p["deck_thickness_m"]+size[2]/2),".65 .50 .32"))
    link = station.member(station.model(scene,"donor" if selected else "adjacent_rack",(cx,cy,0),True),"shelf",parts)
    if selected:
        contact_sensor(link,"board_L"+str(reg["tier"]))


def world(step,case):
    if step not in (.001,.0005):
        raise ValueError("Unregistered physics step")
    p = plan()
    reg = registration(case)
    tree = ET.fromstring(forklift_world("low",.001))
    scene = tree.find("world")
    scene.set("name","shipping_pallet_matrix")
    scene.find("physics/max_step_size").text=str(step)
    scene.remove(scene.find("model[@name='pallet']"))
    ET.SubElement(scene,"plugin",filename="gz-sim-contact-system",name="gz::sim::systems::Contact")
    contact_sensor(scene.find("model[@name='ground']/link"),"ground")
    rover = scene.find("model[@name='rover']")
    rover.find("pose").text = values([*reg["start_xy_m"],.005,0,0,math.pi/2])
    rover.remove(rover.find("link[@name='mast_assembly']"))
    weight, *rails = MACHINE
    parts = [(weight[0],p["counterweight_mass_kg"],(.32,.39,.26),weight[3],weight[4])]
    length = p["mast_rails_length_m"]
    for name,_,_,(x,y,_),color in rails:
        parts.append((name,p["mast_rail_mass_kg"],(.045,.045,length),(x,y,.12+length/2),color))
    add_link(rover,"mast_assembly",parts)
    rover.find("joint[@name='lift']/axis/limit/upper").text=str(p["maximum_mast_travel_m"])
    rover.find("joint[@name='lift']/axis/limit/effort").text=str(p["mast_force_limit_n"])
    fixtures = json.loads((ROOT/p["shipping_site"]).read_bytes())["fixtures"]
    rows = stock(p)
    for f in fixtures:
        if f["kind"]=="rack":
            rack(scene,p,reg,f,rows)
    mobile.receiver(scene,dict(p,receiver_xy_m=reg["receiver_xy_m"]))
    for side in ("left","right"):
        contact_sensor(scene.find("model[@name='receiver']/link"),"edge_"+side)
        contact_sensor(rover.find("link[@name='fork']"),"tine_"+side)
    for f in reg["obstacles"]:
        w,d,h = f["size_m"]
        station.member(station.model(scene,f["id"],[*f["center_xy_m"],0],True),"footprint",
                       [("reserved_volume",20.,(w,d,h),(0,0,h/2),".32 .39 .40")])
    x,y,z = reg["carton_center_m"]
    pallet = station.member(station.model(scene,"pallet",(x,y,reg["pallet_bottom_m"])),"load",pallet_parts(p))
    for name,*_ in pallet_parts(p):
        contact_sensor(pallet,name)
    carton=station.member(station.model(scene,"selected_carton",(x,y,z)),"parcel",
                          [("box",p["carton_mass_kg"],reg["carton_size_m"],(0,0,0),".72 .52 .32")])
    contact_sensor(carton,"box")
    for model in scene.findall("model"):
        if model.findtext("static")!="true":
            ET.SubElement(model,"allow_auto_disable").text="false"
        if model.get("name") in ("pallet","selected_carton"):
            ET.SubElement(model.find("link"),"gravity").text="false"
    return ET.tostring(tree,encoding="utf-8",xml_declaration=True)
