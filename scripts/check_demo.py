"""Verify the checked-in demonstration from a clone without QNX or Gazebo."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from operator_ui.target_records import plant_proof, route_proof, sha256
from sim.parameters import PROFILES
from gazebo_bridge.check_poses import audit as audit_poses


def read(path):
    return json.loads(path.read_bytes())


def require(ok, message):
    if not ok:
        raise ValueError(message)


def verify(results):
    suite = results / "qnx_native/trial04"
    proof = read(suite / "proof.json")
    log = results / "qnx_crossbuild/native-check-fix/compiler.txt"
    require(sha256(log) == proof["owner_build_log_sha256"], "Compiler transcript digest mismatch")
    require(proof["guest_roundtrip_sha256"] == proof["local_bundle_sha256"], "Deployment digest mismatch")
    for name in ("dock", "faults"):
        folder = suite / name
        integration = read(folder / "integration.json")
        require(plant_proof(results, folder, integration), f"{name}: proof/trace attribution failed")
        print(f"LW1 {name}: {len(integration['checks'])} verified checks")

    gate = read(results / "physics_setup/gate-check.json")["checks"]
    require(gate and all(outcome is True for outcome in gate.values()), "Physics gate failed")
    print(f"Physics: {len(gate)} recorded component checks")
    base = results / "qnx_curved"
    required = {(profile, policy, "mission") for profile in PROFILES
                for policy in ("nominal", "conservative", "adaptive")}
    required.add(("raised_offset", "adaptive", "producer-loss"))
    trials = read(base / "campaign.json")["trials"]
    require({(r["profile"], r["policy"], r["scenario"]) for r in trials} == required
            and len(trials) == len(required), "First comparison matrix is incomplete")

    folders = [base / r["directory"] for r in trials]
    blocks = results / "qnx_curved_replicates"
    plan = read(blocks / "plan.json")
    require(plan["base_campaign_sha256"] == sha256(base / "campaign.json"), "First-block digest mismatch")
    extras = [r for r in plan["order"] if r["block"] > 1]
    expected = {(i, p, policy) for i in (2, 3) for p in PROFILES for policy in ("conservative", "adaptive")}
    require(len(extras) == 12 and {(r["block"], r["profile"], r["policy"]) for r in extras} == expected,
            "Two complete additional governed blocks are required")
    folders.extend(blocks / r["directory"] for r in extras)
    seen = set()
    for folder in folders:
        record = read(folder / "mission.json")
        facts = route_proof(results, folder, record)
        require(facts, f"{folder.name}: invalid QNX identity, receipt or file digest")
        require(facts["run_id"] not in seen, f"{folder.name}: duplicate session")
        seen.add(facts["run_id"])
        require(all(record["torque_checks"].values()), f"{folder.name}: failed transport/actuation check")
        t = record["terminal"]
        outcome = ("docked" if record["completed"] else "rollover" if t["rollover"]
                   else "line crossing" if t["line_crossing"] else "incomplete")
        print(f"{folder.name}: {outcome}, {t['time_s']:.2f} sim s, {facts['joined']} joined samples")
    print(f"{len(seen)} unique LW2 receipts verified against the QNX deployment and saved artifacts")

    for attempt, expected_status in (("trial01", "failed"), ("trial02", "passed")):
        folder = results / "qnx_freeze" / attempt
        freeze = read(folder / "freeze.json")
        require(freeze["proof_sha256"] == sha256(suite / "proof.json")
                and freeze["route_governord_sha256"] == proof["guest_roundtrip_sha256"]["route_governord"]
                and freeze["uuid_and_guest_mac_matched"] and freeze["final_vm_state"] == "running",
                f"VM freeze {attempt}: target identity or recovery mismatch")
        for filename, field in (("packets.csv.gz","packets_sha256"), ("trace.csv","trace_sha256"),
                                ("pause_window.json","pause_window_sha256")):
            require(sha256(folder / filename) == freeze[field], f"VM freeze {attempt}: {filename} digest mismatch")
        checks = freeze["checks"]
        require(freeze["status"] == expected_status and len(checks) == 7, f"Unexpected freeze status for {attempt}")
        require(all(checks.values()) == (expected_status == "passed"), f"Recorded freeze verdict mismatch in {attempt}")
        print(f"VM freeze {attempt}: {sum(checks.values())}/{len(checks)}; guest restored")

    handoff = results / "onboarding/native-candidate"
    for name, digest in read(handoff / "hashes.json").items():
        item = (handoff / name).resolve()
        require(item.is_relative_to(handoff.resolve()) and sha256(item) == digest,
                f"Fresh-clone evidence digest mismatch: {name}")
    for name in ("dock", "faults"):
        folder = handoff / "target-session" / name
        require(plant_proof(results, folder, read(folder / "integration.json")),
                f"Fresh-clone LW1 {name} did not match the second deployment")
    folder = handoff / "live-native"
    mission = read(folder / "mission.json")
    facts = route_proof(results, folder, mission)
    require(facts and facts["revision"] == read(handoff / "summary.json")["revision"]
            and mission["completed"], "Fresh-clone route differs from the verified deployment")
    print(f"Fresh-clone QNX build, dock and faults verified; repeated Gazebo dock in {mission['terminal']['time_s']:.2f} sim s")

    motion = results / "robot_motion"
    counts = []
    worlds = {}
    for previous in read(motion / "pose-audit.json"):
        name = f"{previous['profile']}_{previous['policy']}"
        folder = motion / name
        measured = audit_poses(folder)
        for field in ("run_id", "physics_steps", "control_samples", "poses_sha256", "docked", "rollover"):
            require(measured[field] == previous[field], f"{name}: recorded {field} changed")
        require(route_proof(results, folder, read(folder / "mission.json")), f"{name}: native proof mismatch")
        worlds[name] = sha256(folder / "world.sdf")
        counts.append(measured["physics_steps"])
    require(len(counts) == 3 and worlds["raised_offset_adaptive"] == worlds["raised_offset_nominal"],
            "Expected three visual runs including an identical-world comparison")
    cad = read(results / "cad_step/roundtrip.json")
    require(set(cad["profiles"]) == {"empty", "low_centered", "raised_centered", "raised_offset"}, "Missing CAD profile")
    for profile, model in cad["profiles"].items():
        require(model["units"] == ["millimetre"] and sha256(ROOT / "cad/step" / model["file"]) == model["sha256"],
                f"{profile}: STEP geometry differs from the round-trip receipt")
    film = read(ROOT / "submission/LoadWise-Rover.json")
    require(sha256(ROOT / "submission/LoadWise-Rover.mp4") == film["sha256"]
            and float(film["probe"]["format"]["duration"]) < 180, "Submission movie digest or duration mismatch")
    require(film["evidence"]["live_terminal_sha256"] == sha256(motion / "live-terminal.json"),
            "Live terminal capture differs from the movie source")
    takeover = results / "takeover"
    require(film["preview"]["sha256"] == sha256(ROOT / "submission/takeover-preview.gif")
            and film["evidence"]["takeover_pair_sha256"] == sha256(takeover / "pair.json"),
            "Film or animated preview differs from the takeover experiment")
    offline = read(takeover / "offline-browser.json")
    require(offline["html_sha256"] == sha256(ROOT / "submission/Takeover-Replay.html")
            and offline["pair_sha256"] == film["evidence"]["takeover_pair_sha256"] and offline["http_requests"] == 0,
            "Offline judging experience differs from its browser verification")
    live = read(motion / "live-terminal.json")
    frames = motion / "live-terminal-frames"
    require(sha256(frames / "capture.json") == live["manifest_sha256"], "Live guest capture manifest mismatch")
    for name, digest in live["frame_sha256"].items():
        require(sha256(frames / name) == digest, f"Live guest recording frame changed: {name}")
    print(f"Verified {sum(counts):,} Gazebo pose frames, four STEP assemblies, native terminal and English film")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, default=ROOT / "results")
    args = parser.parse_args()
    try:
        verify(args.results.resolve())
    except (ValueError, TypeError, KeyError, OSError) as exc:
        sys.exit(f"Verification failed: {exc}")
