"""Verify both halves of the side-by-side view and the original delivery independently."""
import argparse
import csv
import gzip
import json
from xml.etree import ElementTree

from scripts.check_delivery_review import ORDER, visit
from scripts.check_reach_balance_release import (
    ONLINE, PAGES, PROOF, SITE, SOURCE, check_desk, check_running, read, require, sha, verify_lens, verify_track,
)
from scripts.check_reach_cargo import geometry, trajectory
from scripts.check_reach_projection import get

RELEASE = "pages-2026-12-13-map-brake-pair"
CHANNEL_REVISION = "329b9bd8a3c6c6d5adfecfbaebfbbd7efaf10a5a"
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


def channel_values():
    """Rebuild just the plotted interval using the physical load audit."""
    tracks = []
    for key in TURNS:
        base = SOURCE/key
        case = read(base/"trial.json")
        files = case["files"]
        world = ElementTree.fromstring(get(base/"world.sdf", files["world.sdf"])).find("world")
        poses = json.loads(gzip.decompress(get(base/"poses.json.gz", files["poses.json.gz"])))
        rows = trajectory(poses, geometry(world, case))
        tracks.append([r for r in rows if 75 <= r["seq"] <= 350])
    result = {}
    for key, field, suffix in (("pallet", "pallet_mm", " mm"), ("box", "box_mm", " mm"), ("roll", "roll_deg", "°")):
        values = [[abs(row[field]) for row in rows] for rows in tracks]
        maximum, index = max(((max(pair), i) for i, pair in enumerate(zip(*values, strict=True))),
                             key=lambda pair: pair[0])
        result[key] = dict(peak=75+index, maximum=f"{maximum:.3f}{suffix}", points_per_run=len(values[0]),
                           at_peak=[f"{v[index]:.3f}{suffix}" for v in values],
                           at_change=[f"{v[289-75]:.3f}{suffix}" for v in values])
    return result


def check_channels(panel, expected):
    require(panel["channels"] == expected, "Incorrect channel, observation window or paired measurement")
    if (panel["width"], panel["height"]) in ((1440, 900), (390, 844)):
        require(panel["held_channels"] == dict(phase="extract", owner="F-RT", stamp=panel["events"][0]["seconds"]),
                "Wrong controller or clock during paused pickup")


def observations(directory=PAIR):
    analysis = read(directory/"analysis.json")
    historical = read(PROOF/"analysis.json")
    require(historical | {"bundle_sha256": analysis["bundle_sha256"]} == analysis and
            sha(directory/"delivery.json") == sha(PROOF/"local/delivery.json"),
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


def validate(local_only=False, *, channels=False):
    directory = PROOF/"channels" if channels else PAIR
    deployed = directory/"release"
    release = "pages-2026-12-13-load-shift" if channels else RELEASE
    revision = CHANNEL_REVISION if channels else "691343dd3c10385b7a89b7f6c145c99391d6ae21"
    origin = "http://127.0.0.1:49332/" if channels else LOOP
    analysis, traces, rows = observations(directory)
    expected = channel_values() if channels else None
    manifest = read(directory/"manifest-check.json")["served_manifest_sha256"]
    check_release(directory/"manifest-check.json", "loopback/loadwise-rover/", manifest)
    job = json.loads(gzip.decompress(ORDER.read_bytes()))
    ticket = read(directory/"delivery.json")
    tests = []
    for width, height in [(1440, 900), (1366, 768), (390, 844), (320, 568), (844, 390)]:
        case = read(directory/f"{width}x{height}.json")
        require(case["corrupt_archive_rejected"] and case["corrupt_pair_rejected"] and
                case["stale_pair_cancelled"], "Local failure handling incomplete")
        tests.append((case, origin, "webkit" if width < 900 else "chromium", (width, height)))
    for name, engine, size in PRIMARY:
        visit(job, read(directory/f"relay-{name if name == 'desktop' else 'touch'}.json"),
              manifest, [engine, *size], origin=origin)
    images = [(0, "paired", "two-stops"), (0, "tires", "rear-tires"),
              (2, "paired", "portrait"), (3, "tires", "narrow")]
    if channels:
        images.extend([(0, "pallet", "pallet"), (0, "box", "carton"), (0, "roll", "roll"),
                       (2, "pallet", "pallet-phone"), (3, "pallet", "narrow-pallet"), (4, "roll", "rotated-roll")])
    for i, key, picture in images:
        require(tests[i][0]["images"][key]["sha256"] == sha(directory/(picture+".jpg")), "Changed local screenshot")
    if not local_only:
        ledger = next(r for r in read(ONLINE/"release.json")["releases"] if r["id"] == release)
        require(ledger["manifest_sha256"] == manifest and ledger["url"] == PAGES and
                ledger["repository_revision"] == revision, "Wrong gallery revision")
        check_release(ONLINE/"releases"/release/"pages-verification.json", PAGES, manifest)
        check_release(deployed/"production.json", SITE, manifest)
        tests.append((read(deployed/"pages.json"), PAGES, "chromium", (1366, 768)))
        for name, engine, size in PRIMARY:
            path = deployed/name
            panel = read(path/"lens.json")
            tests.append((panel, SITE, engine, size))
            visit(job, read(path/"route.json"), manifest, [engine, *size])
            order, events = check_desk(path, manifest, engine, size, [])
            require(order["events"] == ticket["events"] and order["withdrawal"] == ticket["withdrawal"],
                    "Order changed on delivery")
            for i, e in zip([0, 2, 3], panel["events"]):
                require(abs(e["seconds"]-events[i]["seconds"]) < 1e-9 and
                        abs(e["stroke"]-events[i]["mast"]) < 1e-9, "Incorrect timing at return to handoff")
            for picture in ("paired", "tires", "hold", "pallet") if channels else ("paired", "tires", "hold"):
                require(panel["images"][picture]["sha256"] == sha(path/(picture+".jpg")), "Changed hosted screenshot")
        check_running(deployed, manifest)
        check_running(deployed, manifest, host=PAGES)
    singles = 0
    for panel, origin, engine, size in tests:
        singles += verify_lens(panel, manifest, engine, size, origin, analysis, traces)
        check_pair(panel, analysis, traces, rows)
        if channels:
            check_channels(panel, expected)
        require(panel["withdrawal"] == ticket["withdrawal"], "Different reach truck calculation")
    return len(tests), singles, len(tests)*len(FRAMES)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--local-only", action="store_true")
    options = cli.parse_args()
    for updated in (False, True):
        n, singles, pairs = validate(options.local_only, channels=updated)
        label = "load motion" if updated else "wheel clearance"
        print(f"PASS {label}, {n} visits, {singles} single views, {pairs} synchronized pairs")
