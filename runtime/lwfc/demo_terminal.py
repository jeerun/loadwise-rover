"""Record one demonstration terminal session on a QNX guest for the LWFC film (variant G2 of the film plan).

DEMONSTRATION, NOT REGISTERED. A session is never registered evidence. It writes no run.json and goes to
results/lwfc/demo/<session>/, never under a registered run name, so the registered re-check ignores it. Its numbers are
never cited as results or compared with registered runs. No plant connects: lwfc_gw listens only on the guest's
loopback interface, the vehicles stay at their home nodes and no motion is claimed.

The guest is the one the owner configuration names; that file is read only by runtime/lwfc/guest.py (Guest). A session
runs only on the policy development guest: the owner configuration must lie inside its folder lwfc-policy-dev-v1, which
ties --guest-class to the configuration (the hostname is never read). The guest that holds the native and registered
evidence is never touched: an owner configuration, SSH identity file or known_hosts file in a folder named loadwise-rover
or rover-8.0.6-v1 is refused before the guest is contacted, as runtime/scout_image.py refuses those names. The run
reuses guest.py (Guest.identity, Guest.deploy with its digest round trip, Shell's end-marker protocol, Stream,
redact, has_address, safe_error), contract.py, and run_shift.run_pids / run_shift.slog2_for_run, the runner's own
slog2 filter (imported, never run). None of those files is changed.

A JSON script (runtime/lwfc/demo/*.json, schema loadwise-lwfc-demo-script/1) lists the steps. The default,
g2-default.json, is the plan's list (film plan synth.guest_session_plan, steps 1-11):
   1 check the five ELFs of --bundle against results/lwfc/plan.json registered_build.elf_sha256 (refused otherwise),
     check the guest's identity (QNX 8.0), check that no LWFC process runs, deploy the ELFs to a fresh
     /tmp/lwfc-demo-<session>/ (guest.deploy: copy, read back, compare) and compare the read-back with plan.json;
   2 uname -sr;  3 start lwfc_super with run id demo-<session> and stream its stdout;
   4 pidin -F '%a %b %N %p %J %B' | grep lwfc_;  5 ls -l /dev/lwfc;  6 cat /dev/lwfc/fleet;
   7 echo ESTOP > /dev/lwfc/control; cat /dev/lwfc/fleet; echo RESUME > /dev/lwfc/control;
   8 kill -9 the door cell (its pid from lwfc_super's SPAWN line, confirmed in pidin): DEATH, SPAWN and READY;
   9 the step-4 pidin again;  10 kill lwfc_super (pid from its START line): STOP, EXIT and END, then the step-4 pidin
     must answer and print no lwfc_ line (an LWFC process the session did not start is left alone, noted, and fails
     the step);  11 slog2info, filtered to this session's processes, and the journal.
pidin answers (steps 1 and 10) when grep ends with 0 or 1 and every line printed is a row of the listing: the shell
sees only grep's status, so a pidin that fails inside the pipeline and prints its message confirms nothing.
g2-policy-dev.json is the variant for the policy development guest. It adds optional steps: secpol -Q, the pidin
listing of security types, and probes that the pushed policy is expected to refuse. Every shell command of a script
must be one of the reviewed forms below (FIXED_COMMANDS, PROBE_COMMANDS). kill, rm and slog2info are issued only by
this tool, with pids it read from lwfc_super's own lines. It never runs uname -n, hostname, ifconfig, a network
listing, pidin fds or run_shift.py. It signals only its own processes: lwfc_super only while its SSH stream is open,
and a child its SPAWN lines name only once pidin lists it. After a failure, too, it stops what it started, removes the
/tmp folder it created and closes its SSH sessions.

Clocks are kept apart. host_ns is time.perf_counter_ns() minus its value at the session start: one fine monotonic
host clock for every record. (guest.Stream stamps with time.monotonic_ns, which CPython before 3.13 implements on
Windows with GetTickCount64 in 15.625 ms steps, so this tool's streams stamp lines themselves; everything else of
guest.Stream and guest.Shell is reused.) The LWFC1 lines carry the guest's CLOCK_MONOTONIC in ms as printed; the two
clocks are never subtracted. UTC is read at the start and at the end, for the date only.

Output, in a new folder (an existing one is refused; a retry takes a new session id):
  session.jsonl   one record per line in arrival order: {host_ns, stream, text, exit}. stream is note (this tool),
                  cmd (a command sent to the guest), out (its output), super (lwfc_super's stdout) or exit;
  receipt.json    schema loadwise-lwfc-demo/1: purpose, guest class and where it is configured (never a path, the
                  address or the hostname), identity, ELF digests (plan, local, guest read-back), script digest, tool
                  digests, host clock source and resolution, UTC start and end, every step and every command with its
                  exit code, and what the session leaves on the guest;
  traffic.journal.gz, slog2info.txt (this session's lwfc.<pid> lines only), SHA256SUMS.
Every guest text passes guest.redact() and is checked with guest.has_address() before it is written. A line that
names a workstation path (a home folder, the owner configuration or an SSH file it names), SSH key material or an SSH
file of the owner is withheld (private_marker). When the SSH client itself fails (exit 255), only the kind of failure
is recorded, never its message: OpenSSH names the known_hosts path and the host key's fingerprint.

  python -m runtime.lwfc.demo_terminal --dry-run [--script runtime/lwfc/demo/g2-default.json] [--bundle <dir>]
  python -m runtime.lwfc.demo_terminal --owner-config <lwfc-policy-dev-v1/operator-local.json>
                                       --guest-class policy-development-guest
                                       [--script <json>] [--bundle build/gcc_ntox86_64/lwfc] [--session <id>]
Only the orchestrator, the single guest-session owner, runs it against a guest. Python 3.12 standard library only.
"""
import argparse
from datetime import datetime, timezone
import gzip
import hashlib
import ipaddress
import json
from pathlib import Path
import queue
import re
import subprocess
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from runtime.lwfc import contract, guest  # noqa: E402
from runtime.lwfc.run_shift import run_pids, slog2_for_run  # noqa: E402  (pure functions; run_shift.py is never run)

SCHEMA = "loadwise-lwfc-demo/1"
SCRIPT_SCHEMA = "loadwise-lwfc-demo-script/1"
PURPOSE = "demonstration session, not registered"
PLAN = ROOT / "results/lwfc/plan.json"
BUNDLE = ROOT / "build/gcc_ntox86_64/lwfc"
DEFAULT_SCRIPT = ROOT / "runtime/lwfc/demo/g2-default.json"
OUT_ROOT = ROOT / "results/lwfc/demo"
SESSION_ID = re.compile(r"[a-z0-9][a-z0-9-]{0,42}")
REMOTE = re.compile(r"/tmp/lwfc-demo-[a-z0-9][a-z0-9-]{0,42}")
# The guests a session may run on, each with the folder its owner configuration must lie in.
GUEST_CLASSES = {
    "policy-development-guest": dict(
        folder="lwfc-policy-dev-v1",
        description="the separate QNX 8.0 development guest (hostname loadwise-lwfc-dev) built with mkqnximage "
                    "--secpol=no for the security-policy work"),
}
# The guest that holds the native and registered evidence, by hostname and folder name. runtime/scout_image.py PROTECTED
# refuses the same names. A demonstration session never touches it: booting it writes its disk.
PROTECTED = ("loadwise-rover", "rover-8.0.6-v1")
STREAMS = ("note", "cmd", "out", "super", "exit")

# lwfc_super as the registered runner starts it (contract.SUPER_ARGS + SUPER_BIND_ARGS), bound to the guest's
# loopback interface because no plant connects, and bounded in time so that a lost session cannot leave it running.
LOOPBACK = str(ipaddress.ip_address(0x7F000001))
SUPER_DURATION_S = 900
SUPER_ARGS = contract.SUPER_ARGS + " " + contract.SUPER_BIND_ARGS + " --duration-s {duration}"
IDENTITY_COMMAND = "uname -s && uname -r && uname -m"  # what guest.Guest.identity() sends
PIDIN = "pidin -F '%a %b %N %p %J %B' | grep lwfc_"     # run_shift.py's snapshot format, LWFC rows only
# pid, security type and path of each process: '_' is pidin's security-type format character (QNX 8.0 Utilities
# Reference, pidin), and 'pidin -f a_n' is the listing the QNX 8.0 System Security Guide uses to check types.
PIDIN_TYPES = "pidin -f a_n | grep lwfc_"
FIXED_COMMANDS = frozenset({"uname -sr", PIDIN, PIDIN_TYPES, "ls -l /dev/lwfc", "secpol -Q",
                            *("cat " + view for view in contract.VIEWS),
                            *("echo %s > %s" % (line, contract.CONTROL) for line in ("ESTOP", "RESUME"))})
