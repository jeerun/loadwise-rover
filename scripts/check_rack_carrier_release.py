"""Check the public two-vehicle handoff and its separate optical replay offline."""
import argparse
import hashlib
import json
import math
from itertools import groupby
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
ONLINE = RESULTS / "endurance-review/factory-square/online"
PROOF = RESULTS / "web-sweep/rack-carrier"
RELEASE = "pages-2026-12-13-rack-carrier"
SITE = "https://loadwiserover.com/"
UNIT = "F-N2-L3-B5"
OWNERS = [UNIT, "F-RT", "PT1", "West receiving"]


def read(path):
    return json.loads(path.read_bytes())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def check_desk(folder, manifest, engine, size, photos):
    check = read(folder / "check.json")
    require(check["pass"] and not check["errors"] and check["root"] == SITE and check["manifest"] == manifest
            and check["engine"] == engine and (check["width"], check["height"]) == size, "Wrong browser visit")
    for name in photos:
        require(sha(folder / (name + ".jpg")) == check["images"][name], f"Screenshot changed at {name}")
    ticket = read(folder / "receipt.json")
    require(ticket["schema"] == "loadwise-browser-relay/1" and ticket["unit_id"] == ticket["from"] == UNIT
            and ticket["authority"] == "browser kinematics" and ticket["phase"] == "delivered"
            and ticket["owner"] == OWNERS[-1] and ticket["board_xyz_m"][2] == 0
            and ticket["feeder"]["carrying_id"] is None, "Wrong carton or final custody")
    require(ticket["height_m"] == 2.706 and ticket["net_kg"] == 12 and ticket["rack_kg"] == 16
            and ticket["transport_kg"] == ticket["rack_kg"] + ticket["base_kg"] == 36
            and ticket["route_id"] == "shipping-f-west-pt1-v1"
            and ticket["feeder"]["station_m"] == ticket["route_m"] == 51.1574895193, "Wrong load or route")
    t = [row["time_s"] for row in ticket["events"]]
    require(len(t) == 10 and t == sorted(t) and t[3] < t[4] < t[5] == t[6] == ticket["ready_s"]
            and t[7] < t[8] < t[9] == ticket["delivery_s"], "Handoff or arrival out of order")
    steps = check["events"]
    require([row["phase"] for row in steps] == ["extract", "turn", "release", "check", "transit", "setdown", "delivered"]
            and [row["owner"] for row in steps] == ["F-RT"] * 2 + ["PT1"] * 4 + [OWNERS[-1]]
            and t[1] < steps[0]["seconds"] < t[2] < steps[1]["seconds"] < t[3] < steps[2]["seconds"] < t[4]
            and steps[1]["mast"] == ticket["travel_mast_m"] == .455
            and steps[2]["carton"] == steps[3]["carton"] and steps[3]["seconds"] == ticket["ready_s"]
            and steps[-1]["carton"] == ticket["cart"]["cargo_center_xyz_m"], "Browser snapshots disagree")
    return ticket, steps


def check_optics(folder, manifest, handoff):
    comparisons = read(folder / "optics/comparison.json")
    require([c["view"] for c in comparisons] == ["pick", "lower", "handoff", "run", "west"], "Missing export")
    phases = ["extract", "lower", "release", "transit", "setdown"]
    owners = ["F-RT", "F-RT", "PT1", "PT1", "PT1"]
    for comparison, phase, owner in zip(comparisons, phases, owners, strict=True):
        job = folder / "optics" / comparison["view"]
        rendering = read(job / "manifest.json")
        pose = rendering["pose"]
        require(comparison["archived_sha256"] == rendering["export_sha256"] and
                comparison["identical_pose_and_geometry"] and rendering["optical_physics_steps"] == 0
                and rendering["script_sha256"] == sha(folder / "capture/relay_photo.py")
                and rendering["extractor_sha256"] == sha(folder / "capture/relay-lens.cjs")
                and pose["unit_id"] == UNIT and pose["authority"] == "browser kinematics", "Wrong input scene")
        require(pose["phase"] == phase and pose["owner"] == owner and pose["elapsed_s"] == comparison["time_s"],
                "Wrong optical phase or custody")
        if job.name == "handoff":
            require(pose["elapsed_s"] == 148.2 and abs(handoff["seconds"] - pose["elapsed_s"]) < 1e-10
                    and pose["cart"]["cargo_center_xyz_m"] == handoff["carton"] and pose["owner"] == handoff["owner"]
                    and pose["seated"] and not pose["clear"] and not pose["released"], "Wrong handoff pose")
            require(sha(job / "F.jpg") == read(job / "F.json")["jpeg_sha256"], "Handoff print changed")
        shots = read(job / "shots.json")[2:]
        require(len(shots) == 2, "Missing final lens")
        for shot in shots:
            shutter = read(job / (shot["id"] + ".json"))
            require(shutter["shot"] == shot and shutter["actual_renderer"] == "PathTracing"
                    and not shutter["playing"] and shutter["timeline"] == 0
                    and shot["spp"] == shutter["settings"]["pathtracing/totalSpp"] == 512, "Wrong optical record")
    film = read(folder / "walkthrough/browser-frames.json")
    frames = film["frames"]
    require(film["valid"] and film["manifest"] == manifest and film["fps"] == 30 and len(frames) == 1282
            and frames[-1]["phase"] == "delivered" and all(row["unit"] == UNIT for row in frames if "unit" in row)
            and [k for k, _ in groupby(row["owner"] for row in frames if "owner" in row)] == OWNERS,
            "Walkthrough differs from the delivery")


