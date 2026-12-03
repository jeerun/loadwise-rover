"""Verify the archived first-delivery walkthrough using its own release and recorded route."""
import argparse
import gzip
import hashlib
import json
import math
from pathlib import Path
import re
import struct
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from package_submission import boxes, check, video_duration

FOLDER = ROOT / "results/endurance-review/factory-square/first-delivery"
ROUTES = ROOT / "results/endurance-v2/square-dispatch"
CARGO = ROOT / "results/endurance-v2/mixed-floor/report.json"
APPLICATION = {"file": "submission/Fleet-Orders.html", "revision": "80e1b4401ac567ef33ff25084e232195e12fc929",
               "sha256": "9c05b1c744a25503022dee9ff244c2a3d975e270ab3fe7b74ee8bd1ee7a4ea55"}
EVENTS = ("ready", "dispatch", "admitted", "onboard", "map", "arrived", "place", "placed", "receipt")
CAPTION_TERMS = {"ready": ("33 kg", "Packing D", "Shipping F"),
                 "admitted": ("Recorded QNX", "#99"), "placed": ("Shipping F",)}


def read_json(path):
    return json.loads(path.read_bytes())


def asset(folder, record, filename):
    check(record["file"] == filename, f"Unexpected asset path for {filename}")
    data = (folder / filename).read_bytes()
    check(hashlib.sha256(data).hexdigest() == record["sha256"], f"Changed {filename}")
    return data


def check_movie(data, movie):
    duration = video_duration(data, submission_cut=False)
    roots = dict(boxes(memoryview(data)))
    check(b"mdat" in roots and len(roots[b"mdat"]) > 0, "Missing movie samples")
    tracks = []
    for tag, track in boxes(roots[b"moov"]):
        if tag == b"trak":
            media = dict(boxes(dict(boxes(track))[b"mdia"]))
            if media[b"hdlr"][8:12] == b"vide":
                tracks.append(dict(boxes(dict(boxes(media[b"minf"]))[b"stbl"])))
    check(len(tracks) == 1, "Expected one captured video track")
    samples = tracks[0]
    entries = list(boxes(samples[b"stsd"][8:]))
    check(len(entries) == 1 and entries[0][0] == b"avc1" and movie["codec"] == "H.264",
          "Expected an AVC sample description")
    width, height = struct.unpack_from(">HH", entries[0][1], 24)
    frames = struct.unpack_from(">I", samples[b"stsz"], 8)[0]
    check((width, height, frames) == (movie["width"], movie["height"], movie["frames"])
          and width > 0 and height > 0 and frames > 0, "Video dimensions or frame count differ")
    check(movie["bytes"] == len(data) and movie["fps"] > 0 and math.isfinite(movie["fps"])
          and math.isclose(movie["duration_s"], frames / movie["fps"], abs_tol=0.001)
          and abs(duration - movie["duration_s"]) <= 0.001, "Movie duration, rate or size differs")
    check(movie["observed_compositor_s"] > 0
          and 0 <= movie["duration_s"] - movie["observed_compositor_s"] <= 1 / movie["fps"] + 1e-6
          and 1 < movie["distinct_compositor_frames_used"] <= min(frames, movie["captured_compositor_frames"]),
          "The film does not match the observed compositor interval")


