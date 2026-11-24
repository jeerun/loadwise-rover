"""Build or verify a private, history-free submission kit from the current committed HEAD."""
import argparse
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import struct
import subprocess
import sys
import tempfile
import zipfile

import package_source
import capture_core_film

ROOT = Path(__file__).resolve().parents[1]
MOVIE = "submission/LoadWise-Rover.mp4"
FIELD_MOVIE = "submission/LoadWise-Field-Report.mp4"
FILM_RECEIPT = "submission/LoadWise-Rover.json"
THUMBNAIL = "submission/thumbnail.png"
LIVE = "results/robot_motion/live-terminal.json"
FRAMES = "results/robot_motion/live-terminal-frames/"
SOURCE = "source.zip"
MANIFEST = "MANIFEST.json"
PROFILES = ("empty", "low_centered", "raised_centered", "raised_offset")
MOTION = ("low_centered_adaptive", "raised_offset_adaptive", "raised_offset_nominal")
BLIND_RUNS = ("qnx-blind-ordinary", "qnx-blind-zoned", "qnx-clear-ordinary", "qnx-clear-zoned")
FIELD_DIRS = ("results/timing-sweep/", "results/terrain-study/", "results/leveling-study/",
              "results/witness-deck/", "hardware/witness-deck/", "results/field-console/",
              "results/leveling-drive/", "results/leveling-drive-approach/", "results/leveling-native/",
              "results/leveling-native-1ms/", "results/leveling-climb/", "results/leveling-climb-native/",
              "results/leveling-climb-native-1ms/", "cad/leveling/", "results/chicane/", "results/driving-game/",
              "results/balance-scout/", "results/scout-transfer/", "results/scout-hands/", "results/scout-hands-lipped/", "results/scout-place/", "results/scout-place-retreat/", "results/scout-place-slotted/", "results/scout-place-pocket/", "results/scout-righting/",
              "results/scout-live/", "results/scout-combined/", "results/scout-floor-course/", "results/rover-site/",
              "results/scout-native/", "results/scout-interference/", "results/scout-boot/", "results/scout-arm/",
              "results/scout-balanced/", "results/core-film/", "results/rollover_validation/", "results/docking_diagnostics/")
