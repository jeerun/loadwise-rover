"""Pit-mounted transfer table and a separately supported three-pallet railcar deck fixture."""
import copy
from xml.etree import ElementTree as ET

from sim.battery_exchange import anchor
from sim.outbound_arm import HALL, ROOT, model, solid
from sim.scout_pivot_grip import joint, numbers, text
from sim.square_rail import read,SURVEY

RAIL=read(SURVEY)
WEST=RAIL["stations"][0]
X,Y=27.60,WEST["y_m"]
TOP=RAIL["car"]["deck_top_m"]
LANDING=WEST["x_m"]+RAIL["car"]["pallets"][0]["offset_xy_m"][0]
STROKE=LANDING-X+.045
LIFT_CAP,FEED_CAP=6000.,1300.
PALLET=[
    ("left_runner",4.,(.105,.80,.105),(-.46,0,.0525)),
    ("middle_runner",4.,(.105,.80,.105),(0,0,.0525)),
    ("right_runner",4.,(.105,.80,.105),(.46,0,.0525)),
    ("top_board",8.,(1.20,.80,.035),(0,0,.1225)),
    ("secured_parts_bin",100.,(1.13,.74,.52),(0,0,.400))]
LINKS={"lift":["base","deck","pusher"],"train":["deck"],"freight":["pallet"]}


def friction(link,mu):
    for key in ("mu","mu2"):link.find("collision/surface/friction/ode/"+key).text=str(mu)


def package(link):
    base_col=link.find("collision");base_vis=link.find("visual")
    link.remove(base_col);link.remove(base_vis)
    mass=sum(p[1] for p in PALLET)
    com=[sum(p[1]*p[3][i] for p in PALLET)/mass for i in range(3)]
    inertial=link.find("inertial")
    inertial.find("pose").text=numbers((*com,0,0,0))
    for key,i,j in (("ixx",1,2),("iyy",0,2),("izz",0,1)):
        inertial.find("inertia/"+key).text=str(sum(m*((size[i]**2+size[j]**2)/12+
                                (pos[i]-com[i])**2+(pos[j]-com[j])**2) for _,m,size,pos in PALLET))
    for name,_,size,center in PALLET:
        for reference in (base_col,base_vis):
            part=copy.deepcopy(reference);part.set("name",name)
            part.find("pose").text=numbers((*center,0,0,0))
            part.find("geometry/box/size").text=numbers(size)
            link.append(part)
        if name.endswith("runner"):
            sensor=ET.SubElement(link,"sensor",name=name+"_contact",type="contact")
            text(sensor,"always_on","true");text(sensor,"update_rate",100)
            source=ET.SubElement(sensor,"contact");text(source,"collision",name)
            text(source,"topic","/loadwise/crossing/contact")


def make_world(step=.001,offset=False):
    doc=ET.parse(HALL).getroot();world=doc.find("world");world.set("name","west_rail_loading_bench")
    for old in list(world.findall("model")):world.remove(old)
    world.find("physics/max_step_size").text=str(step)
    ET.SubElement(world,"plugin",filename="gz-sim-contact-system",name="gz::sim::systems::Contact")
    for name,origin,size in (("pit_floor",(X,Y,-.44),(4.,4.,.12)),
                             ("south_apron",(X,Y-1.35,-.055),(1.75,1.62,.11))):
        fixture=model(world,name,origin,True);solid(fixture,"slab",(0,0,0),size,1.,".45 .45 .43 1")
    lift=model(world,"lift",(X,Y,0))
    solid(lift,"base",(0,0,-.31),(1.37,1.11,.09),180.,".22 .25 .25 1");anchor(lift,"anchors","base")
    deck=solid(lift,"deck",(0,0,-.05),(1.28,1.06,.10),170.,".34 .49 .50 1");friction(deck,.22)
    pusher=solid(lift,"pusher",(-.645,0,.21),(.06,.71,.25),12.,".75 .34 .12 1");friction(pusher,.22)
    joint(lift,"hoist","base","deck","0 0 1",0,TOP+.010,LIFT_CAP,55.,"prismatic")
    joint(lift,"feed","deck","pusher","1 0 0",0,STROKE+.020,FEED_CAP,15.,"prismatic")
    berth=model(world,"train",(WEST["x_m"],Y+(.18 if offset else 0),0),True)
    body=RAIL["car"];h=TOP-body["bottom_m"]
    receiver=solid(berth,"deck",(0,0,TOP-h/2),(body["length_m"],body["width_m"],h),520.,".38 .49 .48 1")
    friction(receiver,.22)
    pallet=model(world,"freight",(X,Y,.0002))
    moving=solid(pallet,"pallet",(0,0,0),(1.2,.8,.66),120.,".68 .37 .13 1");friction(moving,.22)
    package(moving)
    return ET.tostring(doc,encoding="utf-8",xml_declaration=True)
