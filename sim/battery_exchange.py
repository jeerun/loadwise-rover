"""Guided exchange fixture for two distinct removable Endurance-sized packs."""
import json
from xml.etree import ElementTree as ET

from sim.outbound_arm import HALL,ROOT,model,solid
from sim.scout_pivot_grip import joint,text

BASE=(30.70,-2.80,0.)
PITCH=.540
STROKE=.460
LIFT=.074
CAPS={"index_axis":135.,"withdraw":100.,"insert":100.,"unlock":38.}


def pack_spec():
    source=json.loads((ROOT/"sim/endurance-v2.json").read_bytes())
    rows=[p for p in source["fixed_parts"] if p[0]=="battery"]
    if len(rows)!=1:raise ValueError("Missing original Endurance battery mass register")
    _,mass,size,com=rows[0]
    return mass,tuple(size),com[2]


def anchor(model,name,link):
    j=ET.SubElement(model,"joint",name=name,type="fixed")
    text(j,"parent","world");text(j,"child",link)


def make_world(step=.001):
    mass,size,z=pack_spec()
    doc=ET.parse(HALL).getroot();world=doc.find("world")
    world.set("name","outbound_battery_fixture")
    world.find("physics/max_step_size").text=str(step)
    for m in list(world.findall("model")):
        if m.findtext("static","false") not in ("true","1"):world.remove(m)
    ET.SubElement(world,"plugin",filename="gz-sim-contact-system",name="gz::sim::systems::Contact")
    cell=model(world,"station",BASE)
    solid(cell,"base",(0,0,0),(1.72,.36,.025),26.,".16 .20 .21 1",(0,-STROKE,.0125))
    anchor(cell,"dock","base")
    solid(cell,"shuttle",(0,-STROKE,.039),(.98,.212,.036),12.,".48 .49 .46 1",(PITCH/2,0,0))
    solid(cell,"outgoing",(0,0,z),size,mass,".20 .25 .28 1",sensor=True)
    solid(cell,"replacement",(PITCH,-STROKE,z),size,mass,".64 .31 .08 1",sensor=True)
    for name,parent,child,axis,stroke,force in (
        ("index_axis","base","shuttle","-1 0 0",PITCH,CAPS["index_axis"]),
        ("withdraw","shuttle","outgoing","0 -1 0",STROKE,CAPS["withdraw"]),
        ("insert","shuttle","replacement","0 1 0",STROKE+.006,CAPS["insert"])):
        joint(cell,name,parent,child,axis,-.001,stroke+.001,force,4.,"prismatic")
    latch=model(world,"dock_lock",BASE)
    solid(latch,"post",(0,0,0),(.055,.05,.12),1.,".27 .29 .26 1",(.234,-.137,.061))
    anchor(latch,"frame","post")
    solid(latch,"bolt",(.165,-.135,.077),(.042,.022,.055),.30,".66 .35 .07 1",sensor=True)
    joint(latch,"unlock","post","bolt","0 0 1",0.,LIFT+.001,CAPS["unlock"],2.,"prismatic")
    stop=model(world,"dock_seat",(BASE[0],BASE[1]+.130,z),True)
    solid(stop,"backstop",(0,0,0),(.34,.020,.040),1.,".44 .47 .49 1")
    return ET.tostring(doc,encoding="utf-8",xml_declaration=True)
