"""Recheck the high-bay inspection, its archived wheel poses and its web handoff.

No network, simulator or guest is needed. This checks the already captured visits.
Run scripts.check_public_release --history separately for the full site inventory.
"""
import csv
import gzip
import io
import json
import math
from itertools import groupby

from scripts.check_rack_carrier_release import (
    ONLINE, OWNERS, RESULTS, SITE, UNIT, check_desk, read, require, sha,
)

RELEASE = "pages-2026-12-13-reach-balance"
PROOF = RESULTS / "web-sweep/reach-balance"
SOURCE = RESULTS / "endurance-v2/shipping-loaded-turn"
PAGES = "https://jeerun.github.io/loadwise-rover/"
PAIRS = [
    ("direct-high", 289), ("direct-low", 289), ("direct-low", 277),
    ("direct-high", 277), ("direct-high", 290),
    ("native-high", 75), ("native-high", 686), ("direct-high", 289),
]


def verify_track(key, record, radius):
    root = SOURCE / key
    trial = read(root / "trial.json")
    plan = read(SOURCE / "plan.json")
    require(sha(SOURCE / "plan.json") == trial["plan_sha256"] and plan["warmup_s"] == 1.5
            and plan["measured_outcomes"]["wheel_lift_gap_m"] == .002, "Turn plan changed")
    require(trial["world_sha256"] == record["world"] == sha(root / "world.sdf") and
            trial["run_id"] == record["run"] and trial["control_s"] == .02,
            f"Wrong test for {key}")
    for name in ("poses.json.gz", "trace.csv") + (("wire.json.gz",) if key == "native-high" else ()):
        require(sha(root / name) == record["files"][name] == trial["files"][name],
                f"Source changed in {key}/{name}")
    tracks = json.loads(gzip.decompress((root / "poses.json.gz").read_bytes()))
    rows = list(csv.DictReader(io.StringIO((root / "trace.csv").read_text(encoding="utf8"))))
    native = key == "native-high"
    if native:
        run = read(root / "native.json")
        require(sha(root / "native.json") == trial["files"]["native.json"] and
                run["run_id"] == trial["run_id"] and trial["mode"] == "QNX" and
                run["world_sha256"] == trial["world_sha256"], "Wrong native run")
    else:
        require(trial["mode"] == "HOST_DIRECT", "Different host control mode")
    wire = json.loads(gzip.decompress((root / "wire.json.gz").read_bytes())) if native else None
    require(tracks["run_id"] == record["run"] and len(rows) == len(tracks["frames"]) == record["samples"]
            and (not native or len(wire) == len(rows)), f"Unpaired sources for {key}")
    wheels = [tracks["link_order"]["rover"].index("wheel_" + k) for k in ("fl", "fr", "rl", "rr")]
    samples = {}
    for n, (frame, row) in enumerate(zip(tracks["frames"], rows), 1):
        t = frame["time_s"]
        require(int(row["seq"]) == frame["seq"] == n and float(row["time_s"]) == t and
                abs(n * trial["control_s"]-t) < 1e-9, f"Clock shifted at {key} #{n}")
        gaps = [(frame["poses"]["rover"][i][2] - radius) * 1000 for i in wheels]
        cmd = wire[n-1]["command"] if native else f"#{n} " + row["reason"]
        if native:
            packet = wire[n-1]
            request, reply = packet["request"].split(), cmd.split()
            require(packet["seq"] == n and request[:4] == ["LWLT1", record["run"], record["world"], str(n)]
                    and float(request[4]) == t and reply[:5] == ["LWLT1", "C", record["run"], str(n), row["reason"]]
                    and list(map(float, reply[5:])) == [float(row[f]) for f in
                        ("approved_speed_mps", "approved_curvature_inv_m", "mast_goal_m")],
                    f"Unpaired native request or reply at #{n}")
        samples[n] = t, gaps, cmd
    # Retain the initial contact-settling samples. Like check_shipping_loaded_turn,
    # evaluate peaks only in the registered drive window, starting at t = 1.50 s.
    drive = [i for i, sample in samples.items() if sample[0] >= plan["warmup_s"] - 1e-9]
    peak = max(drive, key=lambda i: samples[i][1][2])
    t, gaps, _ = samples[peak]
    require(peak == record["peak_seq"] and t == record["peak_s"] and
            math.isclose(gaps[2], record["peak_mm"], rel_tol=0, abs_tol=1e-10) and
            sum(samples[i][1][2] > 2 for i in drive) == record["above_reference_samples"],
            f"Wrong peak for {key}")
    return samples


def verify_lens(visit, manifest, engine, size, origin, analysis, traces):
    local = origin.startswith("http://127.0.0.1:")
    require(visit["schema"] == "loadwise-reach-lens/1" and visit["pass"] and not visit["errors"] and
            (visit["width"], visit["height"]) == size and visit["touch"] == (size[0] < 900) and
            visit["engine"] == engine and visit["root"] == origin and visit["manifest"] == manifest and
            visit["bundle_sha256"] == analysis["bundle_sha256"], "Different balance visit")
    expected = PAIRS + ([("native-high", 75)] if local else []) + [("direct-high", 289)]
    require([(s["key"], s["seq"]) for s in visit["poses"]] == expected, "Incomplete stop sequence")
    require(not local or visit["corrupt_archive_rejected"], "Tampered recording was accepted")
    for pose in visit["poses"]:
        k, n = pose["key"], pose["seq"]
        t, gaps, line = traces[k][n]
        require(pose["links"] == 13 and pose["run"] == analysis["recordings"][k]["run"] and
                pose["time"] == t and pose["packet"] == line and len(pose["gaps"]) == len(gaps) and
                all(abs(a-b) < .000501 for a, b in zip(pose["gaps"], gaps)), f"Wrong replay {k} #{n}")
    require([(e["phase"], e["owner"], e["loaded"]) for e in visit["events"]] ==
            [("extract", "F-RT", True), ("release", "PT1", False), ("check", "PT1", False)],
            "Carton stayed on the reach truck")
    return len(expected)


