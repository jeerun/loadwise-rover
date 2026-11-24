"""Trials of the balanced scout with guided hands: the loaded fall, backward or forward, and the whole factory transfer.

The vehicle is gazebo_bridge/scout_balanced_model.py. The control law, the gates, the servos and the schedule are
those of the registered plans.

    fall    The combined study's run: pick up, carry, a disturbing moment at 17 s, the fall and what follows, to 29 s.
    place   The factory handling plan from start to finish: pick up, carry through the doorway, place on the receiving
            support and withdraw, to 38.5 s. Nothing pushes the scout and its levers stay folded.

With a session the wheel torque and the lever reference come from the native QNX governor. For the transfer it is
configured with a disturbance time it never reaches, so it balances for the whole run.
"""
import gzip
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gazebo_bridge.combined_recovery_trial import SOURCES, STUDY, CombinedPhysics
from gazebo_bridge.scout_arm_trial import DIRECTIONS, arm_study
from gazebo_bridge.scout_balanced_model import balanced_world
from gazebo_bridge.scout_floor_live import stream_fixture
from gazebo_bridge.scout_live import replace_json
from gazebo_bridge.scout_native_trial import NATIVE_SOURCES, PRODUCER, NativeCombinedPhysics, Tap
from runtime.check_scout_qnx import CONFIG_FIELDS, bits, registered_config
from runtime.target_proof import utc
from scripts.provenance import source_sha256
from sim.scout_floor_handling import PLAN as FACTORY_PLAN

MODEL_SOURCES = ("gazebo_bridge/scout_balanced_trial.py", "gazebo_bridge/scout_balanced_model.py", "gazebo_bridge/scout_arm_model.py",
                 "gazebo_bridge/scout_arm_trial.py", "gazebo_bridge/scout_combined_flush.py")
MASSES_G = (2, 4, 8)
NEVER_S = 1000.0        # A disturbance time beyond every horizon: the scout is not pushed.
HOST = "host 100 Hz law issues wheel torque and lever reference"
FILES = ("world.sdf", "geometry.json", "control.ndjson.gz", "frames.ndjson.gz", "contacts.json", "contact-packets.json.gz", "receipt.json", "scale.json")


def place_study(mass_g):
    """The registered combined plan without its disturbance, over the horizon of the factory handling plan."""
    study = json.loads(STUDY.read_bytes())
    study.update(mass_g=mass_g, horizon_s=json.loads(FACTORY_PLAN.read_bytes())["horizon_s"])
    study["disturbance"] = dict(start_s=NEVER_S, duration_s=0., torque_world_y_nm=0., force_world_n=[0, 0, 0])
    return study


def place_config():
    """The registered governor configuration with the disturbance time moved out of reach."""
    values = registered_config()
    values[CONFIG_FIELDS.index("disturbance_start_s")] = NEVER_S
    return values


class NativePlacePhysics(NativeCombinedPhysics):
    """The host law runs as a shadow on every tick. The native reply is the wheel torque that reaches the joints."""

    def __init__(self, path, dt, policy, study, log, session):
        self.native_log, self.session, self.tap = log, session, Tap()
        self.native_ticks = self.bitwise_equal = 0
        CombinedPhysics.__init__(self, path, dt, policy, study, self.tap)
        gate, servo = self.lever["gate"], self.lever["servo"]
        held = [*self.gain, self.limit, study["control_s"], study["disturbance"]["start_s"], gate["fallen_deg"], gate["rest_rate_radps"],
                gate["rest_gap_m"], gate["rest_dwell_s"], gate["upright_deg"], gate["stop_mps"], gate["folded_rad"],
                gate["body_clearance_m"], gate["pad_clearance_m"], gate["tire_gap_abs_m"], gate["hold_s"],
                servo["angle_limit_rad"], servo["swing_rate_radps"], servo["catch_deg"], servo["retract_rate_radps"]]
        self.config = place_config()
        if [bits(v) for v in self.config] != [bits(v) for v in held]:
            raise ValueError("The governor configuration differs from the numbers the host law holds")
        session.configure(policy, self.config)


