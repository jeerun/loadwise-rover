"""Read receipt-backed producer identity for the operator console."""

import hashlib
import json
import re

from runtime.target_proof import trusted_identity, ProofFailure


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inside(root, path):
    return path.resolve().is_relative_to(root.resolve()) and path.is_file()


def proof_files(results):
    for file in sorted(results.rglob("proof.json"), reverse=True):
        if not inside(results, file):
            continue
        try:
            data = file.read_bytes()
            proof = json.loads(data)
            if proof.get("schema") == "loadwise-target-proof/1":
                yield file, hashlib.sha256(data).hexdigest(), proof
        except (ValueError, OSError, AttributeError):
            continue


def session_cards(results):
    cards = []
    program_steps = {"hello", "legacy_decisions", "starter_124_checks", "lw1_checks", "lw2_checks", "route_and_steering",
                     "reply_after_receive", "receiver_supervision", "dock_ready", "dock_service_log",
                     "faults_ready", "faults_service_log"}
    for file, digest, p in proof_files(results):
        try:
            identity = p.get("guest_identity")
            if identity:
                identity = trusted_identity("\n".join(identity[k] for k in ("system", "release", "machine", "processor")),
                                            p["expected_arch"])
            outputs = [{k: row[k] for k in ("step", "exit", "stdout", "stderr", "observations_match") if k in row}
                       for row in p["steps"] if row.get("step") in program_steps]
            cards.append(dict(id=file.relative_to(results).as_posix(), sha256=digest,
                              status=("incomplete" if p["status"] == "in_progress" and p.get("finished_utc") else p["status"]),
                              run_id=p["run_id"], started_utc=p["started_utc"],
                              failure=p.get("failure"), identity=identity, revision=p["build_revision_declared"],
                              outputs=outputs))
        except (KeyError, ValueError, TypeError, AttributeError, ProofFailure):
            continue
    return sorted(cards, key=lambda card: card["started_utc"], reverse=True)


def suite_facts(p, binary):
    if p["status"] != "passed" or p["native_suite"] != "passed":
        return None
    identity = p["guest_identity"]
    trusted_identity("\n".join(identity[k] for k in ("system", "release", "machine", "processor")), p["expected_arch"])
    steps = {row["step"]: row for row in p["steps"]}
    if not all(steps[name].get("observations_match") is True and steps[name].get("exit") == 0 for name in
               ("hello", "legacy_decisions", "lw1_checks", "lw2_checks", "route_and_steering",
                "reply_after_receive", "receiver_supervision")):
        return None
    deployed = p["guest_roundtrip_sha256"][binary]
    if (deployed != p["local_bundle_sha256"][binary] or not re.fullmatch(r"[0-9a-f]{64}", deployed) or
            not re.fullmatch(r"[0-9a-f]{40}", p["build_revision_declared"])):
        return None
    return dict(system=identity["system"], release=identity["release"], architecture=p["expected_arch"],
                adapter="qnx-pulse", binary_sha256=deployed, revision=p["build_revision_declared"],
                reply_probe=steps["reply_after_receive"]["stdout"].strip())


def ready_ids(line, run):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,30}", run):
        return None
    match = re.fullmatch(r"READY (\d+) " + re.escape(run) + r" qnx-pulse governor=(\d+) receiver=(\d+)", line.strip())
    if match:
        port, governor, receiver = map(int, match.groups())
        if 0 < port <= 65535 and governor > 0 and receiver > 0 and governor != receiver:
            return port, governor, receiver
    return None


def plant_proof(results, folder, mission):
    """Bind a native suite to the host's exact LW1 docking or link-fault bytes."""
    proof_file = folder.parent / "proof.json"
    name = folder.name
    if name not in ("dock", "faults") or mission.get("mode") != "external" or not inside(results, proof_file):
        return None
    try:
        p = json.loads(proof_file.read_text(encoding="utf-8"))
        run = mission["run_id"]
        expected_run = p["run_id"] + ("-f" if name == "faults" else "")
        if p["schema"] != "loadwise-target-proof/1" or expected_run != run:
            return None
        facts = suite_facts(p, "governord")
        steps = {row["step"]: row for row in p["steps"]}
        ready = steps[name + "_ready"]
        ids = ready_ids(ready["stdout"], run)
        if not facts or ready["exit"] != 0 or not ids:
            return None
        dock = p[name]
        if (facts["binary_sha256"] != dock["native_governord_sha256"] or
                steps["external_" + name]["exit"] != 0 or mission.get("trace") != "trace.csv" or
                dock.get("run_id", run) != run or
                (name == "dock" and (mission.get("scenario") != "mission" or mission.get("completed") is not True)) or
                (name == "faults" and (mission.get("scenario") != "faults" or
                                      dock.get("final_fault") != "host disconnect of external link")) or
                mission["checks"] != dock["checks"] or not mission["checks"] or
                not all(value is True for value in mission["checks"].values()) or
                dock["final_clearance_m"] != mission["final_clearance_m"]):
            return None
        for filename in ("integration.json", "trace.csv"):
            file = folder / filename
            if not inside(results, file) or sha256(file) != dock["sha256"][filename]:
                return None
        return dict(facts, run_id=run, trial=name, governor_pid=ids[1], receiver_pid=ids[2],
                    receipt=proof_file.relative_to(results).as_posix())
    except (KeyError, ValueError, TypeError, AttributeError, OSError, ProofFailure):
        return None


