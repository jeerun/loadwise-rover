"""Bind the lift-review instruments to physical traces and the two native drive experiments."""
import base64
import csv
import gzip
import io
import json
import math
from pathlib import Path
from isaac_bridge.check_industrial import jpeg_size

from operator_ui.export_forklift import trial as forklift_trial
from scripts.provenance import source_sha256

ROOT = Path(__file__).resolve().parents[1]


def require(ok, message):
    if not ok:
        raise ValueError(message)


def table(receipts, path, fields):
    rows = csv.DictReader(io.StringIO(receipts.raw(path).decode("ascii")))
    return [[row[f] if f == "phase" else round(float(row[f]), 7) for f in fields] for row in rows]


def onboard(receipts, preset):
    folder = f"results/platform-lift/qnx-{preset}/"
    mission = receipts.json(folder + "mission.json")
    native_path = folder + "native-session/native.json"
    native = receipts.json(native_path)
    for name, digest in native["physical_artifact_sha256"].items():
        receipts.raw(folder + name)
        require(receipts.used[folder + name] == digest, "Changed onboard lift record " + name)
    packets = folder + "native-session/interactions.jsonl.gz"
    receipts.raw(packets)
    require(native["schema"] == "loadwise-onboard-platform-native/1" and native["run_id"] == mission["run"]
            and native["status"] == "passed" and native["height"] == mission["preset"] == preset
            and native["command_audit"]["matched_all"] and native["response_count"] == mission["samples"]*2
            and receipts.used[packets] == native["interactions_sha256"], "Unmatched native platform session")
    samples = table(receipts, folder + "trace.csv", ("time_s","stroke_m","deck_z_m","cargo_z_m","phase"))
    track = table(receipts, folder + "trace.csv", ("time_s","speed_mps","approved_mps","proposed_mps","s_m"))
    poses = json.loads(gzip.decompress(receipts.raw(folder + "poses.json.gz")))
    for row, frame in zip(track, poses["frames"], strict=True):
        require(abs(frame["time_s"]-row[0]) < 1e-7 and poses["link_order"][0] == "base", "Floor monitor clock differs")
        x,y,_,qx,qy,qz,qw = frame["poses"][0]
        row.extend([round(x,5),round(y,5),round(math.atan2(2*(qw*qz+qx*qy),1-2*(qy*qy+qz*qz)),6)])
    turn = mission["turn"]
    p = mission["loaded_parameters"]
    return dict(run=mission["run"], target_m=mission["target_m"], cargo_kg=p["payload_mass_kg"],
                gross_kg=p["mass_kg"], com_z_m=p["com_m"][2], producer=mission["producer"],
                outcome=mission["outcome"], events=mission["events"], samples=samples, track=track,
                turn=dict(time_s=turn["time_s"], s_m=turn["s_m"], approved_mps=turn["approved_mps"],
                          measured_mps=turn["speed_mps"], reason=turn["reason"]),
                native=receipts.record(native_path), source_dir=folder.rstrip("/"),
                pose_sha256=mission["artifacts"]["poses.json.gz"])


def fork(receipts, preset):
    folder = f"results/forklift/qnx-{preset}/"
    record = forklift_trial(ROOT / folder, preset)
    mission = record["mission"]
    p = mission["loaded_parameters"]
    samples = table(receipts, folder + "trace.csv", ("time_s","fork_q_m","pallet_bottom_m","speed_mps","target_mps","phase","s_m"))
    path = folder + "native-session/native.json"
    receipts.json(path)
    return dict(run=mission["run_id"], target_m=mission["target_q_m"], cargo_kg=p["payload_mass_kg"],
                gross_kg=p["mass_kg"], com_z_m=p["com_m"][2], events=record["events"], samples=samples,
                producer=record["producer"], outcome=mission["outcome"], native=receipts.record(path),
                peak_target_mps=max(r[4] for r in samples), pose_sha256=record["hashes"]["poses.json.gz"])


def station(receipts):
    folder = "results/lift-cycle/2ms/"
    m = receipts.json(folder+"mission.json")
    audit = receipts.json("results/lift-cycle/audit.json")
    checked, = [r for r in audit["trials"] if r["run_id"] == m["run_id"]]
    rows = table(receipts, folder+"trace.csv", ("time_s","fork_q_m","pallet_bottom_m","target_q_m","phase"))
    require(len(rows) == m["samples"] == checked["samples"] and
            receipts.used[folder+"trace.csv"] == m["artifact_sha256"]["trace.csv"], "Lift station trace changed")
    return dict(run=m["run_id"], samples=rows, holds=checked["holds"], cargo_kg=30., gross_kg=checked["gross_mass_kg"],
                program=m["program"], mode=m["mode"], pose_sha256=m["artifact_sha256"]["poses.json.gz"])


