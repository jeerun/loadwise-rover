"""Run one loaded fall of the scout with guide members, backward or forward, commanded by the QNX governor.

The transport, the guest fixtures and the session are those of runtime/scout_qnx.py. The model and the
direction of the disturbing moment come from gazebo_bridge/scout_arm_trial.py.
"""
import argparse
import gzip
import json
import math
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from runtime.check_scout_arm import DIRECTIONS, NATIVE_STEPS, PLAN, POLICIES, PROOF, STUDY, retain_native, step_name, verify_native
from runtime.check_scout_qnx import SOURCES, exercise
from runtime.scout_qnx import Session, deploy
from runtime.takeover_qnx import live_target, safe_error
from runtime.target_proof import sha, utc
from scripts.provenance import source_sha256

ADAPTERS = ("runtime/scout_arm_qnx.py", "runtime/scout_qnx.py")


def run(args):
    binary = args.bundle / "scout_balance"
    build = json.loads((args.bundle / "scout-build.json").read_bytes())
    if (build["binary_sha256"] != sha(binary) or build["target"] != "gcc_ntox86_64" or "-ffp-contract=off" not in build["flags"]
            or build["source_lf_sha256"] != {name: source_sha256(ROOT / name) for name in SOURCES}):
        raise ValueError("Build receipt does not match the required QNX binary and sources")
    folder = (args.out or STUDY / "native" / args.direction / f"{args.mode}-{step_name(args.step)}").resolve()
    if folder.exists():
        raise FileExistsError("This trial already has a record: " + folder.name)
    target, _ = live_target(args.owner_config, args.proof)
    program, deployed = deploy(target, binary, build["binary_sha256"])
    guest = lambda arguments, data: subprocess.run(target.ssh("exec " + program + "".join(" " + a for a in arguments)),
                                                   input=data, capture_output=True, timeout=40)
    checks = exercise(guest, qnx=True)
    from gazebo_bridge.forklift_trial import write_json
    from gazebo_bridge.scout_arm_trial import run_arm
    folder.mkdir(parents=True)
    receipt = dict(schema="loadwise-scout-arm-native/1", status="started", started_utc=utc(), mode=args.mode, direction=args.direction,
                   step_s=args.step, build=build, interface="LWSCFG1/LWSCOUT1 synchronous SSH stdio; IEEE-754 bit patterns",
                   decision_owner="QNX x86_64: wheel torque, lever reference, fall, catch and upright decisions",
                   observation_owner="Gazebo host: poses, rates, travel schedule, hand and hinge servos, disturbance",
                   clocks=["Gazebo simulation steps", "host monotonic nanoseconds for the SSH round trip",
                           "guest ClockCycles for the message-passing exchange"],
                   proof_sha256=sha(args.proof), plan_sha256_lf=source_sha256(PLAN),
                   adapter_lf_sha256={name: source_sha256(ROOT / name) for name in ADAPTERS},
                   guest_identity=target.proof["guest_identity"], downloaded_guest_elf_sha256=deployed, guest_checks=checks)
    write_json(folder / "native.json", receipt)
    process = None
    try:
        process = subprocess.Popen(target.ssh("echo LWPROC1 $$ && exec " + program), stdin=subprocess.PIPE,
                                   stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        with gzip.open(folder / "exchange.jsonl.gz", "wt", encoding="ascii", newline="\n") as log:
            session = Session(process, log)
            started = re.fullmatch(r"LWPROC1 ([1-9][0-9]*)", session.receive())
            if not started:
                raise ValueError("Missing guest process number")
            companion = run_arm(folder / "motion", args.mode, args.step, args.direction, session, PLAN)
            stat = session.finish()
        times = sorted(session.roundtrips_ns)
        if companion is None or companion["status"] != "complete" or not int(stat["replies"]) == len(times) == companion["native_ticks"]:
            raise RuntimeError("The trial ended without a complete, fully answered recording")
        if session.ack["governor_process"] != int(started.group(1)):
            raise ValueError("The acknowledged governor is not the process the session started")
        kept, not_kept = retain_native(folder, args.raw)
        receipt.update(status="completed", finished_utc=utc(), session_id=companion["session_id"], samples=len(times),
                       configuration=session.config, acknowledgement=session.ack,
                       host_shadow=dict(law="unmodified CombinedPhysics.control on the same inputs", compared_ticks=companion["native_ticks"],
                                        equal_ticks=companion["native_ticks"], bitwise_equal_ticks=companion["bitwise_equal_ticks"]),
                       host_roundtrip_ms={key: round(times[math.ceil(q*len(times))-1]/1e6, 5) for key, q in (("p50", .5), ("p95", .95), ("max", 1))},
                       guest_message_passing_ns={key: int(stat["ipc_" + key + "_ns"]) for key in ("min", "mean", "max")},
                       guest_message_passing_samples=int(stat["ipc_samples"]), events=companion["events"],
                       artifact_sha256={name: sha(folder / name) for name in ("exchange.jsonl.gz", *kept)}, not_kept_sha256=not_kept)
        write_json(folder / "native.json", receipt)
        result = verify_native(folder)
        print(json.dumps({key: result[key] for key in ("native_replies", "replies_equal_to_host_law", "host_replay_replies", "events")}
                         | dict(mode=args.mode, direction=args.direction, step_s=args.step)))
    except Exception as error:
        receipt.update(status="failed", error=safe_error(error), finished_utc=utc())
        write_json(folder / "native.json", receipt)
        raise
    finally:
        if process and process.poll() is None:
            process.terminate()
            process.wait(timeout=5)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--owner-config", type=Path, required=True)
    parser.add_argument("--bundle", type=Path, default=ROOT / "build/gcc_ntox86_64")
    parser.add_argument("--proof", type=Path, default=PROOF)
    parser.add_argument("--mode", choices=POLICIES, required=True)
    parser.add_argument("--direction", choices=DIRECTIONS, required=True)
    parser.add_argument("--step", type=float, choices=NATIVE_STEPS, required=True)
    parser.add_argument("--out", type=Path, help="Default: the registered folder of this cell under results/scout-arm/native.")
    parser.add_argument("--raw", type=Path, default=ROOT / "build/scout-arm/raw", help="Where the raw solver packets go. They are not kept in the study.")
    options = parser.parse_args()
    try:
        run(options)
    except Exception as exc:
        sys.exit(safe_error(exc))