def check_order(proof):
    report = read_json(ROUTES / "report.json")
    cargo = read_json(CARGO)
    route = next(row for row in report["cases"] if row["seq"] == 99)
    wire = proof["wire"]
    compressed = (ROUTES / "wire.json.gz").read_bytes()
    check(wire["source"] == (ROUTES / "wire.json.gz").relative_to(ROOT).as_posix()
          and hashlib.sha256(compressed).hexdigest() == wire["sha256"] == report["wire_sha256"],
          "Wrong native wire journal")
    packet = next(row for row in json.loads(gzip.decompress(compressed)) if row["case"] == route["case"])
    check((wire["sequence"], wire["request"], wire["reply"]) == (route["seq"], packet["request"], packet["command"]),
          "On-screen request or reply differs from native exchange #99")
    order = proof["order"]
    check([order[k] for k in ("order", "vehicle", "from", "to", "phase")] ==
          [1, route["vehicle"], route["origin_station"], route["destination"], "placed"], "Wrong delivery or phase")
    evidence = {k: route[k] for k in ("reason", "distance_m", "min_clearance_m", "required_margin_m",
                                      "guest_decision_ns", "host_roundtrip_ns")}
    check(report["mode"] == "QNX" and route["decision"] == "ADMIT" and order["qnx"] ==
          {"mode": "RECORDED_QNX", "sequence": 99, "run_id": report["run_id"], "decision": "ADMIT", "evidence": evidence},
          "Saved shift differs from the QNX route journal")
    manifest = order["manifest"]
    check(manifest["ok"] is True and manifest["cargo_id"] == "loaded-pallet" and manifest["mass_kg"] == cargo["mass_kg"]["pallet"] == 33
          and manifest["source_run_id"] == cargo["run_id"] and manifest["source_sha256"] == hashlib.sha256(CARGO.read_bytes()).hexdigest()
          and manifest["station_id"] == order["to"] and manifest["vehicle_id"] == order["vehicle"], "Wrong cargo or assigned vehicle")
    stock = proof["station_inventory"]
    check(len(stock) == 1 and all(stock[0][k] == manifest[k] for k in ("cargo_id", "cargo_label", "mass_kg", "reference"))
          and (stock[0]["order"], stock[0]["vehicle"], stock[0]["station"], stock[0]["height_m"], stock[0]["xy"]) ==
          (1, order["vehicle"], order["to"], order["placed_height_m"], route["xy_m"][-1]), "Incorrect final receiver inventory")
    timeline = order["timeline"]
    times = [timeline[k] for k in ("requested_s", "loaded_s", "arrived_s", "placement_started_s", "placed_s")]
    check(all(math.isfinite(t) and t >= 0 for t in times) and all(b > a for a, b in zip(times, times[1:]))
          and timeline["cancelled_s"] is None and order["placed_height_m"] == 0, "Invalid order timeline")
    return timeline


def check_shift_log(folder, proof):
    log_bytes = (folder / "shift-log.json").read_bytes()
    check(hashlib.sha256(log_bytes).hexdigest() == proof["shift_log_sha256"], "Changed downloaded shift log")
    log = json.loads(log_bytes)
    check(log["schema"] == "loadwise-shift-log/1" and log["clock"] == "browser_simulation_seconds"
          and log["orders"] == [proof["order"]] and log["station_inventory"] == proof["station_inventory"],
          "Receipt differs from the shift that the operator downloaded")
    check(proof["order"]["timeline"]["placed_s"] <= log["captured_sim_s"] <= proof["events"][-1]["sim_s"] + 1e-6,
          "Shift log was not saved after placement")


