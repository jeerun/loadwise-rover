"""Run a synchronous Gazebo takeover trial with the deployed QNX route CLI."""

import argparse
from collections import Counter
import gzip
import ipaddress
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
from gazebo_bridge.native_campaign import Target, write_json
from runtime.target_proof import sha, utc
from scripts.provenance import source_sha256


def live_target(owner_config, proof):
    owner = json.loads(owner_config.read_bytes())
    target = Target(argparse.Namespace(
        proof=proof, guest=ipaddress.IPv4Address(owner["guest"]), user=owner["user"],
        ssh_port=int(owner.get("ssh_port", 22)), identity_file=Path(owner["identity_file"]),
        known_hosts=Path(owner["known_hosts"])))
    target.verify()
    with tempfile.TemporaryDirectory(prefix="lw-takeover-") as tmp:
        subprocess.run(["scp", "-B", "-q", *target.options, "-P", target.port,
                        target.destination + ":" + target.remote_directory + "/route_governor", "."],
                       cwd=tmp, check=True, capture_output=True, timeout=30)
        digest = sha(Path(tmp) / "route_governor")
    if not digest == target.proof["guest_roundtrip_sha256"]["route_governor"] == target.proof["local_bundle_sha256"]["route_governor"]:
        raise ValueError("Deployed route CLI SHA-256 differs from the built and deployed bytes in the native proof")
    return target, digest


def safe_error(exc):
    if isinstance(exc, (subprocess.SubprocessError, OSError)):
        # An SSH command exception can include private paths and the endpoint.
        return type(exc).__name__ + " while accessing the configured native service"
    return str(exc) or type(exc).__name__


