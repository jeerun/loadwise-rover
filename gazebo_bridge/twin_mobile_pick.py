"""Run two mobile pallet transfers using one paired reply per control period."""
import argparse
import base64
import csv
import ctypes
import math
import os
from pathlib import Path
import secrets
import time
import xml.etree.ElementTree as ET

from gazebo_bridge.crossing_contacts import ContactRecorder, TOPIC, decode
from gazebo_bridge.mixed_floor import compressed, write
from gazebo_bridge.twin_mobile_world import ACCEPTANCE, BAYS, PLAN, ROOT, TAGS, plan, sha, world
from scripts.provenance import source_sha256
from sim.parameters import SPEC

SOURCES = (
    "gazebo_bridge/twin_mobile_pick.py", "gazebo_bridge/twin_mobile_world.py",
    "gazebo_bridge/twin_forklift_world.py", "results/endurance-v2/twin-forklift/plan.json",
    "sim/forklift_world.py", "sim/gazebo_world.py", "sim/parameters.py", "sim/profiles.json",
    "sim/scout_world.py", "gazebo_bridge/mission.py", "gazebo_bridge/forklift_trial.py",
    "gazebo_bridge/leveling_trial.py", "gazebo_bridge/crossing_contacts.py",
    "gazebo_bridge/mixed_floor.py", "runtime/twin_mobile_pick.cpp", "runtime/twin_mobile_pick.py",
)
OBS = ("x_m", "y_m", "forward_mps", "yaw_rad", "q_m", "dq_mps", "pallet_x_m", "pallet_y_m", "bottom_m")
CONTACTS = ("left", "right", "ground")
ACT = tuple("wheel_" + t + "_nm" for t in TAGS) + tuple("steer_" + t + "_nm" for t in TAGS) + (
    "mast_n",) + tuple("steer_" + t + "_rad" for t in TAGS) + tuple("steer_" + t + "_radps" for t in TAGS)


class Contacts:
    """Keep one untouched positive packet per collision set and control-period bucket."""

    def __init__(self, period):
        self.recorder = ContactRecorder()
        self.period_ns = round(period * 1e9)
        self.last = {k: {field: -10**18 for field in CONTACTS} for k in BAYS}
        self.packets = []
        self.saved_bucket = {}
        self.received = 0
        self.pairs = {}
        for k in BAYS:
            load = "pallet_" + k + "::load::"
            for side in CONTACTS[:2]:
                pair = frozenset(("forklift_" + k + "::fork::tine_" + side, load + "pallet_deck"))
                self.pairs[pair] = (k, side)
            for runner in ("left", "center", "right"):
                self.pairs[frozenset(("ground::floor::ground", load + "runner_" + runner))] = (k, "ground")

    def drain(self):
        with self.recorder.lock:
            pending = self.recorder.packets
            self.recorder.packets = []
        self.received += len(pending)
        for raw in pending:
            hits = [(round(hit["sim_s"] * 1e9), frozenset((hit["collision1"]["name"], hit["collision2"]["name"])))
                    for hit in decode(raw) if hit["points"]]
            if not hits:
                continue
            key = frozenset(pair for _, pair in hits)
            bucket = hits[0][0] // self.period_ns
            if self.saved_bucket.get(key) == bucket:
                continue
            self.saved_bucket[key] = bucket
            self.packets.append(base64.b64encode(raw).decode("ascii"))
            for stamp, pair in hits:
                if pair in self.pairs:
                    bay, field = self.pairs[pair]
                    self.last[bay][field] = max(stamp, self.last[bay][field])

    def close(self):
        time.sleep(.15)
        receiver = self.recorder
        result = receiver.lib.gzTransportUnsubscribe(receiver.node, TOPIC)
        receiver.lib.gzTransportNodeDestroy(ctypes.byref(receiver.node))
        self.drain()
        if result or receiver.unexpected:
            raise RuntimeError("Could not finish Gazebo contact acquisition")


