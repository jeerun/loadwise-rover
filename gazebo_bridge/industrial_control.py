"""SI wheel feedback and finite arm effort for the two-wheel industrial Scout."""
from dataclasses import dataclass
from itertools import combinations
import math
import xml.etree.ElementTree as ET

from runtime.check_scout_qnx import CONFIG_FIELDS, registered_config


def vector(element,key,default="0 0 0 0 0 0"):
    return tuple(float(v) for v in element.findtext(key,default).split())


@dataclass
class Plant:
    config: list
    wheel_radius: float
    shell_shape: tuple
    specimen_size: tuple
    support_top: float
    upper: tuple
    lower: tuple
    offsets: dict
    masses: dict
    limits: dict
    pickup: float
    mechanics: dict


def derive_plant(world_bytes):
    """Assemble the neutral, unloaded planar inertia about the axle from the instantiated SDF."""
    world=ET.fromstring(world_bytes).find("world")
    robot=world.find("model[@name='balance_scout']")
    links={link.get("name"):link for link in robot.findall("link")}
    poses={n:vector(l,"pose") for n,l in links.items()}
    masses={n:float(l.findtext("inertial/mass")) for n,l in links.items()}
    offsets={n:vector(l,"inertial/pose") for n,l in links.items()}
    # All link frames are authored upright. Rotations of the inertial frame about
    # its local y leave Iyy invariant. Other inertial rotations require a rotation
    # of the tensor before using this planar expression.
    for n in links:
        if any(abs(a)>1e-9 for a in poses[n][3:]) or any(abs(offsets[n][i])>1e-9 for i in (3,5)):
            raise ValueError("Unsupported neutral link/inertia rotation: "+n)
    limits={j.get("name"):float(j.findtext("axis/limit/effort")) for j in robot.findall("joint")}
    tire=links["left"].find("collision[@name='tire']/geometry/cylinder")
    radius=float(tire.findtext("radius"))
    wheel_names=("left","right")
    inertia={n:float(l.findtext("inertial/inertia/iyy")) for n,l in links.items()}
    translating=sum(masses.values())+sum(inertia[n]/radius**2 for n in wheel_names)
    armature=[n for n in links if n not in wheel_names]
    height_moment=sum(masses[n]*(poses[n][2]+offsets[n][2]) for n in armature)
    pitch_inertia=sum(inertia[n]+masses[n]*sum((poses[n][axis]+offsets[n][axis])**2 for axis in (0,2)) for n in armature)
    gravity=abs(vector(world,"gravity","0 0 -9.81")[2])
    det=translating*pitch_inertia-height_moment**2
    a=-height_moment**2*gravity/det
    b=(pitch_inertia/radius+height_moment)/det
    c=translating*height_moment*gravity/det
    d=(-height_moment/radius-translating)/det
    if min(det, c, gravity, radius)<=0:
        raise ValueError("Invalid two-wheel linearization")
    poles=[1.3,1.65,6.5,8.5]
    s3,s2,s1,s0=[sum(math.prod(v) for v in combinations(poles,n)) for n in range(1,5)]
    kx=s0/(a*d-b*c)
    kv=s1/(a*d-b*c)
    config=registered_config()
    config[:5]=[kx,kv,(s2+c-b*kx)/d,(s3-b*kv)/d,min(limits[n+"_drive"] for n in wheel_names)]
    config[CONFIG_FIELDS.index("disturbance_start_s")]=1000.
    upper,lower,wrist=(poses[k+"_l"] for k in ("upper","lower","wrist"))
    length=lambda start,end: (end[0]-start[0],end[2]-start[2])
    cargo=world.find("model[@name='specimen']/link")
    size=vector(cargo,"collision/geometry/box/size")
    masses["specimen"]=float(cargo.findtext("inertial/mass"))
    table=world.find("model[@name='source_table']/link")
    support=table.find("collision[@name='support']")
    top=vector(table,"pose")[2]+vector(support,"pose")[2]+vector(support,"geometry/box/size")[2]/2
    shell=links["body"].find("collision[@name='shell']")
    mechanics=dict(unloaded_mass_kg=sum(masses[n] for n in links),effective_translating_mass_kg=translating,
                   upright_first_mass_moment_kg_m=height_moment,neutral_pitch_inertia_kg_m2=pitch_inertia,
                   tire_radius_m=radius,gravity_mps2=gravity,closed_loop_poles_per_s=[-p for p in poles],
                   wheel_gains=config[:4],per_wheel_effort_limit_nm=config[4],specimen_mass_kg=masses["specimen"])
    return Plant(config,radius,(vector(shell,"pose")[:3],vector(shell,"geometry/box/size")),size,top,
                 length(upper,lower),length(lower,wrist),offsets,masses,limits,.0935,mechanics)


def wheel_command(config,x,vx,pitch,omega,xref=0.,vref=0.):
    torque=-sum(k*s for k,s in zip(config[:4],(x-xref,vx-vref,pitch,omega),strict=True))/2
    return min(config[4],max(-config[4],torque))


def arm_forces(plant,joint_state,pitch,lift,grip):
    """Return joint torques in N·m and lateral pad effort in N, after clamping to the SDF rating."""
    result={}
    for side in ("l","r"):
        state=lambda k:joint_state[k+"_"+side]
        a=pitch+state("shoulder")[0]
        b=a+state("elbow")[0]
        w=b+state("wrist_pitch")[0]
        horizontal=lambda point,angle:point[0]*math.cos(angle)+point[-1]*math.sin(angle)
        lu=horizontal(plant.upper,a)
        ll=horizontal(plant.lower,b)
        mass=lambda k:plant.masses[k+"_"+side]
        com=lambda k,angle:horizontal((plant.offsets[k+"_"+side][0],plant.offsets[k+"_"+side][2]),angle)
        supported=plant.masses["specimen"]*.5*lift
        m_tip=mass("wrist")+mass("pad")+supported
        wrist=mass("wrist")*com("wrist",w)+mass("pad")*com("pad",w)
        elbow=mass("lower")*com("lower",b)+m_tip*ll+wrist
        shoulder=mass("upper")*com("upper",a)+(mass("lower")+m_tip)*lu+elbow
        g=plant.mechanics["gravity_mps2"]
        laws=(("shoulder",.08*lift,70.,4.8,-g*shoulder),("elbow",-.49*lift,50.,2.9,-g*elbow),
              ("wrist_pitch",.41*lift,15.,.42,-g*wrist),("close",plant.pickup*grip,3200.,18.,0.))
        for key,target,kp,kd,gravity in laws:
            q,rate=state(key)
            name=key+"_"+side
            limit=plant.limits[name]
            result[name]=min(limit,max(-limit,kp*(target-q)-kd*rate+gravity))
    return result
