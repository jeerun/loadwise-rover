"""Bounded joint torques for four pitch axes per side and two side clamps."""
import math
from itertools import combinations
from gazebo_bridge.industrial_control import derive_plant as measure_plant
from sim.scout_shoulder_v2 import FRACTION,RISER

def derive_plant(world):
    """Locate the wheel-loop poles for the shorter station registration error.

    A load forward of the axle shifts static pitch. The original 1.3/1.65
    slow station poles let the free case center travel past the return table.
    Keep its fast attitude poles and actual motor ceiling. Use the measured
    neutral armature inertia for all masses and both physical timesteps.
    """
    plant=measure_plant(world)
    m=plant.mechanics
    translating=m["effective_translating_mass_kg"]
    first=m["upright_first_mass_moment_kg_m"]
    inertia=m["neutral_pitch_inertia_kg_m2"]
    gravity=m["gravity_mps2"]
    radius=m["tire_radius_m"]
    det=translating*inertia-first*first
    a=-first*first*gravity/det
    b=(inertia/radius+first)/det
    c=translating*first*gravity/det
    d=(-first/radius-translating)/det
    poles=(2.4,2.8,6.5,8.5)
    s3,s2,s1,s0=[sum(math.prod(v) for v in combinations(poles,n)) for n in range(1,5)]
    kx=s0/(a*d-b*c)
    kv=s1/(a*d-b*c)
    plant.config[:4]=[kx,kv,(s2+c-b*kx)/d,(s3-b*kv)/d]
    m.update(wheel_gains=plant.config[:4],closed_loop_poles_per_s=[-p for p in poles])
    return plant

def arm_forces(plant,joint_state,pitch,lift,grip):
    output={}
    target_pivot=.24*lift
    equivalent=math.atan2((1-FRACTION)*math.sin(target_pivot),FRACTION+(1-FRACTION)*math.cos(target_pivot))
    target_shoulder=.08*lift-equivalent
    target_elbow=-.49*lift-(target_pivot-equivalent)
    for side in ("l","r"):
        state=lambda k:joint_state[k+"_"+side]
        a=pitch+state("shoulder")[0]
        b=a+state("deck_pivot")[0]
        c=b+state("elbow")[0]
        d=c+state("wrist_pitch")[0]
        horiz=lambda p,angle:p[0]*math.cos(angle)+p[-1]*math.sin(angle)
        mass=lambda k:plant.masses[k+"_"+side]
        com=lambda k,angle:horiz((plant.offsets[k+"_"+side][0],plant.offsets[k+"_"+side][2]),angle)
        distal=mass("wrist")+mass("pad")+plant.masses["specimen"]*.5*lift
        wrist=mass("wrist")*com("wrist",d)+mass("pad")*com("pad",d)
        elbow=mass("lower")*com("lower",c)+distal*horiz(plant.lower,c)+wrist
        distal+=mass("lower")
        pivot=mass("upper")*com("upper",b)+distal*horiz(plant.upper,b)+elbow
        shoulder=mass("riser")*com("riser",a)+(distal+mass("upper"))*horiz(RISER,a)+pivot
        g=plant.mechanics["gravity_mps2"]
        laws=(("shoulder",target_shoulder,70.,4.8,shoulder),("deck_pivot",target_pivot,75.,4.0,pivot),
              ("elbow",target_elbow,50.,2.9,elbow),("wrist_pitch",.41*lift,15.,.42,wrist),("close",plant.pickup*grip,3200.,18.,0.))
        for key,ref,kp,kd,moment in laws:
            q,v=state(key)
            name=key+"_"+side
            cap=plant.limits[name]
            output[name]=max(-cap,min(cap,kp*(ref-q)-kd*v-g*moment))
    return output

def hinge_heights(poses):
    # Axis-center heights in the vehicle frame, using the measured body attitude.
    px,py,pz,qx,qy,qz,qw=poses["body"]
    up=(2*(qx*qz+qw*qy),2*(qy*qz-qw*qx),1-2*(qx*qx+qy*qy))
    return {s:sum(z*(v-b) for z,v,b in zip(up,poses["upper_"+s][:3],(px,py,pz),strict=True)) for s in ("l","r")}
