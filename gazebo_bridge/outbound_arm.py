"""Simulate a fixed SCARA picking, carrying, releasing and returning a loose billet."""
import argparse
import csv
import hashlib
import math
import os
from pathlib import Path
import secrets
import subprocess
from contextlib import nullcontext

from gazebo_bridge.mixed_floor import compressed, write
from scripts.provenance import source_sha256
from sim import outbound_arm as rig

ROOT=rig.ROOT
PERIOD=.01
DURATION=24.
STEPS=(("align",2.8),("lower",1.),("close",.8),("raise",1.1),("pick_gate",None),
       ("transfer",2.8),("seat",1.2),("release_gate",None),("open",.8),("retract",1.0))
SOURCES=("sim/outbound_arm.py","gazebo_bridge/outbound_arm.py","gazebo_bridge/crossing_contacts.py",
         "runtime/outbound_arm_qnx.py","runtime/outbound_arm_qnx.cpp")
SPEC=dict(schema="loadwise-outbound-arm-plan/1",bench_xy_m=[39.60,4.95],base_xyz_m=rig.BASE,
          nest_xy_m=rig.NESTS,seat_z_m=rig.TOP,part_size_m=rig.PART_SIZE,part_mass_kg=rig.PART_MASS,
          stages=[s for s,_ in STEPS],requested_sequence=["A","B","A"],control_period_s=PERIOD,
          transfer_min_clearance_m=.075,release_xy_tolerance_m=.020,contact_max_age_s=.045,
          supported_window_s=.16,required_bilateral_fraction=.90,terminal_error_m=.020,
          joints=rig.JOINTS,effort_limits_N_or_Nm=rig.LIMITS)


def blend(value):
    u=max(0.,min(1.,value))
    return u**3*(10-15*u+6*u*u)


def part_clearance(pose):
    *_,qx,qy,qz,qw=pose
    zx,zy,zz=2*(qx*qz-qw*qy),2*(qy*qz+qw*qx),1-2*(qx*qx+qy*qy)
    return pose[2]-sum(abs(v)*d/2 for v,d in zip((zx,zy,zz),rig.PART_SIZE))-rig.TOP


class Cycle:
    def __init__(self):
        self.leg=0
        self.stage=0
        self.start=0.

    @property
    def pair(self):
        return ("B","A") if self.leg else ("A","B")

    @property
    def name(self):
        return "done" if self.leg>=2 else STEPS[self.stage][0]

    def advance(self,t,travel,release):
        if self.leg>=2:return
        name,duration=STEPS[self.stage]
        allowed=(travel if name=="pick_gate" else release) if duration is None else t-self.start>=duration-1e-8
        if allowed:
            self.start=t
            self.stage+=1
            if self.stage==len(STEPS):
                self.stage=1
                self.leg+=1

    def targets(self,t):
        src,dst=self.pair
        stage=self.name
        a,b=rig.angles(src),rig.angles(dst)
        fraction=blend((t-self.start)/(STEPS[self.stage][1] or 1.))
        if stage=="done":angles=rig.angles("A")
        elif stage=="align":angles=tuple(v*fraction for v in a)
        elif stage=="transfer":angles=tuple(u+(v-u)*fraction for u,v in zip(a,b))
        elif stage in {"seat","release_gate","open","retract"}:angles=b
        else:angles=a
        up,down=.008,.1274
        slide={"lower":up+(down-up)*fraction,"close":down,"raise":down+(up-down)*fraction,
               "seat":up+(down-up)*fraction,"release_gate":down,"open":down,"retract":down+(up-down)*fraction}.get(stage,up)
        if stage=="close":grip=.032*fraction
        elif stage=="open":grip=.032*(1-fraction)
        else:grip=.032 if stage in {"raise","pick_gate","transfer","seat","release_gate"} else 0.
        return (*angles,slide,-sum(angles),grip,grip)


