"""Shipping F vertical sectional door and its independent clearance-test fixtures."""
import json
import math
from xml.etree import ElementTree as ET

from sim.endurance_world import world as rover_world
from sim.outbound_arm import HALL, ROOT, GRAPHITE, IVORY, ORANGE, model, solid
from sim.scout_pivot_grip import joint, numbers, text

SITE=ROOT/"sim/shipping_f.json"
PROFILE="raised_centered"
PERIOD=.02
DURATION=32.
PIN_STROKE=.160
JAM_STROKE=.150
CLIP_STROKE=.50


def site():
    return json.loads(SITE.read_bytes())


def box(link,name,size,offset,color):
    for tag in ("collision","visual"):
        item=ET.SubElement(link,tag,name=name)
        text(item,"pose",numbers((*offset,0,0,0)))
        text(ET.SubElement(ET.SubElement(item,"geometry"),"box"),"size",numbers(size))
        if tag=="visual":text(ET.SubElement(item,"material"),"diffuse",color)


def stationary(w,name,pos,size):
    m=model(w,name,pos,True)
    link=ET.SubElement(m,"link",name="facility")
    box(link,"envelope",size,(0,0,size[2]/2),GRAPHITE)


def world(step=.001):
    spec=site();d=spec["door"];gx,gy=d["center_xy_m"];width=d["clear_width_m"]
    thick,w,h=d["panel_size_m"];stroke=d["stroke_m"];bottom=d["closed_bottom_m"]
    doc=ET.parse(HALL).getroot();wld=doc.find("world");wld.set("name","shipping_f_portal")
    wld.find("physics/max_step_size").text=str(step)
    for m in list(wld.findall("model")):
        if m.findtext("static","false") not in ("1","true"):wld.remove(m)
    ET.SubElement(wld,"plugin",filename="gz-sim-contact-system",name="gz::sim::systems::Contact")
    rover=ET.fromstring(rover_world(PROFILE,step,False)).find("world/model[@name='rover']")
    rover.find("pose").text=numbers((d["start_x_m"],gy,0,0,0,0));wld.append(rover)
    for entry in spec["fixtures"]:
        stationary(wld,entry["id"],[*entry["center_xy_m"],0.],entry["size_m"])
    west,east,south,north=spec["bounds_xy_m"];sh=spec["shell"];depth=sh["wall_thickness_m"]
    for tag,a,b,side in (("south",south,gy-width/2-.20,-1),("north",gy+width/2+.20,north,1)):
        # Recess the guides into the frame; the shutter is free to rise above the opening.
        stationary(wld,"f_gate_wall_"+tag,(gx,(a+b)/2,0),(depth,b-a,sh["height_m"]))
        stationary(wld,"f_gate_return_"+tag,(gx+.155,gy+side*(width/2+.1),0),(.090,.20,sh["height_m"]))
    for tag,yy in (("north",north),("south",south)):
        stationary(wld,"f_outer_"+tag,((west+east)/2,yy,0),(east-west,depth,sh["height_m"]))
    gate=model(wld,"gate",(gx,gy,0.));text(gate,"self_collide","true")
    frame=solid(gate,"frame",(0,0,0),(.16,.08,3.64),70.,GRAPHITE,(.14,1.28,1.82))
    box(frame,"south_guide",(.16,.08,3.64),(.14,-1.28,1.82),GRAPHITE)
    box(frame,"overhead_drive",(.22,2.64,.15),(.16,0,3.50),GRAPHITE)
    mount=ET.SubElement(gate,"joint",name="foundation",type="fixed");text(mount,"parent","world");text(mount,"child","frame")
    leaf=solid(gate,"leaf",(0,0,bottom+h/2),(thick,w,h),d["panel_mass_kg"],IVORY)
    for elem in list(leaf):
        if elem.tag in ("collision","visual"):leaf.remove(elem)
    for i in range(5):box(leaf,"section_"+str(i),(thick,w,h/5),(0,0,h*((i+.5)/5-.5)),IVORY)
    sensor=ET.SubElement(leaf,"sensor",name="jam_contact",type="contact");text(sensor,"always_on","true")
    text(sensor,"update_rate",100);cs=ET.SubElement(sensor,"contact")
    text(cs,"collision","section_4");text(cs,"topic","/loadwise/crossing/contact")
    joint(gate,"vertical_door","frame","leaf","0 0 1",0,stroke,950.,18.,"prismatic")
    # Both fixtures enter from outside the free panel width. A cross-pin goes
    # beneath the open lower edge; a separate fault stop lies above the closed leaf.
    for name,y,z,direction,maxq in (("lock_pin",-1.30,1.641,"0 1 0",PIN_STROKE),
                                    ("jam_stop",1.30,2.036,"0 -1 0",JAM_STROKE)):
        solid(gate,name,(0,y,z),(.068,.11,.040),.85,ORANGE)
        joint(gate,name+"_axis","frame",name,direction,0,maxq,130.,8.,"prismatic")
    test=model(wld,"obstruction",(gx-.52,gy+.80,0))
    solid(test,"test_bar",(0,0,.31),(.17,.15,.62),3.2,ORANGE)
    joint(test,"test_stroke","world","test_bar","1 0 0",0,CLIP_STROKE,115.,6.,"prismatic")
    return ET.tostring(doc,encoding="utf8",xml_declaration=True)


def corners(world_bytes):
    """Precompute local conservative bounds for the registered truck collision geometry."""
    rover=ET.fromstring(world_bytes).find("world/model[@name='rover']")
    answer={}
    for link in rover.findall("link"):
        points=[]
        for collision in link.findall("collision"):
            p=list(map(float,collision.findtext("pose","0 0 0 0 0 0").split()))
            if collision.find("geometry/box") is not None:
                hx,hy,hz=[q/2 for q in map(float,collision.findtext("geometry/box/size").split())]
            else:
                # Cylinders are tire-axis aligned in this plant. These local
                # corners bound the physical cylindrical tire conservatively.
                hx=hy=float(collision.findtext("geometry/cylinder/radius"));hz=float(collision.findtext("geometry/cylinder/length"))/2
            sr,sp,sy=map(math.sin,p[3:]);cr,cp,cy=map(math.cos,p[3:])
            for x in (-hx,hx):
                for y in (-hy,hy):
                    for z in (-hz,hz):
                        points.append((p[0]+cy*cp*x+(cy*sp*sr-sy*cr)*y+(cy*sp*cr+sy*sr)*z,
                                       p[1]+sy*cp*x+(sy*sp*sr+cy*cr)*y+(sy*sp*cr-cy*sr)*z,
                                       p[2]-sp*x+cp*sr*y+cp*cr*z))
        answer[link.get("name")]=points
    return answer
