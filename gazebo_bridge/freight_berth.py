"""Run the finite west-berth pit lift with a free 120 kg compound pallet in Gazebo DART."""
import argparse
import csv
import hashlib
import math
import os
from pathlib import Path
import secrets

from gazebo_bridge import freight_berth_world as rig
from gazebo_bridge.mixed_floor import compressed,write
from sim.square_rail import signature

PERIOD=.010
DURATION=36.
ROOT=rig.ROOT
DEFAULT=ROOT/"results/endurance-v2/freight-berth"
RUNNERS=[p[0] for p in rig.PALLET if p[0].endswith("runner")]


def clamp(x,lo,hi):
    return max(lo,min(hi,x))


def run(out,step,offset,owner):
    from gazebo_bridge.crossing_contacts import ContactRecorder,decode
    from gazebo_bridge.forklift_trial import gz,pose_vector
    from gazebo_bridge.leveling_trial import joint_handle
    from runtime.freight_berth import FreightBerthSession
    world=rig.make_world(step,offset);digest=hashlib.sha256(world).hexdigest()
    out.mkdir(parents=True,exist_ok=False);(out/"world.sdf").write_bytes(world)
    rid="berth-"+secrets.token_hex(8);os.environ["GZ_PARTITION"]=rid
    fixture=gz.TestFixture(str((out/"world.sdf").resolve()))
    contacts=ContactRecorder();consumed=0;links={};joints={};frames=[];trace=[];all_efforts=[];errors=[]
    stamps={k:{r:-100. for r in RUNNERS} for k in ("lift","train")}
    reference=[0.,0.];efforts=[0.,0.];last="";seq=0;load_fraction=1.
    interval=round(PERIOD/step)
    with FreightBerthSession(out,owner,rid,digest) as session:
        def update(info,ecm):
            nonlocal consumed,last,seq,load_fraction
            if errors:return
            try:
                n=int(info.iterations)-1;t=n*step
                if not links:
                    w=gz.World(gz.world_entity(ecm))
                    for name,order in rig.LINKS.items():
                        m=gz.Model(w.model_by_name(ecm,name))
                        links[name]=[gz.Link(m.link_by_name(ecm,k)) for k in order]
                        if name=="lift":joints.update({k:joint_handle(m,k,ecm) for k in ("hoist","feed")})
                if n<=0 or not joints["hoist"].velocity(ecm):return
                q=[j.position(ecm)[0] for j in joints.values()]
                v=[j.velocity(ecm)[0] for j in joints.values()]
                if n%interval==0:
                    seq=n//interval
                    with contacts.lock:
                        new=contacts.packets[consumed:];consumed=len(contacts.packets)
                    for raw in new:
                        for hit in decode(raw):
                            if not hit["points"]:continue
                            pair={hit["collision1"]["name"],hit["collision2"]["name"]}
                            for k,surface in (("lift","lift::deck::solid"),("train","train::deck::solid")):
                                if surface not in pair:continue
                                for runner in RUNNERS:
                                    if "freight::pallet::"+runner in pair:
                                        stamps[k][runner]=max(stamps[k][runner],hit["sim_s"])
                    poses={name:[pose_vector(link,ecm) for link in linklist] for name,linklist in links.items()}
                    x,y,z=poses["freight"][0][:3]
                    tx,ty,tz=poses["train"][0][:3]
                    lift_mask=sum(1<<i for i,r in enumerate(RUNNERS) if 0<=t-stamps["lift"][r]<=.09)
                    train_mask=sum(1<<i for i,r in enumerate(RUNNERS) if 0<=t-stamps["train"][r]<=.09)
                    # The parked mock deck is rigidly fixed to the berth. Dock
                    # registration itself is measured independently in XY.
                    docked=math.hypot(tx-rig.WEST["x_m"],ty-rig.Y)<=.012
                    obs=dict(docked=docked,berth_locked=True,pallet_on_lift=lift_mask==7,
                             platform_level=abs(q[0]-rig.TOP)<=.005,platform_stopped=abs(v[0])<=.018,
                             receiver_supported=train_mask==7,pallet_at_slot=abs(x-rig.LANDING)<=.023 and abs(y-rig.Y)<=.025,
                             pusher_home=q[1]<=.009,lift_home=q[0]<=.008,receiver_clear=True,
                             load_kg=sum(p[1] for p in rig.PALLET),age_ms=0)
                    decision=session.decide(seq,t,obs);action=decision["action"]
                    if action in ("HOLD","HOLD_HOIST") and action!=last:reference[:]=q
                    # A 3 mm positive source-deck lead lets the front runner
                    # roll off the hoist instead of wedging on the receiver lip.
                    if action=="RAISE":reference[0]=min(rig.TOP+.003,reference[0]+.34*PERIOD)
                    elif action=="FEED":
                        reference[0]=rig.TOP+.003
                        reference[1]=min(rig.STROKE,reference[1]+.19*PERIOD)
                    elif action=="RETRACT":reference[1]=max(0.,reference[1]-.37*PERIOD)
                    elif action=="LOWER":reference[0]=max(0.,reference[0]-.37*PERIOD)
                    elif action not in ("HOLD","HOLD_HOIST","COMPLETE"):raise ValueError("Unknown berth action "+action)
                    # Estimate gravity assist only. The finite position servo
                    # accounts for the true load as it crosses onto the train.
                    load_fraction=clamp((rig.X+.64+.6-x)/1.2,0.,1.)
                    last=action
                    trace.append(dict(seq=seq,time_s=round(t,6),action=action,reason=decision["reason"],
                              lift_m=q[0],lift_mps=v[0],pusher_m=q[1],pusher_mps=v[1],
                              lift_target_m=reference[0],pusher_target_m=reference[1],
                              lift_force_n=efforts[0],pusher_force_n=efforts[1],
                              x_m=x,y_m=y,z_m=z,lift_contacts=lift_mask,train_contacts=train_mask,
                              **{k:int(val) if isinstance(val,bool) else val for k,val in obs.items()}))
                    if seq%2==0:
                        frames.append(dict(tick=seq,time_s=round(t,6),poses=poses,action=action,reason=decision["reason"]))
                assist=(182.+120.*load_fraction)*9.80665
                efforts[0]=clamp(assist+150000.*(reference[0]-q[0])-8600.*v[0],-rig.LIFT_CAP,rig.LIFT_CAP)
                efforts[1]=clamp(29000.*(reference[1]-q[1])-730.*v[1],-rig.FEED_CAP,rig.FEED_CAP)
                for j,effort in zip(joints.values(),efforts):j.set_force(ecm,[effort])
                all_efforts.append([n,seq,*q,*v,*efforts])
            except Exception as exc:errors.append(exc)
        fixture.on_pre_update(update);fixture.finalize()
        ok=fixture.server().run(True,round(DURATION/step)+1,False)
    contacts.finish(out)
    # Raw sensor packets remain verbatim; the large decoded duplicate is dispensable.
    (out/"contacts.json").unlink()
    if errors:raise errors[0]
    if not ok:raise RuntimeError("Gazebo server returned failure")
    with (out/"trace.csv").open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=list(trace[0]));w.writeheader();w.writerows(trace)
    compressed(out/"poses.json.gz",dict(run_id=rid,period_s=.02,link_order=rig.LINKS,frames=frames))
    compressed(out/"efforts.json.gz",dict(columns=["iteration","seq","hoist_m","feed_m","hoist_mps","feed_mps","hoist_n","feed_n"],rows=all_efforts))
    result=dict(schema="loadwise-ground-freight-berth/1",run_id=rid,mode="QNX" if owner else "HOST REFERENCE",step_s=step,world_sha256=digest,
                offset_m=.18 if offset else 0.,fixture="Fixed and locked deck surrogate at the registered west berth",
                gross_pallet_mass_kg=120.,landing_xyz_m=[rig.LANDING,rig.Y,rig.TOP],
                initial_xyz_m=[rig.X,rig.Y,0.],last_action=last,control_samples=len(trace),pose_samples=len(frames),
                files={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in out.iterdir() if p.is_file()},
                sources_sha256_lf={k:signature(ROOT/k) for k in ("gazebo_bridge/freight_berth_world.py","gazebo_bridge/freight_berth.py",
                                   "sim/outbound_arm.py","sim/square_rail.json")})
    write(out/"trial.json",result)
    print(rid,last,"final x y z",frames[-1]["poses"]["freight"][0][:3],"support",trace[-1]["train_contacts"],flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True);p.add_argument("--step",type=float,choices=(.0005,.001),default=.001)
    p.add_argument("--offset",action="store_true");p.add_argument("--owner-config",type=Path)
    a=p.parse_args();run(a.out,a.step,a.offset,a.owner_config)
