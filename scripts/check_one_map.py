"""Verify the One Map film handoff against archived QR scans and native route replies."""
import argparse
import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"
REVIEW = RESULTS / "web-sweep/one-map"
ONLINE = RESULTS / "endurance-review/factory-square/online"
SITE = "https://loadwiserover.com/"
RELEASE = "pages-2026-12-12-one-map"


def read(path):
    return json.loads(path.read_bytes())


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def check_prints(movie=None):
    master = read(REVIEW / "master.json")
    edit = read(REVIEW / "film-edit.json")
    shots = read(REVIEW / "registered-scenes.json")
    require(edit["qr"] == SITE and shots["film_sha256"] == master["sha256"], "Wrong film or domain")
    require(0 < master["seconds"] == edit["duration"] < 180, "Check film duration")
    require(sum(c["frames"] for c in edit["cuts"]) == master["frames"] == 4255, "Incomplete edit")
    end = edit["cuts"][-1]
    require(end["frames"] == 300 and end["until"] == master["frames"] and
            end["first"] == end["until"] - end["frames"], "Missing twelve-second closing card")
    for receipt in (master, read(REVIEW / "screening.json")):
        scans = receipt["qr_decoding"]
        require(receipt["frames"] == master["frames"] and receipt["video"][-1] == 25 and
                receipt["embedded_english_equals_srt"] and receipt["decode_to_end"], "Bad print")
        require(any(s["scope"] == "whole film" and s["frames_scanned"] == receipt["frames"] and
                    s["step_frames"] == 1 and s["qr_frames_decoded"] == end["frames"] for s in scans),
                "Missing full-film QR scan")
        require(all(s["links"] == [SITE] and s["unexpected_codes"] == 0 for s in scans), "Unexpected QR URL")
    codes = {c["asset"]: c for c in read(REVIEW / "qr-artwork.json")}
    for name, link in [("Rover", SITE), ("Tour", SITE + "?tour=1")]:
        for suffix in ["svg", "png"]:
            path = REVIEW / f"LoadWise-{name}.{suffix}"
            code = codes[path.name]
            require(code["payload"] == link and digest(path) == code["sha256"], f"Wrong QR asset: {path.name}")
    captions = (REVIEW / "LoadWise-One-Map.srt").read_text(encoding="utf8")
    require(captions.count(" --> ") == master["captions"] and "loadwiserover.com" in captions and
            "github.io" not in captions, "Check English captions")
    if movie is not None:
        require(movie.stat().st_size == master["bytes"] and digest(movie) == master["sha256"],
                "Wrong upload. Select the verified 1080p LoadWise-One-Map.mp4")
    return master["sha256"]


