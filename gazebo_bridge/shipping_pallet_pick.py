"""Drive a rolling forklift under a loose pallet on an intact shelving board in Gazebo."""
import argparse
import base64
import csv
import ctypes
import math
import os
from pathlib import Path
import platform
import secrets
import time

from gazebo_bridge.mixed_floor import compressed, write
from gazebo_bridge.shipping_mobile_world import ORDER as TRUCK_ORDER
from gazebo_bridge.shipping_pallet_world import PLAN, RESULTS, ROOT, TAGS, plan, registration, world
from gazebo_bridge.shipping_pick import bottom
from gazebo_bridge.shipping_pick_world import sha
from scripts.provenance import source_sha256

PAIR = ("left","right","donor","receiver")
TORQUES = ["wheel_"+t+"_nm" for t in TAGS]+["steer_"+t+"_nm" for t in TAGS]
SOURCES = ("gazebo_bridge/shipping_pallet_pick.py","gazebo_bridge/shipping_pallet_world.py","gazebo_bridge/pallet_weight.py","runtime/shipping_pallet.py",
           "runtime/shipping_pallet.cpp","operator_ui/static/shipping_f_optics.js","sim/shipping_f.json","gazebo_bridge/shipping_mobile.py","gazebo_bridge/shipping_mobile_world.py","gazebo_bridge/shipping_pick_world.py",
           "gazebo_bridge/shipping_pick.py","gazebo_bridge/crossing_contacts.py","gazebo_bridge/mission.py",
           "gazebo_bridge/forklift_trial.py","gazebo_bridge/leveling_trial.py","gazebo_bridge/mixed_floor.py",
           "sim/forklift_world.py","sim/gazebo_world.py","sim/parameters.py","sim/profiles.json",
           "runtime/shipping_mobile.py","runtime/shipping_mobile.cpp")


def key(hit):
    bodies={hit["collision1"]["name"],hit["collision2"]["name"]}
    if not hit["points"]:
        return None
    if "ground::floor::ground" in bodies:
        for tag in TAGS:
            if "rover::wheel_"+tag+"::tire" in bodies:
                return tag
    carton="selected_carton::parcel::box"
    deck="pallet::load::deck"
    if bodies=={carton,deck}:
        return "carton_on_pallet"
    for collider in bodies:
        if collider.startswith("pallet::load::runner_") or collider==carton:
            other=next(iter(bodies-{collider}),"")
            if other=="donor::shelf::board_L1":
                return "donor"
            if collider.startswith("pallet::load::runner_") and other.startswith("receiver::shelf::edge_"):
                return "receiver"
        if collider==deck:
            other=next(iter(bodies-{collider}),"")
            if other.startswith("rover::fork::tine_"):
                return other.rsplit("_",1)[-1]
    return None


