"""SSH access, deployment and a persistent shell on the QNX guest for the LWFC runner (runtime/lwfc/run_shift.py).

The guest address, account, SSH port, identity file and known_hosts file come only from the owner's local
configuration (the JSON used by runtime/takeover_qnx.py live_target: guest, user, ssh_port, identity_file,
known_hosts). The address is never printed or written to a result file; text captured from the guest is passed
through redact() before it is stored. The SSH options are those of gazebo_bridge.native_campaign.Target.

deploy() copies each LWFC binary under its real name into a fresh /tmp/lwfc-<run>/ (umask 077), copies every one
back and compares SHA-256 digests before anything runs, then makes them executable for the owner only.
Python 3.12 standard library only. It has been used against the QNX 8.0 guest for the development pilots listed in
results/lwfc/plan.json.
"""
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import queue
import re
import subprocess
import sys
import tempfile
import threading
import time

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))
from runtime.lwfc import contract  # noqa: E402

_ACCOUNT = re.compile(r"[A-Za-z_][A-Za-z0-9_.-]{0,31}")
# An IPv4 address, also when a port follows with a dot (QNX pidin/netstat print "a.b.c.d.port").
_IPV4 = re.compile(r"(?<![0-9.])(?:[0-9]{1,3}\.){3}[0-9]{1,3}(?![0-9])")
# Full eight-group form, or a compressed form with "::" (clock times such as 21:12:00 never contain "::").
_IPV6 = re.compile(r"(?<![0-9A-Fa-f:])(?:(?:[0-9A-Fa-f]{1,4}:){7}[0-9A-Fa-f]{1,4}|(?:[0-9A-Fa-f]{1,4}:){1,6}:(?:[0-9A-Fa-f]{1,4}:){0,5}[0-9A-Fa-f]{1,4}|::(?:[0-9A-Fa-f]{1,4}:){0,6}[0-9A-Fa-f]{1,4})(?![0-9A-Fa-f:])")
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def redact(text):
    """Remove IPv4/IPv6 addresses and e-mail addresses from captured guest text."""
    text = _IPV4.sub("<ipv4>", text)
    text = _IPV6.sub("<ipv6>", text)
    return _EMAIL.sub("<email>", text)


def has_address(text):
    """True when the text holds an IPv4/IPv6 or e-mail address (it would have to be redacted before recording)."""
    return redact(text) != text


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def safe_error(exc):
    """An error description without the endpoint (SSH and OS errors can quote it)."""
    if isinstance(exc, (subprocess.SubprocessError, OSError)):
        return type(exc).__name__ + " while accessing the configured QNX guest"
    return redact(str(exc)) or type(exc).__name__