def check_events(proof, timeline):
    events = proof["events"]
    check(tuple(e["id"] for e in events) == EVENTS, "Missing or reordered delivery event")
    check(proof["clock_rate"] == 1 and all(e["rate"] == 1 and e["paused"] is False for e in events),
          "Expected an uninterrupted 1x browser clock")
    check(events[0]["video_s"] == 0 and events[-1]["video_s"] < proof["movie"]["duration_s"], "Events outside film")
    for clock in ("video_s", "sim_s"):
        values = [e[clock] for e in events]
        check(all(math.isfinite(v) and v >= 0 for v in values) and all(b > a for a, b in zip(values, values[1:])),
              f"Invalid {clock} timestamps")
    steps = {e["id"]: e for e in events}
    check(steps["ready"]["order"] is None and all(e["order"] == 1 for e in events[1:]), "Different order on screen")
    check(steps["onboard"]["view"] == "camera" and steps["onboard"]["state"] == "Moving" and steps["map"]["view"] == "map"
          and steps["map"]["state"] == "Moving", "Expected the same moving truck in both views")
    front = steps["onboard"]["camera_sample"]
    # The captured map defines 0.93 m/s for FL1. Camera and snapshot may
    # come from adjacent draws, but the truck cannot cover more than this.
    check(front["vehicle"] == "forklift" and front["frame"] > 0 and front["kind"] == "forklift"
          and timeline["loaded_s"] <= front["elapsed_s"] <= steps["onboard"]["sim_s"] + 1e-6
          and math.dist(front["xy_m"], steps["onboard"]["xy_m"]) <= 0.93 * (steps["onboard"]["sim_s"] - front["elapsed_s"]) + 1e-5,
          "Onboard pixels do not belong to the moving FL1")
    inputs = proof["inputs"]
    expected = ["#deliverySend", "#mapSizeToggle", "#fleetCameraPreviews [data-camera-preview='forklift']",
                "#fleetCameraBack", "#fleetMapHandoffs button[data-handoff-order='1']", "#mapSizeToggle", "#saveShiftLog"]
    check([i["control"] for i in inputs] == expected and all(i["trusted"] is True for i in inputs),
          "Missing trusted operator inputs")
    for click, event in zip(inputs, ("dispatch", "admitted", "onboard", "map", "place", "receipt", "receipt")):
        check(math.isfinite(click["sim_s"]) and 0 <= click["sim_s"] <= steps[event]["sim_s"] + 1e-6,
              "Input happened after the recorded event")
    check(abs(inputs[0]["sim_s"] - timeline["requested_s"]) <= 0.1 and
          abs(inputs[4]["sim_s"] - timeline["placement_started_s"]) <= 1e-6, "Input does not match the delivery timeline")
    check(steps["arrived"]["state"] == "Arrived" and steps["place"]["state"] == "Placing"
          and steps["placed"]["state"] == steps["receipt"]["state"] == "Placed", "Missing receiver handoff")
    for event_id, moment in (("dispatch", "requested_s"), ("onboard", "loaded_s"), ("arrived", "arrived_s"),
                             ("place", "placement_started_s"), ("placed", "placed_s")):
        check(timeline[moment] <= steps[event_id]["sim_s"] + 1e-6, f"{event_id} shown before its recorded state")
    check(steps["ready"]["sim_s"] <= timeline["requested_s"] and steps["map"]["sim_s"] < timeline["arrived_s"]
          and steps["arrived"]["sim_s"] <= timeline["placement_started_s"], "Milestone from another order or clock")


def milliseconds(timestamp):
    match = re.fullmatch(r"(\d\d):([0-5]\d):([0-5]\d)\.(\d{3})", timestamp)
    check(match is not None, "Invalid WebVTT timestamp")
    hours, minutes, seconds, millis = map(int, match.groups())
    return ((hours * 60 + minutes) * 60 + seconds) * 1000 + millis


def verify(folder):
    proof = read_json(folder / "receipt.json")
    check(proof["schema"] == "loadwise-first-delivery-film/1" and proof["application"] == APPLICATION,
          "Wrong walkthrough or archived application")
    check(proof["browser_viewport"] == [proof["movie"]["width"], proof["movie"]["height"]]
          and proof["browser"].startswith("Chrome/") and "recorded QNX route admission" in proof["scope"],
          "Missing browser capture provenance")
    check_movie(asset(folder, proof["movie"], "first-delivery.mp4"), proof["movie"])
    check_events(proof, check_order(proof))
    check_shift_log(folder, proof)
    text = asset(folder, proof["captions"], "first-delivery.en.vtt").decode("utf-8").replace("\r\n", "\n")
    header, *cues = text.strip().split("\n\n")
    events = proof["events"]
    check(header == "WEBVTT" and len(cues) == len(events), "Expected a caption for every event")
    bounds = [round(e["video_s"] * 1000) for e in events] + [round(proof["movie"]["duration_s"] * 1000)]
    for i, (cue, event) in enumerate(zip(cues, events)):
        cue_id, interval, body = cue.split("\n", 2)
        start, end = map(milliseconds, interval.split(" --> "))
        check(cue_id == event["id"] and body.strip() and start == bounds[i] < end == bounds[i+1],
              "Caption outside its on-screen event: " + event["id"])
        check(all(term in body for term in CAPTION_TERMS.get(cue_id, ())), f"Caption disagrees with the delivery: {cue_id}")
    poster = proof["poster"]
    image = asset(folder, poster, "first-delivery-poster.jpg")
    check(len(image) == poster["bytes"] and image.startswith(b"\xff\xd8") and image.endswith(b"\xff\xd9")
          and events[2]["video_s"] <= poster["video_s"] < events[3]["video_s"], "Invalid film poster")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="verify the registered capture")
    parser.add_argument("--folder", type=Path, default=FOLDER)
    verify(parser.parse_args().folder)
    print("PASS uncut delivery film, timed captions, native route #99 and placed 33 kg pallet at Shipping F")
