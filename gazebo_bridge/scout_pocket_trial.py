"""Seat the two compact wrists, carry forward, open over the receiver and back out."""
import argparse
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from gazebo_bridge.scout_place_trial import ease,trial
from gazebo_bridge.scout_retreat_trial import retreat_targets
from sim.scout_place_pocket import PLAN,pocket_world


def pocket_targets(t,plan,h,case):
    phase,_,_,_,x,v=retreat_targets(t,plan,h,case)
    a=plan["times_s"];route=plan["pocket"];lift=plan["carriage"]
    first,_=ease(t,a["raise"],a["reach"]);rise,_=ease(t,a["lift"],a["lift_end"]);down,_=ease(t,a["lower"],a["lower_end"])
    clear,_=ease(t,route["open_clear_start_s"],route["open_clear_end_s"]);fold,_=ease(t,route["fold_start_s"],route["fold_end_s"])
    height=(first*lift["level_m"]+rise*lift["lift_m"]-down*(lift["level_m"]+lift["lift_m"]-route["landing_target_height_m"])+clear*route["open_height_gain_m"])*(1-fold)
    extend,_=ease(t,a["reach"],a["grasp"]-.25)
    back,_=ease(t,route["retract_start_s"],route["retract_end_s"])
    grip,_=ease(t,a["grasp"],a["grasp"]+route["closing_s"])
    open_wrist,_=ease(t,a["release"],a["release"]+.22)
    closure=route["closure_target_m"]*grip*(1.-open_wrist) if case=="both" else 0.
    return phase,route["aligned_reach_m"]*extend*(1-back),closure,height,x,v


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--case",choices=("both","open"),required=True);cli.add_argument("--step",type=float,choices=(.001,.002),required=True)
    cli.add_argument("--out",type=Path,required=True);a=cli.parse_args()
    trial(a.out,a.case,a.step,PLAN,pocket_targets,("sim/scout_place_slotted.py","sim/scout_place_pocket.py",
        "gazebo_bridge/scout_pocket_trial.py","gazebo_bridge/scout_retreat_trial.py"),world_factory=pocket_world)