EXPANDED = (
    capture_core_film.FILM, capture_core_film.CAPTIONS,
    *(entry[-1] for entry in capture_core_film.EDITS),
    "submission/LoadWise-Rover.html", "submission/Scout-QNX.html", "submission/Scout-Floor.html",
    "submission/Scout-Factory.html", "submission/Scout-Transfer.html", "submission/Simulation-Desk.html",
    "submission/REVIEW.md", "submission/LoadWise-Field-Report.mp4", "submission/LoadWise-Field-Report.json",
    "submission/Crossing-Timing.html", "submission/Floor-Trials.html", "submission/Suspension-Lab.html",
    "submission/Downhill-Drive.html", "submission/Grade-Drive.html",
    "submission/Chicane-Challenge.html", "submission/Drive-3D.html", "submission/Drive-Practice.mp4", "submission/Drive-Practice.json",
    "submission/Blind-Corner.html", "submission/Blind-Corner-Field-Test.mp4", "submission/Blind-Corner-Field-Test.json",
    "results/blind-corner/README.md", "results/blind-corner/EXPERIMENT.md", "results/blind-corner/plan.json",
    "results/blind-corner/audit.json", "results/blind-corner/preview.png", "results/blind-corner/browser.json",
    "results/onboarding/blind-corner-candidate/README.md", "results/onboarding/blind-corner-candidate/receipt.json",
    *(f"results/blind-corner/{run}/{name}" for run in BLIND_RUNS
      for name in ("mission.json","world.sdf","trace.csv","commands.json.gz","poses.json.gz","contacts.json",
                   "contact-packets.json.gz","native-session/native.json","native-session/interactions.jsonl.gz")),
    "submission/Aisle-Crossing.html", "submission/Aisle-Crossing.mp4", "submission/Aisle-Crossing.json",
    "results/crossing/README.md", "results/crossing/EXPERIMENT.md", "results/crossing/plan.json",
    "results/crossing/audit.json", "results/crossing/browser.json", "results/crossing/preview.png",
    "results/crossing/search-plan.json", "results/crossing/search/search.json",
    "results/crossing/contact-witness/witness.json", "results/crossing/contact-witness/first-contact.prototxt",
    *(f"results/crossing/qnx-{case}/{name}" for case in ("clear","yield","late")
      for name in ("mission.json","world.sdf","trace.csv","commands.json.gz","poses.json.gz","contacts.json",
                   "contact-packets.json.gz","native-session/native.json","native-session/interactions.jsonl.gz")),
    "submission/Rack-Decision.html", "submission/Forklift-Replay.html", "submission/Forklift-Pickup.mp4",
    "submission/Forklift-Pickup.json", "submission/forklift-lift.gif", "docs/FORKLIFT.md",
    "results/rack_decision/browser.json", "results/rack_decision/preview.png",
    "results/forklift/cad.json", "results/forklift/browser.json", "results/forklift/preview.png",
    "results/forklift_trials/audit.json", "results/forklift_trials/README.md",
    "results/forklift_trials/load-jig/report.json",
    *(f"cad/step/forklift_{height}.step" for height in ("low","high")),
    *(f"results/forklift/qnx-{height}/{name}" for height in ("low","high")
      for name in ("mission.json","world.sdf","trace.csv","commands.json.gz","poses.json.gz",
                   "native-session/native.json","native-session/interactions.jsonl.gz")),
    "submission/Takeover-Replay.html", "submission/takeover-preview.gif",
    "results/takeover/README.md", "results/takeover/plan.json", "results/takeover/search.json",
    "results/takeover/pair.json", "results/takeover/verification.json",
    "results/takeover-native/README.md", "results/takeover-native/pair.json",
    "results/takeover-native/three-outcomes.json", "results/takeover/offline-browser.json",
    "results/takeover/sensitivity_1ms/sensitivity.json",
    "LICENSE", "submission/ENTRY.md", "submission/HANDOFF.md", MOVIE, FILM_RECEIPT, THUMBNAIL,
    "docs/ASSETS.md", "docs/RELEASE_REVIEW.md", "docs/DEMO.md", "docs/JUDGES.md", "docs/SOURCES.md",
    "docs/SETUP.md", "docs/QNX_VM_WINDOWS.md", "results/rollover_replay/report.md",
    "cad/README.md", "results/cad_step/roundtrip.json", "results/robot_motion/rover-driving.gif",
    "results/robot_motion/target-screen.json", LIVE,
    "results/robot_motion/pose-audit.json", "results/robot_motion/README.md",
    "results/qnx_native/trial04/proof.json", "results/qnx_curved_replicates/report.md",
    "results/qnx_curved_replicates/comparison.json", "results/qnx_curved_replicates/payload-tradeoff.png",
    *(f"cad/step/{profile}.step" for profile in PROFILES),
    *(f"results/robot_motion/{run}/{name}" for run in MOTION
      for name in ("mission.json", "native.json", "world.sdf", "trace.csv", "poses.json.gz", "packets.csv.gz")),
)
FORBIDDEN_DIRS = {".git", ".ssh", ".venv", ".pixi", "qnx800", "qnxsoftwarecenter"}
FORBIDDEN_SUFFIXES = {".vdi",".vhd",".vhdx",".vmdk",".img",".iso",".qcow2",".ifs",".qpk",".qpkg",
                      ".msi",".exe",".dll",".elf",".o",".so",".p12",".pfx",".pem",".key",".lic"}


def check(ok, message):
    if not ok:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def members(archive):
    result = {}
    cases = set()
    for info in archive.infolist():
        name = info.filename.removesuffix("/")
        pieces = name.split("/")
        check(info.orig_filename==info.filename and name and not any(p in ("", ".", "..") or ":" in p or "\\" in p for p in pieces)
              and not any(p.lower() in FORBIDDEN_DIRS for p in pieces), "Unsafe ZIP member path")
        check(name.casefold() not in cases and not stat.S_ISLNK(info.external_attr >> 16), "Aliased ZIP member")
        cases.add(name.casefold())
        if not info.is_dir():
            result[name] = info
    check(archive.testzip() is None, "ZIP CRC verification failed")
    return result


def source_members(archive, revision):
    result = members(archive)
    check(archive.comment == revision.encode("ascii"), "Source ZIP revision mismatch")
    for name,info in result.items():
        check(name.startswith("loadwise-rover/") and PurePosixPath(name).suffix.lower() not in FORBIDDEN_SUFFIXES,
              "Possible SDK image, binary or private artifact in source ZIP")
        with archive.open(info) as stream:
            header = stream.read(4)
        check(header[:2] != b"MZ" and header != b"\x7fELF", "Unexpected executable in source ZIP")
    return result


