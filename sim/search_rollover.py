"""Search, reduce and replay a measured Gazebo rollover under finite wheel torques."""
import argparse
import hashlib
import itertools
import json
import platform
import subprocess
import sys
from pathlib import Path

from parameters import HERE, PROFILES, SPEC

PREDICATE = "post_settle_abs_roll_or_pitch_at_least_60_deg"
SPEEDS = (1.2, 2.0, 2.8)
SOURCES = ("motion_trials.py", "gazebo_world.py", "parameters.py", "profiles.json", "search_rollover.py")


def hashes():
    return {name:hashlib.sha256((HERE/name).read_bytes()).hexdigest() for name in SOURCES}


def case_spec(profile, speed):
    return dict(version=1, profile=profile, speed_mps=speed, radius_m=1.6, dt_s=0.001,
                sim_duration_s=5.6, drive_start_s=0.7, brake_onset_s=3.8, steer_damping_nm_s_per_rad=0.09,
                predicate=PREDICATE, input_sha256=hashes(), engine="Gazebo Sim 8 / DART")


def evaluate(spec, directory):
    # Reuse the independent calibrated torque-based simulator in its own process.
    from motion_trials import CASES, trial
    import csv

    if spec["input_sha256"]!=hashes():
        raise ValueError("Case source hashes differ; replay from the recorded source revision and byte inventory.")
    profile=spec["profile"]
    speed=spec["speed_mps"]
    if profile not in PROFILES or not isinstance(speed,(int,float)) or not 0.8<=speed<=2.8:
        raise ValueError("Case outside the admitted rigid-profile/speed domain")
    if spec!=case_spec(profile,speed):
        raise ValueError("Unsupported change in published case configuration")
    CASES["challenge"]=(speed,1/spec["radius_m"])
    trial(profile,spec["dt_s"],"challenge",directory,spec["steer_damping_nm_s_per_rad"])
    stem=f"{profile}_challenge_{spec['dt_s']:g}"
    with (directory/(stem+".csv")).open(newline="") as stream:
        rows=[r for r in csv.DictReader(stream) if float(r["time_s"])>=spec["drive_start_s"]]
    failures=[r for r in rows if max(abs(float(r["roll_deg"])),abs(float(r["pitch_deg"])))>=60]
    metrics=json.loads((directory/(stem+".json")).read_text())
    record=dict(case=spec, predicate=PREDICATE, failed=bool(failures),
                first_failure_s=float(failures[0]["time_s"]) if failures else None,
                peak_roll_deg=metrics["max_roll_deg"],peak_pitch_deg=metrics["max_pitch_deg"],
                contact_loss=metrics["contact_loss"],max_wheel_gap_m=metrics["post_settle_wheel_gap_m"],
                trace=stem+".csv",trace_sha256=hashlib.sha256((directory/(stem+".csv")).read_bytes()).hexdigest())
    (directory/"evaluation.json").write_text(json.dumps(record,indent=2)+"\n")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--replay",type=Path,help="Previously exported complete case.json or reduced_case.json")
    parser.add_argument("--evaluate",type=Path,help=argparse.SUPPRESS)
    args=parser.parse_args()
    if args.evaluate:
        evaluate(json.loads(args.evaluate.read_text()),args.out)
        return
    args.out.mkdir(parents=True,exist_ok=True)
    if any(args.out.iterdir()):
        parser.error("Choose a new empty output folder")
    records=[]
    def run(spec,phase):
        key=f"trial_{len(records):02d}"
        directory=args.out/key
        directory.mkdir()
        case_path=directory/"case.json"
        case_path.write_text(json.dumps(spec,indent=2)+"\n")
        subprocess.run([sys.executable,__file__,"--evaluate",str(case_path),"--out",str(directory)],check=True)
        result=json.loads((directory/"evaluation.json").read_text())
        records.append(dict(id=key,phase=phase,profile=spec["profile"],speed_mps=spec["speed_mps"],
                            failed=result["failed"],first_failure_s=result["first_failure_s"],
                            peak_roll_deg=result["peak_roll_deg"],contact_loss=result["contact_loss"],
                            trace_sha256=result["trace_sha256"],record=key+"/evaluation.json"))
        return records[-1]

    reduced=None
    attempts=[]
    if args.replay:
        replay_spec=json.loads(args.replay.read_text())
        run(replay_spec,"replay")
    else:
        for profile,speed in itertools.product(("low_centered","raised_offset"),SPEEDS):
            run(case_spec(profile,speed),"grid")
        original=next((r for r in records if r["failed"]),None)
        if original:
            # Local speed-only simplification. Each predicate outcome is evaluated physically.
            chosen=original
            lo=0.8
            hi=chosen["speed_mps"]
            for iteration in range(6):
                candidate=lo if iteration==0 else round((lo+hi)/2,4)
                result=run(case_spec(chosen["profile"],candidate),"reduce")
                attempts.append(dict(candidate_mps=candidate,retained=result["failed"],trial=result["id"]))
                if result["failed"]:
                    chosen=result
                    hi=candidate
                else:
                    lo=candidate
                if hi-lo<=0.025:
                    break
            reduced=case_spec(chosen["profile"],chosen["speed_mps"])
            (args.out/"reduced_case.json").write_text(json.dumps(reduced,indent=2)+"\n")

    revision=subprocess.run(["git","rev-parse","HEAD"],cwd=HERE,text=True,capture_output=True).stdout.strip() or None
    output=dict(schema="GUARDIAN-GZ-1",seed=None,experiment="repeatable fixed grid, host Gazebo simulation time",
                source_revision=revision,source_sha256=hashes(),physics_package_lock_sha256=hashlib.sha256((HERE/"gazebo-env/pixi.lock").read_bytes()).hexdigest(),
                python=platform.python_version(),system=platform.system(),predicate=PREDICATE,
                grid=dict(profiles=["low_centered","raised_offset"],speed_mps=SPEEDS,radius_m=1.6,dt_s=0.001),
                budget=dict(grid_runs=6,reduction_trials=6),attempts=attempts,records=records,
                reduced_file="reduced_case.json" if reduced else None)
    (args.out/"campaign.json").write_text(json.dumps(output,indent=2)+"\n")
    lines=["# Gazebo rigid-payload challenge", "",
           "Each trial starts from rest in a fresh world. Rollover requires measured body roll or pitch of at least 60° after settling.",
           "", "| Trial | Phase | Profile | Target m/s | Rollover | First crossing, s | Peak absolute roll, ° |",
           "| --- | --- | --- | ---: | --- | ---: | ---: |"]
    for r in records:
        crossing=f"{r['first_failure_s']:.2f}" if r["failed"] else "—"
        lines.append(f"| {r['id']} | {r['phase']} | {r['profile']} | {r['speed_mps']:.4f} | {r['failed']} | {crossing} | {r['peak_roll_deg']:.2f} |")
    if reduced:
        lines+=["",f"The retained local reduction requests {reduced['speed_mps']:.4f} m/s on the original 1.6 m turn. The grid and six-trial budget do not establish a global threshold."]
    lines+=["","These command-response stress trials exercise the finite-effort plant directly. The route policy comparison has independent results."]
    (args.out/"report.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
    print("\n".join(lines))


if __name__=="__main__":
    main()

