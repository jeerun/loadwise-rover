"""Sample two QNX route threads alongside a separately paced Gazebo mission."""
import argparse
import contextlib
import csv
import ipaddress
import json
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gazebo_bridge.native_campaign import Service, Target, ensure, packet_timing, write_json
from runtime.target_proof import sha, utc
from scripts.provenance import source_sha256


def checked(command, **kwargs):
    try:
        return subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True,
                              timeout=30, **kwargs)
    except subprocess.SubprocessError as exc:
        # Commands contain a private SSH identity path and address.
        raise RuntimeError(f"{Path(command[0]).name} failed ({type(exc).__name__}, exit {getattr(exc, 'returncode', None)})") from None


@contextlib.contextmanager
def deploy(target, local):
    directory = "/tmp/lw-observe-" + secrets.token_hex(8)
    executable = directory + "/probe"
    checked(target.ssh("umask 077 && mkdir " + directory))
    try:
        scp = ["scp", "-q", "-B", *target.options, "-P", target.port]
        remote = target.destination + ":" + executable
        checked([*scp, str(local.resolve()), remote])
        checked(target.ssh("chmod 700 " + executable))
        with tempfile.TemporaryDirectory() as tmp:
            copy = Path(tmp) / "probe"
            checked([*scp, remote, str(copy)])
            ensure(sha(copy) == sha(local), "Guest observer byte digest differs")
        bad = subprocess.run(target.ssh(executable + " 1 1"), capture_output=True, timeout=5)
        ensure(bad.returncode == 2 and not bad.stdout, "Invalid PID guard failed")
        yield executable
    finally:
        checked(target.ssh("rm -f " + executable + " && rmdir " + directory))


class Observation:
    def __init__(self, target, executable, service, out):
        self.path = out / "threads.csv"
        self.proc = subprocess.Popen(target.ssh(f"exec {executable} {service.pid} {service.receiver}"),
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.phases = {name: threading.Event() for name in ("idle", "receiver_hold", "route")}
        def record():
            with self.path.open("wb") as stream:
                for line in self.proc.stdout:
                    stream.write(line)
                    parts = line.split(b",", 3)
                    if len(parts) == 4 and parts[2] == b"receiver":
                        phase = self.phases.get(parts[1].decode("ascii"))
                        if phase:
                            phase.set()
        self.reader = threading.Thread(target=record, daemon=True)
        self.reader.start()

    def mark(self, name, token=None):
        if token:
            self.proc.stdin.write(token)
            self.proc.stdin.flush()
        ensure(self.phases[name].wait(4), "Missing QNX observer phase " + name)

    def join(self, timeout):
        code = self.proc.wait(timeout=timeout)
        self.reader.join(timeout=2)
        ensure(not self.reader.is_alive(), "Observer output did not finish")
        return code

    def close(self):
        if self.proc.poll() is None:
            self.proc.terminate()
        self.join(5)
        self.proc.stdin.close()
        self.proc.stdout.close()


def trial(target, executable, scenario, out, inputs):
    from gazebo_bridge.network_mission import audit_capture, run
    from route_net.client import RouteLink
    out.mkdir()
    rid = "curve-" + secrets.token_hex(8)
    receipt = dict(schema="loadwise-route-thread-observer/1", run_id=rid, scenario=scenario, status="started",
                   started_utc=utc(), guest_identity=target.proof["guest_identity"], proof_run_id=target.proof["run_id"],
                   route_governord_sha256=target.expected, **inputs)
    service = observer = None
    try:
        service = Service(target, rid, "adaptive")
        service.ready_state()
        receipt.update(governor_pid=service.pid, receiver_pid=service.receiver, ready_line=service.ready)
        observer = Observation(target, executable, service, out)
        observer.mark("idle")
        time.sleep(0.75)
        observer.mark("receiver_hold", b"H")
        # A separate scoped fault driver holds only the receiver of this fresh service.
        # Arrange the resume in the same guest shell, even if its SSH connection ends.
        receiver = service.receiver
        checked(target.ssh(f"trap 'kill -CONT {receiver}' 0 1 2 15; kill -STOP {receiver} && sleep 1"))
        observer.mark("route", b"R")
        with RouteLink((target.guest, service.port), rid, "raised_offset", "adaptive") as link:
            passed = run(out, "raised_offset", "adaptive", scenario, link, None, "qnx-pulse", None, True,
                         terminate_native=service.stop if scenario == "producer-loss" else None)
        service.confirm()
        receipt.update(exit_line=service.exit_line, service_wait_status=service.exit_code,
                       observer_exit=observer.join(5))
        ensure(receipt["observer_exit"] == 0, "Observer failed to see both owned PIDs exit")
        mission = json.loads((out / "mission.json").read_bytes())
        audit = audit_capture(out, mission)
        ensure(mission["run_id"] == rid and mission["adapter"] == "qnx-pulse", "Trial identity mismatch")
        ensure(audit["complete_stream"] and audit["captured_stream_sha256_matches"] and
               audit["positive_target_samples_joined"] and not audit["mismatched_sample_ticks"], "LW2 attribution failed")
        receipt.update(packet_audit=audit, packet_timing=packet_timing(out / "packets.csv.gz"),
                       physical_checks=passed, artifacts={name: sha(out / name) for name in
                       ("threads.csv", "trace.csv", "mission.json", "packets.csv.gz", "world.sdf")})
        ensure(passed, "Gazebo integration checks failed")
        receipt["status"] = "passed"
    except Exception as exc:
        receipt.update(status="failed", error=type(exc).__name__ if isinstance(exc, subprocess.SubprocessError) else str(exc))
        raise
    finally:
        if service:
            service.close()
        if observer:
            observer.close()
        receipt["ended_utc"] = utc()
        write_json(out / "receipt.json", receipt)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("owner-config", "proof", "observer", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    owner = json.loads(args.owner_config.read_bytes())
    target = Target(argparse.Namespace(proof=args.proof, guest=ipaddress.IPv4Address(owner["guest"]),
                    user=owner["user"], ssh_port=int(owner.get("ssh_port", 22)), identity_file=Path(owner["identity_file"]),
                    known_hosts=Path(owner["known_hosts"])))
    target.verify()
    args.out.mkdir(parents=True, exist_ok=False)
    inputs = dict(proof_sha256=sha(args.proof), observer_sha256=sha(args.observer),
                  invalid_pid_exit=2, observer_policy="SCHED_RR priority 5", target_period_ms=37,
                  observer_source_sha256_lf=source_sha256(ROOT / "runtime/route_observer.cpp"),
                  runner_source_sha256_lf=source_sha256(Path(__file__)))
    with deploy(target, args.observer) as executable:
        for scenario in ("mission", "producer-loss"):
            trial(target, executable, scenario, args.out / scenario, inputs)
            print(scenario, "completed", flush=True)


if __name__ == "__main__":
    try:
        main()
    except subprocess.SubprocessError as exc:
        raise SystemExit("Native operation failed: " + type(exc).__name__) from None