def check_dispatch():
    film = read(REVIEW / "operator-session.json")
    public = read(REVIEW / "domain-session.json")
    release = next(r for r in read(ONLINE / "release.json")["releases"] if r["id"] == RELEASE)
    manifest = release["manifest_sha256"]
    require(public["manifest"] == film["manifest_sha256"] == manifest, "Film and rehearsal stages differ")
    for path, url in [(REVIEW / "production.json", SITE), (ONLINE / release["verification"], release["url"])]:
        record = read(path)
        require(record["status"] == "PASS" and record["url"] == url and not record["mismatches"] and
                record["served_manifest_sha256"] == record["staged_manifest_sha256"] == manifest, str(path))
    floor = next(p for p in film["passes"] if p["pass_id"] == "floor")
    require(public["pointer"] and public["url"].startswith(SITE) and
            public["match"] == dict(sha=floor["source_sha256"], frames=588, vehicles=5, xy_tolerance_m=1e-6)
            and floor["frames"] == 588, "Missing matching operator rehearsal")
    report = read(RESULTS / "endurance-v2/square-dispatch/report.json")
    require(report["mode"] == "QNX" and report["status"] == "PASS" and
            report["run_id"] == film["registered_route_run"], "Wrong route corpus")
    jobs = film["orders"]
    require(public["summary"] == jobs and len(jobs) == 5 and len({job["vehicle"] for job in jobs}) == 5,
            "Unexpected or duplicated assignment")
    require([job["manifest"]["mass_kg"] for job in jobs] == [33, 33, 30, 30, None], "Wrong loads")
    require([job["seq"] for job in jobs] == [99, 65, 43, 11, 147], "Unexpected routes")
    placed = {c["order"]: c["at"] for c in film["confirmations"] if c["operator"] == "confirm-unload"}
    require(set(placed) == {1, 2, 3, 4}, "Expected four operator confirmations")
    for job, preview, order in zip(jobs, public["preview"], public["orders"], strict=True):
        vehicle, seq = job["vehicle"], job["seq"]
        route = next(row for row in report["cases"] if row["seq"] == seq)
        require(preview[:2] == [vehicle, seq] and preview[2] > 0 and
                order == [vehicle, job["to"], seq, "ADMIT", "RECORDED_QNX", report["run_id"]], "Draft changed")
        require(route["vehicle"] == vehicle.removesuffix("-2") and route["decision"] == job["decision"] == "ADMIT"
                and route["origin_station"] == job["from"] and route["destination"] == job["to"]
                and all(route[k] == v for k, v in job["route_evidence"].items()), f"Route mismatch #{seq}")
        if vehicle == "scout":
            require(job["arrived_at"] > 0 and job.get("placed_at") is None, "Scout travels empty")
        else:
            require(0 < job["arrived_at"] < placed[job["order"]] == job["placement_started_at"] < job["placed_at"],
                    f"Arrival and unloading differ for {vehicle}")


def check_camera_release():
    """The phone layout followed the shoot. Compare the work and poses across both releases."""
    folder = REVIEW / "mobile"
    release = next(r for r in read(ONLINE / "release.json")["releases"] if r["id"] == "pages-2026-12-12-mobile-shift")
    manifest = release["manifest_sha256"]
    verified = read(folder / "production.json")
    rerun = read(folder / "domain-session.json")
    film = read(REVIEW / "domain-session.json")
    pages = read(ONLINE / release["verification"])
    require(pages["status"] == "PASS" and pages["url"] == release["url"] and not pages["mismatches"]
            and pages["served_manifest_sha256"] == pages["staged_manifest_sha256"] == manifest
            and pages["files"] == verified["files"] == 394, "Pages and the QR destination differ")
    require(verified["url"] == SITE and verified["status"] == "PASS" and not verified["mismatches"]
            and verified["served_manifest_sha256"] == verified["staged_manifest_sha256"] == manifest,
            "The QR destination does not match the mobile release")
    require(rerun["manifest"] == manifest and rerun["url"] == film["url"] and rerun["pointer"]
            and all(rerun[key] == film[key] for key in ("preview", "orders", "match", "events", "end", "summary")),
            "The published shift differs from the film")
    scan = read(folder / "scan-through.json")
    root_digest = release["applications"]["index.html"]
    edit = read(REVIEW / "film-edit.json")
    end = edit["cuts"][-1]
    require(scan["movie_sha256"] == read(REVIEW / "master.json")["sha256"] and scan["qr_url"] == SITE
            and scan["tour_url"] == SITE + "?tour=1" and abs(scan["film_seconds"] * edit["fps"] - scan["frame"]) < 1e-6
            and end["first"] <= scan["frame"] < end["until"], "QR scan outside the verified closing card")
    results = {r["request"]: r for r in scan["responses"]}
    require(len(results) == len(scan["responses"]) == 4, "Unexpected response count")
    for target in (SITE, SITE + "?tour=1", SITE + "manifest.json", "https://www.loadwiserover.com/"):
        response = results[target]
        require(response["status"] == 200 and response["final"] == (SITE if "www." in target else target)
                and response["sha256"] == (manifest if target.endswith(".json") else root_digest),
                "Unexpected response after scanning the film")
    check_screen_samples(folder, manifest, film)


