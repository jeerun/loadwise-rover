"""Repeat pick-and-place with a bounded chassis withdrawal after both wrists open."""
import argparse
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from gazebo_bridge.scout_place_trial import targets, ease, trial

PLAN=ROOT/"results/scout-place-retreat/plan.json"


def retreat_targets(t,plan,h,case):
    phase,reach,grip,height,x,v=targets(t,plan,h,case)
    retreat=plan["retreat"]
    s,ds=ease(t,retreat["start_s"],retreat["end_s"])
    return phase,reach,grip,height,x-retreat["distance_m"]*s,v-retreat["distance_m"]*ds


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--case",choices=("both","open"),required=True);cli.add_argument("--step",choices=(.001,.002),type=float,required=True)
    cli.add_argument("--out",type=Path,required=True)
    args=cli.parse_args()
    trial(args.out,args.case,args.step,PLAN,retreat_targets,("gazebo_bridge/scout_retreat_trial.py",))