def expanded_assets(archive,prefix=""):
    check(prefix+LIVE in archive.namelist(), "Missing committed live-terminal receipt")
    frames = json.loads(archive.read(prefix+LIVE))["frame_sha256"]
    check(frames and all(re.fullmatch(r"frame-[0-9]+\.jpg",name) for name in frames),
          "Unexpected terminal screenshot path")
    field = sorted(name[len(prefix):] for name in archive.namelist()
                   if name.startswith(prefix) and name[len(prefix):].startswith(FIELD_DIRS) and not name.endswith("/"))
    return tuple(dict.fromkeys((*EXPANDED, *(FRAMES+name for name in sorted(frames)), *field)))


def boxes(data):
    """Yield an ISO BMFF box's type and payload without decoding media streams."""
    offset = 0
    while offset < len(data):
        check(len(data)-offset >= 8, "Truncated MP4 box")
        size,tag = struct.unpack_from(">I4s", data, offset)
        header = 8
        if size == 1:
            check(len(data)-offset >= 16, "Truncated extended MP4 box")
            size = struct.unpack_from(">Q", data, offset+8)[0]
            header = 16
        if size == 0:
            size = len(data)-offset
        check(header <= size <= len(data)-offset, "Invalid MP4 box size")
        yield tag, data[offset+header:offset+size]
        offset += size


def video_duration(data):
    roots = dict(boxes(memoryview(data)))
    check(b"ftyp" in roots and b"moov" in roots, "Missing MP4 movie header")
    moov = list(boxes(roots[b"moov"]))
    heads = [value for tag,value in moov if tag == b"mvhd"]
    check(len(heads)==1 and len(heads[0]) >= 20, "Missing movie duration")
    head = heads[0]
    if head[0] == 1:
        check(len(head) >= 32, "Truncated 64-bit movie duration")
        rate,ticks = struct.unpack_from(">IQ", head, 20)
    else:
        check(head[0] == 0, "Unsupported movie header")
        rate,ticks = struct.unpack_from(">II", head, 12)
    video = any(handler[8:12] == b"vide" for tag,track in moov if tag == b"trak"
                for media,contents in boxes(track) if media == b"mdia"
                for child,handler in boxes(contents) if child == b"hdlr")
    check(rate and 0 < ticks < 180*rate and video, "The MP4 must contain video and run under three minutes")
    return ticks/rate


def motion_evidence(outer, files):
    proof_path = "results/qnx_native/trial04/proof.json"
    proof = json.loads(outer.read(proof_path))
    motion = "results/robot_motion/"
    pose_audit = {p["run_id"]:p for p in json.loads(outer.read(motion+"pose-audit.json"))}
    def matches_proof(record):
        return (record["proof_sha256"]==files[proof_path]["sha256"] and record["proof_run_id"]==proof["run_id"]
                and record["guest_identity"]==proof["guest_identity"])
    for name,field in (("target-screen.json","verified_deployed_sha256"),("live-terminal.json","guest_file_sha256")):
        screen = json.loads(outer.read(motion+name))
        check(matches_proof(screen) and screen[field] and all(proof["guest_roundtrip_sha256"][k]==v
              for k,v in screen[field].items()), "Target film proof mismatch: "+name)
    for name,digest in json.loads(outer.read(LIVE))["frame_sha256"].items():
        check(files[FRAMES+name]["sha256"]==digest, "Live terminal screenshot differs: "+name)
    for run in MOTION:
        path = motion+run+"/"
        receipt = json.loads(outer.read(path+"native.json"))
        check(matches_proof(receipt) and receipt["status"]=="passed" and
              receipt["route_governord_sha256"]==proof["guest_roundtrip_sha256"]["route_governord"] and
              receipt["poses_sha256"]==pose_audit[receipt["run_id"]]["poses_sha256"], "Native proof mismatch: "+run)
        for name,field in (("world.sdf","world_sha256"),("trace.csv","trace_sha256"),("mission.json","mission_sha256"),
                           ("poses.json.gz","poses_sha256"),("packets.csv.gz","wire_sha256")):
            check(files[path+name]["sha256"]==receipt[field],"Native asset mismatch: "+path+name)


