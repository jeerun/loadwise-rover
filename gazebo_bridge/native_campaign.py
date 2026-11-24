"""Replay the Gazebo route with a producer in a verified native QNX bundle."""
import argparse
import csv
import gzip
import ipaddress
import json
import math
import os
from pathlib import Path
import queue
import re
import secrets
import shlex
import subprocess
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from runtime.target_proof import sha, trusted_identity, utc
from sim.parameters import PROFILES
from scripts.provenance import source_sha256

POLICIES = ("nominal", "conservative", "adaptive")

# 'on -s' gives this noninteractive shell and its children a private process
# group. Job control stays off. No PID from a file or another login is signaled.
SUPERVISE = r"""
set +m
run=$2
cause=disconnect
trap 'cause=watchdog' TERM
./route_governord "$1" 0 "$run" "$3" </dev/null &
service=$!
printf 'LWOWN %s %s\n' "$run" "$service"
(sleep 50; kill -TERM 0) </dev/null &
IFS= read -r request || :
if [ "$request" = "STOP $run $service" ]; then cause=request; fi
trap '' TERM HUP INT
kill -TERM 0
wait "$service"
code=$?
printf 'LWEXIT %s %s %s %s\n' "$run" "$service" "$code" "$cause"
"""


def ensure(ok, message):
    if not ok:
        raise ValueError(message)


def write_json(path, data):
    stage = path.with_suffix(".tmp")
    stage.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    stage.replace(path)


def packet_timing(path, version="LW2"):
    received = {}
    duplicates = reordered = 0
    high = -1
    with gzip.open(path, "rt", encoding="ascii", newline="") as stream:
        for record in csv.DictReader(stream):
            parts = record["datagram_ascii"].split()
            if record["direction"] != "rx" or parts[:2] != [version, "C"]:
                continue
            seq = int(parts[3])
            if seq in received:
                duplicates += 1
                continue
            reordered += int(seq < high)
            high = max(high, seq)
            received[seq] = (int(parts[6]), 1000 * float(record["host_elapsed_s"]))
    sequences = sorted(received)
    pairs = [(received[a], received[b]) for a,b in zip(sequences, sequences[1:]) if b == a + 1]
    def period(index):
        spans = sorted(b[index] - a[index] for a,b in pairs)
        if not spans:
            return None
        return {name: spans[math.ceil(len(spans) * fraction) - 1]
                for name, fraction in (("p50", .5), ("p95", .95), ("max", 1))}
    missing = sequences[-1] - sequences[0] + 1 - len(sequences) if sequences else 0
    return dict(unique_commands=len(sequences), consecutive_pairs=len(pairs),
                missing_within_observed_sequence_range=missing, duplicate_packets=duplicates,
                out_of_order_packets=reordered, governor_elapsed_period_ms=period(0),
                host_arrival_period_ms=period(1), quantiles="nearest rank",
                scope="Consecutive received command sequence IDs; elapsed integer-ms producer stamps and host receipt clock")


