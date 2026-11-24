"""Verify the recorded native recheck offline using the Python standard library."""
import hashlib
import itertools
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parent


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check(condition, context):
    if not condition:
        raise ValueError(context)


def main():
    for name, compiler in (("proof01", "compiler.txt"), ("proof02", "compiler-ipc.txt")):
        proof = read(ROOT / name / "proof.json")
        check(proof["status"] == proof["native_suite"] == "passed", name)
        check(proof["guest_identity"]["system"] == "QNX", "guest identity")
        check(proof["local_bundle_sha256"] == proof["guest_roundtrip_sha256"], "deployed files")
        check(digest(ROOT / compiler) == proof["owner_build_log_sha256"], compiler)
    checks = {s["step"]: s for s in proof["steps"]}
    for key in ("send_before_receive", "reply_after_receive"):
        check(checks[key]["exit"] == 0 and checks[key]["observations_match"], key)

    original_file = ROOT / "proof01/proof.json"
    original = read(original_file)
    route_elf = original["guest_roundtrip_sha256"]["route_governord"]
    check(route_elf == proof["guest_roundtrip_sha256"]["route_governord"], "controller across proof revisions")
    for trial in ("dock", "faults"):
        for name, expected in original[trial]["sha256"].items():
            check(digest(original_file.parent / trial / name) == expected, name)
    freeze = read(ROOT / "freeze01/freeze.json")
    check(freeze["proof_sha256"] == digest(original_file), "freeze proof")
    check(freeze["status"] == "passed" and freeze["final_vm_state"] == "running", "VM restoration")
    check(len(freeze["checks"]) == 7 and all(freeze["checks"].values()), "freeze predicates")
    for name, key in (("trace.csv", "trace"), ("packets.csv.gz", "packets"), ("pause_window.json", "pause_window")):
        check(digest(ROOT / "freeze01" / name) == freeze[key + "_sha256"], name)

    profiles = ("low_centered", "raised_centered", "raised_offset")
    policies = ("nominal", "conservative", "adaptive")
    expected = set(itertools.product(profiles, policies, ("mission",)))
    expected.add(("raised_offset", "adaptive", "producer-loss"))
    rows = read(ROOT / "route01/campaign.json")["trials"]
    check(len(rows) == len(expected), "campaign size")
    completed, rolled = 0, 0
    for row in rows:
        key = row["profile"], row["policy"], row["scenario"]
        expected.remove(key)
        folder = ROOT / "route01" / "_".join(key)
        check(folder.name == row["directory"] and row["returncode"] == 0, str(key))
        mission, native = read(folder / "mission.json"), read(folder / "native.json")
        check(native["status"] == "passed" and native["guest_binary_verified_this_trial"], folder.name)
        check(native["proof_sha256"] == digest(original_file) and native["route_governord_sha256"] == route_elf, "provenance")
        check(native["run_id"] == mission["run_id"], "run ID")
        for name, field in (("trace.csv", "trace"), ("packets.csv.gz", "wire"), ("world.sdf", "world"), ("mission.json", "mission")):
            check(digest(folder / name) == native[field + "_sha256"], str(folder / name))
        check(all(mission["torque_checks"].values()), "network and physical predicates")
        if key[-1] == "producer-loss":
            check(native["service_wait_status"] in (143, 271) and not mission["completed"], "producer loss")
        else:
            completed += mission["completed"]
            rolled += mission["terminal"]["rollover"]
    print(f"Verified 2 native proofs, both IPC stalls, dock/fault loops, VM pause and {len(rows)} Gazebo trials.")
    print(f"Nine ordinary missions: {completed} docked, {rolled} rolled over.")


if __name__ == "__main__":
    main()
