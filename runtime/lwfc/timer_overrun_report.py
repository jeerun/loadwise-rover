"""Tabulate the timer overruns of every LWFC run folder, to tell a cell's own stall from a guest-wide one.

    python runtime/lwfc/timer_overrun_report.py                    # results/lwfc/shift-*/
    python runtime/lwfc/timer_overrun_report.py results/lwfc-x/*/  # other run folders
    python runtime/lwfc/timer_overrun_report.py --json

Reads each run's controller/super.ndjson and takes the last STATS or STOP line of every cell and of lwfc_traffic
(cumulative per process incarnation; a killed process's figures end at its last STATS line). For each run it prints:
  cell_overruns   overruns of the three 20 ms cell timers (interval > 1.5 periods)
  cell_work_max   the longest work of one cell release, in us (the cell's own code)
  spread          (max - min) / max of the three cells' overruns: near 0 means the cells lost releases together
  traffic         lwfc_traffic's overruns and maximum 50 ms interval, in us
  verdict         guest-wide: every cell has >= 100 overruns, spread <= 0.2 and work_max < 25% of the period (5 ms, far below the
                  ~60 ms gaps), so the releases were lost while no cell was running its own code; cell: one cell >= 100 and the others not;
                  normal otherwise.
This reads recorded figures; it does not establish a cause. docs/CELL_TIMER_INVESTIGATION.md says how to confirm one.
"""
import argparse
import glob
import gzip
import json
import os
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
LINE = re.compile(r"LWFC1 (CELL|TRAFFIC) \d+ (STATS|STOP) (\S+) (\d+) (\S+)")
CELL_PERIOD_US = 20000
THRESHOLD = 100


def read_lines(run_dir):
    for name, opener in (("super.ndjson", open), ("super.ndjson.gz", gzip.open)):
        path = os.path.join(run_dir, "controller", name)
        if os.path.exists(path):
            with opener(path, "rt", encoding="utf-8") as f:
                for raw in f:
                    if raw.strip():
                        yield json.loads(raw)["line"]
            return


def run_figures(run_dir):
    """{name: {pid: detail}} from the last STATS/STOP line of each process incarnation."""
    last = {}
    for text in read_lines(run_dir):
        m = LINE.match(text)
        if m:
            kv = dict(x.split("=", 1) for x in m.group(5).split(",") if "=" in x)
            last[(m.group(3), m.group(4))] = kv
    cells, traffic = {}, None
    for (name, _pid), kv in last.items():
        if name.startswith("lwfc_cell."):
            cell = name.split(".", 1)[1]
            prev = cells.get(cell, (0, 0))
            cells[cell] = (prev[0] + int(kv.get("overruns", 0)), max(prev[1], int(kv.get("work_max_us", 0))))
        elif name == "lwfc_traffic":
            o, m = int(kv.get("overruns", 0)), int(kv.get("max_us", 0))
            traffic = (o, m) if traffic is None else (traffic[0] + o, max(traffic[1], m))
    return cells, traffic


def verdict(cells):
    if len(cells) < 3:
        return "incomplete"
    ov = [o for o, _ in cells.values()]
    work = max(w for _, w in cells.values())
    spread = (max(ov) - min(ov)) / max(ov) if max(ov) else 0.0
    if min(ov) >= THRESHOLD and spread <= 0.2 and work < CELL_PERIOD_US // 4:
        return "guest-wide"
    if max(ov) >= THRESHOLD:
        return "cell"
    return "normal"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("runs", nargs="*")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    runs = args.runs or sorted(glob.glob(str(ROOT / "results/lwfc/shift-*/")))
    out = []
    for run in runs:
        cells, traffic = run_figures(run)
        if not cells:
            continue
        ov = [cells[c][0] for c in sorted(cells)]
        spread = (max(ov) - min(ov)) / max(ov) if max(ov) else 0.0
        out.append(dict(run=os.path.basename(run.rstrip("/")), cell_overruns=dict(zip(sorted(cells), ov)),
                        cell_work_max_us=max(w for _, w in cells.values()), spread=round(spread, 3),
                        traffic_overruns=traffic[0] if traffic else None, traffic_max_us=traffic[1] if traffic else None,
                        verdict=verdict(cells)))
    if args.json:
        json.dump(out, sys.stdout, indent=1)
        print()
        return 0
    print("%-46s %-18s %9s %6s %16s  %s" % ("run", "cell_overruns", "work_max", "spread", "traffic(ovr,max)", "verdict"))
    for r in out:
        print("%-46s %-18s %9d %6.2f %16s  %s" % (r["run"], "/".join(map(str, r["cell_overruns"].values())),
              r["cell_work_max_us"], r["spread"], "%s,%s" % (r["traffic_overruns"], r["traffic_max_us"]), r["verdict"]))
    counts = {}
    for r in out:
        counts[r["verdict"]] = counts.get(r["verdict"], 0) + 1
    print("verdicts:", ", ".join("%s %d" % kv for kv in sorted(counts.items())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