class Target:
    def __init__(self, args):
        self.proof = json.loads(args.proof.read_bytes())
        proof = self.proof
        rid = proof.get("run_id", "")
        ensure(proof.get("schema") == "loadwise-target-proof/1" and proof.get("native_suite") == "passed"
               and proof.get("status") == "passed", "A passed native proof is required")
        ensure(re.fullmatch(r"lw-[0-9a-f]{16}", rid) and proof.get("remote_directory") == "/tmp/run-" + rid,
               "Proof does not name its unique deployed bundle")
        self.remote_directory = proof["remote_directory"]
        self.expected = proof["guest_roundtrip_sha256"]["route_governord"]
        ensure(re.fullmatch(r"[0-9a-f]{64}", self.expected) and self.expected == proof["local_bundle_sha256"]["route_governord"],
               "Native proof does not bind matching deployed and built route_governord bytes")
        self.guest = str(args.guest)
        ensure(re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.-]{0,31}", args.user), "Invalid SSH account name")
        ensure(1 <= args.ssh_port <= 65535, "Invalid SSH port")
        self.destination = args.user + "@" + self.guest
        self.port = str(args.ssh_port)
        ensure(args.identity_file.is_file() and args.known_hosts.is_file(), "SSH identity or known_hosts file unavailable")
        host_file = args.known_hosts.resolve().as_posix()
        ensure(not any(ch in host_file for ch in ('"', '\n', '\r', '\x00', '\\')) and "\x24{" not in host_file,
               "Unsupported known_hosts path")
        self.options = ["-F", os.devnull, "-i", str(args.identity_file.resolve()),
                        "-c", "aes256-ctr", "-o", "MACs=hmac-sha2-256-etm@openssh.com"]
        for option in ["StrictHostKeyChecking=yes", 'UserKnownHostsFile="' + host_file.replace("%", "%%") + '"',
                       "GlobalKnownHostsFile=none", "UpdateHostKeys=no", "BatchMode=yes", "IdentitiesOnly=yes",
                       "ForwardAgent=no", "ClearAllForwardings=yes", "PermitLocalCommand=no",
                       "ConnectTimeout=4", "ConnectionAttempts=1", "LogLevel=ERROR"]:
            self.options.extend(["-o", option])

    def ssh(self, command):
        return ["ssh", "-T", *self.options, "-p", self.port, self.destination, command]

    def diagnostics(self, governor, receiver):
        # The PIDs come from the matched, live READY and LWOWN records.
        command = (f"echo governor_threads; pidin -p {governor} threads; echo status=$?; "
                   f"echo receiver_threads; pidin -p {receiver} threads; echo status=$?; "
                   f"echo governor_timers; pidin -p {governor} timers; echo status=$?")
        try:
            diag = subprocess.run(self.ssh(command), capture_output=True, text=True, timeout=7)
            return dict(commands=command, stdout=diag.stdout, stderr=diag.stderr, ssh_exit=diag.returncode)
        except subprocess.TimeoutExpired:
            return dict(commands=command, error="Diagnostic capture exceeded seven seconds")

    def verify(self):
        cmd = "command -v on >/dev/null && uname -s && uname -r && uname -m && uname -p"
        identity = subprocess.run(self.ssh(cmd), capture_output=True, text=True, timeout=10, check=True)
        ensure(trusted_identity(identity.stdout, self.proof["expected_arch"]) == self.proof["guest_identity"],
               "Live guest uname differs from native proof")
        with tempfile.TemporaryDirectory(prefix="lw-native-") as temp:
            binary = Path(temp) / "route_governord"
            subprocess.run(["scp", "-q", "-B", *self.options, "-P", self.port,
                            self.destination + ":" + self.remote_directory + "/route_governord", "."],
                           cwd=temp, timeout=30, check=True)
            ensure(sha(binary) == self.expected, "Current guest route_governord bytes differ from proof")


class Service:
    def __init__(self, target, run_id, policy):
        self.run_id = run_id
        remote = ("cd " + target.remote_directory + " && exec on -s sh -c " + shlex.quote(SUPERVISE)
                  + " sh " + target.guest + " " + run_id + " " + policy)
        self.proc = subprocess.Popen(target.ssh(remote), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
                                     bufsize=1)
        # OpenSSH forwards stdin verbatim. Windows newline translation would
        # append a carriage return to the target shell's ownership challenge.
        self.proc.stdin.reconfigure(newline="\n")
        self.queue = queue.Queue()
        self.lines = []
        self.request_time = None
        self.exit_line = self.exit_time = self.ready = self.owner = None
        def read():
            for line in self.proc.stdout:
                now = time.monotonic()
                self.lines.append(line.rstrip())
                self.queue.put((line.rstrip(), now))
            self.queue.put((None, time.monotonic()))
        threading.Thread(target=read, daemon=True).start()

    def next(self, deadline):
        line, now = self.queue.get(timeout=max(0.01, deadline - time.monotonic()))
        ensure(line is not None, "Native SSH service closed: " + " | ".join(self.lines[-5:]))
        return line, now

    def ready_state(self):
        deadline = time.monotonic() + 10
        while self.ready is None or self.owner is None:
            line, _ = self.next(deadline)
            bits = line.split()
            if bits[:2] == ["LWOWN", self.run_id] and len(bits) == 3:
                self.owner = int(bits[2])
            m = re.fullmatch(r"READY ([0-9]+) " + self.run_id + r" qnx-pulse governor=([0-9]+) receiver=([0-9]+)", line)
            if m:
                self.port, self.pid, self.receiver = map(int, m.groups())
                self.ready = line
        ensure(self.owner == self.pid and self.receiver != self.pid and min(self.pid, self.receiver) > 1
               and 1 <= self.port <= 65535, "Owned service and native READY differ")

    def stop(self):
        ensure(self.request_time is None and self.ready and self.owner == self.pid, "Invalid native stop state")
        self.request_time = time.monotonic()
        self.proc.stdin.write(f"STOP {self.run_id} {self.pid}\n")
        self.proc.stdin.flush()
        return dict(kind="requested_native_route_governord_termination", pid=self.pid)

    def confirm(self):
        if self.request_time is None:
            self.stop()
        deadline = time.monotonic() + 8
        while self.exit_line is None:
            line, now = self.next(deadline)
            m = re.fullmatch(r"LWEXIT " + self.run_id + " " + str(self.pid) + r" ([0-9]+) request", line)
            if m:
                self.exit_code = int(m[1])
                ensure(self.exit_code in (143, 271), "Service wait did not report SIGTERM: " + line)
                self.exit_line, self.exit_time = line, now
        ensure(self.proc.wait(timeout=5) == 0, "Remote supervisor failed")

    def close(self):
        try:
            self.proc.stdin.close()
        except OSError:
            pass
        try:
            self.proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait(timeout=5)


