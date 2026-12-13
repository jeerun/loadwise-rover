"""Recompute the matched brake moments and recheck the saved offline visits."""
import argparse
import gzip
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory

from operator_ui.export_reach_stop import KEYS, build, get, need, render, sha
from scripts.check_reach_balance_release import PROOF, read

STOP = PROOF / "stop"
VISITS = (("desktop", 1440, 900, "compare wheel admit"), ("phone", 390, 844, "qnx"),
          ("tablet", 1024, 768, ""), ("narrow", 320, 568, ""))
PAIRS = list(zip(KEYS[::2], KEYS[1::2]))
WHEELS = range(4)


def pipeline(folder):
    """Check source values after a fresh archive pass. Gzip versions can differ."""
    saved = read(STOP / "cases.json")
    fresh = read(folder / "index.json")
    need(list(saved["runs"]) == KEYS and saved["plan"] == fresh["plan"]
         and saved["report"] == fresh["report"], "Source study changed")
    records = {}
    for key, item in fresh["runs"].items():
        want = saved["runs"][key]
        need(item.keys() == want.keys() and all(item[k] == want[k] for k in item if k not in ("sha", "max_abs_roll_deg"))
             and math.isclose(item["max_abs_roll_deg"], want["max_abs_roll_deg"], abs_tol=1e-9, rel_tol=0),
             "Window or source differs for "+key)
        packet = json.loads(gzip.decompress(get(folder / (key+".gz"), item["sha"])))
        records[key] = {r["seq"]: r for r in packet["frames"]}
    return saved, records


def check_pair(visit, cases, records):
    tire, offset = visit["tire"], visit["offset"]
    need(tire in WHEELS and -200 <= offset <= 75, "Out of range selection")
    keys = tuple(row[0] for row in visit["source"])
    need(keys in PAIRS, "Different start heights, policies or timesteps")
    for key, seq, t, gap, force in visit["source"]:
        case = cases["runs"][key]
        need(seq == case["stop"] + offset, "Mixed absolute and event clocks")
        row = records[key][seq]
        need(row["t"] == t and row["gap"][tire] == gap, "Wrong wheel or instant")
        need(row["forces"][tire] == force, "Missing or changed force")
    return keys, tire, offset


def visits(cases, records):
    common = None
    for label, width, height, photos in VISITS:
        report = read(STOP / (label+".json"))
        need(report["schema"] == "loadwise-brake-check/1" and report["pass"] and report["rejected"]
             and not report["errors"] and not report["network"] and report["inspected"] == 2267
             and report["index"] == sha(get(STOP/"cases.json")) and len(report["checks"]) == 61 and
             (report["width"], report["height"], report["touch"]) == (width, height, width < 960)
             and report["engine"] == ("chromium" if label == "desktop" else "webkit"), "Different visit "+label)
        common = common or report["html"]
        need(common == report["html"], "Different HTML across visits")
        checks = {check_pair(v, cases, records) for v in report["checks"]}
        for pair in PAIRS:
            need(all((pair, tire, 14) in checks for tire in WHEELS) and
                 all((pair, 2, i) in checks for i in (-200, -32, -1, 0, 1, 13, 14, 15, 17, 54, 75)),
                 "Missing wheel, stop or motion endpoint")
        for key in photos.split():
            get(STOP/(key+".jpg"), report["images"][key])
    return common


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--copy", type=Path, help="Also hash the delivered HTML file")
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)/"archive"
        build(folder)
        cases, records = pipeline(folder)
        digest = visits(cases, records)
        if args.copy:
            get(args.copy, digest)
        if sha(get(folder/"index.json")) == sha(get(STOP/"cases.json")):
            need(sha(render(folder)) == digest, "Changed replay for the same cache")
        else:
            print("Different compressed bytes or roll precision. Recheck the rebuilt HTML in both browsers.")
        print("PASS six measured runs, 2267 samples, 61 paired observations per browser layout,", digest)


if __name__ == "__main__":
    main()