class Guest:
    def __init__(self, owner_config):
        owner = json.loads(Path(owner_config).read_bytes())
        self.address = str(ipaddress.IPv4Address(owner["guest"]))
        user = owner["user"]
        if not _ACCOUNT.fullmatch(user):
            raise ValueError("invalid SSH account name in the owner configuration")
        self.port = int(owner.get("ssh_port", 22))
        if not 1 <= self.port <= 65535:
            raise ValueError("invalid SSH port in the owner configuration")
        identity, known = Path(owner["identity_file"]), Path(owner["known_hosts"])
        if not (identity.is_file() and known.is_file()):
            raise ValueError("SSH identity or known_hosts file named by the owner configuration is unavailable")
        host_file = known.resolve().as_posix()
        if any(ch in host_file for ch in ('"', "\n", "\r", "\x00", "\\")) or "${" in host_file:
            raise ValueError("unsupported known_hosts path")
        self.destination = user + "@" + self.address
        self.options = ["-F", os.devnull, "-i", str(identity.resolve()), "-c", "aes256-ctr", "-o", "MACs=hmac-sha2-256-etm@openssh.com"]
        for option in ["StrictHostKeyChecking=yes", 'UserKnownHostsFile="' + host_file.replace("%", "%%") + '"',
                       "GlobalKnownHostsFile=none", "UpdateHostKeys=no", "BatchMode=yes", "IdentitiesOnly=yes",
                       "ForwardAgent=no", "ClearAllForwardings=yes", "PermitLocalCommand=no",
                       "ConnectTimeout=4", "ConnectionAttempts=1", "ServerAliveInterval=5", "LogLevel=ERROR"]:
            self.options += ["-o", option]

    def ssh(self, command):
        return ["ssh", "-T", *self.options, "-p", str(self.port), self.destination, command]

    def run(self, command, timeout=20, check=True):
        r = subprocess.run(self.ssh(command), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
        if check and r.returncode != 0:
            raise RuntimeError("guest command failed with exit %d: %s" % (r.returncode, redact(command)))
        return r

    def _scp(self, source, destination, timeout=60):
        subprocess.run(["scp", "-q", "-B", *self.options, "-P", str(self.port), source, destination],
                       capture_output=True, check=True, timeout=timeout)

    def put(self, local, remote):
        self._scp(str(Path(local).resolve()), self.destination + ":" + remote)

    def get(self, remote, local):
        self._scp(self.destination + ":" + remote, str(Path(local).resolve()))

    def identity(self):
        """uname of the guest; a run is labelled QNX 8.0 only when the guest says so."""
        out = self.run("uname -s && uname -r && uname -m", timeout=15).stdout.split()
        if len(out) != 3 or out[0] != contract.GUEST_SYSTEM:
            raise ValueError("the configured guest does not identify as QNX")
        if not (out[1] == contract.GUEST_RELEASE_PREFIX or out[1].startswith(contract.GUEST_RELEASE_PREFIX + ".")):
            raise ValueError("the configured guest is QNX %s, not QNX %s" % (redact(out[1]), contract.GUEST_RELEASE_PREFIX))
        return dict(system=out[0], release=out[1], machine=out[2])

    def deploy(self, bundle, names, run_id):
        """Copy each binary into /tmp/lwfc-<run>/ under its own name, read every one back and compare digests."""
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,47}", run_id):
            raise ValueError("run id must be lower-case letters, digits and '-'")
        remote = contract.REMOTE_DIR.format(run=run_id)
        local = {name: sha256(Path(bundle) / name) for name in names}
        self.run("umask 077 && mkdir " + remote, timeout=15)
        for name in names:
            self.put(Path(bundle) / name, remote + "/" + name)
        back = {}
        with tempfile.TemporaryDirectory(prefix="lwfc-roundtrip-") as scratch:
            for name in names:
                target = Path(scratch) / name
                self.get(remote + "/" + name, target)
                back[name] = sha256(target)
        if back != local:
            raise ValueError("a round-tripped LWFC binary differs from the build")
        self.run("chmod 700 " + " ".join(remote + "/" + n for n in names), timeout=15)
        return remote, {name: dict(local_sha256=local[name], guest_roundtrip_sha256=back[name]) for name in names}


class Stream:
    """A long-running guest command whose stdout lines are timestamped on arrival (host monotonic ns)."""

    def __init__(self, guest, command, stdin=True):
        self.proc = subprocess.Popen(guest.ssh(command), stdin=subprocess.PIPE if stdin else subprocess.DEVNULL,
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        self.lines = queue.Queue()
        self.captured = []

        def read():
            for raw in self.proc.stdout:
                ns = time.monotonic_ns()
                line = redact(raw.decode("utf-8", "replace").rstrip("\r\n"))
                self.captured.append((ns, line))
                self.lines.put((ns, line))
            self.lines.put((time.monotonic_ns(), None))
        threading.Thread(target=read, daemon=True).start()

    def write(self, text):
        self.proc.stdin.write(text.encode("ascii"))
        self.proc.stdin.flush()

    def next_line(self, timeout):
        return self.lines.get(timeout=timeout)

    def close(self, timeout=5):
        try:
            if self.proc.stdin:
                self.proc.stdin.close()
        except OSError:
            pass
        try:
            self.proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            self.proc.wait(timeout=timeout)
        return self.proc.returncode


class Shell:
    """One persistent /bin/sh on the guest. run() sends a command and waits for its end marker; the runner calls it
    from a worker thread so the 20 ms plant loop never blocks on SSH."""

    def __init__(self, guest):
        self.stream = Stream(guest, "exec /bin/sh")
        self.n = 0
        self.lock = threading.Lock()

    def run(self, command, timeout=15):
        with self.lock:
            self.n += 1
            marker = "__LWFC_DONE_%d" % self.n
            sent = time.monotonic_ns()
            self.stream.write("{ %s ; } 2>&1; echo %s $?\n" % (command, marker))
            out = []
            deadline = time.monotonic() + timeout
            while True:
                try:
                    ns, line = self.stream.next_line(max(0.01, deadline - time.monotonic()))
                except queue.Empty:
                    return dict(sent_ns=sent, done_ns=None, exit=None, output="\n".join(out), error="timeout")
                if line is None:
                    return dict(sent_ns=sent, done_ns=ns, exit=None, output="\n".join(out), error="shell closed")
                if line.startswith(marker + " "):
                    status = line[len(marker) + 1:]
                    return dict(sent_ns=sent, done_ns=ns, exit=int(status) if status.isdigit() else None, output="\n".join(out))
                if line.startswith("__LWFC_DONE_"):
                    continue  # the late end marker of an earlier command that timed out
                out.append(line)

    def close(self):
        try:
            self.stream.write("exit\n")
        except OSError:
            pass
        return self.stream.close()
