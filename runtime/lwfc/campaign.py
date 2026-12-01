"""Run the LWFC liveness campaign of tests/lwfc/test_lwfc.cpp in parallel and sum its results.

Each job runs `build/lwfc-host/test_lwfc --campaign <seed0> <count> <variant>` on its own block of seeds (host build,
simulated time; not QNX evidence). Variant -1 draws each stream's fault mix from its seed (orders with or without
conveyor pickups, traffic restarts, aisle closures, ESTOP/RESUME, a silent vehicle, a door obstruction, a cell fault
input, a cell process restart, breaches to a free node and into a lease); -2 adds breaches into a lease that nobody
clears, which may end documented as an occupancy conflict; 0 and 1 are the fault-free generators without and with
conveyor pickups. Every stream must complete, or end documented, with no safety violation.

  python runtime/lwfc/campaign.py --seed0 1000001 --count 16000 --variant -1 --jobs 16 --out build/lwfc-campaign/mixed

The summary sums the counters of every job's CAMPAIGN line and takes the maximum of its maxima (and the minimum disc
gap); the per-job logs and the summary are written to --out. Exit status 1 when any stream failed or was unsafe.
Python 3.12 standard library only.
"""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
EXE = ROOT / "build/lwfc-host" / ("test_lwfc.exe" if os.name == "nt" else "test_lwfc")
MAXIMA = ("max_still_ms", "max_still_completed_ms", "max_no_completion_ms")


def parse(line):
    out = {}
    for key, value in re.findall(r"(\w+)=(\S+)", line):
        out[key] = value
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seed0", type=int, required=True)
    ap.add_argument("--count", type=int, required=True)
    ap.add_argument("--variant", type=int, default=-1)
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    ap.add_argument("--out", required=True, help="folder for the job logs and summary.json")
    args = ap.parse_args()
    if not EXE.is_file():
        raise SystemExit("campaign: %s is missing; run python runtime/lwfc/build_lwfc.py --host" % EXE.relative_to(ROOT))
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    jobs = min(args.jobs, args.count)
    per, extra = divmod(args.count, jobs)
    procs, seed = [], args.seed0
    start = time.monotonic()
    for j in range(jobs):
        n = per + (1 if j < extra else 0)
        log = out / ("job%02d.log" % j)
        argv = [str(EXE), "--campaign", str(seed), str(n), str(args.variant)]
        sink = open(log, "w", encoding="utf-8")
        procs.append((argv, log, sink, subprocess.Popen(argv, stdout=sink, stderr=subprocess.STDOUT)))
        seed += n
    summary = dict(seed0=args.seed0, count=args.count, variant=args.variant, jobs=jobs, executable=EXE.relative_to(ROOT).as_posix(),
                   note="host build, simulated time; not QNX evidence", job_commands=[], failed_lines=[], documented_lines=[])
    totals, maxima, minima, exits = {}, {}, {}, []
    for argv, log, sink, p in procs:
        exits.append(p.wait())
        sink.close()
        summary["job_commands"].append(" ".join([Path(argv[0]).name] + argv[1:]))
        text = log.read_text(encoding="utf-8")
        summary["failed_lines"] += [l for l in text.splitlines() if l.startswith("FAILED ")]
        summary["documented_lines"] += [l for l in text.splitlines() if l.startswith("DOCUMENTED ")]
        line = [l for l in text.splitlines() if l.startswith("CAMPAIGN ")]
        if not line:
            raise SystemExit("campaign: no summary line in %s (exit %d)" % (log, exits[-1]))
        f = parse(line[-1])
        for key, value in f.items():
            if key in ("seed0", "count", "variant"):
                continue
            if key in MAXIMA:
                if int(value) >= maxima.get(key, (-1, ""))[0]:
                    maxima[key] = (int(value), f.get(key.replace("_ms", "_stream"), ""))
            elif key == "min_disc_gap_m":
                minima[key] = min(minima.get(key, 1e9), float(value))
            elif re.fullmatch(r"-?\d+", value):
                totals[key] = totals.get(key, 0) + int(value)
    summary.update(totals)
    for key, (value, stream) in maxima.items():
        summary[key] = value
        summary[key.replace("_ms", "_stream")] = stream
    summary.update(minima)
    summary["job_exit_codes"] = exits
    summary["wall_s"] = round(time.monotonic() - start, 1)
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8", newline="\n")
    keys = ("streams", "complete", "documented", "failed", "unsafe_streams", "max_still_ms", "max_still_stream", "max_still_completed_ms",
            "max_still_completed_stream", "max_no_completion_ms",
            "max_no_completion_stream", "min_disc_gap_m", "streams_with_recovery", "recovery_enter", "evict_stuck", "cycle_stuck",
            "occupancy_conflict", "detour_cancel", "wall_s")
    print("CAMPAIGN " + " ".join("%s=%s" % (k, summary.get(k)) for k in keys))
    print("summary", (out / "summary.json").as_posix())
    return 1 if summary.get("failed", 0) or summary.get("unsafe_streams", 0) or any(exits) else 0


if __name__ == "__main__":
    sys.exit(main())