def run(out,step=.001,open_fault=False,owner_config=None):
    from gazebo_bridge.crossing_contacts import ContactRecorder,decode
    from gazebo_bridge.forklift_trial import gz,pose_vector
    from gazebo_bridge.leveling_trial import joint_handle
    from runtime.outbound_arm_qnx import ArmPermit,reference
    world=rig.make_world(step)
    rid="bench-arm-"+secrets.token_hex(8)
    out.mkdir(parents=True,exist_ok=False)
    (out/"world.sdf").write_bytes(world)
    write(out/"plan.json",dict(SPEC,step_s=step,open_fault=open_fault,hall="results/endurance-v2/outbound-dispatch/outfeed/world.sdf",
         hall_sha256=hashlib.sha256(rig.HALL.read_bytes()).hexdigest()))
    os.environ["GZ_PARTITION"]=rid
    fixture=gz.TestFixture(str((out/"world.sdf").resolve()))
    sensor=ContactRecorder()
    if owner_config:
        context=ArmPermit(out=out,owner_config=owner_config,geometry_sha256=hashlib.sha256(world).hexdigest(),run_id=rid)
    else:context=nullcontext()
    kin=Cycle(); links={}; joints={}; frames=[]; rows=[]; errors=[]
    stamp={s:-1. for s in ("left","right","A","B")}; received=0; effort=[0.]*6
    stride=round(PERIOD/step)
    kp=(230.,150.,4200.,12.,1800.,1800.)
    kd=(22.,11.,67.,.11,12.,12.)
    contact_parts={"finger_l":"left","finger_r":"right","nest_a":"A","nest_b":"B"}
    with context as permits:
        def update(info,ecm):
            nonlocal received,effort
            if errors:return
            try:
                n=int(info.iterations)-1
                if not links:
                    w=gz.World(gz.world_entity(ecm));m=gz.Model(w.model_by_name(ecm,"arm"))
                    links["arm"]=[gz.Link(m.link_by_name(ecm,k)) for k in rig.LINKS]
                    part=gz.Model(w.model_by_name(ecm,"part"))
                    links["part"]=[gz.Link(part.link_by_name(ecm,"body"))]
                    joints.update((k,joint_handle(m,k,ecm)) for k in rig.JOINTS)
                if n<=0 or not joints["shoulder"].velocity(ecm):return
                t=n*step
                q=[j.position(ecm)[0] for j in joints.values()]
                dq=[j.velocity(ecm)[0] for j in joints.values()]
                if n%stride==0:
                    seq=n//stride
                    with sensor.lock:
                        packets=sensor.packets[received:];received=len(sensor.packets)
                    for packet in packets:
                        for hit in decode(packet):
                            if not hit["points"]:continue
                            pair=[hit["collision1"]["name"],hit["collision2"]["name"]]
                            if not any("part::" in name for name in pair):continue
                            for pattern,key in contact_parts.items():
                                if any(pattern+"::" in name for name in pair):
                                    stamp[key]=max(stamp[key],hit["sim_s"])
                    touching={k:0<=t-last<=SPEC["contact_max_age_s"] for k,last in stamp.items()}
                    poses={key:[pose_vector(link,ecm) for link in members] for key,members in links.items()}
                    p=poses["part"][0];clear=part_clearance(p)
                    src,dst=kin.pair
                    at_dest=math.dist(p[:2],rig.NESTS[dst])<=SPEC["release_xy_tolerance_m"]
                    stage=kin.name
                    req={"pick_gate":"MOVE","release_gate":"OPEN"}.get(stage,"IDLE")
                    both=touching["left"] and touching["right"]
                    if permits:
                        decision=permits.decide(seq,t,req,src,dst,both,clear,at_dest,touching[dst],True)
                    else:
                        decision=reference(req,both,clear,at_dest,touching[dst],True)
                    travel=decision["travel_permit"];release=decision["release_permit"];reason=decision["reason"]
                    row=dict(tick=seq,time_s=round(t,6),leg=min(kin.leg+1,2),stage=stage,origin=src,destination=dst,request=req,
                             left_contact=int(touching["left"]),right_contact=int(touching["right"]),a_support=int(touching["A"]),b_support=int(touching["B"]),
                             a_stamp_s=stamp["A"],b_stamp_s=stamp["B"],left_stamp_s=stamp["left"],right_stamp_s=stamp["right"],
                             work_x_m=p[0],work_y_m=p[1],work_z_m=p[2],clearance_m=clear,at_destination=int(at_dest),
                             travel_permit=int(travel),release_permit=int(release),reason=reason,
                             requested_grip_m=kin.targets(t)[4],applied_grip_target_m=0. if open_fault else kin.targets(t)[4])
                    row.update(zip(rig.JOINTS,q))
                    row.update(zip((k+"_effort" for k in rig.JOINTS),effort))
                    rows.append(row)
                    if seq%2==0:frames.append(dict(tick=seq,time_s=round(t,6),poses=poses))
                    kin.advance(t,travel,release)
                targets=kin.targets(t)
                if open_fault:targets=(*targets[:4],0.,0.)
                effort=[max(-limit,min(limit,k*(r-x)-d*v-(.82*9.80665 if i==2 else 0.)))
                        for i,(k,d,r,x,v,limit) in enumerate(zip(kp,kd,targets,q,dq,rig.LIMITS))]
                for axis,f in zip(joints.values(),effort):axis.set_force(ecm,[f])
            except Exception as exc:errors.append(exc)
        fixture.on_pre_update(update);fixture.finalize()
        complete=fixture.server().run(True,round(DURATION/step)+1,False)
    sensor.finish(out)
    (out/"contacts.json").unlink()
    if errors:raise errors[0]
    if not complete or len(rows)!=round(DURATION/PERIOD):raise RuntimeError("Incomplete physical control stream")
    compressed(out/"poses.json.gz",dict(schema="loadwise-outbound-arm-poses/1",run_id=rid,link_order={"arm":rig.LINKS,"part":["body"]},frames=frames))
    with (out/"trace.csv").open("w",encoding="utf8",newline="") as f:
        table=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator="\n");table.writeheader();table.writerows(rows)
    files=("plan.json","world.sdf","trace.csv","poses.json.gz","contact-packets.json.gz")
    trial=dict(schema="loadwise-outbound-arm/1",run_id=rid,mode="native-lockstep" if owner_config else "host-reference",
               simulator="Gazebo Harmonic / DART",phase_owner="QNX" if owner_config else "host",servo_owner="host finite joint efforts",
               source_revision=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip(),
               dirty=bool(subprocess.check_output(["git","status","--porcelain"],cwd=ROOT)),physics_step_s=step,
               open_fault=open_fault,control_samples=len(rows),pose_frames=len(frames),
               sources_sha256_lf={k:source_sha256(ROOT/k) for k in SOURCES},
               files={name:hashlib.sha256((out/name).read_bytes()).hexdigest() for name in files})
    write(out/"trial.json",trial)
    from gazebo_bridge.mixed_floor_check import source_evidence
    source_evidence(out,trial,True)
    return trial


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",required=True,type=Path)
    parser.add_argument("--open-clamp",action="store_true")
    parser.add_argument("--step",type=float,choices=(.001,.0005),default=.001)
    parser.add_argument("--owner-config",type=Path)
    args=parser.parse_args()
    print(run(args.out,args.step,args.open_clamp,args.owner_config)["run_id"])
