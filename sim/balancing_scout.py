"""Build a free two-wheel vehicle with its rigid-body COM above a single axle."""
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET
from sim.gazebo_world import inertial, shape, values

PLAN=Path(__file__).resolve().parents[1]/"results/balance-scout/plan.json"


def add_shape(link,name,geom,pos,color,mu):
    parts=ET.fromstring("<parts>"+shape(name,geom,pos,color)+"</parts>")
    for elem in parts.findall("collision/surface/friction/ode/*"):
        elem.text=str(mu)
    link.extend(parts)


def assemble(scene,plan):
    g=plan["geometry"]
    scout=ET.SubElement(scene,"model",name="balance_scout")
    radius=g["wheel_radius_m"]
    ET.SubElement(scout,"pose").text=values((0,0,radius+g["initial_gap_m"],0,math.radians(plan["disturbance"]["initial_pitch_deg"]),0))
    dx,dy,dz=g["body_size_m"];mass=g["body_mass_kg"];com=g["com_above_axle_m"]
    body=ET.SubElement(scout,"link",name="body")
    diagonal=[mass*(dy*dy+dz*dz)/12,mass*(dx*dx+dz*dz)/12,mass*(dx*dx+dy*dy)/12]
    tensor=lambda d:[[d[i] if i==j else 0 for j in range(3)] for i in range(3)]
    body.append(ET.fromstring(inertial(mass,(0,0,com),tensor(diagonal))))
    add_shape(body,"shell",f"<box><size>{values((dx,dy,dz))}</size></box>",(0,0,com),".83 .60 .18",g["tire_friction_mu"])
    wheel_mass=g["wheel_mass_each_kg"];inertia=.4*wheel_mass*radius**2
    for side,sign in [("left",1),("right",-1)]:
        wheel=ET.SubElement(scout,"link",name=side)
        ET.SubElement(wheel,"pose").text=values((0,sign*g["wheel_track_m"]/2,0,0,0,0))
        wheel.append(ET.fromstring(inertial(wheel_mass,(0,0,0),tensor([inertia]*3))))
        add_shape(wheel,"tire",f"<sphere><radius>{radius}</radius></sphere>",(0,0,0),".12 .19 .17",g["tire_friction_mu"])
        joint=ET.SubElement(scout,"joint",name=side+"_drive",type="revolute")
        ET.SubElement(joint,"parent").text="body";ET.SubElement(joint,"child").text=side
        axis=ET.SubElement(joint,"axis");ET.SubElement(axis,"xyz").text="0 1 0"
        lim=ET.SubElement(axis,"limit");ET.SubElement(lim,"effort").text=str(plan["controller"]["per_wheel_torque_limit_nm"])
        for key,value in [("lower","-1e16"),("upper","1e16")]:ET.SubElement(lim,key).text=value
    return scout


def world_sdf(step):
    plan=json.loads(PLAN.read_bytes());g=plan["geometry"]
    root=ET.Element("sdf",version="1.9");scene=ET.SubElement(root,"world",name="self_balance")
    ET.SubElement(scene,"gravity").text=values((0,0,-g["gravity_mps2"]))
    physics=ET.SubElement(scene,"physics",name="fixed_step",type="ignored")
    ET.SubElement(physics,"max_step_size").text=str(step);ET.SubElement(physics,"real_time_factor").text="0"
    plugin=ET.SubElement(scene,"plugin",filename="gz-sim-physics-system",name="gz::sim::systems::Physics")
    ET.SubElement(plugin,"engine").text="gz-physics-dartsim-plugin"
    ground=ET.SubElement(scene,"model",name="floor");ET.SubElement(ground,"static").text="true"
    add_shape(ET.SubElement(ground,"link",name="surface"),"slab","<box><size>10 3 .12</size></box>",(0,0,-.06),".42 .45 .42",g["tire_friction_mu"])
    assemble(scene,plan)
    return ET.tostring(root,encoding="utf-8")
