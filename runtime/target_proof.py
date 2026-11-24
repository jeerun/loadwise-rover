"""Record a bounded native proof on one explicitly selected, trusted QNX 8 guest."""
import argparse
import hashlib
import ipaddress
import json
import math
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.provenance import source_sha256

ELFS = ("hello_qnx", "governor_cli", "protocol_checks", "route_checks", "route_governor",
        "reply_probe", "receiver_startup_probe", "governord", "route_governord")
ASSETS = ("route_cases.txt", "receiver_supervision_test.sh")
FILES = ELFS + ASSETS
ROUTE_REF = ROOT / "results/runtime-v1/route-cli-host-reference.txt"
SOURCE = ("runtime/build.py", "route_net/build.py", "scripts/host.py", "sim/parameters.py",
          "sim/profiles.json", "runtime/governord.cpp", "runtime/hello_qnx.cpp",
          "runtime/protocol_checks.cpp", "runtime/test_wire_decimal.hpp", "runtime/reply_probe.cpp", "runtime/session.hpp",
          "runtime/protocol.hpp", "route_net/checks.cpp", "route_net/law.hpp",
          "src/governor.cpp", "src/governor_cli.cpp", "src/route_governor.cpp",
          "include/guardianlab/governor.hpp", "include/guardianlab/route_control.hpp",
          "runtime/route_cases.txt", "runtime/receiver_supervision_test.sh")
ARCHES = {"x86_64": (62, {"x86_64", "amd64"}), "aarch64": (183, {"aarch64", "arm64", "aarch64le"})}
LEGACY = (
    ("0.2 20 1.2 18 30 200 .9 .12 .25 0 0 .18 30", "CLEAR"),
    ("0.2 .4 1.2 18 30 200 .9 .12 .25 0 0 .18 30", "LIMIT"),
    ("2 .4 1.2 18 30 200 .9 .12 .25 0 0 .18 30", "BRAKE"),
    ("0.2 20 1.2 18 30 200 .9 .12 .25 .2 0 .18 30", "STALE_SENSOR"),
    ("0.2 20 1.2 18 30 200 .9 .12 .25 0 .2 .18 30", "STALE_PLANNER"),
    ("bad", "INVALID"))


class ProofFailure(Exception):
    pass


def require(condition, reason):
    if not condition:
        raise ProofFailure(reason)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def utc():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def bundle_info(folder, arch, extra_elfs=()):
    result = {}
    for name in FILES + extra_elfs:
        path = folder / name
        require(path.is_file() and not path.is_symlink(), "missing_or_linked_bundle_file:" + name)
        if name not in ASSETS:
            with path.open("rb") as stream:
                header = stream.read(20)
            require(len(header) == 20 and header[:6] == b"\x7fELF\x02\x01" and
                    int.from_bytes(header[16:18], "little") in (2, 3) and
                    int.from_bytes(header[18:20], "little") == ARCHES[arch][0],
                    "incorrect_elf_class_or_arch:" + name)
        else:
            require(source_sha256(path) == source_sha256(ROOT / "runtime" / name),
                    "bundled_test_file_differs_from_checkout:" + name)
            if name.endswith(".sh"):
                require(b"\r" not in path.read_bytes(), "shell_fixture_requires_lf")
        result[name] = sha(path)
    return result


def trusted_identity(output, arch):
    parts = output.splitlines()
    require(len(parts) == 4 and parts[0] == "QNX", "target_os_is_not_verified_qnx")
    system, release, machine, processor = parts
    require(re.fullmatch(r"8\.[0-9]+(?:\.[0-9]+)*(?:[-+][A-Za-z0-9.-]+)?", release),
            "target_release_is_not_verified_8_x")
    require(all(re.fullmatch(r"[\w.-]{1,48}", v, re.ASCII) for v in (machine, processor)),
            "unexpected_uname_fields")
    family = processor.lower() if processor.lower() not in {"unknown", "generic"} else machine.lower()
    require(family in ARCHES[arch][1], "target_arch_mismatch")
    return dict(system=system, release=release, machine=machine, processor=processor)


def legacy_ok(text):
    rows = [line.split() for line in text.splitlines()]
    if len(rows) != len(LEGACY):
        return False
    for row, (_, reason) in zip(rows, LEGACY):
        if len(row) != 5 or row[-1] != reason:
            return False
        values = [float(cell) for cell in row[:-1]]
        if not all(math.isfinite(n) and n >= 0 for n in values):
            return False
        if (reason == "CLEAR" and abs(values[0] - 1.2) > 2 * math.ulp(1.2) or
                reason == "LIMIT" and not 0 < values[0] < 1.2 or
                reason not in {"CLEAR", "LIMIT"} and values[0] != 0):
            return False
        if reason != "INVALID" and not math.isclose(values[3], 200 / 48, abs_tol=1e-8):
            return False
    return True


