"""Exercise turn interlocks with injected observations, or replay a real QNX journal."""
import argparse
import gzip
import json
import math
from pathlib import Path
import subprocess

from runtime.shipping_loaded_turn import launch_context, registration
from runtime.shipping_pick import digest, require


def exchange(launch, world_sha, lines):
    data = "".join(line + "\n" for line in lines)
    result = subprocess.run(launch(world_sha), input=data, capture_output=True, text=True, timeout=45)
    return result.returncode, result.stdout.splitlines()


def exercise(owner=None):
    run = "turn-policy-check"
    _, reg = registration()
    model = next(m for m in reg["registrations"] if m["height"] == "high")
    signature = model["world_sha256"]
    launch, identity = launch_context(owner, run, signature)
    def observation(seq, t, speed, height, rate, demand=.65, curve=2/3):
        return f"LWLT1 {run} {signature} {seq} {t} {demand} {curve} {speed} {height} {rate}"

    obs = [observation(1, .02, 0, 2.8317, 0, 0, 0),
           observation(2, .04, .2, 2.80, 0),
           observation(3, .06, 0, 2.8, 0),
           observation(4, .08, 0, .468, -.18)]
    expected = [("STAND_BY", 0., 0., 2.8317), ("BRAKE_FOR_LOWER", 0., 0., 2.8),
                ("SET_TRAVEL_HEIGHT", 0., 0., .455), ("SET_TRAVEL_HEIGHT", 0., 0., .455)]
    # Nine steady readings followed by one unsettled reading never release.
    # Use the exact on-wire spelling which the first QNX build refused.
    for rate in ([0.] * 9 + [.06]) * 2 + [0.] * 10:
        seq = len(obs)+1
        obs.append(observation(seq, seq*.02, 0, .455, rate, "0.65000000000000002", "0.66666666666666663"))
        expected.append(("SET_TRAVEL_HEIGHT", 0., 0., .455))
    expected[-1] = ("ADMIT", .65, 2/3, .455)
    seq = len(obs)+1
    obs.append(observation(seq, seq*.02, .65, .455, 0, 0, 0))
    expected.append(("STOP", 0., 0., .455))
    obs.append(observation(seq+1, (seq+1)*.02, .4, 1.0, 0))
    expected.append(("BRAKE_FOR_LOWER", 0., 0., 1.0))
    code, outputs = exchange(launch, signature, obs)
    require(code == 0 and len(outputs) == len(obs)+2 and outputs[-1] == f"LWLT1 END {run} {len(obs)}",
            "Unexpected controlled transition transcript")
    for i, (line, (reason, speed, curve, height)) in enumerate(zip(outputs[1:], expected), 1):
        f = line.split()
        require(len(f) == 8 and f[:5] == ["LWLT1", "C", run, str(i), reason], "Wrong motion interlock: " + line)
        actual_speed, actual_curve, actual_height = map(float, f[5:])
        # BRAKE holds the height read from a decimal observation, which may
        # round one representable step differently on the two C++ libraries.
        target_matches = abs(actual_height-height) <= math.ulp(height) if reason == "BRAKE_FOR_LOWER" else actual_height == height
        require([actual_speed, actual_curve] == [speed, curve] and target_matches, "Wrong motion setpoint: " + line)
    probes = {
        "bad_digest": (obs[0].replace(signature, "0"*64), "IDENTITY_MISMATCH"),
        "wrong_run": (obs[0].replace(run, "another-run"), "IDENTITY_MISMATCH"),
        "out_of_order": (observation(2, .04, 0, .455, 0), "STALE_OBSERVATION"),
        "wrong_clock": (observation(1, .04, 0, .455, 0), "STALE_OBSERVATION"),
        "nonfinite": (observation(1, .02, 0, "nan", 0), "INVALID_OBSERVATION"),
        "speed_request_outside_test": (observation(1, .02, 0, .455, 0, .66), "INVALID_OBSERVATION"),
        "curvature_outside_test": (observation(1, .02, 0, .455, 0, .65, 2/3 + 1e-12), "INVALID_OBSERVATION"),
        "overlong_packet": ("X"*550, "INVALID_OBSERVATION"),
    }
    refusals = {}
    for name, (line, reason) in probes.items():
        rc, response = exchange(launch, signature, [line])
        require(rc == 3 and len(response) == 2, "Malformed packet continued: " + name)
        fields = response[-1].split()
        require(fields[:5] == ["LWLT1", "C", run, "1", reason] and list(map(float, fields[5:])) == [0., 0., 2.8317],
                "Invalid packet authorized movement: " + name)
        refusals[name] = dict(exit_code=rc, reply=response[-1])
    return dict(schema="loadwise-loaded-turn-policy-probes/1", scope="injected observations; no physics",
                authority=identity, cases=obs, replies=outputs, refused=refusals)


def replay(folder):
    native = json.loads((folder/"native.json").read_bytes())
    run, signature = native["run_id"], native["world_sha256"]
    require(native["mode"] == "QNX" and native["status"] == "complete" and native["pid"] > 1
            and native["guest_elf_sha256"] == native["build"]["elf_sha256"], "Incomplete native session")
    require(digest((folder/"world.sdf").read_bytes()) == signature, "Not the recorded world")
    _, current = registration()
    require(all(native["build"].get(k) == v for k,v in current.items()), "Native registry or policy changed")
    journal = json.loads(gzip.decompress((folder/"wire.json.gz").read_bytes()))
    require(len(journal) == current["samples"], "Truncated transfer journal")
    launch, _ = launch_context(None, run, signature)
    rc, output = exchange(launch, signature, [r["request"] for r in journal])
    require(rc == 0 and len(output) == len(journal)+2 and output[-1] == native["end"], "Host replay ended early")
    max_height_difference = 0.
    for seq, (row, line) in enumerate(zip(journal, output[1:]), 1):
        actual, recorded = line.split(), row["command"].split()
        require(row["seq"] == seq and actual[:5] == recorded[:5] and len(actual) == len(recorded) == 8,
                f"Host and native dispositions differ at {seq}")
        host_speed, host_curve, host_height = map(float, actual[5:])
        guest_speed, guest_curve, guest_height = map(float, recorded[5:])
        difference = abs(host_height - guest_height)
        allowed = math.ulp(host_height) if actual[4] == "BRAKE_FOR_LOWER" else 0.
        require(host_speed == guest_speed and host_curve == guest_curve and difference <= allowed,
                f"Host and native motion setpoints differ at {seq}")
        max_height_difference = max(max_height_difference, difference)
    return dict(run=run, samples=len(journal), world_sha256=signature, guest_elf_sha256=native["guest_elf_sha256"],
                largest_height_difference_m=max_height_difference)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--owner-config", type=Path, help="Run injected control probes on the verified guest")
    parser.add_argument("--replay", type=Path, nargs="+", help="Replay recorded native trials on the host")
    parser.add_argument("--out", type=Path, help="Write a new result file")
    args = parser.parse_args()
    if args.owner_config and args.replay:
        parser.error("Replay uses the host binary")
    report = [replay(f) for f in args.replay] if args.replay else exercise(args.owner_config)
    if args.out:
        with args.out.open("x", encoding="utf-8") as f:
            f.write(json.dumps(report, indent=2) + "\n")
    print("PASS", f"{len(report)} measured journals replayed" if args.replay else "control transitions + eight malformed input holds + world refusal")
