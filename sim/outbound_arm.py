"""Original fixed SCARA tooling cell. All coordinates and dimensions are metres."""
import math
from pathlib import Path
from xml.etree import ElementTree as ET

from sim.scout_pivot_grip import joint, numbers, text

ROOT = Path(__file__).resolve().parents[1]
HALL = ROOT / "results/endurance-v2/outbound-dispatch/outfeed/world.sdf"
BASE = (39.60,5.18,1.110)
NESTS = {"A": (39.24,4.84), "B": (39.96,4.84)}
TOP = 1.145
PART_SIZE = (.072,.076,.060)
PART_MASS = .180
LINKS = ("base","upper","forearm","quill","tool","finger_l","finger_r")
JOINTS = ("shoulder","elbow","slide","clocking","grip_l","grip_r")
LIMITS = (46.,28.,115.,7.,18.,18.)
GRAPHITE,IVORY,ORANGE = ".12 .16 .17 1",".74 .74 .67 1",".82 .28 .06 1"


def solid(model,name,origin,size,mass,color,offset=(0,0,0),sensor=False):
    link=ET.SubElement(model,"link",name=name)
    text(link,"pose",numbers((*origin,0,0,0)))
    inertial=ET.SubElement(link,"inertial")
    text(inertial,"pose",numbers((*offset,0,0,0)))
    text(inertial,"mass",mass)
    inertia=ET.SubElement(inertial,"inertia")
    for key,i,j in (("ixx",1,2),("iyy",0,2),("izz",0,1)):
        text(inertia,key,mass*(size[i]**2+size[j]**2)/12)
    for key in ("ixy","ixz","iyz"):
        text(inertia,key,0)
    for tag in ("collision","visual"):
        item=ET.SubElement(link,tag,name="solid")
        text(item,"pose",numbers((*offset,0,0,0)))
        text(ET.SubElement(ET.SubElement(item,"geometry"),"box"),"size",numbers(size))
        if tag=="collision":
            surface=ET.SubElement(item,"surface")
            ode=ET.SubElement(ET.SubElement(surface,"friction"),"ode")
            text(ode,"mu",.9)
            text(ode,"mu2",.9)
        else:
            text(ET.SubElement(item,"material"),"diffuse",color)
    if sensor:
        channel=ET.SubElement(link,"sensor",name="work_contact",type="contact")
        text(channel,"always_on","true")
        text(channel,"update_rate",100)
        contact=ET.SubElement(channel,"contact")
        text(contact,"collision","solid")
        text(contact,"topic","/loadwise/crossing/contact")
    return link


def model(world,name,pos,static=False):
    m=ET.SubElement(world,"model",name=name)
    text(m,"pose",numbers((*pos,0,0,0)))
    if static:text(m,"static","true")
    return m


def make_world(step):
    doc=ET.parse(HALL).getroot()
    world=doc.find("world")
    world.set("name","outbound_bench")
    world.find("physics/max_step_size").text=str(step)
    for m in list(world.findall("model")):
        if m.findtext("static","false") not in ("1","true"):world.remove(m)
    ET.SubElement(world,"plugin",filename="gz-sim-contact-system",name="gz::sim::systems::Contact")
    robot=model(world,"arm",BASE)
    solid(robot,"base",(0,0,0),(.21,.21,.325),9.,GRAPHITE,(0,0,.1625))
    pin=ET.SubElement(robot,"joint",name="mount",type="fixed")
    text(pin,"parent","world")
    text(pin,"child","base")
    solid(robot,"upper",(0,0,.360),(.320,.084,.060),2.9,IVORY,(.160,0,0))
    solid(robot,"forearm",(.320,0,.415),(.280,.072,.052),1.75,IVORY,(.140,0,0))
    solid(robot,"quill",(.600,0,.376),(.042,.042,.163),.36,GRAPHITE,(0,0,-.055))
    solid(robot,"tool",(.600,0,.242),(.079,.138,.042),.28,GRAPHITE)
    for name,sgn in (("finger_l",1),("finger_r",-1)):
        solid(robot,name,(.600,sgn*.063,.191),(.065,.012,.052),.09,GRAPHITE)
    joint(robot,"shoulder","base","upper","0 0 1",-3.13,3.13,LIMITS[0],.4)
    joint(robot,"elbow","upper","forearm","0 0 1",-2.6,2.6,LIMITS[1],.22)
    joint(robot,"slide","forearm","quill","0 0 -1",0,.152,LIMITS[2],1.4,"prismatic")
    joint(robot,"clocking","quill","tool","0 0 1",-3.14,3.14,LIMITS[3],.04)
    for side,axis in (("l","0 -1 0"),("r","0 1 0")):
        joint(robot,"grip_"+side,"tool","finger_"+side,axis,0,.034,18.,.18,"prismatic")
    for name,(x,y) in NESTS.items():
        nest=model(world,"nest_"+name.lower(),(x,y,TOP-.035/2),True)
        solid(nest,"seat",(0,0,0),(.14,.14,.035),1.,GRAPHITE)
    part=model(world,"part",(*NESTS["A"],TOP+PART_SIZE[2]/2+.0001))
    solid(part,"body",(0,0,0),PART_SIZE,PART_MASS,ORANGE,sensor=True)
    return ET.tostring(doc,encoding="utf-8",xml_declaration=True)


def angles(station):
    x,y=NESTS[station]
    dx,dy=x-BASE[0],y-BASE[1]
    elbow=-math.acos((dx*dx+dy*dy-.32**2-.28**2)/(2*.32*.28))
    shoulder=math.atan2(dy,dx)-math.atan2(.28*math.sin(elbow),.32+.28*math.cos(elbow))
    return shoulder,elbow
