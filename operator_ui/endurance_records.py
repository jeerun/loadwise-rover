"""Verify native receipts and join each applied command to its originating observation."""
import bisect
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET

from sim.endurance import MODEL_ID, model_sha256
from sim.factory_destinations import station

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "results/endurance-v2/native"
PROFILES = ("low_centered", "raised_centered", "raised_offset")
POLICIES = ("nominal", "conservative", "adaptive")
SAMPLE_FIELDS = ("time", "requested", "approved", "measured", "force", "reason", "source", "command",
                 "x", "y", "roll", "gap", "margin", "applied", "source_tick", "authority")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def packets(folder, mission):
    states, commands = {}, {}
    identity = [MODEL_ID, model_sha256()]
    with gzip.open(folder / "packets.csv.gz", "rt", encoding="ascii", newline="") as stream:
        for row in csv.DictReader(stream):
            fields = row["datagram_ascii"].split()
            require(fields[:1] == ["LW3"] and fields[2] == mission["run_id"], "Foreign session in wire capture")
            kind = fields[1]
            if kind in ("S", "C", "H"):
                require(fields[-2:] == identity, "Packet carries a different vehicle model")
            if (row["direction"], kind) == ("tx", "S"):
                require(fields[12] == mission["profile"], "Payload mismatch in observation")
                states[int(fields[3])] = fields
            if (row["direction"], kind) == ("rx", "C"):
                require(fields[16] == mission["policy"], "Policy mismatch in reply")
                seq = int(fields[3])
                require(seq not in commands or commands[seq] == fields, "Conflicting reply with reused sequence")
                commands[seq] = fields
    return states, commands


def source_shapes(path):
    rover = ET.parse(path).find(".//model[@name='rover']")
    shapes = []
    for link in rover.findall("link"):
        for collision in link.findall("collision"):
            element = collision.find("geometry")[0]
            shape = dict(link=link.get("name"), shape=element.tag,
                         pose=list(map(float, collision.findtext("pose", "0 0 0 0 0 0").split())))
            for dimension in ("size", "radius", "length"):
                value = element.findtext(dimension)
                if value is not None:
                    shape[dimension] = list(map(float, value.split())) if dimension == "size" else float(value)
            require(element.tag in ("box", "sphere", "cylinder"), "Unsupported geometry in archived world")
            shapes.append(shape)
    require(shapes, "Missing collision shapes on archived model")
    return shapes