class NativeRoute:
    """One request in flight. A new physics interval requires two actual guest replies."""

    def __init__(self, owner_config, proof, out, run_id):
        self.owner_config, self.proof, self.out = owner_config, proof, out
        self.proc = self.stream = None
        self.responses = queue.Queue()
        self.counts = Counter()
        self.roundtrips = []
        self.receipt = dict(schema="loadwise-takeover-native/1", run_id=run_id, status="started",
                            started_utc=utc(), interface="LWROUTE1/LWSTEER1 synchronous SSH stdio",
                            transport="One verified QNX executable per trial; one outstanding request. "
                                      "The host waits for each reply before calculating finite actuation or advancing Gazebo.",
                            proof_sha256=sha(proof), adapter_sha256_lf=source_sha256(Path(__file__)))

    def save(self):
        write_json(self.out / "native.json", self.receipt)

    def __enter__(self):
        self.out.mkdir(parents=True, exist_ok=False)
        self.save()
        try:
            target, digest = live_target(self.owner_config, self.proof)
            sources = {name: source_sha256(ROOT / name) for name in
                       ("src/route_governor.cpp", "include/guardianlab/route_control.hpp")}
            if any(h != target.proof["checkout_source_sha256_lf"].get(name) for name, h in sources.items()):
                raise ValueError("Local route source differs from source bound to the deployed ELF")
            self.receipt.update(guest_identity=target.proof["guest_identity"],
                                build_revision=target.proof["build_revision_declared"],
                                proof_run_id=target.proof["run_id"], route_governor_sha256=digest,
                                route_source_sha256_lf=sources, remote_executable="./route_governor")
            self.proc = subprocess.Popen(target.ssh("cd " + target.remote_directory + " && exec ./route_governor"),
                                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            def read_responses():
                for line in self.proc.stdout:
                    self.responses.put(line)
                self.responses.put(None)
            threading.Thread(target=read_responses, daemon=True).start()
            self.stream = gzip.open(self.out / "interactions.jsonl.gz", "wt", encoding="ascii", newline="\n")
            self.save()
            return self
        except Exception as exc:
            self.__exit__(type(exc), exc, None)
            raise

    def exchange(self, line):
        fields = line.split()
        expected = {"LWROUTE1": 18, "LWSTEER1": 14}
        if (not line.isascii() or "\n" in line or "\r" in line or len(line) > 1024 or
                len(fields) < 2 or len(fields) != expected.get(fields[0]) or
                fields[1] not in {"nominal", "adaptive", "conservative"} or
                not all(math.isfinite(float(value)) for value in fields[2:])):
            raise ValueError("Malformed route request before native exchange")
        before = time.monotonic_ns()
        self.proc.stdin.write(line.encode("ascii") + b"\n")
        self.proc.stdin.flush()
        try:
            raw = self.responses.get(timeout=4)
        except queue.Empty:
            raise TimeoutError("No QNX route reply within four wall-clock seconds") from None
        if raw is None:
            raise RuntimeError("QNX route CLI closed before a response")
        reply = raw.decode("ascii").rstrip("\r\n")
        elapsed = (time.monotonic_ns() - before) / 1_000_000
        vals = reply.split()
        speed = fields[0] == "LWROUTE1"
        if (len(vals) != (5 if speed else 2) or
                not all(math.isfinite(float(v)) for v in vals[:3 if speed else 1]) or
                not re.fullmatch("[A-Z_]+", vals[3 if speed else 1]) or
                (speed and vals[4] not in {"0", "1"}) or "INVALID" in vals):
            raise ValueError("QNX route CLI rejected the observation")
        self.roundtrips.append(elapsed)
        self.counts[(fields[0], fields[1])] += 1
        self.stream.write(json.dumps(dict(index=len(self.roundtrips)-1, request=line, reply=reply,
                                          host_roundtrip_ms=round(elapsed, 5)), separators=(",", ":")) + "\n")
        return reply

    def bind_trial(self, folder):
        self.stream.close()
        self.receipt["physical_artifact_sha256"] = {
            name: sha(folder / name) for name in ("mission.json", "trace.csv", "commands.json.gz", "poses.json.gz", "world.sdf")}
        with gzip.open(folder / "commands.json.gz", "rt", encoding="ascii") as stream:
            physics = json.load(stream)
        with gzip.open(self.out / "interactions.jsonl.gz", "rt", encoding="ascii") as stream:
            observed = [json.loads(row) for row in stream]
        rows = physics["records"]
        if (physics["schema"] != "loadwise-takeover-commands/1" or physics["run_id"] != self.receipt["run_id"]
                or not len(rows) == len(observed) == len(self.roundtrips) or not rows or len(rows) % 2):
            raise ValueError("Physics run or record count differs from the native command stream")
        for index, (state, wire) in enumerate(zip(rows, observed)):
            expected = "LWSTEER1" if index % 2 else "LWROUTE1"
            if (wire["index"] != index or state["tick"] != index // 2 or
                    state["request"].split()[0] != expected or
                    any(state[k] != wire[k] for k in ("request", "reply"))):
                raise ValueError("Physics and independent native command records disagree at row " + str(index))
        self.receipt["command_audit"] = dict(
            matched_all=True, exact_matched_requests_and_replies=len(rows), control_ticks=len(rows)//2,
            control_order="LWROUTE1 then LWSTEER1 per tick, beginning tick 0")

    def __exit__(self, typ, exc, tb):
        if self.stream is not None:
            self.stream.close()
            self.receipt["interactions_sha256"] = sha(self.out / "interactions.jsonl.gz")
        if self.proc is not None:
            try:
                self.proc.stdin.close()
            except OSError:
                pass
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(timeout=5)
            self.proc.stdout.close()
            self.receipt["ssh_remote_exit"] = self.proc.returncode
        times = sorted(self.roundtrips)
        self.receipt.update(finished_utc=utc(), response_count=len(times),
                            response_counts={a+" "+b:n for (a,b),n in sorted(self.counts.items())})
        if times:
            self.receipt["host_roundtrip_ms"] = {k: round(times[math.ceil(q*len(times))-1], 5)
                                                 for k,q in (("p50",.5),("p95",.95),("max",1))}
        completed = exc is None and self.proc is not None and self.proc.returncode == 0 and bool(times)
        self.receipt["status"] = "passed" if completed else "failed"
        if exc is not None:
            self.receipt["error"] = safe_error(exc)
        self.save()
        if exc is None and not completed:
            raise RuntimeError("Native stream ended without successful replies and a clean remote exit")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--owner-config", required=True, type=Path)
    p.add_argument("--proof", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--tick", type=int, help="First 20 ms control tick for adaptive takeover (zero based)")
    mode.add_argument("--nominal", action="store_true", help="Use nominal control for the entire trial")
    mode.add_argument("--smoke", action="store_true", help="Exchange the six known route fixture requests")
    args = p.parse_args()
    if args.tick is not None and args.tick < 0:
        p.error("--tick must be nonnegative")
    args.out.mkdir(parents=True, exist_ok=False)
    rid = "takeover-" + secrets.token_hex(8)
    with NativeRoute(args.owner_config, args.proof, args.out / "native-session", rid) as native:
        native.receipt.update(takeover_tick=args.tick, scenario="route fixture" if args.smoke else "Gazebo takeover")
        if args.smoke:
            rows = (ROOT / "runtime/route_cases.txt").read_text(encoding="ascii").splitlines()
            if len(rows) != 6:
                raise ValueError("Unexpected fixture size")
            outputs = [native.exchange(row) for row in rows]
            if [out.split()[3] for out in outputs[:3]] != ["TURN"]*3:
                raise ValueError("Unexpected behavior in native speed fixtures")
        else:
            from gazebo_bridge.takeover_trial import run_trial
            run_trial(args.out, args.tick, native.exchange, producer="qnx-lockstep", run_id=rid)
            native.bind_trial(args.out)
    print(f"Native takeover session passed with {len(native.roundtrips)} guest replies.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(safe_error(exc), file=sys.stderr)
        sys.exit(1)