def build(receipts):
    trips = {k:fork(receipts,k) for k in ("low","high")}
    platform = {k:onboard(receipts,k) for k in ("low","high")}
    cycle = station(receipts)
    directory = "results/lift-height-review/"
    manifest = receipts.json(directory + "media.json")
    require(manifest["schema"] == "loadwise-lift-films/1" and manifest["mode"] == "RECORDED REPLAY",
            "Unknown lift footage")
    subjects = {"platform":platform["high"], "platform-low":platform["low"], "low":trips["low"],
                "high":trips["high"], "fork-cycle":cycle}
    require(set(manifest["clips"]) == set(subjects), "Missing a lift camera recording")
    media = {}
    for key, subject in subjects.items():
        clip = manifest["clips"][key]
        folder = clip["source_dir"] + "/"
        expected = ("results/platform-lift/qnx-" + ("low" if key == "platform-low" else "high") if key.startswith("platform")
                    else "results/lift-cycle/2ms" if key == "fork-cycle" else f"results/forklift/qnx-{key}")
        require(folder == expected + "/" and clip["source_run"] == subject["run"] and
                clip["source_artifacts"]["poses.json.gz"] == subject["pose_sha256"], "Footage source mismatch: " + key)
        receipts.raw(folder + "mission.json")
        require(receipts.used[folder+"mission.json"] == clip["source_mission_sha256"] and
                clip["native_receipt_sha256"] == subject.get("native",{}).get("sha256"),
                "Lift footage and controller receipts differ: " + key)
        require(clip["video"] == key + ".mp4" and clip["poster"] == key + ".jpg", "Unexpected media filenames")
        movie, poster = receipts.raw(directory + clip["video"]), receipts.raw(directory + clip["poster"])
        require(receipts.used[directory+clip["video"]] == clip["video_sha256"] and
                receipts.used[directory+clip["poster"]] == clip["poster_sha256"] and
                tuple(clip["dimensions"]) == jpeg_size(poster), "Lift film or poster changed: " + key)
        start, end, fps = clip["first_sim_time_s"],clip["last_sim_time_s"],clip["fps"]
        require(fps > 0 and abs((end-start)*fps + 1 - clip["frame_count"]) < 1e-5 and
                subject["samples"][0][0] <= start < end <= subject["samples"][-1][0]+1e-8,
                "Lift frames do not match the simulation clock: " + key)
        # The page lives in submission/ and plays the verified film from its evidence folder.
        # Posters stay embedded so each camera shows its first frame before the video loads.
        film = dict(src="../" + directory + clip["video"],
                    poster="data:image/jpeg;base64,"+base64.b64encode(poster).decode("ascii"),
                    first_sim_time_s=start,last_sim_time_s=end,fps=fps,poster_sim_time_s=clip["poster_sim_time_s"])
        if key == "platform":
            detail = clip["linkage_detail"]
            require(detail["file"] == "platform-linkage.jpg", "Unexpected linkage inspection frame")
            photo = receipts.raw(directory + detail["file"])
            require(receipts.used[directory + detail["file"]] == detail["sha256"] and
                    jpeg_size(photo) == tuple(clip["dimensions"]) and
                    subject["samples"][detail["source_tick"]][0] == detail["sim_time_s"],
                    "Linkage photo does not match the recorded platform pose")
            film["detail"] = dict(src="data:image/jpeg;base64,"+base64.b64encode(photo).decode("ascii"),
                                  time_s=detail["sim_time_s"])
        if key.startswith("platform"):
            subject["media"] = film
        else:
            media["cycle" if key == "fork-cycle" else key] = film
    hall = json.loads(gzip.decompress(receipts.raw("operator_ui/static/floor-hall.json.gz")))
    require(hall["schema"] == "loadwise-floor-hall/1" and hall["source_sha256_lf"] ==
            source_sha256(ROOT/"isaac_bridge/industrial_racks.py"), "Rebuild the floor monitor's warehouse geometry")
    return dict(trials=trips, media=media, cycle=cycle, platform=dict(trials=platform, hall=hall))
