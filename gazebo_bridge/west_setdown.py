"""Transfer a free 23 kg freight unit from the aligned PT1 fork onto the parked West deck."""
import argparse
import csv
import hashlib
import ctypes
import os
from pathlib import Path
import secrets
import time

from gazebo_bridge import west_setdown_world as rig
from gazebo_bridge.mixed_floor import compressed, write
from sim.square_rail import signature

OUT = rig.ROOT / "results/endurance-v2/west-setdown-contact"
PERIOD = .02
# Seconds on the Gazebo clock. Same reference and thresholds for both solver steps.
ADVANCE = (1., 16.)
LOWER = (17., 19.)
RETREAT = (20.5, 35.5)
END = 37.
SOURCES = (rig.ROOT / "gazebo_bridge/west_setdown.py", Path(rig.__file__), rig.TRIAL, rig.CARTON_WORLD,
           rig.ROOT / "gazebo_bridge/freight_berth_world.py", rig.ROOT / "sim/forklift_world.py",
           rig.ROOT / "sim/square_rail.json", rig.ROOT / "gazebo_bridge/shipping_loaded_turn.py",
           rig.ROOT / "gazebo_bridge/crossing_contacts.py", rig.GROUND, rig.ROUTE)


def motion(t, interval):
    start, finish = interval
    u = max(0., min(1., (t - start) / (finish - start)))
    return u*u*(3-2*u), 6*u*(1-u)/(finish-start)


def references(t):
    forward, forward_rate = motion(t, ADVANCE)
    backward, backward_rate = motion(t, RETREAT)
    down, down_rate = motion(t, LOWER)
    return (rig.TRAVEL*(forward-backward), rig.TRAVEL*(forward_rate-backward_rate),
            -rig.DROP*down, -rig.DROP*down_rate)


def run(out, step):
    rid = "setdown-" + secrets.token_hex(8)
    os.environ["GZ_PARTITION"] = rid
    from gazebo_bridge.crossing_contacts import ContactRecorder, TOPIC
    from gazebo_bridge.shipping_loaded_turn import remember_contacts
    from gazebo_bridge.forklift_trial import gz, pose_vector
    from gazebo_bridge.leveling_trial import joint_handle

    out.mkdir(exist_ok=False, parents=True)
    world = rig.make_world(step)
    scene = out / "world.sdf"
    scene.write_bytes(world)
    fixture = gz.TestFixture(str(scene.resolve()))
    journal = ContactRecorder()
    joints, links, trace, errors = {}, {}, [], []
    packets, seen = [], set()
    received = 0

    def update(info, ecm):
        nonlocal received
        if errors:
            return
        try:
            tick = int(info.iterations) - 1
            t = tick * step
            if not joints:
                w = gz.World(gz.world_entity(ecm))
                carriage = gz.Model(w.model_by_name(ecm, "handling_rig"))
                unit = gz.Model(w.model_by_name(ecm, "freight"))
                for name in ("drive", "mast"):
                    joints[name] = joint_handle(carriage, name, ecm)
                links["pallet"] = gz.Link(unit.link_by_name(ecm, "pallet"))
                links["fork"] = gz.Link(carriage.link_by_name(ecm, "fork"))
            if not joints["drive"].velocity(ecm):
                return
            x, vx, z, vz = references(t)
            qx, qz = (joint.position(ecm)[0] for joint in joints.values())
            dx, dz = (joint.velocity(ecm)[0] for joint in joints.values())
            fx = max(-rig.DRIVE_CAP_N, min(rig.DRIVE_CAP_N, 6200*(x-qx) + 1450*(vx-dx)))
            fz = max(-rig.LIFT_CAP_N, min(rig.LIFT_CAP_N, rig.FORK_MASS*9.80665 + 90000*(z-qz) + 1200*(vz-dz)))
            joints["drive"].set_force(ecm, [fx])
            joints["mast"].set_force(ecm, [fz])
            if tick % round(PERIOD/step) == 0:
                received += remember_contacts(journal, seen, packets)
                row = dict(t_s=round(t, 8), drive_m=qx, mast_m=qz, drive_mps=dx, mast_mps=dz,
                           drive_n=fx, mast_n=fz, drive_target_m=x, mast_target_m=z)
                for name, link in links.items():
                    row.update({f"{name}_{key}": v for key, v in zip(
                        ("x", "y", "z", "qx", "qy", "qz", "qw"), pose_vector(link, ecm))})
                trace.append(row)
        except Exception as exc:
            errors.append(exc)

    fixture.on_pre_update(update)
    fixture.finalize()
    try:
        ok = fixture.server().run(True, round(END/step)+1, False)
    finally:
        time.sleep(.15)
        journal.lib.gzTransportUnsubscribe(journal.node, TOPIC)
        journal.lib.gzTransportNodeDestroy(ctypes.byref(journal.node))
        received += remember_contacts(journal, seen, packets)
    if journal.unexpected:
        raise ValueError("Unexpected Gazebo contact packet type")
    if errors:
        raise errors[0]
    if not ok or not trace:
        raise RuntimeError("Gazebo did not complete the bench sequence")
    compressed(out/"contact-packets.json.gz", packets)
    with (out/"trace.csv").open("w", newline="", encoding="utf8") as f:
        w = csv.DictWriter(f, fieldnames=trace[0])
        w.writeheader()
        w.writerows(trace)
    receipt = dict(schema="loadwise-west-setdown/1", run_id=rid, engine="Gazebo Sim 8 / DART",
                   authority="HOST FIXTURE", model="aligned-pt1-fork-locked-west-deck/1", step_s=step,
                   carton_id=rig.ORDER["carton_id"], gross_kg=rig.ORDER["gross_kg"], advance_m=rig.TRAVEL,
                   lowering_m=rig.DROP, trace_period_s=PERIOD, target_deck_xy_m=[rig.berth.X, rig.berth.Y],
                   contact_retention="First original nonempty packet for each distinct collision-pair set in every 10 ms bin",
                   total_received_packets=received, retained_packets=len(packets),
                   sources_sha256_lf={p.relative_to(rig.ROOT).as_posix(): signature(p) for p in SOURCES},
                   files={p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in out.iterdir() if p.is_file()})
    write(out/"trial.json", receipt)
    print(rid, step, len(trace), "poses", "final unit", [round(trace[-1]["pallet_"+k], 5) for k in "xyz"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--step", type=float, choices=(.001, .0005), required=True)
    args = parser.parse_args()
    run(args.out, args.step)
