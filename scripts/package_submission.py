"""Build or verify a private, history-free submission kit from the current committed HEAD."""
import argparse
import base64
from contextlib import contextmanager
import gzip
import io
import hashlib
import json
from pathlib import Path, PurePosixPath
import posixpath
import re
import shutil
import stat
import struct
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile

import package_source
import capture_core_film
import check_floor_monitor

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.recorded_source import snapshot_path
from scripts.judge_ground_media import registered as registered_ground_media
from scripts.judge_fleet_edition import verify as verify_fleet_edition

MOVIE = "submission/LoadWise-Rover.mp4"
ONE_MAP = "results/web-sweep/one-map/"
BALANCE = "results/web-sweep/reach-balance/"
RELAY = BALANCE+"relay/"
RELAY_ASSETS = (
    ONE_MAP+"film-edit.json",
    *(RELAY+n for n in ("verified.json", "mix.json", "spans.json", "script.json", "voice.json",
                        "LoadWise-Factory-Relay.srt")),
    *(BALANCE+n for n in ("film/short.json", "film/silent.json", "film/frames.json",
                          "film/track.json.gz", "delivery/4k.json", "delivery/delivery.json.gz")),
)
FACTORY_MOVIE = "submission/Factory-Transfer.mp4"
FACTORY_PAGE = "submission/index.html"
SHIPPING_PAGE = "submission/Shipping-F.html"
SQUARE_PAGE = "submission/Factory-Square.html"
JUDGE_PAGE = "submission/Factory-Photographs.html"
FIELD_MOVIE = "submission/LoadWise-Field-Report.mp4"
FILM_RECEIPT = "submission/LoadWise-Rover.json"
THUMBNAIL = "submission/thumbnail.png"
LIVE = "results/robot_motion/live-terminal.json"
FRAMES = "results/robot_motion/live-terminal-frames/"
STUDIO = "submission/Simulation-Library.html"
STUDIO_RIG = "operator_ui/static/studio-assets.json.gz"
THREE = "operator_ui/vendor/three-r160/"
SOURCE = "source.zip"
MANIFEST = "MANIFEST.json"
PROFILES = ("empty", "low_centered", "raised_centered", "raised_offset")
MOTION = ("low_centered_adaptive", "raised_offset_adaptive", "raised_offset_nominal")
BLIND_RUNS = ("qnx-blind-ordinary", "qnx-blind-zoned", "qnx-clear-ordinary", "qnx-clear-zoned")
FIELD_DIRS = ("results/endurance-v2/","results/endurance-review/","results/endurance-film/","results/factory-studio/","cad/endurance/",
              "results/scout-grip-review/", "results/scout-pivot-grip/", "results/scout-industrial-grip/",
              "results/scout-shoulder-v2/", "results/shoulder-transfer/", "results/industrial-floor-course/", "results/industrial-retention/",
              "results/industrial-steps/", "results/industrial-push-off/", "results/industrial-linear-hop/",
              "results/timing-sweep/", "results/terrain-study/", "results/leveling-study/",
              "results/witness-deck/", "hardware/witness-deck/", "results/field-console/",
              "results/leveling-drive/", "results/leveling-drive-approach/", "results/leveling-native/",
              "results/leveling-native-1ms/", "results/leveling-climb/", "results/leveling-climb-native/",
              "results/leveling-climb-native-1ms/", "cad/leveling/", "results/chicane/", "results/driving-game/",
              "results/balance-scout/", "results/scout-transfer/", "results/scout-hands/", "results/scout-hands-lipped/", "results/scout-place/", "results/scout-place-retreat/", "results/scout-place-slotted/", "results/scout-place-pocket/", "results/scout-righting/",
              "results/scout-live/", "results/scout-combined/", "results/scout-floor-course/", "results/rover-site/",
              "results/scout-native/", "results/scout-interference/", "results/scout-boot/", "results/scout-arm/",
              "results/scout-balanced/", "results/core-film/", "results/rollover_validation/", "results/docking_diagnostics/")
# Include the committed contents once, so each new recorded shot, packet trace
# or optional GPU proposal carries its corresponding receipt into the outer kit.
CORE_EVIDENCE_DIRS = ("results/native-recheck-20261124/", "results/qnx-route-observer/", "results/isaac-feasibility/",
                      "results/replay-cameras/", "results/editorial-cameras/", "results/rack-cassette/", "results/lift-cycle/", "results/gpu-proposal/",
                      "results/platform-lift/", "results/lift-height-review/",
                      "results/onboarding/four-wheel-gate/", "results/studio/",
                      "results/scout-visuals/", "results/vehicle-atlas/", "results/product-studio/", "results/shuttle-crossing/",
                      "results/crossing/sources/")
# The QNX factory control study (LWFC): the replay page, and the whole study the page, the QNX proof and the entry link
# (plan, registered runs, pilots, campaign, frozen replay core, sources and tests), about 14 MB.
FACTORY_CONTROL = "submission/Factory-Control.html"
FACTORY_CONTROL_RECEIPT = "results/lwfc/web/factory-control.json"
# results/lwfc-policy/ holds the policy floor's compile receipt and README, results/lwfc-dev-guest/ the records of the
# policy development guest session and results/lwfc-policy-shift/ the three development shifts under the policy
# (demonstrations, not registered); runtime/lwfc/ holds their texts and checkers.
LWFC_DIRS = ("results/lwfc/", "runtime/lwfc/", "include/lwfc/", "tests/lwfc/", "results/lwfc-policy/",
             "results/lwfc-dev-guest/", "results/lwfc-policy-shift/")
