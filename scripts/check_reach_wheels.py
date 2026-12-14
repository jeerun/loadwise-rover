"""Compare local wheel-display receipts with the two source turns and tire camera.

No renderer, native guest, simulator or network access is required. With --stage,
also bind the tested module and the actual manifest to a staged public build.
"""
import argparse
import gzip
from hashlib import sha256
import json
import math
from pathlib import Path

from operator_ui.rack_carrier_edition import WHEELS, wheel_display
from operator_ui.reach_balance import contact_readings
from scripts.check_delivery_review import ORDER, visit
from scripts.check_reach_balance_release import PROOF, UNIT, read, require, sha, verify_lens
from scripts.check_reach_pair_release import channel_values, check_channels, check_pair, observations


FOLDER = PROOF / "axles"
ORIGIN = "http://127.0.0.1:49344/"
VISITS = {
    "desktop": ("chromium", 1440, 900, "direct", ("peak", "brake")),
    "phone": ("webkit", 390, 844, "direct", ("peak", "swing")),
    "narrow": ("webkit", 320, 568, "open", ("peak",)),
    "landscape": ("webkit", 568, 320, "open", ("peak",)),
    "tablet": ("webkit", 768, 1024, "direct", ()),
    "short": ("webkit", 320, 480, "open", ()),
    "retry": ("chromium", 1366, 768, "interrupt", ()),
}


def reference(series):
    """Rebuild the compact hash of what the DOM showed, down to the circle radii."""
    job = json.loads(gzip.decompress((PROOF / "tire/motion.json.gz").read_bytes()))["jobs"]
    require(len(series) == 2, "Expected two independent turns")
    for case, label in zip(series, ("direct-high", "direct-low")):
        run = job[label]
        require(case["first"] == 75 and case["dt"] == .02 and len(case["newtons"]) == 276 and
                case["run"] == run["run"] and case["source"] == run["sources"]["contact-packets.json.gz"],
                "Wheel case or source changed")
        require([s["seq"] for s in run["frames"]] == list(range(267, 313)), "Camera window changed")
        for frame in run["frames"]:
            seq = frame["seq"]
            require(round(frame["time"] * 1e9) == seq * 20_000_000 and frame["forces"] == case["newtons"][seq - 75],
                    "Recorded tire camera and graph sample differ")
    ledger = []
    for seq in range(75, 351):
        t = seq / 50
        # JSON.stringify writes whole-number clock values without the decimal point.
        stamp = [int(t) if t.is_integer() else t]
        for case in series:
            side = [seq, f"{t:.2f} s"]
            values = case["newtons"][seq - 75]
            require(len(values) == 4, "Missing wheel channel")
            for wheel, force in zip(("fl", "fr", "rl", "rr"), values):
                require(force is None or 0 <= force <= 1600, "Unrepresentable reading")
                text = "—" if force is None else "<0.1" if 0 < force < .05 else f"{force:.1f}"
                side.append([wheel, text, force is None, math.sqrt(force)/2 if force else 0])
            stamp.append(side)
        ledger.append(stamp)
    packed = json.dumps(ledger, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()
    return {
        "readings": sha256(packed).hexdigest(),
        "runs": [r["run"] for r in series],
        "digests": [r["source"] for r in series],
        "matches": [sum(f is not None for row in r["newtons"] for f in row) for r in series],
        "missing": [sum(row.count(None) for row in r["newtons"]) for r in series],
    }


def check(record, name, expected, manifest, asset):
    engine, width, height, mode, _ = VISITS[name]
    location = ORIGIN + "?relay=" + UNIT + "&view=compare"
    if mode == "direct":
        location += "&detail=tires"
    require(record["schema"] == "reach-wheels/1" and record["version"] and
            record["root"] == ORIGIN and record["url"] == location and
            [record[k] for k in ("engine", "width", "height", "mode")] == [engine, width, height, mode] and
            not record["errors"] and not record["controls"], "Wrong capture or clipped controls")
    require(record["manifest"] == manifest and record["asset"] == asset and
            record["assets"] == [ORIGIN + WHEELS] * (2 if mode == "interrupt" else 1),
            "Different release, request or retry")
    require(all(record[k] == v for k, v in expected.items()), "Clock, wheel or reading changed")
    if mode == "open":
        require(record["rotated"] == [[844, 390], [568, 320], [390, 844]] and
                record["monitor"] == "restored", "ETA overlay failed to return to map")


def verify_handoff(manifest):
    historical, traces, rows = observations()
    analysis = read(FOLDER / "analysis.json")
    require(analysis == historical | {"bundle_sha256": analysis["bundle_sha256"]},
            "Wheel close-up changed the truck model or recorded studies")
    expected = channel_values()
    job = json.loads(gzip.decompress(ORDER.read_bytes()))
    ticket = read(PROOF / "local/delivery.json")
    for name in ("desktop", "phone"):
        engine, width, height, *_ = VISITS[name]
        case = read(FOLDER / name / "lens.json")
        require(case["corrupt_archive_rejected"] and case["corrupt_pair_rejected"] and
                case["stale_pair_cancelled"] and case["withdrawal"] == ticket["withdrawal"],
                "Bad file, stale turn or changed withdrawal")
        verify_lens(case, manifest, engine, (width, height), ORIGIN, analysis, traces)
        check_pair(case, analysis, traces, rows)
        check_channels(case, expected)
        visit(job, read(FOLDER / name / "route.json"), manifest, [engine, width, height], origin=ORIGIN)


def verify(stage=None):
    stage_check = read(FOLDER / "manifest-check.json")
    manifest = stage_check["served_manifest_sha256"]
    require(stage_check["schema"] == "loadwise-pages-verification/1" and stage_check["files"] == 402 and
            stage_check["url"] == "loopback/loadwise-rover/" and stage_check["status"] == "PASS" and
            stage_check["staged_manifest_sha256"] == manifest and not stage_check["mismatches"],
            "Staged content changed")
    expected = reference(contact_readings())
    require(expected["matches"] == [947, 1076] and expected["missing"] == [157, 28], "Wrong packet coverage")
    asset = read(FOLDER / "desktop/check.json")["asset"]
    require(0 < asset["bytes"] <= 65536, "Oversized wheel module")
    if stage:
        current = wheel_display()
        require(sha(stage / "manifest.json") == manifest and (stage / WHEELS).read_bytes() == current and
                read(stage / "manifest.json")["files"][WHEELS] == asset ==
                {"bytes": len(current), "sha256": sha256(current).hexdigest()}, "Staged wheel module mismatch")
    for name, spec in VISITS.items():
        folder = FOLDER / name
        receipt = read(folder / "check.json")
        check(receipt, name, expected, manifest, asset)
        for label in spec[-1]:
            require(sha(folder / (label + ".jpg")) == receipt["images"][label], "Changed wheel screenshot")
    verify_handoff(manifest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=Path)
    verify(parser.parse_args().stage)
    print(f"PASS {len(VISITS)} visits, 2,208 wheel slots each, 92 tire samples, two 2,107-pose deliveries")
