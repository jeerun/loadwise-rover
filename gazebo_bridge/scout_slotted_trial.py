"""Retain the reverse withdrawal and raise open hands away from a slotted receiver."""
import argparse
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from gazebo_bridge.scout_place_trial import ease, trial
from gazebo_bridge.scout_retreat_trial import retreat_targets
from sim.scout_place_slotted import PLAN, slotted_world


def escape_targets(t,plan,h,case):
    phase,reach,grip,height,x,v=retreat_targets(t,plan,h,case)
    motion=plan["empty_hand_escape"]
    up,_=ease(t,motion["begin_s"],motion["full_height_s"])
    down,_=ease(t,motion["lower_from_s"],motion["end_s"])
    return phase,reach,grip,height+motion["raise_m"]*up*(1.-down),x,v


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--case",choices=("both","open"),required=True);cli.add_argument("--step",choices=(.001,.002),type=float,required=True)
    cli.add_argument("--out",type=Path,required=True);a=cli.parse_args()
    trial(a.out,a.case,a.step,PLAN,escape_targets,("sim/scout_place_slotted.py","gazebo_bridge/scout_slotted_trial.py",
          "gazebo_bridge/scout_retreat_trial.py"),world_factory=slotted_world)
