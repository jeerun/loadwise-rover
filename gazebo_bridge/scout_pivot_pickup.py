"""Drive a free two-wheel Gazebo Scout with two physical rotary arms through one pickup."""
import argparse
import gzip
import hashlib
import json
import math
import secrets
from pathlib import Path

from gazebo_bridge.crossing_contacts import ContactRecorder
from gazebo_bridge.forklift_trial import gz, pose_vector
from gazebo_bridge.leveling_trial import joint_handle
from gazebo_bridge.scout_floor_live import bind_world_links
from gazebo_bridge.scout_balanced_trial import place_config
from gazebo_bridge.scout_place_trial import half_z
from scripts.provenance import source_sha256
from sim.scout_floor_scene import scene_from_world
from sim import scout_pivot_grip as rig


def bound(x,limit):
    return max(-limit,min(limit,x))


def smooth(t,start,end):
    x=max(0,min(1,(t-start)/(end-start)))
    return x*x*(3-2*x)


def actuate_arm(joints,ecm,side,t,pitch):
    def angle(name):
        return joints[name+"_"+side].position(ecm)[0]
    # Close on the side faces first. Then swing both elbow links up and
    # level their wrists. Return to the support before releasing the piece.
    lift=smooth(t,1.55,3.45)-smooth(t,5.7,7.45)
    grip=smooth(t,.45,1.45)-smooth(t,7.85,8.55)
    targets={"shoulder":.08*lift,"elbow":-.49*lift,"wrist_pitch":.41*lift,"close":.022*grip}
    u=angle("shoulder")+pitch
    fore=u+angle("elbow")
    wrist=fore+angle("wrist_pitch")
    def horizontal(v,a):
        return v[0]*math.cos(a)+v[1]*math.sin(a)
    a,b=horizontal(rig.UPPER,u),horizontal(rig.LOWER,fore)
    distal=.0012+.0008+.001*lift
    m1=.0045
    m2=.0034
    wrist_moment=.0012*.006*math.cos(wrist)
    lower_moment=b*(m2/2+distal)+wrist_moment
    gravity={"shoulder":-9.80665*(a*(m1/2+m2+distal)+lower_moment),"elbow":-9.80665*lower_moment,
             "wrist_pitch":-9.80665*wrist_moment,"close":0.}
    constants={"shoulder":(.095,.0018,.024),"elbow":(.065,.00105,.018),"wrist_pitch":(.022,.00027,.009),
               "close":(38.,.13,.24)}
    efforts={}
    for name,(kp,kd,limit) in constants.items():
        j=joints[name+"_"+side]
        efforts[name+"_"+side]=bound(kp*(targets[name]-angle(name))-kd*j.velocity(ecm)[0]+gravity[name],limit)
    return efforts


