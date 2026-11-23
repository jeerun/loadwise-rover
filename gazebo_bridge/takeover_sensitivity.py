"""Repeat just three frozen physical takeover times at 1 ms, using the original trial law."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from gazebo_bridge import takeover_trial as primary
from scripts.provenance import source_sha256

PLAN=ROOT/"results/takeover/sensitivity_1ms/plan.json"


def worker(out,tick,binary,plan):
    # Each worker is a fresh process. The primary source, C++ law, 20 ms sample,
    # 80 ms queue, contact solver, wheel servos and classifiers are reused unchanged.
    primary.STEP=plan["physics_step_s"]
    primary.STRIDE=round(plan["control_step_s"]/primary.STEP)
    primary.SETTLE_STEPS=round(plan["settle_s"]/primary.STEP)
    out.mkdir(parents=True,exist_ok=False)
    with subprocess.Popen([str(binary.resolve())],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,bufsize=1) as proc:
        def exchange(line):
            proc.stdin.write(line+"\n")
            proc.stdin.flush()
            return proc.stdout.readline()
        trial=primary.run_trial(out,tick,exchange,producer="host-cpp-lockstep",keep_poses=False,
                                controller_sha256=primary.digest(binary))
        proc.stdin.close()
    if proc.returncode:
        raise RuntimeError("Host controller failed")
    print(tick,trial["outcome"],trial["terminal_s"])


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out",type=Path,required=True)
    ap.add_argument("--binary",type=Path,required=True)
    ap.add_argument("--primary",type=Path,default=ROOT/"results/takeover")
    ap.add_argument("--tick",type=int,help=argparse.SUPPRESS)
    args=ap.parse_args()
    plan=json.loads(PLAN.read_bytes())
    if args.tick is not None:
        if args.tick not in plan["ticks"]:
            ap.error("Undeclared sensitivity tick")
        worker(args.out,args.tick,args.binary,plan)
        return
    args.out.mkdir(parents=True,exist_ok=True)
    if any((args.out/f"k{k:03}").exists() for k in plan["ticks"]) or (args.out/"sensitivity.json").exists():
        ap.error("Choose an unused sensitivity experiment folder")
    if (args.out/"plan.json").resolve()!=PLAN:
        if (args.out/"plan.json").exists():
            ap.error("A plan already exists in that folder")
        (args.out/"plan.json").write_bytes(PLAN.read_bytes())
    report=dict(schema="loadwise-takeover-sensitivity/1",started_utc=datetime.now(timezone.utc).isoformat(),
                plan_sha256=primary.digest(PLAN),script_sha256_lf=source_sha256(Path(__file__)),comparisons=[])
    for k in plan["ticks"]:
        sub=f"k{k:03}"
        original=json.loads((args.primary/"grid"/sub/"mission.json").read_bytes())
        if original["host_controller_sha256"]!=primary.digest(args.binary):
            raise ValueError("Use the same host governor executable as the primary trial")
        subprocess.run([sys.executable,__file__,"--out",str(args.out/sub),"--binary",str(args.binary),"--tick",str(k)],
                       check=True,timeout=90)
        actual=json.loads((args.out/sub/"mission.json").read_bytes())
        # Remove only the deliberate integration timestep from each SDF before comparison.
        import xml.etree.ElementTree as ET
        from hashlib import sha256
        normalized=[]
        for path in (args.primary/"grid"/sub/"world.sdf",args.out/sub/"world.sdf"):
            world=ET.fromstring(path.read_bytes())
            world.find("./world/physics/max_step_size").text="STEP"
            normalized.append(sha256(ET.tostring(world)).hexdigest())
        if normalized[0]!=normalized[1] or original["control_step_s"]!=actual["control_step_s"]:
            raise ValueError("World or control parameters changed beyond the declared physics timestep")
        def facts(record):
            end=record["terminal"]
            return dict(outcome=record["outcome"],terminal_s=record["terminal_s"],clearance_m=end["clearance_m"],
                        cross_track_m=end["cross_track_m"],speed_mps=end["speed_mps"],max_tilt_deg=record["max_tilt_deg"],
                        max_wheel_gap_m=record["max_wheel_gap_m"],min_margin_m=record["min_margin_m"])
        report["comparisons"].append(dict(activation_tick=k,activation_s=k*primary.DT,
              primary_2ms=facts(original),secondary_1ms=facts(actual),unchanged_outcome=original["outcome"]==actual["outcome"],
              normalized_world_sha256=normalized[0],secondary_mission_sha256=primary.digest(args.out/sub/"mission.json")))
    report["all_three_classifications_retained"]=all(r["unchanged_outcome"] for r in report["comparisons"])
    report["ended_utc"]=datetime.now(timezone.utc).isoformat()
    primary.write_json(args.out/"sensitivity.json",report)


if __name__=="__main__":
    main()