def trial(args, target=None, model_id=None, step_s=0.002, build_proof=None, route=None):
    from gazebo_bridge.network_mission import audit_capture, run
    from route_net.client import EnduranceLink, RouteLink

    out = args.out
    out.mkdir(parents=True, exist_ok=False)
    target = target or Target(args)
    rid = "curve-" + secrets.token_hex(8)
    receipt = dict(schema="loadwise-native-route/1", status="in_progress", protocol="LW2", run_id=rid,
                   profile=args.profile, policy=args.policy, scenario=args.scenario, started_utc=utc(),
                   guest_identity=target.proof["guest_identity"], build_revision_declared=target.proof["build_revision_declared"],
                   proof_run_id=target.proof["run_id"], proof_sha256=sha(args.proof),
                   remote_directory=target.remote_directory, route_governord_sha256=target.expected,
                   launcher_source_sha256=source_sha256(Path(__file__)),
                   ssh_cipher_mac=["aes256-ctr", "hmac-sha2-256-etm@openssh.com"])
    native = out / "native.json"
    if model_id:
        from sim.parameters import parameters
        params = parameters(args.profile, model_id=model_id)
        receipt.update(schema="loadwise-endurance-native/1", protocol="LW3", model_id=model_id,
                       model_sha256=params["model_sha256"], build_revision_declared=build_proof["source_revision"],
                       deployment_sha256=sha(args.deployment), build_sources_sha256=build_proof["source_sha256"])
    if route:
        receipt.update(route_id=route["route_id"],route_sha256=route["route_sha256"])
    write_json(native, receipt)
    service = None
    try:
        target.verify()
        receipt["guest_binary_verified_this_trial"] = True
        service = Service(target, rid, args.policy)
        service.ready_state()
        receipt.update(ready_line=service.ready, governor_pid=service.pid, receiver_pid=service.receiver, port=service.port)
        receipt["pidin"] = target.diagnostics(service.pid, service.receiver)
        write_json(native, receipt)
        peer = (target.guest, service.port)
        frontend = (EnduranceLink(peer, rid, args.profile, args.policy, params) if model_id
                    else RouteLink(peer, rid, args.profile, args.policy))
        with frontend as link:
            passed = run(out, args.profile, args.policy, args.scenario, link, None, "qnx-pulse", None, True,
                         terminate_native=(service.stop if args.scenario == "producer-loss" else None),
                         capture_poses=args.capture_poses,model_id=model_id,step_s=step_s,route=route)
        service.confirm()
        receipt.update(exit_line=service.exit_line, service_wait_status=service.exit_code,
                       stop_request_to_exit_observed_ms=1000 * (service.exit_time - service.request_time))
        mission = json.loads((out / "mission.json").read_bytes())
        audit = audit_capture(out, mission)
        receipt.update(mission_sha256=sha(out/"mission.json"), trace_sha256=sha(out/"trace.csv"),
                       wire_sha256=sha(out/"packets.csv.gz"), world_sha256=sha(out/"world.sdf"), packet_audit=audit,
                       packet_timing=packet_timing(out/"packets.csv.gz",receipt["protocol"]))
        if args.capture_poses:
            receipt["poses_sha256"] = sha(out/"poses.json.gz")
            ensure(receipt["poses_sha256"] == mission["pose_capture"]["sha256"], "Pose capture digest mismatch")
        ensure(audit["complete_stream"] and audit["captured_stream_sha256_matches"] and
               audit["positive_target_samples_joined"] and not audit["mismatched_sample_ticks"], "Packet attribution failed")
        ensure(passed, "Mission integration checks failed; physical observations retained")
        receipt["status"] = "passed"
        return 0
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        reason = type(exc).__name__ + " in " + Path(str(exc.cmd[0])).name
        if isinstance(exc, subprocess.CalledProcessError):
            reason += " (exit " + str(exc.returncode) + ")"
        receipt.update(status="failed", error=reason)
        raise RuntimeError(reason) from None
    except Exception as exc:
        receipt.update(status="failed", error=str(exc) or type(exc).__name__)
        raise
    finally:
        if service:
            service.close()
            receipt["service_output"] = service.lines
        receipt["ended_utc"] = utc()
        write_json(native, receipt)