def crossing_evidence(outer, files):
    browser = json.loads(outer.read("results/crossing/browser.json"))
    film = json.loads(outer.read("submission/Aisle-Crossing.json"))
    check(browser["http_requests"] == 0 and film["evidence"]["html_sha256"] == browser["html_sha256"]
          == files["submission/Aisle-Crossing.html"]["sha256"]
          and browser["screenshot_sha256"] == files["results/crossing/preview.png"]["sha256"],
          "Crossing replay differs from its offline verification")
    check(film["sha256"] == files["submission/Aisle-Crossing.mp4"]["sha256"]
          and abs(video_duration(outer.read("submission/Aisle-Crossing.mp4"))
                  - sum(s["seconds"] for s in film["scenes"])) <= .05, "Crossing film or duration differs")
    runs = {}
    for case, expected in (("clear","docked"),("yield","docked"),("late","protected_boundary_overrun")):
        folder = f"results/crossing/qnx-{case}/"
        mission = json.loads(outer.read(folder+"mission.json"))
        native = json.loads(outer.read(folder+"native-session/native.json"))
        contacts = json.loads(outer.read(folder+"contacts.json"))
        check(native["run_id"] == mission["run_id"] == browser["cases"][case]["run_id"]
              and native["status"] == "passed" and native["physical_outcome"] == mission["outcome"] == expected
              and native["command_audit"]["exact_matched_requests_and_replies"] == 2*mission["samples"]
              and all(files[folder+k]["sha256"] == v for k,v in native["physical_artifact_sha256"].items())
              and native["crossing_artifact_sha256"] == mission["artifact_sha256"]
              and all(files[folder+k]["sha256"] == v for k,v in mission["artifact_sha256"].items())
              and contacts["packets_sha256"] == files[folder+"contact-packets.json.gz"]["sha256"]
              and native["interactions_sha256"] == files[folder+"native-session/interactions.jsonl.gz"]["sha256"],
              "Crossing mission, native replies or contact bytes differ: "+case)
        runs[case] = mission
    for scene in film["scenes"]:
        motion = runs[scene["scenario"]]
        check(scene["run_id"] == motion["run_id"] and scene["pose_sha256"] == motion["artifact_sha256"]["poses.json.gz"],
              "Crossing film is linked to a different simulation")


def blind_corner_evidence(outer, files):
    base = "results/blind-corner/"
    browser = json.loads(outer.read(base+"browser.json"))
    audit = json.loads(outer.read(base+"audit.json"))
    film = json.loads(outer.read("submission/Blind-Corner-Field-Test.json"))
    page = "submission/Blind-Corner.html"
    check(browser["http_requests"] == 0 and browser["outcome_locked_before_reveal"]
          and browser["matched_poses_and_commands_at_every_event"]
          and browser["html_sha256"] == film["evidence"]["assets"][page] == files[page]["sha256"]
          and browser["screenshot_sha256"] == files[base+"preview.png"]["sha256"],
          "Blind corner replay differs from its offline verification")
    check(all(files[n]["sha256"] == digest for n,digest in film["evidence"]["assets"].items())
          and files["submission/Blind-Corner-Field-Test.mp4"]["sha256"] == film["sha256"]
          and abs(video_duration(outer.read("submission/Blind-Corner-Field-Test.mp4"))
                  - sum(s["seconds"] for s in film["scenes"])) <= .05,
          "Field test film or sources differ from its capture")
    missions = {}
    for run in BLIND_RUNS:
        folder = base+run+"/"
        mission = json.loads(outer.read(folder+"mission.json"))
        native = json.loads(outer.read(folder+"native-session/native.json"))
        contacts = json.loads(outer.read(folder+"contacts.json"))
        check(mission["run_id"] == native["run_id"] == audit["runs"][run]["run_id"]
              and mission["blind_plan_sha256"] == audit["plan_sha256"] == files[base+"plan.json"]["sha256"]
              and mission["outcome"] == native["physical_outcome"] == audit["runs"][run]["outcome"]
              and native["status"] == "passed" and native["response_count"] == 2*mission["samples"]
              and all(files[folder+k]["sha256"] == v for k,v in native["physical_artifact_sha256"].items())
              and native["crossing_artifact_sha256"] == mission["artifact_sha256"]
              and all(files[folder+k]["sha256"] == v for k,v in mission["artifact_sha256"].items())
              and files[folder+"contact-packets.json.gz"]["sha256"] == contacts["packets_sha256"]
              and files[folder+"native-session/interactions.jsonl.gz"]["sha256"] == native["interactions_sha256"],
              "Blind corner native record or experiment differs: "+run)
        missions[run] = mission
    for scene in film["scenes"]:
        if scene["kind"] == "matched-blind-corner-recordings":
            for policy in ("ordinary", "zoned"):
                mission = missions["qnx-blind-"+policy]
                check(scene["runs"][policy]["run_id"] == mission["run_id"]
                      and scene["runs"][policy]["poses_sha256"] == mission["artifact_sha256"]["poses.json.gz"],
                      "Blind corner film refers to a different trajectory")