def check_screen_samples(folder, manifest, film):
    actors = {job[0] for job in film["orders"]}
    expected = actors | {"cam-" + vehicle for vehicle in actors} | {
        "packingFloorPin", "storage", "conveyor", "service", "packing", "dispatch", "shipping",
        "rackFloorPin", "railPin", "fleetMapTruckStop", "fleetCameraBrowse"}
    samples = {"chromium-667x375-floor.jpg", "chromium-667x375-forklift.jpg", "webkit-390x844-return.jpg",
               "domain-chrome-390x844-floor.jpg", "domain-chrome-667x375-forklift.jpg",
               "turn-chromium-390x844-held.jpg", "turn-webkit-390x844-stopped.jpg"}
    sizes = {
        "chromium": {(320, 640), (390, 844), (568, 320), (667, 375), (844, 390), (1280, 720), (1440, 900)},
        "webkit": {(320, 640), (390, 844), (667, 375), (844, 390), (1280, 720)},
        "firefox": {(1280, 720), (844, 390), (1440, 900)},
        "domain-chrome": {(390, 844), (667, 375)},
        "turn-chromium": {(390, 844)},
        "turn-webkit": {(390, 844)},
    }
    for engine, dimensions in sizes.items():
        receipt = read(folder / (engine + ".json"))
        require(receipt["manifest_sha256"] == manifest and not receipt["errors"] and not receipt["writes"]
                and receipt["browser"] == ("chromium" if engine == "domain-chrome" else engine.removeprefix("turn-"))
                and len(receipt["views"]) == len(dimensions)
                and {(v["width"], v["height"]) for v in receipt["views"]} == dimensions,
                "Unexpected camera report for " + engine)
        for view in receipt["views"]:
            cameras = view["views"]
            require(view["orders"] == film["orders"] and len(view["targets"]) == 21 and set(view["targets"]) == expected
                    and len(cameras) == len(actors) and {c["id"] for c in cameras} == actors
                    and all(abs(c["time"] - 8) < 1e-6 and c["box"]["width"] >= 300
                            and c["box"]["height"] >= 140 for c in cameras), "Camera or dispatch mismatch")
            size = f"{view['width']}x{view['height']}"
            roles = {"floor", "forklift", "return"}
            if engine.startswith("turn-"):
                check_rotation(view["rotation"])
                roles.update({"held", "stopped"})
            require(set(view["pictures"]) == {size + "-" + role for role in roles},
                    "Missing screenshots at " + size)
            for key, picture in view["pictures"].items():
                require(picture["count"] > 100 and picture["light"] > .04 * picture["count"],
                        "No painted view in " + key)
                path = folder / f"{engine}-{key}.jpg"
                if path.name in samples:
                    samples.remove(path.name)
                    require(digest(path) == picture["jpg_sha256"], "Screenshot differs from " + key)
    require(not samples, "Missing camera sample references")


def check_rotation(turn):
    stop = read(REVIEW / "operator-session.json")["operator_stop"]
    for sample, timestamp, phase in (("braking", "request_s", "braking"), ("held", "held_from_s", "held"),
                                     ("later", "held_through_s", "held")):
        require(abs(turn[sample]["time"] - stop[timestamp]) < 1e-6 and turn[sample]["phase"] == phase,
                "Stop timing differs from the film")
    held, later = turn["held"], turn["later"]
    require(held["state"] == later["state"] == "Stopped" and held["xy"] == later["xy"] != turn["resumed"]
            and abs(math.dist(held["peer"], later["peer"]) - turn["peerTravel"]) < 1e-6
            and abs(turn["peerTravel"] - stop["travel_m"]["forklift-2"]) < 1e-6,
            "Truck motion after screen rotation differs from the film")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--movie", type=Path, help="Check the local upload master by SHA-256")
    args = parser.parse_args()
    try:
        sha = check_prints(args.movie)
        check_dispatch()
        check_camera_release()
    except (ValueError, KeyError, OSError, StopIteration) as error:
        parser.error(f"Film handoff mismatch: {error}")
    print("PASS saved QR scans, artwork, captions, five recorded route decisions and four handoffs")
    print("PASS QR destination, five-robot rehearsal and mobile screen checks")
    print("Verified local master" if args.movie else "Expected master (receipt only)", sha)
