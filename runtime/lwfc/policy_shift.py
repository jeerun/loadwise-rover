"""One development pilot shift of runtime/lwfc/run_shift.py, unchanged, with lwfc_super under a QNX security type.

DEMONSTRATION, NOT REGISTERED: a development pilot under a security policy. It runs only on the separate policy
development guest loadwise-lwfc-dev, whose owner configuration runtime/lwfc/lwfc_image.py pin (branch
lwfc/policy-image) writes into the session folder lwfc-policy-dev-v1. The registered runs of results/lwfc/plan.json ran
on another guest without a policy and remain the evidence; nothing here touches them.

    python -m runtime.lwfc.policy_shift --owner-config <lwfc-policy-dev-v1/operator-local.json> --shift <shift file>
                                        [--type lwfc_t] [--expect-policy-id HEX] [--dry-run] [run_shift.py arguments]

Every argument except --type, --expect-policy-id and --dry-run goes unchanged to run_shift.py's own entry
(run_shift.main()), with --pilot added: the run is a development pilot in a new folder under build/lwfc-dev/ of this
checkout (build/lwfc-dev/<run>/, or --out there), never in results/. In order:

1. Before any guest contact it refuses --stand-in, --no-pilot or --registered; an --out that is not a new folder under
   build/lwfc-dev/ of this checkout (a relative --out is taken from the working folder, as run_shift.py takes it), and
   a build/lwfc-dev/<run-id> that exists; a type name other than [a-z][a-z0-9_]{0,62}; an owner configuration outside
   a folder named lwfc-policy-dev-v1 or without "hostname": "loadwise-lwfc-dev" and "label": "demonstration, not
   registered"; and an owner configuration, identity file or known_hosts whose path names rover-8.0.6-v1,
   loadwise-rover, scout-service-v1 or loadwise-scout (the guests that hold evidence). It also refuses what run_shift.py
   itself refuses before its own first guest contact, which run_shift.py then checks again: in run_shift.run() the fault
   case and its shift, the shift file (both read with run_shift.py's own functions), the host monotonic clock and the
   run id, also the one run_shift.py makes up without --run-id; in GuestController the owner configuration as
   guest.Guest reads it, and the QNX build of --bundle against its receipt build.json.
2. One SSH login through guest.Guest over that owner configuration: `uname -n && secpol -Q`. The guest must call itself
   loadwise-lwfc-dev and report a policy id other than 0, equal to --expect-policy-id when that is given.
3. run_shift.main() runs the shift. One command changes. GuestController.prepare starts lwfc_super with
   `cd <dir> && echo LWFC_SUPER_PID $$ && exec ./lwfc_super <args>`; this tool sends
   `cd <dir> && echo LWFC_SUPER_PID $$ && exec on -T <type> ./lwfc_super <args>` instead, through a wrapper of
   guest.Stream that is installed for the run only, together with a subclass of run_shift.GuestController that adds
   step 4 (run_shift.run and sys.argv are replaced only while run_shift.main() runs). Every patched attribute is
   restored afterwards, also after a failure. A start command of any other shape, a second one, or any other stream
   than guest.Shell's is refused before it is sent. Everything else run_shift.py sends, records and times is its own.
4. When prepare() has returned (lwfc_super started, /dev/lwfc/control present, boot snapshot taken), lwfc_super's
   START line must report the pid of the LWFC_SUPER_PID marker (on -T execs in place). Otherwise the run is stopped
   through run_shift's own failure path: run.json gets status "failed" with the reason, then GuestController.abort()
   sends its kill -TERM. When the two pids differ, this tool hands abort() the START pid, so the signal reaches
   lwfc_super; when lwfc_super printed no START line, abort() keeps the marker pid, the only one known. Once lwfc_super
   and its six children have printed READY, one SSH login: `pidin -f a_n | grep lwfc_` (pid, security type and path),
   before the plant pairs.
5. After run_shift returns or fails: `uname -n && secpol -Q` again, then <run folder>/policy.json, which is never
   overwritten: schema loadwise-lwfc-policy-shift/1, label "demonstration, not registered", the policy ids, the start
   command as sent (the address replaced), the two pids with the two lines of lwfc_super's stdout that give them, the
   type snapshot and this file's LF SHA-256. No address or workstation path is written: in text copied from run.json
   or check.json one is redacted and reported as a problem, and a record that would still hold one is not written.

--dry-run makes every check of step 1, prints these steps and contacts nothing. Exit status: run_shift.py's, except
that a problem in the policy record (policy changed or unreadable after the shift, a process not of the type, no
policy.json) turns its success into EXIT_POLICY_RECORD; a refusal exits with a message.
Clocks: this tool's own times are host UTC wall-clock times (started_utc, finished_utc, host_utc of each guest query).
lwfc_super's stdout times are the guest's CLOCK_MONOTONIC: the START line kept in policy.json carries one as lwfc_super
printed it, the others stay in run_shift.py's records, and none is compared with a host time. Nothing here is
simulated time. Python 3.12 standard library only.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import inspect
import json
from pathlib import Path
import re
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from runtime.lwfc import contract  # noqa: E402
from runtime.lwfc import guest  # noqa: E402
from runtime.lwfc import model as site_model  # noqa: E402
from runtime.lwfc import run_shift  # noqa: E402

SCHEMA = "loadwise-lwfc-policy-shift/1"
# The project's label for everything from the development guest: lwfc_image.py's push records and the owner
# configuration that lwfc_image.py pin writes (DEV_LABEL) carry the same one.
LABEL = "demonstration, not registered"
PURPOSE = ("development pilot under a security policy: one shift of runtime/lwfc/run_shift.py (unchanged, --pilot) on "
           "the policy development guest loadwise-lwfc-dev, with lwfc_super started under a security type; not "
           "registered evidence")
DEFAULT_TYPE = "lwfc_t"
TYPE_NAME = re.compile(r"[a-z][a-z0-9_]{0,62}")
# The development guest: runtime/lwfc/lwfc_image.py pin (branch lwfc/policy-image) writes the owner configuration into
# its session folder with both values. The guests that hold evidence, by folder and host name.
DEV_FOLDER = "lwfc-policy-dev-v1"
DEV_HOSTNAME = "loadwise-lwfc-dev"
DEV_LABEL = "demonstration, not registered"
PROTECTED = ("rover-8.0.6-v1", "loadwise-rover", "scout-service-v1", "loadwise-scout")
# run_shift.py puts a --pilot run into build/lwfc-dev/<run>/ of its checkout; this tool accepts no other place for one.
PILOTS = ROOT / "build/lwfc-dev"
# Rules of run_shift.run() that this tool applies before its first guest contact (the tests compare each with
# run_shift.py itself): the run id pattern, the UTC stamp at the end of a run id that run_shift.py makes up, and a host
# monotonic clock of FINE_CLOCK_S or better for a guest run unless --allow-coarse-clock.
RUN_ID = re.compile(r"[a-z0-9][a-z0-9-]{0,47}")
RUN_STAMP = "%Y%m%dt%H%M%Sz"
FINE_CLOCK_S = 0.001
# guest.Shell's stream, and the start command of GuestController.prepare in run_shift.py (unchanged).
SHELL_COMMAND = "exec /bin/sh"
REMOTE = re.escape(contract.REMOTE_DIR.replace("{run}", "")) + r"[a-z0-9][a-z0-9-]{0,47}"
START_COMMAND = re.compile(r"cd (?P<remote>%s) && echo LWFC_SUPER_PID \$\$ && exec \./%s (?P<args>[A-Za-z0-9_./= -]+)"
                           % (REMOTE, re.escape(contract.SUPER)))
TYPED_START = "cd %s && echo LWFC_SUPER_PID $$ && exec on -T %s ./%s %s"
POLICY_COMMAND = "uname -n && secpol -Q"
TYPES_COMMAND = "pidin -f a_n | grep lwfc_"
# secpol -Q of the SDP 8.0, as runtime/lwfc/lwfc_image.py (branch lwfc/policy-image) reads it: "policy id:<hex>", with
# " (immutable)" when the id's most significant bit is set; "policy id:0" when no policy is in force.
POLICY_LINE = re.compile(r"^policy id:([0-9A-Fa-f]{1,8})( \(immutable\))?\r?$", re.M)
IMMUTABLE_BIT = 0x80000000
EXPECT_ID = re.compile(r"(?:0[xX])?([0-9A-Fa-f]{1,8})")
MARKER = re.compile(r"LWFC_SUPER_PID ([1-9][0-9]*)")
EVENT = re.compile(r"LWFC1 (SUPER|TRAFFIC|CELL|GW|STATUSD) [0-9]+ ([A-Z_]+) (\S+) ([0-9]+)(?: .*)?")
TYPE_ROW = re.compile(r"\s*([0-9]+)\s+(\S+)\s+(\S+)\s*")
ADDRESS = "<guest address from the owner configuration>"
START_WAIT_S = 10.0     # after prepare() returned, for lwfc_super's START line
READY_WAIT_S = 20.0     # then for the READY lines of the six children
QUERY_TIMEOUT_S = 30.0  # each one-shot SSH login of this tool
EXIT_POLICY_RECORD = 3
# OpenSSH exits 255 when the client itself fails; its message is never recorded, only one of these kinds.
SSH_FAILED = 255
SSH_FAILURES = (("host key verification failed", "host-key verification failed"), ("permission denied", "authentication refused"),
                ("connection timed out", "connection timed out"), ("connection refused", "connection refused"),
                ("no route to host", "no route to host"), ("bad permissions", "identity-file permissions"),
                ("connection closed", "connection closed"), ("connection reset", "connection reset"))
# Workstation paths: the rule of scripts/check_repo_hygiene.py WORKSTATION_PATH, and home folders to scrub from errors.
WORKSTATION = re.compile(r"file:///[A-Za-z]:[\\/]|[A-Za-z]:(?:\\\\|\\|/)+[Uu]sers(?:\\\\|\\|/)|/home/[A-Za-z0-9_.-]+/|/Users/[A-Za-z0-9_.-]+/")
HOME = re.compile(r"(?i)\b[a-z]:[\\/]+users[\\/]+[^\\/\s\"']+|/home/[^/\s\"']+|/Users/[^/\s\"']+")
CLOCKS = ("host UTC wall clock of this workstation: started_utc, finished_utc and host_utc of each guest query. "
          "lwfc_super's stdout times are the guest's CLOCK_MONOTONIC in ms: the START line in pids.lines carries one as "
          "lwfc_super printed it (its third field); the other lines stay in run_shift.py's records "
          "(controller/super.ndjson, written when the run completes). No guest time is compared with a host time. "
          "No simulated time here.")
NOTE = ("run.json, actions.ndjson and the other files of the run folder are run_shift.py's own records, and run_shift.py "
        "does not know of the type: the super_start action in actions.ndjson shows ./lwfc_super without on -T, and "
        "run.json's controller.super_args (written only when the run completes) holds lwfc_super's argument template "
        "only. start_command.sent here is what was sent. policy.json is written after run.json and check.json, so "
        "run.json's files_sha256 does not list it; run.sha256 binds it to run.json instead.")
PIDS_SOURCE = ("lwfc_super's stdout as this tool read it during the run (guest.Stream, addresses redacted): the "
               "LWFC_SUPER_PID line that the guest shell printed before exec, and lwfc_super's own START line; both are "
               "in lines. run_shift.py writes that stdout to controller/super.ndjson only when the run completes "
               "(GuestController.finish()), so after a stop lines is the only copy.")


class Refused(SystemExit):
    """A refusal or a stopped run, with its reason. Raised before any guest contact, or inside the run before a
    command of another shape is sent; inside run_shift.run() it takes run_shift's own failure path."""

    def __init__(self, message):
        super().__init__("policy_shift: " + message)


