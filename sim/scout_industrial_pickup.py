"""Industrial two-wheel friction pickup, SI units, +X forward, +Y left, +Z up.

The preserved rotary trial supplies the joint tree and named contact probes.
Dimensions, cylindrical tyres, internal chassis mass distribution, whole-link
inertias, powered joints and the 1 kg free case are defined here for this
larger machine. No wheel, base or case is fixed to the floor or the fixture.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
PARENT = ROOT / "results/scout-pivot-grip/native/motion/world.sdf"
PARENT_SHA = "fa96914c198ae5401dcaeb0417500043cc1050947830f37616016e0ac2da6092"
MODEL = "scout-industrial-pickup-v1"
SCALE = (5., 4.25, 5.)
WHEEL_RADIUS = .120
WHEEL_WIDTH = .090
WHEEL_TRACK = .680
WHEEL_MASS = 4.50
CASE_MASS = 1.
CASE_SIZE = (.135, .1275, .100)
PICKUP_TOP = .600
UPPER = (-.100, .385)
LOWER = (.525, -.060)
SHOULDER = (-.120, .205)
ARM_MASSES = {"upper": .810, "lower": .612, "wrist": .216, "pad": .144}
JOINT_EFFORT = {"drive": 24., "shoulder": 28., "elbow": 22., "wrist_pitch": 8., "close": 72.}
JOINT_DAMPING = {"shoulder": .38, "elbow": .30, "wrist_pitch": .080, "close": 4.}
PAD_TRAVEL = .102
MAX_PITCH = 12.
HOLD_START, HOLD_END = 8., 11.
MIN_CLEARANCE = .100
# Each group is an equivalent rigid volume of the stated mass. The modules
# lie inside the enclosure and together represent its battery, drives and
# structure. Their inertias are summed about the actual combined centroid.
CHASSIS = (
    ("frame and enclosure", 17.6, (0., 0., .190), (.365,.525,.294)),
    ("battery and counterweight", 24., (0., 0., .095), (.280,.460,.146)),
    ("drives and shoulder deck", 16., (0., 0., .275), (.320,.490,.098)),
)


def numbers(xs):
    return " ".join(format(float(x), ".12g") for x in xs)


def values(text):
    return tuple(map(float, text.split()))


def set_mu(collision, coefficient):
    ode = collision.find("surface/friction/ode")
    if ode is None:
        surface = ET.SubElement(collision,"surface") if collision.find("surface") is None else collision.find("surface")
        friction = ET.SubElement(surface,"friction") if surface.find("friction") is None else surface.find("friction")
        ode = ET.SubElement(friction,"ode")
    for tag in ("mu","mu2"):
        item = ode.find(tag)
        if item is None:
            item=ET.SubElement(ode,tag)
        item.text = numbers([coefficient])


def box_group(blocks):
    """The tensor of axis-aligned boxes in their common coordinate frame."""
    mass = sum(m for _,m,_,_ in blocks)
    com = [sum(m*p[i] for _,m,p,_ in blocks)/mass for i in range(3)]
    tensor = [[0.]*3 for _ in range(3)]
    for _,m,p,d in blocks:
        delta = [p[i]-com[i] for i in range(3)]
        for i in range(3):
            tensor[i][i] += m*sum(d[k]**2/12.+delta[k]**2 for k in range(3) if k!=i)
            for j in range(i):
                tensor[j][i] -= m*delta[j]*delta[i]
    return mass, com, (tensor[0][0],tensor[1][1],tensor[2][2],tensor[0][1],tensor[0][2],tensor[1][2])


def inertia(link, mass, center, tensor, attitude=(0.,0.,0.)):
    body = link.find("inertial")
    body.find("mass").text = numbers([mass])
    body.find("pose").text = numbers([*center,*attitude])
    for name,val in zip(("ixx","iyy","izz","ixy","ixz","iyz"), tensor, strict=True):
        body.find("inertia/"+name).text=numbers([val])


def specification():
    mass,center,tensor=box_group(CHASSIS)
    return dict(model=MODEL,units="m, kg, s, N, Nm",geometry_scale_xyz=SCALE,
                payload_mass_kg=CASE_MASS,payload_size_m=CASE_SIZE,
                body_mass_kg=mass,body_com_axle_frame_m=center,body_inertia_kg_m2=tensor,
                body_components=[dict(name=n,mass_kg=m,com_m=p,dimensions_m=d) for n,m,p,d in CHASSIS],
                base_dimensions_m=(.380,.544,.330),wheel_radius_m=WHEEL_RADIUS,
                wheel_width_m=WHEEL_WIDTH,wheel_track_m=WHEEL_TRACK,wheel_mass_kg=WHEEL_MASS,
                drive_axial_inertia_kg_m2=WHEEL_MASS*WHEEL_RADIUS**2/2,
                body_and_limbs_mass_kg=mass+2*WHEEL_MASS+2*sum(ARM_MASSES.values()),
                arm_masses_kg=ARM_MASSES,pad_travel_m=PAD_TRAVEL,
                joint_effort_limits=JOINT_EFFORT,passive_damping=JOINT_DAMPING,
                source_surface_height_m=PICKUP_TOP,contact_friction=dict(tyre=.85,part=.90,jaw=.90,source=.80),
                gripper="opposed sliding side pads",payload_attachment="free",
                fixture="static cantilever. The box starts and returns to the same surface.")


def make_world(step):
    if step not in (.0005,.001,.002):
        raise ValueError("Supported fixed timesteps are 0.5, 1 and 2 milliseconds")
    data=PARENT.read_bytes()
    if hashlib.sha256(data).hexdigest()!=PARENT_SHA:
        raise ValueError("The reference joint/contact layout has changed")
    root=ET.fromstring(data)
    world=root.find("world")
    world.set("name","industrial_pickup")
    world.find("physics/max_step_size").text=numbers([step])
    for model in world.findall("model"):
        if model.get("name")=="ground":
            set_mu(model.find("link/collision"),.85)
            continue
        for pose in model.iter("pose"):
            xyzr=values(pose.text)
            pose.text=numbers([*(xyzr[i]*SCALE[i] for i in range(3)),*xyzr[3:]])
        # Every oriented boom lies in XZ where the design ratios coincide.
        for size in model.iterfind(".//box/size"):
            size.text=numbers(a*b for a,b in zip(values(size.text),SCALE,strict=True))
    robot=world.find("model[@name='balance_scout']")
    for link in robot.findall("link"):
        name=link.get("name")
        if name=="body":
            inertia(link,*box_group(CHASSIS))
        elif name in ("left","right"):
            sign=1 if name=="left" else -1
            link.find("pose").text=numbers((0.,sign*WHEEL_TRACK/2.,0.,0.,0.,0.))
            for kind in ("visual","collision"):
                tire=link.find(kind+"[@name='tire']")
                geo=tire.find("geometry");geo.remove(geo.find("sphere"))
                cylinder=ET.SubElement(geo,"cylinder")
                ET.SubElement(cylinder,"radius").text=numbers([WHEEL_RADIUS])
                ET.SubElement(cylinder,"length").text=numbers([WHEEL_WIDTH])
                tire.find("pose").text=numbers((0.,0.,0.,math.pi/2.,0.,0.))
                if kind=="collision":set_mu(tire,.85)
            side_moment=WHEEL_MASS*(3*WHEEL_RADIUS**2+WHEEL_WIDTH**2)/12.
            inertia(link,WHEEL_MASS,(0,0,0),(side_moment,WHEEL_MASS*WHEEL_RADIUS**2/2,side_moment,0,0,0))
        elif name.startswith("pad_"):
            blocks=[]
            for c in link.findall("collision"):
                key=c.get("name")
                if key=="face":set_mu(c,.90)
                mass={"face":.1044,"cross":.0396}[key]
                blocks.append((key,mass,values(c.findtext("pose"))[:3],values(c.findtext("geometry/box/size"))))
            inertia(link,*box_group(blocks))
        else:
            pose=values(link.findtext("collision/pose"))
            mass=ARM_MASSES[name.rsplit("_",1)[0]]
            block=(name,mass,(0.,0.,0.),values(link.findtext("collision/geometry/box/size")))
            inertia(link,mass,pose[:3],box_group([block])[2],pose[3:])
    for j in robot.findall("joint"):
        name=j.get("name")
        kind="drive" if name.endswith("_drive") else name.rsplit("_",1)[0]
        j.find("axis/limit/effort").text=numbers([JOINT_EFFORT[kind]])
        if kind!="drive":j.find("axis/dynamics/damping").text=numbers([JOINT_DAMPING[kind]])
        if kind=="close":j.find("axis/limit/upper").text=numbers([PAD_TRAVEL])
    part=world.find("model[@name='specimen']/link")
    set_mu(part.find("collision"),.90)
    actual=values(part.findtext("collision/geometry/box/size"))
    if any(abs(a-b)>1e-9 for a,b in zip(actual,CASE_SIZE,strict=True)):
        raise ValueError("Payload geometry differs from the canonical size")
    inertia(part,*box_group([("packed part",CASE_MASS,(0.,0.,0.),CASE_SIZE)]))
    return ET.tostring(root,encoding="utf-8",xml_declaration=True)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out",required=True,type=Path)
    cli.add_argument("--step",type=float,default=.001)
    args=cli.parse_args()
    from sim.scout_floor_scene import scene_from_world
    args.out.mkdir(parents=True,exist_ok=True)
    world=make_world(args.step)
    (args.out/"world.sdf").write_bytes(world)
    geometry=scene_from_world(world)
    geometry["scenarios"]=["industrial-pickup"]
    geometry.pop("trajectory",None)
    for name,doc in (("geometry",geometry),("specification",specification())):
        (args.out/(name+".json")).write_text(json.dumps(doc,indent=2,allow_nan=False)+"\n",encoding="utf8",newline="\n")
