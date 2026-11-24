"""Bind the warehouse photographs to the native trials, poses and steering packets."""
import base64
import csv
import hashlib
import io
from pathlib import Path

from operator_ui.rack_records import COLUMNS, read_packets, read_samples
from operator_ui.target_records import route_proof
from sim.parameters import parameters

BASE = "results/replay-cameras/"
RESULTS = Path(__file__).resolve().parents[1] / "results"
CAMERAS = ("aisle", "overview", "detail")
STAGES = {"low_centered": "industrial/low.json", "raised_offset": "dock.json"}


def build(receipts):
    gallery = receipts.json(BASE + "industrial/gallery.json")
    if (gallery["schema"] != "loadwise-industrial-gallery/1" or gallery["mode"] != "RECORDED REPLAY"
            or sorted(shot["key"] for shot in gallery["shots"]) != sorted(CAMERAS)):
        raise ValueError("Unexpected industrial camera set")
    sources, tracks, shots = {}, {}, {}
    for shot in gallery["shots"]:
        key, profile = shot["key"], shot["profile"]
        if profile not in sources:
            stage = receipts.json(BASE + STAGES[profile])
            folder = RESULTS / "robot_motion" / (profile + "_adaptive")
            prefix = "results/robot_motion/" + folder.name + "/"
            mission = receipts.json(prefix + "mission.json")
            native = route_proof(RESULTS, folder, mission)
            if (not native or native["run_id"] != stage["run_id"] or
                    hashlib.sha256(receipts.raw(prefix + "native.json")).hexdigest() != stage["native_receipt_sha256"]):
                raise ValueError("No native authority behind warehouse capture")
            samples, _, _ = read_samples(folder, mission)
            states, commands = read_packets(folder / "packets.csv.gz", mission)
            raw = receipts.raw(prefix + "trace.csv")
            trace = {float(r["time_s"]): r for r in csv.DictReader(io.StringIO(raw.decode("ascii")))}
            sources[profile] = stage, trace, states, commands
            tracks[profile] = [[row[COLUMNS.index(k)] for k in ("time_s", "x_m", "y_m")] for row in samples]
        stage, trace, states, commands = sources[profile]
        if (shot["file"] != key + ".jpg" or shot["run_id"] != stage["run_id"] or shot["policy"] != "adaptive"
                or shot["stage_sha256"] != stage["stage_sha256"] or shot["pose_sha256"] != stage["source_files"]["poses.json.gz"]
                or shot["native_receipt_sha256"] != stage["native_receipt_sha256"]):
            raise ValueError(f"Source mismatch in warehouse camera {key}")
        picture = receipts.raw(BASE + "industrial/" + shot["file"])
        if hashlib.sha256(picture).hexdigest() != shot["sha256"]:
            raise ValueError(f"Changed warehouse capture: {key}")
        row = trace[shot["time_sim_s"]]
        active = row["reason"] not in ("HOST_EXPIRED", "HOST_REARM")
        command = commands[int(row["command_seq"])] if active else None
        state = states[int(command[4])] if active else None
        mass = parameters(profile)
        shots[key] = {"image": "data:image/jpeg;base64," + base64.b64encode(picture).decode("ascii"),
                      "profile": profile, "time": shot["time_sim_s"], "run": shot["run_id"],
                      "mass_kg": mass["mass_kg"], "com_z_m": mass["com_m"][2],
                      "authority": "QNX" if active else "HOST", "sequence": int(command[3]) if active else 0,
                      "source": int(command[4]) if active else 0, "reason": row["reason"],
                      "requested": float(state[16]) if active else float(row["nominal_mps"]),
                      "approved": float(command[8]) if active else 0, "speed": float(row["speed_mps"]),
                      "requested_curvature": float(state[20]) if active else float(row["requested_curvature_1pm"]),
                      "applied_curvature": float(row["curvature_1pm"]),
                      "position": [float(row["x_m"]), float(row["y_m"])], "resolution": shot["resolution"]}
    movie = gallery["movie"]
    editorial = receipts.json("results/editorial-cameras/receipt.json")
    overview = shots["overview"]
    stage = sources[overview["profile"]][0]
    command = editorial["command"]
    if (editorial["schema"] != "loadwise-editorial-cameras/1" or editorial["mode"] != "RECORDED REPLAY"
            or editorial["run_id"] != overview["run"] or editorial["time_sim_s"] != overview["time"]
            or command["sequence"] != overview["sequence"] or command["source_seq"] != overview["source"]
            or any(editorial[key] != stage[key] for key in ("stage_sha256", "source_files", "native_receipt_sha256"))):
        raise ValueError("Turn portrait and warehouse telemetry refer to different samples")
    turn, = [s for s in editorial["shots"] if s["key"] == "turn" and s["file"] == "turn.jpg"]
    picture = receipts.raw("results/editorial-cameras/turn.jpg")
    if hashlib.sha256(picture).hexdigest() != turn["sha256"]:
        raise ValueError("Turn portrait differs from its capture receipt")
    overview["hero"] = {"image": "data:image/jpeg;base64," + base64.b64encode(picture).decode("ascii"),
                        "resolution": turn["resolution"]}
    raw = receipts.raw(BASE + "industrial/Aisle-Run.mp4")
    if (movie["file"] != "Aisle-Run.mp4" or movie["run_id"] != shots["aisle"]["run"]
            or hashlib.sha256(raw).hexdigest() != movie["sha256"] or movie["resolution"] != [1920, 1080]):
        raise ValueError("Industrial movie source mismatch")
    film = "data:video/mp4;base64," + base64.b64encode(raw).decode("ascii")
    return {"movie": film, "shots": shots, "tracks": tracks, "record": receipts.record(BASE + "industrial/gallery.json")}
