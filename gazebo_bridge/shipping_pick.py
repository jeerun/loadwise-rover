"""Acquire a registered shelf withdrawal and receiver set-down with finite reach and mast effort."""
import argparse
import csv
import math
import os
from pathlib import Path
import platform
import secrets
import sys

from gazebo_bridge.mixed_floor import compressed, write
from gazebo_bridge.shipping_pick_world import PLAN, ROOT, RESULTS, channel_clearance, plan, sha, world
from scripts.provenance import source_sha256

ORDER = {"station": ["travel", "fork"], "selected_carton": ["parcel"]}
CONTACTS = ("left", "right", "donor", "receiver")
SOURCES = ("gazebo_bridge/shipping_pick.py", "gazebo_bridge/shipping_pick_world.py",
           "runtime/shipping_pick.py", "runtime/shipping_pick.cpp", "sim/scout_hands.py",
           "sim/forklift_world.py", "sim/gazebo_world.py", "sim/balancing_scout.py",
           "sim/scout_world.py", "gazebo_bridge/crossing_contacts.py", "gazebo_bridge/leveling_trial.py",
           "gazebo_bridge/forklift_trial.py", "gazebo_bridge/mixed_floor.py")


def bottom(pose, dimensions):
    """Lowest carton corner from its measured world quaternion and its box half-extents."""
    qx, qy, qz, qw = pose[3:]
    vertical = [2*(qx*qz-qw*qy), 2*(qy*qz+qw*qx), 1-2*(qx*qx+qy*qy)]
    return pose[2] - sum(abs(a)*d/2 for a, d in zip(vertical, dimensions))


def contact_key(hit):
    names = {hit["collision1"]["name"], hit["collision2"]["name"]}
    if not hit["points"] or "selected_carton::parcel::box" not in names:
        return None
    names.remove("selected_carton::parcel::box")
    other = next(iter(names), "")
    if other in ("station::fork::tine_left", "station::fork::tine_right"):
        return other.removeprefix("station::fork::tine_")
    fixture, _, feature = other.partition("::shelf::")
    if fixture in ("donor", "receiver") and (feature.startswith("strip_") or feature=="flat"):
        return fixture
    return None


