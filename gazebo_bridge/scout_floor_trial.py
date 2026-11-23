"""Run the original dispatch balance law across registered floor obstacles and retain solver packets."""
import argparse
import json
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gazebo_bridge.balance_dispatch import PLAN
from gazebo_bridge.balance_trial import trial
from gazebo_bridge.crossing_contacts import ContactRecorder
from gazebo_bridge.forklift_trial import digest, gz, pose_vector, write_json
from sim.scout_floor_course import course_world

COURSE = ROOT/"results/scout-floor-course/plan.json"


def run(out, case, step):
    world_bytes = course_world(step, case == "obstacles")
    mother = None
    def observe(ecm, poses, row):
        nonlocal mother
        if mother is None:
            world = gz.World(gz.world_entity(ecm))
            carrier = gz.Model(world.model_by_name(ecm, "rover"))
            mother = gz.Link(carrier.link_by_name(ecm, "base"))
        row.update({"mother_"+key: value for key, value in zip(
            ("x", "y", "z", "qx", "qy", "qz", "qw"), pose_vector(mother, ecm))})

    recorder = ContactRecorder()
    trial(out, "active", step, study_plan=PLAN, world=world_bytes, observer=observe,
          additional_sources=("gazebo_bridge/scout_floor_trial.py", "sim/scout_floor_course.py",
                              "gazebo_bridge/crossing_contacts.py"))
    with tempfile.TemporaryDirectory(prefix="loadwise-floor-contact-") as scratch:
        journal = recorder.finish(Path(scratch))
        name = "contact-packets.json.gz"
        (out/name).write_bytes((Path(scratch)/name).read_bytes())
    mission = json.loads((out/"mission.json").read_bytes())
    mission.update(floor_case=case, contact_messages=journal["message_count"], course_plan_sha256=digest(COURSE))
    mission["artifact_sha256"][name] = digest(out/name)
    write_json(out/"mission.json", mission)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=("flat", "obstacles"), required=True)
    parser.add_argument("--step", type=float, choices=(.001, .002), required=True)
    parser.add_argument("--out", type=Path, required=True, help="New output directory")
    args = parser.parse_args()
    run(args.out, args.case, args.step)