def verify(path):
    with zipfile.ZipFile(path) as outer:
        entries = members(outer)
        expanded = expanded_assets(outer)
        check(set(entries) == set(expanded)|{SOURCE,MANIFEST}, "Unexpected or missing kit members")
        manifest = json.loads(outer.read(MANIFEST))
        revision = manifest["private_source_revision"]
        check(manifest["schema"] == "loadwise-submission-kit/1" and re.fullmatch("[0-9a-f]{40}",revision)
              and outer.comment == revision.encode("ascii"), "Invalid manifest or revision")
        check(set(manifest["files"]) == set(expanded)|{SOURCE}, "Incomplete manifest")
        for name,facts in manifest["files"].items():
            check(facts == {"bytes":entries[name].file_size, "sha256":sha(outer.read(name))}, "Digest mismatch: "+name)
        with zipfile.ZipFile(io.BytesIO(outer.read(SOURCE))) as source:
            contents = source_members(source,revision)
            check(set(expanded) == set(expanded_assets(source, "loadwise-rover/")), "Incomplete field evidence")
            check(len(contents) == manifest["source_file_count"], "Source inventory count differs")
            for name in expanded:
                check(sha(source.read("loadwise-rover/"+name)) == manifest["files"][name]["sha256"],
                      "Expanded file differs from committed source: "+name)
        movie = outer.read(MOVIE)
        seconds = video_duration(movie)
        receipt = json.loads(outer.read(FILM_RECEIPT))
        check(receipt["sha256"] == sha(movie) and receipt["bytes"] == len(movie)
              and abs(float(receipt["probe"]["format"]["duration"])-seconds) <= .05
              and any(s.get("codec_type")=="video" and s.get("width",0)>0 and s.get("height",0)>0
                      for s in receipt["probe"]["streams"]), "Film receipt does not match the actual MP4")
        check(seconds == manifest["film_seconds"], "Declared duration differs from MP4")
        offline = json.loads(outer.read("results/takeover/offline-browser.json"))
        take_pair = manifest["files"]["results/takeover/pair.json"]["sha256"]
        check(offline["html_sha256"] == manifest["files"]["submission/Takeover-Replay.html"]["sha256"]
              and offline["pair_sha256"] == take_pair == receipt["evidence"]["takeover_pair_sha256"]
              and offline["http_requests"] == 0 and offline["middle_outcome"] == "line_crossing"
              and receipt["preview"]["sha256"] == manifest["files"]["submission/takeover-preview.gif"]["sha256"],
              "Packaged takeover replay or film does not match its verified experiment")
        files = manifest["files"]
        crossing_evidence(outer,files)
        blind_corner_evidence(outer,files)
        field = json.loads(outer.read("submission/LoadWise-Field-Report.json"))
        movie_name = FIELD_MOVIE
        field_duration = video_duration(outer.read(movie_name))
        check(field["sha256"] == files[movie_name]["sha256"]
              and 0 < field_duration < 180
              and abs(sum(scene["seconds"] for scene in field["scenes"]) - field_duration) < .1
              and any(stream["codec_type"] == "audio" for stream in field["probe"]["streams"]),
              "Field report film or duration does not match its recording")
        core_duration = capture_core_film.verify_assets(outer.read, video_duration)
        check(manifest["recommended_film"] == dict(path=capture_core_film.FILM, seconds=core_duration),
              "Recommended four-wheel cut differs from its verified recording")
        driving = json.loads(outer.read("submission/Drive-Practice.json"))
        game = "submission/Drive-3D.html"
        clip = "submission/Drive-Practice.mp4"
        check(driving["sha256"] == files[clip]["sha256"] and driving["evidence"]["source"] == game
              and driving["evidence"]["html_sha256"] == files[game]["sha256"]
              and driving["evidence"]["embedded_raster_images"] == 0
              and abs(video_duration(outer.read(clip))-float(driving["probe"]["format"]["duration"])) <= .05,
              "Driving film differs from the tested interactive build")
        for asset, digest in field["evidence"]["assets"].items():
            check(files[asset]["sha256"] == digest, "Field report used a different source: " + asset)
        for page, receipt_path in (("Crossing-Timing", "timing-sweep/browser.json"),
                                   ("Floor-Trials", "terrain-study/playback.json"),
                                   ("Suspension-Lab", "leveling-study/playback.json"),
                                   ("Downhill-Drive", "leveling-drive-approach/rolling-playback.json"),
                                   ("Grade-Drive", "leveling-climb/grade-playback.json"),
                                   ("Chicane-Challenge", "chicane/browser.json"),
                                   ("Scout-Transfer", "scout-transfer/viewer/browser.json"),
                                   ("Drive-3D", "driving-game/browser.json")):
            browser = json.loads(outer.read("results/" + receipt_path))
            check(browser["html_sha256"] == files["submission/" + page + ".html"]["sha256"]
                  and browser["http_requests"] == 0, "Offline recording differs from the browser check: " + page)
        desk = json.loads(outer.read("results/chicane/simulation-desk/browser.json"))
        check(desk["html_sha256"] == files["submission/Simulation-Desk.html"]["sha256"]
              and "offline" in desk["checks"] and desk["exported_rows"] == 880,
              "Simulation desk differs from its offline trace test")
        site = json.loads(outer.read("results/rover-site/browser.json"))
        check(site["html_sha256"] == files["submission/LoadWise-Rover.html"]["sha256"] and site["http_requests"] == 0
              and set(site["viewports"]) == {"desktop", "mobile"}
              and all(files["submission/" + name]["sha256"] == digest for name, digest in site["embedded_pages"].items())
              and all(files[f"results/rover-site/{name}.jpg"]["sha256"] == digest for name, digest in site["screenshots_sha256"].items()),
              "Single-page site differs from its desktop and phone browser check")
        tested_game = json.loads(outer.read("results/driving-game/browser.json"))
        check(tested_game["image_requests"] == 0 and tested_game["yard_triangles"] > 1000
              and tested_game["doorway_parallax"]["relative_to_door_px"],
              "Missing geometric scene evidence")
        for camera, digest in tested_game["screenshots"].items():
            check(files[f"results/driving-game/{camera}.png"]["sha256"] == digest,
                  "Packaged camera capture differs from its browser test: " + camera)
        rack = json.loads(outer.read("results/rack_decision/browser.json"))
        fork = json.loads(outer.read("results/forklift/browser.json"))
        check(rack["html_sha256"] == files["submission/Rack-Decision.html"]["sha256"]
              and len(rack["selected_pairs"]) == 9, "Packaged rack page differs from the offline test")
        check(fork["html_sha256"] == files["submission/Forklift-Replay.html"]["sha256"]
              and fork["http_requests"] == 0 and fork["screenshot_sha256"] == files["results/forklift/preview.png"]["sha256"],
              "Packaged fork replay differs from browser verification")
        clip = json.loads(outer.read("submission/Forklift-Pickup.json"))
        check(clip["sha256"] == files["submission/Forklift-Pickup.mp4"]["sha256"]
              and clip["evidence"]["html_sha256"] == fork["html_sha256"]
              and clip["preview"]["sha256"] == files["submission/forklift-lift.gif"]["sha256"]
              and abs(video_duration(outer.read("submission/Forklift-Pickup.mp4"))-21.0) <= .05,
              "Fork film evidence or duration differs")
        fork_cad = json.loads(outer.read("results/forklift/cad.json"))["profiles"]
        for height in ("low", "high"):
            directory = "results/forklift/qnx-"+height+"/"
            mission = json.loads(outer.read(directory+"mission.json"))
            native = json.loads(outer.read(directory+"native-session/native.json"))
            check(mission["passed"] and mission["outcome"] == "docked" and native["status"] == "passed"
                  and mission["run_id"] == native["run_id"] == fork["trials"][height]["run_id"]
                  and all(files[directory+name]["sha256"] == digest for name,digest in native["physical_artifact_sha256"].items())
                  and native["interactions_sha256"] == files[directory+"native-session/interactions.jsonl.gz"]["sha256"]
                  and fork_cad[height]["sha256"] == files["cad/step/forklift_"+height+".step"]["sha256"],
                  "Fork assets differ from the native drive or CAD receipt: "+height)
        cad = json.loads(outer.read("results/cad_step/roundtrip.json"))["profiles"]
        for profile in PROFILES:
            check(cad[profile]["sha256"] == manifest["files"][f"cad/step/{profile}.step"]["sha256"],
                  "STEP differs from validated assembly: "+profile)
        motion_evidence(outer,manifest["files"])
        check(outer.read("results/robot_motion/rover-driving.gif")[:6] in (b"GIF87a",b"GIF89a"),
              "Invalid motion GIF")
        thumb = outer.read(THUMBNAIL)
        check(len(thumb)>=24 and thumb.startswith(b"\x89PNG\r\n\x1a\n") and thumb[12:16]==b"IHDR" and
              all(struct.unpack(">II",thumb[16:24])), "Invalid gallery thumbnail")
        return dict(private_source_revision=revision, film_seconds=seconds, recommended_film=manifest["recommended_film"], source_files=len(contents),
                    kit_files=len(entries), bytes=path.stat().st_size, sha256=sha(path.read_bytes()))