def read_trial(folder):
    mission = json.loads((folder / "mission.json").read_bytes())
    native = json.loads((folder / "native.json").read_bytes())
    props = mission["profile_parameters"]
    require(props["model_id"] == MODEL_ID and props["model_sha256"] == model_sha256(), "Incompatible vehicle")
    require(native["run_id"] == mission["run_id"] and native["profile"] == mission["profile"]
            and native["policy"] == mission["policy"] and native["guest_identity"]["system"] == "QNX"
            and native["protocol"] == "LW3" and native["guest_binary_verified_this_trial"], "Native identity mismatch")
    deployment = json.loads((ARCHIVE.parent/"native-build.json").read_bytes())
    require(native["model_id"] == MODEL_ID and native["model_sha256"] == model_sha256()
            and native["route_governord_sha256"] == deployment["guest_roundtrip_sha256"]["route_governord"] == deployment["local_elf_sha256"]["route_governord"], "Governor and vehicle identity disagree")
    hashes = {}
    for name, key in (("mission.json", "mission_sha256"), ("trace.csv", "trace_sha256"),
                      ("poses.json.gz", "poses_sha256"), ("world.sdf", "world_sha256"), ("packets.csv.gz", "wire_sha256")):
        hashes[name] = digest(folder / name)
        require(hashes[name] == native[key], f"Native receipt disagrees with {folder.name}/{name}")
    hashes["native.json"] = digest(folder / "native.json")
    states, commands = packets(folder, mission)
    samples = []
    with (folder / "trace.csv").open(newline="", encoding="utf-8") as stream:
        for row in csv.DictReader(stream):
            seq, source = int(row["command_seq"]), int(row["source_seq"])
            reason = row["reason"]
            target = float(row["target_mps"])
            fallback = reason in ("HOST_EXPIRED", "HOST_REARM", "NO_COMMAND")
            if fallback:
                require(target == 0, "Host stop has a positive target")
                approved, requested, tick = None, float(row["nominal_mps"]), None
            else:
                command, state = commands[seq], states[source]
                require(command[4:6] == state[3:5] and command[9] == reason
                        and int(command[6]) == int(row["governor_elapsed_ms"]), "Actuation/source ID mismatch")
                requested, approved, tick = float(state[16]), float(command[8]), int(state[4])
                require(math.isclose(min(requested, approved), target, abs_tol=1e-8), "Applied target differs from native reply")
            vals = [float(row[key]) for key in ("time_s", "speed_mps", "force_n", "x_m", "y_m", "roll_deg", "max_wheel_gap_m", "margin_m")]
            require(all(map(math.isfinite, vals)), "Non-finite observation in trace")
            t, speed, force, x, y, roll, gap, margin = vals
            samples.append([t, requested, approved, speed, force, reason, source, seq, x, y, roll, gap, margin,
                            target, tick, "Host" if fallback else "QNX"])
    terminal = mission["terminal"]
    require(samples and samples[-1][0] == terminal["time_s"], "Incomplete trace")
    with gzip.open(folder / "poses.json.gz", "rt", encoding="utf-8") as stream:
        poses = json.load(stream)
    require(poses["run_id"] == mission["run_id"] and poses["world_sha256"] == hashes["world.sdf"],
            "Physical recording and trial differ")
    # Retain original world-space poses at control samples. Never interpolate between trials.
    frame_times = [f["time_s"] for f in poses["frames"]]
    pose_frames = []
    for sample in samples:
        i = bisect.bisect_right(frame_times, sample[0] + 1e-9) - 1
        require(i >= 0 and abs(sample[0] - frame_times[i]) <= mission["step_s"] + 1e-8, "No corresponding physics pose")
        pose_frames.append([frame_times[i], [[round(v, 7) for v in p] for p in poses["frames"][i]["poses"]]])
    outcome = ("Delivered" if terminal["complete"] else "Rollover" if terminal["rollover"]
               else "Stop line crossed" if terminal["line_crossing"] else "Stopped before dock"
               if mission["termination"] and abs(terminal["speed_mps"]) < 0.05 else "Incomplete")
    destination = "cell-a" if folder.parent.name == "near" else "cell-b"
    if destination == "cell-a":
        require(mission["route_id"] == destination and mission["route_sha256"] == station(destination)["route_sha256"],
                "Receiving station differs from recorded mission")
    return dict(key=folder.name, station=destination, run_id=mission["run_id"], profile=mission["profile"], policy=mission["policy"],
                step_s=mission["step_s"], scenario=mission["scenario"], outcome=outcome,
                delivery_s=terminal["time_s"] if terminal["complete"] else None, event_s=terminal["time_s"],
                properties=props, source=folder.relative_to(ROOT).as_posix(), revision=mission["reference_commit"],
                source_sha256=mission["source_sha256"], binary=native["route_governord_sha256"], guest=native["guest_identity"],
                hashes=hashes, samples=samples, poses=pose_frames, links=poses["link_order"], max_roll=mission["max_roll_deg"],
                max_gap=mission["max_wheel_gap_m"], expiry_ms=mission.get("expiry_after_stop_request_ms"), terminal=terminal,
                exit_line=native["exit_line"], termination=mission["termination"], checks=mission["torque_checks"],
                native_status=native["status"], governor_pid=native["governor_pid"],receiver_pid=native["receiver_pid"],
                timing=native["packet_timing"],packet_audit=native["packet_audit"],pidin=native["pidin"]["stdout"],
                ready=native["ready_line"])


