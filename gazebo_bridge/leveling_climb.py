"""Roll the unchanged suspension and repaired terminal approach up the fixed grade."""
import argparse
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from gazebo_bridge.forklift_trial import digest
from gazebo_bridge.leveling_drive import run as run_drive
from sim.leveling_climb import PLAN, climb_sdf


def run(out,mode,step,approach="distance",axle_reference=None,reference_producer=None):
    if approach!="distance":
        raise ValueError("The registered climb uses the distance approach")
    return run_drive(out,mode,step,approach,axle_reference,reference_producer,
                     world_factory=climb_sdf,
                     terrain_metadata={"terrain":"ascent","terrain_plan_sha256":digest(PLAN)},
                     terrain_sources=("sim/leveling_climb.py","gazebo_bridge/leveling_climb.py"))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode",choices=("locked","active"),required=True)
    parser.add_argument("--step",type=float,choices=(.001,.002),required=True)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    run(args.out,args.mode,args.step)