def route_ok(text):
    actual = [line.split() for line in text.splitlines()]
    expected = [line.split() for line in ROUTE_REF.read_text().splitlines()]
    if len(actual) != len(expected) or len(expected) != 6:
        return False
    for idx, (row, ref) in enumerate(zip(actual, expected)):
        numeric = 3 if idx < 3 else 1
        if len(row) != len(ref) or row[numeric:] != ref[numeric:]:
            return False
        if not all(math.isclose(float(a), float(b), rel_tol=0, abs_tol=1e-8)
                   for a, b in zip(row[:numeric], ref[:numeric])):
            return False
    return True


def transport_reason(data):
    text = data.decode(errors="replace").lower()
    for token, reason in (("host key verification failed", "host_key_untrusted"),
                          ("host identification has changed", "host_key_changed"),
                          ("permission denied", "account_or_file_access_denied"),
                          ("connection refused", "connection_refused"),
                          ("timed out", "connection_timeout"),
                          ("subsystem request failed", "sftp_subsystem_unavailable")):
        if token in text:
            return reason
    return "remote_transfer_or_connection_failed"


def stall_ok(text, received):
    match = re.fullmatch(r"received_before_stall=([01]) send_rc=-1 errno=(\d+) ETIMEDOUT=\2 elapsed_ms=(\d+)", text)
    return bool(match and int(match[1]) == received and 80 <= int(match[3]) <= 500)


