"""Drive the West parking window using archived QNX replies in a fresh Gazebo DART world."""
import argparse
import base64
import csv
import ctypes
import gzip
import hashlib
import json
import math
import os
import secrets
import time
from bisect import bisect_right
from pathlib import Path

from gazebo_bridge.mixed_floor import compressed, write
from gazebo_bridge.west_parking_world import (CARRIAGE_MASS, HEAD_MASS, OUT, ROUTES, STUDY, TINE_MASS,
                                             local_solids, wheel_layout, world)
from scripts.provenance import source_sha256
from sim import shipping_west_route as west
from sim.ground_freight import margin, rectangle
from sim.square_rail import ROOT, read

SETTLE_S, REST_S, PERIOD = .75, .75, .02
SOURCES = ("gazebo_bridge/west_parking.py", "gazebo_bridge/west_parking_world.py",
           "gazebo_bridge/west_setdown_world.py", "gazebo_bridge/pallet_weight.py",
           "gazebo_bridge/freight_berth_world.py", "sim/forklift_world.py", "sim/gazebo_world.py",
           "operator_ui/static/ground_freight_mesh.js", "sim/ground_freight.json")


def reference(name):
    layout = read(STUDY/"native/report.json")["layouts"][name]
    route = read(ROUTES[name])
    path = STUDY/"native"/layout["log_file"]
    if hashlib.sha256(path.read_bytes()).hexdigest() != layout["log_sha256"]:
        raise ValueError("Archived QNX journal has changed")
    with gzip.open(path,"rt",encoding="ascii") as source:
        rows = [json.loads(line) for line in source]
    # At the first authorized gear change, the old host stopped a few mm short
    # of the ideal knot. Initialize the free vehicle at this actual route station.
    first = next(i for i,row in enumerate(rows) if row["pt"][1].split()[5]=="GEAR_STOP")
    stops = [s["s_m"] for s in route["segments"]]
    def at_station(station):
        seg = route["segments"][max(0,bisect_right(stops,station)-1)]
        return west.step(seg["start_pose"],seg["direction"]*(station-seg["s_m"]),seg["curvature_per_m"])
    leg_curve = {}
    for i,leg in enumerate(route["legs"][1:],1):
        active = [s for s in route["segments"] if leg["start_s_m"]-1e-8 <= s["s_m"] < leg["end_s_m"]-1e-8]
        if not active or len({s["curvature_per_m"] for s in active}) != 1:
            raise ValueError("Parking leg is not one fixed-curvature stroke")
        leg_curve[i] = active[0]["curvature_per_m"]
    commands = []
    for row in rows[first:]:
        reply = row["pt"][1].split()
        leg, speed = int(reply[6]),int(reply[7])*.001
        if speed and leg not in leg_curve:
            raise ValueError("Moving reply outside the parking legs")
        commands.append((row["seq"],speed,leg_curve.get(leg,0.),*at_station(row["pt_state"][0])))
    return layout, commands


