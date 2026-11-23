"""Verify and expose a measured pair of scheduled takeover runs for the replay viewer."""
import csv
import json
import math
from pathlib import Path

from operator_ui.robot_records import visual_shapes
from operator_ui.target_records import inside, proof_files, sha256, suite_facts


def checked(root, path):
    if not inside(root, path):
        raise ValueError("The takeover experiment archive is incomplete.")
    return path


def read(path):
    return json.loads(path.read_bytes())


def pair_record(results):
    path = checked(results, results/"takeover"/"pair.json")
    pair = read(path)
    if (pair.get("schema") != "loadwise-takeover-pair/1" or pair.get("profile") != "raised_offset" or
            pair.get("verified") is not True):
        raise ValueError("Expected a raised-offset takeover pair.")
    return path, pair


def member(results, side):
    path, pair = pair_record(results)
    if side == "middle" and pair.get("intervening"):
        summary = pair["intervening"][0]
    elif side in ("early","late"):
        summary = pair["earlier" if side == "early" else "later"]
    else:
        raise ValueError("Select a recorded takeover trial.")
    relative = Path(summary["directory"])
    folder = (path.parent/relative).resolve()
    if relative.is_absolute() or not any(folder.is_relative_to((results/name).resolve()) for name in ("takeover", "takeover-native")):
        raise ValueError("Trial directory is outside the takeover experiment.")
    mission = read(checked(folder, folder/"mission.json"))
    if (mission["schema"] != "loadwise-takeover-trial/1" or mission["profile"] != pair["profile"] or
            mission["policy"] != "nominal-to-adaptive" or mission["step_s"] != pair["physics_step_s"] or
            mission["control_step_s"] != pair["control_step_s"] or mission["poses"]["file"] != "poses.json.gz" or
            not math.isclose(mission["activation_tick"]*mission["control_step_s"],mission["activation_s"])):
        raise ValueError("Scheduled trial does not match its pair record.")
    if (sha256(folder/"mission.json") != summary["mission_sha256"] or mission["poses"]["sha256"] != summary["poses_sha256"] or
            any(mission[k] != summary[k] for k in ("outcome","activation_tick","activation_s","terminal_s","run_id",
                                                   "producer","profile","world_sha256","trace_sha256","commands_sha256"))):
        raise ValueError("The selected trial differs from its pair summary.")
    if (mission["producer"] == "qnx-lockstep" and
            sha256(checked(folder,folder/"native-session"/"native.json")) != summary["native"]["receipt_sha256"]):
        raise ValueError("The selected QNX receipt differs from its pair summary.")
    if side == "middle" and not pair["earlier"]["activation_tick"] < mission["activation_tick"] < pair["later"]["activation_tick"]:
        raise ValueError("The intervening trial is outside the selected interval.")
    return folder, mission


def pose_file(results, side):
    folder, mission = member(results,side)
    file = checked(folder,folder/"poses.json.gz")
    if sha256(file) != mission["poses"]["sha256"]:
        raise ValueError("Captured link poses failed their digest check.")
    return file


def checked_producer(results, folder, mission, digests):
    if mission["producer"] == "host-cpp-lockstep":
        return "Host C++ lockstep"
    if mission["producer"] != "qnx-lockstep":
        raise ValueError("Unrecognized takeover decision producer.")
    receipt = read(checked(folder,folder/"native-session"/"native.json"))
    transcript = checked(folder,folder/"native-session"/"interactions.jsonl.gz")
    audit = receipt["command_audit"]
    if (receipt["schema"] != "loadwise-takeover-native/1" or receipt["status"] != "passed" or
            receipt["run_id"] != mission["run_id"] or receipt["takeover_tick"] != mission["activation_tick"] or
            receipt["ssh_remote_exit"] != 0 or receipt["interactions_sha256"] != sha256(transcript) or
            receipt["physical_artifact_sha256"] != digests or audit["matched_all"] is not True or
            not 0 < mission["commands"] == receipt["response_count"] == audit["exact_matched_requests_and_replies"]):
        raise ValueError("QNX takeover receipt does not match the physical trial.")
    for _, digest, proof in proof_files(results):
        if digest != receipt["proof_sha256"]:
            continue
        facts = suite_facts(proof,"route_governor")
        if (facts and proof["run_id"] == receipt["proof_run_id"] and facts["revision"] == receipt["build_revision"]
                and facts["binary_sha256"] == receipt["route_governor_sha256"] and
                proof["guest_identity"] == receipt["guest_identity"]):
            return "QNX " + facts["release"] + " lockstep"
    raise ValueError("Missing matching QNX suite and route executable.")


