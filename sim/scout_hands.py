"""Independent telescoping arms and free inspection specimen on the two-wheel scout."""
import json
from pathlib import Path
import xml.etree.ElementTree as ET

from sim.balancing_scout import PLAN as BASE, add_shape, world_sdf
from sim.gazebo_world import inertial, values
from sim.scout_world import box, contact_sensor, diagonal

PLAN=Path(__file__).resolve().parents[1]/"results/scout-hands/plan.json"
ORDER=("body","left","right","forearm_l","pad_l","forearm_r","pad_r","specimen","shelf")


def block(model,name,pos,dims,mass,color,mu,collision):
    link=ET.SubElement(model,"link",name=name)
    ET.SubElement(link,"pose").text=values((*pos,0,0,0))
    dx,dy,dz=dims
    link.append(ET.fromstring(inertial(mass,[0,0,0],diagonal(mass*(dy*dy+dz*dz)/12,mass*(dx*dx+dz*dz)/12,mass*(dx*dx+dy*dy)/12))))
    add_shape(link,collision,box(dims),[0,0,0],color,mu)
    return link


def slider(model,name,parent,child,axis,minimum,maximum,force):
    joint=ET.SubElement(model,"joint",name=name,type="prismatic")
    ET.SubElement(joint,"parent").text=parent
    ET.SubElement(joint,"child").text=child
    axis_el=ET.SubElement(joint,"axis")
    ET.SubElement(axis_el,"xyz").text=values(axis)
    limit=ET.SubElement(axis_el,"limit")
    for k,v in (("lower",minimum),("upper",maximum),("effort",force)):
        ET.SubElement(limit,k).text=str(v)


def make_world(step):
    plan=json.loads(PLAN.read_bytes())
    h,obj,shelf=plan["hands"],plan["specimen"],plan["shelf"]
    root=ET.fromstring(world_sdf(step))
    world=root.find("world")
    ET.SubElement(world,"plugin",filename="gz-sim-contact-system",name="gz::sim::systems::Contact")
    model=world.find("model[@name='balance_scout']")
    block(model,"trim",h["trim_center_m"],h["trim_size_m"],h["trim_mass_kg"],".2 .25 .26",.8,"trim")
    joint=ET.SubElement(model,"joint",name="fixed_trim",type="fixed")
    ET.SubElement(joint,"parent").text="body";ET.SubElement(joint,"child").text="trim"
    x,y,z=h["arm_origin_m"]
    for tag,sgn in (("l",1),("r",-1)):
        arm,pad="forearm_"+tag,"pad_"+tag
        block(model,arm,[x,sgn*y,z],h["arm_size_m"],h["arm_mass_each_kg"],".71 .46 .14",.8,"rail")
        block(model,pad,[x+h["pad_offset_x_m"],sgn*y,z],h["pad_size_m"],h["pad_mass_each_kg"],".16 .32 .38",h["pad_friction_mu"],"face")
        slider(model,"extend_"+tag,"body",arm,(1,0,0),-.0001,h["reach_m"]+.0005,h["reach_limit_n"])
        slider(model,"close_"+tag,arm,pad,(0,-sgn,0),-.0001,h["closure_m"]+.0005,h["closure_limit_n"])
    sample=ET.SubElement(world,"model",name="specimen")
    dz=obj["size_m"][2]
    link=block(sample,"sample",[obj["x_m"],0,obj["initial_bottom_m"]+dz/2],obj["size_m"],obj["mass_kg"],".95 .45 .10",obj["friction_mu"],"loose")
    contact_sensor(link,"loose")
    fixture=ET.SubElement(world,"model",name="test_fixture")
    block(fixture,"shelf",[obj["x_m"],0,shelf["top_z_m"]-shelf["size_m"][2]/2],shelf["size_m"],shelf["mass_kg"],".42 .45 .49",.8,"support")
    slider(fixture,"lower","world","shelf",(0,0,1),-shelf["lowering_m"]-.002,.001,shelf["force_limit_n"])
    return ET.tostring(root,encoding="utf-8")
