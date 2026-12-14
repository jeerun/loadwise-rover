"""What happens after the close-up ends? Check every pose up to the final stop.

The last pose missing a tire reading measures record coverage. It cannot date
the end of wheel lift. Geometric clearance and vertical forces are separate.
"""

import argparse
import gzip
from hashlib import sha256
import json
import math
from pathlib import Path
from xml.etree import ElementTree

from scripts.check_reach_cargo import BASE, CASES, EXTRA, FILE, REPEAT, floor_geometry, get, need, wheel_packets


AFTER = FILE.with_name("rest.json")
ORDER = ("fl", "fr", "rl", "rr")
NS = 20_000_000
WINDOW = 300  # six seconds from the brake command at 50 Hz


def at_tick(samples):
    indexed = {}
    for time, data in samples:
        tick = round(time*1e9)
        need(tick not in indexed and data and data.keys() <= set(ORDER) and
             all(math.isfinite(v) and v >= -1e-6 for v in data.values()), "Ambiguous tire observation")
        indexed[tick] = data
    return indexed


def series(history, stop, indexed, z, radius):
    """Keep only readings at the exact pose timestamp, including any missing corners."""
    rows = []
    labels = history["link_order"]["rover"]
    need(len(set(labels)) == len(labels), "Repeated link")
    wheels = {w: labels.index("wheel_"+w) for w in ORDER}
    for n, pose in enumerate(history["frames"], 1):
        need(n == pose["seq"] and int(round(pose["time_s"]*1e9)) == n*NS, "Incorrect pose clock")
        if n < stop:
            continue
        truck = pose["poses"]["rover"]
        x, y, _, a, b, c, d = truck[labels.index("base")]
        need(abs(math.hypot(a, b, c, d)-1) < 1e-6, "Nonunit orientation")
        gaps = tuple(1000*(truck[i][2]-z-radius[w]) for w, i in wheels.items())
        need(all(math.isfinite(v) for v in gaps), "Invalid tire height")
        data = indexed.get(n*NS, {})
        rows.append(dict(seq=n, xy=(x, y), gaps=gaps, up=1-2*(a*a+b*b),
                         force=[data.get(w) for w in ORDER]))
    return rows


def mask(row):
    return sum((v is not None) << i for i, v in enumerate(row["force"]))


def coverage(rows):
    partial = [r["seq"] for r in rows if mask(r) != 15]
    first = partial[-1]+1 if partial else rows[0]["seq"]
    return dict(readings=len(rows), partial=len(partial), last_partial=partial[-1] if partial else None,
                all_through_end=first if first <= rows[-1]["seq"] else None)


def rest(rows, gate, weight):
    end = rows[-51:]
    need(len(end) == 51 and (end[0]["seq"], end[-1]["seq"]) == (1600, 1650) and
         gate["rest_window_s"] == 1 and gate["rest_max_horizontal_speed_mps"] == .025,
         "Changed final window")
    need(all(mask(r) == 15 for r in end), "Partial load record at rest")
    peak = max(math.dist(a["xy"], b["xy"])*50 for a, b in zip(end, end[1:]))
    total = [sum(r["force"]) for r in end]
    return dict(complete=len(end), peak_speed_mps=round(peak, 12), final_n=[round(v, 6) for v in end[-1]["force"]],
                min_n=round(min(min(r["force"]) for r in end), 6), weight_n=round(weight, 6),
                min_sum_n=round(min(total), 6), max_sum_n=round(max(total), 6))