def traffic_catalog():
    root = ARCHIVE.parent / "traffic"
    titles = {"rolling-pass":"Rolling pass", "hold-release":"Hold and release",
              "blocked-bay":"Occupied bay", "swapped-pass":"Swapped priority"}
    records = []
    for key,title in titles.items():
        folder = root / key
        trial = json.loads((folder/"trial.json").read_bytes())
        proof = json.loads((folder/"receipt.json").read_bytes())
        require(trial["model_sha256"] == model_sha256() == proof["model_sha256"]
                and trial["run_id"] == proof["run_id"] and proof["execution"] == "LIVE QNX"
                and proof["status"] == "passed" and proof["guest_identity"]["system"] == "QNX",
                "Missing native traffic receipt")
        for name,sha in trial["files"].items():
            require(digest(folder/name) == sha, "Traffic physical record changed")
        require(digest(folder/"exchange.ndjson.gz") == proof["exchange_sha256"], "Traffic exchange changed")
        rows = []
        permits = []
        with (folder/"trace.csv").open(encoding="utf8", newline="") as stream, gzip.open(folder/"exchange.ndjson.gz","rt") as wire:
            for seq, (row, exchange) in enumerate(zip(csv.DictReader(stream),wire,strict=True), 1):
                pair=json.loads(exchange)
                reply=pair["reply"].split()
                require(len(reply) == 15 and reply[:4] == ["LWTRAFFIC1","C",trial["run_id"],str(seq)]
                        and reply[-1] == trial["model_sha256"] and seq == int(row["seq"]) == pair["seq"]
                        and reply[11] == row["reason"],
                        "Physical traffic sample differs from QNX reply")
                fields=[float(row["time_s"])]
                permit = {"seq": seq, "reason": reply[11]}
                for index, vehicle in enumerate(("a","b")):
                    lane, hold = reply[4 + index], reply[6 + index]
                    cap = float(reply[9 + index])
                    require(lane in ("main", "bay") and hold in ("0", "1")
                            and row[vehicle+"_state"] == lane + ("-yield" if hold == "1" else "-through")
                            and math.isfinite(cap) and cap >= 0 and cap == float(row[vehicle+"_cap_mps"]),
                            "Carrier reservation or speed cap differs from QNX reply")
                    permit[vehicle+"_cap_mps"] = cap
                    fields.extend(float(row[vehicle+"_"+k]) for k in ("x_m","y_m","yaw_rad","speed_mps"))
                    fields.append(row[vehicle+"_state"])
                fields.append(float(row["clearance_m"]))
                require(all(math.isfinite(v) for v in fields if isinstance(v,float)), "Invalid traffic observation")
                rows.append(fields)
                permits.append(permit)
        require(len(rows) == trial["total_samples"] == proof["responses"], "Incomplete traffic series")
        xs=[r[k] for r in rows for k in (1,6)]
        ys=[r[k] for r in rows for k in (2,7)]
        outcome=(f"Both docked by {trial['makespan_s']:.2f} s." if trial["makespan_s"] is not None
                 else "The bay stayed blocked. Neither delivery completed.")
        records.append(dict(key=key,title=title,run_id=trial["run_id"],mode="Recorded QNX 8.0 arbitration / Gazebo",
                            rows=rows,permits=permits,bounds=[min(xs),max(xs),min(ys),max(ys)],summary=outcome,
                            closest_s=min(rows,key=lambda r:r[-1])[0],min_clearance_m=trial["min_clearance_m"],
                            makespan_s=trial["makespan_s"],receipt=folder.relative_to(ROOT).as_posix()+"/receipt.json"))
    return records


def load_catalog():
    folders = sorted(p.parent for root in (ARCHIVE, ARCHIVE.parent/"near", ARCHIVE.parent/"validation")
                     for p in root.glob("*/native.json"))
    trials = [read_trial(f) for f in folders]
    keys = [t["key"] for t in trials]
    require(len({t["run_id"] for t in trials}) == len(keys), "Run identity collision")
    for dest in ("cell-a","cell-b"):
        for profile in PROFILES:
            for policy in POLICIES:
                require(any(t["key"] == f"{profile}-{policy}" and t["station"] == dest for t in trials),
                        f"Missing independent trial: {dest}/{profile}/{policy}")
    require(any(t["termination"] and t["expiry_ms"] is not None for t in trials), "Missing moving producer-loss evidence")
    plan = ARCHIVE.parent / "native-plan.json"
    shapes = {p: source_shapes(ARCHIVE / (p + "-adaptive") / "world.sdf") for p in PROFILES}
    plan_data = json.loads(plan.read_bytes())
    fleet = json.loads((ROOT/"sim/factory_destinations.json").read_bytes())
    stops = {k: station(k) for k in fleet["stations"]}
    course = ROOT/"results/scout-floor-course"
    course_plan = json.loads((course/"plan.json").read_bytes())
    scout = json.loads((course/"audit.json").read_bytes())
    dispatch = json.loads((ROOT/course_plan["base"]).read_bytes())
    require(all(scout["runs"][k]["qualified_round_trip"] is True for k in ("obstacles-1ms","obstacles-2ms-repeat")),
            "Incomplete terrain trip evidence")
    course_info = dict(fixtures=course_plan["fixtures"],gap_m=dispatch["fixture"]["wall_gap_m"],
                       station_x_m=dispatch["trajectory"]["station_x_m"],source="results/scout-floor-course/audit.json",
                       sha256=digest(course/"audit.json"))
    from operator_ui.factory_workcells import scout_record, station_records
    return dict(handoffs=station_records(trials),model=MODEL_ID, model_sha256=model_sha256(), fields=SAMPLE_FIELDS, runs=trials, shapes=shapes,
                stations=stops,traffic=traffic_catalog(),deck_top_m=fleet["deck_top_m"],scout=scout_record(course,course_info),
                primary_step_s=plan_data["simulation"]["step_s"],
                lift_threshold_m=plan_data["failure"]["instability_observation_wheel_gap_m"], plan=plan.relative_to(ROOT).as_posix(),
                plan_sha256=digest(plan))