class Proof:
    def __init__(self, args):
        self.args = args
        self.run_id = "lw-" + secrets.token_hex(8)
        self.dir = "/tmp/run-" + self.run_id
        self.destination = args.user + "@" + str(args.guest)
        self.options = ["-F", os.devnull]
        for value in ("BatchMode=yes", "StrictHostKeyChecking=yes", "UpdateHostKeys=no",
                      "ForwardAgent=no", "ClearAllForwardings=yes", "PermitLocalCommand=no",
                      "ConnectTimeout=4", "ConnectionAttempts=1", "LogLevel=ERROR"):
            self.options += ["-o", value]
        if args.identity_file:
            self.options += ["-o", "IdentitiesOnly=yes", "-i", str(args.identity_file.resolve())]
        if args.qnx_ssh_sha2:
            self.options += ["-o", "Ciphers=aes256-ctr", "-o", "MACs=hmac-sha2-256-etm@openssh.com"]
        self.report = dict(schema="loadwise-target-proof/1", run_id=self.run_id, started_utc=utc(),
                           expected_arch=args.arch, build_revision_declared=args.source_revision,
                           remote_directory=self.dir, status="in_progress", steps=[])
        self.report["timing"] = {"guest_period_requested_ms": 20, "host_lease_ms": 100,
                                 "stale_threshold_ms": 180, "reply_probe_requested_ms": 100,
                                 "reply_probe_guest_acceptance_ms": [80, 500],
                                 "scope": "Observed virtual guest intervals; host elapsed times include transport."}
        if args.qnx_ssh_sha2:
            self.report["ssh_cipher_mac"] = ["aes256-ctr", "hmac-sha2-256-etm@openssh.com"]

    def save(self):
        path = self.args.out / "proof.tmp"
        path.write_text(json.dumps(self.report, indent=2) + "\n", encoding="utf-8")
        path.replace(self.args.out / "proof.json")

    def ssh(self, command):
        return ["ssh", "-T", *self.options, "-p", str(self.args.ssh_port), self.destination, command]

    def configure_trust(self):
        path = self.args.known_hosts
        if path is None:
            return
        require(path.is_file() and path.stat().st_size > 0, "specified_known_hosts_file_missing_or_empty")
        path = path.resolve()
        name = path.as_posix()
        require(not any(c in name for c in ('"', "\n", "\r", "\x00", "\\")) and "${" not in name,
                "known_hosts_filename_not_supported_by_openssh_config")
        require(shutil.which("ssh-keygen"), "host_missing_ssh-keygen")
        guest = str(self.args.guest)
        selector = guest if self.args.ssh_port == 22 else "[" + guest + "]:" + str(self.args.ssh_port)
        self.launch("validate_supplied_known_hosts_entry", ["ssh-keygen", "-l", "-F", selector, "-f", str(path)],
                    remote=False)
        # Quoting belongs to OpenSSH's own config parser. %% represents a literal percent
        # in the path. Disable global fallback so both SSH and SCP use this image's pin.
        self.options += ["-o", 'UserKnownHostsFile="' + name.replace("%", "%%") + '"',
                         "-o", "GlobalKnownHostsFile=none", "-o", "VerifyHostKeyDNS=no"]
        self.report["host_key_source"] = "owner_supplied_endpoint_pin"

    def launch(self, name, argv, *, timeout=10, data=None, cwd=None, output=False, remote=True,
               accept_failure=False):
        """Record controlled target program output only. SSH/SCP errors can identify a private account."""
        start = time.monotonic()
        row = {"step": name, "host_timeout_s": timeout}
        self.report["steps"].append(row)
        self.save()
        try:
            proc = subprocess.run(argv, input=data if data is not None else b"", capture_output=True,
                                  timeout=timeout, cwd=cwd)
        except subprocess.TimeoutExpired as exc:
            row["status"] = "host_timeout"
            raise ProofFailure(name + ":host_timeout") from exc
        finally:
            row["host_elapsed_s"] = round(time.monotonic() - start, 4)
            self.save()
        row["exit"] = proc.returncode
        transport_error = remote and (proc.returncode == 255 or
                                      name in ("upload", "download_verify") and proc.returncode != 0)
        if transport_error:
            row["transport_error"] = transport_reason(proc.stderr)
        if output and not transport_error:
            for field, raw in (("stdout", proc.stdout), ("stderr", proc.stderr)):
                value = raw[:8192].decode("utf-8", errors="replace")
                value = value.replace(self.destination, "<guest>").replace(str(self.args.guest), "<guest-ip>")
                value = value.replace(str(ROOT), "<checkout>").replace(str(Path.home()), "<home>")
                value = value.replace("/home/" + self.args.user + "/", "<guest-home>/")
                row[field] = "".join(ch for ch in value if ch in "\n\t" or ch.isprintable())
            row["output_truncated"] = max(len(proc.stdout), len(proc.stderr)) > 8192
        self.save()
        if not accept_failure:
            require(proc.returncode == 0, name + ":" + row.get("transport_error", "nonzero_exit"))
        return proc.stdout.decode(errors="replace").strip()

    def in_run(self, cmd):
        return self.ssh("cd " + self.dir + " && " + cmd)

    def test(self, name, command, predicate, *, data=None, timeout=10):
        command = self.report["target_watchdog"] + " -k 2 " + command
        self.report.setdefault("guest_test_commands", {})[name] = command
        text = self.launch(name, self.in_run(command), data=data, timeout=timeout, output=True)
        try:
            ok = bool(predicate(text))
        except (ValueError, OverflowError):
            ok = False
        self.report["steps"][-1]["observations_match"] = ok
        self.save()
        require(ok, name + ":output_did_not_match")

    def deploy(self):
        a = self.args
        self.configure_trust()
        if a.identity_file:
            require(a.identity_file.is_file(), "specified_openssh_identity_file_missing")
        extra = ("governor_tests",) if a.starter_suite else ()
        sources = SOURCE + (("tests/governor_tests.cpp",) if a.starter_suite else ())
        hashes = bundle_info(a.bundle, a.arch, extra)
        self.report["local_bundle_sha256"] = hashes
        self.report["checkout_source_sha256_lf"] = {p: source_sha256(ROOT / p) for p in sources}
        self.report["runner_sha256_lf"] = source_sha256(Path(__file__))
        self.report["route_reference_sha256_lf"] = source_sha256(ROUTE_REF)
        if a.build_log:
            require(a.build_log.is_file(), "specified_build_transcript_missing")
            self.report["owner_build_log_sha256"] = sha(a.build_log)
        for tool in ("ssh", "scp", "git"):
            require(shutil.which(tool), "host_missing_" + tool)
        rev = self.launch("source_revision", ["git", "rev-parse", "--verify", a.source_revision + "^{commit}"],
                          cwd=ROOT, remote=False)
        require(rev == a.source_revision, "source_revision_unavailable")
        tracked = self.launch("source_inventory",
                              ["git", "ls-tree", "-r", "--name-only", a.source_revision, "--", *sources],
                              cwd=ROOT, remote=False)
        require(set(tracked.splitlines()) == set(sources), "required_build_sources_missing_at_revision")
        self.launch("build_sources_match_declared_revision",
                    ["git", "diff", "--quiet", a.source_revision, "--", *sources], cwd=ROOT, remote=False)
        identity = self.launch("guest_identity", self.ssh("uname -s && uname -r && uname -m && uname -p"))
        self.report["guest_identity"] = trusted_identity(identity, a.arch)
        self.save()
        watchdog = self.launch("verify_target_watchdog", self.ssh(
            "if timeout -k 1 2 true >/dev/null 2>&1; then echo timeout; "
            "elif toybox timeout -k 1 2 true >/dev/null 2>&1; then echo 'toybox timeout'; else exit 1; fi"))
        require(watchdog in {"timeout", "toybox timeout"}, "unverified_target_watchdog")
        self.report["target_watchdog"] = watchdog
        self.launch("create_unique_directory", self.ssh("umask 077 && mkdir " + self.dir))
        scp = ["scp", "-B", "-q", *self.options, "-P", str(a.ssh_port)]
        self.launch("upload", [*scp, *("./" + n for n in hashes), self.destination + ":" + self.dir + "/"],
                    cwd=a.bundle, timeout=90)
        # Round-trip with SFTP so target utilities and hash-output formats need not match the host.
        with tempfile.TemporaryDirectory(prefix="lw-proof-") as temp:
            self.launch("download_verify", [*scp, *(self.destination + ":" + self.dir + "/" + n
                                                    for n in hashes), "."], cwd=temp, timeout=90)
            received = {n: sha(Path(temp) / n) for n in hashes}
        self.report["guest_roundtrip_sha256"] = received
        self.save()
        require(received == hashes, "deployed_bytes_do_not_match_bundle")
        self.launch("permissions", self.in_run("chmod 700 " + " ".join(ELFS + extra)))

    def suite(self):
        identity = self.report["guest_identity"]
        self.test("hello", "4 ./hello_qnx",
                  lambda t: t == "Hello QNX: sysname=QNX release={release} machine={machine}".format(**identity))
        stdin = "\n".join(line for line, _ in LEGACY) + "\n"
        self.report["legacy_stdin"] = stdin.splitlines()
        self.test("legacy_decisions", "5 ./governor_cli adaptive", legacy_ok, data=stdin.encode())
        if self.args.starter_suite:
            self.test("starter_124_checks", "5 ./governor_tests",
                      lambda t: t == "C++ governor: 124 checks passed (host only).")
        self.test("lw1_checks", "5 ./protocol_checks", lambda t: t == "32 protocol checks passed")
        self.test("lw2_checks", "5 ./route_checks", lambda t: t == "39 LW2 checks passed")
        self.test("route_and_steering", "5 ./route_governor < route_cases.txt", route_ok)
        self.test("send_before_receive", "5 ./reply_probe --before-receive", lambda t: stall_ok(t, False))
        self.test("reply_after_receive", "5 ./reply_probe", lambda t: stall_ok(t, True))
        try:
            self.test("receiver_supervision", "22 sh receiver_supervision_test.sh supervision",
                      lambda t: "PASS: startup failure suppressed READY" in t, timeout=28)
        finally:
            for name in ("startup", "running"):
                self.launch("receiver_" + name + "_log", self.in_run("cat supervision/" + name + ".log"),
                            output=True, accept_failure=True)

    def plant(self, name):
        faults = name == "faults"
        scenario = "faults" if faults else "mission"
        run_id = self.run_id + "-f" if faults else self.run_id
        service_log = name + ".log"
        # A foreground target-side watchdog bounds service lifetime if host connectivity is lost.
        service = self.in_run("umask 077 && exec " + self.report["target_watchdog"] +
                              " -k 2 24 ./governord " + str(self.args.guest) +
                              " 0 " + run_id + " adaptive >" + service_log + " 2>&1")
        with subprocess.Popen(service, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL) as daemon:
            try:
                line = self.launch(name + "_ready", self.in_run(
                    "i=0; while [ \"$i\" -lt 6 ]; do if [ -f " + service_log + " ] && grep '^READY ' " + service_log + "; "
                    "then exit 0; fi; i=$((i+1)); sleep 1; done; exit 1"), timeout=12, output=True)
                ready = re.fullmatch(r"READY (\d+) " + run_id + r" qnx-pulse governor=(\d+) receiver=(\d+)", line)
                require(ready and 0 < int(ready[1]) <= 65535 and ready[2] != ready[3], name + ":invalid_qnx_ready")
                self.launch("external_" + name, [sys.executable, str(ROOT / "runtime/integration.py"),
                            "--remote", str(self.args.guest) + ":" + ready[1], "--run-id", run_id,
                            "--scenario", scenario, "--out", str(self.args.out / name)],
                            cwd=ROOT, timeout=18, remote=False, accept_failure=True)
                host_exit = self.report["steps"][-1]["exit"]
                folder = self.args.out / name
                report = json.loads((folder / "integration.json").read_text())
                require(report["mode"] == "external" and report["run_id"] == run_id and
                        report["scenario"] == scenario, name + ":uncorrelated_run")
                record = {"run_id": run_id, "checks": report["checks"], "final_clearance_m": report["final_clearance_m"],
                          "native_governord_sha256": self.report["guest_roundtrip_sha256"]["governord"],
                          "sha256": {f: sha(folder / f) for f in ("integration.json", "trace.csv")}}
                self.report[name] = record
                if faults:
                    # The remote producer remains alive while the host deliberately disconnects its link.
                    record["final_fault"] = "host disconnect of external link"
                    events = {event["tick"]: event for event in report["events"]}
                    require(events.get(115, {}).get("exit_code") is not None and
                            events.get(325, {}).get("event") == "disconnect external governor link at host",
                            "faults:missing_termination_or_link_disconnect_evidence")
                else:
                    require(report["completed"] is True, "dock:incomplete")
                require(host_exit == 0 and report["checks"] and all(report["checks"].values()),
                        name + ":host_predicate_failed")
            finally:
                try:
                    self.report[name + "_service_ssh_exit"] = daemon.wait(timeout=32)
                except subprocess.TimeoutExpired:
                    daemon.kill()
                    daemon.wait()
                    raise ProofFailure(name + ":target_watchdog_exit_unobserved") from None
                self.launch(name + "_service_log", self.in_run("cat " + service_log), output=True, accept_failure=True)
        require(self.report[name + "_service_ssh_exit"] in (124, 137, 143),
                name + ":unexpected_watchdog_exit")

    def run(self):
        self.save()
        try:
            self.deploy()
            self.suite()
            self.report["native_suite"] = "passed"
            if self.args.dock:
                self.plant("dock")
            if self.args.faults:
                self.plant("faults")
            self.report["status"] = "passed"
        except KeyboardInterrupt:
            self.report["status"] = "interrupted"
            self.report["failure"] = "host_interrupted"
        except (OSError, ProofFailure, ValueError, KeyError) as exc:
            self.report["status"] = "failed"
            self.report["failure"] = str(exc) if isinstance(exc, ProofFailure) else type(exc).__name__
        except Exception as exc:
            self.report["status"] = "failed"
            self.report["failure"] = "unexpected_host_" + type(exc).__name__
            raise
        finally:
            self.report["finished_utc"] = utc()
            self.save()
        return self.report["status"] == "passed"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--guest", required=True, type=ipaddress.IPv4Address)
    parser.add_argument("--user", required=True)
    parser.add_argument("--arch", required=True, choices=ARCHES)
    parser.add_argument("--bundle", required=True, type=Path)
    parser.add_argument("--source-revision", required=True, help="full Git commit used for this build")
    parser.add_argument("--build-log", type=Path, help="optional owner-retained compiler transcript to hash")
    parser.add_argument("--ssh-port", type=int, default=22)
    parser.add_argument("--identity-file", type=Path, help="optional existing OpenSSH identity path")
    parser.add_argument("--known-hosts", type=Path, help="optional per-image known_hosts with a verified entry for this IP and port")
    parser.add_argument("--qnx-ssh-sha2", action="store_true",
                        help="use AES-256-CTR with HMAC-SHA2-256-ETM for this guest's SSH and SCP")
    parser.add_argument("--out", required=True, type=Path, help="new receipt directory")
    parser.add_argument("--dock", action="store_true", help="also run ordinary external LW1 finite-plant docking")
    parser.add_argument("--faults", action="store_true", help="run a separate external LW1 fault trial with host link disconnect")
    parser.add_argument("--starter-suite", action="store_true", help="also deploy and run the original 124-check governor_tests ELF")
    args = parser.parse_args()
    if (not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.-]{0,63}", args.user) or
            not re.fullmatch(r"[0-9a-f]{40}", args.source_revision) or not 1 <= args.ssh_port <= 65535 or
            args.guest.is_multicast or args.guest.is_unspecified or str(args.guest) == "255.255.255.255"):
        parser.error("supply a unicast IPv4 address, valid login, full lowercase Git revision and valid SSH port")
    args.out = args.out.resolve()
    try:
        args.out.mkdir(parents=True, exist_ok=False)
    except OSError:
        parser.error("--out must be a new writable directory")
    proof = Proof(args)
    ok = proof.run()
    print(proof.report["status"], proof.report.get("failure", ""), "proof.json")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
