"""Advance the free reach truck, pallet and carton through one registered left turn."""
import argparse
import base64
from contextlib import nullcontext
import csv
import ctypes
import json
import math
import os
from pathlib import Path
import platform
import secrets
import time
import xml.etree.ElementTree as ET

from gazebo_bridge.mixed_floor import compressed, write
from gazebo_bridge.shipping_loaded_turn_world import HEIGHTS, SEED_RUN, SEED_SEQUENCE, seed, sha256, world
from gazebo_bridge.shipping_matrix_world import ROOT, plan as truck_spec
from scripts.provenance import source_sha256

PLAN = ROOT / "results/endurance-v2/shipping-loaded-turn/plan.json"
SOURCES = ("gazebo_bridge/shipping_loaded_turn.py", "gazebo_bridge/shipping_loaded_turn_world.py",
           "gazebo_bridge/crossing_contacts.py", "gazebo_bridge/mission.py", "gazebo_bridge/pallet_weight.py",
           "gazebo_bridge/forklift_trial.py", "gazebo_bridge/leveling_trial.py", "gazebo_bridge/mixed_floor.py",
           "gazebo_bridge/shipping_matrix_world.py", "sim/gazebo_world.py", "scripts/provenance.py")


def remember_contacts(recorder, seen, packets):
    from gazebo_bridge.crossing_contacts import decode
    with recorder.lock:
        batch, recorder.packets = recorder.packets, []
    for raw in batch:
        hits = decode(raw)
        if not hits:
            continue
        pairset = tuple(sorted({tuple(sorted((h["collision1"]["name"], h["collision2"]["name"]))) for h in hits}))
        stamp = round(hits[0]["sim_s"] * 1e9) // 10_000_000
        key = (stamp, pairset)
        if key not in seen:
            seen.add(key)
            packets.append(base64.b64encode(raw).decode("ascii"))
    return len(batch)


