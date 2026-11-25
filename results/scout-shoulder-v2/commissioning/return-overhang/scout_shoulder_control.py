"""Bounded joint torques for four pitch axes per side and two side clamps."""
import math
from sim.scout_shoulder_v2 import FRACTION,RISER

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
