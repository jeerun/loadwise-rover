"""Run and characterize the two preregistered independent nominal boundary repeats."""
import argparse
import csv
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from gazebo_bridge.endurance_campaign import native_target
from gazebo_bridge.native_campaign import ensure, trial, write_json
from runtime.takeover_qnx import safe_error
from scripts.provenance import source_sha256

PLAN=ROOT/"results/endurance-v2/nominal-repeat-plan.json"


def evaluate(folder, primary, placement):
    plan=json.loads(PLAN.read_bytes())
    case=plan["cases"][placement]
    old=json.loads((primary/"mission.json").read_bytes())
    new=json.loads((folder/"mission.json").read_bytes())
    receipt=json.loads((folder/"native.json").read_bytes())
    ensure(old["run_id"]==case["source_run"] and new["model_sha256"]==old["model_sha256"]==plan["model_sha256"],
           "Different primary run or vehicle model")
    with (folder/"trace.csv").open(newline="") as stream:
        rows=list(csv.DictReader(stream))
    terminal=rows[-1]
    if placement=="raised_offset":
        delta=abs(old["terminal"]["time_s"]-new["terminal"]["time_s"])
        gap=abs(old["max_wheel_gap_m"]-new["max_wheel_gap_m"])
        tests=dict(rollover=new["outcome"]=="rollover",live_nominal_approval=terminal["reason"]=="NOMINAL" and
                   float(terminal["target_mps"])>0 and float(terminal["lease_remaining_ms"])>0,
                   time_tolerance=delta<=case["time_difference_s"],gap_tolerance=gap<=case["max_gap_difference_m"])
    else:
        tests=dict(timeout=new["outcome"]=="timeout",moving_latch=any(r["reason"]=="HOST_REARM" and
                   float(r["speed_mps"])>case["moving_threshold_mps"] for r in rows),
                   terminal_disarmed=terminal["reason"]=="HOST_REARM",
                   stopped=float(terminal["speed_mps"])<=case["terminal_speed_mps"])
    audit=receipt.get("packet_audit",{})
    ensure(audit.get("complete_stream") and not audit.get("mismatched_sample_ticks") and
           audit["positive_target_samples_joined"]>0, "Missing native packet attribution")
    result=dict(schema="loadwise-endurance-nominal-repeat/1",model_sha256=plan["model_sha256"],
                plan_sha256_lf=source_sha256(PLAN),primary_run=old["run_id"],run_id=new["run_id"],
                primary_outcome=old["outcome"],repeated_outcome=new["outcome"],physical_step_s=new["step_s"],
                duration_s=new["terminal"]["time_s"],max_wheel_gap_m=new["max_wheel_gap_m"],
                max_abs_roll_deg=new["max_roll_deg"],governor_commands_joined=audit["positive_target_samples_joined"],
                achieved_sim_to_wall=new["physics_step_pacing"]["achieved_sim_to_wall"],
                source_reason_counts=new["reasons"],native_integration=receipt["status"],checks=tests,
                reproduced=all(tests.values()))
    write_json(folder/"predicate.json",result)
    print(placement, new["outcome"], tests, flush=True)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--owner-config",type=Path,required=True)
    ap.add_argument("--deployment",type=Path,required=True)
    ap.add_argument("--proof",type=Path,default=ROOT/"results/native-recheck-20261124/proof02/proof.json")
    ap.add_argument("--out",type=Path,required=True)
    ap.add_argument("--primary",type=Path,default=ROOT/"results/endurance-v2/native")
    ap.add_argument("--profile",choices=("raised_offset","raised_centered"),required=True)
    args=ap.parse_args()
    plan=json.loads(PLAN.read_bytes())
    target,build=native_target(args)
    ensure(plan["model_sha256"]==build["model_sha256"],"Repeat plan has a stale physical model")
    args.policy="nominal"
    args.scenario="mission"
    args.capture_poses=True
    args.out=args.out/(args.profile+"-nominal-fine")
    try:
        trial(args,target=target,model_id="endurance-v2",step_s=plan["repeated_step_s"],build_proof=build)
    finally:
        if (args.out/"mission.json").exists():
            evaluate(args.out,args.primary/(args.profile+"-nominal"),args.profile)


if __name__=="__main__":
    try:
        main()
    except Exception as exc:
        sys.exit(safe_error(exc))