def measure(folder, entry, plan, reference):
    trial = json.loads(get(folder/"trial.json", entry["trial_sha256"]))
    need(trial["run_id"] == entry["run"] == reference["run_id"] and
         reference["trial_sha256"] == entry["trial_sha256"] and
         (trial["mode"], trial["height"], trial["step_s"]) == CASES[entry["case"]] and
         all(trial["files"][path] == h for path, h in entry["sources"].items()),
         "Mixed run")
    world = ElementTree.fromstring(get(folder/"world.sdf", entry["sources"]["world.sdf"])).find("world")
    z, radius, _, weight = floor_geometry(world)
    track = json.loads(gzip.decompress(get(folder/"poses.json.gz", entry["sources"]["poses.json.gz"])))
    get(folder/"contact-packets.json.gz", entry["sources"]["contact-packets.json.gz"])
    stop = round(entry["stop_s"]*50)
    need(track["run_id"] == entry["run"] and trial["samples"] == len(track["frames"]) == 1650 and
         stop/50 == entry["stop_s"] == trial["stop_request_s"] == reference["authorization"]["stop_request_s"]
         and 75 < stop < 1600-WINDOW and radius == dict.fromkeys(ORDER, .08) and z == 0,
         "Different support, time or mission")
    rows = series(track, stop, at_tick(wheel_packets(folder)[0]), z, radius)
    gate, ref = plan["measured_outcomes"], reference["motion"]
    record = rest(rows, gate, weight)
    need(min(r["up"] for r in rows) > 0 and not reference["outcome"]["overturned"]
         and reference["outcome"]["stopped"] and record["peak_speed_mps"] < gate["rest_max_horizontal_speed_mps"]
         and abs(record["peak_speed_mps"]-ref["stopping_window_peak_horizontal_speed_mps"]) < 1e-10
         and record["min_n"] > 0, "End condition differs from the archived test")
    strip = [[round(max(r["gaps"]), 6), mask(r)] for r in rows[:WINDOW+1]]
    peak = max(rows, key=lambda r: max(r["gaps"]))
    need(peak["seq"] <= stop+WINDOW and all(-.2 < g < 2.8 for g, _ in strip), "The peak is outside the plot")
    return dict(run=entry["run"], trial=entry["trial_sha256"], brake=stop, coverage=coverage(rows),
                strip=strip, peak=peak["seq"], rest=record)


def evaluate():
    anchor = get(FILE)
    data = json.loads(anchor)
    plan = json.loads(get(BASE/"plan.json", data["plan"]))
    need(plan["end_s"] == 33 and plan["controller_step_s"] == .02 and len(data["runs"]) == 9,
         "Different test duration or collection")
    reports = {}
    for root, digest in zip((BASE, BASE/REPEAT), data["reports"], strict=True):
        report = json.loads(get(root/"report.json", digest))
        need(report["plan_sha256"] == data["plan"], "Different comparison")
        for ref in report["runs"]:
            need(ref["run_id"] not in reports, "Duplicate run")
            reports[ref["run_id"]] = ref
    runs = []
    for entry, (root, key) in zip(data["runs"], [(BASE, k) for k in CASES]+[(BASE/REPEAT, k) for k in EXTRA],
                                  strict=True):
        need(entry["case"] == key and entry["repeat"] == (root.name == REPEAT), "Swapped recording")
        runs.append(measure(root/key, entry, plan, reports.pop(entry["run"])))
    need(not reports, "Missing a stop")
    return dict(schema="lw-wheel-return/1", source=sha256(anchor).hexdigest(), wheel_order=list(ORDER),
                columns=["maximum signed gap across four tires (mm)", "force reading mask, FL is bit 0"],
                step_s=.02, end=1650, plot_intervals=WINDOW, runs=runs)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--record", type=Path)
    args = cli.parse_args()
    result = evaluate()
    if args.record:
        with args.record.open("x", encoding="utf8", newline="\n") as f:
            json.dump(result, f, allow_nan=False, separators=(",", ":"))
            f.write("\n")
    else:
        need(result == json.loads(get(AFTER)), "End-of-stop evidence changed")
    for item in result["runs"]:
        print(item["run"], item["coverage"]["all_through_end"], item["rest"])
    print("PASS", sum(item["coverage"]["readings"] for item in result["runs"]), "post-command poses",
          sum(item["rest"]["complete"] for item in result["runs"]), "complete final-second sets")