def verify_trial(results,folder,mission,plan_file):
    digests = {name:sha256(checked(folder,folder/name)) for name in
               ("mission.json","world.sdf","trace.csv","commands.json.gz","poses.json.gz")}
    if (mission["plan_sha256"] != sha256(plan_file) or digests["world.sdf"] != mission["world_sha256"] or
            digests["trace.csv"] != mission["trace_sha256"] or digests["commands.json.gz"] != mission["commands_sha256"] or
            digests["poses.json.gz"] != mission["poses"]["sha256"]):
        raise ValueError("A recorded takeover artifact failed its digest check.")
    return checked_producer(results,folder,mission,digests)


def scene(results, side, plan_file, route):
    folder, mission = member(results,side)
    producer = verify_trial(results,folder,mission,plan_file)
    with (folder/"trace.csv").open(encoding="utf-8", newline="") as stream:
        trace = [dict(tick=int(row["tick"]),time_s=float(row["time_s"]),speed_mps=float(row["speed_mps"]),
                      roll_deg=float(row["roll_deg"]),policy=row["policy"]) for row in csv.DictReader(stream)]
    for tick, row in enumerate(trace):
        policy = "adaptive" if tick >= mission["activation_tick"] else "nominal"
        if (row["tick"] != tick or not math.isclose(row["time_s"],tick*mission["control_step_s"]) or
                row["policy"] != policy or not all(math.isfinite(row[k]) for k in ("speed_mps","roll_deg"))):
            raise ValueError("Trace timing or policy differs from the scheduled takeover.")
    if not trace or trace[-1]["time_s"] != mission["terminal_s"]:
        raise ValueError("Incomplete takeover control trace.")
    return dict(run_id=mission["run_id"],profile=mission["profile"],outcome=mission["outcome"],seconds=mission["terminal_s"],
                switch_s=mission["activation_s"],world_sha256=mission["world_sha256"],trace=trace,
                shapes=visual_shapes(folder/"world.sdf"),route=route,producer=mission["producer"],producer_label=producer)


def tested_times(results, plan_file, pair, early, late):
    """Display every sampled switch between the witnesses, with source attribution per result."""
    search = read(checked(results,plan_file.with_name("search.json")))
    if (search["schema"] != "loadwise-takeover-search/1" or search["plan_sha256"] != sha256(plan_file) or
            sha256(plan_file.with_name("search.json")) != pair["search_sha256"]):
        raise ValueError("The search belongs to a different experiment plan.")
    lower, upper = (pair[s]["activation_tick"] for s in ("earlier","later"))
    ticks = {}
    for row in search["trials"]:
        k = row["activation_tick"]
        if k is None or row["stage"] not in ("coarse","refinement") or not lower <= k <= upper:
            continue
        folder = plan_file.parent/row["directory"]
        mission = read(checked(plan_file.parent, folder/"mission.json"))
        if (mission["producer"] != "host-cpp-lockstep" or mission["world_sha256"] != early["world_sha256"] or
                mission["plan_sha256"] != search["plan_sha256"] or any(mission[key] != row[key] for key in
                ("run_id","outcome","terminal_s","activation_tick","activation_s","max_tilt_deg"))):
            raise ValueError("A search result does not match its host trial.")
        ticks[k] = dict(tick=k,time_s=mission["activation_s"],outcome=mission["outcome"],producer="host",
                        terminal_s=mission["terminal_s"],max_tilt_deg=mission["max_tilt_deg"])
    if lower not in ticks or upper not in ticks:
        raise ValueError("The search is missing an endpoint.")
    if early["producer"] == "qnx-lockstep":
        for k,scene_data in ((lower,early),(upper,late)):
            ticks[k].update(outcome=scene_data["outcome"],terminal_s=scene_data["seconds"],producer="native")
        # Additional native runs can corroborate individual search ticks inside the selected bracket.
        for summary in pair.get("intervening",[]):
            mission_file = plan_file.parent/summary["directory"]/"mission.json"
            mission = read(checked(results,mission_file))
            k = mission["activation_tick"]
            if (k not in ticks or not lower < k < upper or mission["producer"] != "qnx-lockstep" or
                    mission["world_sha256"] != early["world_sha256"]):
                continue
            if (sha256(mission_file) != summary["mission_sha256"] or
                    sha256(checked(results,mission_file.parent/"native-session"/"native.json")) != summary["native"]["receipt_sha256"]):
                raise ValueError("The intervening QNX trial differs from its pair descriptor.")
            verify_trial(results,mission_file.parent,mission,plan_file)
            current = ticks[k]
            if current["producer"] == "native" and current["outcome"] != mission["outcome"]:
                raise ValueError("Native repeat outcomes disagree for the intervening tick.")
            current.update(outcome=mission["outcome"],terminal_s=mission["terminal_s"],producer="native",
                           max_tilt_deg=mission["max_tilt_deg"],clearance_m=mission["terminal"]["clearance_m"],
                           speed_mps=mission["terminal"]["speed_mps"])
    return [ticks[k] for k in sorted(ticks)]