def run(name, timestep, out):
    from gazebo_bridge.crossing_contacts import ContactRecorder, TOPIC, decode
    from gazebo_bridge.leveling_trial import joint_handle
    from gazebo_bridge.mission import gz
    from gazebo_bridge.pallet_weight import weight

    layout, commands = reference(name)
    run_id = "pt1-park-"+secrets.token_hex(6)
    os.environ["GZ_PARTITION"] = run_id
    stride, settle, rest = (round(v/timestep) for v in (PERIOD,SETTLE_S,REST_S))
    ticks = settle+len(commands)*stride+rest
    out.mkdir(parents=True,exist_ok=False)
    sdf = world(name,timestep,commands[0][3:])
    (out/"world.sdf").write_bytes(sdf)
    fixed = local_solids(name)
    f = read(west.GROUND)
    wheels = wheel_layout()
    mass = HEAD_MASS+CARRIAGE_MASS+2*TINE_MASS+sum(w[-1] for w in wheels.values())+23.
    controls = f["control"]
    fixture = gz.TestFixture(str((out/"world.sdf").resolve()))
    rec = ContactRecorder()
    frames, packets, known, errors = [], [], set(), []
    joints = {}
    base = load = w_force = None
    weights = {}
    def harvest():
        with rec.lock:
            raws,rec.packets=rec.packets,[]
        for raw in raws:
            links = decode(raw)
            if not links:
                continue
            group = tuple(sorted(tuple(sorted((h["collision1"]["name"],h["collision2"]["name"]))) for h in links))
            key = round(links[0]["sim_s"]*1e9)//20_000_000,group
            if key not in known:
                known.add(key)
                packets.append(base64.b64encode(raw).decode("ascii"))
    def tick(info,ecm):
        nonlocal base,load,w_force
        if errors:
            return
        try:
            n = int(info.iterations)-1
            if base is None:
                scene = gz.World(gz.world_entity(ecm))
                robot = gz.Model(scene.model_by_name(ecm,"pt1"))
                base = gz.Link(robot.link_by_name(ecm,"base"))
                base.enable_velocity_checks(ecm)
                cargo = gz.Model(scene.model_by_name(ecm,"freight"))
                load = gz.Link(cargo.link_by_name(ecm,"secured_unit"))
                weights["load"],w_force = weight(load,ecm,9.80665)
                weights["base_kg"] = base.world_inertial(ecm).mass_matrix().mass()
                for tag in wheels:
                    joints[tag]=joint_handle(robot,"spin_"+tag,ecm)
                    link=gz.Link(robot.link_by_name(ecm,"wheel_"+tag))
                    weights[tag]=link.world_inertial(ecm).mass_matrix().mass()
            load.add_world_force(ecm,w_force)
            seq,speed,k,ex,ey,ea = commands[min(len(commands)-1,max(0,(n-settle)//stride))]
            if n < settle or n >= ticks-rest:
                speed=0.
            effort = {}
            for tag in ("rl","rr"):
                _,y,r,_,_=wheels[tag]
                v=joints[tag].velocity(ecm)
                v_tire=v[0]*r if v else 0.
                target=speed*(1-k*y)
                requested = (target-v_tire)*mass/.32/2
                cap = mass*(controls["service_brake_mps2"] if requested*v_tire < 0 else controls["acceleration_mps2"])/2
                effort[tag]=r*max(-cap,min(cap,requested))
                joints[tag].set_force(ecm,[effort[tag]])
            if n%stride==0 or n==ticks:
                harvest()
                pose,lp=base.world_pose(ecm),load.world_pose(ecm)
                xyz,rot=pose.pos(),pose.rot()
                p,lr=lp.pos(),lp.rot()
                x,y,a=xyz.x(),xyz.y(),rot.yaw()
                hulls=(rectangle(x,y,f["vehicle"]["length_m"],f["vehicle"]["width_m"],a),
                       rectangle(p.x(),p.y(),*f["load"]["size_m"][:2],lr.yaw()))
                gap,obstacle=min((margin(h,b),key) for h in hulls for key,b in fixed.items())
                vel=base.world_linear_velocity(ecm)
                frames.append(dict(time_s=round(n*timestep,6),seq=seq,command_mps=speed,curve_inv_m=k,
                    x_m=x,y_m=y,yaw_rad=a,z_m=xyz.z(),roll_rad=rot.roll(),pitch_rad=rot.pitch(),
                    speed_mps=math.hypot(vel.x(),vel.y()),reference_x_m=ex,reference_y_m=ey,reference_yaw_rad=ea,
                    pallet_x_m=p.x(),pallet_y_m=p.y(),pallet_z_m=p.z(),pallet_yaw_rad=lr.yaw(),
                    pallet_roll_rad=lr.roll(),pallet_pitch_rad=lr.pitch(),fixed_gap_m=gap,nearest_fixed=obstacle,
                    left_effort_nm=effort["rl"],right_effort_nm=effort["rr"]))
        except Exception as exc:
            errors.append(exc)
    try:
        fixture.on_pre_update(tick)
        fixture.finalize()
        ok=fixture.server().run(True,ticks+1,False)
        if errors:
            raise errors[0]
        if not ok:
            raise RuntimeError("Gazebo parking trial stopped early")
        time.sleep(.15)
    finally:
        rec.lib.gzTransportUnsubscribe(rec.node,TOPIC)
        rec.lib.gzTransportNodeDestroy(ctypes.byref(rec.node))
        harvest()
    if rec.unexpected or not packets:
        raise ValueError("Missing Gazebo solver contacts")
    compressed(out/"contacts.json.gz",packets)
    with gzip.GzipFile(filename=str(out/"trace.csv.gz"),mode="wb",mtime=0) as dest:
        import io
        with io.TextIOWrapper(dest,encoding="ascii",newline="") as stream:
            writer=csv.DictWriter(stream,fieldnames=list(frames[0]),lineterminator="\n")
            writer.writeheader()
            writer.writerows(frames)
    write(out/"trial.json",dict(schema="loadwise-pt1-parking/1",run_id=run_id,layout=name,
        physics="Gazebo Sim 8 / DART",solver_step_s=timestep,record_period_s=PERIOD,settle_s=SETTLE_S,post_stop_s=REST_S,
        qnx_run=layout["run_id"],journal_sha256=layout["log_sha256"],route_sha256=layout["route_sha256"],
        first_sequence=commands[0][0],last_sequence=commands[-1][0],recorded_steps=ticks+1,mass_readback=weights,
        source_sha256_lf={n:source_sha256(ROOT/n) for n in SOURCES},
        files={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in out.iterdir() if p.is_file()}))
    print(run_id,name,timestep,len(frames),"poses;",len(packets),"contact packets")


if __name__=="__main__":
    args=argparse.ArgumentParser(description=__doc__)
    args.add_argument("--layout",choices=tuple(ROUTES),required=True)
    args.add_argument("--step",type=float,default=.001,choices=(.001,.0005))
    args.add_argument("--out",type=Path,required=True)
    a=args.parse_args()
    run(a.layout,a.step,a.out)