def utc():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def lf_sha256(path):
    return hashlib.sha256(Path(path).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def say(text):
    print(guest.redact("policy_shift: " + str(text)), flush=True)


def hex_id(value):
    return None if value is None else "0x%08x" % value


def policy_id(text):
    """(id, immutable) from secpol -Q's output, or None unless it holds exactly one policy line whose " (immutable)"
    agrees with the id's most significant bit."""
    found = POLICY_LINE.findall(text or "")
    if len(found) != 1:
        return None
    value, immutable = int(found[0][0], 16), bool(found[0][1])
    return (value, immutable) if immutable == bool(value & IMMUTABLE_BIT) else None


def expected_id(text):
    m = EXPECT_ID.fullmatch(text or "")
    if not m or int(m.group(1), 16) == 0:
        raise Refused("--expect-policy-id takes the id of a pushed policy as secpol -Q prints it: 1 to 8 hex digits, "
                      "optionally after 0x, not 0")
    return int(m.group(1), 16)


def protected_name(*paths):
    """The name of a guest that holds evidence in one of the paths (case-insensitive), or None."""
    for path in paths:
        text = str(path).replace("\\", "/").casefold()
        for name in PROTECTED:
            if name in text:
                return name
    return None


def below(path, folder):
    """True when path lies strictly below folder, both resolved (a relative path is taken from the working folder)."""
    return Path(folder).resolve() in Path(path).resolve().parents


def place(path):
    """A path for the records: relative to the checkout, else only its name (no workstation path)."""
    path = Path(path).resolve()
    try:
        return path.relative_to(ROOT).as_posix()
    except ValueError:
        return path.name


def scrub(text):
    """Text for a record: addresses redacted, the checkout and home folders replaced."""
    text = guest.redact(str(text))
    for root in sorted({str(ROOT), ROOT.as_posix()}, key=len, reverse=True):
        text = text.replace(root, "<checkout>")
    return HOME.sub("<home>", text)


def without_address(text, address):
    """The guest's address from the owner configuration replaced by ADDRESS; any other address redacted."""
    if address:
        text = re.sub(r"(?<![0-9.])%s(?![0-9])" % re.escape(address), ADDRESS, text)
    return guest.redact(text)


def ssh_failure(stderr):
    text = (stderr or "").casefold()
    return "ssh failed: " + next((kind for needle, kind in SSH_FAILURES if needle in text), "other (message not recorded)")


def failure_text(exc):
    if isinstance(exc, SystemExit):
        text = exc.code if isinstance(exc.code, str) else "exit %s" % exc.code
    elif isinstance(exc, KeyboardInterrupt):
        text = "interrupted"
    else:
        text = guest.safe_error(exc)
    return scrub(text)


def check_owner_config(path):
    """The owner configuration of the policy development guest, checked without contacting anything."""
    raw = Path(path)
    resolved = raw.resolve()
    found = protected_name(raw, resolved)
    if found:
        raise Refused("the owner configuration's path names %s, a guest that holds evidence; this tool runs only on "
                      "the policy development guest %s" % (found, DEV_HOSTNAME))
    if not any(parent.name.casefold() == DEV_FOLDER for parent in resolved.parents):
        raise Refused("the owner configuration lies outside a folder named %s (the policy development guest's session "
                      "folder, where lwfc_image.py pin writes it)" % DEV_FOLDER)
    try:
        owner = json.loads(resolved.read_bytes())
    except (OSError, ValueError):
        raise Refused("the owner configuration cannot be read as JSON") from None
    if not isinstance(owner, dict) or owner.get("hostname") != DEV_HOSTNAME or owner.get("label") != DEV_LABEL:
        raise Refused("the owner configuration does not carry \"hostname\": \"%s\" and \"label\": \"%s\" (lwfc_image.py "
                      "pin writes both)" % (DEV_HOSTNAME, DEV_LABEL))
    for key, what in (("identity_file", "identity file"), ("known_hosts", "known_hosts file")):
        value = owner.get(key)
        if not isinstance(value, str) or not value.strip():
            raise Refused("the owner configuration names no %s" % what)
        try:
            resolved_value = Path(value).resolve()
        except (OSError, ValueError):
            raise Refused("the %s named by the owner configuration is not a usable path" % what) from None
        found = protected_name(value, resolved_value)
        if found:
            raise Refused("the %s named by the owner configuration lies in %s, a guest that holds evidence" % (what, found))
    return owner


def check_bundle(bundle):
    """The checks of the QNX build that GuestController.prepare() makes before its first guest contact: every binary in
    --bundle, a receipt build.json there, and each binary's SHA-256 equal to the receipt's elf_sha256."""
    bundle = Path(bundle)
    remedy = " (default %s/); build it with runtime/lwfc/build_lwfc.py --qnx-target" % place(run_shift.QNX_BUNDLE)
    for name in run_shift.QNX_BINARIES:
        if not (bundle / name).is_file():
            raise Refused("%s is missing from the QNX build of --bundle%s" % (name, remedy))
    try:
        recorded = json.loads((bundle / "build.json").read_text(encoding="utf-8")).get("elf_sha256")
    except (OSError, ValueError, AttributeError):
        raise Refused("the QNX build of --bundle has no readable receipt build.json" + remedy) from None
    if not isinstance(recorded, dict):
        raise Refused("the receipt build.json of --bundle has no elf_sha256" + remedy)
    for name in run_shift.QNX_BINARIES:
        if recorded.get(name) != guest.sha256(bundle / name):
            raise Refused("%s of --bundle is missing from its receipt build.json or differs from it%s" % (name, remedy))


def check_run_shift_rules(args):
    """run_shift.py's own refusals before its first guest contact, made here before this tool's first login; run_shift.py
    makes them again. In run_shift.run(): the fault case and its shift, the shift file, the host clock and the run id,
    also the one it makes up without --run-id; in GuestController.prepare(): the QNX build. The fault case and the shift
    are read with run_shift.py's own functions, so their errors are run_shift.py's own messages."""
    model = site_model.load()
    fault = run_shift.load_fault(args.fault) if args.fault else None
    if fault and Path(args.shift).resolve() != (run_shift.ROOT / fault["base_shift"]).resolve():
        raise Refused("fault case %s runs on %s; run_shift.py refuses it on another shift" % (fault["id"], fault["base_shift"]))
    shift = run_shift.load_shift(args.shift, model)
    clock = time.get_clock_info("monotonic")
    if clock.resolution > FINE_CLOCK_S and not args.allow_coarse_clock:
        raise Refused("the host monotonic clock (%s) advances in %.3f ms steps; run_shift.py needs %g ms or better for a "
                      "guest run (CPython before 3.13 on Windows uses GetTickCount64: run with 3.13 or later; "
                      "--allow-coarse-clock is for development only)"
                      % (clock.implementation, clock.resolution * 1000, FINE_CLOCK_S * 1000))
    if not args.run_id:
        made_up = "-".join(x for x in ("pilot", shift["id"], fault["id"] if fault else None,
                                       datetime.now(timezone.utc).strftime(RUN_STAMP)) if x)
        if not RUN_ID.fullmatch(made_up):
            raise Refused("without --run-id, run_shift.py would name this run %s, which its own run id rule refuses "
                          "(lower-case letters, digits and '-', at most 48 characters); give a --run-id" % made_up)
    check_bundle(args.bundle)


def super_state(lines):
    """From lwfc_super's stdout: the marker pid and its line, lwfc_super's START pid and its line, the latest SPAWN pid
    of each role and the (name, pid) pairs that printed READY."""
    state = dict(marker=None, marker_line=None, start=None, start_line=None, spawned={}, ready=set())
    for line in lines:
        m = MARKER.fullmatch(line or "")
        if m:
            if state["marker"] is None:
                state["marker"], state["marker_line"] = int(m.group(1)), line
            continue
        m = EVENT.fullmatch(line or "")
        if not m:
            continue
        proc, event, name, pid = m.group(1), m.group(2), m.group(3), int(m.group(4))
        if proc == "SUPER" and event == "START" and name == contract.SUPER:
            if state["start"] is None:
                state["start"], state["start_line"] = pid, line
        elif proc == "SUPER" and event == "SPAWN":
            state["spawned"][name] = pid
        elif event == "READY":
            state["ready"].add((name, pid))
    return state


def all_ready(state):
    """lwfc_super started and the latest process of each of its six roles printed READY."""
    return state["start"] is not None and all(
        role in state["spawned"] and (role, state["spawned"][role]) in state["ready"] for role in contract.ROLES)


def start_template(args, run_id):
    """The start command as GuestController would build it (for --dry-run only), the address replaced."""
    super_args = args.super_args + ("" if args.bind_any or "{bind}" in args.super_args else " " + contract.SUPER_BIND_ARGS)
    remote = contract.REMOTE_DIR.format(run=run_id)
    try:
        template = super_args.format(run=run_id, dir=remote, port=args.port or contract.UDP_PORT, bind="{bind}")
    except (KeyError, IndexError, ValueError):
        template = super_args
    return remote, template.replace("{bind}", ADDRESS)


def masked(forwarded):
    """run_shift.py's arguments for printing, the owner configuration's path left out."""
    out, hide = [], False
    for token in forwarded:
        name = token.split("=", 1)[0]
        if hide:
            out.append("<owner configuration>")
            hide = False
        elif len(name) >= 4 and "--owner-config".startswith(name):
            out.append(name + "=<owner configuration>" if "=" in token else token)
            hide = "=" not in token
        else:
            out.append(scrub(token))
    return out


class PolicyShift:
    """One policy shift: the checks before it, the patches during it, the guest queries and policy.json."""

    def __init__(self, security_type=DEFAULT_TYPE, expect=None, dry_run=False, guest_factory=None, original_run=None,
                 start_wait_s=START_WAIT_S, ready_wait_s=READY_WAIT_S, forwarded=()):
        self.type, self.expect, self.dry_run = security_type, expect, dry_run
        self.guest_factory = guest_factory or guest.Guest
        self.original_run = original_run or run_shift.run
        self.start_wait_s, self.ready_wait_s = start_wait_s, ready_wait_s
        self.forwarded = list(forwarded)
        self.query_guest = None
        self.patches = []
        self.controller = self.out = self.run_id = None
        self.commands, self.rewrites, self.shells = None, 0, 0
        self.pids = self.types = self.stopped = None
        self.before = self.after = None
        self.problems = []
        self.started_utc = None

    # ---- run_shift.main() calls this in place of run_shift.run, with run_shift.py's own parsed arguments ----------
    def run(self, args):
        self.check_arguments(args)
        query_guest = self.guest_factory(args.owner_config)  # reads the owner configuration as guest.Guest does; no contact
        if self.dry_run:
            self.print_plan(args)
            return 0
        self.started_utc = utc()
        self.query_guest = query_guest
        self.before = self.query("before the shift")
        self.check_before()
        say("policy id %s in force on %s%s; lwfc_super starts under type %s; run_shift.py runs as a development pilot "
            "(--pilot)" % (self.before["policy_id"], DEV_HOSTNAME, ", as expected" if self.expect is not None else "", self.type))
        code, failure = None, None
        self.install()
        try:
            code = self.original_run(args)
        except BaseException as exc:
            failure = exc
            raise
        finally:
            self.restore()
            self.conclude(code, failure)
        return code if code != 0 else (EXIT_POLICY_RECORD if self.problems else 0)

    # ---- before any guest contact --------------------------------------------------------------------------------
    def check_arguments(self, args):
        if getattr(args, "stand_in", False) or not getattr(args, "owner_config", None):
            raise Refused("only --owner-config: the host stand-in runs no QNX security policy")
        if not args.pilot:
            raise Refused("--pilot is not set; a policy shift is always a development pilot")
        if args.run_id and not RUN_ID.fullmatch(args.run_id):
            raise Refused("--run-id must be lower-case letters, digits and '-', at most 48 characters (run_shift.py's rule)")
        if args.out is not None:
            if not below(args.out, PILOTS):
                raise Refused("--out must name a new folder under build/lwfc-dev/ of this checkout (a relative --out is "
                              "taken from the working folder); a policy shift is a development pilot and is never "
                              "written into results/ or into another checkout (default build/lwfc-dev/<run>/)")
            if Path(args.out).exists():
                raise Refused("--out exists; run_shift.py writes every run into a new folder")
        elif args.run_id and (PILOTS / args.run_id).exists():
            raise Refused("build/lwfc-dev/%s exists; run_shift.py writes every run into a new folder" % args.run_id)
        if guest.has_address(args.super_args):
            raise Refused("--super-args must not contain an address (run_shift.py refuses it too)")
        check_owner_config(args.owner_config)
        check_run_shift_rules(args)

    def print_plan(self, args):
        run_id = args.run_id or "<run>"
        folder = place(args.out) if args.out else "build/lwfc-dev/%s" % run_id
        remote, template = start_template(args, run_id)
        say("dry run: nothing is contacted, started or written")
        say("checked without a guest: this tool's refusals, and run_shift.py's shift, fault case, host clock, run id, owner "
            "configuration and QNX build checks")
        say("owner configuration: in a folder named %s, hostname %s, label '%s', no path of a guest that holds evidence"
            % (DEV_FOLDER, DEV_HOSTNAME, DEV_LABEL))
        say("1. one SSH login: %s (it must print %s and a policy id other than 0%s)"
            % (POLICY_COMMAND, DEV_HOSTNAME, ", equal to %s" % hex_id(self.expect) if self.expect is not None else ""))
        say("2. run_shift.main() with: --pilot %s" % " ".join(masked(self.forwarded)))
        say("3. lwfc_super is started with: " + TYPED_START % (remote, self.type, contract.SUPER, template))
        say("   instead of run_shift.py's:  cd %s && echo LWFC_SUPER_PID $$ && exec ./%s %s" % (remote, contract.SUPER, template))
        say("4. after prepare(): the START pid must equal the LWFC_SUPER_PID pid; once all %d LWFC processes are READY, "
            "one SSH login: %s" % (1 + len(contract.ROLES), TYPES_COMMAND))
        say("5. after run_shift.py: one SSH login: %s; then %s/policy.json in this checkout (run id %s)"
            % (POLICY_COMMAND, folder, args.run_id or "as run_shift.py chooses it"))

    # ---- one-shot guest queries (guest.Guest; not run_shift.py's records or timing) --------------------------------
    def query(self, when):
        record = dict(when=when, command=POLICY_COMMAND, host_utc=utc())
        r = self._one_shot(POLICY_COMMAND, record)
        if r is None:
            return record
        out = guest.redact(r.stdout or "")
        lines = [line.strip() for line in out.splitlines() if line.strip()]
        found = policy_id(out)
        named = bool(lines) and lines[0] == DEV_HOSTNAME
        record.update(hostname=DEV_HOSTNAME if named else None, hostname_matches=named,
                      policy_line=next((line for line in lines if POLICY_LINE.fullmatch(line)), None) if found else None,
                      policy_id=hex_id(found[0]) if found else None, immutable=found[1] if found else None)
        return record

    def _one_shot(self, command, record):
        try:
            r = self.query_guest.run(command, timeout=QUERY_TIMEOUT_S, check=False)
        except subprocess.TimeoutExpired:
            record.update(exit=None, error="no answer within %g s" % QUERY_TIMEOUT_S)
            return None
        except (OSError, subprocess.SubprocessError, ValueError) as exc:
            record.update(exit=None, error=type(exc).__name__)
            return None
        record["exit"] = r.returncode
        if r.returncode == SSH_FAILED:
            record["error"] = ssh_failure(r.stderr)
        return r

    def check_before(self):
        b = self.before
        if b.get("error") or b.get("exit") != 0:
            raise Refused("the policy query failed (%s); nothing was started" % (b.get("error") or "exit %s" % b.get("exit")))
        if not b["hostname_matches"]:
            raise Refused("the guest of this owner configuration does not print %s for uname -n; nothing was started"
                          % DEV_HOSTNAME)
        if b["policy_id"] is None:
            raise Refused("secpol -Q printed no policy id in the SDP 8.0 format; nothing was started")
        if int(b["policy_id"], 16) == 0:
            raise Refused("secpol -Q reports policy id 0: no security policy is in force on the guest (push one with "
                          "lwfc_image.py push); nothing was started")
        if self.expect is not None and int(b["policy_id"], 16) != self.expect:
            raise Refused("secpol -Q reports policy id %s, not the expected %s; nothing was started"
                          % (b["policy_id"], hex_id(self.expect)))

    # ---- the patches, for the run only ---------------------------------------------------------------------------
    def install(self):
        self._set(run_shift, "GuestController", self.controller_class(run_shift.GuestController))
        self._set(guest, "Stream", self.stream_factory(guest.Stream))

    def _set(self, owner, name, value):
        self.patches.append((owner, name, getattr(owner, name)))
        setattr(owner, name, value)

    def restore(self):
        while self.patches:
            owner, name, value = self.patches.pop()
            setattr(owner, name, value)

    def controller_class(self, base):
        """run_shift.py's GuestController, unchanged, followed by this tool's checks once prepare() has returned."""
        session, signature = self, inspect.signature(base.__init__)

        class PolicyGuestController(base):
            def __init__(self, *args, **kwargs):
                try:
                    bound = signature.bind(self, *args, **kwargs).arguments
                    session.out, session.run_id = Path(bound["out"]), bound["run_id"]
                except (TypeError, KeyError):
                    pass
                super().__init__(*args, **kwargs)
                session.controller = self

            def prepare(self, duration_s):
                super().prepare(duration_s)
                session.after_prepare(self)

        return PolicyGuestController

    def stream_factory(self, original):
        """guest.Stream for the run: guest.Shell's stream unchanged, lwfc_super's start command with on -T."""
        session = self

        def stream(guest_obj, command, stdin=True):
            if command == SHELL_COMMAND:
                session.shells += 1
                return original(guest_obj, command, stdin)
            return original(guest_obj, session.typed_start(command, getattr(guest_obj, "address", None)), stdin)
        return stream

    def typed_start(self, command, address):
        """The one rewrite: `exec ./lwfc_super` becomes `exec on -T <type> ./lwfc_super`; anything else is refused."""
        m = START_COMMAND.fullmatch(command)
        if not m:
            raise Refused("run_shift.py asked for a guest stream that is neither guest.Shell's nor the lwfc_super start "
                          "command 'cd <dir> && echo LWFC_SUPER_PID $$ && exec ./%s <args>' (%s); nothing was sent"
                          % (contract.SUPER, without_address(command, address)[:200]))
        if self.rewrites:
            raise Refused("a second lwfc_super start command in one run; nothing was sent")
        remote = getattr(self.controller, "remote", None)
        if remote is not None and m.group("remote") != remote:
            raise Refused("the start command's folder is not the folder this run deployed; nothing was sent")
        typed = TYPED_START % (m.group("remote"), self.type, contract.SUPER, m.group("args"))
        if typed.replace("on -T %s " % self.type, "", 1) != command:
            raise Refused("internal: the typed start command differs from run_shift.py's in more than on -T")
        self.rewrites += 1
        self.commands = dict(run_shift=without_address(command, address), sent=without_address(typed, address))
        return typed

    # ---- after run_shift's prepare(): the pid check and the type snapshot ----------------------------------------
    def after_prepare(self, controller):
        stream, marker = controller.super, controller.super_pid
        state = self.wait(stream, lambda s: s["start"] is not None, self.start_wait_s)
        start = state["start"]
        self.pids = dict(marker_pid=marker, start_pid=start, equal=marker is not None and start == marker,
                         lines=[line for line in (state["marker_line"], state["start_line"]) if line], source=PIDS_SOURCE)
        if not self.pids["equal"]:
            if start is None:
                # abort() keeps the marker pid: without a START line it is the only pid known
                reason = "lwfc_super printed no START line within %g s after prepare() returned" % self.start_wait_s
            else:
                reason = ("lwfc_super's START line reports pid %d, the LWFC_SUPER_PID marker pid %d: on -T did not exec "
                          "lwfc_super in place" % (start, marker))
                controller.super_pid = start  # so that run_shift's abort() sends its kill -TERM to lwfc_super itself
            self.stopped = dict(reason=reason, by="this tool, after GuestController.prepare() returned and before the "
                                "plant paired", path="run_shift.run()'s failure path: run.json status failed with this "
                                "reason, then GuestController.abort()", abort_signals_pid=controller.super_pid)
            self.problems.append("stopped: " + reason)
            raise Refused("stopped the run: " + reason)
        say("lwfc_super pid %d: its START line and the LWFC_SUPER_PID marker agree" % start)
        state = self.wait(stream, all_ready, self.ready_wait_s)
        self.types = self.type_snapshot(state)

    @staticmethod
    def wait(stream, done, timeout_s):
        deadline = time.monotonic() + timeout_s
        while True:
            state = super_state(line for _, line in list(stream.captured))
            if done(state) or time.monotonic() >= deadline:
                return state
            time.sleep(0.02)

    def type_snapshot(self, state):
        ready = all_ready(state)
        record = dict(command=TYPES_COMMAND, host_utc=utc(), all_ready=ready,
                      when=("after lwfc_super and its %d children printed READY" % len(contract.ROLES) if ready else
                            "after %g s without every READY line" % self.ready_wait_s) +
                           ", after GuestController.prepare() and before the plant paired")
        if not ready:
            self.problems.append("not every LWFC process printed READY before the type snapshot")
        r = self._one_shot(TYPES_COMMAND, record)
        lines = [line.rstrip() for line in guest.redact(r.stdout or "").splitlines() if line.strip()] if r is not None else []
        rows = {}
        for line in lines:
            m = TYPE_ROW.fullmatch(line)
            if m:
                rows[int(m.group(1))] = m.group(2)
        wanted = [(contract.SUPER, state["start"])] + [(role, state["spawned"].get(role)) for role in contract.ROLES]
        processes = [dict(process=name, pid=pid, type=rows.get(pid) if pid else None) for name, pid in wanted]
        typed = sum(1 for p in processes if p["type"] == self.type)
        record.update(lines=lines, processes=processes, of_type=typed, all_of_type=typed == len(processes))
        if not record["all_of_type"]:
            self.problems.append("%d of %d LWFC processes are of type %s in the snapshot" % (typed, len(processes), self.type))
        say("type snapshot: %d of %d LWFC processes are of type %s" % (typed, len(processes), self.type))
        return record

    # ---- after run_shift.py returned or failed ----------------------------------------------------------------------
    def conclude(self, code, failure):
        """The policy query again and policy.json. Never raises: run_shift.py's own outcome stays in charge."""
        try:
            if self.out is None:
                self.problems.append("no run folder: run_shift.py stopped before it created its guest controller")
                say("run_shift.py stopped before it created its guest controller: nothing was started on the guest, "
                    "and there is no run folder for policy.json")
                return
            self.after = self.query("after the shift")
            a = self.after
            if a.get("error") or a.get("exit") != 0 or a.get("policy_id") is None:
                self.problems.append("the policy query after the shift gave no policy id")
            elif not a["hostname_matches"]:
                self.problems.append("the guest did not print %s for uname -n after the shift" % DEV_HOSTNAME)
            elif a["policy_id"] != self.before["policy_id"]:
                self.problems.append("the policy id changed: %s before the shift, %s after it"
                                     % (self.before["policy_id"], a["policy_id"]))
            if failure is None and self.rewrites != 1:
                self.problems.append("lwfc_super's start command was rewritten %d times, not once" % self.rewrites)
            self.write_record(code, failure)
        except Exception as exc:
            if isinstance(exc, FileExistsError):
                reason = "it exists already, and it is never overwritten"
            elif isinstance(exc, OSError):
                reason = type(exc).__name__
            else:
                reason = scrub(str(exc)) or type(exc).__name__
            self.problems.append("policy.json not written: " + reason)
            say("policy.json not written: " + reason)

    def write_record(self, code, failure):
        out = self.out
        receipt_path, check_path = out / "run.json", out / "check.json"
        receipt = json.loads(receipt_path.read_text(encoding="utf-8")) if receipt_path.is_file() else {}
        check = json.loads(check_path.read_text(encoding="utf-8")) if check_path.is_file() else None
        # Text copied from run_shift.py's records: an address or workstation path in it is redacted here and reported.
        copied = {}
        for source, data, key in (("run.json", receipt, "status"), ("run.json", receipt, "purpose"),
                                  ("run.json", receipt, "label"), ("check.json", check or {}, "verdict")):
            value = data.get(key)
            if isinstance(value, str) and scrub(value) != value:
                value = scrub(value)
                self.problems.append("%s's %s held an address or a workstation path; policy.json has it redacted"
                                     % (source, key))
            copied[key] = value
        record = dict(
            schema=SCHEMA, label=LABEL, purpose=PURPOSE, started_utc=self.started_utc, finished_utc=utc(), clocks=CLOCKS,
            guest=dict(hostname=DEV_HOSTNAME, owner_config_folder=DEV_FOLDER, owner_config_label=DEV_LABEL,
                       address="from the owner configuration (not recorded)"),
            run=dict(run_id=self.run_id, folder=place(out), run_shift_exit=code if failure is None else None,
                     run_shift_error=failure_text(failure) if failure is not None else None,
                     status=copied["status"], purpose=copied["purpose"], label=copied["label"],
                     sha256=run_shift.sha256(receipt_path) if receipt_path.is_file() else None,
                     check_verdict=copied["verdict"] if check else None,
                     check_sha256=run_shift.sha256(check_path) if check else None),
            type=self.type,
            start_command=dict(self.commands or dict(run_shift=None, sent=None), rewrites=self.rewrites,
                               shell_streams_unchanged=self.shells,
                               change="'exec ./lwfc_super' became 'exec on -T %s ./lwfc_super'; nothing else that "
                                      "run_shift.py sent was changed" % self.type),
            pids=self.pids,
            policy=dict(expected_id=hex_id(self.expect), before=self.before, after=self.after,
                        unchanged=bool(self.after) and self.after.get("policy_id") is not None
                        and self.after.get("policy_id") == self.before.get("policy_id")),
            types=self.types,
            stopped=self.stopped,
            problems=list(self.problems),
            ok=failure is None and code == 0 and not self.problems,
            note=NOTE,
            tool=dict(file=place(__file__), sha256_lf=lf_sha256(__file__)))
        text = json.dumps(record, indent=1, allow_nan=False) + "\n"
        if guest.has_address(text) or WORKSTATION.search(text):
            raise ValueError("the record would hold an address or a workstation path")
        with open(out / "policy.json", "x", encoding="utf-8", newline="\n") as f:  # never overwritten
            f.write(text)
        say("%s/policy.json: policy %s before, %s after; %s" % (
            place(out), self.before.get("policy_id"), (self.after or {}).get("policy_id"),
            "no problem" if not self.problems else "; ".join(self.problems)))


def parser():
    p = argparse.ArgumentParser(prog="python -m runtime.lwfc.policy_shift", description=__doc__, allow_abbrev=False,
                                formatter_class=argparse.RawDescriptionHelpFormatter,
                                epilog="Every other argument is run_shift.py's (python runtime/lwfc/run_shift.py --help); "
                                       "--pilot is added.")
    p.add_argument("--type", default=DEFAULT_TYPE, help="security type of lwfc_super (on -T; default %(default)s)")
    p.add_argument("--expect-policy-id", metavar="HEX", help="the policy id secpol -Q must report before the shift")
    p.add_argument("--dry-run", action="store_true", help="print what would run; contact nothing")
    p.add_argument("--no-pilot", "--registered", dest="not_pilot", action="store_true",
                   help="refused: a policy shift is always a development pilot")
    return p


def main(argv=None, *, guest_factory=None, original_run=None, start_wait_s=START_WAIT_S, ready_wait_s=READY_WAIT_S):
    """Run one policy shift; returns the exit status (an int, or the message of a refusal)."""
    own, forwarded = parser().parse_known_args(list(sys.argv[1:] if argv is None else argv))
    try:
        if own.not_pilot:
            raise Refused("a policy shift is always a development pilot: --pilot is forced (output build/lwfc-dev/<run>/ "
                          "or --out, never results/lwfc)")
        if not TYPE_NAME.fullmatch(own.type or ""):
            raise Refused("--type takes a security type name matching %s, such as %s" % (TYPE_NAME.pattern, DEFAULT_TYPE))
        expect = expected_id(own.expect_policy_id) if own.expect_policy_id is not None else None
        session = PolicyShift(own.type, expect, own.dry_run, guest_factory, original_run, start_wait_s, ready_wait_s,
                              forwarded)
        saved = sys.argv, run_shift.run
        sys.argv, run_shift.run = [str(Path(run_shift.__file__)), "--pilot", *forwarded], session.run
        try:
            run_shift.main()
        finally:
            sys.argv, run_shift.run = saved
    except SystemExit as exc:
        return exc.code
    return 0


if __name__ == "__main__":
    sys.exit(main())
