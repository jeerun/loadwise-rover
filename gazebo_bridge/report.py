"""Render a Gazebo comparison from one set of independently executed mission records."""
import argparse
import json
from pathlib import Path


def report(folder):
    rows = []
    for path in sorted(folder.glob("*/mission.json")):
        run = json.loads(path.read_text())
        end = run["final"]
        outcome = ("rollover" if end["rollover"] else "line crossing" if end["line_crossing"]
                   else "completed" if end["complete"] else "timeout")
        rows.append((run["physics_step_s"], run["profile"], run["policy"], outcome, end["time_s"],
                     run["max_wheel_gap_m"], run["min_margin_m"], run["max_roll_deg"], path))
    if not rows:
        raise SystemExit("No mission.json records found")
    lines = ["# Gazebo load-change experiment", "", "Each row is a separate finite-torque simulation. "
             "Time is measured from the end of settling. Failed runs show their termination time. "
             "Gap is the maximum wheel-to-floor separation sampled at 50 Hz. "
             "The analytical margin uses acceleration estimated from successive body-velocity observations.", "",
             "| Step (ms) | Load | Policy | Outcome | Time (s) | Peak gap (mm) | Min. analytical margin (m) | Peak roll (°) | Evidence |",
             "|---:|---|---|---|---:|---:|---:|---:|---|"]
    for dt, load, mode, outcome, t, gap, margin, roll, path in sorted(rows):
        lines.append(f"| {dt*1000:g} | {load} | {mode} | {outcome} | {t:.2f} | {1000*gap:.3f} | "
                     f"{margin:.3f} | {roll:.3f} | [run]({path.relative_to(folder).as_posix()}) |")
    return "\n".join(lines)+"\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    (args.folder/"report.md").write_text(report(args.folder), encoding="utf-8")