# Probes for the policy development guest: read a view as another security type or as an ordinary user.
PROBE_COMMANDS = (re.compile(r"on -T [a-z][a-z0-9_]{0,62} cat /dev/lwfc/(?:fleet|cells|orders)"),
                  re.compile(r"on -u [1-9][0-9]{0,4}:[1-9][0-9]{0,4} cat /dev/lwfc/(?:fleet|cells|orders)"))
# Never sent, whatever a script says (a second guard behind the reviewed list).
NEVER = re.compile(r"\buname\s+-\w*[an]|\bhostname\b|\bifconfig\b|\bnetstat\b|\bsockstat\b|\bip\s+addr|\broute\b|\barp\b|"
                   r"\bpidin\b.*\bfds?\b|run_shift|\bssh\b|\bscp\b|\bslay\b|\bkillall\b|\bshutdown\b|\breboot\b|"
                   r"\bsecpolpush\b|\bdhcp")
REMOVE = "rm -rf %s && echo removed"  # only for the folder this session created
# Never recorded: workstation home folders (the rule of scripts/stage_judge_site.py HOME_PATH, applied to the lower-cased
# text with backslashes turned into slashes; that module is not imported because it loads the site's page tools),
# SSH key material, and the words of OpenSSH's messages about the owner's SSH files.
HOME_PATH = re.compile(r"(?<![a-z0-9])[a-z]:/+users/+|(?<![a-z0-9_.~-])/+(?:home|users)/+[a-z0-9_.-]+")
KEY_MATERIAL = re.compile(r"sha256:[a-z0-9+/]{16}|md5(?::[0-9a-f]{2}){8}|private key|-----begin ")
SSH_FILE = re.compile(r"known_hosts|\.ssh/|authorized_keys|\bid_(?:rsa|dsa|ecdsa|ed25519)|offending |identity_file|"
                      r"operator-local")
# OpenSSH exits 255 when the client itself fails. Its message is never recorded, only one of these kinds.
SSH_FAILED = 255
SSH_FAILURES = (("host key verification failed", "host-key verification failed"),
                ("permission denied", "authentication refused"), ("connection timed out", "connection timed out"),
                ("connection refused", "connection refused"), ("no route to host", "no route to host"),
                ("bad permissions", "identity-file permissions"), ("connection closed", "connection closed"),
                ("connection reset", "connection reset"))
MARKER = re.compile(r"__LWFC_DONE_([0-9]+) ?(.*)")
LWFC1 = re.compile(r"LWFC1 (SUPER|TRAFFIC|CELL|GW|STATUSD) ([0-9]+) ([A-Z_]+) (\S+) ([0-9]+)(?: (\S*))?")
PIDIN_ROW = re.compile(r"\s*([0-9]+)\s+([0-9]+)\s+(\S+)\s+([0-9]+)([a-z])\s+(\S+).*")
KINDS = ("deploy", "shell", "start_super", "kill_child", "stop_super", "fetch")


class Refused(Exception):
    """Refused before anything was sent to a guest; nothing was created."""


class Abort(RuntimeError):
    """A step that the rest of the session depends on failed."""


def utc():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def stamp():
    return datetime.now(timezone.utc).strftime("%Y%m%dt%H%M%Sz")


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def lf_sha256(path):
    return sha256_bytes(Path(path).read_bytes().replace(b"\r\n", b"\n"))


def rel(path):
    """A path for a receipt: relative to the checkout, or only its name (never a workstation path)."""
    try:
        return Path(path).resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return "(outside the checkout) " + Path(path).name


def private_marker(text, private=()):
    """Why a text may not be recorded, or None: it names a workstation path (a home folder, or one of the session's
    private paths, given as private_literals() makes them), SSH key material, or an SSH file of the owner."""
    low = text.casefold().replace("\\", "/")
    if HOME_PATH.search(low) or any(p in low for p in private):
        return "a workstation path"
    if KEY_MATERIAL.search(low):
        return "SSH key material"
    if SSH_FILE.search(low):
        return "an SSH file"
    return None


def private_literals(paths):
    """The private paths of a session as private_marker() compares them: each file and its folder, resolved, lower-cased
    and with '/'. A drive or a top folder alone is left out (it would match far too much)."""
    out = set()
    for path in paths:
        path = Path(path).resolve()
        for p in (path, path.parent):
            if len(p.parts) >= 3:
                out.add(str(p).casefold().replace("\\", "/"))
    return tuple(sorted(out))


def ssh_failure(stderr):
    """The kind of an OpenSSH client failure, read from its message (which is never recorded)."""
    low = stderr.casefold()
    return next((kind for needle, kind in SSH_FAILURES if needle in low), "a failure of another kind")


def clean(text, private=()):
    """Text as it may be recorded: redacted by guest.redact(); withheld if has_address() still finds an address, or if
    private_marker() finds a workstation path, SSH key material or an SSH file."""
    for _ in range(2):
        text = guest.redact(text)
        if not guest.has_address(text):
            break
    else:
        return "<line withheld: it still held an address after redaction>"
    marker = private_marker(text, private)
    return "<line withheld: it named %s>" % marker if marker else text


def guard(command):
    if not command.isascii() or "\n" in command or "\r" in command or NEVER.search(command):
        raise Refused("command outside the reviewed list: " + clean(command))


def allowed(command):
    return command in FIXED_COMMANDS or any(p.fullmatch(command) for p in PROBE_COMMANDS)


def met(expect, code):
    if code is None:
        return False
    return code == 0 if expect == 0 else code != 0 if expect == "nonzero" else True


def pidin_rows(text):
    """LWFC rows of the PIDIN listing: pid, tid, name, priority, policy, state."""
    rows = []
    for line in text.splitlines():
        m = PIDIN_ROW.fullmatch(line)
        if m and m.group(3).startswith("lwfc_"):
            rows.append(dict(pid=int(m.group(1)), tid=int(m.group(2)), name=m.group(3), prio=int(m.group(4)),
                             policy=m.group(5), state=m.group(6)))
    return rows


def pidin_listing(r):
    """(LWFC rows, answered) of a PIDIN result (DemoShell.run). pidin answered when grep ended with 0 (lines selected)
    or 1 (none) and every line printed is a row of the listing. The shell sees only grep's status: a pidin that fails
    inside the pipeline prints its message through 2>&1 and leaves grep with 1, so such a line confirms nothing."""
    output = r.get("output") or ""
    lines = [line for line in output.splitlines() if line.strip()]
    code = r.get("exit")
    answered = (not r.get("error") and all(PIDIN_ROW.fullmatch(line) for line in lines)
                and ((code == 0 and bool(lines)) or (code == 1 and not lines)))
    return pidin_rows(output), answered


def super_command(remote, run_id, security_type=None):
    args = SUPER_ARGS.format(run=run_id, dir=remote, port=contract.UDP_PORT, bind=LOOPBACK, duration=SUPER_DURATION_S)
    exe = ("on -T %s ./%s" % (security_type, contract.SUPER)) if security_type else "./" + contract.SUPER
    return "cd %s && echo LWFC_SUPER_PID $$ && exec %s %s" % (remote, exe, args)


def session_commands(session_id, script):
    """The run id, the guest folder and every guest command that carries the session id, as this tool and
    guest.deploy() send them."""
    run_id = "demo-" + session_id
    remote = contract.REMOTE_DIR.format(run=run_id)
    start = next(s for s in script["steps"] if s["kind"] == "start_super")
    return run_id, remote, ["umask 077 && mkdir " + remote,
                            "chmod 700 " + " ".join(remote + "/" + n for n in contract.QNX_BINARIES),
                            super_command(remote, run_id, start.get("type")), "ls -1 " + remote, REMOVE % remote]