def check_browser(root, manifest, analysis, traces):
    ticket = read(root / "local/delivery.json")
    w = ticket["withdrawal"]
    stock = next(row for row in analysis["slots"] if row["id"] == UNIT)
    require(w["model"] == analysis["model"] and w["loaded_kg"] == stock["loaded_kg"] == 100
            and stock["without_ballast_mm"] < 0 < stock["static_margin_mm"]
            and w["speed_cap_mps"] == .055 and w["acceleration_mps2"] == .11
            and w["drive_estimate_n"] == w["acceleration_mps2"] * w["loaded_kg"]
            and math.isclose(w["cg_height_m"]*1000, stock["cg_pickup_mm"], abs_tol=1e-6)
            and w["front_margin_at_start_m"] > 0 and w["rear_margin_at_stop_m"] > 0,
            "Withdrawal check changed")
    visits = [("pages/browser.json", "chromium", (1366, 768), PAGES)]
    for d, engine, size, photos in (
            ("desktop", "chromium", (1440, 900), ("balance", "raised", "hold")),
            ("phone", "webkit", (390, 844), ("ballast", "raised", "seated"))):
        visits.append((d + "/lens.json", engine, size, SITE))
        visit = read(root / d / "lens.json")
        actual, events = check_desk(root / d, manifest, engine, size, [])
        require(actual["events"] == ticket["events"] and actual["withdrawal"] == w and
                actual["withdrawal"] == visit["withdrawal"], "Visit disagrees with order receipt")
        for idx, step in zip([0, 2, 3], visit["events"]):
            require(abs(step["seconds"] - events[idx]["seconds"]) < 1e-9 and
                    abs(step["stroke"] - events[idx]["mast"]) < 1e-9, "Inspection clock changed")
        for photo in photos:
            require(sha(root / d / (photo + ".jpg")) == visit["images"][photo]["sha256"],
                    f"Substituted screenshot {d}/{photo}")
    for width, height in ((1440, 900), (1366, 768), (390, 844), (320, 568)):
        visits.append((f"local/{width}x{height}.json", "webkit" if width < 900 else "chromium",
                       (width, height), "http://127.0.0.1:8264/site/"))
    poses = sum(verify_lens(read(root / file), manifest, engine, size, site, analysis, traces)
                for file, engine, size, site in visits)
    return poses


def check_running(root, manifest, *, host=SITE):
    require(host in (SITE, PAGES), "Unknown delivery site")
    report = read(root / ("running.json" if host == SITE else "pages-clock.json"))
    ticket = read(root / "desktop/receipt.json")
    motion = report["motion"]
    require(report["manifest"] == manifest and report["pass"] and not report["errors"] and
            report["rate"] == 1 and report["url"] == host + "?relay=" + UNIT and
            report["receipt_sha256"] == sha(root / "desktop/receipt.json") and
            motion["max_pre_release_station_m"] == 0 and
            motion["max_loaded_turn_m"] == ticket["travel_mast_m"] and
            [k for k, _ in groupby(r["owner"] for r in motion["changes"])] == OWNERS, "Running order changed")
    require(report["awaiting_release"]["sim_time_s"] == ticket["ready_s"] and
            0 < report["operator_pause"]["pt1_station_m"] < ticket["route_m"] and
            min(report[k]["elapsed_ms"] for k in ("awaiting_release", "operator_pause")) >= 1200,
            "Release hold or pause missing")
    return motion["samples"]


def deployment(root):
    item = next(r for r in read(ONLINE / "release.json")["releases"] if r["id"] == RELEASE)
    manifest = item["manifest_sha256"]
    require(item["url"] == PAGES and
            item["repository_revision"] == "895a71cf04a74cfe2abe9130fb2faf4662129b61",
            "Wrong recorded release")
    for path, url in ((ONLINE / "releases" / RELEASE / "pages-verification.json", PAGES),
                      (root / "production.json", SITE)):
        check = read(path)
        require(check["url"] == url and check["files"] == 401 and check["status"] == "PASS"
                and not check["mismatches"] and check["served_manifest_sha256"] ==
                check["staged_manifest_sha256"] == manifest, "Served files differ from the release")
    return manifest


def main():
    manifest = deployment(PROOF)
    analysis = read(PROOF / "analysis.json")
    radius = read(SOURCE.parent / "shipping-pallet-matrix/plan.json")["wheel_radius_m"]
    traces = {key: verify_track(key, meta, radius) for key, meta in analysis["recordings"].items()}
    require(set(traces) == {"direct-high", "direct-low", "direct-high-fine", "native-high"} and
            len(analysis["slots"]) == len({s["id"] for s in analysis["slots"]}) == 30,
            "Missing height, step or stock case")
    for note, index, reason in (("hold", 75, "SET_TRAVEL_HEIGHT"), ("admit", 686, "ADMIT")):
        t, _, cmd = traces["native-high"][index]
        require(t == analysis[note]["time_s"] and cmd == analysis[note]["reply"] and
                cmd.split()[4] == reason, "Different authority transition")
    poses = check_browser(PROOF, manifest, analysis, traces)
    samples = check_running(PROOF, manifest)
    print(f"PASS {RELEASE} {manifest[:12]}: {poses} link and command comparisons, "
          f"{sum(map(len, traces.values()))} turn samples, {samples} running browser observations")


if __name__ == "__main__":
    main()