def acquire(out, height, step, owner=None, host_interlock=False):
    spec = truck_spec()
    settings = json.loads(PLAN.read_bytes())
    if HEIGHTS != settings["initial_mast_stroke_m"]:
        raise ValueError("Registered mast initializations changed")
    dt = settings["controller_step_s"]
    ticks = round(settings["end_s"] / step)
    stride = round(dt / step)
    q0 = HEIGHTS[height]
    run = "loaded-turn-" + secrets.token_hex(8)
    os.environ["GZ_PARTITION"] = run
    from gazebo_bridge.crossing_contacts import ContactRecorder, TOPIC
    from gazebo_bridge.forklift_trial import pose_vector
    from gazebo_bridge.leveling_trial import joint_handle
    from gazebo_bridge.mission import Rover, clamp, gz
    from gazebo_bridge.pallet_weight import weight
    sdf = world(height, step)
    signature = sha256(sdf)
    source = ET.fromstring(sdf).find("world/model[@name='rover']")
    wheel_limits = {}
    for tag in ("fl", "fr", "rl", "rr"):
        pos = source.findtext(f"link[@name='wheel_{tag}']/pose")
        wheel_limits[tag] = tuple(map(float, pos.split()[:2]))
    order = seed()[1]
    covered = list(SOURCES)
    mode = "QNX" if owner else "HOST_INTERLOCK" if host_interlock else "HOST_DIRECT"
    if owner or host_interlock:
        from runtime.shipping_loaded_turn import controller
        managed = controller(owner, run, signature, expected_samples=ticks // stride)
        covered.extend(("runtime/shipping_loaded_turn.py", "runtime/shipping_loaded_turn.cpp"))
    else:
        managed = nullcontext((None, dict(authority="HOST_DIRECT", purpose="Matched constant-height comparator")))
    out.mkdir(parents=True, exist_ok=False)
    path = out / "world.sdf"
    path.write_bytes(sdf)
    fixture = gz.TestFixture(str(path.resolve()))
    recorder = ContactRecorder()
    links, masses, gravity = {}, {}, {}
    packets, frames, trace, wire, acts, errors = [], [], [], [], [], []
    seen = set()
    weights = []
    total_received = 0
    truck = mast = None
    initial_yaw = float(source.findtext("pose").split()[5])
    last_yaw = initial_yaw
    yaw_delta = 0.
    stop_time = None
    drive = mast_force = curvature = 0.
    mast_reference = q0
    try:
        with managed as (session, identity):
            def update(info, ecm):
                nonlocal truck, mast, initial_yaw, last_yaw, yaw_delta, stop_time
                nonlocal drive, mast_force, curvature, mast_reference, total_received
                if errors:
                    return
                try:
                    n = int(info.iterations) - 1
                    if truck is None:
                        truck = Rover(ecm)
                        scene = gz.World(gz.world_entity(ecm))
                        for name, link_names in order.items():
                            model = gz.Model(scene.model_by_name(ecm, name))
                            found = [gz.Link(model.link_by_name(ecm, tag)) for tag in link_names]
                            links[name] = found
                            masses[name] = {tag: l.world_inertial(ecm).mass_matrix().mass()
                                            for tag, l in zip(link_names, found)}
                            if name == "rover":
                                mast = joint_handle(model, "lift", ecm)
                            else:
                                data, force = weight(found[0], ecm, spec["gravity_mps2"])
                                gravity[name] = data
                                weights.append((found[0], force))
                    for link, force in weights:
                        link.add_world_force(ecm, force)
                    if n % stride == 0 and n:
                        seq, t = n // stride, n * step
                        total_received += remember_contacts(recorder, seen, packets)
                        pose = truck.base.world_pose(ecm)
                        rot = pose.rot()
                        yaw = rot.yaw()
                        yaw_delta += math.remainder(yaw - last_yaw, 2 * math.pi)
                        last_yaw = yaw
                        vel = truck.base.world_linear_velocity(ecm)
                        speed = math.hypot(vel.x(), vel.y())
                        forward = math.cos(yaw)*vel.x() + math.sin(yaw)*vel.y()
                        q, dq = q0 + mast.position(ecm)[0], mast.velocity(ecm)[0]
                        if stop_time is None and (yaw_delta >= math.radians(settings["requested_heading_change_deg"])
                                                  or t >= 30.):
                            stop_time = t
                        moving = t >= settings["warmup_s"] and stop_time is None
                        request = settings["requested_speed_mps"] if moving else 0.
                        request_curve = settings["requested_left_curvature_per_m"] if moving else 0.
                        if session:
                            obs = (t, request, request_curve, speed, q, dq)
                            msg = " ".join(["LWLT1", run, signature, str(seq), *(format(v, ".17g") for v in obs)])
                            answer, elapsed = session.send(msg)
                            fields = answer.split()
                            if len(fields) != 8 or fields[:4] != ["LWLT1", "C", run, str(seq)]:
                                raise ValueError("Mismatched turn authorization: " + answer)
                            reason = fields[4]
                            approved, curvature, goal = map(float, fields[5:])
                            wire.append(dict(seq=seq, request=msg, command=answer, host_roundtrip_ns=elapsed))
                        else:
                            reason = "HOST_DIRECT" if moving else "HOST_STOP" if stop_time is not None else "HOST_SETTLE"
                            approved, curvature, goal = request, request_curve, q0
                        if (not all(map(math.isfinite, (approved, curvature, goal)))
                                or not 0 <= approved <= settings["requested_speed_mps"] + 1e-9
                                or abs(curvature) > settings["requested_left_curvature_per_m"] + 1e-9
                                or not 0 <= goal <= spec["maximum_mast_travel_m"]):
                            raise ValueError("Turn setpoint outside actuator registration")
                        loaded_mass = spec["truck_mass_kg"] + spec["carton_mass_kg"] + spec["pallet_mass_kg"]
                        moving_mass = spec["fork_mass_kg"] + spec["carton_mass_kg"] + spec["pallet_mass_kg"]
                        force = (approved - forward)*loaded_mass/.30
                        cap = spec["brake_force_limit_n"] if forward*force < 0 else spec["drive_force_limit_n"]
                        drive = clamp(force, -cap, cap)
                        slew = spec["mast_slew_mps"]
                        rate = clamp((goal-mast_reference)/dt, -slew, slew)
                        mast_reference += rate*dt
                        lift = moving_mass*spec["gravity_mps2"] + 10500.*(mast_reference-q) + min(570., .90*moving_mass/dt)*(rate-dq)
                        mast_force = clamp(lift, -spec["mast_force_limit_n"], spec["mast_force_limit_n"])
                        frames.append(dict(seq=seq, time_s=t, poses={name: [pose_vector(l, ecm) for l in group]
                                                                    for name, group in links.items()}))
                        trace.append(dict(seq=seq, time_s=t, forward_mps=forward, speed_mps=speed, mast_m=q, mast_mps=dq,
                                          yaw_delta_rad=yaw_delta, roll_rad=rot.roll(), pitch_rad=rot.pitch(),
                                          requested_speed_mps=request, requested_curvature_inv_m=request_curve,
                                          approved_speed_mps=approved, approved_curvature_inv_m=curvature, mast_goal_m=goal,
                                          reason=reason, drive_force_n=drive, mast_force_n=mast_force))
                    if n == ticks:
                        return
                    effort = drive*spec["wheel_radius_m"]/4
                    steering = []
                    for tag, steer, spin, _ in truck.wheels:
                        x,y = wheel_limits[tag]
                        desired = math.atan2(curvature*x, 1-curvature*y)
                        pos, vel = steer.position(ecm), steer.velocity(ecm)
                        torque = clamp(10*(desired-pos[0]) - .09*vel[0], -2., 2.) if pos and vel else 0.
                        steer.set_force(ecm, [torque])
                        spin.set_force(ecm, [effort])
                        steering.append(torque)
                    mast.set_force(ecm, [mast_force])
                    acts.append([n, n//stride, effort, *steering, mast_force])
                except Exception as error:
                    errors.append(error)

            fixture.on_pre_update(update)
            fixture.finalize()
            ok = fixture.server().run(True, ticks+1, False)
            if errors:
                raise errors[0]
            if not ok or len(trace) != ticks//stride or len(acts) != ticks:
                raise RuntimeError("Turn horizon incomplete")
    finally:
        time.sleep(.15)
        recorder.lib.gzTransportUnsubscribe(recorder.node, TOPIC)
        recorder.lib.gzTransportNodeDestroy(ctypes.byref(recorder.node))
        total_received += remember_contacts(recorder, seen, packets)
    if recorder.unexpected:
        raise RuntimeError("Unexpected Gazebo contact packet type")
    compressed(out/"poses.json.gz", dict(run_id=run, frame="world XYZ metres, quaternion xyzw",
                                         link_order=order, frames=frames))
    compressed(out/"contact-packets.json.gz", packets)
    compressed(out/"actuation.json.gz", dict(columns=["iteration","source_seq","each_wheel_torque_nm",
               *["steer_"+k+"_nm" for k in wheel_limits],"mast_force_n"], rows=acts))
    if session:
        compressed(out/"wire.json.gz", wire)
    write(out/("native.json" if owner else "controller.json"), identity)
    with (out/"trace.csv").open("x", newline="", encoding="utf8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(trace[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(trace)
    files = {p.name: sha256(p.read_bytes()) for p in sorted(out.iterdir()) if p.is_file()}
    write(out/"trial.json", dict(schema="loadwise-shipping-loaded-turn-trial/1", run_id=run, height=height,
          mode=mode, world_sha256=signature, step_s=step, control_s=dt, samples=len(trace), physics_steps=len(acts),
          engine="Gazebo Sim 8 / DART", host=platform.platform(), donor_run=SEED_RUN, donor_pose_seq=SEED_SEQUENCE,
          plan_sha256=sha256(PLAN.read_bytes()), mass_readback_kg=masses, free_body_gravity=gravity,
          stop_request_s=stop_time, raw_contact_messages_received=total_received, raw_contact_packets=len(packets),
          contact_retention="First original nonempty packet of each named collision-pair set per 10 ms",
          files=files, source_sha256_lf={name: source_sha256(ROOT/name) for name in covered}))
    print(run, mode, height, step, "final yaw degrees", math.degrees(yaw_delta), "stop", stop_time, flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--height", choices=HEIGHTS, required=True)
    cli.add_argument("--step", type=float, choices=(.001, .0005), default=.001)
    cli.add_argument("--out", type=Path, required=True)
    group = cli.add_mutually_exclusive_group()
    group.add_argument("--owner-config", type=Path)
    group.add_argument("--host-interlock", action="store_true")
    args = cli.parse_args()
    acquire(args.out, args.height, args.step, args.owner_config, args.host_interlock)
