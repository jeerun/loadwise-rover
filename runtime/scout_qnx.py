"""Run one loaded fall-and-recovery trial with wheel torque and lever references issued on QNX."""
import argparse
import gzip
import json
import math
from pathlib import Path
import queue
import re
import secrets
import subprocess
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from runtime.check_scout_qnx import (CONFIG_FIELDS, SOURCES, bits, config_line, exercise, parse_command, sample_line, verify)
from runtime.takeover_qnx import live_target, safe_error
from runtime.target_proof import sha, utc
from scripts.provenance import source_sha256


class Session:
    """One request in flight. The physics does not advance until the guest has answered."""

    def __init__(self, process, log):
        self.process, self.log = process, log
        self.lines = queue.Queue()
        self.roundtrips_ns = []
        self.config = self.ack = self.stat = None

        def reader():
            for raw in process.stdout:
                self.lines.put(raw.decode("ascii").rstrip("\r\n"))
            self.lines.put(None)
        threading.Thread(target=reader, daemon=True).start()

    def receive(self):
        try:
            line = self.lines.get(timeout=4)
        except queue.Empty:
            raise TimeoutError("No scout reply from the guest within four wall-clock seconds") from None
        if line is None:
            raise RuntimeError("The guest scout governor closed before replying")
        return line

    def send(self, line):
        before = time.monotonic_ns()
        self.process.stdin.write(line.encode("ascii") + b"\n")
        self.process.stdin.flush()
        reply = self.receive()
        return reply, time.monotonic_ns() - before

    def configure(self, policy, values):
        if self.config is not None:
            raise RuntimeError("The scout governor accepts one configuration per session")
        request = config_line(policy, values)
        reply, _ = self.send(request)
        fields = reply.split(" ")
        if fields[:4] != ["LWSACK1", "21", "51", "neutrino-msg"]:
            raise ValueError("The guest did not acknowledge the registered scout configuration")
        detail = dict(item.split("=") for item in fields[4:])
        self.config = dict(policy=policy, request=request, values=dict(zip(CONFIG_FIELDS, values, strict=True)))
        self.ack = dict(reply=reply, rest_ticks=int(fields[1]), hold_ticks=int(fields[2]), transport=fields[3],
                        intake_process=int(detail["intake"]), governor_process=int(detail["governor"]),
                        reply_timeout_ms=int(detail["reply_timeout_ms"]))

    def decide(self, tick, values):
        if tick != len(self.roundtrips_ns) + 1:
            raise ValueError("Skipped or repeated control tick")
        request = sample_line(tick, values)
        reply, elapsed = self.send(request)
        if reply.startswith("LWSFAIL1"):
            raise RuntimeError("The guest reported a silent governor: " + reply)
        command = parse_command(reply)
        if command["tick"] != tick or not math.isfinite(command["wheel_torque_nm"]) or not math.isfinite(command["hinge_target_rad"]):
            raise ValueError("Unexpected scout command or tick")
        self.roundtrips_ns.append(elapsed)
        self.log.write(json.dumps(dict(tick=tick, request=request, reply=reply, host_roundtrip_ns=elapsed), separators=(",", ":")) + "\n")
        return command

    def finish(self):
        self.process.stdin.close()
        line = self.receive()
        if not line.startswith("LWSTAT1 "):
            raise ValueError("Missing scout session summary")
        self.stat = dict(item.split("=") for item in line.split(" ")[1:])
        if self.process.wait(timeout=6) != 0:
            raise RuntimeError("The guest scout governor exited unsuccessfully")
        return self.stat


def deploy(target, binary, expected):
    """Upload to a fresh guest directory, read the bytes back and compare digests before anything runs."""
    remote = "/tmp/scout-" + secrets.token_hex(8)
    subprocess.run(target.ssh("umask 077 && mkdir " + remote), capture_output=True, check=True, timeout=10)
    scp = ["scp", "-q", "-B", *target.options, "-P", target.port]
    destination = target.destination + ":" + remote + "/scout_balance"
    subprocess.run([*scp, str(binary.resolve()), destination], capture_output=True, check=True, timeout=30)
    with tempfile.TemporaryDirectory(prefix="lw-scout-") as scratch:
        local = Path(scratch) / "roundtrip"
        subprocess.run([*scp, destination, str(local)], capture_output=True, check=True, timeout=30)
        deployed = sha(local)
    if deployed != expected:
        raise ValueError("The round-tripped target executable differs from the build")
    program = remote + "/scout_balance"
    subprocess.run(target.ssh("chmod 700 " + program), capture_output=True, check=True, timeout=10)
    return program, deployed


