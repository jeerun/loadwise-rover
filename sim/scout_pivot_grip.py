"""The two-wheel pickup prototype with mirrored rotary shoulders, elbows and levelling wrists.

Coordinates are metres in the Scout frame (+x forward, +y left, +z up).
Each arm element uses its oriented solid box at its own centre of mass.
The fixture and loose 2 g specimen retain the measured baseline contact shapes.
"""
from copy import deepcopy
import hashlib
import math
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "results/scout-balanced/native/place/2g-2ms/motion/world.sdf"
BASE_SHA = "b1f7bf1871a78fece10f3f229ca0bd4efafb6ca773bdb5ba99d1111cca09d958"
MODEL = "scout-pivot-pickup-v1"
UPPER = (-.020, .077)
LOWER = (.105, -.012)
SHOULDER = (-.024, .041)
ELBOW = tuple(a+b for a,b in zip(SHOULDER, UPPER))
WRIST = tuple(a+b for a,b in zip(ELBOW, LOWER))
PICKUP_TOP = .120
HOLD_START = 4.0
HOLD_END = 5.5
MIN_CLEARANCE = .020
MAX_PITCH = 12.0


def numbers(values):
    return " ".join(format(v, ".12g") for v in values)


def text(node, name, value):
    child = ET.SubElement(node, name)
    child.text = str(value)
    return child


def box_link(robot, name, origin, vector, width, thickness, mass, diffuse):
    dx,dz = vector
    length = math.hypot(dx,dz)
    angle = -math.atan2(dz,dx)
    size = (length,width,thickness)
    centre = numbers([dx/2,0,dz/2,0,angle,0])
    link = ET.SubElement(robot,"link",name=name)
    text(link,"pose",numbers([*origin,0,0,0]))
    inertial = ET.SubElement(link,"inertial")
    text(inertial,"mass",mass)
    text(inertial,"pose",centre)
    inertia = ET.SubElement(inertial,"inertia")
    for key,i,j in (("ixx",1,2),("iyy",0,2),("izz",0,1)):
        text(inertia,key,mass*(size[i]**2+size[j]**2)/12)
    for key in ("ixy","ixz","iyz"):
        text(inertia,key,0)
    for kind in ("collision","visual"):
        element = ET.SubElement(link,kind,name="beam")
        text(element,"pose",centre)
        text(ET.SubElement(ET.SubElement(element,"geometry"),"box"),"size",numbers(size))
        if kind=="visual":
            text(ET.SubElement(element,"material"),"diffuse",diffuse)
    return link


def joint(robot, name, parent, child, axis, low, high, effort, damping, kind="revolute"):
    j = ET.SubElement(robot,"joint",name=name,type=kind)
    text(j,"parent",parent)
    text(j,"child",child)
    a = ET.SubElement(j,"axis")
    text(a,"xyz",axis)
    rng = ET.SubElement(a,"limit")
    for key,value in (("lower",low),("upper",high),("effort",effort)):
        text(rng,key,value)
    text(ET.SubElement(a,"dynamics"),"damping",damping)


def make_world(step):
    if step not in (.001,.0005,.002):
        raise ValueError("Supported fixed steps are 0.5, 1 and 2 ms")
    archived=BASE.read_bytes()
    if hashlib.sha256(archived).hexdigest()!=BASE_SHA:
        raise ValueError("Archived fixture identity differs")
    doc=ET.fromstring(archived)
    world=doc.find("world")
    world.find("physics/max_step_size").text=str(step)
    for model in list(world.findall("model")):
        if model.get("name") not in {"ground","balance_scout","specimen","source_table"}:
            world.remove(model)
    robot=world.find("model[@name='balance_scout']")
    robot.find("pose").text="0 0 0.02415 0 0 0"
    pads={s:deepcopy(robot.find(f"link[@name='pad_{s}']")) for s in ("l","r")}
    for node in list(robot):
        if node.tag=="joint" and node.get("name") not in {"left_drive","right_drive"}:
            robot.remove(node)
        if node.tag=="link" and node.get("name") not in {"body","left","right"}:
            robot.remove(node)
    for side,sign in (("l",1),("r",-1)):
        y=.047*sign
        for name,p,v,width,thick,mass in (("upper",SHOULDER,UPPER,.010,.014,.0045),
                                        ("lower",ELBOW,LOWER,.009,.013,.0034),
                                        ("wrist",WRIST,(.012,0),.012,.012,.0012)):
            box_link(robot,f"{name}_{side}",(p[0],y,p[1]),v,width,thick,mass,".76 .78 .76 1")
        pad=pads[side]
        pad.find("pose").text=numbers([WRIST[0],.035*sign,WRIST[1],0,0,0])
        # These jaws grip by friction. The old pickup had a projecting ledge
        # under each face which can catch an extended transfer tongue.
        for kind in ("visual","collision"):
            pad.remove(pad.find(f"{kind}[@name='ledge']"))
        for sensor in list(pad.findall("sensor")):
            if sensor.findtext("contact/collision")=="ledge":
                pad.remove(sensor)
        # The pad has a thin rubber facing and a backing rib. Estimate their
        # masses explicitly and assemble both boxes in the pad link frame.
        masses={"face":.00058,"cross":.00022}
        blocks=[]
        for shape in pad.findall("collision"):
            blocks.append((masses[shape.get("name")],
                           list(map(float,shape.findtext("pose").split()))[:3],
                           list(map(float,shape.findtext("geometry/box/size").split()))))
        total=sum(m for m,_,_ in blocks)
        com=[sum(m*p[i] for m,p,_ in blocks)/total for i in range(3)]
        tensor=[[0.]*3 for _ in range(3)]
        for m,p,d in blocks:
            off=[p[i]-com[i] for i in range(3)]
            for i in range(3):
                tensor[i][i]+=m*sum(d[k]**2/12+off[k]**2 for k in range(3) if k!=i)
                for j in range(i):
                    tensor[j][i]-=m*off[j]*off[i]
        inertial=pad.find("inertial")
        inertial.find("mass").text=str(total)
        inertial.find("pose").text=numbers([*com,0,0,0])
        for key,i,j in (("ixx",0,0),("iyy",1,1),("izz",2,2),("ixy",0,1),("ixz",0,2),("iyz",1,2)):
            inertial.find("inertia/"+key).text=str(tensor[i][j])
        robot.append(pad)
        joint(robot,"shoulder_"+side,"body","upper_"+side,"0 1 0",-.55,.60,.024,.00026)
        joint(robot,"elbow_"+side,"upper_"+side,"lower_"+side,"0 1 0",-.82,.50,.018,.00020)
        joint(robot,"wrist_pitch_"+side,"lower_"+side,"wrist_"+side,"0 1 0",-.70,.82,.009,.000055)
        joint(robot,"close_"+side,"wrist_"+side,"pad_"+side,numbers((0,-sign,0)),0,.024,.24,.11,"prismatic")
    for name in ("specimen","source_table"):
        p=world.find(f"model[@name='{name}']/link/pose")
        values=list(map(float,p.text.split()))
        values[0]=WRIST[0]
        p.text=numbers(values)
    # The wheels translate while balancing. A longitudinal, narrow transfer
    # tongue supports the parcel throughout that travel while leaving both
    # lateral jaw slots open. Only the static nose is extended.
    table = world.find("model[@name='source_table']/link")
    for kind in ("visual","collision"):
        table.find(f"{kind}[@name='support']/geometry/box/size").text = ".094 .011 .005"
    return ET.tostring(doc,encoding="utf-8",xml_declaration=True)