def package(destination):
    destination = destination.resolve()
    check(destination.suffix.lower()==".zip" and destination.parent.is_dir(), "Choose a new ZIP in an existing directory")
    check(not destination.exists(), "Destination already exists")
    revision = subprocess.check_output(["git","rev-parse","--verify","HEAD"], cwd=ROOT, text=True).strip()
    with tempfile.TemporaryDirectory(prefix="loadwise-submission-") as scratch:
        scratch = Path(scratch)
        source_file, kit = scratch/SOURCE, scratch/"candidate.zip"
        facts = package_source.package(source_file)
        check(facts["source_commit"]==revision, "HEAD changed while preparing the source ZIP")
        with zipfile.ZipFile(source_file) as source:
            available = source_members(source,revision)
            expanded = expanded_assets(source,"loadwise-rover/")
            missing = [n for n in expanded if "loadwise-rover/"+n not in available]
            check(not missing, "Missing from committed HEAD: "+", ".join(missing))
            date = available["loadwise-rover/"+MOVIE].date_time
            files = {}
            with zipfile.ZipFile(kit,"x") as outer:
                def add(name,data):
                    info = zipfile.ZipInfo(name,date_time=date)
                    info.create_system = 3
                    info.external_attr = 0o100644 << 16
                    info.compress_type = (zipfile.ZIP_STORED if name.endswith((".mp4",".zip",".gz",".gif",".png"))
                                          else zipfile.ZIP_DEFLATED)
                    outer.writestr(info,data)
                for name in (*expanded,SOURCE):
                    data = source_file.read_bytes() if name==SOURCE else source.read("loadwise-rover/"+name)
                    add(name,data)
                    files[name] = dict(bytes=len(data),sha256=sha(data))
                manifest = dict(schema="loadwise-submission-kit/1",private_source_revision=revision,
                                source_file_count=facts["files"],film_seconds=video_duration(source.read("loadwise-rover/"+MOVIE)),
                                recommended_film=dict(path=capture_core_film.FILM, seconds=video_duration(source.read("loadwise-rover/"+capture_core_film.FILM))),
                                files=files)
                add(MANIFEST,(json.dumps(manifest,indent=2,sort_keys=True)+"\n").encode())
                outer.comment = revision.encode("ascii")
        report = verify(kit)
        with destination.open("xb") as output:
            try:
                with kit.open("rb") as checked:
                    shutil.copyfileobj(checked,output)
            except BaseException:
                output.close()
                destination.unlink()
                raise
        return report


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("zip",type=Path)
    cli.add_argument("--verify",action="store_true",help="Recheck an existing kit without rebuilding it")
    args = cli.parse_args()
    try:
        print(json.dumps(verify(args.zip) if args.verify else package(args.zip),indent=2))
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, zipfile.BadZipFile, subprocess.CalledProcessError) as exc:
        sys.exit("Submission kit: "+str(exc))