def acquire(out, step, offset, owner):
    rid = "twin-mobile-" + secrets.token_hex(8)
    os.environ["GZ_PARTITION"] = rid
    from gazebo_bridge.mission import clamp, gz
    from gazebo_bridge.forklift_trial import lowest_runner, pose_vector
    from gazebo_bridge.leveling_trial import joint_handle
    from runtime.twin_mobile_pick import controller

    source_identity = {name: source_sha256(ROOT / name) for name in SOURCES}
    plan_identity = sha(PLAN.read_bytes())
    acceptance_identity = sha(ACCEPTANCE.read_bytes())
    p = plan()
    stride = round(p["control_s"] / step)
    memory_ns = round(p["contact_memory_s"] * 1e9)
    sdf = world(step, offset)
    digest = sha(sdf)
    scene = ET.fromstring(sdf).find("world")
    names = [f"{machine}_{k}" for k in BAYS for machine in ("forklift", "pallet")]
    order = {name: [l.get("name") for l in scene.find(f"model[@name='{name}']").findall("link")] for name in names}
    out.mkdir(exist_ok=False, parents=True)
    filename = out / "world.sdf"
    filename.write_bytes(sdf)
    fixture = gz.TestFixture(str(filename.resolve()))
    contacts = Contacts(p["control_s"])
    links, axes, base, mass = {}, {}, {}, {}
    forces = {k: (0., 0.) for k in BAYS}
    rows, frames, applied, wire, errors = [], [], [], [], []
    try:
        with controller(owner, rid, digest) as (session, identity):
            def update(info, ecm):
                if errors:
                    return
                try:
                    it = int(info.iterations) - 1
                    if not links:
                        environment = gz.World(gz.world_entity(ecm))
                        for name in order:
                            model = gz.Model(environment.model_by_name(ecm, name))
                            group = {label: gz.Link(model.link_by_name(ecm, label)) for label in order[name]}
                            links[name] = list(group.values())
                            mass[name] = {label: link.world_inertial(ecm).mass_matrix().mass() for label, link in group.items()}
                            if name.startswith("forklift_"):
                                k = name[-1]
                                base[k] = group["base"]
                                base[k].enable_velocity_checks(ecm)
                                axes[k] = (joint_handle(model, "lift", ecm),
                                           [joint_handle(model, "steer_" + t, ecm) for t in TAGS],
                                           [gz.Joint(model.joint_by_name(ecm, "spin_" + t)) for t in TAGS])
                    if it == 0:
                        return
                    seq = it // stride
                    if it % stride == 0:
                        t = it * step
                        contacts.drain()
                        poses = {name: [pose_vector(link, ecm) for link in group] for name, group in links.items()}
                        fields = ["LWTM1", rid, digest, str(seq), format(t, ".17g")]
                        row = dict(seq=seq, time_s=t, contact_packets_seen=len(contacts.packets))
                        for k in BAYS:
                            machine = f"forklift_{k}"
                            bp = poses[machine][order[machine].index("base")]
                            pallet = poses[f"pallet_{k}"][0]
                            yaw = base[k].world_pose(ecm).rot().yaw()
                            vel = base[k].world_linear_velocity(ecm)
                            v = vel.x() * math.cos(yaw) + vel.y() * math.sin(yaw)
                            mast = axes[k][0]
                            values = [bp[0], bp[1], v, yaw, mast.position(ecm)[0], mast.velocity(ecm)[0],
                                      pallet[0], pallet[1], lowest_runner(pallet)]
                            bits = [int(0 <= round(t * 1e9) - contacts.last[k][field] <= memory_ns) for field in CONTACTS]
                            fields.extend(format(a, ".17g") for a in values)
                            fields.extend(map(str, bits))
                            row.update({k + "_" + field: value for field, value in zip(OBS + CONTACTS, values + bits)})
                        request = " ".join(fields)
                        reply, rtt = session.send(request)
                        tokens = reply.split()
                        if len(tokens) != 14 or tokens[:4] != ["LWTM1", "C", rid, str(seq)]:
                            raise ValueError("Invalid two-truck reply: " + reply)
                        for i, k in enumerate(BAYS):
                            phase, *numbers = tokens[4 + 5*i:9 + 5*i]
                            gx, gq, drive, lift = map(float, numbers)
                            if (not all(map(math.isfinite, (gx, gq, drive, lift))) or abs(drive) > SPEC["brake_force_n"]
                                    or abs(lift) > p["max_effort_n"]):
                                raise ValueError("Invalid finite actuator authority: " + reply)
                            forces[k] = (drive, lift)
                            row.update({k + "_" + key: value for key, value in
                                        zip(("phase", "target_x_m", "mast_ref_m", "drive_n", "mast_n"), (phase, gx, gq, drive, lift))})
                        wire.append(dict(seq=seq, request=request, command=reply, host_roundtrip_ns=rtt))
                        frames.append(dict(seq=seq, time_s=t, poses=poses))
                        rows.append(row)
                    command = [it, seq]
                    for k in BAYS:
                        mast, steer, spin = axes[k]
                        drive, lift = forces[k]
                        wheel = drive * SPEC["wheel_radius_m"] / len(spin)
                        positions = [axis.position(ecm)[0] for axis in steer]
                        rates = [axis.velocity(ecm)[0] for axis in steer]
                        steering = [clamp(-10*q - .09*v, -2., 2.) for q, v in zip(positions, rates)]
                        for spin_axis, steer_axis, torque in zip(spin, steer, steering):
                            spin_axis.set_force(ecm, [wheel])
                            steer_axis.set_force(ecm, [torque])
                        mast.set_force(ecm, [lift])
                        command.extend([*([wheel] * len(spin)), *steering, lift, *positions, *rates])
                    applied.append(command)
                except Exception as exc:
                    errors.append(exc)

            fixture.on_pre_update(update)
            fixture.finalize()
            ok = fixture.server().run(True, round(p["duration_s"] / step) + 1, False)
            if errors:
                raise errors[0]
            if not ok:
                raise RuntimeError("Incomplete Gazebo time horizon")
    finally:
        contacts.close()
    with (out / "trace.csv").open("x", newline="", encoding="utf8") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    compressed(out / "poses.json.gz", dict(run_id=rid, frame="world xyz m, quaternion xyzw", link_order=order, frames=frames))
    compressed(out / "actuation.json.gz", dict(columns=["iteration", "source_seq", *(k+"_"+f for k in BAYS for f in ACT)], rows=applied))
    compressed(out / "wire.json.gz", wire)
    compressed(out / "contact-packets.json.gz", contacts.packets)
    write(out / ("native.json" if owner else "controller.json"), identity)
    if (source_identity != {name: source_sha256(ROOT / name) for name in SOURCES}
            or plan_identity != sha(PLAN.read_bytes()) or acceptance_identity != sha(ACCEPTANCE.read_bytes())):
        raise RuntimeError("Workcell source or registered criteria changed during acquisition")
    files = {f.name: sha(f.read_bytes()) for f in out.iterdir() if f.is_file()}
    write(out / "trial.json", dict(schema="loadwise-twin-mobile-pick/trial-1", case="offset-b" if offset else "aligned",
          run_id=rid, mode="QNX" if owner else "HOST", engine="Gazebo Sim 8 / DART", step_s=step, control_s=p["control_s"],
          samples=len(rows), physics_steps=len(applied), contact_packets=len(contacts.packets), received_contact_packets=contacts.received,
          contact_retention="First positive raw packet per collision set per control-period simulation bucket",
          world_sha256=digest, plan_sha256=plan_identity, acceptance_sha256=acceptance_identity,
          source_sha256_lf=source_identity, mass_readback_kg=mass, files=files))
    print(rid, len(rows), "paired observations;", rows[-1]["a_phase"], rows[-1]["b_phase"], flush=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--step", type=float, choices=plan()["physics_steps_s"], default=.001)
    cli.add_argument("--offset-b", action="store_true")
    cli.add_argument("--owner-config", type=Path)
    args = cli.parse_args()
    acquire(args.out, args.step, args.offset_b, args.owner_config)
