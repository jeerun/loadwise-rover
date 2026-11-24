"""Loaded fall and recovery of the scout whose hand slides have physical guides, backward or forward.

The control law, the hand and travel schedule and the disturbance window are those of the registered
combined study. The model differs, a forward fall reverses the sign of the disturbing moment, and
the solver step may be 0.5 ms. With a session the wheel torque and lever reference come from the
native QNX governor.
"""
import gzip
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gazebo_bridge.combined_recovery_trial import SOURCES, STUDY, CombinedPhysics
from gazebo_bridge.scout_arm_model import arm_world
from gazebo_bridge.scout_floor_live import stream_fixture
from gazebo_bridge.scout_live import replace_json
from gazebo_bridge.scout_native_trial import NATIVE_SOURCES, PRODUCER, NativeCombinedPhysics
from runtime.target_proof import utc
from scripts.provenance import source_sha256

ARM_SOURCES = ("gazebo_bridge/scout_arm_trial.py", "gazebo_bridge/scout_arm_model.py", "gazebo_bridge/scout_combined_flush.py")
DIRECTIONS = {"back": -1.0, "front": 1.0}   # Sign of the disturbing moment about world y. Negative tips the scout backwards.
HOST = "host 100 Hz law issues wheel torque and lever reference"


def arm_study(direction):
    """The registered combined study with the disturbing moment pointed as requested."""
    study = json.loads(STUDY.read_bytes())
    study["disturbance"]["torque_world_y_nm"] = DIRECTIONS[direction]*abs(study["disturbance"]["torque_world_y_nm"])
    return study


def run_arm(out, policy, step, direction, session=None, plan=None):
    """One continuous Gazebo world. Returns the companion record, also after a failure that left a recording."""
    study = arm_study(direction)
    world, added = arm_world(step, mass_g=study["mass_g"])
    started = utc()
    log = worker = companion = None

    def build(path):
        nonlocal worker, log
        log = gzip.open(out/"control.ndjson.gz", "xb")
        worker = (NativeCombinedPhysics(path, step, policy, study, log, session) if session is not None
                  else CombinedPhysics(path, step, policy, study, log))
        return worker

    try:
        stream_fixture(out, "combined-"+policy, step, False, study["horizon_s"], world, build)
    finally:
        if log is not None:
            log.close()
        if worker is not None and (out/"frames.ndjson").is_file():
            contact = worker.recorder.finish(out)
            summaries = {}
            for event in contact.pop("contacts"):
                if not event["points"]:
                    continue
                key = " / ".join(sorted(event[k]["name"] for k in ("collision1", "collision2")))
                val = summaries.setdefault(key, dict(first_s=event["sim_s"], last_s=event["sim_s"], records=0))
                val["records"] += 1
                val["first_s"] = min(val["first_s"], event["sim_s"])
                val["last_s"] = max(val["last_s"], event["sim_s"])
            contact["pairs"] = summaries
            replace_json(out/"contacts.json", contact)
            receipt = json.loads((out/"receipt.json").read_bytes())
            producer = PRODUCER if session is not None else HOST
            receipt["producer"] = producer
            replace_json(out/"receipt.json", receipt)
            replace_json(out/"scale.json", worker.scale.report())
            (out/"frames.ndjson.gz").write_bytes(gzip.compress((out/"frames.ndjson").read_bytes(), mtime=0))
            files = ("world.sdf", "geometry.json", "control.ndjson.gz", "frames.ndjson.gz", "contacts.json",
                     "contact-packets.json.gz", "receipt.json", "scale.json")
            sources = (*SOURCES, *ARM_SOURCES, *(NATIVE_SOURCES if session is not None else ()))
            companion = dict(schema="factory-arm-recovery/1", session_id=receipt["session_id"], started_utc=started, finished_utc=utc(),
                             mode=policy, direction=direction,
                             step_s=step, mass_g=study["mass_g"], status=receipt["status"], events=worker.events,
                             disturbance_torque_world_y_nm=study["disturbance"]["torque_world_y_nm"],
                             added_mass_g={name: round(value*1000, 4) for name, value in added["added_mass_kg"].items()},
                             trim_sideways_mm=round(added["trim_sideways_m"]*1000, 4), total_mass_g=round(added["total_mass_kg"]*1000, 4),
                             grip_slide_friction_n=round(added["grip_slide_friction_n"], 6),
                             decision_producer=producer, native_ticks=getattr(worker, "native_ticks", 0),
                             bitwise_equal_ticks=getattr(worker, "bitwise_equal", 0),
                             source_sha256_lf={f: source_sha256(ROOT/f) for f in sources},
                             base_plan_sha256_lf=source_sha256(STUDY),
                             plan_sha256_lf=source_sha256(plan) if plan else None,
                             artifact_sha256={f: hashlib.sha256((out/f).read_bytes()).hexdigest() for f in files})
            replace_json(out/"combined.json", companion)
            (out/"frames.ndjson").unlink()
            (out/"latest.json").unlink(missing_ok=True)
    return companion


if __name__ == "__main__":
    import argparse
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--mode", choices=("lever", "wheels"), default="lever")
    cli.add_argument("--direction", choices=tuple(DIRECTIONS), default="back")
    cli.add_argument("--step", type=float, choices=(.002, .001, .0005), default=.001)
    cli.add_argument("--plan", type=Path, help="Registered plan whose digest the run records.")
    args = cli.parse_args()
    result = run_arm(args.out.resolve(), args.mode, args.step, args.direction, plan=args.plan)
    print(json.dumps(dict(mode=args.mode, direction=args.direction, step_s=args.step, events=result and result["events"],
                          status=result and result["status"])))