# ---- which guest ---------------------------------------------------------------------------------------------------
def protected_name(path):
    """The name of the protected evidence guest in a path (resolved, any case), or None."""
    text = str(Path(path).resolve()).casefold()
    return next((name for name in PROTECTED if name in text), None)


def ssh_files(g):
    """The SSH identity and known_hosts files of a guest.Guest, read from the options its __init__ built."""
    found = {}
    for k, option in enumerate(g.options):
        if option == "-i" and k + 1 < len(g.options):
            found["SSH identity file"] = g.options[k + 1]
        m = re.fullmatch(r'UserKnownHostsFile="(.+)"', option)
        if m:
            found["known_hosts file"] = m.group(1).replace("%%", "%")
    if len(found) != 2:
        raise Refused("guest.py's SSH options do not name the identity and known_hosts files")
    return found


def check_location(owner_config, guest_class, files=None):
    """Where the session's guest is configured, checked before any guest contact. The owner configuration and the SSH
    files it names (files, once guest.Guest has read it) must not lie in a folder of the protected evidence guest, and
    the owner configuration must lie inside the folder of the declared class's guest: that ties --guest-class to the
    configuration, because the hostname is never read. Returns what the receipt records: names and yes/no, no path."""
    if guest_class not in GUEST_CLASSES:
        raise Refused("unknown guest class %r" % guest_class)
    folder = GUEST_CLASSES[guest_class]["folder"]
    for what, path in [("owner configuration", owner_config)] + sorted((files or {}).items()):
        name = protected_name(path)
        if name:
            raise Refused("the %s's path names %s, the guest that holds the native and registered evidence "
                          "(runtime/scout_image.py refuses it too): a demonstration session never touches that guest"
                          % (what, name))

    def inside(path):
        return folder.casefold() in [part.casefold() for part in Path(path).resolve().parent.parts]

    if not inside(owner_config):
        raise Refused("--guest-class %s needs an owner configuration inside that guest's folder %s"
                      % (guest_class, folder))
    out = {"class": guest_class, "guest_folder": folder, "owner_config_in_guest_folder": True}
    if files is not None:
        out.update(ssh_key_in_guest_folder=inside(files["SSH identity file"]),
                   host_key_pin_in_guest_folder=inside(files["known_hosts file"]))
    return out


# ---- the script ----------------------------------------------------------------------------------------------------
def step_commands(step):
    """The shell commands of a shell step as [{command, expect}]."""
    out = []
    for c in step.get("commands", []):
        c = {"command": c, "expect": 0} if isinstance(c, str) else c
        out.append(dict(command=c.get("command"), expect=c.get("expect", 0)))
    return out


def validate_script(s):
    """Problems of a demonstration script (empty when it may run)."""
    p = []
    if not isinstance(s, dict):
        return ["not a JSON object"]
    if s.get("schema") != SCRIPT_SCHEMA:
        p.append("schema is not " + SCRIPT_SCHEMA)
    if s.get("purpose") != PURPOSE:
        p.append("purpose must be %r" % PURPOSE)
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,31}", str(s.get("id", ""))):
        p.append("id must be lower-case letters, digits and '-'")
    if not re.fullmatch(r"[a-z0-9]{1,12}", str(s.get("session_prefix", ""))):
        p.append("session_prefix must be 1-12 lower-case letters or digits")
    classes = s.get("guest_classes")
    if not (isinstance(classes, list) and classes and all(c in GUEST_CLASSES for c in classes)):
        p.append("guest_classes must name classes of " + ", ".join(sorted(GUEST_CLASSES)))
    pause = s.get("pause_s", 0)
    if not (isinstance(pause, (int, float)) and not isinstance(pause, bool) and 0 <= pause <= 30):
        p.append("pause_s must be 0..30")
    steps = s.get("steps")
    if not (isinstance(steps, list) and steps):
        return p + ["no steps"]
    ids, kinds = set(), []
    for k, step in enumerate(steps):
        where = "step %d" % (k + 1)
        if not isinstance(step, dict):
            p.append(where + " is not an object")
            continue
        sid, kind = str(step.get("id", "")), step.get("kind")
        where = "step " + sid
        if not re.fullmatch(r"[0-9]{1,2}[a-z]?", sid) or sid in ids:
            p.append("%s: id must be unique, e.g. 4 or 4a" % where)
        ids.add(sid)
        if kind not in KINDS:
            p.append("%s: kind must be one of %s" % (where, ", ".join(KINDS)))
            continue
        kinds.append(kind)
        if not (isinstance(step.get("title"), str) and 0 < len(step["title"]) <= 160):
            p.append(where + ": title of 1-160 characters")
        if step.get("optional") not in (None, False, True) or (step.get("optional") and kind != "shell"):
            p.append(where + ": only shell steps may be optional")
        known = {"id", "kind", "title", "optional", "note", "commands", "role", "signal", "type", "wait_s"}
        if set(step) - known:
            p.append("%s: unknown fields %s" % (where, ", ".join(sorted(set(step) - known))))
        if "wait_s" in step and not (isinstance(step["wait_s"], (int, float)) and 1 <= step["wait_s"] <= 120):
            p.append(where + ": wait_s must be 1..120")
        if kind == "shell":
            commands = step_commands(step)
            if not commands:
                p.append(where + ": a shell step needs commands")
            for c in commands:
                if not (isinstance(c["command"], str) and allowed(c["command"])):
                    p.append("%s: %r is not a reviewed command" % (where, c["command"]))
                elif NEVER.search(c["command"]):
                    p.append("%s: %r is never sent" % (where, c["command"]))
                if c["expect"] not in (0, "nonzero", "any"):
                    p.append("%s: expect must be 0, 'nonzero' or 'any'" % where)
        elif "commands" in step:
            p.append(where + ": only shell steps take commands")
        if kind == "kill_child":
            if step.get("role") not in contract.ROLES:
                p.append("%s: role must be one of %s" % (where, ", ".join(contract.ROLES)))
            if step.get("signal", "9") != "9":
                p.append(where + ": the only signal is 9 (SIGKILL)")
        elif "role" in step or "signal" in step:
            p.append(where + ": role and signal belong to kill_child")
        if "type" in step and (kind != "start_super" or not re.fullmatch(r"[a-z][a-z0-9_]{0,62}", str(step["type"]))):
            p.append(where + ": type is a security type name of start_super")
    for kind in ("deploy", "start_super", "stop_super", "fetch"):
        if kinds.count(kind) != 1:
            p.append("exactly one %s step" % kind)
    if not p:
        order = {kind: kinds.index(kind) for kind in ("deploy", "start_super", "stop_super", "fetch")}
        if not (order["deploy"] == 0 and order["deploy"] < order["start_super"] < order["stop_super"] < order["fetch"]
                and order["fetch"] == len(kinds) - 1):
            p.append("order: deploy first, then start_super, stop_super and fetch last")
        for k, kind in enumerate(kinds):
            if kind == "kill_child" and not order["start_super"] < k < order["stop_super"]:
                p.append("kill_child must come between start_super and stop_super")
    return p


def load_script(path):
    raw = Path(path).read_bytes()
    try:
        script = json.loads(raw)
    except ValueError as exc:
        raise Refused("script %s is not JSON: %s" % (Path(path).name, exc))
    problems = validate_script(script)
    if problems:
        raise Refused("script %s: %s" % (Path(path).name, "; ".join(problems)))
    return script, raw