def _run(out, case, study, world, step, session, native, record):
    """One continuous Gazebo world. Returns the companion record, also after a failure that left a recording."""
    started = utc()
    log = worker = companion = None
    policy = record.get("mode", "lever")

    def build(path):
        nonlocal worker, log
        log = gzip.open(out/"control.ndjson.gz", "xb")
        worker = native(path, step, policy, study, log, session) if session is not None else CombinedPhysics(path, step, policy, study, log)
        return worker

    try:
        stream_fixture(out, case, step, False, study["horizon_s"], world, build)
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
            sources = (*SOURCES, *MODEL_SOURCES, *(NATIVE_SOURCES if session is not None else ()))
            companion = dict(record, session_id=receipt["session_id"], started_utc=started, finished_utc=utc(), step_s=step,
                             mass_g=study["mass_g"], status=receipt["status"], events=worker.events, phase_at_end=worker.phase,
                             model="balanced", decision_producer=producer, native_ticks=getattr(worker, "native_ticks", 0),
                             bitwise_equal_ticks=getattr(worker, "bitwise_equal", 0),
                             source_sha256_lf={f: source_sha256(ROOT/f) for f in sources}, base_plan_sha256_lf=source_sha256(STUDY),
                             factory_plan_sha256_lf=source_sha256(FACTORY_PLAN),
                             artifact_sha256={f: hashlib.sha256((out/f).read_bytes()).hexdigest() for f in FILES})
            replace_json(out/"combined.json", companion)
            (out/"frames.ndjson").unlink()
            (out/"latest.json").unlink(missing_ok=True)
    return companion


def facts(added, plan):
    return dict(total_mass_g=round(added["total_mass_kg"]*1000, 4), balance_weight_g=round(added["balance_weight_kg"]*1000, 4),
                grip_slide_friction_n=round(added["grip_slide_friction_n"], 6), plan_sha256_lf=source_sha256(plan) if plan else None)


def run_fall(out, policy, step, direction, session=None, plan=None):
    """The loaded fall of the combined study on the balanced scout, backward or forward."""
    study = arm_study(direction)
    world, added = balanced_world(step, mass_g=study["mass_g"])
    record = dict(schema="factory-arm-recovery/1", course="fall", mode=policy, direction=direction,
                  disturbance_torque_world_y_nm=study["disturbance"]["torque_world_y_nm"], **facts(added, plan))
    return _run(out, "combined-" + policy, study, world, step, session, NativeCombinedPhysics, record)


def run_place(out, mass_g, step, session=None, plan=None):
    """The whole factory transfer on the balanced scout: pick up, carry, place and withdraw."""
    study = place_study(mass_g)
    world, added = balanced_world(step, mass_g=mass_g)
    record = dict(schema="factory-arm-place/1", course="place", mode="lever", **facts(added, plan))
    return _run(out, "handling", study, world, step, session, NativePlacePhysics, record)


if __name__ == "__main__":
    import argparse
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("course", choices=("fall", "place"))
    cli.add_argument("--out", type=Path, required=True)
    cli.add_argument("--mode", choices=("lever", "wheels"), default="lever", help="Fall: what the scout does after it rests.")
    cli.add_argument("--direction", choices=tuple(DIRECTIONS), default="back", help="Fall: which way the moment pushes.")
    cli.add_argument("--mass-g", type=int, choices=MASSES_G, default=4, help="Place: the specimen. The fall uses the registered 4 g.")
    cli.add_argument("--step", type=float, choices=(.002, .001, .0005), default=.001)
    cli.add_argument("--plan", type=Path, help="Registered plan whose digest the run records.")
    args = cli.parse_args()
    if args.course == "fall":
        result = run_fall(args.out.resolve(), args.mode, args.step, args.direction, plan=args.plan)
    else:
        result = run_place(args.out.resolve(), args.mass_g, args.step, plan=args.plan)
    print(json.dumps(dict(course=args.course, step_s=args.step, status=result and result["status"], events=result and result["events"],
                          phase_at_end=result and result["phase_at_end"])))