def run(args):
    binary = args.bundle / "scout_balance"
    build = json.loads((args.bundle / "scout-build.json").read_bytes())
    if (build["binary_sha256"] != sha(binary) or build["target"] != "gcc_ntox86_64" or "-ffp-contract=off" not in build["flags"]
            or build["source_lf_sha256"] != {name: source_sha256(ROOT / name) for name in SOURCES}):
        raise ValueError("Build receipt does not match the required QNX binary and sources")
    target, _ = live_target(args.owner_config, args.proof)
    program, deployed = deploy(target, binary, build["binary_sha256"])
    guest = lambda arguments, data: subprocess.run(target.ssh("exec " + program + "".join(" " + a for a in arguments)),
                                                   input=data, capture_output=True, timeout=40)
    checks = exercise(guest, qnx=True)
    if args.checks_only:
        print(json.dumps(dict(guest_identity=target.proof["guest_identity"], downloaded_guest_elf_sha256=deployed, guest_checks=checks)))
        return
    from gazebo_bridge.forklift_trial import write_json
    from gazebo_bridge.scout_native_trial import run_native
    folder = args.out.resolve()
    folder.mkdir(parents=True, exist_ok=False)
    receipt = dict(schema="loadwise-scout-native/1", status="started", started_utc=utc(), mode=args.mode, step_s=args.step, build=build,
                   interface="LWSCFG1/LWSCOUT1 synchronous SSH stdio; IEEE-754 bit patterns",
                   decision_owner="QNX x86_64: wheel torque, lever reference, fall, catch and upright decisions",
                   observation_owner="Gazebo host: poses, rates, travel schedule, hand and hinge servos, disturbance",
                   clocks=["Gazebo simulation steps", "host monotonic nanoseconds for the SSH round trip",
                           "guest ClockCycles for the message-passing exchange"],
                   proof_sha256=sha(args.proof), adapter_lf_sha256=source_sha256(Path(__file__)),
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
            companion = run_native(folder / "motion", args.mode, args.step, session)
            stat = session.finish()
        times = sorted(session.roundtrips_ns)
        if companion is None or companion["status"] != "complete" or not int(stat["replies"]) == len(times) == companion["native_ticks"]:
            raise RuntimeError("The trial ended without a complete, fully answered recording")
        if session.ack["governor_process"] != int(started.group(1)):
            raise ValueError("The acknowledged governor is not the process the session started")
        assets = ["exchange.jsonl.gz", "motion/combined.json", *("motion/" + name for name in companion["artifact_sha256"])]
        receipt.update(status="completed", finished_utc=utc(), session_id=companion["session_id"], samples=len(times),
                       configuration=session.config, acknowledgement=session.ack,
                       host_shadow=dict(law="unmodified CombinedPhysics.control on the same inputs", compared_ticks=companion["native_ticks"],
                                        equal_ticks=companion["native_ticks"], bitwise_equal_ticks=companion["bitwise_equal_ticks"]),
                       host_roundtrip_ms={key: round(times[math.ceil(q*len(times))-1]/1e6, 5) for key, q in (("p50", .5), ("p95", .95), ("max", 1))},
                       guest_message_passing_ns={key: int(stat["ipc_" + key + "_ns"]) for key in ("min", "mean", "max")},
                       guest_message_passing_samples=int(stat["ipc_samples"]), events=companion["events"],
                       artifact_sha256={name: sha(folder / name) for name in assets})
        write_json(folder / "native.json", receipt)
        print(json.dumps(verify(folder, args.proof)))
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
    parser.add_argument("--proof", type=Path, default=ROOT / "results/qnx_native/trial04/proof.json")
    parser.add_argument("--mode", choices=["lever", "wheels"], default="lever")
    parser.add_argument("--step", type=float, choices=[.001, .002], default=.001)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--checks-only", action="store_true", help="Deploy, run the guest fixtures and stop before any trial.")
    options = parser.parse_args()
    if not options.checks_only and options.out is None:
        parser.error("--out is required for a trial")
    try:
        run(options)
    except Exception as exc:
        sys.exit(safe_error(exc))