# ---- recording -----------------------------------------------------------------------------------------------------
class Session:
    """session.jsonl, written in arrival order; every record is stamped inside one lock, so host_ns never decreases."""

    def __init__(self, path, private=()):
        self.t0 = time.perf_counter_ns()
        self.file = open(path, "x", encoding="utf-8", newline="\n")
        self.lock = threading.RLock()
        self.records = 0
        self.last_ns = 0
        self.commands = []
        self.pending = {}
        self.private = tuple(private)  # private_literals() of the owner configuration and its SSH files

    def now(self):
        return time.perf_counter_ns() - self.t0

    def clean(self, text):
        return clean(text, self.private)

    def add(self, stream, text, exit=None):
        text = self.clean(text)
        with self.lock:
            ns = self.now()
            if not self.file.closed:
                self.file.write(json.dumps(dict(host_ns=ns, stream=stream, text=text, exit=exit), ensure_ascii=False,
                                           separators=(",", ":")) + "\n")
                self.file.flush()
                self.records += 1
                self.last_ns = ns
            return ns

    def note(self, text):
        return self.add("note", "# " + text)

    def command(self, via, command, step, optional=False, expect=None, shell_n=None):
        text = self.clean(command)
        with self.lock:
            ns = self.add("note", "# host: " + text) if via == "scp" else self.add("cmd", text)
            entry = dict(n=len(self.commands) + 1, step=step, via=via, command=text, sent_ns=ns, done_ns=None,
                         exit=None, error=None, optional=optional, expect=expect)
            self.commands.append(entry)
            if shell_n is not None:
                self.pending[shell_n] = entry
            return entry

    def done(self, n, status):
        """The end marker of shell command n arrived (called by the shell's reader)."""
        code = int(status) if status.isdigit() else None
        with self.lock:
            ns = self.add("exit", "[exit %s]" % (code if code is not None else "?"), exit=code)
            entry = self.pending.pop(n, None)
            if entry is not None:
                entry.update(done_ns=ns, exit=code)
            return ns

    def close(self):
        with self.lock:
            self.file.close()


class DemoStream(guest.Stream):
    """guest.Stream whose reader stamps each line with the session clock when it arrives and writes it into the session
    under this stream's name (the end markers of a shell become exit records; a quiet command's lines are kept for the
    caller and not recorded). write(), next_line() and close() are guest.Stream's. As in guest.Stream, the SSH client's
    stderr arrives on the same pipe, so every line passes Session.clean(): OpenSSH's messages that name the
    workstation's paths, the host key or the owner's SSH files are withheld."""

    def __init__(self, g, command, session, name, shell=False):
        self.session, self.name, self.shell = session, name, shell
        self.quiet_marker = None
        self.lines = queue.Queue()
        self.captured = []
        self.proc = subprocess.Popen(g.ssh(command), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT)
        self.reader = threading.Thread(target=self._read, name="demo-" + name, daemon=True)
        self.reader.start()

    def _read(self):
        for raw in self.proc.stdout:
            line = self.session.clean(raw.decode("utf-8", "replace").rstrip("\r\n"))
            m = MARKER.fullmatch(line) if self.shell else None
            if m:
                n = int(m.group(1))
                ns = self.session.done(n, m.group(2))
                if self.quiet_marker is not None and n >= self.quiet_marker:
                    self.quiet_marker = None
            elif self.quiet_marker is not None:
                ns = self.session.now()
            else:
                ns = self.session.add(self.name, line)
            self.captured.append((ns, line))
            self.lines.put((ns, line))
        ns = self.session.note(("guest shell" if self.shell else contract.SUPER) + ": the SSH stream ended")
        self.lines.put((ns, None))

    def close(self, timeout=5):
        code = guest.Stream.close(self, timeout)
        self.reader.join(timeout)
        if not self.reader.is_alive():
            self.proc.stdout.close()
        return code


class DemoShell(guest.Shell):
    """guest.Shell (one persistent /bin/sh, the end-marker protocol of guest.Shell.run) on a DemoStream."""

    def __init__(self, g, session):
        self.session = session
        self.stream = DemoStream(g, "exec /bin/sh", session, "out", shell=True)
        self.n = 0
        self.lock = threading.Lock()

    def alive(self):
        return self.stream.proc.poll() is None

    def run(self, command, timeout=15, step=None, optional=False, expect=0, quiet=False):
        guard(command)
        n = self.n + 1  # the marker number guest.Shell.run will use (one caller thread)
        entry = self.session.command("shell", command, step, optional=optional, expect=expect, shell_n=n)
        if quiet:
            self.stream.quiet_marker = n
        r = guest.Shell.run(self, command, timeout=timeout)
        r["sent_ns"] = entry["sent_ns"]  # guest.Shell.run stamps sent_ns with time.monotonic_ns; the session clock rules
        r["entry"] = entry
        if r.get("error"):
            entry["error"] = r["error"]
            self.session.note("no end marker within %g s (%s)" % (timeout, r["error"]))
        entry["expectation_met"] = met(expect, r.get("exit"))
        return r


class DemoGuest(guest.Guest):
    """guest.Guest (the owner configuration is read by guest.Guest.__init__) whose one-shot SSH commands and scp copies
    are written into the session. identity() and deploy() are guest.py's own. It is built only from an owner
    configuration that check_location() accepts for guest_class: the path is checked before the file is read, and the
    SSH files the file names are checked before anything is sent."""

    def __init__(self, owner_config, guest_class):
        check_location(owner_config, guest_class)
        guest.Guest.__init__(self, owner_config)
        files = ssh_files(self)
        self.location = check_location(owner_config, guest_class, files)
        # Never recorded (Session.clean): OpenSSH's own messages can name these files.
        self.private_paths = private_literals([owner_config, *files.values()])

    def attach(self, session):
        self.session, self.step, self.created = session, None, set()

    def run(self, command, timeout=20, check=True):
        guard(command)
        entry = self.session.command("ssh", command, self.step)
        try:
            r = guest.Guest.run(self, command, timeout=timeout, check=False)
        except subprocess.TimeoutExpired:
            entry["error"] = "timeout"
            self.session.note("no answer within %g s" % timeout)
            raise
        for line in (r.stdout or "").splitlines():
            self.session.add("out", line)
        if r.returncode == SSH_FAILED:
            # The SSH client itself failed. Its message can name the workstation's paths, the owner's SSH files and the
            # host key, so only its kind is recorded.
            self.session.add("out", "ssh: exit %d, %s (the SSH client's own message is not recorded)"
                             % (r.returncode, ssh_failure(r.stderr or "")))
        else:
            for line in (r.stderr or "").splitlines():  # the guest command's own stderr
                self.session.add("out", line)
        entry.update(done_ns=self.session.add("exit", "[exit %d]" % r.returncode, exit=r.returncode), exit=r.returncode)
        made = re.fullmatch(r"umask 077 && mkdir (\S+)", command)
        if made and r.returncode == 0:
            self.created.add(made.group(1))
        if check and r.returncode != 0:
            raise RuntimeError("guest command failed with exit %d: %s" % (r.returncode, clean(command)))
        return r

    def _copy(self, text, action):
        entry = self.session.command("scp", text, self.step)
        try:
            action()
        except subprocess.CalledProcessError as exc:
            entry.update(exit=exc.returncode, done_ns=self.session.now(), error="scp failed")
            raise
        except (OSError, subprocess.SubprocessError):
            entry.update(done_ns=self.session.now(), error="scp failed")
            raise
        entry.update(exit=0, done_ns=self.session.now())

    def put(self, local, remote):
        self._copy("scp %s %s" % (Path(local).name, remote), lambda: guest.Guest.put(self, local, remote))

    def get(self, remote, local):
        self._copy("scp %s to the host" % remote, lambda: guest.Guest.get(self, remote, local))


class SuperState:
    """What lwfc_super's stream has said so far: its pid, spawns, readiness, deaths, rosters and END."""

    def __init__(self, stream):
        self.stream = stream
        self.eof = False
        self.marker_pid = self.start_pid = self.end_pid = None
        self.spawns, self.deaths, self.ready, self.roster = [], [], set(), 0

    def feed(self, line):
        m = re.fullmatch(r"LWFC_SUPER_PID ([1-9][0-9]*)", line)
        if m:
            self.marker_pid = int(m.group(1))
            return
        m = LWFC1.fullmatch(line)
        if not m:
            return
        proc, event, name, pid = m.group(1), m.group(3), m.group(4), int(m.group(5))
        if proc == "SUPER":
            if event == "START" and name == contract.SUPER:
                self.start_pid = pid
            elif event == "SPAWN":
                self.spawns.append((name, pid))
            elif event == "DEATH":
                self.deaths.append((name, pid))
            elif event == "ROSTER":
                self.roster += 1
            elif event == "END" and name == contract.SUPER:
                self.end_pid = pid
        elif event == "READY":
            self.ready.add((name, pid))

    def latest(self, role):
        pids = [pid for name, pid in self.spawns if name == role]
        return pids[-1] if pids else None

    def started(self):
        return (self.start_pid is not None and self.roster > 0
                and all(self.latest(r) is not None and (r, self.latest(r)) in self.ready for r in contract.ROLES))

    def respawned(self, role, old):
        new = self.latest(role)
        return (role, old) in self.deaths and new not in (None, old) and (role, new) in self.ready

    def _take(self, line):
        if line is None:
            self.eof = True
        else:
            self.feed(line)

    def pump(self, until, timeout):
        """Read the stream until until(self) holds; False on timeout or when the stream ended first. Lines that have
        already arrived are always read, also with timeout 0."""
        deadline = time.perf_counter() + timeout
        while True:
            while not self.eof:
                try:
                    _, line = self.stream.lines.get_nowait()
                except queue.Empty:
                    break
                self._take(line)
            if until(self):
                return True
            left = deadline - time.perf_counter()
            if self.eof or left <= 0:
                return False
            try:
                _, line = self.stream.next_line(min(left, 0.1))
            except queue.Empty:
                continue
            self._take(line)