def write_campaign_report(folder):
    from gazebo_bridge.network_mission import report
    report(folder)
    rows = json.loads((folder/"summary.json").read_bytes())
    lines = ["", "## Native execution and observed cadence", "",
             "| Trial | Native receipt | Command pairs | Missing sequence IDs | Governor period p50 / p95 / max (ms) |",
             "|---|---|---:|---:|---|"]
    docked = {}
    for row in rows:
        trial_dir = folder/row["id"]
        receipt = json.loads((trial_dir/"native.json").read_bytes())
        timing = receipt.get("packet_timing", {})
        period = timing.get("governor_elapsed_period_ms") or {}
        nums = " / ".join(str(period.get(k, "—")) for k in ("p50","p95","max"))
        lines.append(f"| {row['id']} | [{receipt['status']}]({row['id']}/native.json) | "
                     f"{timing.get('consecutive_pairs', '—')} | {timing.get('missing_within_observed_sequence_range', '—')} | {nums} |")
        if row["outcome"] == "docked" and receipt["status"] == "passed" and receipt["scenario"] == "mission":
            docked[row["profile"],row["policy"]] = row["sim_s"]
    lines.extend(["", "Periods use consecutive received command IDs and the producer's elapsed clock. "
                  "They describe this virtual guest and transport capture. Gaps exclude unobserved sequence IDs "
                  "before the first and after the last received command. Each native receipt also gives host-arrival periods.", "",
                  "## Matched mission time", ""])
    for profile in PROFILES:
        fixed,adaptive = docked.get((profile,"conservative")),docked.get((profile,"adaptive"))
        if fixed is not None and adaptive is not None:
            lines.append(f"- {profile}. Fixed {fixed:.2f} s, adaptive {adaptive:.2f} s. "
                         f"Adaptive minus fixed {adaptive-fixed:+.2f} simulated seconds.")
        else:
            lines.append(f"- {profile}. A matched pair of verified dockings is unavailable in this campaign.")
    with (folder/"report.md").open("a", encoding="utf-8") as stream:
        stream.write("\n".join(lines) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--proof", type=Path, required=True)
    parser.add_argument("--guest", type=ipaddress.IPv4Address, required=True)
    parser.add_argument("--user", required=True)
    parser.add_argument("--ssh-port", type=int, default=22)
    parser.add_argument("--identity-file", type=Path, required=True)
    parser.add_argument("--known-hosts", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--profile", choices=PROFILES)
    parser.add_argument("--policy", choices=POLICIES)
    parser.add_argument("--include-loss", action="store_true", help="Append raised-offset adaptive native loss trial")
    parser.add_argument("--capture-poses", action="store_true", help="Retain all Gazebo world-link poses for replay")
    parser.add_argument("--loss-only", action="store_true", help="Run just a native loss trial (default raised-offset adaptive)")
    parser.add_argument("--trial", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--scenario", choices=("mission","producer-loss"), default="mission", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.trial:
        ensure(args.profile and args.policy, "Worker requires explicit profile and policy")
        return trial(args)
    Target(args)  # Reject malformed proof and paths before creating a campaign.
    args.out.mkdir(parents=True, exist_ok=False)
    (args.out/".gitattributes").write_bytes(b"* -text\n")
    cases = [] if args.loss_only else [(p, y, "mission") for p in (PROFILES if not args.profile else [args.profile])
                                       for y in (POLICIES if not args.policy else [args.policy])]
    if args.include_loss or args.loss_only:
        cases.append((args.profile or "raised_offset", args.policy or "adaptive", "producer-loss"))
    base = [sys.executable, str(Path(__file__).resolve()), "--trial", "--proof", str(args.proof.resolve()),
            "--guest", str(args.guest), "--user", args.user, "--ssh-port", str(args.ssh_port),
            "--identity-file", str(args.identity_file.resolve()), "--known-hosts", str(args.known_hosts.resolve())]
    if args.capture_poses:
        base.append("--capture-poses")
    results = []
    for profile, policy, scenario in cases:
        folder = args.out / ("_".join((profile, policy, scenario)))
        try:
            p = subprocess.run([*base, "--profile", profile, "--policy", policy, "--scenario", scenario,
                                "--out", str(folder.resolve())], timeout=90)
            code = p.returncode
        except subprocess.TimeoutExpired:
            code = "worker_timeout"
        results.append(dict(profile=profile, policy=policy, scenario=scenario, returncode=code, directory=folder.name))
        write_json(args.out / "campaign.json", dict(schema="loadwise-native-route-campaign/1", trials=results))
        # A transport failure would affect every subsequent case. Preserve and stop.
        if code and not (folder/"mission.json").is_file():
            break
    if any(args.out.glob("*/mission.json")):
        write_campaign_report(args.out)
    return 0 if len(results) == len(cases) and all(row["returncode"] == 0 for row in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