def manifest(results):
    path, pair = pair_record(results)
    plan_file = checked(results,path.with_name("plan.json"))
    plan = read(plan_file)
    route = read(checked(results,results/"route_v1"/pair["profile"]/"route.json"))["route"]
    early, late = (scene(results, side, plan_file, route) for side in ("early","late"))
    if (early["world_sha256"] != late["world_sha256"] or early["producer"] != late["producer"] or
            early["producer_label"] != late["producer_label"] or early["switch_s"] >= late["switch_s"] or
            plan["control_step_s"] != pair["control_step_s"] or plan["physics_step_s"] != pair["physics_step_s"]):
        raise ValueError("Trials are not a matched takeover pair.")
    prefix = pair["common_prefix"]
    matched = (prefix["verified"] is True and prefix["commands_exact"] is True and prefix["applied_control_exact"] is True and
               prefix["max_position_error_m"] <= 1e-8 and
               prefix["max_quaternion_angle_rad"] <= 1e-7 and prefix["physics_frames"] > 0)
    summary = (f'{prefix["decision_ticks"]} decision ticks and {prefix["physics_frames"]} whole-rover poses '
               'matched through the earlier switch.' if matched else
               'The shared approach did not meet all declared matching tolerances.')
    middle = None
    if early["producer"] == "qnx-lockstep" and pair.get("intervening"):
        middle = scene(results,"middle",plan_file,route)
        if middle["world_sha256"] != early["world_sha256"] or middle["producer_label"] != early["producer_label"]:
            raise ValueError("Intervening run is from a different world or producer.")
    sensitivity_file = path.parent/"sensitivity_1ms"/"sensitivity.json"
    sensitivity = None
    if inside(results,sensitivity_file):
        report = read(sensitivity_file)
        if report["schema"] != "loadwise-takeover-sensitivity/1" or sha256(sensitivity_file.with_name("plan.json")) != report["plan_sha256"]:
            raise ValueError("Invalid sensitivity archive.")
        trials = []
        for row in report["comparisons"]:
            trial_file = checked(results, sensitivity_file.parent/f'k{row["activation_tick"]:03d}'/"mission.json")
            if sha256(trial_file) != row["secondary_mission_sha256"]:
                raise ValueError("The 1 ms mission differs from its comparison record.")
            trials.append(dict(time_s=row["activation_s"],primary=row["primary_2ms"]["outcome"],
                               repeat=row["secondary_1ms"]["outcome"],tilt_deg=row["secondary_1ms"]["max_tilt_deg"]))
        sensitivity = dict(sha256=sha256(sensitivity_file),trials=trials)
    return dict(early=early,late=late,middle=middle,step_s=pair["physics_step_s"],control_s=pair["control_step_s"],
                delay_s=plan["decision_delay_s"],producer=early["producer"],producer_label=early["producer_label"],
                pair_sha256=sha256(path),common_prefix=prefix,prefix_matched=matched,prefix_text=summary,
                tested=tested_times(results,plan_file,pair,early,late),sensitivity=sensitivity)