class Demo:
    def __init__(self, g, session, script, plan_digests, bundle, out, run_id, remote, receipt, log):
        self.g, self.session, self.script, self.plan_digests = g, session, script, plan_digests
        self.bundle, self.out, self.run_id, self.remote = Path(bundle), out, run_id, remote
        self.receipt, self.log = receipt, log
        self.shell = self.super = self.sup = self.super_entry = None
        self.super_pid = None
        self.stopped = self.stop_verified = self.fetched = False
        self.last_pidin = None
        self.killed = []
        self.left_after_stop = []
        self.guest_files = {}
        self.slog2 = None

    def own_pids(self):
        return run_pids(self.super_pid, [line for _, line in self.super.captured]) if self.super_pid else set()

    def ensure_shell(self):
        if self.shell is None or not self.shell.alive():
            if self.shell is not None:
                self.session.note("the guest shell has ended; opening a new one")
                try:
                    self.shell.stream.close(timeout=2)
                except Exception:
                    pass
            self.shell = DemoShell(self.g, self.session)
        return self.shell

    # -- steps ------------------------------------------------------------------------------------------------------
    def step_deploy(self, step):
        identity = self.g.identity()
        self.receipt["guest"]["identity"] = identity
        self.ensure_shell()
        r = self.shell.run(PIDIN, step=step["id"], expect="nonzero")
        rows, answered = pidin_listing(r)
        if rows:
            raise Abort("LWFC processes already run on the guest (%d pidin rows): a demonstration session runs alone"
                        % len(rows))
        if r.get("exit") != 1 or not answered:  # grep's "no line selected", and no other line; else nothing confirmed
            raise Abort("pidin | grep did not confirm that no LWFC process runs (exit %s%s)" % (
                r.get("exit"), ", and pidin printed a line that is not a row of its listing" if r.get("exit") == 1 else ""))
        self.session.note("no LWFC process runs on the guest; deploying the five registered ELFs to " + self.remote)
        remote, binaries = self.g.deploy(self.bundle, contract.QNX_BINARIES, self.run_id)
        if remote != self.remote:
            raise Abort("guest.deploy used %s, not %s" % (remote, self.remote))
        elf = self.receipt["elf"]["binaries"]
        for name in contract.QNX_BINARIES:
            back = binaries[name]["guest_roundtrip_sha256"]
            elf[name].update(guest_roundtrip_sha256=back, equal=back == elf[name]["plan_sha256"] == elf[name]["local_sha256"])
            self.session.note("%-12s sha256 %s  local = guest read-back = plan.json registered_build: %s"
                              % (name, back, "yes" if elf[name]["equal"] else "NO"))
        if not all(elf[n]["equal"] for n in contract.QNX_BINARIES):
            raise Abort("a deployed ELF differs from plan.json registered_build.elf_sha256 after the round trip")
        return True, dict(identity=identity, remote_dir=self.remote, elf_equal=True)

    def step_shell(self, step):
        results = []
        for c in step_commands(step):
            r = self.ensure_shell().run(c["command"], step=step["id"], optional=bool(step.get("optional")),
                                        expect=c["expect"], timeout=20)
            if c["command"] == PIDIN:
                self.last_pidin = pidin_rows(r.get("output", ""))
            results.append(dict(command=c["command"], expect=c["expect"], exit=r.get("exit"), error=r.get("error"),
                                expectation_met=r["entry"]["expectation_met"]))
        return all(x["expectation_met"] for x in results), dict(commands=results)

    def step_start_super(self, step):
        command = super_command(self.remote, self.run_id, step.get("type"))
        guard(command)
        self.super_entry = self.session.command("stream", command, step["id"])
        self.super = DemoStream(self.g, command, self.session, "super")
        self.sup = SuperState(self.super)
        wait_s = step.get("wait_s", 30)
        ok = self.sup.pump(SuperState.started, wait_s)
        self.super_pid = self.sup.start_pid or self.sup.marker_pid
        spawned = [dict(role=role, pid=pid) for role, pid in self.sup.spawns]
        if not ok:
            raise Abort("lwfc_super did not report START, a SPAWN and READY for every role and ROSTER within %g s" % wait_s)
        if self.sup.marker_pid not in (None, self.sup.start_pid):
            self.session.note("the shell's pid %d differs from lwfc_super's START pid %d; the START pid is used"
                              % (self.sup.marker_pid, self.sup.start_pid))
        return True, dict(super_pid=self.super_pid, security_type=step.get("type"), spawned=spawned)

    def step_kill_child(self, step):
        role = step["role"]
        name = role.split(".")[0]
        pid = self.sup.latest(role)
        if pid is None or pid not in self.own_pids():
            return False, dict(role=role, error="no pid of %s in lwfc_super's SPAWN lines" % role)
        if not any(r["pid"] == pid and r["name"] == name for r in (self.last_pidin or [])):
            r = self.ensure_shell().run(PIDIN, step=step["id"])
            self.last_pidin = pidin_rows(r.get("output", ""))
        if not any(r["pid"] == pid and r["name"] == name for r in self.last_pidin):
            return False, dict(role=role, pid=pid, error="pid %d is not a %s row in pidin; nothing was killed" % (pid, name))
        r = self.ensure_shell().run("kill -9 %d" % pid, step=step["id"])
        self.killed.append(dict(role=role, pid=pid, signal="KILL", exit=r.get("exit"), step=step["id"]))
        ok = r.get("exit") == 0 and self.sup.pump(lambda s: s.respawned(role, pid), step.get("wait_s", 15))
        return ok, dict(role=role, pid=pid, kill_exit=r.get("exit"), death_seen=(role, pid) in self.sup.deaths,
                        new_pid=self.sup.latest(role) if self.sup.latest(role) != pid else None)

    def stop_super(self, step_id, wait_s):
        """TERM to lwfc_super (the pid of its START line), then wait for its END and the end of its stream. The pid is
        signalled only while that stream is open: an ended stream means the process is gone, and its pid is never
        signalled again. Returns (the kill's exit, or None when nothing was sent; END of that pid seen)."""
        self.sup.pump(lambda s: s.eof, 0)
        if self.sup.eof:
            ended = self.sup.end_pid == self.super_pid
            self.session.note("lwfc_super's stream had already ended (%s); pid %d is not signalled"
                              % ("after its END line" if ended else "without an END line", self.super_pid))
            self.close_super()
            self.stopped = True
            return None, ended
        r = self.ensure_shell().run("kill %d" % self.super_pid, step=step_id)
        self.killed.append(dict(role=contract.SUPER, pid=self.super_pid, signal="TERM", exit=r.get("exit"), step=step_id))
        ended = self.sup.pump(lambda s: s.eof, wait_s) and self.sup.end_pid == self.super_pid
        self.close_super()
        self.stopped = ended
        return r.get("exit"), ended

    def close_super(self):
        if self.super is not None and self.super_entry["exit"] is None and self.super_entry["error"] is None:
            code = self.super.close(timeout=10)
            ns = self.session.add("exit", "[exit %s]" % code, exit=code)
            self.super_entry.update(exit=code, done_ns=ns)

    def verify_stopped(self, step_id):
        """The PIDIN listing after the stop: none of the session's pids may remain (kill -9 for any that do). The stop
        is confirmed only when pidin answered (pidin_listing) and listed none of them. Returns (result, LWFC rows,
        answered, the session's rows left)."""
        r = self.ensure_shell().run(PIDIN, step=step_id, expect="nonzero")
        rows, answered = pidin_listing(r)
        own = self.own_pids()
        left = [row for row in rows if row["pid"] in own]
        for pid in sorted({row["pid"] for row in left}):
            k = self.shell.run("kill -9 %d" % pid, step=step_id)
            self.killed.append(dict(role="left after the stop", pid=pid, signal="KILL", exit=k.get("exit"), step=step_id))
        # Cumulative: a later check that finds nothing does not erase processes that needed kill -9.
        self.left_after_stop = sorted(set(self.left_after_stop) | {row["pid"] for row in left})
        if not answered:
            self.session.note("pidin did not answer with its listing (exit %s); the stop is not confirmed" % r.get("exit"))
        self.stop_verified = answered and not left
        return r, rows, answered, left

    def step_stop_super(self, step):
        code, ended = self.stop_super(step["id"], step.get("wait_s", 30))
        r, rows, answered, left = self.verify_stopped(step["id"])
        foreign = sorted({row["pid"] for row in rows} - self.own_pids())
        if foreign:
            self.session.note("pidin still lists lwfc_ processes that this session did not start (pid%s %s); they are "
                              "left alone" % ("" if len(foreign) == 1 else "s", ", ".join(map(str, foreign))))
        no_lwfc_line = r.get("exit") == 1 and answered
        # The plan's criterion: after the stop, the step-4 pidin prints no lwfc_ line. The stop of the session's own
        # processes counts only when pidin answered and listed none of them (verify_stopped).
        ok = code == 0 and ended and self.stop_verified and no_lwfc_line
        return ok, dict(kill_exit=code, end_seen=ended, pidin_answered=answered, stop_confirmed_in_pidin=self.stop_verified,
                        session_pids_left=sorted({x["pid"] for x in left}), foreign_lwfc_pids=foreign,
                        no_lwfc_line=no_lwfc_line)

    def fetch(self, step_id, slog2=True):
        if slog2 and self.super_pid:
            pids = self.own_pids()
            r = self.ensure_shell().run("slog2info", step=step_id, quiet=True, timeout=60)
            kept, other = slog2_for_run(r.get("output", ""), pids)
            (self.out / "slog2info.txt").write_text("\n".join(kept) + "\n", encoding="utf-8", newline="\n")
            self.slog2 = dict(exit=r.get("exit"), kept_lines=len(kept), dropped_other_lwfc_lines=other, pids=sorted(pids),
                              filter="run_shift.slog2_for_run: the lwfc.<pid> buffer sets of lwfc_super and of every pid "
                                     "in its SPAWN lines; every other line of the dump is not kept",
                              file="slog2info.txt")
            self.session.note("slog2info: %d line%s of this session's processes kept in slog2info.txt; not kept: %d lwfc "
                              "line%s of other processes and every other buffer set"
                              % (len(kept), "" if len(kept) == 1 else "s", other, "" if other == 1 else "s"))
        listing = self.ensure_shell().run("ls -1 %s" % self.remote, step=step_id)
        for name in listing.get("output", "").split():
            if name in contract.QNX_BINARIES or not re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", name):
                continue
            with tempfile.TemporaryDirectory(prefix="lwfc-demo-fetch-") as scratch:
                local = Path(scratch) / name
                self.g.get(self.remote + "/" + name, local)
                data = local.read_bytes()
            stored = name + ".gz" if name.endswith(".journal") else name
            if stored.endswith(".gz"):
                (self.out / stored).write_bytes(gzip.compress(data, mtime=0))
            else:
                (self.out / stored).write_bytes(data)
            self.guest_files[name] = dict(sha256=sha256_bytes(data), bytes=len(data), stored_as=stored)
        self.fetched = contract.JOURNAL in self.guest_files
        return listing.get("exit")

    def step_fetch(self, step):
        ls_exit = self.fetch(step["id"])
        ok = bool(self.slog2) and self.slog2["exit"] == 0 and ls_exit == 0 and self.fetched
        return ok, dict(slog2=self.slog2, guest_files=self.guest_files)

    # -- after everything, also after a failure ---------------------------------------------------------------------
    def cleanup(self):
        notes = []
        if self.sup is not None:
            self.sup.pump(lambda s: s.eof, 0)
        # lwfc_super is signalled only while its stream is open (stop_super checks that again).
        if self.super is not None and not self.stopped and self.super_pid and not self.sup.eof:
            notes.append("lwfc_super stopped by the cleanup")
            try:
                self.stop_super("cleanup", 30)
            except Exception as exc:
                notes.append("stopping lwfc_super failed: " + guest.safe_error(exc))
        try:
            self.close_super()
        except Exception as exc:
            notes.append("closing lwfc_super's stream failed: " + guest.safe_error(exc))
        if self.super_pid and not self.stop_verified:
            try:
                self.verify_stopped("cleanup")
            except Exception as exc:
                notes.append("the pidin check after the stop failed: " + guest.safe_error(exc))
        created = self.remote in getattr(self.g, "created", set())
        if created and self.super is not None and not self.fetched:
            try:
                self.fetch("cleanup", slog2=self.slog2 is None)
            except Exception as exc:
                notes.append("fetching the journal failed: " + guest.safe_error(exc))
        removed = False
        if created and REMOTE.fullmatch(self.remote):
            try:
                r = self.ensure_shell().run(REMOVE % self.remote, step="cleanup")
                removed = r.get("exit") == 0
            except Exception as exc:
                notes.append("removing %s failed: %s" % (self.remote, guest.safe_error(exc)))
        if self.shell is not None:
            try:
                code = self.shell.close()
                self.session.note("guest shell closed (exit %s)" % code)
            except Exception as exc:
                notes.append("closing the guest shell failed: " + guest.safe_error(exc))
        return dict(remote_dir_created=created, remote_dir_removed=removed, notes=[self.session.clean(n) for n in notes])

    def residue(self, after):
        """What the session leaves on the guest, for the receipt."""
        if after["remote_dir_created"] is None:
            files = "not known: the cleanup failed"
        elif not after["remote_dir_created"]:
            files = "nothing: the session did not create its folder %s/" % self.remote
        else:
            files = ("the five ELFs and the journal were written into %s/, which was %s. In images made by mkqnximage "
                     "(default --union=yes) /tmp links to /data/var/tmp on the guest's persistent data partition, "
                     "which a boot does not clean (var/tmp/keep_files)"
                     % (self.remote, "removed at the end" if after["remote_dir_removed"] else "NOT removed"))
        pids = sorted(self.own_pids()) if self.super is not None else []
        slog2 = ("slogger2 keeps any lwfc.<pid> buffer set that the session's processes (pids %s) opened after they "
                 "exit (run_shift.slog2_for_run); this tool removes none" % ", ".join(map(str, pids)) if pids else
                 "none: no LWFC process of the session started")
        return dict(data_partition=files, slog2_buffer_sets=slog2,
                    not_inspected="the guest's own records of the SSH logins, if it keeps any")