def run(out,step,session=None):
    out=Path(out)
    out.mkdir(parents=True,exist_ok=False)
    world=rig.make_world(step)
    path=out/"world.sdf";path.write_bytes(world)
    geometry=scene_from_world(world)
    geometry["scenarios"]=["pivot-pickup"];geometry.pop("trajectory",None)
    (out/"geometry.json").write_text(json.dumps(geometry,separators=(",",":")),encoding="utf8")
    source_id="pivot-"+secrets.token_hex(8)
    cfg=place_config()
    if session:
        session.configure("wheels",cfg)
    fixture=gz.TestFixture(str(path.resolve()))
    contacts=ContactRecorder()
    links={};joints={};held={};frames=[];tele=[];errors=[]
    def update(info,ecm):
        if errors:return
        try:
            n=int(info.iterations)-1;t=n*step
            if not links:
                links.update(bind_world_links(world,ecm))
                model=gz.Model(gz.World(gz.world_entity(ecm)).model_by_name(ecm,"balance_scout"))
                for k in ("body","left","right","specimen"):
                    links[k].enable_velocity_checks(ecm)
                for key in ["left_drive","right_drive"]+[k+"_"+s for s in ("l","r") for k in ("shoulder","elbow","wrist_pitch","close")]:
                    joints[key]=joint_handle(model,key,ecm)
            if not joints["left_drive"].velocity(ecm):return
            b=links["body"];pitch=b.world_pose(ecm).rot().pitch()
            if n%round(.01/step)==0:
                tick=round(t/.01)
                if tick<1:return
                poses={k:pose_vector(v,ecm) for k,v in links.items()}
                x=(poses["left"][0]+poses["right"][0])/2
                vx=sum(links[k].world_linear_velocity(ecm).x() for k in ("left","right"))/2
                omega=b.world_angular_velocity(ecm).y()
                shell=poses["body"][2]+.037*math.cos(pitch)-.038*abs(math.sin(pitch))-.033*abs(math.cos(pitch))
                wheel_gap=max(abs(poses[k][2]-.024) for k in ("left","right"))
                torque=bound(-sum(k*s for k,s in zip(cfg[:4],(x,vx,pitch,omega)))/2,cfg[4])
                if session:
                    reply=session.decide(tick,(t,x,vx,pitch,omega,0.,0.,pitch,shell,0.,wheel_gap,0.,0.))
                    torque=reply["wheel_torque_nm"]
                held["left_drive"]=held["right_drive"]=torque
                specimen=poses["specimen"]
                bottom=specimen[2]-half_z(specimen,(.027,.030,.020))
                readings=dict(x_m=x,axle_vx_mps=vx,pitch_rad=pitch,pitch_rate_radps=omega,pitch_deg=math.degrees(pitch),clearance_m=bottom-rig.PICKUP_TOP,
                              wheel_torque_nm=torque,wheel_gap_m=wheel_gap,shell_gap_m=shell,
                              left_angle_rad=joints["left_drive"].position(ecm)[0],right_angle_rad=joints["right_drive"].position(ecm)[0])
                for name in ("shoulder","elbow","wrist_pitch","close"):
                    for side in ("l","r"):
                        joint_key=name+"_"+side
                        readings[joint_key]=joints[joint_key].position(ecm)[0]
                tele.append(dict(time_s=t,tick=tick,**readings))
                if tick%4==0:
                    frames.append(dict(time_s=t,seq=len(frames)+1,links=list(links),poses=list(poses.values()),telemetry=readings,session_id=source_id))
            for side in ("l","r"):
                held.update(actuate_arm(joints,ecm,side,t,pitch))
            for name,effort in held.items():
                joints[name].set_force(ecm,[effort])
        except Exception as exc:
            errors.append(exc)
    fixture.on_pre_update(update);fixture.finalize()
    complete=fixture.server().run(True,round(9.0/step)+1,False)
    contacts_raw=contacts.finish(out)
    if errors:raise errors[0]
    if not complete or len(tele)!=900:raise RuntimeError("Truncated pivot trial")
    for name,rows in (("frames",frames),("control",tele)):
        with gzip.open(out/(name+".ndjson.gz"),"wt",encoding="utf8") as f:
            for row in rows:f.write(json.dumps(row,separators=(",",":"))+"\n")
    hits={}
    for event in contacts_raw["contacts"]:
        if not event["points"]:continue
        pair=tuple(sorted([event["collision1"]["name"],event["collision2"]["name"]]))
        hits.setdefault(" | ".join(pair),set()).add(round(event["sim_s"],6))
    pairs={k:sorted(v) for k,v in sorted(hits.items())}
    with gzip.open(out/"contact-times.json.gz","wt",encoding="utf8") as f:json.dump(pairs,f,separators=(",",":"))
    specimen_pairs={k:v for k,v in pairs.items() if "specimen::" in k}
    hold=[s for s in tele if rig.HOLD_START<=s["time_s"]<=rig.HOLD_END]
    flags={}
    for side in ("l","r"):
        side_hits={t for k,ts in specimen_pairs.items() if "::pad_"+side+"::" in k for t in ts}
        flags[side]=sum(round(s["time_s"],6) in side_hits for s in hold)/len(hold)
    support={t for k,ts in specimen_pairs.items() if "source_table::" in k for t in ts}
    minimum=min(s["clearance_m"] for s in hold)
    peak=max(abs(s["pitch_deg"]) for s in tele)
    verdict=dict(bilateral=all(v>=.95 for v in flags.values()),unsupported=not any(rig.HOLD_START<=t<=rig.HOLD_END for t in support),
                 lifted=minimum>=rig.MIN_CLEARANCE,balanced=peak<=rig.MAX_PITCH,returned=any(t>=8.6 for t in support))
    receipt=dict(schema="loadwise-scout-pivot-pickup/1",model=rig.MODEL,run_id=source_id,step_s=step,
                 decision_owner="QNX wheel torque" if session else "Host reference wheel torque",hand_owner="Host joint torque and closure force servos",
                 pose_count=len(frames),control_samples=len(tele),mass_g=2,minimum_hold_clearance_m=minimum,peak_pitch_deg=peak,
                 hold_contact_fraction=flags,gate=verdict,hold_window_s=[rig.HOLD_START,rig.HOLD_END],
                 max_wheel_floor_gap_m=max(s["wheel_gap_m"] for s in tele),
                 recorded_sha256={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in out.iterdir() if p.is_file()},
                 source_sha256_lf={p:source_sha256(rig.ROOT/p) for p in ("sim/scout_pivot_grip.py","gazebo_bridge/scout_pivot_pickup.py")})
    (out/"receipt.json").write_text(json.dumps(receipt,indent=2)+"\n",encoding="utf8")
    print(json.dumps({k:receipt[k] for k in ("run_id","minimum_hold_clearance_m","peak_pitch_deg","hold_contact_fraction","gate")}),flush=True)
    return receipt


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out",required=True,type=Path)
    cli.add_argument("--step",choices=(.001,.0005,.002),default=.001,type=float)
    args=cli.parse_args()
    run(args.out,args.step)
