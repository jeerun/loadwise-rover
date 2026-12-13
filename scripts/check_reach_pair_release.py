"""Verify both halves of the side-by-side view and the original delivery independently."""
import argparse
import csv
import gzip
import json

from scripts.check_delivery_review import ORDER, visit
from scripts.check_reach_balance_release import (
    ONLINE, PAGES, PROOF, SITE, SOURCE, check_desk, check_running, read, require, sha, verify_lens, verify_track,
)

RELEASE = "pages-2026-12-13-map-brake-pair"
PAIR = PROOF/"paired"
DEPLOY = PAIR/"release"
LOOP = "http://127.0.0.1:49137/"
TURNS = ["direct-high", "direct-low"]
FRAMES = [(289, False), (289, True), (275, True), (277, True), (289, True),
          (289, False), (289, False), (289, False)]
PRIMARY = [("desktop", "chromium", (1440, 900)), ("phone", "webkit", (390, 844))]


def check_pair(visit, analysis, traces, rows):
    files = sorted(k+"/"+f for k in TURNS+["native-high"]
                   for f in analysis["recordings"][k]["files"] if f in ("poses.json.gz", "trace.csv", "wire.json.gz"))
    require(visit["archives"] == files and len(files) == 7 and visit["play_to_peak"] is True,
            "Incorrect loaded sources or missing playback")
    require([(p["seq"], p["zoom"]) for p in visit["pairs"]] == FRAMES, "Paired zoom or timeline changed")
    for p in visit["pairs"]:
        n = p["seq"]
        # In these three compact layouts the extra profile images only open
        # when requested. Both numerical labels remain on the two main views.
        compact = (visit["width"], visit["height"]) in {(390, 844), (320, 568), (844, 390)}
        insets = 0 if compact and not p["zoom"] else 2
        require(len(p["states"]) == 2 and p["insets"] == insets and p["points"] == 276,
                "Missing truck, tire inset or graph sample")
        # Derive clearance from the named wheel's recorded center and radius.
        # Read speed and fork height from each run's trace at this very sample.
        for key, state in zip(TURNS, p["states"]):
            clock, gaps, cmd = traces[key][n]
            row = rows[key][n-1]
            require(clock == p["time"] == float(row["time_s"]) and n == int(row["seq"]) and
                    cmd == f"#{n} HOST_STOP" and row["requested_speed_mps"] == rows[TURNS[0]][n-1]["requested_speed_mps"]
                    and state["id"] == analysis["recordings"][key]["run"] and state["links"] == 13,
                    "Mixed trial, clock or command")
            require(abs(state["gap_mm"]-gaps[2]) < .000501 and
                    abs(state["speed_mps"]-float(row["speed_mps"])) < .00501 and
                    abs(state["stroke_m"]-float(row["mast_m"])) < .000501,
                    f"Unmatched measurement in {key} #{n}")


def observations():
    analysis = read(PAIR/"analysis.json")
    historical = read(PROOF/"analysis.json")
    require(historical | {"bundle_sha256": analysis["bundle_sha256"]} == analysis and
            sha(PAIR/"delivery.json") == sha(PROOF/"local/delivery.json"),
            "Changing the camera must preserve the order and physical sources")
    radius = read(SOURCE.parent/"shipping-pallet-matrix/plan.json")["wheel_radius_m"]
    traces = {k: verify_track(k, meta, radius) for k, meta in analysis["recordings"].items()}
    rows = {}
    for k in TURNS:
        with (SOURCE/k/"trace.csv").open(newline="", encoding="utf8") as src:
            rows[k] = list(csv.DictReader(src))
    return analysis, traces, rows


def check_release(file, url, release):
    record = read(file)
    require(record["status"] == "PASS" and record["files"] == 401 and
            record["url"] == url and record["mismatches"] == [] and
            record["served_manifest_sha256"] == record["staged_manifest_sha256"] == release,
            "Unverified deployment")


def validate(local_only=False):
    analysis, traces, rows = observations()
    manifest = read(PAIR/"manifest-check.json")["served_manifest_sha256"]
    check_release(PAIR/"manifest-check.json", "loopback/loadwise-rover/", manifest)
    job = json.loads(gzip.decompress(ORDER.read_bytes()))
    ticket = read(PAIR/"delivery.json")
    tests = []
    for width, height in [(1440, 900), (1366, 768), (390, 844), (320, 568), (844, 390)]:
        case = read(PAIR/f"{width}x{height}.json")
        require(case["corrupt_archive_rejected"] and case["corrupt_pair_rejected"] and
                case["stale_pair_cancelled"], "Local failure handling incomplete")
        tests.append((case, LOOP, "webkit" if width < 900 else "chromium", (width, height)))
    for name, engine, size in PRIMARY:
        visit(job, read(PAIR/f"relay-{name if name == 'desktop' else 'touch'}.json"),
              manifest, [engine, *size], origin=LOOP)
    for i, key, picture in [(0, "paired", "two-stops"), (0, "tires", "rear-tires"),
                            (2, "paired", "portrait"), (3, "tires", "narrow")]:
        require(tests[i][0]["images"][key]["sha256"] == sha(PAIR/(picture+".jpg")), "Changed local screenshot")
    if not local_only:
        ledger = next(r for r in read(ONLINE/"release.json")["releases"] if r["id"] == RELEASE)
        require(ledger["manifest_sha256"] == manifest and ledger["url"] == PAGES and
                ledger["repository_revision"] == "691343dd3c10385b7a89b7f6c145c99391d6ae21", "Wrong gallery revision")
        check_release(ONLINE/"releases"/RELEASE/"pages-verification.json", PAGES, manifest)
        check_release(DEPLOY/"production.json", SITE, manifest)
        tests.append((read(DEPLOY/"pages.json"), PAGES, "chromium", (1366, 768)))
        for name, engine, size in PRIMARY:
            path = DEPLOY/name
            panel = read(path/"lens.json")
            tests.append((panel, SITE, engine, size))
            visit(job, read(path/"route.json"), manifest, [engine, *size])
            order, events = check_desk(path, manifest, engine, size, [])
            require(order["events"] == ticket["events"] and order["withdrawal"] == ticket["withdrawal"],
                    "Order changed on delivery")
            for i, e in zip([0, 2, 3], panel["events"]):
                require(abs(e["seconds"]-events[i]["seconds"]) < 1e-9 and
                        abs(e["stroke"]-events[i]["mast"]) < 1e-9, "Incorrect timing at return to handoff")
            for picture in ("paired", "tires", "hold"):
                require(panel["images"][picture]["sha256"] == sha(path/(picture+".jpg")), "Changed hosted screenshot")
        check_running(DEPLOY, manifest)
        check_running(DEPLOY, manifest, host=PAGES)
    singles = 0
    for panel, origin, engine, size in tests:
        singles += verify_lens(panel, manifest, engine, size, origin, analysis, traces)
        check_pair(panel, analysis, traces, rows)
        require(panel["withdrawal"] == ticket["withdrawal"], "Different reach truck calculation")
    return len(tests), singles, len(tests)*len(FRAMES)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--local-only", action="store_true")
    n, singles, pairs = validate(cli.parse_args().local_only)
    print(f"PASS {n} visits, {singles} single views, {pairs} synchronized pairs with both independent measurements")