# ---- the session ---------------------------------------------------------------------------------------------------
def preflight(script, bundle, plan_path, out_root, session_id, guest_class):
    """Everything that is checked before any guest contact. Returns (plan, plan digests, local digests, out)."""
    problems = validate_script(script)
    if problems:
        raise Refused("; ".join(problems))
    if guest_class not in GUEST_CLASSES:
        raise Refused("unknown guest class %r" % guest_class)
    if guest_class not in script["guest_classes"]:
        raise Refused("script %s is for %s, not %s" % (script["id"], ", ".join(script["guest_classes"]), guest_class))
    if not SESSION_ID.fullmatch(session_id or ""):
        raise Refused("session id must be lower-case letters, digits and '-' (at most 43)")
    _, remote, commands = session_commands(session_id, script)
    if not REMOTE.fullmatch(remote):
        raise Refused("unexpected guest folder " + remote)
    for command in commands:
        try:
            guard(command)
        except Refused:
            raise Refused("session id %r would put a word this tool never sends into a guest command (%s); choose "
                          "another id" % (session_id, clean(command))) from None
    plan_bytes = Path(plan_path).read_bytes()
    plan = json.loads(plan_bytes)
    want = (plan.get("registered_build") or {}).get("elf_sha256") or {}
    for name in contract.QNX_BINARIES:
        if not re.fullmatch(r"[0-9a-f]{64}", str(want.get(name, ""))):
            raise Refused("the plan holds no registered_build.elf_sha256 for " + name)
    local = {}
    for name in contract.QNX_BINARIES:
        path = Path(bundle) / name
        if not path.is_file():
            raise Refused("%s is missing from the bundle %s" % (name, rel(bundle)))
        local[name] = guest.sha256(path)
        if local[name] != want[name]:
            raise Refused("%s differs from plan.json registered_build.elf_sha256 (%s..., registered %s...): only the "
                          "five registered ELFs are deployed" % (name, local[name][:12], want[name][:12]))
    clock = time.get_clock_info("perf_counter")
    if not clock.monotonic or clock.resolution > 0.001:
        raise Refused("the host perf_counter clock (%s, %g s) is not a fine monotonic clock" % (clock.implementation, clock.resolution))
    out = Path(out_root) / session_id
    if out.exists():
        raise Refused("%s exists: a session folder is never reused; a retry takes a new session id" % rel(out))
    return plan, plan_bytes, want, local, out