def acquire(out, step, case, owner):
    run_id = "shipping-pick-"+secrets.token_hex(8)
    os.environ["GZ_PARTITION"] = run_id
    from gazebo_bridge.crossing_contacts import ContactRecorder, decode
    from gazebo_bridge.forklift_trial import pose_vector
    from gazebo_bridge.mission import gz
    from gazebo_bridge.leveling_trial import joint_handle
    from runtime.shipping_pick import controller

    p = plan()
    sdf = world(step,case)
    signature = sha(sdf)
    clearance = channel_clearance(sdf)
    out.mkdir(parents=True,exist_ok=False)
    f = out/"world.sdf"
    f.write_bytes(sdf)
    fixture = gz.TestFixture(str(f.resolve()))
    contacts = ContactRecorder()
    links, joints, masses = {}, {}, {}
    frames, rows, raw, applied, errors = [], [], [], [], []
    stride = round(p["control_s"]/step)
    forces = [0.,0.]
    last = {k:-1. for k in CONTACTS}
    consumed = 0
    with controller(owner, run_id, signature) as (session, identity):
        def update(info, ecm):
            nonlocal consumed
            if errors:
                return
            try:
                it = int(info.iterations)-1
                if not links:
                    scene = gz.World(gz.world_entity(ecm))
                    for name, names in ORDER.items():
                        m = gz.Model(scene.model_by_name(ecm,name))
                        links[name] = [gz.Link(m.link_by_name(ecm,l)) for l in names]
                        masses[name] = {k:l.world_inertial(ecm).mass_matrix().mass() for k,l in zip(names,links[name])}
                        if name=="station":
                            joints.update({k:joint_handle(m,k,ecm) for k in ("reach","mast")})
                if it==0:
                    return
                if it%stride==0:
                    seq = it//stride
                    t = it*step
                    poses = {name:[pose_vector(l,ecm) for l in ll] for name,ll in links.items()}
                    box_pose = poses["selected_carton"][0]
                    with contacts.lock:
                        batch = contacts.packets[consumed:]
                        consumed = len(contacts.packets)
                    for packet in batch:
                        for hit in decode(packet):
                            key = contact_key(hit)
                            if key is not None:
                                last[key] = max(last[key],hit["sim_s"])
                    # Gazebo stamps are integer sec/nsec; compare on that clock to avoid
                    # intermittently excluding a contact at the very same solver instant.
                    now_ns = round(t*1e9)
                    flags = [int(0 <= now_ns-round(last[k]*1e9) <= round(p["contact_memory_s"]*1e9))
                             for k in CONTACTS]
                    q,dq,z,dz = [value for j in joints.values() for value in (j.position(ecm)[0],j.velocity(ecm)[0])]
                    bz = bottom(box_pose,p["carton_size_m"])
                    status = [clearance,q,dq,z,dz,*box_pose[:2],bz]
                    request = " ".join(["LWSP1",run_id,signature,str(seq),format(t,".17g"),p["slot"],
                                        *(format(v,".17g") for v in status),*(str(v) for v in flags)])
                    command, elapsed = session.send(request)
                    fields = command.split()
                    if len(fields)!=9 or fields[:4]!=["LWSP1","C",run_id,str(seq)]:
                        raise ValueError("Unmatched shelf transfer decision: "+command)
                    phase = fields[4]
                    reach_goal,mast_goal,fx,fz = map(float,fields[5:])
                    if not all(math.isfinite(a) for a in (fx,fz,reach_goal,mast_goal)) or abs(fx)>p["reach_force_limit_n"] or abs(fz)>p["mast_force_limit_n"]:
                        raise ValueError("Shelf transfer effort exceeds registered actuator limit")
                    forces[:] = [fx,fz]
                    raw.append(dict(seq=seq,request=request,command=command,host_roundtrip_ns=elapsed))
                    rows.append(dict(seq=seq,time_s=t,phase=phase,reach_m=q,reach_mps=dq,mast_m=z,mast_mps=dz,
                                     box_x_m=box_pose[0],box_y_m=box_pose[1],box_z_m=box_pose[2],box_bottom_m=bz,
                                     channel_free_m=clearance,contact_packets_seen=consumed,
                                     **{k+"_contact":flag for k,flag in zip(CONTACTS,flags)},
                                     **{k+"_last_s":v for k,v in last.items()},
                                     reach_goal_m=reach_goal,mast_goal_m=mast_goal,reach_force_n=fx,mast_force_n=fz))
                    frames.append(dict(seq=seq,time_s=t,poses=poses))
                joints["reach"].set_force(ecm,[forces[0]])
                joints["mast"].set_force(ecm,[forces[1]])
                applied.append([it,it//stride,*forces])
            except Exception as exc:
                errors.append(exc)

        fixture.on_pre_update(update)
        fixture.finalize()
        ok = fixture.server().run(True, round(p["duration_s"]/step)+1, False)
        if errors:
            raise errors[0]
        if not ok:
            raise RuntimeError("Failed to finish registered simulation horizon")
    records = contacts.finish(out)
    (out/"contacts.json").unlink()  # retain original solver messages, discard redundant decoded dump
    compressed(out/"poses.json.gz",dict(schema="loadwise-shipping-pick-poses/1",run_id=run_id,
               frame="world xyz metres, quaternion xyzw",link_order=ORDER,frames=frames))
    compressed(out/"actuation.json.gz",dict(columns=["iteration","source_seq","reach_force_n","mast_force_n"],rows=applied))
    compressed(out/"wire.json.gz",raw)
    with (out/"trace.csv").open("x",newline="",encoding="utf-8") as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]),lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    write(out/("native.json" if owner else "controller.json"),identity)
    manifest = {k.name:sha(k.read_bytes()) for k in out.iterdir() if k.is_file()}
    write(out/"trial.json",dict(schema="loadwise-shipping-pick-trial/1",model_id=p["model_id"],run_id=run_id,slot=p["slot"],
               engine="Gazebo Sim 8 / DART",physics_steps=len(applied),step_s=step,control_s=p["control_s"],
               samples=len(rows),case=case,mode="QNX" if owner else "HOST",contact_packets=records["message_count"],
               channel_free_m=clearance,mass_readback_kg=masses,world_sha256=signature,plan_sha256=sha(PLAN.read_bytes()),
               acceptance_sha256=sha((RESULTS/"acceptance.json").read_bytes()),files=manifest,
               source_sha256_lf={name:source_sha256(ROOT/name) for name in SOURCES},
               host=platform.platform(),python=sys.version.split()[0]))
    print(run_id,case,rows[-1]["phase"],"carton XYZ",frames[-1]["poses"]["selected_carton"][0][:3],flush=True)


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out",type=Path,required=True)
    cli.add_argument("--step",type=float,choices=(.002,.001,.0005),default=.001)
    cli.add_argument("--case",choices=("adapter","flat"),required=True)
    cli.add_argument("--owner-config",type=Path)
    a=cli.parse_args()
    acquire(a.out,a.step,a.case,a.owner_config)
