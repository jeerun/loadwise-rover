"""Tabulate rt_latency result files (one JSON object per line, as run_matrix.sh writes them).

    python bench/rt_latency/report.py results/rt-latency/<session>/idle.ndjson results/rt-latency/<session>/busy.ndjson
    python bench/rt_latency/report.py --check results/rt-latency/<session>

Prints one Markdown row per condition: the timer's wake latency (how late the SCHED_FIFO thread woke after its absolute
deadline) and the MsgSend round trip, as the benchmark recorded them. It reads recorded figures only.

--check FOLDER also requires every *.ndjson line of the folder to be a complete record (real-time scheduling obtained,
the MsgSend part without an error, samples in both parts), idle.ndjson and busy.ndjson to hold the six conditions of
run_matrix.sh, and prints the table that the folder's README quotes.
"""
import argparse
import json
from pathlib import Path
import sys

CONDITIONS = [(load, period) for load in (0, 2, 4) for period in (1000, 20000)]


def records(path):
    rows = []
    for number, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        if line.strip():
            try:
                rows.append(json.loads(line))
            except ValueError as error:
                raise SystemExit("%s line %d is not JSON: %s" % (path, number, error))
    return rows


def label(record):
    return dict(item.split("=", 1) for item in record["label"].split(",") if "=" in item)


def problems(path, rows, matrix):
    found = []
    seen = [(r.get("load_threads"), r.get("period_us")) for r in rows]
    if matrix and seen != CONDITIONS:
        found.append("%s: conditions %s, expected run_matrix.sh's %s" % (path, seen, CONDITIONS))
    if not rows:
        found.append("%s: no record" % path)
    for r in rows:
        where = "%s %s" % (path, r.get("label"))
        tag = label(r)
        if r.get("os") != "QNX":
            found.append(where + ": not a QNX run")
        if tag.get("load") != str(r.get("load_threads")) or tag.get("period_us") != str(r.get("period_us")):
            found.append(where + ": the label and the recorded condition differ")
        timer, ipc = r.get("timer", {}), r.get("ipc", {})
        if not timer.get("realtime") or not ipc.get("realtime"):
            found.append(where + ": SCHED_FIFO was not obtained")
        if not ipc.get("ok") or ipc.get("error"):
            found.append(where + ": the MsgSend part reported an error")
        if not timer.get("wake_latency", {}).get("samples") or not ipc.get("msgsend_round_trip", {}).get("samples"):
            found.append(where + ": no samples")
    return found


def ms(value_us):
    return "%.3f" % (value_us / 1000.0)


def table_of(named):
    """The Markdown table of [(file stem, records)]."""
    lines = ["| Host | Load threads | Period | Wake latency p50 / p99 / p99.9 / max (ms) | Late by more than a period | "
             "`MsgSend` round trip p50 / p99 / p99.9 / max (µs) |",
             "| --- | --- | --- | --- | --- | --- |"]
    for stem, rows in named:
        for r in rows:
            w, m = r["timer"]["wake_latency"], r["ipc"]["msgsend_round_trip"]
            lines.append("| %s | %d | %s ms | %s / %s / %s / %s | %d of %d | %.1f / %.1f / %.1f / %.1f |" % (
                label(r).get("host", "?") + ("" if stem in ("idle", "busy") else " (%s)" % stem), r["load_threads"],
                ("%g" % (r["period_us"] / 1000.0)),
                ms(w["p50_us"]), ms(w["p99_us"]), ms(w["p999_us"]), ms(w["max_us"]), r["timer"]["overruns"], w["samples"],
                m["p50_us"], m["p99_us"], m["p999_us"], m["max_us"]))
    return "\n".join(lines)


def order(stem):
    """idle, busy, then the other result files by name."""
    return (("idle", "busy").index(stem) if stem in ("idle", "busy") else 2, stem)


def table(files):
    return table_of([(Path(path).stem, records(path)) for path in files])


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("files", nargs="*", type=Path)
    parser.add_argument("--check", type=Path, metavar="FOLDER")
    args = parser.parse_args()
    files = list(args.files)
    if args.check:
        files = sorted(args.check.glob("*.ndjson"), key=lambda p: order(p.stem))
        if not files:
            raise SystemExit("no *.ndjson in %s" % args.check)
        found = [p for path in files for p in problems(path.name, records(path), path.stem in ("idle", "busy"))]
        for state in ("idle", "busy"):
            if not (args.check / (state + ".ndjson")).is_file():
                found.append("no %s.ndjson" % state)
        for p in found:
            print("FAIL", p)
        if found:
            return 1
    if not files:
        parser.error("give result files or --check FOLDER")
    print(table(files))
    return 0


if __name__ == "__main__":
    sys.exit(main())