def record(g, script, script_raw, script_path, *, bundle, plan_path, out_root, session_id, guest_class, pause_s=None,
           stand_in=None, sleep=time.sleep, log=print):
    """Record one demonstration session through g (a DemoGuest). Returns the receipt; raises Refused before any guest
    contact when the script, the ELFs, the clock or the folder are not acceptable."""
    plan, plan_bytes, want, local, out = preflight(script, bundle, plan_path, out_root, session_id, guest_class)
    location = getattr(g, "location", None)
    if stand_in is None and (not location or location.get("class") != guest_class):
        raise Refused("a session on a guest needs a DemoGuest built from an owner configuration in the %s folder"
                      % GUEST_CLASSES[guest_class]["folder"])
    pause_s = script.get("pause_s", 0) if pause_s is None else float(pause_s)
    if not 0 <= pause_s <= 30:
        raise Refused("pause must be 0..30 s")
    run_id, remote, _ = session_commands(session_id, script)  # checked by preflight()
    out.mkdir(parents=True)  # never exist_ok: a concurrent session with the same id is refused here
    session = Session(out / "session.jsonl", private=getattr(g, "private_paths", ()))
    g.attach(session)
    clock = time.get_clock_info("perf_counter")
    build_receipt = Path(bundle) / "build.json"
    receipt = dict(
        schema=SCHEMA, session=session_id, run_id=run_id, purpose=PURPOSE,
        label="demonstration session on a QNX guest, not registered evidence",
        status="started", error=None, started_utc=utc(), finished_utc=None,
        stand_in=stand_in,
        guest=dict(**{"class": guest_class}, class_description=GUEST_CLASSES[guest_class]["description"],
                   class_source="declared with --guest-class and tied to the owner configuration, which must lie in "
                                "the guest's folder %s; the hostname is not read" % GUEST_CLASSES[guest_class]["folder"],
                   location=location,
                   protected="never touched: the guest that holds the native and registered evidence (%s); an owner "
                             "configuration or SSH file in a folder of that name is refused" % ", ".join(PROTECTED),
                   identity=None, address="from the owner configuration; not recorded",
                   hostname="not read (uname -n is never run)"),
        plant="none: no plant connects. lwfc_gw listens only on the guest's loopback interface, the vehicles stay at "
              "their home nodes and no motion is claimed",
        script=dict(path=rel(script_path), id=script["id"], title=script.get("title"), sha256=sha256_bytes(script_raw),
                    sha256_lf=sha256_bytes(script_raw.replace(b"\r\n", b"\n"))),
        tool=dict(path="runtime/lwfc/demo_terminal.py", sha256_lf=lf_sha256(__file__),
                  reused_sha256_lf={p: lf_sha256(ROOT / p) for p in
                                    ("runtime/lwfc/guest.py", "runtime/lwfc/contract.py", "runtime/lwfc/run_shift.py")},
                  reuse_note="guest.py: Guest, Shell, Stream, deploy, redact, has_address, safe_error; contract.py; "
                             "run_shift.py: run_pids and slog2_for_run only, imported and never run"),
        elf=dict(plan=rel(plan_path), plan_sha256=sha256_bytes(plan_bytes), plan_registered_utc=plan.get("registered_utc"),
                 bundle=rel(bundle),
                 build_receipt_sha256=guest.sha256(build_receipt) if build_receipt.is_file() else None,
                 plan_build_receipt_sha256=(plan.get("registered_build") or {}).get("build_receipt_sha256"),
                 check="the local ELFs before deployment and the guest read-back after it, each against "
                       "plan.json registered_build.elf_sha256",
                 binaries={n: dict(plan_sha256=want[n], local_sha256=local[n], guest_roundtrip_sha256=None, equal=False)
                           for n in contract.QNX_BINARIES}),
        remote_dir=remote,
        clock=dict(host=dict(source="time.perf_counter_ns", implementation=clock.implementation,
                             resolution_s=clock.resolution, monotonic=clock.monotonic, adjustable=clock.adjustable,
                             python=sys.version.split()[0], platform=sys.platform,
                             host_ns="perf_counter_ns() minus its value when the session started; one clock for every "
                                     "record of session.jsonl and every *_ns field of this receipt"),
                   guest="LWFC1 lines carry the guest's CLOCK_MONOTONIC in ms as the guest printed them; they are never "
                         "subtracted from host_ns",
                   utc="started_utc and finished_utc come from the host's wall clock, for the date only"),
        pause_s=pause_s,
        super_command="lwfc_super as the registered runner starts it, bound to the guest's loopback interface and "
                      "with --duration-s %d as a bound if the session is lost" % SUPER_DURATION_S,
        not_claimed=["registered evidence of any kind",
                     "motion, a plant or any vehicle behaviour",
                     "timing figures: the session's numbers are never cited or compared with registered runs",
                     "anything about a security policy beyond the recorded output of the optional steps"],
    )
    demo = Demo(g, session, script, want, bundle, out, run_id, remote, receipt, log)
    steps = []
    session.note("LoadWise Factory Control - demonstration session %s - not registered" % session_id)
    session.note("no plant: the vehicles stay at their home nodes; host_ns is the host's perf_counter clock, "
                 "LWFC1 lines carry the guest's CLOCK_MONOTONIC ms")
    status, error = "completed", None
    try:
        for k, step in enumerate(script["steps"]):
            g.step = step["id"]
            started = session.note("step %s: %s%s" % (step["id"], step["title"], " (optional)" if step.get("optional") else ""))
            entry = dict(id=step["id"], kind=step["kind"], title=step["title"], optional=bool(step.get("optional")),
                         note=step.get("note"), started_ns=started, finished_ns=None, ok=False, detail=None)
            steps.append(entry)
            try:
                ok, detail = getattr(demo, "step_" + step["kind"])(step)
            except Abort as exc:
                entry.update(ok=False, detail=dict(error=str(exc)), finished_ns=session.now())
                session.note("step %s failed: %s" % (step["id"], exc))
                raise
            entry.update(ok=ok, detail=detail, finished_ns=session.now())
            log("step %-3s %-12s %s" % (step["id"], step["kind"], "ok" if ok else "NOT OK" + (" (optional)" if entry["optional"] else "")))
            if not ok:
                session.note("step %s: %s" % (step["id"], "not as expected (optional step)" if entry["optional"] else "FAILED"))
            if k + 1 < len(script["steps"]) and pause_s:
                sleep(pause_s)
        if not all(s["ok"] for s in steps if not s["optional"]):
            status = "completed_with_failures"
    except KeyboardInterrupt:
        status, error = "aborted", "interrupted on the host"
    except Exception as exc:
        status, error = "failed", session.clean(guest.safe_error(exc))
    finally:
        g.step = "cleanup"
        try:
            after = demo.cleanup()
        except Exception as exc:  # never lose the record
            after = dict(remote_dir_created=None, remote_dir_removed=None,
                         notes=[session.clean("cleanup failed: " + guest.safe_error(exc))])
        if after["remote_dir_created"] and not after["remote_dir_removed"] and status == "completed":
            status = "completed_with_failures"
        if demo.left_after_stop and status == "completed":
            status = "completed_with_failures"
        if demo.super_pid and not demo.stop_verified and status == "completed":
            status = "completed_with_failures"  # lwfc_super was started and pidin never confirmed the stop
        session.note("session %s: %d of %d steps as expected; %s; guest folder %s" % (
            status, sum(1 for s in steps if s["ok"]), len(script["steps"]),
            "no LWFC process of the session was started" if demo.super is None else
            "every process of the session stopped" if demo.stop_verified else "the stop of the session's processes was NOT confirmed",
            "removed" if after["remote_dir_removed"] else "not created" if not after["remote_dir_created"] else "NOT removed"))
        session.close()
        receipt.update(
            status=status, error=error, finished_utc=utc(), host_span_ns=session.last_ns, records=session.records,
            steps=steps, commands=session.commands,
            processes=dict(super_pid=demo.super_pid, security_type=next((s.get("type") for s in script["steps"]
                                                                         if s["kind"] == "start_super"), None),
                           spawned=[dict(role=r, pid=p) for r, p in demo.sup.spawns] if demo.sup else [],
                           killed=demo.killed, session_pids_left_after_stop=demo.left_after_stop,
                           stop_confirmed_in_pidin=demo.stop_verified,
                           kill_rule="lwfc_super (pid from its START line) only while its stream is open; a child its "
                                     "SPAWN lines name only once pidin lists that pid under its name; after the stop, "
                                     "kill -9 for a pid of the session that pidin still lists; nothing else"),
            remote_dir_created=after["remote_dir_created"], remote_dir_removed=after["remote_dir_removed"],
            cleanup_notes=after["notes"], slog2=demo.slog2, guest_files=demo.guest_files, guest_residue=demo.residue(after))
        files = {p.name: guest.sha256(p) for p in sorted(out.iterdir()) if p.is_file()}
        receipt["files_sha256"] = files
        text = json.dumps(receipt, indent=1, ensure_ascii=False, allow_nan=False) + "\n"
        if guest.has_address(text) or private_marker(text, session.private):
            # cannot happen: every guest text, error and note went through Session.clean()
            raise RuntimeError("the receipt would hold an address, a workstation path or SSH key material")
        (out / "receipt.json").write_text(text, encoding="utf-8", newline="\n")
        sums = dict(files, **{"receipt.json": guest.sha256(out / "receipt.json")})
        (out / "SHA256SUMS").write_text("".join("%s  %s\n" % (sums[n], n) for n in sorted(sums)), encoding="utf-8", newline="\n")
    return receipt


