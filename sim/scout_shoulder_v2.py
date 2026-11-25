"""Split the two industrial shoulder booms at physical rotary actuators above the deck."""
import copy
import math
import xml.etree.ElementTree as ET
from sim import scout_industrial_pickup as base

MODEL="scout-industrial-shoulder-v2"
FRACTION=.47
RISER=tuple(v*FRACTION for v in base.UPPER)
DECK_Z=.350
HUB_RADIUS=.027
PAYLOADS=(1.,2.,3.,5.)
JOINT_EFFORT=dict(base.JOINT_EFFORT,deck_pivot=22.)

def beam(link, vector, mass, hub_at, hub_mass):
    dx,dz=vector
    length=math.hypot(dx,dz)
    width,thick=.0425,.070
    beta=-math.atan2(dz,dx)
    for part in [link.find("visual"),link.find("collision")]:
        part.find("pose").text=base.numbers((dx/2,0,dz/2,0,beta,0))
        part.find("geometry/box/size").text=base.numbers((length,width,thick))
    # One solid axle sleeve on the upper member and paired cheek bearings on
    # the riser. Both members have their respective rigid mass and contact shapes.
    ys=(0.,) if hub_at==(0.,0.) else (-.032,.032)
    width_hub=.052 if len(ys)==1 else .012
    sizes=(length,width,thick)
    tensor=[mass*(sizes[(i+1)%3]**2+sizes[(i+2)%3]**2)/12 for i in range(3)]
    c,s=math.cos(beta),math.sin(beta)
    ixx,iyy,izz=tensor
    components=[(mass,(dx/2,0,dz/2),(ixx*c*c+izz*s*s,iyy,ixx*s*s+izz*c*c,0.,(izz-ixx)*s*c,0.))]
    for index,y in enumerate(ys):
        center=(hub_at[0],y,hub_at[1])
        for tag in ("collision","visual"):
            obj=ET.SubElement(link,tag,name=f"bearing_{index}")
            ET.SubElement(obj,"pose").text=base.numbers((*center,math.pi/2,0,0))
            cylinder=ET.SubElement(ET.SubElement(obj,"geometry"),"cylinder")
            ET.SubElement(cylinder,"radius").text=str(HUB_RADIUS)
            ET.SubElement(cylinder,"length").text=str(width_hub)
            if tag=="visual":
                ET.SubElement(ET.SubElement(obj,"material"),"diffuse").text=".20 .23 .26 1"
        m=hub_mass/len(ys)
        side=m*(3*HUB_RADIUS**2+width_hub**2)/12
        components.append((m,center,(side,m*HUB_RADIUS**2/2,side,0.,0.,0.)))
    total=sum(m for m,_,_ in components)
    center=tuple(sum(m*p[i] for m,p,_ in components)/total for i in range(3))
    acc=[0.]*6
    for m,p,I in components:
        x,y,z=[a-b for a,b in zip(p,center,strict=True)]
        correction=(y*y+z*z,x*x+z*z,x*x+y*y,-x*y,-x*z,-y*z)
        for axis in range(6):acc[axis]+=I[axis]+m*correction[axis]
    base.inertia(link,total,center,acc)

def make_world(step,mass=1.):
    if mass not in PAYLOADS:raise ValueError("Unregistered payload mass")
    root=ET.fromstring(base.make_world(step))
    world=root.find("world")
    world.set("name","industrial_shoulder_v2")
    robot=world.find("model[@name='balance_scout']")
    for side in ("l","r"):
        upper=robot.find(f"link[@name='upper_{side}']")
        origin=base.values(upper.findtext("pose"))
        riser=copy.deepcopy(upper)
        riser.set("name","riser_"+side)
        robot.insert(list(robot).index(upper),riser)
        upper.find("pose").text=base.numbers((origin[0]+RISER[0],origin[1],origin[2]+RISER[1],0,0,0))
        beam(riser,RISER,.810*FRACTION,RISER,.18)
        beam(upper,tuple(v*(1-FRACTION) for v in base.UPPER),.810*(1-FRACTION),(0.,0.),.22)
        shoulder=robot.find(f"joint[@name='shoulder_{side}']")
        hinge=copy.deepcopy(shoulder)
        shoulder.find("child").text="riser_"+side
        hinge.set("name","deck_pivot_"+side)
        hinge.find("parent").text="riser_"+side
        for endpoint,x in (("lower",-.40),("upper",.40),("effort",JOINT_EFFORT["deck_pivot"])):
            hinge.find("axis/limit/"+endpoint).text=str(x)
        hinge.find("axis/dynamics/damping").text=".32"
        robot.append(hinge)
    specimen=world.find("model[@name='specimen']/link")
    base.inertia(specimen,*base.box_group([("uniformly ballasted part",mass,(0.,0.,0.),base.CASE_SIZE)]))
    return ET.tostring(root,encoding="utf-8",xml_declaration=True)
