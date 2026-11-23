"""Run the predeclared visibility grid or independently rebuild its results from the journals."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gazebo_bridge.check_crossing import DATA, digest, inspect, read_json, require


def experiment(run, out):
    grid = read_json(DATA / "search-plan.json")
    require(grid["reserve_m"] == .120, "Unsupported reserve predicate")
    gaps = sorted(grid["reveal_gap_m"])
    study = []
    def measure(gap, folder, dt, launch=True):
        if run and launch and not folder.exists():
            result=subprocess.run([sys.executable, "gazebo_bridge/crossing_trial.py", "--scenario", "late",
                                   "--reveal-gap", str(gap), "--step", str(dt), "--out", str(folder)],
                                  cwd=ROOT, text=True, capture_output=True)
            if result.returncode:
                raise RuntimeError(f"Gazebo trial exited {result.returncode} in {folder.name}: {result.stderr[-400:]}")
        findings = inspect(folder)
        mission = read_json(folder / "mission.json")
        require(findings["native_reply_count"] is None and mission["reveal_gap_m"] == gap and
                mission["step_s"] == dt, "Selection differs from the declared host experiment")
        return dict(folder=folder.relative_to(ROOT).as_posix(), mission_sha256=digest(folder/"mission.json"),
                    reveal_gap_m=gap, **findings)
    for i, gap in enumerate(gaps):
        folder = DATA/("host-late-2ms" if i == 0 else "host-yield-2ms") if i in (0,len(gaps)-1) else out/f"gap-{round(100*gap):03d}cm"
        study.append(measure(gap, folder, grid["physics_step_s"], launch=i not in (0,len(gaps)-1)))
    failures = [case for case in study if case["breached_reserve"]]
    retained = max(failures, key=lambda case: case["reveal_gap_m"]) if failures else None
    repeat = []
    if retained:
        for step in (.002,.001):
            repeat.append(measure(retained["reveal_gap_m"], out/f"retained-{round(step*1000)}ms", step))
    return dict(schema="loadwise-crossing-visibility-results/1", plan_sha256=digest(DATA/"search-plan.json"),
                trials=study, retained_reveal_gap_m=retained["reveal_gap_m"] if retained else None,
                independent_replays=repeat)


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--run",action="store_true",help="Execute missing grid configurations in the locked Gazebo Python environment.")
    mode.add_argument("--check",action="store_true",help="Recompute the evidence using only the Python standard library.")
    parser.add_argument("--out",type=Path,default=DATA/"search")
    args=parser.parse_args()
    statement=experiment(args.run,args.out.resolve())
    result=args.out/"search.json"
    if args.check or result.exists():
        require(statement==read_json(result), "Reconstructed visibility grid differs from saved report")
    else:
        result.write_bytes((json.dumps(statement,indent=2,allow_nan=False)+"\n").encode())
    print(f"Visibility grid: {len(statement['trials'])} configurations; retained reveal distance {statement['retained_reveal_gap_m']} m")