# ---- the command line ----------------------------------------------------------------------------------------------
def dry_run(script, script_raw, script_path, bundle, plan_path):
    """The steps and the exact guest commands, without any guest contact."""
    sid = "%s-<UTC stamp>" % script["session_prefix"]
    run_id, remote = "demo-" + sid, "/tmp/lwfc-demo-" + sid
    out = ["DRY RUN (nothing is sent to any guest) - %s - %s" % (PURPOSE, rel(script_path)),
           "script %s, sha256 %s; for %s" % (script["id"], sha256_bytes(script_raw), ", ".join(script["guest_classes"])),
           "guest: the owner configuration must lie inside %s; one in a folder named %s (the guest that holds the "
           "native and registered evidence) is refused, and so are SSH files there"
           % (" or ".join(GUEST_CLASSES[c]["folder"] for c in script["guest_classes"]), " or ".join(PROTECTED)),
           "session %s: lwfc_super run id %s, guest folder %s/, output results/lwfc/demo/%s/" % (sid, run_id, remote, sid)]
    try:
        want = json.loads(Path(plan_path).read_bytes())["registered_build"]["elf_sha256"]
        for name in contract.QNX_BINARIES:
            path = Path(bundle) / name
            have = guest.sha256(path) if path.is_file() else None
            out.append("  %-12s plan %s... bundle %s" % (name, want[name][:16], "missing" if have is None else
                                                          "equal" if have == want[name] else "DIFFERS (would be refused)"))
    except (OSError, KeyError, ValueError) as exc:
        out.append("  ELF check not possible: %s" % type(exc).__name__)
    for step in script["steps"]:
        kind, sid_ = step["kind"], step["id"]
        head = "step %s%s: %s" % (sid_, " (optional)" if step.get("optional") else "", step["title"])
        out.append(head)
        lines = []
        if kind == "deploy":
            lines = [("ssh", IDENTITY_COMMAND + "    (must answer QNX and 8.0)"),
                     ("shell", PIDIN + "    (must print nothing)"),
                     ("ssh", "umask 077 && mkdir " + remote),
                     ("scp", "each of the five ELFs to %s/<name>, then back to the host; digests compared" % remote),
                     ("ssh", "chmod 700 " + " ".join("%s/%s" % (remote, n) for n in contract.QNX_BINARIES))]
        elif kind == "shell":
            lines = [("shell", "%s    (expect %s)" % (c["command"], "exit 0" if c["expect"] == 0 else c["expect"]))
                     for c in step_commands(step)]
        elif kind == "start_super":
            lines = [("stream", clean(super_command(remote, run_id, step.get("type"))))]
        elif kind == "kill_child":
            lines = [("shell", "kill -9 <pid of %s from lwfc_super's SPAWN line, confirmed in pidin>" % step["role"])]
        elif kind == "stop_super":
            lines = [("shell", "kill <pid of lwfc_super from its START line>    (only while its stream is open)"),
                     ("shell", PIDIN + "    (must answer and print no lwfc_ line)")]
        elif kind == "fetch":
            lines = [("shell", "slog2info    (output not shown; this session's lwfc.<pid> lines kept)"),
                     ("shell", "ls -1 " + remote), ("scp", "%s/%s to the host" % (remote, contract.JOURNAL))]
        out += ["    %-6s %s" % (via, text) for via, text in lines]
    out.append("cleanup: shell  %s    (only the folder this session created)" % (REMOVE % remote))
    return "\n".join(out)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--owner-config", type=Path,
                        help="operator-local JSON naming the QNX guest, read only by runtime/lwfc/guest.py; it must lie "
                             "inside the guest's folder (the orchestrator, the single guest-session owner, runs this)")
    target.add_argument("--dry-run", action="store_true", help="print the steps and the guest commands; contacts no guest")
    parser.add_argument("--guest-class", choices=sorted(GUEST_CLASSES),
                        help="which guest the owner configuration names: " + "; ".join(
                            "%s (folder %s)" % (c, v["folder"]) for c, v in sorted(GUEST_CLASSES.items())))
    parser.add_argument("--script", type=Path, default=DEFAULT_SCRIPT)
    parser.add_argument("--bundle", type=Path, default=BUNDLE, help="folder with the five registered QNX ELFs")
    parser.add_argument("--session", help="session id (default: <script session_prefix>-<UTC stamp>)")
    parser.add_argument("--pause-s", type=float, help="host seconds between steps (default: the script's pause_s)")
    args = parser.parse_args(argv)
    try:
        script, raw = load_script(args.script)
        if args.dry_run:
            print(dry_run(script, raw, args.script, args.bundle, PLAN))
            return 0
        if not args.guest_class:
            parser.error("--guest-class is required with --owner-config")
        session_id = args.session or "%s-%s" % (script["session_prefix"], stamp())
        # Checked before the owner configuration is even read: a refused session contacts nothing.
        check_location(args.owner_config, args.guest_class)
        preflight(script, args.bundle, PLAN, OUT_ROOT, session_id, args.guest_class)
        g = DemoGuest(args.owner_config, args.guest_class)
        receipt = record(g, script, raw, args.script, bundle=args.bundle, plan_path=PLAN, out_root=OUT_ROOT,
                         session_id=session_id, guest_class=args.guest_class, pause_s=args.pause_s)
    except Refused as exc:
        print("demo_terminal: refused: %s" % exc, file=sys.stderr)
        return 2
    except Exception as exc:
        print("demo_terminal: " + guest.safe_error(exc), file=sys.stderr)
        return 1
    print("%s: %s, %d records over %.3f s of host time -> %s (%s)" % (
        receipt["session"], receipt["status"], receipt["records"], receipt["host_span_ns"] / 1e9,
        rel(OUT_ROOT / receipt["session"]), PURPOSE))
    if receipt["error"]:
        print("error: " + receipt["error"])
    return 0 if receipt["status"] == "completed" else 1


if __name__ == "__main__":
    sys.exit(main())