def check_clip(folder, movie=None):
    walk = folder / "walkthrough"
    probe = read(walk / "probe.json")
    video, = (s for s in probe["streams"] if s["codec_type"] == "video")
    captions, = (s for s in probe["streams"] if s["codec_type"] == "subtitle")
    require((video["width"], video["height"], int(video["nb_frames"])) == (1920, 1080, 1282)
            and video["avg_frame_rate"] == "30/1" and captions["tags"]["language"] == "eng"
            and len(probe["chapters"]) == 6, "Check capture format and chapters")
    expected = {name: digest for digest, name in
                (line.split() for line in (walk / "SHA256SUMS.txt").read_text(encoding="utf8").splitlines())}
    require(sha(walk / "Handoff.vtt") == expected["Handoff.vtt"], "Wrong captions")
    if movie is not None:
        require(sha(movie) == expected["Handoff.mp4"], "Wrong walkthrough movie")
        print("PASS local Handoff.mp4 digest")


def verify(folder=PROOF, movie=None):
    publication = next(r for r in read(ONLINE / "release.json")["releases"] if r["id"] == RELEASE)
    manifest = publication["manifest_sha256"]
    site = read(folder / "production.json")
    require(site["status"] == "PASS" and not site["mismatches"] and site["url"] == SITE and site["files"] == 400
            and site["served_manifest_sha256"] == site["staged_manifest_sha256"] == manifest, "Wrong deployment")
    shared = read(folder / "shared.json")
    require(shared["public_manifest"]["sha256"] == manifest and shared["same_length_corruption_rejected"]
            and shared["public_manifest"]["verified_applications"] == len(shared["pages"]) == 7,
            "Incomplete shared-page check")
    for size in (1440, 320):
        tour = read(folder / f"tour-{size}.json")
        require(tour["manifest_sha256"] == manifest and tour["source"] == publication["url"]
                and tour["width"] == size and tour["touch"] == (size == 320)
                and (tour["unconfirmedOrders"], tour["groupOrders"], tour["orders"]) == (0, 5, 1),
                "Wrong tour or unexpected automatic order")
    desk, samples = check_desk(folder / "desktop", manifest, "chromium", (1440, 900),
                              ["lift", "handoff", "route", "arrived"])
    phone, other = check_desk(folder / "phone", manifest, "webkit", (390, 844), ["qnx", "release", "arrived"])
    # Different JS engines differ by a few ulps in the final wheel angles.
    a, b = [ticket["cart"].pop("roll_rad") for ticket in (desk, phone)]
    require(len(a) == len(b) == 4 and all(math.isfinite(x) and abs(x - y) < 1e-13 for x, y in zip(a, b))
            and desk == phone and samples == other, "Desktop and touch disagree")
    live = read(folder / "running.json")
    m = live["motion"]
    require(live["pass"] and not live["errors"] and live["rate"] == 1 and live["url"] == SITE + "?relay=" + UNIT
            and live["manifest"] == manifest and live["receipt_sha256"] == sha(folder / "desktop/receipt.json")
            and m["max_pre_release_station_m"] == 0 and m["max_loaded_turn_m"] == .455
            and [k for k, _ in groupby(r["owner"] for r in m["changes"])] == OWNERS, "Running shift differs")
    require(live["awaiting_release"]["sim_time_s"] == desk["ready_s"]
            and 0 < live["operator_pause"]["pt1_station_m"] < desk["route_m"]
            and min(live[k]["elapsed_ms"] for k in ("awaiting_release", "operator_pause")) >= 1200, "Missing stops")
    first, audit = (json.loads(s) for s in (folder / "geometry.txt").read_bytes().splitlines() if s.strip())
    require(first["events"] == desk["events"] and audit["pass"] and audit["orders"] == audit["firstJobs"] == 30
            and audit["distinctMasses"] == 30 and audit["minTyreMargin"] > 0, "Bad rack sweep")
    reorder = read(folder / "reorders/result.json")
    require(reorder["root"] == SITE and reorder["pass"] and not reorder["errors"] and reorder["selectable"] == 30
            and [(r["unit_id"], r["gross"]) for r in reorder["jobs"]] == [("F-N1-L2-B4", 32.1), ("F-N2-L1-B3", 27.9)]
            and reorder["jobs"][1]["preparation_s"] > 0, "Missing empty return")
    check_optics(folder, manifest, samples[2])
    check_clip(folder, movie)
    print(f"PASS {RELEASE} on {SITE} and Pages, {m['samples']} browser samples, 30 bays, 5 optical poses")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--clip", type=Path, help="Compare a local walkthrough MP4 to the registered digest")
    verify(movie=parser.parse_args().clip)
