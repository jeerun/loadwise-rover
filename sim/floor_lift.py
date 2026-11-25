"""Registered floor-mounted platform, boarding ramp, shelf and loaded Endurance."""
import math
import xml.etree.ElementTree as ET
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT/"results/endurance-v2/floor-lift/plan.json"
def settings():
    return json.loads(PLAN.read_bytes())

def nums(seq):
    return " ".join(f"{v:.12g}" for v in seq)

def field(parent,name,text):
    ET.SubElement(parent,name).text=str(text)

def box(link,name,size,pose):
    for tag in ("collision","visual"):
        part=ET.SubElement(link,tag,name=name)
        field(part,"pose",nums(pose))
        field(ET.SubElement(ET.SubElement(part,"geometry"),"box"),"size",nums(size))
        if tag=="collision":
            ode=ET.SubElement(ET.SubElement(ET.SubElement(part,"surface"),"friction"),"ode")
            field(ode,"mu",.86);field(ode,"mu2",.86)

def machine(world,name,link_name,pose,fixed):
    m=ET.SubElement(world,"model",name=name)
    field(m,"pose",nums(pose));field(m,"static","true" if fixed else "false")
    return m,ET.SubElement(m,"link",name=link_name)

def build(step=.001):
    p=settings();tree=ET.parse(ROOT/p["hall"]);w=tree.find("world")
    w.set("name","outbound_vehicle_elevator");w.find("physics/max_step_size").text=str(step)
    for m in list(w.findall("model")):
        if m.get("name")=="transfer":
            m.set("name","rover");m.find("pose").text=nums([*p["start_xy_m"],0,0,0,0])
        elif m.get("name").startswith("standby_"):w.remove(m)
    a,b=p["ramp_top_xz_m"];angle=math.atan2(b[1]-a[1],b[0]-a[0])
    _,ramp=machine(w,"boarding_ramp","surface",[(a[0]+b[0])/2,p["platform_center_xy_m"][1],(a[1]+b[1])/2,0,-angle,0],True)
    box(ramp,"boarding_surface",[math.dist(a,b),p["ramp_width_m"],.042],[0,0,-.021,0,0,0])
    _,shelf=machine(w,"shelf","surface",[*p["shelf_top_xyz_m"],0,0,0],True)
    sx,sy,sz=p["shelf_size_m"];top=p["shelf_top_xyz_m"][2]
    box(shelf,"rack_top",[sx,sy,sz],[0,0,-sz/2,0,0,0])
    for i,x in enumerate([-.54,.54]):
        for j,y in enumerate([-.215,.215]):
            box(shelf,f"upright_{i}_{j}",[.05,.05,top-sz],[x,y,-(top+sz)/2,0,0,0])
    m,deck=machine(w,"lift","deck",[*p["platform_center_xy_m"],p["platform_low_top_m"],0,0,0],False)
    dx,dy,dz=p["platform_size_m"];mass=p["platform_mass_kg"]
    inertia=ET.SubElement(deck,"inertial");field(inertia,"pose",nums([0,0,-dz/2,0,0,0]));field(inertia,"mass",mass)
    I=ET.SubElement(inertia,"inertia")
    for k,value in (("ixx",mass*(dy**2+dz**2)/12),("iyy",mass*(dx**2+dz**2)/12),("izz",mass*(dy**2+dx**2)/12),
                    ("ixy",0),("ixz",0),("iyz",0)):field(I,k,value)
    box(deck,"surface",[dx,dy,dz],[0,0,-dz/2,0,0,0])
    sensor=ET.SubElement(deck,"sensor",name="load_contact",type="contact")
    field(sensor,"always_on","true");field(sensor,"update_rate","500")
    contact=ET.SubElement(sensor,"contact");field(contact,"collision","surface");field(contact,"topic","/loadwise/crossing/contact")
    guide=ET.SubElement(m,"joint",name="vertical_travel",type="prismatic")
    field(guide,"parent","world");field(guide,"child","deck")
    axis=ET.SubElement(guide,"axis");field(axis,"xyz","0 0 1");limit=ET.SubElement(axis,"limit")
    for k,v in (("lower",0),("upper",p["platform_max_stroke_m"]),("effort",p["platform_effort_limit_n"]),
                ("velocity",p["platform_speed_limit_mps"])):field(limit,k,v)
    ET.SubElement(w,"plugin",name="gz::sim::systems::Contact",filename="gz-sim-contact-system")
    return ET.tostring(tree.getroot(),encoding="utf-8",xml_declaration=True)
