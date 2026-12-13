"""Verify the One Map film handoff against archived QR scans and native route replies."""
import argparse
import hashlib
import json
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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--movie", type=Path, help="Check the local upload master by SHA-256")
    args = parser.parse_args()
    try:
        sha = check_prints(args.movie)
        check_dispatch()
    except (ValueError, KeyError, OSError, StopIteration) as error:
        parser.error(f"Film handoff mismatch: {error}")
    print("PASS saved QR scans, artwork, captions, five recorded route decisions and four handoffs")
    print("Verified local master" if args.movie else "Expected master (receipt only)", sha)