def acquire(out,step,case,owner):
    rid="pallet-pick-"+secrets.token_hex(8)
    os.environ["GZ_PARTITION"]=rid
    from gazebo_bridge.crossing_contacts import ContactRecorder, TOPIC, decode
    from gazebo_bridge.forklift_trial import pose_vector
    from gazebo_bridge.leveling_trial import joint_handle
    from gazebo_bridge.mission import Rover, clamp, gz
    from gazebo_bridge.pallet_weight import weight
    from runtime.shipping_pallet import controller
    p=plan()
    reg=registration(case)
    order=dict(TRUCK_ORDER)
    if reg["pallet_present"]:
        order["pallet"]=["load"]
    sdf=world(step,case)
    signature=sha(sdf)
    out.mkdir(parents=True,exist_ok=False)
    (out/"world.sdf").write_bytes(sdf)
    fixture=gz.TestFixture(str((out/"world.sdf").resolve()))
    contacts=ContactRecorder()
    packet_log=[]
    last={k:-10**12 for k in (*PAIR,*TAGS,"carton_on_pallet")}
    last_per_pair={}
    total_received=0

    def drain():
        nonlocal total_received
        with contacts.lock:
            batch=contacts.packets
            contacts.packets=[]
        total_received+=len(batch)
        for packet in batch:
            hits=decode(packet)
            if not hits:
                continue
            bucket=round(hits[0]["sim_s"]*1e9)//10_000_000
            # Each contact source publishes its original packet. Keep its first complete
            # packet for each distinct collider-pair set in a 10 ms bucket.
            pairset=tuple(sorted({tuple(sorted((h["collision1"]["name"],h["collision2"]["name"]))) for h in hits}))
            if last_per_pair.get(pairset)==bucket:
                continue
            last_per_pair[pairset]=bucket
            packet_log.append(base64.b64encode(packet).decode("ascii"))
            for hit in hits:
                k=key(hit)
                if k in last:
                    last[k]=max(last[k],round(hit["sim_s"]*1e9))

    links,masses,gravity={},{},{}
    weights=[]
    rows,frames,wire,applied,errors=[],[],[],[],[]
    stride=round(p["control_s"]/step)
    truck=mast=None
    drive=mast_force=0.
    try:
        with controller(owner,rid,signature) as (session,identity):
            def update(info,ecm):
                nonlocal truck,mast,drive,mast_force
                if errors:
                    return
                try:
                    it=int(info.iterations)-1
                    if truck is None:
                        scene=gz.World(gz.world_entity(ecm))
                        truck=Rover(ecm)
                        for name,lst in order.items():
                            model=gz.Model(scene.model_by_name(ecm,name))
                            links[name]=[gz.Link(model.link_by_name(ecm,l)) for l in lst]
                            masses[name]={n:l.world_inertial(ecm).mass_matrix().mass() for n,l in zip(lst,links[name])}
                            if name=="rover":
                                mast=joint_handle(model,"lift",ecm)
                            else:
                                link=links[name][0]
                                item,vector=weight(link,ecm,p["gravity_mps2"])
                                gravity[name]=item
                                weights.append((link,vector))
                    for link,force in weights:
                        link.add_world_force(ecm,force)
                    if it==0:
                        return
                    if it%stride==0:
                        seq=it//stride
                        t=it*step
                        drain()
                        cutoff=round(t*1e9)
                        mask={k:int(0<=cutoff-v<=round(p["contact_memory_s"]*1e9)) for k,v in last.items()}
                        wmask=sum(mask[tag]<<i for i,tag in enumerate(TAGS))
                        poses={name:[pose_vector(l,ecm) for l in ll] for name,ll in links.items()}
                        bp=poses["rover"][0]
                        box=poses["selected_carton"][0]
                        yaw=truck.base.world_pose(ecm).rot().yaw()
                        v=truck.base.world_linear_velocity(ecm)
                        forward=v.x()*math.cos(yaw)+v.y()*math.sin(yaw)
                        q=mast.position(ecm)[0]
                        dq=mast.velocity(ecm)[0]
                        underside=bottom(box,reg["carton_size_m"])
                        if reg["pallet_present"]:
                            pal=poses["pallet"][0]
                            qx,qy,qz,qw=pal[3:]
                            # runners bound x ±.3425, y ±.395 at the bottom link frame plane.
                            pal_bottom=pal[2]-.3425*abs(2*(qx*qz-qw*qy))-.395*abs(2*(qy*qz+qw*qx))
                        else:
                            pal=box
                            pal_bottom=underside
                        obs=(reg["channel_free_m"],bp[0],bp[1],forward,yaw,q,dq,box[0],box[1],pal_bottom)
                        stamps=[mask[k] for k in PAIR]
                        request=" ".join(["LWPP1",rid,signature,str(seq),format(t,".17g"),reg["slot"],
                                          *(format(a,".17g") for a in obs),*map(str,stamps),str(wmask),
                                          str(mask["carton_on_pallet"]),*(format(a,".17g") for a in (pal[0],pal[1],underside))])
                        answer,rtt=session.send(request)
                        f=answer.split()
                        if len(f)!=9 or f[:4]!=["LWPP1","C",rid,str(seq)]:
                            raise ValueError("Unmatched wheeled forklift reply: "+answer)
                        gy,gzref,drive,mast_force=map(float,f[5:])
                        if not all(math.isfinite(val) for val in (gy,gzref,drive,mast_force)) or abs(drive)>p["brake_force_limit_n"] or abs(mast_force)>p["mast_force_limit_n"]:
                            raise ValueError("Nonfinite or excessive mobile command")
                        rows.append(dict(seq=seq,time_s=t,phase=f[4],slot=reg["slot"],base_x_m=bp[0],base_y_m=bp[1],
                                         yaw_rad=yaw,forward_mps=forward,mast_m=q,mast_mps=dq,box_x_m=box[0],box_y_m=box[1],
                                         box_z_m=box[2],box_bottom_m=underside,channel_free_m=reg["channel_free_m"],
                                         pallet_bottom_m=pal_bottom,pallet_x_m=pal[0],pallet_y_m=pal[1],
                                         carton_on_pallet=mask["carton_on_pallet"],wheel_mask=wmask,**{k+"_contact":v for k,v in zip(PAIR,stamps)},
                                         contact_packets_seen=len(packet_log),base_goal_y_m=gy,mast_goal_m=gzref,
                                         drive_force_n=drive,mast_force_n=mast_force))
                        frames.append(dict(seq=seq,time_s=t,poses=poses))
                        wire.append(dict(seq=seq,request=request,command=answer,host_roundtrip_ns=rtt))
                    steer_torques=[]
                    wheel_torque=drive*p["wheel_radius_m"]/4
                    for _,steer,spin,_ in truck.wheels:
                        # Straight steering law and finite limits from Rover.apply(curvature=0).
                        st=clamp(-10*steer.position(ecm)[0]-.09*steer.velocity(ecm)[0],-2.,2.)
                        steer.set_force(ecm,[st])
                        spin.set_force(ecm,[wheel_torque])
                        steer_torques.append(st)
                    mast.set_force(ecm,[mast_force])
                    applied.append([it,it//stride,*([wheel_torque]*4),*steer_torques,mast_force])
                except Exception as exc:
                    errors.append(exc)

            fixture.on_pre_update(update)
            fixture.finalize()
            ok=fixture.server().run(True,round(p["duration_s"]/step)+1,False)
            if errors:
                raise errors[0]
            if not ok:
                raise RuntimeError("Gazebo stopped before the registered time horizon")
    finally:
        time.sleep(.15)
        contacts.lib.gzTransportUnsubscribe(contacts.node,TOPIC)
        contacts.lib.gzTransportNodeDestroy(ctypes.byref(contacts.node))
        drain()
    if contacts.unexpected:
        raise ValueError("Unexpected Gazebo contact message type")
    write(out/"gravity.json",dict(schema="loadwise-free-body-gravity/1",run_id=rid,step_s=step,
                                  first_iteration=0,last_iteration=applied[-1][0],application_count=applied[-1][0]+1,
                                  frame="world force applied at link center of mass",bodies=gravity))
    compressed(out/"contact-packets.json.gz",packet_log)
    compressed(out/"poses.json.gz",dict(run_id=rid,frame="world XYZ metres, quaternion xyzw",link_order=order,frames=frames))
    compressed(out/"wire.json.gz",wire)
    compressed(out/"actuation.json.gz",dict(columns=["iteration","source_seq",*TORQUES,"mast_force_n"],rows=applied))
    with (out/"trace.csv").open("x",newline="",encoding="utf-8") as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]),lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    write(out/("native.json" if owner else "controller.json"),identity)
    files={f.name:sha(f.read_bytes()) for f in out.iterdir() if f.is_file()}
    write(out/"trial.json",dict(schema="loadwise-shipping-pallet-trial/1",model_id=p["model_id"],run_id=rid,case=case,
          slot=reg["slot"],registration=reg,mode="QNX" if owner else "HOST",engine="Gazebo Sim 8 / DART",
          world_sha256=signature,plan_sha256=sha(PLAN.read_bytes()),acceptance_sha256=sha((RESULTS/"acceptance.json").read_bytes()),
          samples=len(wire),physics_steps=len(applied),
          control_s=p["control_s"],step_s=step,contact_packets=len(packet_log),received_contact_packets=total_received,
          contact_retention="First original packet per distinct nonempty collider-pair set per 10 ms of simulation",
          mass_readback_kg=masses,files=files,source_sha256_lf={n:source_sha256(ROOT/n) for n in SOURCES},host=platform.platform()))
    print(rid,reg["slot"],rows[-1]["phase"],"truck and carton y",rows[-1]["base_y_m"],rows[-1]["box_y_m"],
          "raw contact records",len(packet_log),flush=True)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--case",choices=plan()["conditions"],required=True)
    cli.add_argument("--step",type=float,choices=(.001,.0005),default=.001)
    cli.add_argument("--owner-config",type=Path)
    cli.add_argument("--out",type=Path,required=True)
    a=cli.parse_args()
    acquire(a.out,a.step,a.case,a.owner_config)