# The film of three registered LWFC runs, shift-a and two of shift-f (scripts/capture_lwfc_edit.py); not the recommended
# film until the owner says so.
LWFC_FILM = "LoadWise-Factory-Control"
LWFC_FILM_DIR = "results/lwfc/film/"
EXPANDED = (
    FACTORY_PAGE, FACTORY_MOVIE, "submission/Factory-Transfer.srt",
    "sim/factory_destinations.json", "sim/endurance-v2.json", "docs/ENDURANCE_NATIVE.md",
    "runtime/factory_traffic.cpp", "runtime/check_factory_traffic.py", "runtime/factory_handoff.cpp",
    "runtime/check_factory_handoff.py", "gazebo_bridge/check_factory_shelf.py", "scripts/capture_endurance_film.py",
    capture_core_film.FILM, capture_core_film.CAPTIONS,
    *(entry[-1] for entry in capture_core_film.EDITS),
    "submission/LoadWise-Rover.html", "submission/Scout-QNX.html", "submission/Scout-Floor.html",
    "operator_ui/vendor/barlow-condensed/BarlowCondensed-SemiBold.ttf", "operator_ui/vendor/barlow-condensed/OFL.txt",
    "isaac_bridge/editorial_camera.py", "isaac_bridge/check_editorial_camera.py",
    "isaac_bridge/rack_cassette.py", "isaac_bridge/capture_rack_cassette.py", "isaac_bridge/check_rack_cassette.py",
    "operator_ui/export_cassette_mesh.py", "operator_ui/static/rack-cassette.json.gz",
    "gazebo_bridge/lift_cycle.py", "gazebo_bridge/lift_cycle_criteria.json", "gazebo_bridge/check_lift_cycle.py",
    "gazebo_bridge/check_forklift.py", "gazebo_bridge/forklift_trial.py", "gazebo_bridge/mission.py",
    "gazebo_bridge/takeover_trial.py", "sim/forklift_world.py", "sim/run_route.py",
    "gazebo_bridge/platform_trial.py", "gazebo_bridge/check_platform_lift.py", "sim/platform_lift.py",
    "isaac_bridge/lift_height_film.py", "isaac_bridge/lifting_hardware.py",
    "runtime/takeover_qnx.py", "src/route_governor.cpp", "include/guardianlab/route_control.hpp",
    "operator_ui/lift_records.py", "operator_ui/static/lift_desk.js", "operator_ui/static/lift_desk.css",
    "operator_ui/export_floor_hall.py", "operator_ui/static/floor-hall.json.gz",
    "operator_ui/check_lift_desk.mjs", "operator_ui/check_floor_monitor.mjs",
    "operator_ui/chromium.mjs", "scripts/check_floor_monitor.py",
    "operator_ui/static/floor_monitor.js", "operator_ui/static/floor_monitor.css",
    "isaac_bridge/check_industrial.py", "isaac_bridge/replay_stage.py", "isaac_bridge/resources.py",
    "operator_ui/rack_records.py", "operator_ui/robot_records.py", "operator_ui/target_records.py", "runtime/target_proof.py",
    "operator_ui/scout_studio_records.py", "operator_ui/static/scout_studio_header.js",
    "operator_ui/static/scout_studio_header.css", "operator_ui/check_scout_studio.mjs",
    "submission/Shuttle-Crossing.html", "operator_ui/export_shuttle.py", "gazebo_bridge/check_shuttle.py",
    "scripts/check_crossing_sources.py", "scripts/recorded_source.py", "scripts/provenance.py",
    "operator_ui/static/shuttle_warehouse.js", "operator_ui/static/shuttle_warehouse_child.js",
    STUDIO, STUDIO_RIG, THREE+"LICENSE", THREE+"three.min.js", "results/studio/browser.json",
    "operator_ui/export_sim_library.py", "operator_ui/export_studio_assets.py", "operator_ui/check_sim_library.mjs",
    "operator_ui/check_scout_finish.mjs", "operator_ui/capture_studio_sources.mjs", "operator_ui/check_leveling_rig.cjs",
    "operator_ui/static/studio_leveling.js", "operator_ui/static/studio_station.js", "operator_ui/static/studio_environment.js",
    "operator_ui/studio_gallery.py", "operator_ui/static/studio_stills.css", "isaac_bridge/studio_atlas.py",
    "isaac_bridge/check_atlas.py", "isaac_bridge/check_station.py", "isaac_bridge/check_product.py",
    "isaac_bridge/product_portraits.py", "isaac_bridge/product_motion.py",
    "results/vehicle-atlas/atlas.json", "results/scout-visuals/browser.json",
    "operator_ui/static/sim_library.html", "operator_ui/static/sim_library.js", "operator_ui/static/sim_library.css",
    "sim/profiles.json", "sim/parameters.py", "sim/gazebo_world.py", "isaac_bridge/stage.py",
    "isaac_bridge/industrial_racks.py", "isaac_bridge/industrial_vehicle.py", "isaac_bridge/industrial_gallery.py",
    "isaac_bridge/finish.py", "isaac_bridge/render_replay.py",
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
    "README.md", "docs/ISAAC.md", "docs/ARCHITECTURE.md", "docs/PROTOCOL.md", "docs/QNX_RUNTIME.md",
    "docs/QNX_STATUS_LAB.md", "runtime/route_observer.cpp", "runtime/run_route_observer.py",
    "operator_ui/plot_route_observer.py",
    "runtime/check_route_observer.py", "runtime/test_route_observer.py", "runtime/check_scout_interference.py",
    "runtime/scout_interference.py",
    "runtime/scout_interference.sh", "runtime/scout_balance.cpp", "runtime/scout_statusd.cpp",
    "runtime/scout_probe.cpp", "include/loadwise/scout_status.hpp", "include/loadwise/scout_balance.hpp",
    "docs/STATUS.md", "docs/TEAM_ONBOARDING.md", "docs/NEXT_ACTIONS.md",
    "results/native-recheck-20261124/proof01/proof.json", "results/isaac-feasibility/audit.json",
    *("results/gpu-proposal/" + name for name in package_source.GPU_AUDITS),
    "results/replay-cameras/render.json", "results/replay-cameras/motion/receipt.json",
    "results/replay-cameras/motion/QNX-Turn.mp4",
    "results/replay-cameras/industrial/gallery.json", "results/replay-cameras/industrial/audit.json",
    "results/replay-cameras/industrial/Aisle-Run.mp4", "results/driving-game/film-source.html",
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


def studio_cases(page):
    tag = re.search(rb"""<script\b(?=[^>]*\bid=["']recordings["'])[^>]*>""", page, re.I)
    check(tag is not None, "Simulation library has no recorded-case catalog")
    end = page.index(b"</script>", tag.end())
    cases = json.loads(page[tag.end():end])
    check(cases and len({case["directory"] for case in cases}) == len(cases), "Invalid studio case inventory")
    for case in cases:
        check(all(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", part)
                  for part in case["directory"].split("/")), "Unexpected studio source directory")
        inputs = set(case["inputs"])
        check(inputs in ({"world.sdf", "poses.json.gz"}, {"world.sdf", "frames.ndjson.gz", "geometry.json"}),
              "Studio recording lacks its physical inputs")
    return cases


def verify_recorded_producer(archive,path,expected):
    check(re.fullmatch(r"[0-9a-f]{64}",expected),"Invalid recorded producer digest")
    snapshot=snapshot_path(path,expected)
    member=snapshot.relative_to(ROOT).as_posix() if snapshot else None
    if member and member in archive.namelist():
        # Recorded snapshots contain canonical LF bytes. Both the path allowlist
        # and all SHA-256 bits must match. Read only from this reviewer archive.
        material=gzip.decompress(archive.read(member))
    else:
        material=archive.read(path).decode("utf-8-sig").replace("\r\n","\n").replace("\r","\n").encode()
    check(sha(material)==expected,"Vehicle rig differs from authored geometry: "+path)


def studio_evidence(archive, files):
    studio = archive.read(STUDIO)
    cases = studio_cases(studio)
    receipt = json.loads(archive.read("results/studio/browser.json"))
    check(receipt["page_sha256"] == files[STUDIO]["sha256"] and receipt["mode"] == "RECORDED REPLAY"
          and len(receipt["trials"]) == len(cases) and receipt["camera_checks"] >= 3*len(cases),
          "Studio browser receipt does not cover the archived page and camera set")
    for case, seen in zip(cases, receipt["trials"]):
        motion = "poses.json.gz" if "poses.json.gz" in case["inputs"] else "frames.ndjson.gz"
        check(seen["source"] == case["directory"] and seen["archive_sha256"] == case["inputs"][motion]
              and seen["frames"] == case["count"] and seen["links"] == len(case["links"]),
              "Studio browser data differs from its recorded motion")
        for name, digest in case["inputs"].items():
            source = f"results/{case['directory']}/{name}"
            check(files[source]["sha256"] == digest, "Studio recording differs from physical evidence: " + source)
    rig = archive.read(STUDIO_RIG)
    check(archive.read(THREE+"LICENSE").replace(b"\r\n", b"\n") in studio
          and archive.read(THREE+"three.min.js") in studio and base64.b64encode(rig) in studio,
          "Studio renderer, rig or third-party notice differs from the shipped page")
    cassette_gz = archive.read("operator_ui/static/rack-cassette.json.gz")
    cassette_tag = re.search(rb'<script\b[^>]*\bid="rack-cassette"[^>]*>([^<]+)</script>', studio)
    check(cassette_tag and cassette_tag.group(1).strip() == base64.b64encode(cassette_gz),
          "Studio does not embed the reviewed rack mesh")
    cassette_mesh = json.loads(gzip.decompress(cassette_gz))
    render = json.loads(archive.read("results/rack-cassette/receipt.json"))
    check(cassette_mesh["base_asset_sha256"] == sha(rig) and cassette_mesh["profile"] == render["profile"]
          and cassette_mesh["design_sha256_lf"] == render["rack_sources_lf"]["rack_cassette.py"],
          "Studio rack and photographs differ in chassis, profile or visual design")
    assets = json.loads(gzip.decompress(rig))
    vehicle = assets["vehicle"]
    base_batches = set(cassette_mesh["base"])
    extra_batches = set(cassette_mesh["geometry"])
    check(cassette_mesh["schema"] == "loadwise-rack-cassette-mesh/1" and extra_batches
          and base_batches != set(vehicle["profiles"][cassette_mesh["profile"]]["base"])
          and extra_batches <= base_batches <= extra_batches | vehicle["geometry"].keys(),
          "Orbitable rack has missing or unused chassis batches")
    check(vehicle["schema"] == "loadwise-render-meshes/1" and set(vehicle["profiles"]) == set(PROFILES),
          "Studio rig does not cover every canonical payload")
    links = {"base"} | {kind + "_" + corner for kind in ("wheel", "knuckle") for corner in ("fl", "fr", "rl", "rr")}
    for profile, groups in vehicle["profiles"].items():
        check(set(groups) == links == set(vehicle["bind"])
              and all(groups[link] and all(batch in vehicle["geometry"] for batch in groups[link]) for link in links),
              "Studio link-local meshes are incomplete: " + profile)
        for corner in ("fl", "fr", "rl", "rr"):
            check(vehicle["bind"]["wheel_" + corner] == vehicle["bind"]["knuckle_" + corner]
                  and "ChevronBlocks" in vehicle["parts"][profile]["wheel_" + corner]
                  and "TireGuard" in vehicle["parts"][profile]["knuckle_" + corner],
                  "Studio wheel or knuckle detaches from its recorded link: " + profile)
    for path, expected in vehicle["sources"].items():
        verify_recorded_producer(archive,path,expected)
    textures = assets["textures"]
    original = json.loads(archive.read("results/replay-cameras/industrial/gallery.json"))["texture_sha256"]
    from_export = {}
    for name, texture in textures.items():
        data = texture.removeprefix("data:image/png;base64,")
        from_export[name+".png"] = sha(base64.b64decode(data, validate=True))
    check(from_export == original, "Studio textures differ from the original industrial gallery")
    images = {name: shot["sha256"] for name, shot in receipt["images"].items()}
    images.update({"mobile.jpg": receipt["mobile_sha256"], "contact-sheet.jpg": receipt["contact_sheet_sha256"]})
    for name, digest in images.items():
        check(re.fullmatch(r"[a-z0-9-]+\.jpg", name) and files["results/studio/"+name]["sha256"] == digest,
              "Studio screenshot differs from its browser capture")
    photos = json.loads(archive.read("results/vehicle-atlas/atlas.json"))
    check(photos["schema"] == "loadwise-vehicle-atlas/1" and photos["mode"] == "RECORDED REPLAY"
          and photos["resolution"] == [1920,1080] and len(photos["shots"]) == len(cases),
          "Incomplete recorded RTX photo series")
    for seen, shot in enumerate(sorted(photos["shots"], key=lambda s: s["index"])):
        case = cases[seen]
        filename = f"{seen:02}.jpg"
        check(shot["index"] == seen and shot["file"] == filename and shot["inputs"] == case["inputs"]
              and shot["directory"] == case["directory"] and shot["run"] == case["run"]
              and shot["render_mode_setting"] == "PathTracing"
              and files["results/vehicle-atlas/" + filename]["sha256"] == shot["sha256"],
              "RTX asset or physical source differs from the replay case: " + filename)
        stride = 4 + len(case["links"]) * 28
        pose = gzip.decompress(base64.b64decode(case["motion"], validate=True))
        frame = shot["frame"]
        check(0 <= frame < case["count"], "Unknown RTX source sample: " + filename)
        start = frame * stride
        anchor = case["links"].index(case["anchor"])
        stamp = struct.unpack_from("<f", pose, start)[0]
        coordinates = struct.unpack_from("<7f", pose, start + 4 + 28 * anchor)
        check(abs(stamp - shot["time_sim_s"]) < 2e-5 and shot["physical"]["anchor"] == case["anchor"]
              and all(abs(a-b) < 2e-5 for a,b in zip(coordinates, shot["physical"]["anchor_pose_m_xyzw"], strict=True)),
              "RTX photo pose differs from measured position or orientation: " + filename)
    for shot in json.loads(archive.read("results/scout-visuals/browser.json"))["shots"]:
        check(files["results/scout-visuals/" + shot["image"]]["sha256"] == shot["image_sha256"]
              and files["submission/" + shot["page"] + ".html"]["sha256"] == shot["page_sha256"],
              "Scout capture differs from the tested offline page")
    rig_dir = "results/scout-visuals/rig/"
    angles = json.loads(archive.read(rig_dir + "angles.json"))
    clearance = json.loads(archive.read(rig_dir + "clearance.json"))
    check(angles["page_sha256"] == clearance["geometry_page_sha256"] == photos["source_page_sha256"]
          and clearance["samples"] == sum(t["samples"] for t in clearance["trials"])
          and clearance["maximum_additional_floor_mm"] <= .01 and clearance["maximum_additional_fixture_mm"] <= .10,
          "Scout clearance or viewpoint receipt differs from the photographed experiment")
    check({s["name"] for s in angles["shots"]} == {"grip-front","grip-side","grip-rear"}
          and all(files[rig_dir + s["name"] + ".jpg"]["sha256"] == s["sha256"] for s in angles["shots"]),
          "Scout viewpoint differs from the recorded image")


def product_evidence(archive, files):
    """Trace product photography and the recovery movie back to their recorded samples."""
    records = json.loads(archive.read("results/vehicle-atlas/atlas.json"))["shots"]
    root = "results/product-studio/"
    for name in files:
        if not name.startswith(root):
            continue
        folder = name.rsplit("/", 1)[0] + "/"
        if name.endswith("/portraits.json"):
            shot_list = json.loads(archive.read(name))
            check(shot_list["mode"] == "RECORDED REPLAY" and shot_list["photos"], "Missing product photographs")
            for photo in shot_list["photos"]:
                source = records[photo["index"]]
                check(photo["inputs"] == source["inputs"] and photo["directory"] == source["directory"]
                      and photo["run"] == source["run"] and photo["frame"] == source["frame"]
                      and abs(photo["time_sim_s"] - source["time_sim_s"]) < 2e-5
                      and photo["render_mode"] == "PathTracing"
                      and files[folder + photo["file"]]["sha256"] == photo["sha256"],
                      "Product photograph differs from its source trial: " + photo["file"])
        if name.endswith("/motion.json"):
            film = json.loads(archive.read(name))
            source = next(s for s in records if s["directory"] == film["directory"])
            original = "results/" + film["directory"] + "/"
            source_frames = [json.loads(line) for line in
                             gzip.decompress(archive.read(original + "frames.ndjson.gz")).splitlines()]
            frames = {f["seq"]:f for f in source_frames}
            check(film["schema"] == "loadwise-product-motion/1" and film["mode"] == "RECORDED REPLAY"
                  and film["run"] == source["run"] and film["inputs"] == source["inputs"]
                  and film["native_receipt_sha256"] == files[original.rsplit("/motion/",1)[0] + "/native.json"]["sha256"]
                  and files[folder + film["file"]]["sha256"] == film["sha256"]
                  and len(film["frames"]) == 100 and abs(video_duration(archive.read(folder + film["file"])) - 4.) < .01,
                  "Scout recovery clip differs from the native trial or recorded duration")
            for i, shown in enumerate(film["frames"]):
                observed = frames[shown["source_seq"]]
                check(shown["frame"] == i and abs(shown["time_sim_s"] - (16. + i*.04)) < 2e-5
                      and shown["time_sim_s"] == observed["time_s"] and shown["phase"] == observed["phase"]
                      and shown["poses_sha256"] == sha(json.dumps(observed["poses"],separators=(",",":")).encode()),
                      "Scout recovery clip has an unobserved physical frame")


def expanded_assets(archive,prefix=""):
    check(prefix+LIVE in archive.namelist(), "Missing committed live-terminal receipt")
    frames = json.loads(archive.read(prefix+LIVE))["frame_sha256"]
    check(frames and all(re.fullmatch(r"frame-[0-9]+\.jpg",name) for name in frames),
          "Unexpected terminal screenshot path")
    cases = studio_cases(archive.read(prefix + STUDIO))
    directories = FIELD_DIRS + CORE_EVIDENCE_DIRS + tuple("results/" + case["directory"] + "/" for case in cases)
    if prefix+FACTORY_CONTROL in archive.namelist():
        directories += LWFC_DIRS
    paths = (name[len(prefix):] for name in archive.namelist() if name.startswith(prefix) and not name.endswith("/"))
    field = sorted(name for name in paths if name.startswith(directories)
                   or re.fullmatch(r"operator_ui/static/studio_[a-z0-9_]+\.js", name))
    studio_code=()
    if prefix+"results/factory-studio/studio.json" in archive.namelist():
        studio_code=("isaac_bridge/capture_factory_hall.py","isaac_bridge/factory_survey_mesh.py",
                     "isaac_bridge/factory_studio_finishes.py",
                     "isaac_bridge/check_factory_studio.py","isaac_bridge/check_endurance_media.py",
                     "operator_ui/export_factory_optics.mjs","operator_ui/check_factory_studio.mjs",
                     "operator_ui/check_factory_surface.mjs","operator_ui/check_factory_workspace.mjs",
                     "operator_ui/static/factory_camera_desk.js","operator_ui/static/factory_surface.js",
                     "operator_ui/static/factory_fittings.js","operator_ui/static/factory_interior.js",
                     "operator_ui/static/factory_floor_tools.js","operator_ui/static/factory_hall.js",
                     "operator_ui/static/factory_tooling.js","operator_ui/static/factory_map.js",
                     "operator_ui/static/endurance_scene.js","operator_ui/static/endurance.html","operator_ui/static/endurance.js",
                     "operator_ui/static/dispatch_console.css","operator_ui/display_font.py","operator_ui/static/endurance.css","operator_ui/export_endurance.py","operator_ui/factory_workcells.py",
                     THREE+"RGBELoader.js",
                     *(name[len(prefix):] for name in archive.namelist()
                       if name.startswith(prefix+"assets/factory-optics/") and not name.endswith("/")))
    if prefix+"operator_ui/factory_annex.json" in archive.namelist():
        studio_code += ("operator_ui/factory_annex.json", "operator_ui/static/factory_annex.js",
                        "operator_ui/check_factory_expansion.mjs", "tests/test_packing_layout.py")
    if prefix+"submission/Packing-Fleet.html" in archive.namelist():
        studio_code += ("submission/Packing-Fleet.html","operator_ui/export_packing_fleet.py",
                        "operator_ui/static/packing_fleet.html","operator_ui/check_packing_fleet.mjs",
                        "gazebo_bridge/packing_passage.py","gazebo_bridge/check_packing_passage.py",
                        "isaac_bridge/capture_packing_studio.py","isaac_bridge/capture_portal_fleet.py",
                        "isaac_bridge/packing_layout_mesh.cjs","isaac_bridge/film_portal_fleet.py",
                        "isaac_bridge/packing_render_monitor.py")
    if prefix+"submission/Mixed-Floor.html" in archive.namelist():
        studio_code += (
            "submission/Mixed-Floor.html", "submission/Mixed-Floor-3D.html",
            "operator_ui/export_mixed_floor.py", "operator_ui/export_mixed_orbit.py",
            "operator_ui/bake_mixed_orbit.py", "operator_ui/mixed_dispatch.json",
            "operator_ui/static/mixed_floor.html", "operator_ui/static/mixed_orbit.html",
            "operator_ui/static/mixed_orbit.js", "operator_ui/static/mixed_orbit.css", "operator_ui/static/outbound_hall.js",
            "operator_ui/check_mixed_floor.mjs", "operator_ui/check_mixed_orbit.mjs",
            "gazebo_bridge/mixed_floor.py", "gazebo_bridge/mixed_floor_world.py", "gazebo_bridge/mixed_floor_check.py",
            "isaac_bridge/mixed_floor_studio.py", "isaac_bridge/capture_mixed_floor.py", "isaac_bridge/forklift_casting.py",
            "isaac_bridge/check_mixed_photos.py",
        )
    if prefix+"results/endurance-v2/outbound-dispatch/report.json" in archive.namelist():
        studio_code += ("gazebo_bridge/outbound_dispatch.py", "gazebo_bridge/outbound_dispatch_world.py",
                        "gazebo_bridge/outbound_dispatch_check.py")
    if prefix+"results/endurance-v2/outbound-service/report.json" in archive.namelist():
        studio_code += ("gazebo_bridge/outbound_service.py", "gazebo_bridge/outbound_service_check.py",
                        "runtime/outbound_service_qnx.py")
    if prefix+"results/endurance-v2/outbound-arm/report.json" in archive.namelist():
        studio_code += ("sim/outbound_arm.py","gazebo_bridge/outbound_arm.py","gazebo_bridge/outbound_arm_check.py",
                        "runtime/outbound_arm_qnx.cpp","runtime/outbound_arm_qnx.py","runtime/outbound_arm_qnx_check.py",
                        "operator_ui/static/outbound_arm.js","operator_ui/workcell_records.py","operator_ui/static/outbound_equipment.js")
    if prefix+"results/endurance-v2/dispatch-sheet/sheet.json" in archive.namelist():
        studio_code += ("gazebo_bridge/dispatch_sheet.py","operator_ui/dispatch_routes.py")
    if prefix+"results/endurance-v2/floor-lift/report.json" in archive.namelist():
        studio_code += ("sim/floor_lift.py","runtime/floor_lift.cpp","runtime/floor_lift_station.py",
                        "gazebo_bridge/floor_lift_trial.py","gazebo_bridge/check_floor_lift.py")
    if prefix+"results/endurance-v2/battery-exchange/report.json" in archive.namelist():
        studio_code += ("sim/battery_exchange.py","runtime/battery_interlock.cpp","runtime/battery_interlock.py",
                        "runtime/check_battery_interlock.py","gazebo_bridge/battery_exchange.py","gazebo_bridge/battery_exchange_check.py")
    if prefix+"results/endurance-v2/mobile-battery/report.json" in archive.namelist():
        studio_code += ("sim/mobile_battery.py","runtime/mobile_battery_qnx.py","runtime/check_mobile_battery_qnx.py","runtime/mobile_battery_timing.py",
                        "gazebo_bridge/mobile_battery.py","gazebo_bridge/check_mobile_battery.py")
    if prefix+SQUARE_PAGE in archive.namelist():
        studio_code += (SQUARE_PAGE, "sim/factory_square.json", "sim/square_equipment.json", "sim/square_layout.py",
                        "gazebo_bridge/square_gauge.py", "gazebo_bridge/square_gauge_criteria.json",
                        "runtime/square_dispatch.cpp", "runtime/square_dispatch.py",
                        "gazebo_bridge/check_square_dispatch.py", "gazebo_bridge/square_dispatch_cases.json",
                        "operator_ui/export_factory_square.py", "operator_ui/check_factory_square.mjs",
                        "operator_ui/static/factory_square.html", "operator_ui/static/factory_square.css",
                        "operator_ui/static/factory_square.js", "operator_ui/static/square_asset.js",
                        "operator_ui/static/square_factory_optics.js", "isaac_bridge/capture_square_factory.py",
                        "isaac_bridge/export_square_factory_stage.mjs")
    if prefix+JUDGE_PAGE in archive.namelist() or prefix+"operator_ui/static/square_pilot.js" in archive.namelist():
        studio_code += (JUDGE_PAGE, "docs/JUDGE_DRIVE.md", "scripts/stage_judge_site.py", "scripts/judge_workcells.py",
                        "operator_ui/static/square_console.css", "operator_ui/static/square_live_panel.js",
                        "operator_ui/static/square_pilot.js", "operator_ui/check_square_pilot.mjs",
                        "operator_ui/check_square_live_ui.mjs", "operator_ui/square_live.py", "operator_ui/check_square_live.py")
        if b"from operator_ui.practice_edition" in archive.read(prefix+"operator_ui/export_factory_square.py"):
            studio_code+=("operator_ui/practice_edition.py","operator_ui/check_practice_visibility.mjs","operator_ui/static/square_pilot.34fd60e.js.gz",
                          "operator_ui/static/square_drive_follow.js")
        stage_builder = prefix + "scripts/stage_judge_site.py"
        if stage_builder in archive.namelist() and b"from scripts.driver_photographs import" in archive.read(stage_builder):
            studio_code+=("scripts/driver_photographs.py","isaac_bridge/capture_driver_gallery.py",
                          "operator_ui/practice_shutter.mjs","operator_ui/capture_driver_gallery.mjs",
                          "operator_ui/static/driver_showroom.html","operator_ui/static/driver_showroom.css")
            photographs = "results/endurance-review/factory-square/driver-gallery/"
            studio_code += tuple(photographs + name for name in (
                "photographs.json", "exterior.jpg", "front.jpg", "rear.jpg", "exterior-preview.jpg",
                "front-preview.jpg", "rear-preview.jpg", "reverse-angle.jpg", "sensor-rtx.jpg",
                "workstation/browser.json", "workstation/manifest.json", "workstation/desktop.jpg", "workstation/detail.jpg",
                "workstation/phone.jpg", "workstation/driver-gallery.jpg"))
        if stage_builder in archive.namelist() and b"from isaac_bridge.capture_onboard_optics import" in archive.read(stage_builder):
            studio_code += ("isaac_bridge/capture_onboard_optics.py", "operator_ui/static/square_onboard_optics.js",
                            "operator_ui/check_onboard_motion.mjs",
                            "results/endurance-review/factory-square/driver-gallery/onboard-drive.mp4",
                            "results/endurance-review/factory-square/driver-gallery/drive.json")
            folder = "results/endurance-review/factory-square/onboard-optics/"
            registration = folder + "optics.json"
            studio_code += (registration, folder + "floor.webp", folder + "floor.packet.js")
            for view in json.loads(archive.read(prefix + registration))["views"]:
                studio_code += tuple(folder + name for name in (view["color"], view["depth"], view["id"] + ".packet.js"))
    if prefix+"operator_ui/static/square_aisle_finish.js" in archive.namelist():
        studio_code += ("operator_ui/static/square_aisle_finish.js", "operator_ui/static/square_carrier_finish.js",
                        "operator_ui/capture_square_aisle.mjs")
    if prefix+"scripts/judge_photo_renditions.py" in archive.namelist():
        studio_code += ("scripts/judge_photo_renditions.py","scripts/check_review_master.py",
                        "operator_ui/check_judge_gallery.mjs")
    if prefix+"scripts/judge_drive_assets.py" in archive.namelist():
        studio_code += ("scripts/judge_drive_assets.py","operator_ui/static/square_drive_camera.js",
                        "isaac_bridge/square_optical_provenance.py","isaac_bridge/export_drive_owners.mjs",
                        "isaac_bridge/capture_square_drive_plates.py","isaac_bridge/check_square_drive_registration.mjs",
                        "operator_ui/check_drive_photometry.mjs")
    if prefix+"operator_ui/static/square_drive_stick.js" in archive.namelist():
        studio_code+=("operator_ui/static/square_drive_stick.js","operator_ui/check_square_stick.mjs")
    if prefix+"operator_ui/static/square_fleet_dispatch.js" in archive.namelist():
        studio_code+=("operator_ui/static/square_fleet_dispatch.js","operator_ui/check_square_fleet.mjs",
                      "operator_ui/public_square_identity.mjs")
    if prefix+"submission/Fleet-Dispatch.html" in archive.namelist():
        studio_code+=("submission/Fleet-Dispatch.html","operator_ui/static/square_fleet_dispatch.4241f42d.js.gz",
                      "operator_ui/check_fleet_operations.mjs","scripts/judge_fleet_edition.py")
        if b'<body class="fleetEdition">' in archive.read(prefix+"submission/Fleet-Dispatch.html"):
            studio_code+=("operator_ui/static/fleet_entry.html","operator_ui/static/fleet_entry.css")
        if b'id="fleetSection"' in archive.read(prefix+"submission/Fleet-Dispatch.html"):
            studio_code+=("operator_ui/shipping_rack_source.py","operator_ui/static/fleet_rack_geometry.js",
                          "operator_ui/static/fleet_rack_stock.js","operator_ui/static/fleet_carton_finish.js",
                          "operator_ui/check_shipping_rack_geometry.mjs","operator_ui/check_public_floor_lift.mjs")
            if prefix+"results/endurance-review/factory-square/rack-inspection/receipt.json" in archive.namelist():
                studio_code+=("operator_ui/capture_rack_inspection.mjs",)
        if b'href="QNX-Coverage.html"' in archive.read(prefix+"submission/Fleet-Dispatch.html"):
            studio_code+=("submission/QNX-Coverage.html","operator_ui/qnx_coverage.py",
                          "operator_ui/export_qnx_coverage.py","operator_ui/static/qnx_coverage.html",
                          "operator_ui/check_qnx_coverage.mjs")
            folder = coverage_receipt_folder(archive.read(prefix+"submission/QNX-Coverage.html"))
            coverage=json.loads(archive.read(prefix+"results/endurance-review/factory-square/"+folder+"browser.json"))
            studio_code+=tuple(coverage["sources"])
    if prefix+"submission/Twin-Lifts.html" in archive.namelist():
        studio_code+=("submission/Twin-Lifts.html","operator_ui/static/twin_lifts.html","operator_ui/export_twin_lifts.py",
                      "operator_ui/check_twin_lifts.mjs","runtime/twin_forklift.cpp","runtime/twin_forklift.py",
                      "gazebo_bridge/twin_forklift.py","gazebo_bridge/twin_forklift_world.py",
                      "gazebo_bridge/check_twin_forklift.py")
    if prefix+"results/endurance-review/factory-square/twin-optics/camera.json" in archive.namelist():
        studio_code+=("isaac_bridge/capture_twin_forklift.py",)
    if prefix+"submission/Twin-Mobile-Pick.html" in archive.namelist():
        studio_code+=("submission/Twin-Mobile-Pick.html","operator_ui/export_twin_mobile_pick.py",
                      "operator_ui/static/twin_mobile_pick.html","operator_ui/check_twin_mobile_pick.mjs",
                      "runtime/twin_mobile_pick.cpp","runtime/twin_mobile_pick.py","runtime/replay_twin_mobile.py",
                      "gazebo_bridge/twin_mobile_pick.py","gazebo_bridge/twin_mobile_world.py",
                      "gazebo_bridge/check_twin_mobile_pick.py","isaac_bridge/capture_twin_mobile_pick.py")
    if prefix+"submission/Paired-Pickup.mp4" in archive.namelist():
        studio_code+=("submission/Paired-Pickup.mp4","scripts/paired_pickup_film.py",
                      "results/endurance-review/twin-mobile-pick/film.json","operator_ui/check_first_visit.mjs")
    if prefix+"submission/Shipping-Rack-Camera.html" in archive.namelist():
        studio_code+=("submission/Shipping-Rack-Camera.html","operator_ui/export_rack_camera.py",
                      "operator_ui/check_rack_camera.mjs","operator_ui/static/rack_camera.html",
                      "isaac_bridge/capture_shipping_stock.py","isaac_bridge/shipping_stock_picks.py",
                      "isaac_bridge/export_shipping_stock.mjs")
    if prefix+"submission/Shipping-Pick.html" in archive.namelist():
        studio_code+=("submission/Shipping-Pick.html","operator_ui/export_shipping_pick.py",
                      "operator_ui/static/shipping_pick.html","operator_ui/check_shipping_pick.mjs",
                      "gazebo_bridge/shipping_pick.py","gazebo_bridge/shipping_pick_world.py",
                      "gazebo_bridge/check_shipping_pick.py","runtime/shipping_pick.cpp",
                      "runtime/shipping_pick.py","runtime/replay_shipping_pick.py",
                      "gazebo_bridge/crossing_contacts.py","gazebo_bridge/leveling_trial.py","scripts/host.py",
                      "sim/balancing_scout.py","sim/scout_hands.py","sim/scout_world.py",
                      "runtime/check_scout_arm.py","runtime/check_scout_qnx.py","scripts/evidence_compare.py",
                      "isaac_bridge/shipping_pick_optics.py","isaac_bridge/capture_shipping_pick.py",
                      "isaac_bridge/check_shipping_pick_film.py")
    if prefix+"submission/Shipping-Forklift.html" in archive.namelist():
        studio_code+=("submission/Shipping-Forklift.html","operator_ui/export_mobile_shipping.py",
                      "operator_ui/static/mobile_shipping.html","operator_ui/check_mobile_shipping.mjs",
                      "runtime/shipping_mobile.cpp","runtime/shipping_mobile.py","runtime/replay_shipping_mobile.py",
                      "gazebo_bridge/shipping_mobile.py","gazebo_bridge/shipping_mobile_world.py",
                      "gazebo_bridge/check_shipping_mobile_pick.py","isaac_bridge/capture_mobile_shipping.py",
                      "isaac_bridge/mobile_shipping_scene.py","sim/forklift_world.py","sim/shipping_f.json",
                      "runtime/shipping_pallet.py","runtime/shipping_pallet.cpp","gazebo_bridge/shipping_pallet_pick.py","gazebo_bridge/pallet_weight.py",
                      "gazebo_bridge/shipping_pallet_world.py","gazebo_bridge/check_shipping_pallet_pick.py",
                      "isaac_bridge/pallet_shipping_scene.py","operator_ui/shipping_pocket.py")
    if prefix+"submission/Pallet-Rack.html" in archive.namelist():
        studio_code+=("submission/Pallet-Rack.html","operator_ui/export_pallet_rack.py","operator_ui/export_pallet_truck.py",
                      "operator_ui/pallet_rack_record.py","operator_ui/pallet_rack_camera.py",
                      "operator_ui/plot_pallet_stability.py",
                      "operator_ui/static/pallet_rack.html","operator_ui/static/pallet_rack_viewer.js",
                      "operator_ui/static/pallet_rack_orbit.js","operator_ui/check_pallet_rack.mjs",
                      "gazebo_bridge/shipping_matrix_world.py","gazebo_bridge/shipping_matrix_pick.py",
                      "gazebo_bridge/shipping_matrix_batch.py","gazebo_bridge/shipping_matrix_mechanics.py",
                      "gazebo_bridge/check_shipping_matrix.py","runtime/shipping_matrix.cpp","runtime/shipping_matrix.py",
                      "runtime/replay_shipping_matrix.py",
                      "isaac_bridge/pallet_rack_optics.py","isaac_bridge/capture_pallet_rack.py",
                      "isaac_bridge/check_pallet_shutters.py")
    if prefix+"submission/Pallet-Fleet.html" in archive.namelist():
        studio_code+=("submission/Pallet-Fleet.html","operator_ui/export_pallet_fleet.py",
                      "operator_ui/static/pallet_fleet.js","operator_ui/check_pallet_fleet.mjs")
    if prefix+"submission/Fleet-Orders.html" in archive.namelist():
        if b"factory-freight.js" in archive.read(prefix+"submission/Fleet-Orders.html"):
            studio_code+=("submission/factory-freight.js","submission/Roller-Commands.html",
                          "operator_ui/export_freight_orders.py","operator_ui/export_roller_commands.py",
                          "operator_ui/static/factory_freight_jobs.js","operator_ui/static/factory_freight_jobs.css",
                          "operator_ui/static/rail_loading_sequence.js","operator_ui/static/rail_loading_visual.js",
                          "operator_ui/static/rail_loading_visual.css","operator_ui/static/roller_commands.html",
                          "operator_ui/check_factory_freight_orders.mjs","operator_ui/check_roller_commands.mjs",
                          "operator_ui/check_rail_loading_sequence.mjs",
                          "runtime/rail_loading_zones.cpp","runtime/rail_loading_zones.py","runtime/check_rail_loading_zones.py")
        if b"Shipping-Turn-Evidence.html" in archive.read(prefix+"submission/Fleet-Orders.html"):
            studio_code+=("submission/Shipping-Turn-Evidence.html", "operator_ui/static/shipping_turn_evidence.html",
                          "operator_ui/export_shipping_turn_evidence.py", "operator_ui/shipping_turn_evidence.py",
                          "operator_ui/test_shipping_turn_evidence.py", "operator_ui/check_shipping_turn_evidence.mjs",
                          "operator_ui/shipping_turn_archive.py")
        # Earlier kits kept the first-run guide for the older desk in the source ZIP.
        start_guide = prefix + "START_HERE.md"
        if start_guide in archive.namelist() and b"submission/Fleet-Orders.html" in archive.read(start_guide):
            # Older kits link their continuation guide under its original filename.
            guide_link = re.search(rb"\[(?:team handoff|teammate prompt)\]\(([A-Z_]+\.txt)\)", archive.read(start_guide))
            if not guide_link:
                raise ValueError("The first-run guide must link the team handoff")
            studio_code += ("START_HERE.md", guide_link[1].decode("ascii"))
        studio_code+=("submission/Fleet-Orders.html","operator_ui/export_fleet_orders.py",
                      "operator_ui/static/pallet_orders.js","operator_ui/static/pallet_orders.css",
                      "operator_ui/check_pallet_quick.mjs","scripts/judge_fleet_orders.py",
                      "operator_ui/static/fleet_orders_online.html","operator_ui/static/fleet_orders_intro.html",
                      "operator_ui/static/fleet_brand.css","operator_ui/static/loadwise_ident.html")
        if b"fleet_orders_online-20261127.html" in archive.read(prefix+"operator_ui/check_pallet_quick.mjs"):
            # The loader of the November 27 hosted release, which its online receipts are checked against.
            studio_code+=("operator_ui/static/fleet_orders_online-20261127.html",)
        if b"fleet_orders_online-20261211.html" in archive.read(prefix+"operator_ui/check_pallet_quick.mjs"):
            studio_code+=("operator_ui/static/fleet_orders_online-20261211.html","operator_ui/check_map_launch.mjs",
                          "scripts/judge_shared_pages.py","operator_ui/check_shared_pages.mjs")
        if b"operator_ui.export_traffic_stop" in archive.read(prefix+"scripts/stage_judge_site.py"):
            photos = "results/endurance-review/factory-square/traffic-stop/"
            studio_code+=("isaac_bridge/capture_traffic_stop.py", "isaac_bridge/traffic_court.py",
                          "operator_ui/traffic_stop.py", "operator_ui/traffic_stop_optics.py",
                          "operator_ui/test_traffic_stop.py", "operator_ui/export_traffic_stop.py",
                          "operator_ui/check_traffic_stop.mjs", "runtime/lwfc/inspect_stop.py",
                          "operator_ui/static/traffic_stop.html", "operator_ui/static/traffic_stop.css",
                          "operator_ui/static/traffic_stop.js", "operator_ui/static/shared_pages/Shipping-Turn-Evidence.bin",
                          photos+"camera.json")
            studio_code+=tuple(photos+f"cv2-1-{ms}.webp" for ms in range(24800,26801,100) if ms not in (26200,26300))
        if b"Fleet-Orders-extension.bin" in archive.read(prefix+"scripts/judge_fleet_orders.py"):
            # The committed gzip encoding the stage reuses on every Python and zlib build.
            studio_code+=("operator_ui/static/shared_pages/Fleet-Orders-extension.bin",)
        if b"Fleet-Orders-edits.bin" in archive.read(prefix+"scripts/judge_fleet_orders.py"):
            studio_code+=("operator_ui/static/shared_pages/Fleet-Orders-edits.bin","operator_ui/static/fleet_orders_online-inline.html")
        if b"factory_entry.html" in archive.read(prefix+"scripts/stage_judge_site.py"):
            studio_code+=("operator_ui/static/factory_entry.html",)
            if b"entry-motion.js" in archive.read(prefix+"operator_ui/static/factory_entry.html"):
                studio_code+=("operator_ui/entry_motion.py","operator_ui/check_entry_motion.mjs",
                              "operator_ui/check_paired_dispatch_entry.mjs","operator_ui/static/entry_motion.js",
                              "operator_ui/static/entry_motion.css","operator_ui/static/paired_dispatch.js",
                              "operator_ui/static/paired_dispatch.html")
                studio_code+=tuple("results/endurance-review/factory-square/entry-motion/"+file
                                   for file in ("receipt.json","opening.mp4","opening.jpg"))
                visit="results/endurance-review/twin-mobile-pick/first-visit/offline/"
                studio_code+=tuple(visit+file for file in ("browser.json","desktop-motion.jpg","phone-motion.jpg"))
                pair="results/endurance-review/twin-mobile-pick/paired-entry/"
                studio_code+=tuple(pair+file for file in ("receipt.json","paired-map.jpg","paired-cameras.jpg",
                                                          "paired-cameras-phone.jpg"))
                if b'join(original,"fleet-operator.css")' in archive.read(prefix+"operator_ui/check_paired_dispatch_entry.mjs"):
                    studio_code+=(pair+"fleet-operator.css",)
                if b"paired-optics.min.js" in archive.read(prefix+"operator_ui/static/paired_dispatch.html"):
                    studio_code+=("operator_ui/static/paired_scene.js","operator_ui/static/paired_materials.js",
                                  "operator_ui/static/paired_tracking.js","operator_ui/check_paired_optics.mjs",
                                  "operator_ui/capture_paired_optics.mjs",
                                  "operator_ui/paired_optics_build.py","operator_ui/static/paired-optics.min.js",
                                  "operator_ui/static/paired-optics-build.json")
                    optics="results/endurance-review/twin-mobile-pick/paired-optics/"
                    studio_code+=tuple(optics+file for file in (
                        "baseline.json","candidate.json","baseline-two-front-12s.jpg","candidate-two-front-12s.jpg",
                        "candidate-tracking-opening.jpg","candidate-expanded-forklift-16s.jpg",
                        "candidate-chase-forklift-16s.jpg","candidate-chase-forklift-2-16s.jpg",
                        "LoadWise-factory-run.mp4","factory-run-capture.json","factory-run-poster.jpg"))
                    if b"forklift_drive_edition" in archive.read(prefix+"scripts/stage_judge_site.py"):
                        studio_code+=("operator_ui/forklift_drive_edition.py","operator_ui/forklift_turn_attachments.py",
                                      "operator_ui/static/fleet_corner_motion.js","operator_ui/static/fleet_bay_light.js",
                                      "operator_ui/static/forklift-drive.min.js","operator_ui/static/forklift-drive-build.json",
                                      "operator_ui/check_forklift_turn_model.mjs","operator_ui/check_forklift_turns.mjs")
                        curves="results/endurance-review/twin-mobile-pick/curved-travel/"
                        drive_source = archive.read(prefix+"operator_ui/forklift_drive_edition.py")
                        if b'checked_bundle(bundle="opening-plan")' in drive_source:
                            studio_code+=("operator_ui/static/fleet_opening_plan.js", "operator_ui/check_floor_opening.mjs",
                                          "operator_ui/check_camera_start.mjs", "operator_ui/check_lens_ready.mjs",
                                          "operator_ui/static/fleet-opening-plan.min.js", "operator_ui/static/fleet-opening-plan-build.json")
                        if b'checked_bundle(bundle="dispatch-style")' in drive_source:
                            studio_code+=("operator_ui/static/fleet-dispatch.min.css", "operator_ui/static/fleet-dispatch-style-build.json")
                        if b'checked_bundle(bundle="shortcut-style")' in drive_source:
                            studio_code+=("operator_ui/static/fleet-map-shortcuts.min.css", "operator_ui/static/fleet-map-shortcuts-build.json")
                        if b"Fleet-Drive-scheduler.bin" in drive_source:
                            studio_code+=("operator_ui/static/shared_pages/Fleet-Drive-scheduler.bin",
                                          "operator_ui/static/fleet_map_shortcuts.css",
                                          "operator_ui/check_mobile_entry.mjs")
                        if b'checked_bundle(bundle="fleet-dispatch")' in drive_source:
                            studio_code+=("operator_ui/fleet_batch_attachments.py","operator_ui/check_fleet_batch.mjs",
                                          "operator_ui/check_dispatch_language.mjs","operator_ui/check_dispatch_composer.mjs",
                                          "scripts/test_judge_fleet_orders.py")
                            studio_code+=tuple("operator_ui/static/"+file for file in (
                                "fleet_orders_members.js","fleet_dispatch_launcher.js","fleet_dispatch_language.js",
                                "fleet_dispatch_paths.js","fleet_dispatch_batch.js","fleet_dispatch_composer.js",
                                "fleet_dispatch_composer.css","fleet-dispatch.min.js","fleet-dispatch-build.json"))
                            if b'checked_bundle(bundle="fleet-launcher")' in drive_source:
                                studio_code+=("operator_ui/check_shift_results.mjs",)
                                studio_code+=tuple("operator_ui/static/"+file for file in (
                                    "fleet-launcher.min.js","fleet-launcher-build.json",
                                    "fleet_shift_results.js","fleet-results.min.js","fleet-results-build.json",
                                    "fleet_shift_results.css","fleet-results.min.css","fleet-results-style-build.json"))
                            if b"fleet_dispatch_service.json" in drive_source:
                                studio_code+=("operator_ui/static/fleet_dispatch_service.json","operator_ui/static/fleet_dispatch_api.js",
                                              "operator_ui/check_dispatch_api.mjs","operator_ui/check_dispatch_api_map.mjs",
                                              "dispatch_api/README.md","dispatch_api/worker.mjs",
                                              "dispatch_api/worker.test.mjs","dispatch_api/wrangler.jsonc")
                        workspace = b'checked_bundle(bundle="workspace")' in drive_source
                        if workspace:
                            studio_code+=tuple("operator_ui/static/"+name for name in (
                                "fleet_pickup_proof.js","fleet_pickup_proof.css","fleet-workspace.min.js",
                                "fleet-workspace.min.css","fleet-workspace-build.json","fleet-workspace-style-build.json"))
                            studio_code+=("operator_ui/check_pickup_shortcut.mjs",)
                        if b'checked_bundle(bundle="stop-entry")' in drive_source:
                            studio_code+=tuple("operator_ui/static/"+file for file in (
                                "fleet_stop_entry.js","fleet_stop_ui.js","fleet_stop_model.js","fleet_stop_scene.js",
                                "fleet_stop_ui.css","stop-entry.min.js","stop-entry-build.json","compare-stops.min.js",
                                "compare-stops.min.css","compare-stops-build.json","compare-stops-style-build.json"))
                            studio_code+=("operator_ui/check_stop_comparison.mjs",)
                        if b'checked_bundle(bundle="shift-board")' in drive_source:
                            studio_code+=tuple("operator_ui/static/"+file for file in (
                                "fleet_shift_board.js","fleet_shift_board.css","fleet_service_banks.js","fleet_yard_edge.js",
                                "shift-board.min.js","shift-board.min.css","shift-board-build.json","shift-board-style-build.json"))
                            studio_code+=("operator_ui/check_shift_board.mjs",)
                        if b'checked_bundle(bundle="pickup-scene")' in drive_source:
                            studio_code+=("operator_ui/pickup_motion.py",)
                            studio_code+=tuple("operator_ui/static/"+name for name in (
                                "pickup_studio.js","pickup_truck.js","pickup_warehouse.js","pickup_motion.js",
                                "pickup-scene.min.js","pickup-scene-build.json","shared_pages/Pickup-poses.bin"))
                        if workspace or b"fleet_proof_dialog.js" in drive_source:
                            studio_code+=("operator_ui/static/fleet_proof_dialog.js","operator_ui/check_fleet_proof_return.mjs",
                                          "results/web-sweep/fleet-proof-return.json")
                        if workspace or b"fleet_shift_tour.js" in drive_source:
                            studio_code+=("operator_ui/static/fleet_shift_tour.js","operator_ui/static/fleet_shift_tour.css",
                                          "operator_ui/static/fleet_camera_locator.js","operator_ui/static/fleet_compact_pins.js",
                                          "operator_ui/check_shift_tour.mjs")
                        if b'checked_bundle(bundle="operator-style")' in drive_source:
                            studio_code+=tuple("operator_ui/static/"+name for name in (
                                "fleet-operator.min.css","fleet-operator-style-build.json",
                                "packing-floor.min.css","packing-floor-style-build.json"))
                        if b'checked_bundle(bundle="header-ident")' in drive_source:
                            studio_code+=("operator_ui/static/fleet-header-ident.min.js",
                                          "operator_ui/static/fleet-header-ident-build.json")
                        if b"fleet_camera_locator.js" in drive_source:
                            studio_code+=("operator_ui/static/fleet_camera_locator.js",)
                        if b'checked_bundle(bundle="fleet-lenses")' in drive_source:
                            studio_code+=tuple("operator_ui/static/"+file for file in
                                               ("fleet_tracking_switch.js","fleet-lenses.min.js","fleet-lenses-build.json","fleet_map_motion.js",
                                                "fleet_header_ident.js","shared_pages/Fleet-Drive-presentation.bin"))
                            studio_code+=("operator_ui/check_fleet_header_ident.mjs","operator_ui/check_fleet_map_motion.mjs",
                                          "operator_ui/check_fleet_tracking_view.mjs","operator_ui/check_fleet_floor_reflection.mjs",
                                          "results/endurance-review/factory-square/front-lens-motion/optical-check.json")
                        if b"fleet_focus_lens.js" in drive_source or b'checked_bundle(bundle="fleet-lenses")' in drive_source:
                            studio_code+=("operator_ui/static/fleet_focus_lens.js","operator_ui/static/fleet_dispatch_finish.js",
                                          "operator_ui/check_focus_lens.mjs")
                            focus="results/endurance-review/twin-mobile-pick/focus-lens/"
                            studio_code+=tuple(focus+version+suffix for version in ("baseline","candidate")
                                               for suffix in (".json","-forklift.jpg","-forklift-2.jpg"))
                        if b"forklift_stop_attachments" in archive.read(prefix+"operator_ui/forklift_drive_edition.py"):
                            if b"fleet_preview_attachments" in archive.read(prefix+"operator_ui/forklift_drive_edition.py"):
                                studio_code+=("operator_ui/fleet_preview_attachments.py","operator_ui/static/fleet_factory_finish.js",
                                              "operator_ui/check_corner_map_cameras.mjs","operator_ui/check_touch_lenses.mjs")
                                if b'"factory-equipment"' in archive.read(prefix+"operator_ui/paired_optics_build.py"):
                                    studio_code+=("operator_ui/check_survey_desk.mjs",
                                                  "operator_ui/serve_camera_stage.py",
                                                  "operator_ui/static/factory-equipment.min.js",
                                                  "operator_ui/static/factory-equipment-build.json")
                                corners="results/endurance-review/factory-square/corner-front-cameras/"
                                studio_code+=tuple(corners+edition+"/"+file for edition in ("baseline","candidate")
                                                   for file in ("map.png","forklift.png","forklift-2.png","browser.json"))
                                studio_code+=tuple(corners+"touch/"+file for file in ("phone-map.jpg","phone-lens.jpg","receipt.json"))
                                if b'checked_bundle(bundle="map-cameras")' in archive.read(prefix+"operator_ui/forklift_drive_edition.py"):
                                    studio_code+=tuple("operator_ui/static/"+name for name in
                                                       ("packing_floor_pin.js","packing_floor_camera.js","fleet_touch_camera.js","fleet_camera_tiles.js",
                                                        "packing_floor_pin.css","packing_floor_camera.css","fleet_touch_camera.css",
                                                        "map-cameras.min.js","map-cameras-build.json"))
                                    studio_code+=tuple(corners+"touch-direct/"+file for file in
                                                       ("phone-map.jpg","phone-lens.jpg","phone-vehicle-camera-entry.jpg","receipt.json"))
                            studio_code+=("operator_ui/forklift_stop_attachments.py","operator_ui/static/fleet_operator_stop.js",
                                          "operator_ui/static/fleet_operator_stop_ui.js","operator_ui/check_forklift_operator_stop.mjs",
                                          "operator_ui/check_operator_stop.mjs")
                            if b'checked_bundle(bundle="operator-brake")' in archive.read(prefix+"operator_ui/forklift_stop_attachments.py"):
                                studio_code+=("operator_ui/static/operator-brake.min.js","operator_ui/static/operator-brake-build.json")
                            stop="results/endurance-review/twin-mobile-pick/operator-stop/"
                            studio_code+=tuple(stop+file for file in ("browser.json","front-held.jpg","map-held.jpg"))
                        drive_source=archive.read(prefix+"operator_ui/forklift_drive_edition.py")
                        if b'checked_bundle(bundle="dock-surfaces")' in drive_source:
                            studio_code+=("operator_ui/static/fleet-dock-surfaces.min.js",
                                          "operator_ui/static/fleet-dock-surfaces-build.json")
                        if b"fleet_dock_surfaces.js" in drive_source or b'checked_bundle(bundle="dock-surfaces")' in drive_source:
                            studio_code+=("operator_ui/static/fleet_dock_surfaces.js",)
                            dock="results/endurance-review/twin-mobile-pick/rtx-dock/"
                            studio_code+=tuple(dock+edition+suffix for edition in ("baseline","candidate")
                                               for suffix in (".json","-forklift.jpg","-forklift-2.jpg"))
                        if b"judge_twin_front" in archive.read(prefix+"scripts/stage_judge_site.py"):
                            studio_code+=("scripts/judge_twin_front.py","isaac_bridge/capture_twin_front.py",
                                          "operator_ui/static/twin_front_replay.html","operator_ui/static/twin_front_replay.css",
                                          "operator_ui/static/twin_front_replay.js","operator_ui/check_twin_front_replay.mjs")
                            desk="results/endurance-review/twin-mobile-pick/rtx-front-desk/"
                            studio_code+=tuple(desk+file for file in ("browser.json","desktop-a.jpg","mobile-b.jpg"))
                            onboard="results/endurance-review/twin-mobile-pick/rtx-front/"
                            studio_code+=tuple(onboard+file for file in ("camera.json","front-a.mp4","front-b.mp4",
                                                                        "front-a.jpg","front-b.jpg"))
                            front_record=json.loads(archive.read(prefix+onboard+"camera.json"))
                            studio_code+=tuple(front_record["source_code_sha256_lf"])+tuple(front_record["assets"])
                            comparison="results/endurance-review/twin-mobile-pick/rtx-front-comparison/"
                            studio_code+=tuple(comparison+file for file in ("compare.py","earlier_capture.py",
                                                                         "matched-receiving-aisle.jpg","optical-comparison.json"))
                        if b"installPackingFloorPin" in archive.read(prefix+"operator_ui/forklift_drive_edition.py"):
                            studio_code+=tuple("operator_ui/static/packing_floor_"+part+"."+ext
                                               for part in ("pin","camera") for ext in ("js","css"))
                            studio_code+=("operator_ui/check_packing_floor_pins.mjs",)
                            if b"loadwise-packing-floor-pin-browser/4" in archive.read(prefix+"operator_ui/check_packing_floor_pins.mjs"):
                                studio_code+=tuple("results/endurance-review/packing-map/map-camera-motion/"+name for name in
                                                   ("map-cameras-build.json","map-cameras.min.js","fleet_map_motion.js"))
                            if b"archivedTiles" in archive.read(prefix+"operator_ui/check_packing_floor_pins.mjs"):
                                studio_code+=("results/endurance-review/packing-map/map-camera-touch-entry/fleet_camera_tiles.js",)
                            camera_editions=["map-camera"]
                            if b'checked_bundle(bundle="map-cameras")' in archive.read(prefix+"operator_ui/forklift_drive_edition.py"):
                                camera_editions.append("map-camera-touch-entry")
                            if b"installFleetMapMotion" in drive_source:
                                camera_editions.append("map-camera-motion")
                                studio_code+=tuple("results/endurance-review/packing-map/map-camera-touch-entry/"+file for file in
                                                   ("map-cameras.min.js","map-cameras-build.json"))
                            studio_code+=tuple("results/endurance-review/packing-map/"+edition+"/"+name for edition in camera_editions
                                               for name in ("browser.json","desktop-map.jpg","desktop-packing-plan.jpg","desktop-ramp.jpg",
                                                            "desktop-on-deck.jpg","phone-map.jpg","phone-ramp.jpg"))
                        studio_code+=tuple(curves+name for name in ("turns.json","travel.json.gz",
                            "LoadWise-factory-run.mp4","factory-run-capture.json","factory-run-poster.jpg",
                            "tracked-corner.jpg","onboard-pair.jpg","optics-capture.json"))
                        if b"source-f41c5c19" in archive.read(prefix+"operator_ui/check_forklift_turns.mjs"):
                            studio_code += tuple(curves + "source-f41c5c19/" + name for name in
                                                 ("paired_dispatch.html", "forklift_drive_edition.py"))
                            if b'["operator_ui/static/fleet_bay_light.js","fleet_bay_light.js"]' in archive.read(prefix+"operator_ui/check_forklift_turns.mjs"):
                                studio_code += tuple(curves+"source-f41c5c19/"+name for name in
                                                     ("fleet_bay_light.js", "forklift-drive-build.json", "forklift-drive.min.js"))
                        if b"judge_factory_environment" in archive.read(prefix+"scripts/stage_judge_site.py"):
                            studio_code+=("scripts/judge_factory_environment.py","operator_ui/static/fleet_factory_architecture.js",
                                          "operator_ui/static/fleet_floor_atlas.js","operator_ui/static/fleet_environment.js",
                                          "operator_ui/static/factory-environment.min.js","operator_ui/static/factory-environment-build.json",
                                          "operator_ui/check_factory_environment.mjs","operator_ui/check_factory_environment_film.mjs",
                                          "operator_ui/fleet_review_clock.mjs")
                            scenery="results/endurance-review/twin-mobile-pick/factory-environment/"
                            if b"factory_environment_source.mjs" in archive.read(prefix+"operator_ui/check_factory_environment.mjs"):
                                studio_code+=("operator_ui/factory_environment_source.mjs",
                                              scenery+"source-6c4db542/factory-environment-build.json",
                                              scenery+"source-6c4db542/factory-environment.min.js")
                            studio_code+=tuple(scenery+name for name in ("baseline.json","candidate.json",
                                "factory-run-capture.json","factory-run-poster.jpg","LoadWise-factory-floor.mp4"))
                            studio_code+=tuple(scenery+version+"-"+view+".jpg" for version in ("baseline","candidate")
                                               for view in ("map-desktop","map-touch","fronts","tracking"))
        if b"operator_ui.export_mixed_traffic" in archive.read(prefix+"scripts/stage_judge_site.py"):
            studio_code+=("submission/Mixed-Traffic.html","operator_ui/export_mixed_traffic.py",
                          "operator_ui/static/mixed_traffic.html","operator_ui/static/mixed_traffic.css",
                          "operator_ui/static/mixed_traffic.js","operator_ui/static/mixed_traffic_model.js",
                          "operator_ui/static/mixed_traffic_scene.js","operator_ui/check_mixed_traffic_model.mjs",
                          "operator_ui/static/fleet_operator_finish.css","operator_ui/court_materials.py",
                          "operator_ui/check_mixed_traffic_browser.mjs")
            studio_code+=tuple("assets/factory-optics/packing-crossing/"+name
                               for name in ("materials.json","concrete.jpg","concrete-normal.jpg","factory.rgbe"))
            studio_code+=tuple("results/endurance-review/factory-square/mixed-traffic/"+name
                               for name in ("browser.json","road.jpg","onboard.jpg","phone.jpg"))
        if b"fleet_shift_log.js" in archive.read(prefix+"operator_ui/export_fleet_orders.py"):
            studio_code+=("operator_ui/static/fleet_shift_log.js",)
        if b"First-Delivery.html" in archive.read(prefix+"operator_ui/static/fleet_orders_intro.html"):
            studio_code+=("submission/First-Delivery.html","operator_ui/static/first_delivery.html",
                          "operator_ui/export_first_delivery.py","operator_ui/capture_first_delivery.mjs",
                          "operator_ui/check_first_delivery_film.py","operator_ui/check_first_delivery_player.mjs")
            studio_code+=tuple("results/endurance-review/factory-square/first-delivery/"+name
                               for name in ("first-delivery.mp4","first-delivery.en.vtt",
                                            "first-delivery-poster.jpg","receipt.json","shift-log.json","player.json"))
        if b"Shift-Review.html" in archive.read(prefix+"operator_ui/static/fleet_orders_intro.html"):
            studio_code+=("submission/Shift-Review.html","operator_ui/static/shift_review.html",
                          "operator_ui/static/shift_review_data.js","operator_ui/export_shift_review.py",
                          "operator_ui/check_shift_review.mjs")
            studio_code+=tuple("results/endurance-review/factory-square/usability/shift-review/"+name
                               for name in ("desktop.jpg","phone.jpg","browser.json"))
            if b"@ROUTE_AGE_SCRIPT@" in archive.read(prefix+"operator_ui/static/shift_review.html"):
                studio_code+=("operator_ui/static/route_age_check.js","operator_ui/test_route_age_review.py")
                studio_code+=tuple("results/endurance-review/factory-square/usability/shift-review/"+name
                                   for name in ("desktop-route.jpg","phone-route.jpg"))
            if b"pending-handoffs" in archive.read(prefix+"operator_ui/export_shift_review.py"):
                studio_code+=tuple("results/endurance-review/factory-square/usability/pending-handoffs/"+name
                                   for name in ("shift-log.json","receipt.json"))
            if b"operator-stop" in archive.read(prefix+"operator_ui/export_shift_review.py"):
                studio_code+=tuple("results/endurance-review/factory-square/usability/shift-review/"+name
                                   for name in ("desktop-motion.jpg","phone-motion.jpg"))
                studio_code+=tuple("results/web-sweep/route-focus/"+name
                                   for name in ("shift.json","results-chromium.json","results-webkit.json"))
        if b"fleet_workshop_lighting.js" in archive.read(prefix+"operator_ui/export_fleet_orders.py"):
            studio_code+=("operator_ui/static/fleet_workshop_lighting.js", "operator_ui/capture_fleet_motion.mjs",
                          "operator_ui/check_fleet_motion_capture.py")
            studio_code+=tuple("results/endurance-review/factory-square/usability/warehouse-motion/"+name
                               for name in ("README.md","receipt.json","packing-motion.mp4","packing-moving.jpg",
                                            "packing-front-before.jpg","packing-front-after.jpg",
                                            "packing-parked-before.jpg","packing-parked-after.jpg"))
        if b"fleet_vehicle_cameras.js" in archive.read(prefix+"operator_ui/export_fleet_orders.py"):
            studio_code+=("operator_ui/static/fleet_vehicle_cameras.js", "operator_ui/static/fleet_camera_dock.js",
                          "operator_ui/static/fleet_camera_dock.css", "operator_ui/check_fleet_cameras.mjs")
            studio_code+=tuple("results/endurance-review/factory-square/usability/cameras/"+name
                               for name in ("browser.json","previews.jpg","onboard.jpg",
                                            "desktop-fleet-cameras.mp4","desktop-fleet-cameras.json"))
        if b"fleet_route_exchange.js" in archive.read(prefix+"operator_ui/export_fleet_orders.py"):
            studio_code+=("operator_ui/static/fleet_route_exchange.js","operator_ui/check_fleet_route_exchange.mjs")
            studio_code+=tuple("results/endurance-review/factory-square/usability/telemetry/"+name
                               for name in ("desktop-orders.jpg","phone-orders.jpg"))
        if b"fleet_wire_console.js" in archive.read(prefix+"operator_ui/export_fleet_orders.py"):
            studio_code+=("operator_ui/static/fleet_wire_console.js",)
            studio_code+=tuple("results/endurance-review/factory-square/usability/cameras/"+name
                               for name in ("moving.jpg","expanded.jpg"))
        if b"fleetMapHandoffs" in archive.read(prefix+"operator_ui/static/pallet_orders.js"):
            studio_code+=("operator_ui/check_map_handoffs.mjs",)
            studio_code+=tuple("results/endurance-review/factory-square/usability/handoffs/"+name
                               for name in ("browser.json","desktop-camera.jpg","phone-map.jpg"))
        if b"fleet_motion_monitor.js" in archive.read(prefix+"operator_ui/export_fleet_orders.py"):
            studio_code+=("operator_ui/static/fleet_motion_monitor.js", "operator_ui/static/fleet_command_feed.js",
                          "operator_ui/static/fleet_map_navigation.js", "operator_ui/static/fleet_control_room.js",
                          "operator_ui/static/fleet_control_room.css", "operator_ui/check_map_navigation.mjs",
                          "operator_ui/check_map_workspace.mjs")
            studio_code+=tuple("results/endurance-review/factory-square/usability/telemetry/"+name
                               for name in ("browser.json", "desktop.jpg", "phone.jpg"))
        if b"factory_controls.js" in archive.read(prefix+"operator_ui/export_fleet_orders.py"):
            studio_code+=("operator_ui/factory_shelf_catalog.py", "operator_ui/factory_conveyor_control.py",
                          "operator_ui/workcell_photos.py", "operator_ui/static/workcell_surfaces.jpg",
                          "operator_ui/static/workcell_surfaces.json", "operator_ui/static/factory_controls.js",
                          "operator_ui/static/factory_controls.css", "operator_ui/static/factory_shelf_directory.js",
                          "operator_ui/static/factory_shelf_directory.css", "operator_ui/static/factory_berth_release.js",
                          "operator_ui/static/factory_conveyor_control.js", "operator_ui/static/factory_conveyor_control.css",
                          "operator_ui/static/factory_rail_control.js", "operator_ui/check_factory_workcells.mjs",
                          "operator_ui/check_factory_rail_control.mjs", "operator_ui/check_factory_conveyor.mjs",
                          "operator_ui/check_factory_shelf_desk.mjs", "operator_ui/check_factory_shelves.mjs")
        if b"rack_order_edition" in archive.read(prefix+"operator_ui/export_fleet_orders.py"):
            studio_code+=("operator_ui/rack_order_edition.py","operator_ui/static/rack_slot_desk.js",
                          "operator_ui/static/rack_slot_desk.css","operator_ui/static/rack_slot_scene.js",
                          "operator_ui/static/rack_slot_orders.js","operator_ui/check_rack_slot_desk.mjs",
                          "operator_ui/check_rack_slot_orders.mjs")
            if prefix+"sim/shipping_f_cartons.json" in archive.namelist():
                studio_code+=("sim/shipping_f_cartons.json",)

    if prefix+FACTORY_CONTROL in archive.namelist():
        # The LWFC replay and how it is built and checked; the study it links is in LWFC_DIRS.
        studio_code+=(FACTORY_CONTROL,"operator_ui/export_factory_control.py","operator_ui/static/factory_control.html",
                      "operator_ui/static/factory_control.css","operator_ui/static/factory_control.js",
                      "operator_ui/check_factory_control.mjs")
        if prefix+"operator_ui/lwfc_registered.py" in archive.namelist():
            studio_code+=("operator_ui/lwfc_registered.py",)
        if prefix+"scripts/lwfc_evidence.py" in archive.namelist():
            studio_code+=("scripts/lwfc_evidence.py", "scripts/lwfc_public_sources.py",
                          "scripts/test_lwfc_public_sources.py", "scripts/test_package_lwfc.py")
    for film,producer in (("LoadWise-First-Look","scripts/capture_factory_trailer.py"),
                          ("LoadWise-Rack-Dispatch","scripts/capture_dispatch_edit.py"),
                          ("LoadWise-Factory-Tour","scripts/capture_dispatch_edit.py"),
                          ("LoadWise-Factory-Control","scripts/capture_lwfc_edit.py")):
        if prefix+"submission/"+film+".mp4" in archive.namelist():
            studio_code+=tuple("submission/"+film+ext for ext in (".mp4",".json",".srt"))+(producer,)
    if prefix+"submission/"+LWFC_FILM+".mp4" in archive.namelist():
        # The LWFC film's recorder, page wrapper, the edit's imports, the startup snippet it quotes and the check of what the
        # edit's --check leaves out, with its unit test; its takes, figure table and receipts are under results/lwfc/
        # (LWFC_DIRS).
        studio_code+=("operator_ui/capture_lwfc_film.mjs","operator_ui/export_lwfc_film_pages.py","scripts/capture_dispatch_edit.py",
                      "scripts/capture_endurance_film.py","operator_ui/narrate.ps1","runtime/image/post_start.custom",
                      *(name for name in ("scripts/check_lwfc_film.py","scripts/test_check_lwfc_film.py")
                        if prefix+name in archive.namelist()))
    if prefix+"operator_ui/square_fleet_cargo.py" in archive.namelist():
        studio_code+=("operator_ui/square_fleet_cargo.py","operator_ui/static/square_fleet_orders.js",
                      "operator_ui/check_fleet_orders.mjs")
    if prefix+"results/endurance-v2/rail-curve/report.json" in archive.namelist():
        studio_code+=("sim/square_rail.py","sim/square_rail.json","sim/square_rail_curve.py","sim/square_rail_curve.json",
                      "runtime/rail_transfer.cpp","runtime/rail_transfer.py","runtime/check_rail_transfer.py",
                      "runtime/rail_curve.cpp","runtime/rail_curve.py","runtime/check_rail_curve.py",
                      "operator_ui/square_rail_records.py","operator_ui/static/square_rail.css",
                      "operator_ui/static/square_rail_mesh.js","operator_ui/static/square_rail_desk.js",
                      "operator_ui/check_court_rail.mjs","operator_ui/capture_court_rail.mjs",
                      "operator_ui/check_square_rail_clearance.mjs","operator_ui/check_square_rail_curve.mjs",
                      "operator_ui/check_square_rail_running_gear.mjs")
    if prefix+"submission/Freight-Loading.html" in archive.namelist():
        studio_code+=("submission/Freight-Loading.html","operator_ui/export_freight_loading.py",
                      "operator_ui/check_freight_loading.mjs","operator_ui/static/freight_loading.html",
                      "operator_ui/static/freight_loading.js","operator_ui/static/rail_loading_mesh.js",
                      "runtime/freight_berth.cpp","runtime/freight_berth.py","runtime/check_freight_berth.py",
                      "gazebo_bridge/freight_berth.py","gazebo_bridge/freight_berth_world.py",
                      "gazebo_bridge/check_freight_berth.py")
    if prefix+"submission/Ground-Freight.html" in archive.namelist():
        studio_code+=("submission/Ground-Freight.html","sim/ground_freight.py","sim/ground_freight.json",
                      "runtime/ground_freight.py","runtime/ground_freight.cpp","runtime/check_ground_freight.py",
                      "operator_ui/export_ground_freight.py","operator_ui/check_ground_freight.mjs",
                      "operator_ui/static/ground_freight.html","operator_ui/static/ground_freight.js",
                      "operator_ui/static/ground_freight_mesh.js")
    if prefix+"scripts/judge_ground_media.py" in archive.namelist():
        studio_code+=("scripts/judge_ground_media.py",)
    if prefix+"results/endurance-review/factory-square/ground-optics/camera.json" in archive.namelist():
        studio_code+=("isaac_bridge/export_ground_freight_stage.mjs","isaac_bridge/capture_ground_freight.py",
                      "isaac_bridge/check_ground_freight_optical_stage.py","isaac_bridge/finish_ground_freight_media.py",
                      "operator_ui/static/ground_freight_camera.js","operator_ui/check_ground_camera.mjs")
    if prefix+"results/endurance-review/factory-square/ground-optics/guide/frames.json" in archive.namelist():
        studio_code+=("isaac_bridge/ground_freight_guide.py",)
    if prefix+"submission/Shipping-F.html" in archive.namelist():
        studio_code += ("submission/Shipping-F.html", "sim/shipping_f.json", "sim/shipping_door.py",
                        "runtime/shipping_door.cpp", "runtime/shipping_door.py", "runtime/check_shipping_door_qnx.py",
                        "gazebo_bridge/shipping_door.py", "gazebo_bridge/check_shipping_door.py",
                        "gazebo_bridge/shipping_door_criteria.json", "operator_ui/export_shipping_door.py",
                        "operator_ui/check_shipping_door.mjs", "operator_ui/capture_shipping_tour.mjs",
                        "operator_ui/static/shipping_f_optics.js",
                        "operator_ui/static/shipping_door.html", "operator_ui/static/shipping_door.css",
                        "operator_ui/static/shipping_door.js", "operator_ui/static/shipping_f_van.js")
    if prefix+"results/endurance-review/shipping-door/isaac/camera.json" in archive.namelist():
        studio_code += ("isaac_bridge/capture_shipping_door.py", "isaac_bridge/export_shipping_door_stage.mjs")
    if prefix+"submission/Mobile-Battery.html" in archive.namelist():
        studio_code += ("submission/Mobile-Battery.html","operator_ui/export_mobile_battery.py",
                        "operator_ui/check_mobile_battery.mjs","operator_ui/static/mobile_battery.html",
                        "operator_ui/static/mobile_battery.js","operator_ui/static/mobile_battery_optics.js")
    if prefix+"results/endurance-review/mobile-battery/isaac/camera.json" in archive.namelist():
        studio_code += ("isaac_bridge/capture_mobile_battery.py","isaac_bridge/export_mobile_stage.mjs",
                        "isaac_bridge/scout_material_studio.py")
    if prefix+"docs/QNX_RUNTIME.c3d7676.md" in archive.namelist():
        studio_code += ("docs/QNX_RUNTIME.c3d7676.md",)
    if prefix+"results/endurance-review/mixed-floor/tour/receipt.json" in archive.namelist():
        studio_code += ("operator_ui/capture_dispatch_tour.mjs",)
    if prefix+ONE_MAP+"master.json" in archive.namelist():
        studio_code += tuple(ONE_MAP+name for name in ("master.json", "qr-artwork.json", "LoadWise-Rover.png",
                                                       "LoadWise-One-Map.srt", "Map.jpg", "TryIt.jpg"))
    if any(name.startswith(prefix+RELAY) for name in archive.namelist()):
        studio_code += RELAY_ASSETS
    grip_code = ()
    if prefix+"results/scout-grip-review/physics.json" in archive.namelist():
        grip_code = ("submission/Scout-Grip.html","operator_ui/export_scout_grip.py","operator_ui/scout_grip_record.py",
                     "operator_ui/export_gripper_mechanism.mjs","operator_ui/check_gripper_mechanism.mjs","operator_ui/check_scout_grip.mjs",
                     "operator_ui/static/scout_service.html","operator_ui/transfer_governor_view.py","operator_ui/static/transfer_governor.html","operator_ui/workcell_scout_view.py","operator_ui/static/workcell_scout_view.html",
                     "operator_ui/static/shoulder_transfer.html","operator_ui/static/scout_grip.html","operator_ui/static/scout_grip.css",
                     "operator_ui/static/scout_grip.js","operator_ui/static/factory_shop_light.js",
                     "operator_ui/static/factory_gripper_mechanism.js","gazebo_bridge/check_scout_grip_review.py",
                     "isaac_bridge/capture_scout_grip.py","isaac_bridge/grip_photo_cell.py","isaac_bridge/check_scout_film_color.py")
    pivot_code = ()
    if prefix+"results/scout-pivot-grip/native/native.json" in archive.namelist():
        pivot_code = ("submission/Scout-Guided-Grip.html","sim/scout_pivot_grip.py","gazebo_bridge/scout_pivot_pickup.py",
                      "runtime/scout_pivot_qnx.py","runtime/test_scout_pivot_qnx.py","operator_ui/scout_pivot_record.py","isaac_bridge/capture_scout_pivot.py",
                      "isaac_bridge/capture_scout_pivot_editorial.py","isaac_bridge/scout_precision_cell.py",
                      "operator_ui/check_pivot_optics.mjs","operator_ui/export_pivot_mechanism.mjs",
                      "operator_ui/static/pivot_scout_tooling.js")
    industrial=[]
    if prefix+"submission/Industrial-Scout.html" in archive.namelist():
        industrial=["submission/"+name+".html" for name in ("Industrial-Scout","Floor-Course","Recovery")]
        disclosure_dirs=("sim/","runtime/","gazebo_bridge/","isaac_bridge/","operator_ui/")
        for item in archive.namelist():
            relative=item.removeprefix(prefix)
            if (relative.startswith(disclosure_dirs) and not item.endswith("/") and
                    any(key in PurePosixPath(relative).name for key in
                        ("industrial_", "shoulder", "linear_hop", "factory_plan", "control_room", "packing_",
                         "recovery.", "recovery_", "gripper_mechanism", "scout_factory_station",
                         "scout_finish", "jump_finish", "linear_scout", "hop_production", "hop_studio",
                         "hop_ballistics", "scout_floor_clearance", "grounded_scout", "scout_material_studio",
                         "transfer_authority", "transfer_clamp_fault", "native_transfer", "transfer_protocol", "workcell_scout", "scout_service_finish", "working_hall", "working_carriers", "workcell_print", "self_right", "shoulder_transfer", "working_hero", "carrier_bodywork", "carrier_nose", "carrier_front", "carrier-front", "carrier_portrait", "capture_station_transfer"))):
                industrial.append(relative)
    return tuple(dict.fromkeys((*EXPANDED,*studio_code,*grip_code,*pivot_code,*industrial,*(FRAMES+name for name in sorted(frames)),*field)))


def lift_films(archive, files, viewports):
    """Relate the five encoded playback ranges to physical samples in the outer kit."""
    root = "results/lift-height-review/"
    manifest = json.loads(archive.read(root+"media.json"))
    hall = json.loads(gzip.decompress(archive.read("operator_ui/static/floor-hall.json.gz")))
    check(hall["schema"] == "loadwise-floor-hall/1" and hall["unit"] == "mm" and hall["source_sha256_lf"] ==
          sha(archive.read("isaac_bridge/industrial_racks.py").replace(b"\r\n",b"\n")),
          "Interactive floor scene uses a different warehouse")
    expected = {"platform":"platform-lift/qnx-high", "platform-low":"platform-lift/qnx-low",
                "low":"forklift/qnx-low", "high":"forklift/qnx-high", "fork-cycle":"lift-cycle/2ms"}
    check(manifest["schema"] == "loadwise-lift-films/1" and manifest["mode"] == "RECORDED REPLAY"
          and set(manifest["clips"]) == set(expected), "Missing lift camera set")
    for name, source in expected.items():
        clip = manifest["clips"][name]
        folder = "results/"+source+"/"
        asset = root+name
        mission = json.loads(archive.read(folder+"mission.json"))
        check(clip["source_dir"]+"/" == folder and clip["source_run"] == mission.get("run", mission.get("run_id"))
              and clip["source_mission_sha256"] == files[folder+"mission.json"]["sha256"]
              and clip["source_artifacts"] == mission.get("artifacts", mission.get("artifact_sha256"))
              and all(files[folder+k]["sha256"] == v for k,v in clip["source_artifacts"].items()),
              "Lift footage refers to different plant data: "+name)
        receipt = files.get(folder+"native-session/native.json")
        check(clip["native_receipt_sha256"] == (receipt["sha256"] if receipt else None)
              and bool(receipt) == (name != "fork-cycle"), "Lift footage has incorrect QNX attribution")
        check(set(clip["code_sha256_lf"]) == {"lifting_hardware.py","lift_height_film.py"}
              and all(sha(archive.read("isaac_bridge/"+k).replace(b"\r\n",b"\n")) == v
                      for k,v in clip["code_sha256_lf"].items()), "Changed lift capture sources")
        source = json.loads(gzip.decompress(archive.read(folder+"poses.json.gz")))
        frame_set = source["frames"][1::2]
        n = len(frame_set)
        check(clip["dimensions"] == [1920,1080] and clip["fps"] == 25 and clip["first_source_tick"] == 1
              and clip["source_tick_stride"] == 2 and clip["frame_count"] == n
              and clip["video"] == name+".mp4" and clip["poster"] == name+".jpg"
              and clip["video_sha256"] == files[asset+".mp4"]["sha256"]
              and clip["poster_sha256"] == files[asset+".jpg"]["sha256"]
              and abs(video_duration(archive.read(asset+".mp4"))-n/25) < .005
              and clip["first_sim_time_s"] == frame_set[0]["time_s"]
              and clip["last_sim_time_s"] == frame_set[-1]["time_s"]
              and any(clip["poster_sim_time_s"] == f["time_s"] for f in frame_set),
              "Lift footage sampling differs from archived physical run: "+name)
        base_index = source["link_order"].index("base")
        moving_index = source["link_order"].index("platform" if name.startswith("platform") else "fork")
        heights = []
        for frame in frame_set:
            base = frame["poses"][base_index]
            moving = frame["poses"][moving_index]
            x,y,z,w = base[3:]
            up = (2*(x*z+w*y), 2*(y*z-w*x), 1-2*(x*x+y*y))
            heights.append(sum(up[i]*(moving[i]-base[i]) for i in range(3)))
        check(all(abs(a-b)<1e-7 for a,b in zip((min(heights),max(heights)),clip["observed_relative_link_z_range_m"]))
              and len(clip["observed_relative_link_z_range_m"])==2, "Film stroke differs from sampled body frame")
        if name=="platform":
            detail=clip["linkage_detail"]
            check(detail["file"]=="platform-linkage.jpg" and files[root+detail["file"]]["sha256"]==detail["sha256"]
                  and any((f["tick"],f["time_s"])==(detail["source_tick"],detail["sim_time_s"]) for f in source["frames"]),
                  "Platform linkage close-up has no matching physical observation")
        for viewport, tested in viewports.items():
            desk = tested["lift_desk"]
            if name.startswith("platform"):
                shown = desk["platform"][mission["preset"]]
                check(abs(shown["turn_target_mps"]-mission["turn"]["approved_mps"])<.001
                      and abs(shown["dock_s"]-mission["events"]["dock"])<.001,
                      "Onboard measurements in browser differ from trial")
            elif name=="fork-cycle":
                shown = desk["station"]
            else:
                shown = desk["forklift"][name]
            check(desk["export_verified"] and shown["run_id"]==clip["source_run"]
                  and shown["video_sha256"]==clip["video_sha256"], "Browser lift control differs on "+viewport)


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


def video_duration(data, *, submission_cut=True):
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
    check(rate and ticks>0 and video, "The MP4 must contain video with a positive duration")
    if submission_cut:
        check(ticks<180*rate,"The submission cut must run under three minutes")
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


def replay_evidence(outer, files):
    prefix = "results/replay-cameras/"
    render = json.loads(outer.read(prefix + "render.json"))
    check(render["mode"] == "RECORDED REPLAY" and render["shots"], "Missing recorded renderer output")
    by_run = {}
    for label, policy in (("dock", "adaptive"), ("roll", "nominal")):
        camera = json.loads(outer.read(prefix + label + ".json"))
        run = "results/robot_motion/raised_offset_" + policy + "/"
        native = json.loads(outer.read(run + "native.json"))
        check(camera["run_id"] == native["run_id"] and camera["policy"] == policy
              and camera["native_receipt_sha256"] == files[run + "native.json"]["sha256"],
              "Replay points to another native run: " + label)
        for asset in ("world.sdf", "poses.json.gz", "mission.json"):
            check(camera["source_files"][asset] == files[run + asset]["sha256"], "Replay source differs: " + asset)
        by_run[native["run_id"]] = camera
    seen = set()
    for shot in render["shots"]:
        camera = by_run.get(shot["run_id"])
        filename = shot["file"]
        check(re.fullmatch(r"[a-zA-Z0-9_-]+\.jpg", filename) and filename not in seen, "Invalid replay shot name")
        check(camera and camera["stage_sha256"] == shot["stage_sha256"]
              and camera["native_receipt_sha256"] == shot["native_receipt_sha256"]
              and camera["source_files"]["poses.json.gz"] == shot["pose_sha256"]
              and shot["sha256"] == files[prefix + filename]["sha256"], "Replay shot differs: " + filename)
        seen.add(filename)
    check(set(by_run) == {shot["run_id"] for shot in render["shots"]}, "Missing matched replay policy")
    motion = prefix + "motion/"
    movie = motion + "QNX-Turn.mp4"
    receipt = json.loads(outer.read(motion + "receipt.json"))
    check(receipt["mode"] == "RECORDED REPLAY" and receipt["physics_steps"] == 0
          and receipt["movie_sha256"] == files[movie]["sha256"]
          and abs(video_duration(outer.read(movie)) - len(receipt["edit"]) / receipt["fps"]) <= 0.05,
          "RTX motion edit differs from the recorded evidence")
    for filename, digest in receipt["poster_sha256"].items():
        check(re.fullmatch(r"[a-zA-Z0-9_-]+\.jpg", filename)
              and files[motion + filename]["sha256"] == digest, "RTX motion poster differs")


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


def embedded_bytes(page,identifier,*,id_first=False):
    attributes = (f'id="{identifier}" type="application/octet-stream"' if id_first
                  else f'type="application/octet-stream" id="{identifier}"')
    tag=f'<script {attributes}>'.encode()
    check(page.count(tag)==1,"Missing or repeated offline payload: "+identifier)
    start=page.index(tag)+len(tag)
    return base64.b64decode(page[start:page.index(b"</script>",start)],validate=True)


def mixed_floor_evidence(archive, files):
    page_path = "submission/Mixed-Floor.html"
    if page_path not in files:
        return
    trial_dir = "results/endurance-v2/mixed-floor/"
    optics = "results/endurance-review/mixed-floor/"
    trial = json.loads(archive.read(trial_dir+"trial.json"))
    audit = json.loads(archive.read(trial_dir+"report.json"))
    cameras = json.loads(archive.read(optics+"camera.json"))
    page = archive.read(page_path)
    replay = json.loads(archive.read(optics+"browser/browser.json"))
    check(trial["run_id"] == audit["run_id"] == cameras["run_id"] == replay["run_id"] and audit["status"] == "PASS",
          "The fleet photographs and trial have different identities")
    check(replay["page_sha256"] == files[page_path]["sha256"]
          and replay["main_sha256"] == files[FACTORY_PAGE]["sha256"]
          and replay["camera_sha256"] == files[optics+"camera.json"]["sha256"] and replay["offline"]
          and set(replay["devices"]) == {"desktop","phone"}, "Missing browser evidence for the shipped photographs")
    check(sha(embedded_bytes(page,"journal")) == files[trial_dir+"poses.json.gz"]["sha256"],
          "Different physical trajectory in offline factory replay")
    for name, digest in trial["files"].items():
        check(files[trial_dir+name]["sha256"] == digest, "Changed mixed-floor physical source: "+name)
    for key, view in cameras["views"].items():
        check(sha(embedded_bytes(page,key+"Image")) == view["sha256"] == files[optics+view["file"]]["sha256"],
              "The offline factory photograph differs from the retained optical capture: "+key)
    for image, digest in replay["images"].items():
        check(files[optics+"browser/"+image]["sha256"] == digest, "Changed factory desk browser capture: "+image)
    quality = json.loads(archive.read(optics+"optical-audit.json"))
    check(quality["status"] == "PASS" and quality["run_id"] == trial["run_id"]
          and quality["committed_camera_sha256"] == replay["camera_sha256"]
          and quality["physical_report_sha256"] == files[trial_dir+"report.json"]["sha256"]
          and quality["same_camera"] and quality["photo_dimensions"] == [3840,2160],
          "Missing matched before/after comparison for the revised mast")
    orbit = archive.read("submission/Mixed-Floor-3D.html")
    orbit_dir = optics+"orbit/"
    orbit_review = json.loads(archive.read(orbit_dir+"browser.json"))
    check(orbit_review["run_id"] == trial["run_id"] and orbit_review["html_sha256"] == sha(orbit)
          and orbit_review["dispatch_sha256"] == sha(archive.read("operator_ui/mixed_dispatch.json").replace(b"\r\n",b"\n"))
          and sha(embedded_bytes(orbit,"meshData",id_first=True)) == orbit_review["mesh_sha256"] == files[orbit_dir+"scene.json.gz"]["sha256"]
          and sha(embedded_bytes(orbit,"poseData",id_first=True)) == files[trial_dir+"poses.json.gz"]["sha256"]
          and set(orbit_review["views"]) == {"desktop","phone"},
          "The factory planner, recorded poses or browser proof differ")
    for image, digest in orbit_review["images"].items():
        check(files[orbit_dir+image]["sha256"] == digest, "Changed factory planner browser capture: "+image)
    dispatch_dir = "results/endurance-v2/outbound-dispatch/"
    dispatch = json.loads(archive.read(dispatch_dir+"report.json"))
    arrivals = json.loads(gzip.decompress(embedded_bytes(orbit,"arrivalsData",id_first=True)))
    service_dir = "results/endurance-v2/outbound-service/"
    if service_dir+"report.json" in files:
        service = json.loads(archive.read(service_dir+"report.json"))
        native = json.loads(archive.read(service_dir+"native.json"))
        options = arrivals.pop("service",[])
        check(len(options) == 1, "The independently measured Scout approach is absent or repeated")
        case = options[0]
        check(case["source"] == service_dir.rstrip("/") and case["arrived"] and service["status"] == "PASS"
              and case["poses"]["run_id"] == native["run_id"] == service["run_id"]
              and case["native_sha256"] == files[service_dir+"native.json"]["sha256"]
              and case["sha256"] == files[service_dir+"poses.json.gz"]["sha256"]
              and json.loads(gzip.decompress(archive.read(service_dir+"poses.json.gz"))) == case["poses"]
              and native["status"] == "completed" and native["guest_identity"]["release"] == "8.0.0"
              and native["trial_sha256"] == files[service_dir+"trial.json"]["sha256"],
              "The recorded Scout service approach or native authority differs")
    check(dispatch["status"] == "PASS" and set(arrivals) == set(dispatch["runs"]) == {"outfeed","shipping"},
          "The factory planner has a different outbound destination set")
    expected = {dispatch_dir+name: value for name,value in dispatch["runs"].items()}
    expected.update((dispatch_dir+a["source_dir"],a) for a in dispatch["attempts"].values())
    seen = set()
    for name, cases in arrivals.items():
        for case in cases:
            record = case["source"]
            check(record in expected and record not in seen, "Unregistered or repeated destination experiment: "+record)
            seen.add(record)
            source = record+"/"
            journal = archive.read(source+"poses.json.gz")
            trial_record = json.loads(archive.read(source+"trial.json"))
            check(expected[record]["trial_sha256"] == files[source+"trial.json"]["sha256"]
                  and case["poses"]["run_id"] == expected[record]["run_id"] == trial_record["run_id"]
                  and sha(journal) == case["sha256"]
                  and files[source+"native.json"]["sha256"] == case["native_sha256"]
                  and json.loads(gzip.decompress(journal)) == case["poses"]
                  and case["arrived"] == trial_record["reached_pose_goal"], "Changed physical dispatch trial: "+name)
        winner = dispatch["runs"][name]
        check(any(case["source"] == dispatch_dir+name and case["arrived"]
                  and case["poses"]["run_id"] == winner["run_id"] for case in cases),
              "The passing outbound trajectory is absent from the factory planner: "+name)
    check(seen == set(expected), "The factory planner omits an audited destination attempt")
    if "results/endurance-v2/outbound-arm/report.json" in files:
        cells=json.loads(gzip.decompress(embedded_bytes(orbit,"cellsData",id_first=True)))
        required={"arm":("outbound-arm",("native","native-clamp-open")),"lift":("floor-lift",("nominal","too-high")),
                  "battery":("battery-exchange",("native","native-wrong-id"))}
        for kind,(folder,names) in required.items():
            root="results/endurance-v2/"+folder+"/"
            check({c["source"] for c in cells[kind]}=={root+name for name in names},"Incomplete workcell case set: "+kind)
            check(json.loads(archive.read(root+"report.json"))["status"]=="PASS","Workcell physical audit differs: "+kind)
            for case in cells[kind]:
                path=case["source"]+"/"
                trial_record=json.loads(archive.read(path+"trial.json"))
                guest=json.loads(archive.read(path+"native.json"))
                check(case["poses"]["run_id"]==trial_record["run_id"]==guest["run_id"] and case["guest"]==guest["guest_identity"]["release"]
                      and case["world"]==files[path+"world.sdf"]["sha256"] and case["sha256"]==files[path+"poses.json.gz"]["sha256"]
                      and case["poses"]==json.loads(gzip.decompress(archive.read(path+"poses.json.gz")))
                      and case["elf"]==guest["build"]["elf_sha256"],"Actuation, target, or captured motion differs: "+case["source"])
    tour_dir = optics+"tour/"
    if tour_dir+"receipt.json" in files:
        tour = json.loads(archive.read(tour_dir+"receipt.json"))
        check(tour["source_page"] == {"file":"submission/Mixed-Floor-3D.html","sha256":sha(orbit)}
              and set(tour["files"]) == {"contact-sheet.jpg","dispatch.mp4"}
              and set(tour["sources"]) == {"lift","outfeed","scout","arm","elevator","battery"}, "A different dispatch walkthrough was packaged")
        for name, digest in tour["files"].items():
            check(files[tour_dir+name]["sha256"] == digest, "Changed dispatch walkthrough file: "+name)
        for source in tour["sources"].values():
            for filename, digest in (("file","sha256"),("native_file","native_sha256"),("validation_file","validation_sha256")):
                check(files[source[filename]]["sha256"] == source[digest], "Changed walkthrough source: "+source[filename])
        verify_recorded_producer(archive,"operator_ui/capture_dispatch_tour.mjs",tour["producer_sha256_lf"])
    check(b'href="Mixed-Floor.html"' in archive.read(FACTORY_PAGE)
          and b"Mixed-Floor-3D.html#factory" in page,"Missing dispatch and three-vehicle navigation")


def factory_entry(files):
    return next(path for path in ("submission/Fleet-Orders.html","submission/Pallet-Fleet.html",JUDGE_PAGE,SQUARE_PAGE,SHIPPING_PAGE,FACTORY_PAGE)
                if path in files)


def factory_control_evidence(archive, files, provenance=None):
    """The packaged LWFC replay is the page its browser check opened, and every file it links is in the kit."""
    if FACTORY_CONTROL not in files:
        return
    page = archive.read(FACTORY_CONTROL)
    receipt = json.loads(archive.read(FACTORY_CONTROL_RECEIPT))
    check(receipt["page"] == {"path": FACTORY_CONTROL, "bytes": len(page),
                              "sha256": sha(page)} and receipt["failures"] == [],
          "Packaged Factory control differs from its browser check")
    links = {posixpath.normpath(posixpath.join("submission", href.decode()))
             for href in re.findall(rb'(?:href|src)="([^"#?:]+)(?:[#?][^"]*)?"', page)}
    missing = sorted(link for link in links if link not in files)
    check(links and not missing, "Factory control links files the kit lacks: " + ", ".join(missing))
    data = re.search(rb'<script id="runData" type="application/json">(.*?)</script>', page, re.S)
    check(data, "Factory control has no run data")
    payload = json.loads(data[1])
    for row in payload["raw"]:
        check(files.get(row["path"], {}).get("sha256") == row["sha256"], "Factory control raw file differs: " + row["path"])
    check(all(row["path"] in files for row in payload["sources"]), "Factory control source missing from the kit")
    if provenance:
        for row in payload["sources"]:
            check(sha(archive.read(row["path"]).replace(b"\r\n", b"\n")) == row["sha256_lf"],
                  "Current Factory control source link differs: " + row["path"])


def recommended_film(files):
    return "submission/LoadWise-Rack-Dispatch.mp4" if "submission/LoadWise-Rack-Dispatch.mp4" in files else FACTORY_MOVIE


def film_selection(archive, files, film, seconds, prefix="", *, upload_dir=None):
    """Keep the offline study playable and name the separately distributed upload exactly."""
    offline = dict(path=film, seconds=seconds)
    relay = any(name in files for name in RELAY_ASSETS if name.startswith(RELAY))
    if relay:
        check(ONE_MAP+"master.json" in files and all(name in files for name in RELAY_ASSETS),
              "Incomplete Factory Relay receipt set")
    elif upload_dir is not None:
        raise ValueError("This kit predates Factory Relay")
    if ONE_MAP+"master.json" not in files:
        return dict(recommended_film=offline)
    master = json.loads(archive.read(prefix+ONE_MAP+"master.json"))
    art = json.loads(archive.read(prefix+ONE_MAP+"qr-artwork.json"))
    qr = ONE_MAP+"LoadWise-Rover.png"
    captions = ONE_MAP+"LoadWise-One-Map.srt"
    url = "https://loadwiserover.com/"
    scan = master["qr_decoding"][0]
    check(master["file"] == "LoadWise-One-Map.mp4" and master["video"][:2] == [1920,1080]
          and re.fullmatch(r"[0-9a-f]{64}", master["sha256"]) and 0 < master["seconds"] < 180
          and scan["frames_scanned"] == master["frames"] and scan["qr_frames_decoded"] == 300
          and scan["unexpected_codes"] == 0 and scan["links"] == [url]
          and any(a["asset"] == "LoadWise-Rover.png" and a["payload"] == url
                  and a["sha256"] == files[qr]["sha256"] for a in art)
          and b"loadwiserover.com" in archive.read(prefix+captions), "Wrong One Map film or QR")
    offline["use"] = "offline study only"
    if relay:
        # Read only archive members, even if this checkout has a different cut.
        from scripts.check_factory_relay_cut import MOVIE as relay_name, source_edit, verify as verify_relay
        proof = zipfile.Path(archive, prefix+BALANCE)
        mix = source_edit(master["sha256"], proof/"relay", zipfile.Path(archive, prefix+ONE_MAP))
        master = json.loads(archive.read(prefix+RELAY+"verified.json"))
        verify_relay(master, mix, upload_dir, proof=proof)
        captions = RELAY+relay_name+".srt"
    upload = {key:master[key] for key in ("file","seconds","bytes","sha256")}
    upload.update(location="separate team handoff", url=url, qr=qr, captions=captions)
    return dict(recommended_film=offline, upload_master=upload)


def published_releases(archive, folder):
    """The deployments of the public site that the online receipts observed, oldest first (online/release.json).

    Each online receipt is checked against the release that registers it rather than against this checkout's
    pages, which the offline and staged receipts cover (results/endurance-review/factory-square/online/README.md).
    """
    record = json.loads(archive.read(folder + "online/release.json"))
    check(record.get("schema") == "loadwise-public-release/2" and record.get("releases"),
          "Unknown record of the published releases")
    releases, owner = [], set()
    for release in record["releases"]:
        publication = None
        if release.get("publication_record"):
            publication = json.loads(archive.read(posixpath.normpath(folder + "online/" + release["publication_record"])))
        check(re.fullmatch(r"https://[^/?#\s]+(?:/[^?#\s]*)?", release["url"])
              and (publication is None or (publication["schema"] == "loadwise-publication/1"
                                           and publication["url"] == release["url"]))
              and re.fullmatch(r"[0-9a-f]{40}", release["repository_revision"])
              and release["manifest_observed"]["fleet_orders_application_sha256"]
              == release["applications"]["submission/Fleet-Orders.html"]
              and release["observed_by"] and not owner & set(release["observed_by"]),
              "Inconsistent record of the published release " + str(release.get("id")))
        owner |= set(release["observed_by"])
        releases.append(dict(release, publication=publication))
    return releases


def release_site(release, url):
    """True for the release's site URL and every URL under it, including a project path."""
    base = release["url"] if release["url"].endswith("/") else release["url"] + "/"
    return isinstance(url, str) and (url in (base, base[:-1]) or url.startswith(base))


def registered_receipts(releases, script):
    """(receipt, release) for the online receipt of every release that operator_ui/<script> verifies, oldest first.

    Each release registers one. Which receipts a release has is stated by the record alone, so a record that left
    one out would leave that receipt unread (python -m scripts.check_public_release requires all five).
    """
    found = []
    for release in releases:
        own = [receipt for receipt, command in release["observed_by"].items() if "operator_ui/" + script in command.split()]
        check(len(own) == 1, f"Release {release['id']} registers {len(own)} receipts of operator_ui/{script}; "
                             "a release registers one")
        found.append((own[0], release))
    return found


def require_current(archive, folder="results/endurance-review/factory-square/"):
    """Fail unless the newest release serves this kit's pages and staged manifest (the --require-current mode)."""
    release = published_releases(archive, folder)[-1]
    sources = release.get("application_sources", {})
    stale = [page for page, digest in release["applications"].items()
             if sha(archive.read(sources.get(page, page)).replace(b"\r\n", b"\n") if page == "index.html"
                    else archive.read(sources.get(page, page))) != digest]
    staged = {json.loads(archive.read(receipt))["staged_manifest_sha256"] for receipt in (
        folder + "gallery/browser/browser.json", folder + "driver-gallery/workstation/browser.json")}
    if release.get("manifest_sha256") not in staged or len(staged) != 1:
        stale.append("manifest.json")
    check(not stale, f"The hosted site is stale: release {release['id']} ({release['url']}) does not serve this kit's "
                     + ", ".join(stale) + ". Deploy this commit and record it (python -m scripts.check_public_release --add-release).")


def coverage_receipt_folder(page):
    # The same edition order as operator_ui/check_qnx_coverage.mjs.
    if b'id="item-west-freight-transfer"' in page:
        return "qnx-coverage/west-transfer/"
    if b'id="item-rail-roller-zones"' in page:
        return "qnx-coverage/roller-zones/"
    if b'id="item-shipping-pallet-matrix"' in page:
        return "qnx-coverage/pallet-rack/"
    if b'id="item-shipping-forklift"' in page:
        return "qnx-coverage/shipping-forklift/"
    return "qnx-coverage/shipping-pick/" if b'id="item-shipping-pick"' in page else "qnx-coverage/"


def rack_camera_evidence(archive, files, folder, landing):
    page = "submission/Shipping-Rack-Camera.html"
    optics = folder + "shipping-stock-optics/"
    image = optics + "rack.jpg"
    camera = json.loads(archive.read(optics + "camera.json"))
    picks = json.loads(archive.read(optics + "picks.json"))
    shutter = camera["views"]["rack"]
    width, height = picks["width"], picks["height"]
    check(landing["href"] == page and landing["page_sha256"] == files[page]["sha256"]
          and landing["photo_path"] == image and landing["opened"] == ["desktop", "phone"]
          and [width, height] == landing["dimensions"] == shutter["dimensions"] == [3840, 2160],
          "The gallery did not open the registered 4K rack camera")
    check(files[image]["sha256"] == shutter["sha256"] == picks["image_sha256"] == landing["photo_sha256"]
          and shutter["picks_file"] == "picks.json" and shutter["picks_sha256"] == files[optics + "picks.json"]["sha256"]
          and picks["depth_file"] == "rack-depth.u16.gz"
          and picks["depth_sha256"] == files[optics + picks["depth_file"]]["sha256"],
          "Rack photograph, shutter or registered depth differs")
    depth = gzip.decompress(archive.read(optics + picks["depth_file"]))
    check(len(depth) == 2 * width * height, "Incomplete rack-camera uint16 depth raster")
    embedded = re.search(rb'<script id="data" type="application/json">([^<]+)</script>', archive.read(page))
    check(embedded, "No rack-camera registration in the standalone viewer")
    model = json.loads(embedded[1])
    frame = model["views"][0]
    visible = {s["id"]: s["pick_polygon_px"] for s in picks["items"] if s["visible"]}
    check(model["camera_sha256"] == files[optics + "camera.json"]["sha256"]
          and model["picks_sha256"] == shutter["picks_sha256"] and frame["sha256"] == shutter["sha256"]
          and frame["image"] == "../" + image and (frame["w"], frame["h"]) == (width, height)
          and {s["id"]: s["polygon"] for s in frame["spots"]} == visible and len(frame["spots"]) == len(visible),
          "Standalone viewer differs from the shutter's verified visible faces")
    for source in ("browser", "online"):
        directory = folder + "rack-camera/" + source + "/"
        receipt = json.loads(archive.read(directory + "browser.json"))
        check(receipt["page"] == page and receipt["page_sha256"] == landing["page_sha256"]
              and receipt["camera_sha256"] == model["camera_sha256"] and receipt["pick_sha256"] == model["picks_sha256"]
              and receipt["image_sha256"] == shutter["sha256"] and receipt["visible_count"] == len(visible)
              and set(receipt["views"]) == {"390", "1440"} and set(receipt["images"]) == {"desktop.jpg", "phone.jpg", "selected.jpg"},
              "Rack-camera browser proof differs from the packaged viewer or photograph")
        if source == "online":
            check(receipt["source"].startswith("https://") and receipt["source"].endswith("/" + page)
                  and receipt["application_html_sha256"] == landing["page_sha256"]
                  and receipt["served_image_sha256"] == shutter["sha256"], "Online rack camera served another application or shutter")
        else:
            check(receipt["source"] == page, "Offline rack camera proof came from another page")
        for name, expected in receipt["images"].items():
            check(files[directory + name]["sha256"] == expected, "Changed rack camera screenshot: " + directory + name)
        for view in receipt["views"].values():
            chosen = view["mouse_or_touch_pick"]
            check(chosen in visible and view["keyboard_pick"] in visible and view["blank_cleared"]
                  and abs(view["source_pixels_per_device_pixel"] - 1) < .001
                  and view["fleet"]["id"] == chosen and view["fleet"]["submitted"] == view["fleet"]["queued"] == 0,
                  "The rack visitor did not open the selected carton without dispatch")


def shipping_pick_evidence(archive, files):
    """Join the selected stock address, native trials, solver poses, film and visitor receipts in the ZIP."""
    raw = "results/endurance-v2/shipping-pick/"
    optics = "results/endurance-review/shipping-pick/"
    page = "submission/Shipping-Pick.html"
    def read(name):
        return json.loads(archive.read(name))

    match = re.search(rb'<script id="data" type="application/json">([^<]+)</script>', archive.read(page))
    check(match, "Missing physical trial data in the Shipping F viewer")
    player = json.loads(match[1])
    camera = read(optics+"camera.json")
    audit = read(raw+"report.json")
    slot = read(raw+"plan.json")["slot"]
    check(slot == audit["slot"] == player["slot"] == camera["slot"] == "F-N1-L1-B1"
          and audit["plan_sha256"] == camera["plan_sha256"] == files[raw+"plan.json"]["sha256"]
          and audit["acceptance_sha256"] == files[raw+"acceptance.json"]["sha256"]
          and set(audit["cases"]) == {"native","native-flat","host-fine"}
          and set(player["cases"]) == {"native","native-flat"}, "Wrong physical carton or trial selection")
    for name, outcome in audit["cases"].items():
        folder = raw+name+"/"
        trial = read(folder+"trial.json")
        check(trial["run_id"] == outcome["run_id"] and trial["plan_sha256"] == audit["plan_sha256"]
              and trial["acceptance_sha256"] == audit["acceptance_sha256"]
              and trial["world_sha256"] == outcome["world_sha256"] == files[folder+"world.sdf"]["sha256"]
              and outcome["transferred"] == (name != "native-flat")
              and all(files[folder+path]["sha256"] == value for path,value in trial["files"].items()),
              "Changed Shipping F trial or physical outcome: "+name)
        if name in player["cases"]:
            case = player["cases"][name]
            guest = read(folder+"native.json")
            check(guest["mode"] == trial["mode"] == "QNX" and case["run"] == guest["run_id"] == trial["run_id"]
                  and case["world"] == guest["world_sha256"] == trial["world_sha256"]
                  and case["elf"] == guest["guest_elf_sha256"] == outcome["control_elf_sha256"]
                  and case["wire_sha256"] == trial["files"]["wire.json.gz"] and case["stats"] == outcome,
                  "Viewer did not use the acquired guest transcript for "+name)
    actual = player["cases"]["native"]
    still,film = camera["still"],camera["film"]
    frames = actual["frames"]
    pose_samples = [[f["seq"],f["t"],sha(json.dumps(f["poses"],separators=(",",":")).encode())] for f in frames]
    check(camera["run_id"] == actual["run"] and camera["world_sha256"] == actual["world"]
          and camera["optical_physics_steps"] == 0 and camera["renderer"] == "PathTracing"
          and camera["source_files"] == {k:files[raw+"native/"+k]["sha256"]
                                         for k in ("world.sdf","trace.csv","poses.json.gz","wire.json.gz")}
          and pose_samples == film["source_samples"] and pose_samples[player["hero"]] == [still["seq"],still["time_s"],still["pose_sha256"]]
          and still["dimensions"] == [3840,2160] and film["dimensions"] == [1920,1080]
          and film["frames"] == len(frames) and film["fps"] == player["fps"]
          and abs(video_duration(archive.read(optics+film["file"]))-len(frames)/film["fps"]) < .05,
          "Shipping F optics and displayed link poses differ")
    tracked = read(optics+"label-track.json")
    tags = tracked["frames"]
    check(tracked["schema"] == "loadwise-shipping-pick-label/1" and tracked["run_id"] == actual["run"]
          and tracked["slot"] == slot and tracked["film_sha256"] == film["sha256"]
          and tracked["camera_sha256"] == files[optics+"camera.json"]["sha256"]
          and tracked["poses_sha256"] == camera["source_files"]["poses.json.gz"]
          and [f["index"] for f in tags] == [0,player["hero"],len(frames)-1]
          and all([f["seq"],f["time_s"],f["phase"]] == [frames[f["index"]][k] for k in ("seq","t","phase")] for f in tags),
          "Decoded carton-label evidence refers to different frames, poses or optical media")
    for path,key in (("isaac_bridge/check_shipping_pick_film.py","checker_sha256_lf"),
                     ("operator_ui/static/fleet_carton_finish.js","artwork_sha256_lf")):
        check(sha(archive.read(path).replace(b"\r\n",b"\n")) == tracked[key], "Changed carton label registration: "+path)
    media = {key:{k:camera[key][k] for k in ("file","sha256")} for key in ("still","film")}
    for key,asset in media.items():
        player_key = "movie" if key == "film" else "still"
        check(player[player_key] == "../"+optics+asset["file"]
              and files[optics+asset["file"]]["sha256"] == asset["sha256"] == player[player_key+"_sha256"],
              "Changed Shipping F optical asset: "+key)
    for mode in ("browser","online"):
        folder = optics+mode+"/"
        proof = read(folder+"browser.json")
        check(proof["page"] == page and proof["page_sha256"] == files[page]["sha256"]
              and proof["rack_page_sha256"] == files["submission/Shipping-Rack-Camera.html"]["sha256"]
              and proof["report_sha256"] == files[raw+"report.json"]["sha256"]
              and proof["camera_sha256"] == player["camera_sha256"] == files[optics+"camera.json"]["sha256"]
              and proof["media"] == media and set(proof["views"]) == {"phone","desktop"}
              and set(proof["images"]) == {"desktop.jpg","phone.jpg","flat.jpg"}
              and all(files[folder+image]["sha256"] == h for image,h in proof["images"].items()),
              "Shipping F browser evidence refers to a different viewer, physical trial or photograph")
        if mode == "online":
            check(proof["source"].startswith("https://") and proof["source"].endswith("/"+page)
                  and proof["application_html_sha256"] == proof["page_sha256"]
                  and proof["public_media"] == {key:asset["sha256"] for key,asset in media.items()},
                  "Online Shipping F film, still or application differs")
        for view in proof["views"].values():
            check(view["slot_link"] and view["other_has_no_physical_pick"] and view["flat_without_movie"]
                  and view["initial"]["seq"] == still["seq"] and view["placed"]["phase"] == "PLACED"
                  and view["flat"]["phase"] == "CLEARANCE_HOLD" and view["fleet"] == {"selected":slot,"orders":0,"requests":0},
                  "Visitor did not inspect both physical results for this stock address")


def mobile_shipping_evidence(archive, files):
    """Join the selected inventory address, five guest processes, two optical runs and the visitor records."""
    page = "submission/Shipping-Forklift.html"
    raw = "results/endurance-v2/shipping-mobile-pick/"
    optics = "results/endurance-review/shipping-mobile-pick/"
    stock = "results/endurance-review/factory-square/shipping-stock-optics/"

    def read(path):
        return json.loads(archive.read(path))

    found = re.search(rb'<script[^>]*type="application/json"[^>]*>([^<]+)</script>', archive.read(page))
    check(found, "Missing recorded forklift cases in the standalone page")
    player = json.loads(found[1])
    roster = read(raw+"slots-acceptance.json")["cases"]
    audit = read(raw+"report.json")
    cases = player["cases"]
    check(set(roster) == set(audit["cases"]) == {"native","native-east","native-flat","native-blocked","native-upper","host-fine"}
          and set(cases) == ((set(roster)-{"host-fine"})|{"pallet","bare"}) and player["audit_sha256"] == files[raw+"report.json"]["sha256"]
          and player["photo_sha256"] == files[stock+"rack.jpg"]["sha256"] and player["picks_sha256"] == files[stock+"picks.json"]["sha256"]
          and {slot["id"] for slot in player["slots"]} == {s["id"] for s in read(stock+"camera.json")["slots"]},
          "Wrong forklift trials or rack inventory")
    cameras = {}
    media = {"rack":{"file":stock+"rack.jpg","sha256":files[stock+"rack.jpg"]["sha256"]}}
    pallet_raw = "results/endurance-v2/shipping-pallet-pick/"
    pallet_optics = "results/endurance-review/shipping-pallet-pick/"
    pallet_report = read(pallet_raw+"report.json")
    pallet_gate = read(pallet_raw+"acceptance.json")
    probe = read(pallet_raw+"free-drop/receipt.json")
    check(probe["world_sha256"] == files[pallet_raw+"free-drop/drop.sdf"]["sha256"] and probe["elapsed_s"] == .1
          and set(probe["measured_vz_mps"]) == {"pallet","selected_carton","implicit_reference"}
          and all(abs(v+probe["gravity_mps2"]*.1)<1e-6 for v in probe["measured_vz_mps"].values()),
          "Explicit free-body weight did not match native Gazebo gravity")
    check(player["pallet_audit_sha256"] == files[pallet_raw+"report.json"]["sha256"]
          and len(pallet_report["cases"]) == 3 and player["bench_delta_xy_m"] == [0,-2.02], "Different intact-rack test layout")
    trials = [(key,key,raw,optics,audit,condition) for key,condition in roster.items()]
    for folder,label in (("native","pallet"),("native-bare","bare"),("host-fine","host-fine")):
        condition = pallet_gate["cases"][folder]
        trials.append((label,folder,pallet_raw,pallet_optics,pallet_report,
                       dict(case=condition["condition"],endpoint=condition["endpoint"],slot=pallet_gate["slot"])))
    for key,folder,physical,camera_dir,summary,condition in trials:
        directory = physical+folder+"/"
        tr = read(directory+"trial.json")
        result = summary["cases"][folder]
        fields = [("plan.json","plan_sha256"),("acceptance.json","acceptance_sha256")]
        if physical == raw:
            fields.append(("slots-acceptance.json","slots_acceptance_sha256"))
        for source,field in fields:
            check(tr[field] == summary[field] == files[physical+source]["sha256"], "Unregistered forklift test: "+key)
        check(tr["run_id"] == result["run_id"] and tr["world_sha256"] == result["world_sha256"] == files[directory+"world.sdf"]["sha256"]
              and result["slot"] == tr["slot"] == condition["slot"] and tr["case"] == condition["case"]
              and result["phases"][-1] == ("PARKED" if condition["endpoint"] == "placed" else condition["endpoint"])
              and all(files[directory+name]["sha256"] == digest for name,digest in tr["files"].items()),
              "Physical records or outcome differ: "+key)
        if physical == pallet_raw:
            weight = read(directory+"gravity.json")
            check(weight["run_id"] == tr["run_id"] and weight["first_iteration"] == 0 and
                  weight["application_count"] == tr["physics_steps"]+1 and
                  all(item["world_force_n"] == [0,0,-item["mass_kg"]*probe["gravity_mps2"]]
                      for item in weight["bodies"].values()), "Wrong B4 free-body weight or application interval")
        if key == "host-fine":
            check(result["mode"] == tr["mode"] == "HOST", "Finer confirmation has an incorrect owner")
            continue
        item = cases[key]
        guest = read(directory+"native.json")
        check(guest["mode"] == tr["mode"] == result["mode"] == "QNX" and item["stats"] == result
              and guest["run_id"] == item["run"] == tr["run_id"] and item["pid"] == guest["pid"]
              and guest["world_sha256"] == item["world"] == tr["world_sha256"]
              and guest["guest_elf_sha256"] == item["elf"] == result["control_elf_sha256"]
              and item["wire_sha256"] == tr["files"]["wire.json.gz"], "Different wheeled QNX authority: "+key)
        if key not in ("native","native-east","pallet"):
            check("movie" not in item and "still" not in item, "A refused bay borrows another bay's movie")
            continue
        photo = camera_dir+folder+"/"
        camera = read(photo+"camera.json")
        cameras[key] = files[photo+"camera.json"]["sha256"]
        check(camera["run_id"] == tr["run_id"] and camera["slot"] == tr["slot"] and camera["optical_physics_steps"] == 0
              and camera["source_files"] == {n:tr["files"][n] for n in ("world.sdf","trace.csv","poses.json.gz","wire.json.gz")}
              and item["camera_sha256"] == cameras[key], "Different truck or poses in the optical replay: "+key)
        poses = json.loads(gzip.decompress(archive.read(directory+"poses.json.gz")))["frames"]
        chain = [[f["seq"],f["time_s"],sha(json.dumps(f["poses"],separators=(",",":")).encode())]
                 for f in poses[::round(1/(tr["control_s"]*camera["film"]["fps"]))]]
        check(chain == camera["film"]["observations"] and chain[item["hero"]] == camera["still"]["observation"]
              and [row[:2] for row in item["frames"]] == [f[:2] for f in chain], "Misregistered forklift optical clock")
        for role,field in (("film","movie"),("still","still")):
            asset = camera[role]
            path = photo+asset["file"]
            check(item[field] == "../"+path and item[field+"_sha256"] == asset["sha256"] == files[path]["sha256"],
                  "Changed forklift optical media: "+path)
            media[key+"/"+role] = {"file":path,"sha256":asset["sha256"]}
        for producer,digest in camera["source_sha256_lf"].items():
            verify_recorded_producer(archive,"isaac_bridge/"+producer,digest)
    for mode in ("browser","online"):
        directory = optics+mode+"/"
        receipt = read(directory+"browser.json")
        check(receipt["schema"] == "loadwise-shipping-mobile-browser/1" and receipt["page"] == page
              and receipt["page_sha256"] == files[page]["sha256"] and receipt["report_sha256"] == files[raw+"report.json"]["sha256"]
              and receipt["rack_page_sha256"] == files["submission/Shipping-Rack-Camera.html"]["sha256"]
              and receipt["pallet_report_sha256"] == files[pallet_raw+"report.json"]["sha256"]
              and receipt["camera_sha256"] == cameras and receipt["media"] == media
              and set(receipt["images"]) == {"desktop.jpg","phone.jpg","second-bay.jpg","refusal.jpg","pallet.jpg"}
              and set(receipt["views"]) == {"desktop","phone"} and
              all(files[directory+n]["sha256"] == h for n,h in receipt["images"].items()),
              "Forklift visitor evidence does not match the shipped build")
        if mode == "online":
            check(receipt["source"].endswith("/"+page) and receipt["source"].startswith("https://")
                  and receipt["application_html_sha256"] == files[page]["sha256"]
                  and receipt["public_media"] == {k:v["sha256"] for k,v in media.items()}, "Published forklift page differs")


def pallet_rack_evidence(archive, files):
    """Bind the inventory selection, individual recordings and optical witnesses inside a kit."""
    page="submission/Pallet-Rack.html"
    raw="results/endurance-v2/shipping-pallet-matrix/"
    optics="results/endurance-review/pallet-rack/"
    read=lambda name:json.loads(archive.read(name))
    plot=optics+"slots/F-N2-L3-B5/stability.png"
    chart=archive.read(plot)
    check(plot.encode() in archive.read("docs/DEMO.md") and
          "operator_ui/plot_pallet_stability.py" in files and chart.startswith(b"\x89PNG\r\n\x1a\n") and
          len(chart)>24 and int.from_bytes(chart[16:20],"big")>=1600 and int.from_bytes(chart[20:24],"big")>=900,
          "The high-bay stability plot or its reproduction instructions are missing")
    report=read(raw+"report.json")
    plan=read(raw+"plan.json")
    stock={f"F-N{r}-L{l}-B{b}" for r in (1,2) for l in (1,2,3) for b in range(1,6)}
    isolation=read(optics+"isolation.json")
    check(isolation["schema"]=="loadwise-isolated-pallet-shutters/1" and set(isolation["cases"])==stock
          and isolation["addresses"]==isolation["independent_capture_processes"]==len(stock) and isolation["shutters"]==90
          and set(isolation["rejected_controls"])=={"foreign_sku","extra_deposit"},"Incomplete independent stock shutter audit")
    found=re.search(rb'<script[^>]*\bid="index"[^>]*>([^<]+)</script>',archive.read(page))
    check(found,"Missing native pallet address index")
    index=json.loads(found[1])
    entries={s["id"]:s for s in index["slots"]}
    view=read(optics+"camera.json")
    check(set(entries)==set(report["cases"])==set(plan["conditions"])=={s["id"] for s in view["slots"]}==stock
          and report["native_trials"]==len(stock) and report["plan_sha256"]==files[raw+"plan.json"]["sha256"]
          and report["completed_addresses"]==sum(c["transferred"] for c in report["cases"].values())
          and report["acceptance_sha256"]==files[raw+"acceptance.json"]["sha256"]
          and index["reportSha256"]==files[raw+"report.json"]["sha256"]
          and index["isolationSha256"]==files[optics+"isolation.json"]["sha256"]
          and index["planSha256"]==report["plan_sha256"] and index["photoSha256"]==view["views"]["rack"]["sha256"],
          "The pallet rack, native records and warehouse inventory differ")
    mesh=read(optics+"truck.json")
    check(mesh["file_sha256"]==files[optics+"truck.js"]["sha256"] and mesh["payload_sha256"]==index["truckSha256"]
          and len(mesh["links"])==11 and mesh["triangles"]>0,"Different interactive reach-truck asset")
    for item in view["views"].values():
        check(item["sha256"]==files[optics+item["file"]]["sha256"] and item["dimensions"]==[3840,2160],
              "Wrong registered warehouse overview image")
    picks=read(optics+"picks.json")
    check(view["views"]["rack"]["picks_sha256"]==files[optics+"picks.json"]["sha256"] and
          picks["depth_sha256"]==files[optics+picks["depth_file"]]["sha256"] and
          {i["id"] for i in picks["items"] if i["visible"]}==stock,"A palletized carton has no visible selection")
    assets={optics+"rack.jpg",optics+"truck.js",plot}
    run_ids,worlds=set(),set()
    movies=[]
    for slot in sorted(stock):
        d=raw+slot+"/"
        artifact=optics+"slots/"+slot+"/"
        t=read(d+"trial.json")
        native=read(d+"native.json")
        case=report["cases"][slot]
        item=entries[slot]
        camera=read(artifact+"camera.json")
        shutter=isolation["cases"][slot]
        run=t["run_id"]
        world=t["world_sha256"]
        check(run==native["run_id"]==case["run_id"]==camera["run_id"]==item["run"]
              and world==native["world_sha256"]==case["world_sha256"]==camera["world_sha256"]==item["world"]
              and native["guest_elf_sha256"]==case["control_elf_sha256"]==item["elf"]
              and case["mode"]==t["mode"]==native["mode"]=="QNX" and native["pid"]>1
              and t["slot"]==case["slot"]==camera["slot"]==slot and native["status"]=="complete"
              and t["files"]["world.sdf"]==world and all(files[d+n]["sha256"]==h for n,h in t["files"].items())
              and t["plan_sha256"]==report["plan_sha256"] and t["acceptance_sha256"]==report["acceptance_sha256"]
              and camera["poses_sha256"]==t["files"]["poses.json.gz"] and camera["optical_physics_steps"]==0,
              "Wrong addressed forklift, controller or measured stock in "+slot)
        run_ids.add(run)
        worlds.add(world)
        if slot=="F-N2-L3-B5":
            check(item["stability"]==dict(url="../"+plot, sha256=files[plot]["sha256"], run=run,
                  seq=camera["photos"]["carry"]["seq"], traceSha256=t["files"]["trace.csv"]),
                  "Upper-bay stability plot uses a different source reading")
        else:
            check(item["stability"] is None,"Stability plot displayed for an unrecorded bay: "+slot)
        record_path=posixpath.normpath(posixpath.join("submission",item["dataPath"]))
        assets.add(record_path)
        reg=read(artifact+"record.json")
        check(files[record_path]["sha256"]==reg["script_sha256"] and reg["slot"]==slot and reg["run"]==run
              and reg["payload_sha256"]==item["dataSha256"],"Changed address replay: "+slot)
        script=archive.read(record_path)
        match=re.fullmatch(rb'window\.LoadWiseRackRun\(("F-N[12]-L[123]-B[1-5]"),"([A-Za-z0-9+/=]+)"\);\s*',script)
        check(match and json.loads(match[1])==slot,"Wrong lazy-load address: "+slot)
        packed=base64.b64decode(match[2],validate=True)
        check(sha(packed)==item["dataSha256"],"Wrong compressed replay payload: "+slot)
        replay=json.loads(gzip.decompress(packed))
        check(replay["slot"]==slot and replay["run"]==run and replay["world"]==world and replay["elf"]==item["elf"]
              and replay["wire_sha256"]==t["files"]["wire.json.gz"] and replay["poses_sha256"]==camera["poses_sha256"],
              "A replay refers to different live inputs: "+slot)
        frames=json.loads(gzip.decompress(archive.read(d+"poses.json.gz")))["frames"]
        wire=json.loads(gzip.decompress(archive.read(d+"wire.json.gz")))
        stride=round(1/(t["control_s"]*replay["fps"]))
        check(len(replay["samples"])==len(frames[::stride]) and all(row[:2]==[pose["seq"],pose["time_s"]] and
              row[-1]==cmd["command"] for row,pose,cmd in zip(replay["samples"],frames[::stride],wire[::stride])),
              "Displayed QNX reply differs from its measured physics frame: "+slot)
        check(set(item["photos"])==set(camera["photos"])=={"entry","carry","placed"},"Missing native slot photographs")
        check(shutter["run_id"]==run and shutter["camera_sha256"]==files[artifact+"camera.json"]["sha256"],
              "Different isolated camera process: "+slot)
        for key,photo in camera["photos"].items():
            assets.add(artifact+photo["file"])
            f=frames[photo["seq"]-1]
            check(f["seq"]==photo["seq"] and f["time_s"]==photo["time_s"]
                  and item["photos"][key]["url"]=="../"+artifact+photo["file"]
                  and all(item["photos"][key][k]==v for k,v in photo.items())
                  and files[artifact+photo["file"]]["sha256"]==photo["sha256"],
                  "Wrong photographed address or observation: "+slot)
            depth=shutter["shutters"][key]
            check(photo["depth_file"]==key+"-depth.u16.gz" and depth["seq"]==photo["seq"]
                  and depth["rgb_sha256"]==photo["sha256"]
                  and files[artifact+photo["depth_file"]]["sha256"]==photo["depth_sha256"]==depth["depth_sha256"],
                  "The recorded photograph has a different depth exposure: "+slot)
        check(bool(item["film"])==("film" in camera),"The page links a different slot's film")
        if "film" in camera:
            film=camera["film"]
            movies.append(slot)
            assets.add(artifact+film["file"])
            check(item["film"]["url"]=="../"+artifact+film["file"]
                  and all(item["film"][k]==v for k,v in film.items())
                  and files[artifact+film["file"]]["sha256"]==film["sha256"] and film["playback_rate"]==4
                  and film["fps"]==25 and film["seq"]==list(range(1,film["seq"][-1]+1,8))
                  and all(frames[s-1]["seq"]==s for s in film["seq"]),"Wrong registered pallet transfer film")
            original=read(artifact+film["original_receipt"])
            check(files[artifact+film["original_receipt"]]["sha256"]==film["original_receipt_sha256"]
                  and original["slot"]==slot and original["run_id"]==run and original["world_sha256"]==world
                  and original["film"]["sha256"]==film["sha256"] and original["film"]["seq"]==film["seq"],
                  "The retained upper-bay movie has a different physics or camera registration")
    check(len(run_ids)==len(worlds)==len(stock),"Stock addresses share a physics or native session")
    check(movies==["F-N2-L3-B5"],"Different physical run used for the upper-tier pallet film")
    rep=raw+"repetitions/"
    if rep+"report.json" in files:
        measured=read(rep+"report.json")
        observed=read(rep+"original-launch.json")
        check(measured["primary_report_sha256"]==files[raw+"report.json"]["sha256"]
              and measured["launcher_sha256"]==files[rep+"batch.json"]["sha256"]
              and set(measured["cases"])==set(observed["affected_slots"]) and measured["repeat_count"]==3,
              "The independently repeated launches do not match the initial caveat")
        for slot,case in measured["cases"].items():
            trial=read(rep+slot+"/trial.json")
            check(case["original_run_id"]==report["cases"][slot]["run_id"] and case["repeated_run_id"]==trial["run_id"]
                  and case["repeated_trial_sha256"]==files[rep+slot+"/trial.json"]["sha256"]
                  and trial["world_sha256"]==case["world_sha256"] and
                  all(files[rep+slot+"/"+n]["sha256"]==h for n,h in trial["files"].items()),
                  "Serial native repeat is missing its recorded source: "+slot)
    for mode in ("browser","online"):
        directory=optics+mode+"/"
        b=read(directory+"browser.json")
        check(b["schema"]=="loadwise-pallet-rack-browser/1" and b["page"]==page
              and b["page_sha256"]==files[page]["sha256"] and b["report_sha256"]==files[raw+"report.json"]["sha256"]
              and b["camera_sha256"]==files[optics+"camera.json"]["sha256"] and set(b["media"])==assets
              and set(b["views"])=={"desktop","phone"} and all(files[directory+n]["sha256"]==h for n,h in b["images"].items())
              and all(files[n]["sha256"]==h for n,h in b["media"].items()),
              "Pallet-rack browser evidence differs from the release")
        if mode=="online":
            check(b["application_html_sha256"]==files[page]["sha256"] and b["public_media"]==b["media"],
                  "The served rack application differs from the local release")


def pallet_fleet_evidence(archive,files):
    page="submission/Pallet-Fleet.html"
    base="submission/Fleet-Dispatch.html"
    rack="submission/Pallet-Rack.html"
    code=archive.read("operator_ui/static/pallet_fleet.js").replace(b"\r\n",b"\n")
    block=(b'<script id="palletFleetEdition" data-fleet-sha256="'+files[base]["sha256"].encode("ascii")+
           b'">\n'+code+b'\n</script>\n')
    original=archive.read(base)
    check(original.count(b"</body>")==1 and archive.read(page)==original.replace(b"</body>",block+b"</body>"),
          "The integrated rack launcher differs from the signed five-vehicle map")
    for edition in ("fleet-browser","fleet-online"):
        directory="results/endurance-review/pallet-rack/"+edition+"/"
        b=json.loads(archive.read(directory+"browser.json"))
        check(b["schema"]=="loadwise-pallet-fleet-visit/1" and b["page_sha256"]==files[page]["sha256"]
              and b["fleet_source_sha256"]==files[base]["sha256"] and b["rack_page_sha256"]==files[rack]["sha256"]
              and set(b["views"])=={"desktop","phone"} and set(b["images"])==
              {"desktop-map.jpg","desktop-pickup.jpg","phone-map.jpg","phone-pickup.jpg"}
              and all(files[directory+n]["sha256"]==h for n,h in b["images"].items()),
              "The fleet-to-rack visit refers to a different operator page")
        for device,slot in (("desktop","F-N1-L3-B3"),("phone","F-N1-L1-B4")):
            v=b["views"][device]
            trial=json.loads(archive.read("results/endurance-v2/shipping-pallet-matrix/"+slot+"/trial.json"))
            check(v["slot"]==slot and v["run"]==trial["run_id"] and v["world"]==trial["world_sha256"]
                  and v["orders_before"]==v["orders_after"] and len({o[1] for o in v["orders_after"]})==5
                  and v["queue_before"]==v["queue_after"] and v["queue_before"][0][1:]==[slot,"carrier",False]
                  and v["retained_document"] and v["returned_focus"] and v["dialog_within_viewport"]
                  and v["moving_before"]>=2,"Pallet dialog lost the selected slot or concurrent fleet orders")
        if edition=="fleet-online":
            check(b["application_html_sha256"]==files[page]["sha256"],"Public pallet-fleet page differs")


def private_edit_evidence(archive,files):
    for title in ("LoadWise-First-Look","LoadWise-Rack-Dispatch","LoadWise-Factory-Tour"):
        path="submission/"+title
        movie=path+".mp4"
        if movie not in files:
            continue
        cut=json.loads(archive.read(path+".json"))
        seconds=video_duration(archive.read(movie),submission_cut=title!="LoadWise-Factory-Tour")
        caption=files[path+".srt"]["sha256"]
        check(abs(seconds-cut["seconds"])<.13 and cut["seconds"]>0,"Changed editorial duration: "+title)
        if title=="LoadWise-First-Look":
            check(cut["schema"]=="loadwise-first-look/1" and cut["video_sha256"]==files[movie]["sha256"]
                  and cut["subtitle_sha256"]==caption and cut["bytes"]==files[movie]["bytes"]
                  and cut["editorial_source_sha256"]==files["scripts/capture_factory_trailer.py"]["sha256"]
                  and cut["frames"]==sum(s["duration_frames"] for s in cut["shots"])
                  and abs(cut["frames"]/25-seconds)<.13 and cut["score"]["peak_dbfs"]<0,
                  "First-look film differs from the documented edit")
            for shot in cut["shots"]:
                check(files[shot["source"]]["sha256"]==shot["source_sha256"]
                      and files[shot["receipt"]]["sha256"]==shot["receipt_sha256"]
                      and shot["duration_frames"]>0,"Missing registered First Look shot")
        else:
            producer="scripts/capture_dispatch_edit.py"
            check(cut["schema"]=="loadwise-factory-dispatch-edit/1" and cut["sha256"]==files[movie]["sha256"]
                  and cut["film"]==title+".mp4" and cut["captions_sha256"]==caption and cut["frame_rate"]==25
                  and cut["source_sha256_lf"]==sha(archive.read(producer).replace(b"\r\n",b"\n"))
                  and cut["edition"]==("jury" if title=="LoadWise-Rack-Dispatch" else "tour")
                  and (cut["edition"]!="jury" or seconds<180),"Recorded presentation cut differs: "+title)
            cursor=0.
            for s in cut["cuts"]:
                check(abs(s["start_s"]-cursor)<.001 and s["end_s"]>cursor
                      and 0<s["voice_s"]<s["end_s"]-s["start_s"]
                      and files[s["source"]]["sha256"]==s["source_sha256"]
                      and files[s["evidence"]]["sha256"]==s["evidence_sha256"],"Different dispatch shot: "+s["title"])
                cursor=s["end_s"]
            check(abs(cursor-seconds)<.13,"Dispatch chapter timeline and film differ")
            workcell="results/endurance-review/factory-square/dispatch-film-screen/workcell.json"
            take=json.loads(archive.read(workcell))
            selected=take["workcell"]
            leg=take["takes"]["workcell"]
            trial=json.loads(archive.read("results/endurance-v2/shipping-pallet-matrix/F-N2-L3-B5/trial.json"))
            check(any(s["evidence"]==workcell and s["source_sha256"]==leg["sha256"] for s in cut["cuts"])
                  and take["page"]=="submission/Pallet-Fleet.html" and take["page_sha256"]==files[take["page"]]["sha256"]
                  and selected["page"]=="submission/Pallet-Rack.html" and selected["page_sha256"]==files[selected["page"]]["sha256"]
                  and selected["address"]==trial["slot"] and selected["run"]==trial["run_id"]
                  and len({r[1] for r in selected["retained_orders"]})==5 and selected["clock_s"][0]<selected["clock_s"][1],
                  "Filmed selection does not match the delivered desk, active fleet or native high-bay trial")
            if cut["edition"]=="jury":
                preview=cut["preview"]
                frames=preview["frames"]
                chapters={s["title"]:s for s in cut["cuts"]}
                check(preview["path"]=="results/endurance-review/factory-square/dispatch-film-screen/judge-preview.jpg"
                      and preview["sha256"]==files[preview["path"]]["sha256"]
                      and archive.read(preview["path"]).startswith(b"\xff\xd8\xff")
                      and len(frames)==len({f["chapter"] for f in frames})==6
                      and all(chapters[f["chapter"]]["start_s"]<=f["time_s"]<chapters[f["chapter"]]["end_s"] for f in frames),
                      "The judge-cut contact sheet differs from its six registered chapter frames")


class LwfcKitProvenance:
    """Bind current ZIP members to the published index and optionally re-read the original inputs."""

    def __init__(self, archive, files, *, require_originals=False, original_zip=None):
        from scripts import lwfc_evidence

        self.index = lwfc_evidence.parse_index(archive.read(lwfc_evidence.MANIFEST))
        self.originals = {}
        for name, record in self.index["files"].items():
            public = archive.read(name)
            check(sha(public) == record["public_sha256"] == files[name]["sha256"],
                  "Changed public LWFC file: " + name)
            if require_originals or original_zip is not None:
                original = lwfc_evidence.original_bytes(ROOT, name, archive=original_zip)
                check(sha(original) == record["original_sha256"], "Changed original LWFC file: " + name)
                self.originals[name] = original

    def recorded_page(self, page):
        from scripts.lwfc_evidence import filmed_page
        return filmed_page(page, self.index)

    def recorded_digest(self, name, files):
        if name in self.originals:
            return sha(self.originals[name])
        if name in self.index["files"]:
            return self.index["files"][name]["original_sha256"]
        return files[name]["sha256"]

    def report(self):
        report = dict(public_files_verified=len(self.index["files"]), original_revision=self.index["source_revision"],
                      original_files_verified=len(self.originals))
        if not self.originals:
            report["original_check"] = (
                "Re-run with --require-lwfc-originals in a checkout containing the pinned revision "
                "or --lwfc-original-zip PATH to its source ZIP.")
        return report


def lwfc_film_evidence(archive,files,provenance=None):
    """The LWFC film (scripts/capture_lwfc_edit.py): film, captions, producer, cuts, takes, references and figure table."""
    path="submission/"+LWFC_FILM
    movie=path+".mp4"
    if movie not in files:
        return
    cut=json.loads(archive.read(path+".json"))
    seconds=video_duration(archive.read(movie))
    producer="scripts/capture_lwfc_edit.py"
    def recorded_digest(name):
        return provenance.recorded_digest(name, files) if provenance else files[name]["sha256"]

    producer_digest = (recorded_digest(producer) if provenance else
                       sha(archive.read(producer).replace(b"\r\n",b"\n")))
    check(cut["schema"]=="loadwise-lwfc-film/1" and cut["film"]==LWFC_FILM+".mp4" and cut["sha256"]==files[movie]["sha256"]
          and cut["bytes"]==files[movie]["bytes"] and cut["captions_sha256"]==files[path+".srt"]["sha256"] and cut["frame_rate"]==25
          and cut["source_sha256_lf"]==producer_digest
          and abs(seconds-cut["seconds"])<.13 and seconds<180,"The LWFC film differs from its receipt")
    for name,digest in cut["imports"].items():
        check(name in files and sha(archive.read(name).replace(b"\r\n",b"\n"))==digest,"The LWFC film's edit imports changed: "+name)
    cursor=0.
    for c in cut["cuts"]:
        check(abs(c["start_s"]-cursor)<.001 and c["end_s"]>c["start_s"] and 0<c["voice_s"]<c["end_s"]-c["start_s"]
              and all(files[t["file"]]["sha256"]==t["sha256"] for t in c["takes"])
              and files[c["reference"]["file"]]["sha256"]==c["reference"]["sha256"] and c["reference"]["ssim"]>=.97,
              "LWFC film cut differs from its takes or reference frame: "+c["id"])
        cursor=c["end_s"]
    check(len(cut["cuts"])==17 and abs(cursor-seconds)<.13,"The LWFC film's cuts and the film differ")
    for name,take in cut["takes"].items():
        check(recorded_digest(take["receipt"])==take["receipt_sha256"] and take["result"]=="PASS"
              and all(files[o["file"]]["sha256"]==o["sha256"] for o in take["outputs"].values()),"LWFC film take differs: "+name)
    check(files[cut["figures"]]["sha256"]==cut["figures_sha256"] and files[cut["takes_plan"]]["sha256"]==cut["takes_plan_sha256"]
          and files[cut["preview"]["path"]]["sha256"]==cut["preview"]["sha256"],"The LWFC film's figure table, take plan or preview differs")
    # The film-source page of takes T08-T12 (a gzip beside the film record), which the edit's --check does not re-hash: its
    # gzip and the page in it must equal source/pages.json and every take receipt that names it.
    pages={p["file"]:p for p in json.loads(archive.read(LWFC_FILM_DIR+"source/pages.json"))["pages"]}
    for name,take in cut["takes"].items():
        raw_receipt = (provenance.originals[take["receipt"]] if provenance and take["receipt"] in provenance.originals
                       else archive.read(take["receipt"]))
        page=json.loads(raw_receipt)["page"]
        check(page["path"]==take["page"] and page["sha256"]==take["page_sha256"],"LWFC film take names another page: "+name)
        if provenance and page["path"] == FACTORY_CONTROL:
            check(sha(provenance.recorded_page(archive.read(FACTORY_CONTROL))) == page["sha256"],
                  "LWFC film take differs from the recorded Factory Control page: " + name)
        if page["path"].endswith(".html.gz"):
            entry=pages.get(page["path"],{})
            check(page["path"] in files and files[page["path"]]["sha256"]==entry.get("gzip_sha256")
                  and sha(gzip.decompress(archive.read(page["path"])))==entry.get("page_sha256")==page["sha256"],
                  "The LWFC film-source page differs from its takes: "+name)
    # The film record's digest lists: the release build's and the one added after the independent review.
    for sums in (LWFC_FILM_DIR+"SHA256SUMS",LWFC_FILM_DIR+"after-review/SHA256SUMS"):
        folder=sums.rsplit("/",1)[0]+"/"
        for line in archive.read(sums).decode("ascii").splitlines():
            digest,name=line.split(None,1)
            member=folder+name.strip().lstrip("*")
            check(member in files and recorded_digest(member)==digest,"An LWFC film record differs from "+sums+": "+name)
    # Living documents (the entry, the sources list, the reports) change after the film. The receipt keeps their build-time
    # digests as provenance only; their claims are bound by text, which after-review/living-sources.json states in data.
    living=("submission/ENTRY.md","docs/SOURCES.md","results/lwfc/README.md","results/scout-boot/README.md")
    marker={d["path"]:d for d in json.loads(archive.read(LWFC_FILM_DIR+"after-review/living-sources.json"))["documents"]}
    check(sorted(marker)==sorted(living) and all(d["binding"]=="content" for d in marker.values()),
          "The LWFC film's living-document marker lists other documents")
    for figure in cut["figure_table"]:
        check(figure["observed"]==figure["expect"]
              and all((source in living and digest==marker[source]["build_sha256"]
                       and figure["id"] in {f["id"] for f in marker[source]["figures"]})
                      or (source not in living and source in files and recorded_digest(source)==digest)
                      for source,digest in figure["sources"].items()),
              "An LWFC film figure no longer matches its file: "+figure["id"])
    for source,document in marker.items():
        body=archive.read(source).decode("utf-8") if source in files else ""
        check(all(any(all(p in line for p in f["phrases"]) for line in body.split("\n")) if f.get("same_line")
                  else all(p in body for p in f["phrases"]) for f in document["figures"]),
              "An LWFC film claim is no longer in "+source)


def onboard_drive_evidence(archive, files, directory, manifest, atlas, app):
    """Join the in-browser round trip to its actual build, lighting samples and encoded video."""
    from scripts.driver_photographs import sampled_drive_traversal

    receipt = json.loads(archive.read(directory + "drive.json"))
    name = directory + "onboard-drive.mp4"
    clip = archive.read(name)
    movie = receipt["movie"]
    source = receipt["source"].replace("\\", "/")
    check(receipt["schema"] == "loadwise-onboard-round-trip/1" and
          (source == app or source.endswith("/"+app)) and
          receipt["app_sha256"] == files[app]["sha256"] and
          receipt["optics_sha256"] == manifest["onboard_optics_sha256"],
          "Onboard trip was captured from a different desk or lighting set")
    duration = video_duration(clip, submission_cut=False)
    check(movie["file"] == "onboard-drive.mp4" and movie["codec"] == "h264" and
          movie["sha256"] == sha(clip) == files[name]["sha256"] == manifest["files"][name]["sha256"] and
          abs(movie["duration_s"]-duration) < .05 and abs(receipt["elapsed_s"]-duration) < .35 and
          receipt["composited_frames"] > 15 and [receipt["width"], receipt["height"]] == [1280, 720],
          "Onboard trip movie or measured shutter interval differs")
    cameras = receipt["cameras"]
    check(set(cameras) == {"front", "rear"} and
          abs(cameras["front"]["end_x_m"]-cameras["rear"]["start_x_m"]) < .10 and
          abs(cameras["front"]["start_x_m"]-cameras["rear"]["end_x_m"]) < .10,
          "The two camera trips do not share a turnaround and return bay")
    station_ids = {v["id"] for v in atlas["views"]}
    for lens, sign in (("front", 1), ("rear", -1)):
        visit = cameras[lens]
        samples = visit["observed_states"]
        check(visit["moving_samples"] == len(samples) >= 5 and
              (visit["end_x_m"]-visit["start_x_m"])*sign > 5 and
              all(s["mode"] == "auto" and s["camera"] == "onboard-"+lens and s["speed"]*sign > .25 for s in samples),
              "Wrong direction or camera in onboard trip")
        check(sampled_drive_traversal(visit), "Moving onboard samples do not traverse the recorded aisle")
        lit = [s["optics"] for s in samples if s.get("optics") and s["optics"]["active"] and
               s["optics"]["ground"] and not s["optics"]["errors"]]
        used = {part for lighting in lit for part in lighting["stations"].split(",") if part}
        check(visit["samples_with_optics"] == len(lit) >= .9*len(samples) and
              set(visit["stations"]) == used and len(used) >= 2 and used <= station_ids,
              "The moving camera lost its registered aisle or floor")


def first_visit_evidence(archive, files, manifest):
    from scripts.stage_judge_site import PublicHTML

    folder = "results/endurance-review/twin-mobile-pick/first-visit/offline/"
    first = json.loads(archive.read(folder + "browser.json"))
    entry = archive.read("operator_ui/static/factory_entry.html").replace(b"\r\n", b"\n")
    document = PublicHTML()
    document.feed(entry.decode("utf-8"))
    eager_player = any(posixpath.normpath(link) == "entry-motion.js" for link in document.links)
    mobile_form = "operator_ui/static/fleet_map_shortcuts.css" in files
    direct_schema = "loadwise-map-first-visit/9" if mobile_form else "loadwise-map-first-visit/8"
    if first["schema"] != direct_schema:
        # A historical cinematic visit is evidence for its original eager-loading page.
        check(eager_player and first["schema"] in {
            "loadwise-map-first-visit/5", "loadwise-map-first-visit/6", "loadwise-map-first-visit/7"},
            "Cinematic first-visit receipt belongs to a different staged release")
        return
    check(not eager_player and first["source"] == "loopback staged release"
          and first["landing_application_sha256"] == first["manifest_landing_sha256"]
          == manifest["files"]["index.html"]["sha256"] == sha(entry)
          and first["map_application_sha256"] == manifest["fleet_orders_application_sha256"]
          and first["driving_application_sha256"] == manifest["forklift_driving_application_sha256"],
          "Direct-map first visit belongs to a different staged release")
    check(set(first["views"]) == {"desktop", "phone", "narrow"}
          and all(view["arrival"]["root_intro_seen"] is False and view["optional_media_requests_before_action"] == []
                  for view in first["views"].values()), "The first-visit evidence did not open directly on the map")
    screens = {size + "-" + state + ".jpg" for size in first["views"]
               for state in ("home", "dispatched", "offset", "aligned")}
    screens.update(("desktop-motion.jpg", "phone-motion.jpg"))
    if mobile_form:
        for name in ("phone", "narrow"):
            screens.add(name + "-order.jpg")
            view = first["views"][name]
            touches = [event["id"] for event in view["inputs"]
                       if event["type"] == "click" and event["trusted"]
                       and event["id"] in {"singleOrder", "deliverySend"}]
            check(view["single"]["visible"] and view["single"]["hit"] and view["single"]["enabled"]
                  and view["single"]["height"] >= 44 and view["pending_orders"] == view["before_orders"] == 0
                  and view["map"]["visible_height"] >= view["map"]["height"] - 1
                  and touches == ["singleOrder", "deliverySend"] and view["tracking"] == view["order"]["vehicle"],
                  "A phone must open the form, send once and return to its assigned vehicle")
    check(set(first["screenshots"]) == screens
          and all(files.get(folder + name, {}).get("sha256") == first["screenshots"][name] for name in screens),
          "Direct-map first-visit screenshot set or contents differ from the browser receipt")


def driver_gallery_evidence(archive, files, folder, photo):
    """Join the photographed vehicle and the playable cameras to their respective sources."""
    directory = folder + "driver-gallery/"
    workstation = directory + "workstation/"
    catalogue = json.loads(archive.read(directory + "photographs.json"))
    visit = json.loads(archive.read(workstation + "browser.json"))
    manifest = json.loads(archive.read(workstation + "manifest.json"))
    app = "submission/Fleet-Orders.html"
    app_hash = files[app]["sha256"]
    capture = catalogue["native_capture"]
    browser = catalogue["browser"]
    check(catalogue["schema"] == "loadwise-driver-photographs/1" and
          capture["source"] == photo["views"]["carrier"]["source"] and
          capture["source_links"] == photo["shipping_poses"] and capture["optical_physics_steps"] == 0 and
          capture["source_photo_registration_sha256"] == files[folder + "isaac/camera.json"]["sha256"] and
          capture["scene_sha256"] == photo["scene_sha256"], "Driver photograph differs from the recorded carrier")
    for source, digest in capture["source_file_sha256_lf"].items():
        check(sha(archive.read(source).replace(b"\r\n", b"\n")) == digest, "Changed optical source " + source)
    for path_key, digest_key in (("route_report", "route_report_sha256"), ("plate_manifest", "plate_manifest_sha256")):
        check(files[browser[path_key]]["sha256"] == browser[digest_key], "Changed driving source " + path_key)
    check(browser["app"] == visit["fleet_href"] == app and browser["app_sha256"] == app_hash and
          visit["fleet_entry"] == "orders" and visit["fleet_operations_sha256"] == app_hash and
          manifest["fleet_orders_application_sha256"] == app_hash and
          files[workstation + "manifest.json"]["sha256"] == visit["staged_manifest_sha256"] and
          manifest["files"]["index.html"]["sha256"] == visit["staged_index_sha256"] and
          visit["html_sha256"] == files[JUDGE_PAGE]["sha256"], "Driver gallery belongs to a different judge site")
    if "showroom.html" in manifest["files"]:
        check(manifest["files"]["showroom.html"]["sha256"] == visit["staged_gallery_sha256"],
              "Staged showroom differs from the recorded browser gallery")
    if "entry-motion.js" in manifest["files"]:
        first_visit_evidence(archive, files, manifest)
    views = visit["views"]
    check(set(views) == {"desktop.jpg", "detail.jpg", "phone.jpg", "driver-gallery.jpg"}, "Driver screenshot set changed")
    for name, view in views.items():
        expected_size = [780, 1688] if name == "phone.jpg" else [1440, 900]
        check(view["sha256"] == files[workstation + name]["sha256"] and view["dimensions"] == expected_size,
              "Changed driver gallery screenshot " + name)
    rows = catalogue["photos"]
    if "onboard_optics_sha256" in manifest:
        optics_dir = folder + "onboard-optics/"
        registry = optics_dir + "optics.json"
        atlas = json.loads(archive.read(registry))
        check(manifest["onboard_optics_sha256"] == manifest["files"][registry]["sha256"] == files[registry]["sha256"]
              and atlas["scene_sha256"] == capture["scene_sha256"], "Onboard optics use a different published scene")
        floor_image = optics_dir + atlas["floor"]["color"]
        check(atlas["floor"]["color_sha256"] == files[floor_image]["sha256"] == manifest["files"][floor_image]["sha256"],
              "Onboard floor texture differs from the registered floor")
        for view in atlas["views"]:
            for channel in ("color", "depth"):
                name = optics_dir + view[channel]
                check(view[channel + "_sha256"] == files[name]["sha256"] == manifest["files"][name]["sha256"],
                      "Unregistered onboard camera surface " + name)
        for lens in ("front", "rear"):
            shot = rows[lens]["capture"]
            check(shot["camera_state"]["optics"]["active"] and shot["quality"]["optical_pixel_delta_fraction"] > .35,
                  "Onboard photograph is missing its runtime optics")
        onboard_drive_evidence(archive, files, directory, manifest, atlas, app)
    check(set(rows) == set(visit["driver_photos"]) == {"exterior", "front", "rear"}, "Missing driver gallery view")
    for name, row in rows.items():
        inspected = visit["driver_photos"][name]
        for field, suffix in (("full_sha256", ".jpg"), ("preview_sha256", "-preview.jpg")):
            path = directory + name + suffix
            check(inspected[field] == row[field] == files[path]["sha256"] == manifest["files"][path]["sha256"],
                  "Changed staged driver photograph " + path)
        shot = row["capture"]
        if name == "exterior":
            check(shot in (capture["images"]["operator-side"], capture["images"]["front-quarter"]) and
                  shot["sha256"] == row["full_sha256"] and inspected["href"] == directory + "exterior.jpg",
                  "Unregistered hero photograph")
        else:
            check(shot["lens"] == "onboard-" + name and shot["camera_state"]["link"] == "base" and
                  shot["pose"]["routeRun"] == browser["route_run"] and int(shot["pose"]["routeSeq"]) == browser["route_seq"] and
                  inspected["href"] == SQUARE_PAGE + "?camera=onboard-" + name + "#drive", "Wrong playable camera " + name)
    opposite = "front-quarter" if rows["exterior"]["capture"] == capture["images"]["operator-side"] else "operator-side"
    for name, view in (("reverse-angle", opposite), ("sensor-rtx", "onboard-front")):
        path = directory + name + ".jpg"
        check(catalogue["originals"][name] == capture["images"][view] and
              files[path]["sha256"] == manifest["files"][path]["sha256"] == capture["images"][view]["sha256"],
              "Changed separate recorded perspective " + name)
    # Each online practice and first-order receipt describes the release that registers it (online/release.json),
    # which this checkout's page may have moved on from; the staged manifest above binds the current application.
    # Every release registers both, and the two visits read the same served map.
    releases = published_releases(archive, folder)
    practice = {release["id"]: receipt for receipt, release in registered_receipts(releases, "check_practice_visibility.mjs")}
    first_orders = {release["id"]: receipt for receipt, release in registered_receipts(releases, "check_pallet_quick.mjs")}
    check(practice and set(practice) == set(first_orders),
          "Each published release needs its online practice and first-order receipts")
    for release in releases:
        if release["id"] not in practice:
            continue
        driving = json.loads(archive.read(practice[release["id"]]))
        orders = json.loads(archive.read(first_orders[release["id"]]))
        check(driving["page_sha256"] == orders["page_sha256"] == release["applications"][app] and
              driving["network"]["entry"]["manifest_file"] == orders["served"]["manifest_wrapper_sha256"] ==
              release["manifest_observed"]["files"][app] and driving["source"] == orders["served"]["requested_url"]
              and release_site(release, driving["source"]),
              f"The online practice and first-order receipts do not match release {release['id']}, which they "
              "observed (online/release.json)")
    paired = "submission/Twin-Mobile-Pick.html"
    if paired in files:
        base = "results/endurance-review/twin-mobile-pick/native-offset/"
        camera = json.loads(archive.read(base+"camera.json"))
        preview = base+camera["web_view"]["file"]
        check(manifest["files"][paired]["sha256"] == files[paired]["sha256"] and
              visit["landing_actions"]["pair"] == paired+"?case=offset" and
              visit["landing_actions"]["pair_preview_sha256"] == files[preview]["sha256"] ==
              manifest["files"][preview]["sha256"] == camera["web_view"]["sha256"],
              "Published moving-forklift replay or entrance photograph differs from the kit")
        opening = "submission/Paired-Pickup.mp4"
        if opening in manifest["files"]:
            record = json.loads(archive.read("results/endurance-review/twin-mobile-pick/film.json"))
            check(record["film"] == opening and record["film_sha256"] == files[opening]["sha256"] ==
                  manifest["files"][opening]["sha256"] and record["shutter_s"] == camera["time_s"],
                  "Opening film differs from its two registered trials")


def square_judge_evidence(archive, files, data, photo):
    """Join the public driving practice, static photographs and optional local QNX presenter."""
    folder = "results/endurance-review/factory-square/"
    page_sha = files[SQUARE_PAGE]["sha256"]
    def loaded(path):
        return json.loads(archive.read(path))
    landing = archive.read(JUDGE_PAGE)
    page = archive.read(SQUARE_PAGE)
    if "scripts/driver_photographs.py" in files:
        driver_gallery_evidence(archive, files, folder, photo)
    check(b'href="Factory-Square.html#drive"' in landing and b'href="Shipping-F.html"' in landing
          and b'href="Factory-Photographs.html"' in page and b'id="takeControl"' in page,
          "The public landing page, manual controls or recorded shipping link is missing")
    for path in re.findall(rb'(?:href|src|poster)="([^"#?:]+)(?:#[^"]*)?"', landing):
        member = posixpath.normpath(posixpath.join("submission", path.decode()))
        check(member in files, "Missing landing asset: " + member)
    check({"square", "scout", "court"} <= set(photo["views"]), "Missing final registered 4K judge views")

    model = loaded("sim/endurance-v2.json")
    expected = {k:model[k] for k in ("wheel_radius_m","contact_half_length_m","steer_limit_rad","steer_rate_rad_s")}
    check(data["shipping"]["pilotVehicle"] == expected, "Practice controls have different chassis dimensions or steering limits")
    if b"function applySquareCarrierFinish(" in page:
        members = data["shipping"]["carrierFinishParts"]
        check(set(members) == {"arm_l_forward", "arm_l_aft", "arm_r_forward", "arm_r_aft", "tray"},
              "The lift finish needs the four source members and their tray")
        trial = ET.fromstring(archive.read("results/endurance-v2/shipping-door/nominal/world.sdf"))
        for name, part in members.items():
            collider = trial.find(f".//model[@name='rover']/link[@name='base']/collision[@name='{name}']")
            check(collider is not None, "Missing recorded lift component: "+name)
            actual = [float(v) for v in (collider.findtext("pose")+" "+collider.findtext("geometry/box/size")).split()]
            displayed = part["center_m"]+part["rpy_rad"]+part["dimensions_m"]
            check(all(abs(a-b)<1e-9 for a,b in zip(actual,displayed,strict=True)),
                  "Optical lift geometry differs from the recorded carrier: "+name)
    physical = ET.fromstring(archive.read("results/endurance-v2/square-layout/layout.sdf"))
    collisions = {shape.get("name"):shape for shape in physical.findall(".//model[@name='site']/link/collision")}
    solids = data["shipping"]["pilotSolids"]
    check(len(solids) == len(collisions)-1 and {row[0] for row in solids} == set(collisions)-{"slab"},
          "Practice collision envelopes differ from the surveyed plant")
    for name, location, size in solids:
        pose = [float(v) for v in collisions[name].findtext("pose").split()][:3]
        box = [float(v) for v in collisions[name].findtext("geometry/box/size").split()]
        check(all(abs(a-b)<1e-7 for a,b in zip([*location,*size], [*pose,*box], strict=True)),
              "Practice collider moved or resized: "+name)
    driving = loaded(folder+"driving/practice.json")
    check(driving["page_sha256"] == page_sha and driving["arrival"]["complete"] == "true"
          and driving["boundary"]["blocked"] == "true" and float(driving["touch"]["x"]) > 39.9
          and not driving["errors"], "Manual docking, collision stop or touch evidence differs")
    if b"function createSquareDriveStick(" in page:
        stick=loaded(folder+"joystick/check.json")
        check(stick["page_sha256"]==page_sha and not stick["errors"] and stick["trusted"]["pointercancel"]>=1
              and stick["partial"]["speed"]+.45<stick["full"]["speed"] and stick["reverse"]["speed"]<0
              and stick["left"]["heading"]>0>stick["right"]["heading"] and stick["two_fingers"]["down"]>=2
              and stick["two_fingers"]["brake"] and stick["two_fingers"]["speed"]==0 and stick["resumed"]["speed"]>0,
              "Analog joystick, turning or simultaneous brake evidence differs")
        for name in ("desktop.jpg","phone.jpg"):
            check(stick["images"][name]==files[folder+"joystick/"+name]["sha256"],"Changed analog operator view: "+name)
    if b'id="dispatchFleet"' in landing:
        fleet=loaded(folder+"fleet/browser.json")
        check(fleet["schema"]=="loadwise-square-fleet-browser/1" and fleet["page_sha256"]==page_sha
              and fleet["route_run_id"]==data["dispatch"]["run_id"] and set(fleet["views"])=={"desktop","phone"}
              and fleet["wire_sha256"]==data["dispatch"]["files"]["wire.json.gz"],
              "The fleet operator view refers to another survey or permission journal")
        for name in ("desktop.jpg","desktop-plan.jpg","phone.jpg"):
            check(fleet["images"][name]==files[folder+"fleet/"+name]["sha256"],"Changed fleet operator view: "+name)
        integrated=b'id="dispatchFleet" href="Pallet-Fleet.html"' in landing
        if integrated or b'href="Fleet-Dispatch.html"' in landing:
            verify_fleet_edition(archive.read)
            verify_fleet_edition(archive.read,public=True)
            fleet_page="submission/Pallet-Fleet.html" if integrated else "submission/Fleet-Dispatch.html"
            if b'href="QNX-Coverage.html"' in archive.read(fleet_page):
                coverage="submission/QNX-Coverage.html"
                coverage_dir=coverage_receipt_folder(archive.read(coverage))
                local=loaded(folder+coverage_dir+"browser.json")
                # Each online receipt describes the index edition, page and fleet digests of the release that
                # registers it (online/release.json); a publication record cites one of its own release's
                # receipts. The local receipt covers this checkout's index.
                releases=published_releases(archive,folder)
                observed=registered_receipts(releases,"check_qnx_coverage.mjs")
                check(observed and all(posixpath.normpath(folder+"online/"+r["publication"]["qnx_coverage_evidence"])
                                       in r["observed_by"] for r in releases
                                       if r["publication"] and "qnx_coverage_evidence" in r["publication"]),
                      "A publication record cites an online coverage receipt its release does not register")
                inspections=[(local,folder+coverage_dir,files[coverage]["sha256"],files[fleet_page]["sha256"],None)]
                for public_receipt,release in observed:
                    public=json.loads(archive.read(public_receipt))
                    # The published fleet page, in check_qnx_coverage.mjs's edition order.
                    published_fleet=("submission/Pallet-Fleet.html" if public["views"]["desktop"].get("pallet_rack")
                                     else "submission/Fleet-Dispatch.html")
                    inspections.append((public,posixpath.dirname(public_receipt)+"/",release["applications"][coverage],
                                        release["applications"][published_fleet],release))
                for receipt,directory,page_digest,fleet_digest,release in inspections:
                    check(receipt["schema"]=="loadwise-qnx-coverage-browser/1"
                          and receipt["page_sha256"]==page_digest
                          and receipt["fleet_sha256"]==fleet_digest
                          and set(receipt["views"])=={"desktop","phone"} and all(
                              v["evidence_open"] and v["arrived_from_fleet"] and v["replay_loaded"]
                              and v["fits"] and v["opened_groups"]==receipt["groups"] for v in receipt["views"].values()),
                          "Coverage inspection differs from the map, index or recorded replay")
                    for screen in ("desktop.jpg","phone.jpg"):
                        check(receipt["images"][screen]==files[directory+screen]["sha256"],
                              "Coverage screen differs: "+directory+screen)
                    if release:
                        # The published edition's own records were checked against its revision when it was
                        # recorded (python -m scripts.check_public_release --history repeats that in a full clone).
                        check(receipt["application_html_sha256"]==release["applications"][coverage]
                              and release_site(release,receipt["source"])
                              and all(path in files for path in receipt["sources"])
                              and {i["id"] for i in receipt["items"]}<={i["id"] for i in local["items"]},
                              f"Published QNX responsibilities differ from release {release['id']} or are missing locally")
                        continue
                    if "submission/Shipping-Pick.html" in files:
                        recorded=loaded("results/endurance-v2/shipping-pick/report.json")
                        expected=dict(placed_run=recorded["cases"]["native"]["run_id"],
                                      held_run=recorded["cases"]["native-flat"]["run_id"],phase="CLEARANCE_HOLD",slot=recorded["slot"],
                                      page_sha256=files["submission/Shipping-Pick.html"]["sha256"])
                        check(any(i["id"]=="shipping-pick" for i in receipt["items"])
                              and all(v["shipping_pick"]==expected for v in receipt["views"].values()),
                              "QNX index did not reach the recorded carton cases")
                    if "submission/Shipping-Forklift.html" in files:
                        recorded=loaded("results/endurance-v2/shipping-mobile-pick/report.json")["cases"]
                        palleted=loaded("results/endurance-v2/shipping-pallet-pick/report.json")["cases"]
                        expected=dict(run_ids=sorted(c["run_id"] for c in (*recorded.values(),*palleted.values()) if c["mode"]=="QNX"),
                                      page_sha256=files["submission/Shipping-Forklift.html"]["sha256"])
                        check(any(i["id"]=="shipping-forklift" for i in receipt["items"])
                              and all(v["shipping_forklift"]==expected for v in receipt["views"].values()),
                              "QNX index did not open the independently recorded forklift trials")
                    if "submission/Pallet-Rack.html" in files:
                        cases=loaded("results/endurance-v2/shipping-pallet-matrix/report.json")["cases"]
                        top=cases["F-N2-L3-B5"]
                        shutter=loaded("results/endurance-review/pallet-rack/slots/F-N2-L3-B5/camera.json")["photos"]["carry"]
                        wire=json.loads(gzip.decompress(archive.read("results/endurance-v2/shipping-pallet-matrix/F-N2-L3-B5/wire.json.gz")))
                        expected=dict(slot=top["slot"],run=top["run_id"],world=top["world_sha256"],
                                      view="carry",seq=shutter["seq"],phase=shutter["phase"],command=wire[shutter["seq"]-1]["command"],
                                      records={s:[c["run_id"],c["world_sha256"]] for s,c in cases.items()},
                                      page_sha256=files["submission/Pallet-Rack.html"]["sha256"])
                        check(any(i["id"]=="shipping-pallet-matrix" for i in receipt["items"])
                              and all(v["pallet_rack"]==expected for v in receipt["views"].values()),
                              "QNX index did not open the registered high-bay transfer")
                for path,hash_lf in local["sources"].items():
                    check(sha(archive.read(path).replace(b"\r\n",b"\n"))==hash_lf,
                          "Changed QNX responsibility evidence: "+path)
    if "drivePhotography" in data["shipping"]:
        for k,camera_id in (("dispatch_camera","start"),("gate_camera","gate"),("dock_camera","dock")):
            state=driving[k]
            check(state["camera"]==camera_id and int(state["cinemaFrames"])>0
                  and state["sceneDepth"]==state["shopLighting"]==state["subjectSurface"]=="true",
                  "Calibrated camera did not render during real keyboard input: "+camera_id)
        movie=driving["gameplay"]
        check(movie["file"]=="gate-drive.mp4" and movie["mime"].startswith("video/mp4") and 2<movie["elapsed_s"]<90
              and movie["sha256"]==files[folder+"driving/gate-drive.mp4"]["sha256"]
              and driving["gate_canvas_sha256"]==files[folder+"driving/gate-view.jpg"]["sha256"],
              "Gameplay recording differs from the canvas and keyboard trial")
    for viewport in ("desktop", "phone"):
        check(driving[viewport+"_sha256"] == files[folder+"driving/"+viewport+".jpg"]["sha256"],
              "Practice screenshot differs: "+viewport)
    if "carrierFinishParts" in data["shipping"]:
        camera=loaded(folder+"aisle/camera.json")
        check(camera["after"]["page_sha256"]==page_sha and camera["before"]["page_sha256"]!=page_sha,
              "The optical comparison does not refer to the original and current factory")
        for viewport in ("desktop","phone"):
            before=camera["before"]["views"][viewport]
            after=camera["after"]["views"][viewport]
            check(before["pixels"]==after["pixels"] and before["vehicle_origin_xyz_m"]==after["vehicle_origin_xyz_m"]==[39.6,1.5,0]
                  and before["sha256"]!=after["sha256"], "Vehicle or frame differs in matched photographs")
            for version,shot in (("before",before),("after",after)):
                check(shot["sha256"]==files[folder+"aisle/"+version+"-"+viewport+".jpg"]["sha256"],
                      "Matched aisle photograph differs from browser capture")
        gallery=loaded(folder+"gallery/renditions.json")
        check(gallery["camera_sha256"]==files[folder+"isaac/camera.json"]["sha256"]
              and set(gallery["photos"])==set(photo["views"]), "Gallery and registered cameras differ")
        for key,rendition in gallery["photos"].items():
            check(rendition["source_sha256"]==photo["views"][key]["sha256"]
                  and set(rendition["variants"])=={"192","1280"}, "Missing gallery preview: "+key)
            for width,variant in rendition["variants"].items():
                name=key+"-"+width+".jpg"
                check(variant["file"]==name and variant["dimensions"]==[int(width),int(width)*9//16]
                      and variant["sha256"]==files[folder+"gallery/"+name]["sha256"], "Changed responsive gallery image: "+name)
        inspection=loaded(folder+"gallery/browser/browser.json")
        check(inspection["html_sha256"]==files[JUDGE_PAGE]["sha256"] and inspection["camera_sha256"]==gallery["camera_sha256"]
              and inspection["renditions_sha256"]==files[folder+"gallery/renditions.json"]["sha256"]
              and set(inspection["registrations"])==set(photo["views"])
              # check_judge_gallery.mjs has also captured the driver gallery section since b58dd3e.
              and set(inspection["views"])-{"driver-gallery.jpg"}=={"desktop.jpg","detail.jpg","phone.jpg"},
              "Gallery inspection refers to different assets")
        for key,view in inspection["registrations"].items():
            check(view["source_sha256"]==photo["views"][key]["sha256"] and view["original"]==photo["dimensions"]
                  and view["zoom_error_device_px"]<1 and view["fit_error_px"]<=1, "Gallery zoom lost source registration: "+key)
        for name,view in inspection["views"].items():
            check(view["sha256"]==files[folder+"gallery/browser/"+name]["sha256"], "Gallery screenshot differs: "+name)
        if b'href="Shipping-Rack-Camera.html"' in landing:
            rack_camera_evidence(archive, files, folder, inspection["rack_camera"])
        if "submission/Shipping-Pick.html" in files:
            shipping_pick_evidence(archive, files)
        if "submission/Shipping-Forklift.html" in files:
            mobile_shipping_evidence(archive, files)
        if "submission/Pallet-Rack.html" in files:
            pallet_rack_evidence(archive, files)
        if "submission/Pallet-Fleet.html" in files:
            pallet_fleet_evidence(archive,files)
        integrated=b'id="dispatchFleet" href="Pallet-Fleet.html"' in landing
        if integrated or b'href="Fleet-Dispatch.html"' in landing:
            fleet_page="submission/Pallet-Fleet.html" if integrated else "submission/Fleet-Dispatch.html"
            if integrated and inspection.get("fleet_entry")=="orders":
                # The staged entrance opens the factory order desk, as operator_ui/check_judge_gallery.mjs records.
                fleet_page="submission/Fleet-Orders.html"
            check(inspection["fleet_href"]==fleet_page
                  and inspection["fleet_operations_sha256"]==files[inspection["fleet_href"]]["sha256"],
                  "Judge entrance opened another fleet application")
        if b'id="pickTransfer"' in landing:
            pick="submission/Pallet-Rack.html" if b'id="pickTransfer" href="Pallet-Rack.html"' in landing else "submission/Shipping-Forklift.html"
            check(inspection["pick_href"]==pick and inspection["pick_page_sha256"]==files[pick]["sha256"],
                  "Judge entrance opened another pickup recording")
        if b'id="groundFreight"' in landing:
            check(inspection["ground_href"]=="submission/Ground-Freight.html" and inspection["ground_before_rail"]
                  and inspection["ground_page_sha256"]==files[inspection["ground_href"]]["sha256"],
                  "Photographic entrance opened a different ground freight study")
            optics=folder+"ground-optics/"
            if optics+"camera.json" in files:
                camera=loaded(optics+"camera.json")
                objects=[*camera["views"].values(),camera["movie"]]
                check(inspection["ground_camera_sha256"]==files[optics+"camera.json"]["sha256"]
                      and inspection["ground_media"]=={shot["file"]:shot["sha256"] for shot in objects},
                      "Judge staging served different freight-camera files")
        if "drivePhotography" in data["shipping"]:
            publication=loaded(folder+"online/publication.json")
            visit=loaded(folder+"online/practice.json")
            # The publication record describes one release of the hosted site: exactly one release in
            # online/release.json names it, on the same site as this anonymous visit. The gallery inspection
            # above covers the current staged package; the two are not joined through equal manifests.
            described=[r for r in published_releases(archive,folder) if r.get("publication_record")=="publication.json"]
            check(publication["verified_access"]=="anonymous" and publication["url"]==visit["url"]
                  and len(described)==1 and described[0]["url"]==publication["url"]
                  and re.fullmatch(r"[0-9a-f]{64}",publication["public_manifest_sha256"])
                  and visit["application_html_sha256"]==page_sha and visit["gameplay_sha256"]==driving["gameplay"]["sha256"]
                  and visit["public_authority"]=="RECORDED_QNX" and visit["arrival"]["complete"]=="true"
                  and visit["gate_camera"]["subjectSurface"]=="true" and not visit["errors"],
                  "The public driving trial or movie differs from the released offline application")
            if "fleetCargo" in data["shipping"]:
                public_dir=folder+"online/fleet/"
                public=loaded(public_dir+"browser.json")
                local=loaded(folder+"fleet/browser.json")
                check(public["source"]==publication["url"].rstrip("/")+"/submission/Factory-Square.html#fleet"
                      and public["schema"]==local["schema"] and public["page_sha256"]==page_sha
                      and public["application_html_sha256"]==page_sha and public["public_authority"]=="RECORDED_QNX"
                      and re.fullmatch(r"[0-9a-f]{64}",public["served_page_sha256"])
                      and 0<=public["edge_script_bytes"]<2600
                      and (public["served_page_sha256"]==page_sha)==(public["edge_script_bytes"]==0)
                      and public["wire_sha256"]==local["wire_sha256"] and public["route_run_id"]==local["route_run_id"]
                      and public["scheduler"]==local["scheduler"],
                      "The anonymous fleet test does not refer to the published five-unit scheduler")
                for viewport in ("desktop","phone"):
                    view=public["views"][viewport]; order=view["map_order"]
                    check(view["inputs_trusted"] and view["viewport_fits"] and view["projection_preserved"]
                          and view["reset_all"] and order["mode"]=="RECORDED_QNX" and order["run_id"]==local["route_run_id"]
                          and order["manifest"]["shelf_level"]=="raised" and len(view["session"]["vehicles"])==5,
                          "Public pointer or destination selection failed on "+viewport)
                for name in ("desktop.jpg","desktop-plan.jpg","phone.jpg"):
                    check(public["images"][name]==files[public_dir+name]["sha256"],"Changed anonymous fleet view: "+name)
    service = loaded("results/endurance-v2/square-dispatch-live/receipt.json")
    if "drivePhotography" in data["shipping"]:
        environment=service["drive_environment"]
        name=folder+"drive-plates/square-drive.hdr"
        check(environment["file"]==name and environment["http"]==200 and
              environment["sha256"]==files[name]["sha256"] and environment["bytes"]==files[name]["bytes"],
              "Loopback presenter did not return the registered HDR probe")
    status = service["status"]
    ui = loaded(folder+"browser/live.json")
    original = loaded("results/endurance-v2/square-dispatch/native.json")
    lost={"authority":"RECORDED_QNX","submit_disabled":True,"displayed_live_reply":False}
    if "fleetCargo" in data["shipping"]:
        square_fleet_orders(loaded, files, data, folder, page_sha)
        square_fleet_permissions(ui, original, data["dispatch"]["cases"])
        lost["fleet_request"]="QNX_DISCONNECTED"
    check(ui["page_sha256"] == page_sha and ui["site_sha256"] == status["site_sha256"] == original["site_sha256"]
          and status["guest_elf_sha256"] == original["guest_elf_sha256"]
          and status["guest_identity"] == original["guest_identity"] and service["disconnect"]["http"] == 503
          and ui["connection_loss"] == lost,
          "The operator presenter did not verify the registered QNX binary, survey or disconnected mode")
    for key, decision in (("admitted","ADMIT"),("held","HOLD")):
        evidence = ui[key]
        reply = evidence["reply"]
        packet = reply["reply"].split()
        check(evidence["authority"] == reply["mode"] == "LIVE_QNX"
              and reply["guest_identity"] == status["guest_identity"] and reply["site_sha256"] == status["site_sha256"]
              and reply["guest_elf_sha256"] == status["guest_elf_sha256"] and reply["decision"]==decision
              and packet[:6] == ["LWSQ1","C",reply["run_id"],str(reply["seq"]),decision,reply["reason"]]
              and packet[9:-1] == reply["waypoints"], "Guest reply differs from visible operator decision: "+key)


def square_fleet_orders(loaded, files, data, folder, page_sha):
    """Match the exported work orders and receiving surfaces to their physical cargo trials."""
    cargo=data["shipping"]["fleetCargo"]
    check(cargo["schema"]=="loadwise-fleet-cargo/1" and set(cargo["surfaces"])=={"low","raised","conveyor"},
          "Fleet does not contain the three registered receiving surfaces")
    for surface in cargo["surfaces"].values():
        registered=loaded(surface["record"])
        check(surface["sha256"]==files[surface["record"]]["sha256"] and surface["run_id"]==registered["run_id"]
              and surface["height_m"]==registered["shelf_top_m"] and registered["transfer_completed"],
              "Assigned receiving surface differs from measured transfer")
    check({row["id"]:row["mass_kg"] for row in cargo["loads"]}==
          {"parts-case":30,"loaded-pallet":33,"service-part":1,"travel":None},"Incorrect registered handling mass")
    for load in cargo["loads"]:
        registration=load["source"]
        if registration:
            check(registration["sha256"]==files[registration["record"]]["sha256"]
                  and registration["run_id"]==loaded(registration["record"])["run_id"],
                  "Load does not refer to its registered trial: "+load["id"])
    orders=loaded(folder+"fleet-orders/browser.json")
    check(orders["page_sha256"]==page_sha and not orders["errors"] and
          orders["download"]["orders"]==orders["history"] and orders["download"]["completion_event"]=="station_arrival"
          and orders["refused"]=={"heavy":False,"duplicate":False,"fork_shelf":False},
          "Cargo assignment or exported fleet work order differs")
    routes={row["seq"]:row for row in data["dispatch"]["cases"]}
    for order in orders["history"]:
        manifest=order["manifest"]; route=routes[order["seq"]]
        source=cargo["surfaces"]["raised"] if manifest["shelf_level"]=="raised" else next(
            load["source"] for load in cargo["loads"] if load["id"]==manifest["cargo_id"])
        check(manifest["source_sha256"]==source["sha256"] and manifest["source_run_id"]==source["run_id"]
              and route["decision"]==order["decision"]=="ADMIT" and route["destination"]==manifest["station_id"],
              "Fleet work order differs from its physical load or QNX route")
    for name in ("desktop","phone-map","phone","orders"):
        check(orders["images"][name]==files[folder+"fleet-orders/"+name+".jpg"]["sha256"],
              "Changed fleet work order view: "+name)


def square_fleet_permissions(ui, original, cases):
    """Join the two groups of live guest decisions to the corresponding operator records."""
    names=["carrier-dispatch-shipping-open","forklift-packing-storage-open","scout-service-packing-open",
           "carrier-packing-conveyor-open","scout-storage-shipping-open"]
    planned={c["case"]:c for c in cases}
    replies=ui["fleet"]
    check([r["case"] for r in replies]==names and len({r["seq"] for r in replies})==5 and
          sum(r["decision"]=="ADMIT" for r in replies)==4,"Fresh five-unit queue or native admission count differs")
    session=ui["admitted"]["reply"]["run_id"]
    for r in replies:
        c=planned[r["case"]];command=r["reply"].split();observation=r["request"].split()
        check(r["run_id"]==session and r["guest_elf_sha256"]==original["guest_elf_sha256"]
              and observation[:4]==["LWSQ1",session,original["site_sha256"],str(r["seq"])]
              and command[:6]==["LWSQ1","C",session,str(r["seq"]),c["decision"],c["reason"]]
              and command[9:-1]==r["waypoints"]==c["waypoints"]
              and r["xy_m"]==c["xy_m"] and r["edge_ids"]==c["edge_ids"],
              "Fleet admission or actual native wire differs: "+r["case"])
    dock=ui["automatic_arrival"]
    check(dock["mission"]=="docked" and dock["routeAuthority"]=="LIVE_QNX" and dock["routeRun"]==session
          and int(dock["routeSeq"])>max(r["seq"] for r in replies) and abs(float(dock["x"])-46.3)<.09,
          "Live admitted carrier did not reach the shipping bay")
    shift=ui["shift"]
    check(len(shift)==len({vehicle["seq"] for vehicle in shift})==len({vehicle["id"] for vehicle in shift})==5
          and all(vehicle["authority"]=="LIVE_QNX" and vehicle["run_id"]==session and
                  vehicle["decision"]=="ADMIT" and len(vehicle["waypoints"])>=2 for vehicle in shift),
          "Five connected fleet units did not receive five distinct live route admissions")


def square_drive_photography(archive, files, data, photo, folder):
    """Join the captured survey to the current page, native images and five offline texture loaders."""
    base=folder+"drive-plates/"
    plates=json.loads(archive.read(base+"plates.json"))
    join=json.loads(archive.read(base+"integration.json"))
    check(plates==data["shipping"]["drivePhotography"] and plates["schema"]=="loadwise-square-drive-plates/1"
          and set(plates["views"])=={"start","gate","dock"},"Driving cameras differ from the exported map")
    check(join["schema"]=="loadwise-square-optical-registration/1"
          and join["original_camera_sha256"]==files[folder+"isaac/camera.json"]["sha256"]
          and join["calibrated_plates_sha256"]==files[base+"plates.json"]["sha256"]
          and join["source_page_at_capture"]==plates["source_page_at_capture"]==photo["source_page_sha256"]
          and join["displayed_page_sha256"]==files[SQUARE_PAGE]["sha256"]
          and join["geometry_sha256"]==plates["removal"]["geometry_sha256"]==plates["geometry_sha256"]
          and join["matching_metadata"]==["equipment","portal_rays","registration","site_sha256","inventory_sha256","shipping_poses"],
          "Registered driving stage or original photographic geometry differs")
    channels={}
    for name,view in plates["views"].items():
        paths={"color":base+name+".jpg","depth":base+name+"-depth.png"}
        check(view["file"]==name+".jpg" and view["depth_file"]==name+"-depth.png"
              and [view["width"],view["height"]]==[1920,1080] and view["sha256"]==files[paths["color"]]["sha256"]
              and view["depth_sha256"]==files[paths["depth"]]["sha256"],"Changed color or depth: "+name)
        channels[name]=paths
    reference=plates["reference_car"]
    hdr=base+"square-drive.hdr"
    check(plates["environment"]["sha256"]==files[hdr]["sha256"] and reference["restored_instances"]==201
          and reference["mask_pixel_count"]==254249,"Drive lighting or photographed carrier mask differs")
    channels["environment"]={"hdr":hdr}
    channels["subject"]={"color":folder+"isaac/carrier.jpg","depth":base+"gate-with-car-depth.png","mask":base+"gate-car-mask.png"}
    check(reference["native_rgb_sha256"]==files[channels["subject"]["color"]]["sha256"]==photo["views"]["carrier"]["sha256"]
          and reference["depth_sha256"]==files[channels["subject"]["depth"]]["sha256"]
          and reference["mask_sha256"]==files[channels["subject"]["mask"]]["sha256"],"Vehicle surface projection source differs")
    proof=json.loads(archive.read(folder+"driving-photometry/check.json"))
    inputs=proof["inputs"]
    check(proof["source"]==plates["original_native_carrier"] and inputs["page_sha256"]==files[SQUARE_PAGE]["sha256"]
          and inputs["camera_sha256"]==files[base+"plates.json"]["sha256"] and inputs["photograph_sha256"]==reference["native_rgb_sha256"]
          and inputs["depth_sha256"]==reference["depth_sha256"] and inputs["mask_sha256"]==reference["mask_sha256"]
          and proof["calibration"]["registered_mae_8bit"]<proof["calibration"]["ordinary_pbr_mae_8bit"]
          and proof["calibration"]["links"]==9 and proof["steering"]["registered"] and not proof["errors"],
          "Interactive vehicle surface did not match its photographic source")
    for name in ("registered.jpg","steered.jpg","phone.jpg"):
        check(proof["images"][name]==files[folder+"driving-photometry/"+name]["sha256"],"Changed steering or contact photograph")
    for name,record in (("capture_square_factory.py",photo),("capture_square_drive_plates.py",plates)):
        original=gzip.decompress(archive.read(base+"sources/"+name+".gz"))
        check(hashlib.sha256(original).hexdigest()==record["source_sha256_lf"]["isaac_bridge/"+name],
              "Archived optical capture source differs: "+name)
    for key,encoded in channels.items():
        raw=archive.read(base+key+"-assets.js").decode("ascii")
        head='window.squareDrivePlates ||= {};\nwindow.squareDrivePlates['+json.dumps(key)+']='
        check(raw.startswith(head) and raw.endswith(";\n"),"Malformed offline image loader")
        actual=json.loads(raw[len(head):-2])
        check(set(actual)==set(encoded),"Unexpected offline image channels")
        for channel,source in encoded.items():
            mime={"jpg":"image/jpeg","png":"image/png","hdr":"application/octet-stream"}[source.split(".")[-1]]
            header,member=actual[channel].split(",",1)
            check(header=="data:"+mime+";base64" and base64.b64decode(member,validate=True)==archive.read(source),
                  "Offline and HTTP driving textures differ: "+source)


def square_rail_evidence(archive, files, rail, optics):
    page_hash=files[SQUARE_PAGE]["sha256"]
    inputs={}
    for name,model,display in (("rail-transfer","square_rail",rail),("rail-curve","square_rail_curve",rail["curve"])):
        d="results/endurance-v2/"+name+"/"
        report=json.loads(archive.read(d+"report.json"))
        native=json.loads(archive.read(d+"native.json"))
        audit=json.loads(archive.read(d+"audit.json"))
        inputs[name]=dict(run_id=report["run_id"],report_sha256=files[d+"report.json"]["sha256"],
                          site_sha256=files[d+"site.json"]["sha256"],wire_sha256=files[d+"wire.jsonl.gz"]["sha256"])
        source=inputs[name]
        check(display["source_sha256"]==source["report_sha256"]==native["files"]["report.json"]
              and display["spec"]==json.loads(archive.read(d+"site.json"))
              and source["site_sha256"]==files["sim/"+model+".json"]["sha256"]==display["site_sha256"]==report["site_sha256"]==native["site_sha256"]
              and source["run_id"]==native["run_id"]==display["run_id"]==audit["run_id"]
              and native["mode"]=="QNX" and native["status"]=="complete" and native["guest_identity"]["release"]=="8.0.0"
              and native["files"]["wire.jsonl.gz"]==source["wire_sha256"] and native["samples"]==audit["native_decisions"]
              and set(display["cases"])==set(report["cases"]), "Freight rail native registration mismatch: "+name)
        for case,rows in display["cases"].items():
            recorded=report["cases"][case]
            check(all(rows[k]==recorded[k] for k in ("origin","destination","arrived")) and
                  rows["frames"]==[[f[k] for k in display["fields"]] for f in recorded["frames"]],
                  "Freight rail recorded frames differ: "+case)
        for path,digest in native["source_sha256_lf"].items():
            verify_recorded_producer(archive,path,digest)
    for location in ("rail/","online/rail/"):
        reg=json.loads(archive.read(optics+location+"browser.json"))
        check(reg["page_sha256"]==page_hash and reg["schema"]=="loadwise-court-rail-browser/1"
              and all(all(reg["studies"][name][k]==v for k,v in source.items()) for name,source in inputs.items())
              and {"desktop.jpg","overview.jpg","plan.jpg","phone.jpg"}<=reg["images"].keys()
              and {"desktop","phone"}<=reg["views"].keys(), "Rail workcell camera inputs changed: "+location)
        for filename,digest in reg["images"].items():
            check(files[optics+location+filename]["sha256"]==digest,"Rail workcell screenshot differs: "+filename)
    folder=optics+"rail-film/"
    camera=json.loads(archive.read(folder+"camera.json"))
    source=inputs["rail-curve"]
    frames=report["cases"]["corner_north"]["frames"]
    original=[f for f in frames if f["tick"]%2==0 and 14.8<=f["time_s"]<=36.8]
    check(camera["page_sha256"]==page_hash and camera["run_id"]==source["run_id"] and camera["report_sha256"]==source["report_sha256"]
          and camera["site_sha256"]==source["site_sha256"] and camera["fps"]==25 and camera["decoder"]=="h264"
          and camera["frame_count"]==len(original)==len(camera["samples"])==551 and camera["seconds"]==len(original)/25
          and all(all(a[k]==b[k] for k in ("tick","seq","time_s","x_m","y_m","yaw_rad","s_m","reason"))
                  for a,b in zip(original,camera["samples"],strict=True)), "Rail film detached from native court maneuver")
    for key,name in (("movie","freight.mp4"),("poster","shuttle.jpg")):
        check(camera[key]["file"]==name and camera[key]["bytes"]==files[folder+name]["bytes"]
              and camera[key]["sha256"]==files[folder+name]["sha256"],"Rail film or poster differs: "+name)


def ground_freight_evidence(archive,files):
    page="submission/Ground-Freight.html"
    root="results/endurance-v2/ground-freight/"
    body=archive.read(page)
    ground_camera,ground_guide,media=registered_ground_media(body,archive.read)
    member=re.search(rb'<script id="record" type="application/octet-stream">([A-Za-z0-9+/=]+)</script>',body)
    check(member is not None,"Ground freight application has no commissioning data")
    data=json.loads(gzip.decompress(base64.b64decode(member[1],validate=True)))
    report=json.loads(archive.read(root+"report.json"))
    native=json.loads(archive.read(root+"native.json"))
    audit=json.loads(archive.read(root+"audit.json"))
    hashes={k:files[root+n]["sha256"] for k,n in (("site","site.json"),("report","report.json"),("wire","wire.jsonl.gz"))}
    check(data["hashes"]==hashes and hashes["site"]==files["sim/ground_freight.json"]["sha256"]==report["site_sha256"]
          and data["site"]==json.loads(archive.read(root+"site.json")) and data["run_id"]==native["run_id"]==audit["run_id"]==report["run_id"]
          and data["period"]==report["sample_period_s"] and native["status"]=="complete" and native["mode"]=="QNX"
          and native["samples"]==audit["native_decisions"] and set(data["cases"])==set(report["cases"])==set(audit["cases"]),
          "Ground freight native run, site or timings differ")
    for name,case in report["cases"].items():
        shown=data["cases"][name]
        check(shown["frames"]==case["frames"] and shown["arrived"]==case["arrived"],"Incorrect ground freight trip: "+name)
    floor=json.loads(archive.read("sim/factory_square.json"))
    nodes={n["id"]:n["xy_m"] for n in floor["nodes"]}
    expected=[{"width_m":e["width_m"],"ends":[nodes[e["a"]],nodes[e["b"]]]} for e in floor["edges"]
              if e["id"] in ("outbound_west","outbound_approach","ef_gate","shipping_east")]
    check(data["roads"]==expected and data["shippingF"]==json.loads(archive.read("sim/shipping_f.json")),
          "Street widths or Shipping F register changed")
    binding=dict(run_id=report["run_id"],site_sha256=hashes["site"],report_sha256=hashes["report"],
                 wire_sha256=hashes["wire"],survey_sha256=files[root+"survey.json"]["sha256"])
    for directory in ("ground-freight/","online/ground-freight/"):
        folder="results/endurance-review/factory-square/"+directory
        receipt=json.loads(archive.read(folder+"browser.json"))
        check(receipt["schema"]=="loadwise-ground-freight-browser/1" and receipt["native"]==binding and
              receipt["page_sha256"]==files[page]["sha256"] and set(receipt["views"])=={"desktop","phone"}
              and {"plan.jpg","vehicle.jpg","phone.jpg"}<=receipt["images"].keys(),"Wrong ground freight WebGL capture")
        if directory.startswith("online/"):
            check(receipt["source"].startswith("https://") and receipt["application_html_sha256"]==files[page]["sha256"],
                  "Public ground freight page differs")
        for name,digest in receipt["images"].items():
            check(files[folder+name]["sha256"]==digest,"Ground freight screenshot mismatch: "+name)
    if ground_camera:
        studio="results/endurance-review/factory-square/ground-optics/"
        if ground_guide:
            check(ground_guide==files[studio+"guide/frames.json"]["sha256"],"Wrong guided photo registry")
        movie=json.loads(archive.read(studio+"camera.json"))["movie"]
        seconds=video_duration(media[studio+movie["file"]])
        check(abs(seconds-len(movie["frames"])/movie["fps"])<.05,"Ground freight movie duration differs")
        pairs="results/endurance-review/factory-square/ground-freight/comparison/"
        comparison=json.loads(archive.read(pairs+"comparison.json"))
        before,after=(comparison["views"][k] for k in ("before","after"))
        geometry=archive.read("operator_ui/static/ground_freight_mesh.js").replace(b"\r\n",b"\n").strip()
        check(comparison["source"]==binding and comparison["case"]=="clear" and comparison["mesh_sha256_lf"]==sha(geometry)
              and before["camera"]==after["camera"] and before["frame"]==after["frame"]==report["cases"]["clear"]["frames"][155]
              and before["page_sha256"]=="cf1bb098fe2911633458731d3636ba67cb57d3c7ef14e70d9cea99cc0abfa4e1"
              and after["page_sha256"]==files[page]["sha256"] and before["image_sha256"]==files[pairs+"before.jpg"]["sha256"]
              and after["image_sha256"]==files[pairs+"after.jpg"]["sha256"],"Ground freight comparison lost its camera or pose")
        for location in ("ground-camera/","online/ground-camera/"):
            folder="results/endurance-review/factory-square/"+location
            record=json.loads(archive.read(folder+"browser.json"))
            expected_images={"desktop.jpg","phone.jpg","braking.jpg"} if ground_guide else {"desktop.jpg","phone.jpg"}
            check(record["schema"]=="loadwise-ground-camera-browser/1" and record["page_sha256"]==files[page]["sha256"]
                  and record["camera_sha256"]==ground_camera and record["run_id"]==report["run_id"]
                  and set(record["views"])=={"desktop","phone"} and set(record["images"])==expected_images,
                  "Ground camera browser evidence differs from the native recording")
            if location.startswith("online/"):
                check(record["source"].startswith("https://") and record["application_html_sha256"]==files[page]["sha256"],
                      "Public ground camera does not match the release")
            for name,checksum in record["images"].items():
                check(files[folder+name]["sha256"]==checksum,"Ground camera screenshot differs: "+name)


def freight_loading_evidence(archive,files):
    page="submission/Freight-Loading.html"
    raw=archive.read(page)
    m=re.search(rb'<script id="record" type="application/octet-stream">([A-Za-z0-9+/=]+)</script>',raw)
    check(m is not None,"Missing freight loading source payload")
    data=json.loads(gzip.decompress(base64.b64decode(m[1],validate=True)))
    root="results/endurance-v2/freight-berth/"
    audit=json.loads(archive.read(root+"native-audit.json"))
    check(set(data["trials"])==set(audit["cases"])=={"native","native-offset"} and audit["status"]=="PASS"
          and data["rail"]==json.loads(archive.read("sim/square_rail.json")),"Incorrect freight loading fixture")
    studies={}
    for key,shown in data["trials"].items():
        folder=root+key+"/"
        source=json.loads(archive.read(folder+"trial.json"))
        guest=json.loads(archive.read(folder+"native.json"))
        poses=json.loads(gzip.decompress(archive.read(folder+"poses.json.gz")))
        archived=audit["cases"][key]
        check(shown["run_id"]==source["run_id"]==poses["run_id"]==guest["run_id"]==archived["run_id"] and
              shown["mass_kg"]==source["gross_pallet_mass_kg"]==120 and shown["target"]==source["landing_xyz_m"] and
              shown["samples"]==guest["samples"]==archived["samples"] and
              shown["elf_sha256"]==archived["guest_elf_sha256"]==guest["guest_elf_sha256"] and guest["status"]=="complete",
              "Wrong railcar loading or QNX identity: "+key)
        for member,checksum in shown["hashes"].items():
            check(files[folder+member]["sha256"]==source["files"][member]==checksum,"Loading source differs: "+member)
        studies[key]=dict(run_id=shown["run_id"],elf_sha256=shown["elf_sha256"],
                          poses_sha256=shown["hashes"]["poses.json.gz"],wire_sha256=shown["hashes"]["wire.jsonl.gz"],
                          trace_sha256=shown["hashes"]["trace.csv"],native_sha256=shown["hashes"]["native.json"],
                          world_sha256=shown["hashes"]["world.sdf"])
        original=poses["frames"]
        check(len(original)==len(shown["frames"]) and
              all(all(frame[k]==v for k,v in raw_frame.items()) for frame,raw_frame in zip(shown["frames"],original,strict=True)),
              "Embedded receiving station poses differ: "+key)
        final=shown["frames"][-1]
        check((final["action"]=="COMPLETE" and final["support"]==[0,7]) if key=="native" else
              all(f["action"]=="HOLD" and f["reason"]=="UNDOCKED" for f in shown["frames"]),
              "Unregistered pallet support or receiver refusal: "+key)
    for relative in ("loading/","online/loading/"):
        directory="results/endurance-review/factory-square/"+relative
        receipt=json.loads(archive.read(directory+"browser.json"))
        check(receipt["schema"]=="loadwise-freight-loading-browser/1" and receipt["page_sha256"]==files[page]["sha256"]
              and receipt["studies"]==studies and set(receipt["views"])=={"desktop","phone"}
              and set(receipt["images"])=={"ground.jpg","transfer.jpg","phone.jpg"}, "Freight loader browser inputs differ")
        if relative.startswith("online/"):
            check(receipt["application_html_sha256"]==files[page]["sha256"] and receipt["source"].startswith("https://"),
                  "Freight loader evidence is detached from the public application")
        for name,digest in receipt["images"].items():
            check(files[directory+name]["sha256"]==digest,"Freight loading camera differs: "+relative+name)


def square_factory_evidence(archive, files):
    if SQUARE_PAGE not in files:
        return
    match = re.search(rb'<script id="records" type="text/plain">([A-Za-z0-9+/=]+)</script>', archive.read(SQUARE_PAGE))
    check(match is not None, "Square factory map data missing")
    data = json.loads(gzip.decompress(base64.b64decode(match[1],validate=True)))
    physical = "results/endurance-v2/square-layout/"
    native = "results/endurance-v2/square-dispatch/"
    optics = "results/endurance-review/factory-square/"
    report = json.loads(archive.read(native+"report.json"))
    layout = json.loads(archive.read(physical+"survey.json"))
    dispatch = data["dispatch"]
    if "rail" in data:
        square_rail_evidence(archive,files,data["rail"],optics)
        if b"Freight-Loading.html" in archive.read(SQUARE_PAGE):
            freight_loading_evidence(archive,files)
        if "submission/Ground-Freight.html" in files:
            ground_freight_evidence(archive,files)
    check(data["site"] == json.loads(archive.read("sim/factory_square.json"))
          and data["shipping"]["squareFleet"]["inventory"] == json.loads(archive.read("sim/square_equipment.json"))
          and layout["site_sha256"] == report["site_sha256"] == files["sim/factory_square.json"]["sha256"]
          and layout["world_sha256"] == files[physical+"layout.sdf"]["sha256"], "Square map geometry registration differs")
    check(dispatch["cases"] == report["cases"] and dispatch["run_id"] == report["run_id"]
          and base64.b64decode(dispatch["raw_wire_b64"],validate=True) == archive.read(native+"wire.json.gz")
          and len(dispatch["cases"]) == sum(report["counts"].values()), "Square map native decisions differ")
    for name, expected in dispatch["files"].items():
        check(files[native+name]["sha256"] == expected, "Changed square map source: "+name)
    for gauge in ("narrow","wide"):
        folder = physical+gauge+"/"
        trial = json.loads(archive.read(folder+"trial.json"))
        check(trial["site_sha256"] == layout["site_sha256"] and trial["case"] == gauge
              and trial["trace_sha256"] == files[folder+"trace.csv"]["sha256"]
              and trial["contact_sha256"] == files[folder+"contact-packets.json.gz"]["sha256"], "Changed Scout door gauge")
    browser = json.loads(archive.read(optics+"browser/browser.json"))
    photo = json.loads(archive.read(optics+"isaac/camera.json"))
    if "drivePhotography" in data["shipping"]:
        square_drive_photography(archive,files,data,photo,optics)
    else:
        check(photo["source_page_sha256"]==files[SQUARE_PAGE]["sha256"],"Photographed page differs")
    check(browser["html_sha256"] == files[SQUARE_PAGE]["sha256"]
          and browser["run_id"] == report["run_id"] and browser["site_sha256"] == report["site_sha256"]
          and browser["inventory_sha256"] == layout["inventory_sha256"] and browser["wire_sha256"] == report["wire_sha256"],
          "Square map images reference different planning or geometry evidence")
    for member, view in browser["views"].items():
        check(view["sha256"] == files[optics+"browser/"+member]["sha256"], "Changed square map screenshot: "+member)
    for view in photo["views"].values():
        check(view["sha256"] == files[optics+"isaac/"+view["file"]]["sha256"], "Changed square factory photograph")
    if JUDGE_PAGE in files or "pilotVehicle" in data["shipping"]:
        square_judge_evidence(archive, files, data, photo)


def shipping_door_evidence(archive, files):
    page_name = SHIPPING_PAGE
    if page_name not in files:
        return
    page = archive.read(page_name)
    match = re.search(rb'<script id="records" type="text/plain">([A-Za-z0-9+/=]+)</script>', page)
    check(match is not None, "Shipping map lacks its native recordings")
    data = json.loads(gzip.decompress(base64.b64decode(match[1],validate=True)))
    root = "results/endurance-v2/shipping-door/"
    motion = json.loads(archive.read(root+"clearance.json"))
    native = json.loads(archive.read(root+"native-audit.json"))
    site = json.loads(archive.read("sim/shipping_f.json"))
    check(data["site"]==site and motion["survey_sha256"]==files["sim/shipping_f.json"]["sha256"]
          and motion["criteria_sha256"]==files["gazebo_bridge/shipping_door_criteria.json"]["sha256"],
          "Different shipping survey or passage criteria")
    cases = {run["kind"]:run for run in data["runs"]}
    check(set(cases)==set(native["runs"])=={"nominal","jammed","obstruction"} and len(data["runs"])==3,
          "Incomplete or duplicated door trials")
    for name,run in cases.items():
        folder=root+name+"/"
        geo,reply=motion["runs"][name],native["runs"][name]
        poses=json.loads(gzip.decompress(archive.read(folder+"poses.json.gz")))
        check(run["poses"]==poses and poses["run_id"]==geo["run_id"]==reply["run_id"] and run["mode"]=="QNX"
              and len(run["samples"])==reply["command_count"]==len(poses["frames"])
              and reply["wire_sha256"]==files[folder+"wire.json.gz"]["sha256"]
              and run["verified_elf"]==reply["guest_binary_sha256"], "Detached shipping replay: "+name)
        for member, digest in run["files"].items():
            check(files[folder+member]["sha256"]==digest, "Changed shipping evidence: "+name+"/"+member)
    optics = "results/endurance-review/shipping-door/"
    browser = json.loads(archive.read(optics+"browser/browser.json"))
    photo = json.loads(archive.read(optics+"isaac/camera.json"))
    check(browser["html_sha256"] == photo["source_page_at_capture"] == sha(page)
          and browser["survey_sha256"] == files["sim/shipping_f.json"]["sha256"]
          and set(browser["trials"]) == set(cases), "Shipping images reference a different factory map")
    check(photo["run_id"] == native["runs"]["nominal"]["run_id"]
          and photo["mode"] == "RECORDED REPLAY" and photo["optical_physics_steps"] == 0
          and photo["physical"]["source_sha256"]["poses.json.gz"] == files[root+"nominal/poses.json.gz"]["sha256"],
          "Shipping camera is detached from the recorded crossing")
    for member, view in browser["views"].items():
        check(view["sha256"] == files[optics+"browser/"+member]["sha256"], "Changed shipping map view: "+member)
    for view in photo["views"].values():
        check(view["sha256"] == files[optics+"isaac/"+view["file"]]["sha256"], "Changed shipping photograph: "+view["file"])
    tour = json.loads(archive.read(optics+"tour/receipt.json"))
    check(tour["page"] == {"file":page_name, "sha256":sha(page)} and set(tour["sources"]) == set(cases)
          and all(source["run_id"] == native["runs"][case]["run_id"] for case,source in tour["sources"].items())
          and tour["decoded_frames"] == len(tour["samples"]) == tour["frames"]
          and abs(video_duration(archive.read(optics+"tour/dispatch.mp4")) - tour["duration_s"]) < .001,
          "Shipping film is detached from the recorded desk")
    for member, digest in tour["files"].items():
        check(digest == files[optics+"tour/"+member]["sha256"], "Changed shipping tour asset: "+member)


def mobile_battery_evidence(archive, files):
    page_path = "submission/Mobile-Battery.html"
    if page_path not in files:
        return
    root = "results/endurance-v2/mobile-battery/"
    optics = "results/endurance-review/mobile-battery/"
    page = archive.read(page_path)
    start = b'<script type="text/plain" id="dataset">'
    check(page.count(start) == 1, "Missing mobile battery recording in the offline page")
    packed = page.split(start,1)[1].split(b"</script>",1)[0]
    embedded = json.loads(gzip.decompress(base64.b64decode(packed, validate=True)))
    proof = json.loads(archive.read(optics+"browser.json"))
    mechanics = json.loads(archive.read(root+"report.json"))
    native = json.loads(archive.read(root+"native-audit.json"))
    check(proof["html_sha256"] == sha(page) and proof["audit_sha256"] == files[root+"native-audit.json"]["sha256"]
          and set(proof["trials"]) == {"native","native-wrong-id"} and len(embedded["runs"]) == 2,
          "Different mobile battery recording or browser receipt")
    views = {}
    for name, recorded in zip(("native","native-wrong-id"), embedded["runs"], strict=True):
        folder = root+name+"/"
        trial = json.loads(archive.read(folder+"trial.json"))
        poses = json.loads(gzip.decompress(archive.read(folder+"poses.json.gz")))
        check(poses == recorded["poses"] and trial["run_id"] == poses["run_id"] ==
              native["runs"][name]["run_id"] == mechanics["cases"][name]["run_id"] and recorded["mode"] == "QNX"
              and recorded["audit_sha256"] == proof["audit_sha256"], "Wrong trajectory or native authority in battery page")
        check(set(recorded["native"]) == {"station","drive"} and
              native["runs"][name]["trial_sha256"] == files[folder+"trial.json"]["sha256"] and
              native["runs"][name]["mobile_native_sha256"] == files[folder+"mobile-native.json"]["sha256"] and
              mechanics["cases"][name]["poses_sha256"] == files[folder+"poses.json.gz"]["sha256"],
              "Mobile battery physics and command audits refer to different trials")
        for file,digest in recorded["files"].items():
            check(files[folder+file]["sha256"] == digest, "Wrong registered battery file: "+folder+file)
        frames = {f["tick"]:f for f in poses["frames"]}
        views[poses["run_id"]] = (frames, files[folder+"poses.json.gz"]["sha256"])
    check({"desktop.jpg","phone.jpg","workcell-4k.jpg","pack-detail-4k.jpg"} <= set(proof["views"]),
          "Missing battery workcell contact or phone view")
    for file, view in proof["views"].items():
        frames,digest = views[view["run_id"]]
        check(view["sha256"] == files[optics+file]["sha256"] and view["poses_sha256"] == digest and
              frames[view["tick"]]["time_s"] == view["time_s"], "The battery camera uses different source data: "+file)
    receipt = optics+"isaac/camera.json"
    jpeg = optics+"isaac/insert.jpg"
    check((receipt in files) == (jpeg in files), "Incomplete optional Isaac battery photograph")
    if receipt in files:
        from isaac_bridge.check_industrial import jpeg_size
        photo = json.loads(archive.read(receipt))
        trial_path = root+"native/"
        recorded = embedded["runs"][0]["poses"]
        frame = {f["tick"]:f for f in recorded["frames"]}[photo["tick"]]
        mounts = {model+"/"+link:p for model,links in recorded["link_order"].items()
                  for link,p in zip(links, frame["poses"][model], strict=True)}
        data = archive.read(jpeg)
        check(photo["schema"] == "loadwise-mobile-battery-isaac/1" and photo["file"] == "insert.jpg"
              and photo["sha256"] == files[jpeg]["sha256"] == sha(data)
              and tuple(photo["dimensions"]) == jpeg_size(data) == (3840,2160)
              and photo["settings"]["rendermode"] == "PathTracing" and photo["settings"]["pathtracing/totalSpp"] == photo["spp"] == 256,
              "Different Isaac render or output dimensions")
        check(photo["source_page"] == sha(page) and photo["run_id"] == recorded["run_id"] and
              photo["time_s"] == frame["time_s"] and photo["link_pose"] == mounts and len(mounts) == 14 and
              0 <= photo["max_matrix_error"] < 1e-9, "Incorrect mobile battery pose or offline scene source")
        for key,file in (("poses_sha256","poses.json.gz"),("world_sha256","world.sdf"),("native_sha256","mobile-native.json")):
            check(photo[key] == files[trial_path+file]["sha256"], "Isaac photograph uses a different battery trial")
        import csv
        row = next(r for r in csv.DictReader(io.StringIO(archive.read(trial_path+"trace.csv").decode("utf8")))
                   if int(r["tick"]) == frame["tick"])
        check(photo["control"] == {k:row[k] for k in ("action","reason","old_surface","new_surface","id_ok","approved_mps")}
              and row["action"] == "INSERT", "Battery photograph and observed insertion differ")
        check({"isaac_bridge/capture_mobile_battery.py","isaac_bridge/export_mobile_stage.mjs"} <= photo["code_sha256_lf"].keys()
              and "assets/factory-optics/machine_shop_01_1k.hdr" in photo["texture_sha256"],
              "Missing camera, optical model or environment provenance")
        for file, digest in photo["code_sha256_lf"].items():
            verify_recorded_producer(archive, file, digest)
        for file, digest in photo["texture_sha256"].items():
            check(files[file]["sha256"] == digest, "Changed battery studio material: "+file)


def factory_camera_evidence(archive,files):
    studio_dir="results/factory-studio/"
    studio=json.loads(archive.read(studio_dir+"studio.json"))
    page=archive.read(FACTORY_PAGE)
    def embedded(identifier):
        return embedded_bytes(page,identifier)
    catalog=json.loads(gzip.decompress(embedded("recordData")))["factory_studio"]
    check(studio["schema"]=="loadwise-factory-studio/1" and
          files[studio_dir+"studio.json"]["sha256"]==catalog["receipt_sha256"] and
          files[studio_dir+"layout.json.gz"]["sha256"]==studio["source"]["packed_layout_sha256"] and
          set(catalog["views"])==set(studio["views"])=={"hall","aisle","storage","outfeed","inspection","line"},
          "Factory camera collection or source layout identity differs")
    for key,shot in studio["views"].items():
        optical=catalog["views"][key]
        check(shot["file"]==key+".jpg" and
              optical=={field:shot[field] for field in ("file","height","width","sha256","camera","anchors","pose_source")} and
              files[studio_dir+shot["file"]]["sha256"]==shot["sha256"] and sha(embedded("layoutPhoto-"+key))==shot["sha256"] and
              set(shot["anchors"])=={"cell-a","cell-b","service"},"Factory camera or workcell projections differ: "+key)
    for name,digest in studio["code_sha256_lf"].items():
        verify_recorded_producer(archive,name,digest)
    surfaces={"factoryHDR":"machine_shop_01_1k.hdr","floorGrain":"concrete_floor_02_diff_1k.jpg",
              "floorRelief":"concrete_floor_02_nor_gl_1k.jpg","palletGrain":"plywood_diff_1k.jpg"}
    for element,filename in surfaces.items():
        name="assets/factory-optics/"+filename
        check(studio["environment_sha256"][name]==files[name]["sha256"]==sha(embedded(element)),
              "Different optical material or lighting source in offline desk: "+filename)
    verify_recorded_producer(archive,THREE+"RGBELoader.js","f0e87d0008d9484d31358b32befd1bf80e4301f77573cc9a7cf7d871cc3f64b4")
    browser_dir=studio_dir+"browser/"
    browser=json.loads(archive.read(browser_dir+"receipt.json"))
    surfaces=studio_dir+"surfaces/"
    surface=json.loads(archive.read(surfaces+"inspection.json"))
    workspace=json.loads(archive.read(surfaces+"workspace.json"))
    station_dir="results/endurance-review/station-browser/"
    station=json.loads(archive.read(station_dir+"receipt.json"))
    check(all(receipt["html_sha256"]==files[FACTORY_PAGE]["sha256"] for receipt in (browser,surface,workspace,station)) and
          browser["studio_sha256"]==surface["studio_receipt_sha256"]==workspace["studio_sha256"]==catalog["receipt_sha256"],
          "Factory UI checks cover a different exported page or studio")
    for directory,receipt in ((browser_dir,browser),(station_dir,station)):
        for image,digest in receipt["screenshots"].items():
            check(files[directory+image+".jpg"]["sha256"]==digest,"Factory browser capture changed: "+image)
    check(files[surfaces+"comparison.jpg"]["sha256"]==surface["comparison"]["sha256"],
          "Factory optical comparison no longer matches the captured evidence")


def grip_view(archive,files,base,page_path):
    media=json.loads(archive.read(base+"media.json"))
    page=archive.read(page_path)
    record=json.loads(gzip.decompress(embedded_bytes(page,"records")))
    check(record["run_id"]==media["run_id"] and media["source"]==record["source"]+"/motion",
          "Grip inspection shows a different physical run")
    for p,digest in record["source_sha256"].items():
        check(files[p]["sha256"]==digest,"Different gripper physics: "+p)
    for p,digest in media["code_sha256_lf"].items():
        verify_recorded_producer(archive,p,digest)
    for p,digest in media["optical_assets_sha256"].items():
        check(files[p]["sha256"]==digest,"Changed grip film lighting/material: "+p)
    check(files[base+"mechanism.json.gz"]["sha256"]==media["mechanism_sha256"]==sha(embedded_bytes(page,"mesh")) and
          files[base+"grip.mp4"]["sha256"]==media["movie"]["sha256"]==sha(embedded_bytes(page,"movie")),
          "Offline Scout mechanism or film changed")
    poster=re.search(rb'poster="data:image/jpeg;base64,([A-Za-z0-9+/=]+)"',page)
    check(poster and sha(base64.b64decode(poster[1],validate=True))==
          media["photo"]["sha256"]==files[base+"grip.jpg"]["sha256"],"Different offline Scout photograph")
    hero=next(s for s in record["frames"] if s[1]==media["photo"]["seq"])
    check(hero[0]==media["photo"]["time_s"] and hero[3]>25 and hero[5]==3,"Grip photograph lacks bilateral lift")
    by_seq={s[1]:s for s in record["frames"]}
    movie=media["movie"]
    color=media["scene"]["production_color"]
    check(color["probe_after_all_frames"] and color["maximum_magenta_image_fraction"]<=.0005 and
          color["hero_pixels_compared"]>0 and max(color["median_absolute_error_rgb"])<=16,
          "Grip film contains the diagnostic marker or differs from the photographed specimen")
    check([w["seq"] for w in media["frames"]]==list(range(movie["first_seq"],movie["last_seq"]+1))
          and movie["frames"]==len(media["frames"]) and movie["fps"]==25
          and abs(video_duration(archive.read(base+"grip.mp4"))-movie["frames"]/movie["fps"])<.05,
          "Grip movie does not contain a continuous sampled window")
    for witness in media["frames"]:
        f=by_seq[witness["seq"]]
        bits=int(witness["pad_l_contact"])+2*int(witness["pad_r_contact"])+4*int(witness["source_contact"])
        check(abs(witness["simulation_s"]-f[0])<1e-8 and bits==f[5]&7 and
              witness["poses_sha256"]==sha(json.dumps(f[2],separators=(",",":")).encode()),
              "Scout photo sequence geometry or contacts differ at "+str(witness["seq"]))
    return record,media


def scout_grip_evidence(archive,files):
    base="results/scout-grip-review/"
    physics=json.loads(archive.read(base+"physics.json"))
    paired="results/scout-pivot-grip/native/native.json" in files
    path="submission/Scout-Guided-Grip.html" if paired else "submission/Scout-Grip.html"
    record,_=grip_view(archive,files,base,path)
    check(record["source_sha256"]==physics["source_sha256"] and record["run_id"]==physics["run_id"] and
          record["source"]==physics["source"] and len(record["frames"])==physics["display_frames"]==964,
          "Different guided-grip archive or display frames")
    repeats=(("host_repeat","combined.json","companion_sha256"),("native_repeat","native.json","receipt_sha256"))
    seen={physics["run_id"]}
    for key,name,hash_key in repeats:
        repeat=physics[key]
        root=repeat["source"]+"/"
        check(files[root+name]["sha256"]==repeat[hash_key],"Changed fresh Scout physics receipt")
        evidence=json.loads(archive.read(root+name))
        identity=evidence["session_id"]
        check(identity not in seen and identity==repeat["record"]["session_id"],"Reused Scout trial")
        seen.add(identity)
        for p,digest in evidence["artifact_sha256"].items():
            check(files[root+p]["sha256"]==digest,"Different retained Scout repeat: "+root+p)
        if key=="native_repeat":
            check(evidence["samples"]==repeat["replay"]["native_replies"]==repeat["replay"]["host_replay_replies"]==3850 and
                  evidence["downloaded_guest_elf_sha256"]==record["native"]["binary_sha256"],
                  "Different repeated QNX guest or incomplete physical loop")
    if paired:
        check(record["kind"]=="guided","Missing guided study mode")
        pivot_grip_evidence(archive,files,seen)


def pivot_grip_evidence(archive,files,guided_runs):
    base="results/scout-pivot-grip/"
    record,media=grip_view(archive,files,base,"submission/Scout-Grip.html")
    root=base+"native/"
    native=json.loads(archive.read(root+"native.json"))
    trial=json.loads(archive.read(root+"motion/receipt.json"))
    check(record["kind"]=="pivot" and native["run_id"]==trial["run_id"]==record["run_id"] and
          native["run_id"] not in guided_runs and native["status"]=="completed" and
          native["configuration"]["policy"]=="wheels" and record["source"]==root.rstrip("/") and
          trial["model"]==native["model"]=="scout-pivot-pickup-v1" and
          len(record["frames"])==trial["pose_count"]==225 and record["native"]["commands"]==900 and
          native["guest_ipc"]["samples"]==trial["control_samples"]==900,
          "Different rotary-arm session, model or control policy")
    verify_recorded_producer(archive,"runtime/scout_pivot_qnx.py",native["adapter_sha256_lf"])
    for p,digest in native["artifact_sha256"].items():
        check(files[root+p]["sha256"]==digest,"Different rotary-arm native evidence: "+p)
    for p,digest in trial["source_sha256_lf"].items():
        verify_recorded_producer(archive,p,digest)
    check(native["host_gate"]["receipt_sha256"]==files[base+"host-1ms/receipt.json"]["sha256"] and
          native["host_gate"]["world_sha256"]==files[root+"motion/world.sdf"]["sha256"] and
          set(trial["gate"])=={"bilateral","unsupported","lifted","balanced","returned"} and all(trial["gate"].values()) and
          trial["step_s"]==.001 and trial["mass_g"]==2 and
          all(trial["hold_contact_fraction"][s]>=.95 for s in ("l","r")),
          "Rotary-arm physical gates or host model changed")
    for folder,step in (("host-1ms",.001),("host-05ms",.0005)):
        rbase=base+folder+"/"
        host=json.loads(archive.read(rbase+"receipt.json"))
        check(host["model"]==trial["model"] and host["step_s"]==step and host["run_id"]!=trial["run_id"] and
              host["decision_owner"]=="Host reference wheel torque" and all(host["gate"].values()),
              "Missing independent host/timestep repeat")
        for p,digest in host["recorded_sha256"].items():
            check(files[rbase+p]["sha256"]==digest,"Different rotary-arm host result: "+p)
    reg=json.loads(archive.read(base+"optical-registration.json"))
    check(media["schema"]=="loadwise-scout-pivot-review/1" and reg["run_id"]==record["run_id"] and
          reg["source_frames_sha256"]==files[root+"motion/frames.ndjson.gz"]["sha256"] and
          reg["source_receipt_sha256"]==files[root+"motion/receipt.json"]["sha256"] and
          reg["mesh_sha256"]==files[base+"mechanism.json.gz"]["sha256"],
          "Unregistered rotary-arm optical geometry or source")
    editorial=json.loads(archive.read(base+"editorial.json"))
    hd=record["media"]["editorial"]
    check(editorial["run_id"]==record["run_id"] and (hd["width"],hd["height"])==(3840,2160)
          and all(editorial[k]==hd[k] for k in ("width","height","seq","time_s","sha256")) and
          hd["seq"]==media["photo"]["seq"] and hd["time_s"]==media["photo"]["time_s"] and
          hd["sha256"]==files[base+"editorial-4k.jpg"]["sha256"]==sha(embedded_bytes(archive.read("submission/Scout-Grip.html"),"editorial")),
          "Different 4K rotary-arm inspection photograph or physical pose")
    for p,digest in editorial["code_sha256_lf"].items():
        verify_recorded_producer(archive,p,digest)
    check(editorial["frame"]==next(f for f in media["frames"] if f["seq"]==hd["seq"]) and
          editorial["native_files_sha256"]==media["source_files_sha256"] and
          editorial["mechanism_sha256"]==reg["mesh_sha256"] and
          editorial["photo"]["native_rgb_shape"]==[2160,3840,3],
          "4K photograph differs from captured native pose, mechanism, or native resolution")


def factory_evidence(archive, files):
    """Connect the recommended review cut, factory gates and receiving records to packaged bytes."""
    def record(key):
        return json.loads(archive.read(key))
    def bound(key,digest):
        return files[key]["sha256"]==digest
    if "results/factory-studio/studio.json" in files:
        factory_camera_evidence(archive,files)
    else:
        check(b'id="layoutPhoto-hall"' not in archive.read(FACTORY_PAGE),"The factory photos are missing their source receipt")
    if "results/scout-grip-review/physics.json" in files:
        scout_grip_evidence(archive,files)
    if "submission/Industrial-Scout.html" in files:
        shoulder="results/scout-shoulder-v2/"
        floor="results/industrial-floor-course/"
        page=archive.read("submission/Industrial-Scout.html")
        link_data=json.loads(gzip.decompress(embedded_bytes(page,"records")))
        if "results/shoulder-transfer/review.json" in files:
            study = record("results/shoulder-transfer/review.json")
            embedded = re.search(rb'<script id="relayData" type="application/json">(.*?)</script>',page,re.S)
            payload = json.loads(embedded[1]) if embedded else {}
            photographs = payload.pop("photographs", {})
            check(payload == study, "Different station-transfer samples in the Scout desk")
            optics = record("results/shoulder-transfer/service-finish/camera.json")
            shots = dict(optics["shots"],assembly=optics["assembly"])
            check(optics["run_id"] == study["run_id"], "Unrelated Scout photography")
            for name, tag in (("carrying", "relayCarryingJpeg"), ("delivered", "relayPlacedJpeg"), ("assembly","serviceAssembly")):
                shot = shots[name]
                check(photographs[name]["sha256"] == shot["sha256"] == sha(embedded_bytes(page,tag)) and
                      bound("results/shoulder-transfer/service-finish/"+shot["file"],shot["sha256"]),
                      "Changed Scout transfer photograph")
            qnx = re.search(rb'<script id="nt-data" type="application/json">(.*?)</script>',page,re.S)
            check(qnx is not None,"Missing native transfer inspector")
            cases = json.loads(qnx[1])["cases"]
            for witness in ("results/shoulder-transfer/native/inspector/receipt.json",
                            "results/shoulder-transfer/service-finish/browser/receipt.json"):
                check(bound("submission/Industrial-Scout.html",record(witness)["html_sha256"]),
                      "Scout inspection was checked on a different page")
            root = "results/shoulder-transfer/native/"
            review = record(root+"review.json")
            for label in ("nominal","loss","clamp-open"):
                folder = root+label+"/"
                session = record(folder+"controller/native.json")
                motion = record(folder+"motion/receipt.json")
                view = cases[label]
                check(view["run"] == session["run_id"] == motion["run_id"] and
                      view["accepted"] == motion["authority"]["accepted"] and
                      view["completed"] == all(motion["gates"].values()) and
                      session["ipc"] == "neutrino-msg" and view["elf"] == session["downloaded_guest_elf_sha256"],
                      "Native Scout page is detached from its physical run: "+label)
                if label in ("nominal","loss"):
                    check(all(bound(folder+p,h) for p,h in review[label]["files_sha256"].items()),
                          "Changed recorded transfer evidence: "+label)
                else:
                    clamp = record(folder+"interlock.json")
                    check(clamp["interlock_verified"] and bound(folder+"motion/receipt.json",clamp["motion_sha256"])
                          and bound(folder+"controller/native.json",clamp["controller_sha256"]),
                          "Unbound clamp interlock")
            for label in ("source", "repeat", "open_control"):
                result = study[label]
                check(bound("results/shoulder-transfer/"+result["folder"]+"/receipt.json", result["receipt_sha256"]),
                      "Changed source for Scout transfer: "+label)
            check(bound("submission/Industrial-Scout.html", record(shoulder+"browser/receipt.json")["page_sha256"]),
                  "Scout browser receipt differs from delivered page")
        native=record(shoulder+"native/native.json")
        check(link_data["run_id"]==native["run_id"] and link_data["summary"]["model"]==native["model"]
              and link_data["kind"]=="industrial" and native["guest_identity"]["system"]=="QNX",
              "Industrial viewer and QNX source differ")
        media=record(shoulder+"media.json")
        check(media["run_id"]==native["run_id"] and media["source"]==link_data["source"]+"/motion"
              and all(bound(p,d) for p,d in link_data["source_sha256"].items()),
              "Industrial physical sources or recording identity changed")
        for relative,digest in media["source_files_sha256"].items():
            member=posixpath.normpath(posixpath.join(media["source"],relative))
            check(member.startswith(shoulder+"native/") and link_data["source_sha256"].get(member)==digest
                  and bound(member,digest), "Industrial film differs from the source motion: "+relative)
        for key,name in (("movie","grip.mp4"),("hingeImage","joints.jpg"),("mesh","mechanism.json.gz")):
            check(sha(embedded_bytes(page,key))==files[shoulder+name]["sha256"],"Industrial media mismatch: "+name)
        check(link_data["payload_trials"]==record(shoulder+"payloads.json")["trials"],"Different load trials")
        check(bound("submission/index.html",record("results/endurance-review/control-room/receipt.json")["page_sha256"])
              and bound("submission/Floor-Course.html",record(floor+"browser/receipt.json")["page_sha256"])
              and bound("submission/Industrial-Scout.html",record(shoulder+"browser/receipt.json")["page_sha256"])
              and bound("submission/Recovery.html",record("results/industrial-retention/browser/receipt.json")["page_sha256"]),
              "The current operator pages lack matching offline checks")
        floor_page=archive.read("submission/Floor-Course.html")
        check(sha(embedded_bytes(floor_page,"cablePhoto"))==files[floor+"cable-detail.jpg"]["sha256"]
              and record(floor+"native/review.json")["run_id"].encode() in floor_page,
              "The floor view is missing the native crossing or selected tire photograph")
    hall_dir="results/endurance-review/working-hall/"
    if hall_dir+"camera.json" in files:
        photo=record(hall_dir+"camera.json")
        page=archive.read(FACTORY_PAGE)
        check(photo["run_id"]==record("results/endurance-v2/traffic/rolling-pass/receipt.json")["run_id"],
              "The passing vehicles and QNX traffic receipt belong to different runs")
        for view in ("hall","carriers"):
            shot=photo[view]
            check(shot["applied_link_count"]==18 and bound(hall_dir+view+".jpg",shot["sha256"])
                  and sha(embedded_bytes(page,"workingPhoto-"+view))==shot["sha256"],
                  "Packaged passing view differs from its two measured carriers")
        check(bound(FACTORY_PAGE,record(hall_dir+"browser/receipt.json")["page_sha256"]),
              "Working-hall browser test belongs to a different factory desk")
    nose_dir = "results/endurance-review/working-hero/"
    if nose_dir+"camera.json" in files:
        nose = record(nose_dir+"camera.json")
        page = archive.read(FACTORY_PAGE)
        image = re.search(rb'<img id="heroImage"[^>]+src="data:image/jpeg;base64,([A-Za-z0-9+/=]+)"',page)
        require_same = nose["historical_photo"] == record("results/endurance-review/media.json")["hero"]
        check(require_same and image and sha(base64.b64decode(image[1],validate=True)) == nose["sha256"]
              and bound(nose_dir+nose["file"],nose["sha256"])
              and bound("operator_ui/static/carrier-front.json.gz",sha(embedded_bytes(page,"carrierFront"))),
              "Portable opening image or three-dimensional nose is detached from its source")
    right_dir="results/industrial-retention/motion/"
    if right_dir+"camera.json" in files:
        motion=record(right_dir+"camera.json")
        impact=record("results/industrial-retention/active-1ms/receipt.json")
        check(motion["run_id"]==impact["run_id"] and motion["events_s"]["continuous_qualified_upright_from_s"]
              ==impact["summary"]["continuous_qualified_upright_from_s"]
              and bound(right_dir+motion["file"],motion["sha256"])
              and sha(embedded_bytes(archive.read("submission/Recovery.html"),"selfRightFile"))==motion["sha256"],
              "The righting film differs from the impact and recovery trial")
    finish_dir="results/industrial-linear-hop/production/"
    if finish_dir+"production-camera.json" in files:
        finish=record(finish_dir+"production-camera.json")
        recovery_page=archive.read("submission/Recovery.html")
        original=record("results/industrial-linear-hop/apex-camera.json")
        check(finish["run_id"]==original["run_id"] and finish["pose_sha256"]==original["pose_sha256"]
              and bound(finish["optical_model"],finish["mechanism_sha256"]),
              "Revised Scout body is registered to a different vehicle or pose")
        studio_dir=finish_dir+"studio/"
        studio=record(studio_dir+"studio-camera.json")
        check(studio["run_id"]==finish["run_id"] and studio["mechanism_sha256"]==finish["mechanism_sha256"],
              "Studio portraits use a different machine")
        for element,item,location in (("photo-production-apex",finish,finish_dir),("photo-production-hero",studio["hero"],studio_dir),
                                      ("photo-production-detail",studio["detail"],studio_dir),("film-production-hop",finish["movie"],finish_dir)):
            check(sha(embedded_bytes(recovery_page,element))==item["sha256"] and bound(location+item["file"],item["sha256"]),
                  "Packaged vehicle inspection differs from the renderer: "+element)
        browser=record(finish_dir+"browser/receipt.json")
        check(bound("submission/Recovery.html",browser["page_sha256"]) and
              bound(finish_dir+"production-camera.json",browser["camera_sha256"]) and
              bound(studio_dir+"studio-camera.json",browser["studio_sha256"]),
              "Finish comparison was checked on a different page or frame")
    receipt=record("results/endurance-film/receipt.json")
    duration=video_duration(archive.read(FACTORY_MOVIE))
    check(bound(FACTORY_MOVIE,receipt["movie_sha256"])
          and bound("submission/Factory-Transfer.srt",receipt["captions_sha256"])
          and all(bound(k,v) for k,v in receipt["source_files_sha256"].items())
          and abs(duration-receipt["duration_s"])<.05 and len(receipt["video"]["streams"])>=2,
          "Factory film, captions or original evidence differs")
    base="results/endurance-v2/"
    physics=base+"physics/gazebo/"
    gates=record(physics+"report.json")
    model=receipt["model_sha256"]
    combinations=set()
    for gate in gates["trials"]:
        combinations.add((gate["profile"],gate["direction"],gate["dt_s"]))
        check(gate["passed"] and bound(physics+gate["csv"],gate["trace_sha256"])
              and bound(physics+gate["sdf"],gate["sdf_sha256"]), "Factory physics gate provenance differs")
    check(gates["passed"] and gates["model_sha256"]==model and combinations==
          {(profile,sign,dt) for profile in PROFILES[1:] for sign in (-1,1) for dt in (.001,.0005)},
          "Factory physics calibration did not cover all payloads, turns and timesteps")
    for family,expected,summary_name,build_name in (
        ("traffic",{"rolling-pass","hold-release","blocked-bay","rolling-fine","swapped-pass"},"comparison","traffic"),
        ("shelf",{"low","raised","conveyor","misaligned","occupied"},"review","handoff"),
    ):
        directory=base+family+"/"
        audit=record(directory+"native-audit.json")
        comparison=record(directory+summary_name+".json")
        deployment=record(base+build_name+"-build.json")
        observed=dict(comparison["records"])
        if family=="traffic":
            observed["rolling-fine"]=comparison["timestep_repeat"]["record"]
        check(set(audit["trials"])==set(observed)==expected and
              comparison["model_sha256"]==deployment["model_sha256"]==model and
              deployment["status"]=="passed" and deployment["guest_identity"]["system"]=="QNX" and
              deployment["local_elf_sha256"]==deployment["guest_roundtrip_sha256"] and
              bound(directory+"plan.json",comparison["plan_sha256"]), "Factory evidence set or native deployment differs")
        for case,review in audit["trials"].items():
            prefix=directory+case+"/"
            trial,native=record(prefix+"trial.json"),record(prefix+"receipt.json")
            check(review["run_id"]==trial["run_id"]==native["run_id"]==observed[case]["run_id"]
                  and trial["model_sha256"]==native["model_sha256"]==model
                  and native["execution"]=="LIVE QNX" and native["status"]=="passed" and
                  native["guest_binary_sha256"]==deployment["guest_roundtrip_sha256"]
                  and bound(base+build_name+"-build.json",native[build_name+"_deployment_sha256"])
                  and bound(prefix+"receipt.json",review["native_sha256"])
                  and bound(prefix+"trial.json",review["physical_sha256" if family=="shelf" else "physical_trial_sha256"])
                  and bound(prefix+"exchange.ndjson.gz",native["exchange_sha256"])
                  and all(bound(prefix+k,v) for k,v in trial["files"].items()),
                  "Factory plant, native permits or run identity differs: "+case)
            if family=="shelf":
                source=trial["source_dock"]
                check(source["run_id"]==native["arrival_run_id"]==review["source_arrival"] and
                      source["route_id"]==native["station"]["station_id"]==review["station_id"] and
                      all(bound(source["directory"]+"/"+k,v) for k,v in source["files"].items()),
                      "Transferred goods came from a different station or drive")
    return duration


class StoredMember(io.RawIOBase):
    """Seek within an uncompressed member without copying its bytes to a second file."""
    def __init__(self, stream, start, size):
        self.stream = stream
        self.start = start
        self.size = size
        self.seek(0)

    def seekable(self):
        return True

    def readable(self):
        return True

    def tell(self):
        return self.stream.tell() - self.start

    def seek(self, offset, whence=io.SEEK_SET):
        pos = {io.SEEK_SET:0, io.SEEK_CUR:self.tell(), io.SEEK_END:self.size}[whence] + offset
        if pos < 0:
            raise OSError("Seek before source archive")
        return self.stream.seek(self.start + pos) - self.start

    def read(self, size=-1):
        remaining = max(0, self.size - self.tell())
        return self.stream.read(remaining if size < 0 else min(remaining, size))


@contextmanager
def nested_source(outer):
    info = outer.getinfo(SOURCE)
    if info.compress_type == zipfile.ZIP_STORED:
        # The central directory provides the member length. The variable-length
        # name and extra fields of the local header precede the actual payload.
        with open(outer.filename, "rb") as stream:
            stream.seek(info.header_offset)
            signature, _, _, method, _, _, _, _, _, name_len, extra_len = struct.unpack("<4s5H3I2H", stream.read(30))
            check(signature == b"PK\x03\x04" and method == zipfile.ZIP_STORED and
                  info.file_size == info.compress_size and stream.read(name_len) == SOURCE.encode("ascii"),
                  "Invalid stored source ZIP header")
            start = stream.tell() + extra_len
            with StoredMember(stream, start, info.file_size) as member, zipfile.ZipFile(member) as source:
                yield source
    else:
        # Continue to support historical kits with a compressed nested archive.
        with tempfile.TemporaryFile() as embedded:
            with outer.open(SOURCE) as member:
                shutil.copyfileobj(member, embedded)
            embedded.seek(0)
            with zipfile.ZipFile(embedded) as source:
                yield source


def verify(path, current_release=False, *, require_lwfc_originals=False, lwfc_original_zip=None, upload_dir=None):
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
            with outer.open(name) as member:
                check(facts == {"bytes":entries[name].file_size, "sha256":package_source.stream_sha256(member)},
                      "Digest mismatch: "+name)
        with nested_source(outer) as source:
            contents = source_members(source,revision)
            check(set(expanded) == set(expanded_assets(source, "loadwise-rover/")), "Incomplete field evidence")
            check(len(contents) == manifest["source_file_count"], "Source inventory count differs")
            for name in expanded:
                with source.open("loadwise-rover/"+name) as member:
                    check(package_source.stream_sha256(member) == manifest["files"][name]["sha256"],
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
        lwfc_provenance = None
        if "scripts/lwfc_evidence.py" in files:
            lwfc_provenance = LwfcKitProvenance(outer, files, require_originals=require_lwfc_originals,
                                                original_zip=lwfc_original_zip)
        elif require_lwfc_originals or lwfc_original_zip:
            raise ValueError("The kit predates the versioned LWFC evidence index")
        private_edit_evidence(outer,files)
        lwfc_film_evidence(outer, files, lwfc_provenance)
        studio_evidence(outer, files)
        product_evidence(outer, files)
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
        capture_core_film.verify_assets(outer.read, video_duration)
        factory_duration = factory_evidence(outer, files)
        factory_control_evidence(outer, files, lwfc_provenance)
        mixed_floor_evidence(outer, files)
        mobile_battery_evidence(outer, files)
        shipping_door_evidence(outer, files)
        square_factory_evidence(outer, files)
        entry = factory_entry(files)
        film=recommended_film(files)
        length=factory_duration if film==FACTORY_MOVIE else video_duration(outer.read(film))
        selection = film_selection(outer, files, film, length, upload_dir=upload_dir)
        check(manifest["recommended_film"] == selection["recommended_film"]
              and manifest.get("upload_master") == selection.get("upload_master")
              and manifest["entry"]==entry, "Factory films or dispatch entry differ")
        driving = json.loads(outer.read("submission/Drive-Practice.json"))
        game = "submission/Drive-3D.html"
        clip = "submission/Drive-Practice.mp4"
        check(driving["sha256"] == files[clip]["sha256"] and driving["evidence"]["source"] == game
              and driving["evidence"]["html_sha256"] == files["results/driving-game/film-source.html"]["sha256"]
              and driving["evidence"]["embedded_raster_images"] == 0
              and abs(video_duration(outer.read(clip))-float(driving["probe"]["format"]["duration"])) <= .05,
              "Driving film differs from its archived recording build")
        scout_film_hash = sha(gzip.decompress(outer.read("results/field-console/film-source/Scout-Transfer.html.gz")))
        scout_film_browser = json.loads(outer.read("results/scout-transfer/viewer/browser.json"))
        check(scout_film_browser["html_sha256"] == scout_film_hash and scout_film_browser["http_requests"] == 0,
              "Original Scout recording source differs from its offline browser check")
        for asset, digest in field["evidence"]["assets"].items():
            source_hash = scout_film_hash if asset == "submission/Scout-Transfer.html" else files[asset]["sha256"]
            check(source_hash == digest, "Field report used a different source: " + asset)
        for page, receipt_path in (("Crossing-Timing", "timing-sweep/browser.json"),
                                   ("Shuttle-Crossing", "shuttle-crossing/browser.json"),
                                   ("Floor-Trials", "terrain-study/playback.json"),
                                   ("Suspension-Lab", "leveling-study/playback.json"),
                                   ("Downhill-Drive", "leveling-drive-approach/rolling-playback.json"),
                                   ("Grade-Drive", "leveling-climb/grade-playback.json"),
                                   ("Chicane-Challenge", "chicane/browser.json"),
                                   ("Scout-Transfer", "scout-transfer/current-viewer/browser.json"),
                                   ("Drive-3D", "driving-game/browser.json")):
            browser = json.loads(outer.read("results/" + receipt_path))
            check(browser["html_sha256"] == files["submission/" + page + ".html"]["sha256"]
                  and browser["http_requests"] == 0, "Offline recording differs from the browser check: " + page)
        root = "results/shuttle-crossing/"
        shuttle = json.loads(outer.read(root + "browser.json"))
        painted = shuttle["warehouse"]
        native = json.loads(outer.read(root + "qnx-yield-2ms/native-session/native.json"))
        poses = json.loads(gzip.decompress(outer.read(root + "qnx-yield-2ms/poses.json.gz")))
        check(shuttle["screenshot_sha256"] == files[root + "preview.png"]["sha256"]
              and painted["run"] == native["run_id"] == poses["run_id"] and painted["links"] == len(poses["link_order"])
              and 0 <= painted["frame"] < len(poses["frames"]) and painted["triangles"] > 1000
              and abs(poses["frames"][painted["frame"]]["time_s"] - painted["time_s"]) < 2e-5,
              "Transfer-shuttle warehouse picture differs from the native physical sample")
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
        cassette = json.loads(outer.read("results/rack-cassette/receipt.json"))
        lift_films(outer, files, site["viewports"])
        edge = json.loads(outer.read("results/rover-site/edge-browser.json"))
        check(edge["html_sha256"]==site["html_sha256"] and edge["http_requests"]==0
              and set(edge["viewports"])==set(site["viewports"])
              and all(edge["viewports"][k]["lift_desk"]==site["viewports"][k]["lift_desk"]
                      for k in site["viewports"]), "Edge and Chrome reviewed different lift evidence")
        check_floor_monitor.check(outer.read)
        for viewport, tested in site["viewports"].items():
            shown = tested["rack_cassette"]
            check(shown["run_id"] == cassette["run_id"] and shown["sequence"] == cassette["command"]["sequence"]
                  and set(shown["images"]) == {"turn", "overview"}, "Untested rack views on " + viewport)
            for shot in cassette["shots"]:
                check(shot["sha256"] == files["results/rack-cassette/" + shot["file"]]["sha256"],
                      "Packaged rack photograph differs from the capture")
                if shot["key"] in shown["images"]:
                    check(shown["images"][shot["key"]] == shot["sha256"],
                          "Browser and packaged rack photograph differ on " + viewport)
        portraits = json.loads(outer.read("results/product-studio/portraits.json"))
        photos = {p["file"]: p for p in portraits["photos"]}
        for key, photo_name in (("grip", "scout-grip.jpg"), ("fall", "scout-recovery.jpg")):
            photo = photos[photo_name]
            for viewport, tested in site["viewports"].items():
                opened = tested["scout_studio"][key]
                check(opened["photo_sha256"] == photo["sha256"] == files["results/product-studio/" + photo_name]["sha256"]
                      and opened["run"] == photo["run"] and opened["time_s"] == photo["time_sim_s"]
                      and viewport + "-scout-studio" in site["screenshots_sha256"],
                      "Scout inspection opens a different recorded photograph: " + viewport + " " + key)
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
        replay_evidence(outer,manifest["files"])
        check(outer.read("results/robot_motion/rover-driving.gif")[:6] in (b"GIF87a",b"GIF89a"),
              "Invalid motion GIF")
        thumb = outer.read(THUMBNAIL)
        check(len(thumb)>=24 and thumb.startswith(b"\x89PNG\r\n\x1a\n") and thumb[12:16]==b"IHDR" and
              all(struct.unpack(">II",thumb[16:24])), "Invalid gallery thumbnail")
        if current_release:
            require_current(outer)
        with path.open("rb") as kit:
            report = dict(private_source_revision=revision, film_seconds=seconds, **selection, source_files=len(contents),
                        kit_files=len(entries), bytes=path.stat().st_size, sha256=package_source.stream_sha256(kit))
        if lwfc_provenance:
            report["lwfc_evidence"] = lwfc_provenance.report()
        return report


def kit_member(name, date):
    info = zipfile.ZipInfo(name, date_time=date)
    info.create_system = 3
    info.external_attr = 0o100644 << 16
    info.compress_type = (zipfile.ZIP_STORED if name.endswith((".mp4", ".zip", ".gz", ".gif", ".png"))
                          else zipfile.ZIP_DEFLATED)
    return info


def embed_source(kit, source_file, date):
    """Place the verified source in its final ZIP member before expanding reviewer files."""
    with zipfile.ZipFile(kit, "x") as outer, source_file.open("rb") as source:
        with outer.open(kit_member(SOURCE, date), "w", force_zip64=True) as member:
            shutil.copyfileobj(source, member, length=1024 * 1024)
    source_file.unlink()


def package(destination, current_release=False, *, require_lwfc_originals=False, lwfc_original_zip=None, upload_dir=None):
    destination = destination.resolve()
    check(destination.suffix.lower()==".zip" and destination.parent.is_dir(), "Choose a new ZIP in an existing directory")
    check(not destination.exists(), "Destination already exists")
    revision = subprocess.check_output(["git","rev-parse","--verify","HEAD"], cwd=ROOT, text=True).strip()
    with tempfile.TemporaryDirectory(prefix="loadwise-submission-", dir=destination.parent) as scratch:
        scratch = Path(scratch)
        source_file, kit = scratch/SOURCE, scratch/"candidate.zip"
        facts = package_source.package(source_file)
        check(facts["source_commit"]==revision, "HEAD changed while preparing the source ZIP")
        with zipfile.ZipFile(source_file) as source:
            date = source.getinfo("loadwise-rover/"+MOVIE).date_time
        embed_source(kit, source_file, date)
        # The stored source occupies the first member. Appending replaces only
        # the outer central directory, leaving the bounded source view readable.
        with zipfile.ZipFile(kit) as seed, nested_source(seed) as source:
            available = source_members(source,revision)
            expanded = expanded_assets(source,"loadwise-rover/")
            missing = [n for n in expanded if "loadwise-rover/"+n not in available]
            check(not missing, "Missing from committed HEAD: "+", ".join(missing))
            files = {SOURCE: dict(bytes=facts["bytes"],sha256=facts["sha256"])}
            with zipfile.ZipFile(kit,"a") as outer:
                for name in expanded:
                    data = source.read("loadwise-rover/"+name)
                    outer.writestr(kit_member(name,date),data)
                    files[name] = dict(bytes=len(data),sha256=sha(data))
                film=recommended_film(files)
                manifest = dict(schema="loadwise-submission-kit/1",private_source_revision=revision,
                                source_file_count=facts["files"],film_seconds=video_duration(source.read("loadwise-rover/"+MOVIE)),
                                entry=factory_entry(files), **film_selection(source, files, film,
                                    video_duration(source.read("loadwise-rover/"+film)), "loadwise-rover/"),
                                files=files)
                outer.writestr(kit_member(MANIFEST,date),(json.dumps(manifest,indent=2,sort_keys=True)+"\n").encode())
                outer.comment = revision.encode("ascii")
        report = verify(kit, current_release, require_lwfc_originals=require_lwfc_originals,
                        lwfc_original_zip=lwfc_original_zip, upload_dir=upload_dir)
        package_source.publish_verified(kit, destination)
        return report


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("zip",type=Path)
    cli.add_argument("--verify",action="store_true",help="Recheck an existing kit without rebuilding it")
    cli.add_argument("--upload-dir", type=Path, metavar="JUDGE",
                     help="Check the external Factory Relay MP4 and English SRT before releasing this kit")
    cli.add_argument("--require-current",action="store_true",
                     help="Also fail unless the newest published release serves this kit's pages (use before submission)")
    cli.add_argument("--require-lwfc-originals", action="store_true",
                     help="Also verify the exact 17 historical LWFC members using their pinned Git revision")
    cli.add_argument("--lwfc-original-zip", type=Path, metavar="PATH",
                     help="Also verify the exact original members from this external source ZIP")
    args = cli.parse_args()
    try:
        action = verify if args.verify else package
        print(json.dumps(action(args.zip, args.require_current, require_lwfc_originals=args.require_lwfc_originals,
                                lwfc_original_zip=args.lwfc_original_zip, upload_dir=args.upload_dir), indent=2))
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, zipfile.BadZipFile, subprocess.CalledProcessError) as exc:
        sys.exit("Submission kit: "+str(exc))