def matched_windows_dock(results, native):
    """Return the first repeatable Windows reference with equal longitudinal test inputs."""
    match_fields = ("scenario", "profile", "profile_version", "policy", "dt_s", "initial_state", "source_sha256")
    if not native.get("source_sha256") or any(k not in native for k in match_fields):
        return None
    for path in sorted(results.rglob("integration.json")):
        if not inside(results, path):
            continue
        try:
            ref = json.loads(path.read_text(encoding="utf-8"))
            if (ref.get("mode") != "host-loopback" or not ref.get("host_platform", "").startswith("Windows") or
                    any(ref.get(k) != native[k] for k in match_fields) or ref.get("trace") != "trace.csv" or
                    not inside(results, path.with_name("trace.csv"))):
                continue
            return dict(record=path.parent.relative_to(results).as_posix(), run_id=ref["run_id"],
                        clearance_m=ref["final_clearance_m"], completed=ref["completed"],
                        rejected=sum(ref["rejected_commands"].values()))
        except (ValueError, OSError, TypeError, AttributeError, KeyError):
            continue
    return None


def route_proof(results, folder, mission):
    """Bind an external LW2 run to its exact packet capture, physical trace and deployed guest binary."""
    receipt = folder / "native.json"
    if mission.get("execution") != "external-target" or not inside(results, receipt):
        return None
    try:
        r = json.loads(receipt.read_text(encoding="utf-8"))
        audit = r["packet_audit"]
        if ((r["schema"], r["status"], r["protocol"]) != ("loadwise-native-route/1", "passed", "LW2") or
                any(r[k] != mission[k] for k in ("run_id", "profile", "policy", "scenario")) or
                r.get("guest_binary_verified_this_trial") is not True or audit["run_id"] != r["run_id"] or
                audit["complete_stream"] is not True or audit["captured_stream_sha256_matches"] is not True or
                audit["mismatched_sample_ticks"] != [] or audit["positive_target_samples_joined"] <= 0 or
                r["world_sha256"] != mission["world_sha256"] or
                ready_ids(r["ready_line"], r["run_id"]) != (r["port"], r["governor_pid"], r["receiver_pid"]) or
                mission["wire_capture"]["file"] != "packets.csv.gz" or mission["wire_capture"]["omitted"] != 0 or
                mission["wire_capture"]["sha256"] != r["wire_sha256"] or mission["trace"] != "trace.csv"):
            return None
        for name, value in (("mission.json", r["mission_sha256"]), ("trace.csv", r["trace_sha256"]),
                            ("packets.csv.gz", r["wire_sha256"]), ("world.sdf", mission["world_sha256"])):
            file = folder / name
            if not inside(results, file) or sha256(file) != value:
                return None
        for file, digest, p in proof_files(results):
            if digest != r["proof_sha256"]:
                continue
            facts = suite_facts(p, "route_governord")
            if (not facts or p["run_id"] != r["proof_run_id"] or r["guest_identity"] != p["guest_identity"] or
                    r["build_revision_declared"] != facts["revision"] or r["route_governord_sha256"] != facts["binary_sha256"]):
                return None
            return dict(facts, run_id=r["run_id"], receipt=file.relative_to(results).as_posix(), receipt_sha256=digest,
                        governor_pid=r["governor_pid"], receiver_pid=r["receiver_pid"],
                        joined=audit["positive_target_samples_joined"], received_commands=audit["received_commands"])
    except (KeyError, ValueError, TypeError, AttributeError, OSError, ProofFailure):
        pass
    return None


def external_windows_label(folder, mission, results):
    """The external-attachment mode can also connect to a manually launched host producer."""
    path = folder / "external_launch.json"
    if not inside(results, path):
        return None
    try:
        launcher = json.loads(path.read_text(encoding="utf-8"))
        if (launcher["run_id"] == mission["run_id"] and launcher["native_os"].startswith("Windows ") and
                re.fullmatch(r"READY ([1-9][0-9]{0,4}) " + re.escape(mission["run_id"]) + r" host-poll",
                             launcher["ready"]) and re.fullmatch(r"[0-9a-f]{64}", launcher["binary_sha256"])):
            return "External Windows / host-poll"
    except (ValueError, KeyError, OSError, TypeError, AttributeError):
        pass
    return None
