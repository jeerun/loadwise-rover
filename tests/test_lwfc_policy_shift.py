"""runtime/lwfc/policy_shift.py on the host, with fakes only: no ssh, no scp and no process on any guest.

policy_shift.py runs one run_shift.py shift on the policy development guest with lwfc_super under a security type
(on -T). These tests answer on the host everything a guest would answer: guest.Stream (the runner's two shells and
lwfc_super's stdout), guest.Guest's identity, deploy, copies and one-shot commands, and lwfc_gw's READY on loopback UDP.
guest.py's subprocess module is replaced by a guard that fails the test if ssh or scp would start. The tests compare
a run through the tool with a run of the unchanged runner (one command differs), and check the refusals, --pilot,
the policy id checks, the pid check, policy.json and that every patched attribute is restored. Host test, standard
library only:

  python -m unittest discover -s tests -p test_lwfc_policy_shift.py
"""
import contextlib
import inspect
import io
import ipaddress
import json
import os
from pathlib import Path
import queue
import re
import socket
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from runtime.lwfc import contract, guest, policy_shift, run_shift  # noqa: E402

LOOPBACK = str(ipaddress.IPv4Address(0x7F000001))  # assembled at run time: the repository holds no address literal
SMOKE = ROOT / "tests/lwfc/shift_smoke.json"
DOC = ROOT / "runtime/lwfc/POLICY_SHIFT.md"
RUN_ID = "pilot-policy-test"
REMOTE = contract.REMOTE_DIR.format(run=RUN_ID)
MARKER_PID = 40961
CHILD_PIDS = {role: 41000 + n for n, role in enumerate(contract.ROLES)}
PROC = {"lwfc_traffic": "TRAFFIC", "lwfc_gw": "GW", "lwfc_statusd": "STATUSD"}  # the cells print CELL
POLICY, OTHER_POLICY = "policy id:5eed0001", "policy id:5eed0002"  # made-up ids for these tests
# The commands as the fakes recognise them, written out here (not taken from the tool), so that a change in the tool
# shows: guest.Shell's stream, and the tool's two one-shot commands.
SHELL, POLICY_COMMAND, TYPES_COMMAND = "exec /bin/sh", "uname -n && secpol -Q", "pidin -f a_n | grep lwfc_"
RUN_SHIFT_PILOT_PURPOSE = "guest development pilot (not registered evidence)"  # run.json purpose of a --pilot run
# The last push record of the orchestrator's policy session (branch lwfc/policy-image), named by POLICY_SHIFT.md.
PUSH_RECORD = "results/lwfc-dev-guest/pushes/push-p1-single-sshd3-probes-gw-mutable-20261202t002138z.json"
PILOTS = policy_shift.PILOTS  # read before any test patches it (world() points it to a temporary folder)
# The policy development guest's host name and the project's label for everything from it, as the push records of
# lwfc_image.py and the owner configuration that lwfc_image.py pin writes carry them (branch lwfc/policy-image).
DEV_GUEST, DEV_GUEST_LABEL = "loadwise-lwfc-dev", "demonstration, not registered"


class NoProcesses:
    """guest.py's subprocess module in these tests: every attribute except the two that start a process."""

    def __getattr__(self, name):
        return getattr(subprocess, name)

    def run(self, *args, **kwargs):
        raise AssertionError("guest.py tried to start a process (ssh or scp)")

    Popen = run


class NoSleep:
    """run_shift's time module without sleep (GuestController.abort() waits for the set to stop)."""

    def __getattr__(self, name):
        return getattr(time, name)

    @staticmethod
    def sleep(seconds):
        pass


class FakeGuest:
    """Answers on the host what run_shift.py and policy_shift.py would send to a guest, and records all of it."""

    def __init__(self, start_pid=MARKER_PID, ready=True, policies=(POLICY, POLICY), hostname=DEV_GUEST,
                 types_by_pid=None, policy_exit=0, stderr="", hostnames=None, ready_delay_s=0.0):
        self.start_pid, self.ready, self.policies = start_pid, ready, list(policies)
        self.hostname, self.types_by_pid, self.policy_exit, self.stderr = hostname, dict(types_by_pid or {}), policy_exit, stderr
        self.hostnames = list(hostnames) if hostnames is not None else None  # one per policy query, else hostname
        self.ready_delay_s = ready_delay_s  # the READY lines come this much later than lwfc_super's other lines
        self.streams, self.writes, self.one_shots, self.calls, self.timeouts = [], [], [], [], []

    @contextlib.contextmanager
    def installed(self):
        side = self

        class Stream:
            def __init__(self, guest_obj, command, stdin=True):
                self.n = len(side.streams)
                side.streams.append(command)
                side.writes.append([])
                self.lines, self.captured = queue.Queue(), []
                if command != SHELL:
                    lines = side.super_lines()
                    late = [line for line in lines if " READY " in line] if side.ready_delay_s else []
                    for line in lines:
                        if line not in late:
                            self.emit(line)
                    if late:
                        timer = threading.Timer(side.ready_delay_s, lambda: [self.emit(line) for line in late])
                        timer.daemon = True
                        timer.start()

            def emit(self, line):
                ns = time.monotonic_ns()
                self.captured.append((ns, line))
                self.lines.put((ns, line))

            def write(self, text):
                side.writes[self.n].append(text)
                m = re.fullmatch(r"\{ (.*) ; \} 2>&1; echo (__LWFC_DONE_[0-9]+) \$\?\n", text, re.S)
                if m:
                    for line in side.answer(m.group(1)):
                        self.emit(line)
                    self.emit(m.group(2) + " 0")

            def next_line(self, timeout):
                return self.lines.get(timeout=timeout)

            def close(self, timeout=5):
                return 0

        with contextlib.ExitStack() as stack:
            stack.enter_context(mock.patch.object(guest, "Stream", Stream))
            stack.enter_context(mock.patch.object(guest, "subprocess", NoProcesses()))
            for name in ("identity", "deploy", "get", "put", "run"):
                stack.enter_context(mock.patch.object(guest.Guest, name, getattr(self, name)))
            yield Stream

    def super_lines(self):
        lines = ["LWFC_SUPER_PID %d" % MARKER_PID]
        if self.start_pid:
            lines.append("LWFC1 SUPER 100 START lwfc_super %d run=%s,sched=RR30" % (self.start_pid, RUN_ID))
        for n, role in enumerate(contract.ROLES):
            lines.append("LWFC1 SUPER %d SPAWN %s %d binary=x,attempt=1" % (101 + n, role, CHILD_PIDS[role]))
        if self.ready:
            lines += ["LWFC1 %s 110 READY %s %d sched=x" % (PROC.get(role, "CELL"), role, CHILD_PIDS[role]) for role in contract.ROLES]
        return lines

    @staticmethod
    def answer(command):
        if command == "test -w /dev/lwfc/control && echo ready":
            return ["ready"]
        if command.startswith("rm -rf "):
            return ["removed"]
        if command.startswith("cat /dev/lwfc/fleet") or command == "pidin info":
            return ["(answered by the test)"]
        return []

    def identity(self):
        self.calls.append("identity")
        return dict(system=contract.GUEST_SYSTEM, release=contract.GUEST_RELEASE_PREFIX + ".0", machine="x86pc")

    def deploy(self, bundle, names, run_id):
        self.calls.append(("deploy", tuple(names), run_id))
        digests = {name: guest.sha256(Path(bundle) / name) for name in names}
        return contract.REMOTE_DIR.format(run=run_id), {n: dict(local_sha256=d, guest_roundtrip_sha256=d) for n, d in digests.items()}

    def get(self, remote, local):
        self.calls.append(("get", remote))
        raise OSError("the fake guest has no such file")

    def put(self, local, remote):
        raise AssertionError("no run here copies a file to the guest by itself")

    def run(self, command, timeout=20, check=True):
        self.one_shots.append(command)
        self.timeouts.append(timeout)
        if command == POLICY_COMMAND:
            line = self.policies.pop(0) if self.policies else POLICY
            name = self.hostnames.pop(0) if self.hostnames else self.hostname
            out = "" if self.policy_exit else "%s\n%s\n" % (name, line)
            return subprocess.CompletedProcess(["ssh"], self.policy_exit, stdout=out, stderr=self.stderr)
        if command == TYPES_COMMAND:
            rows = [(self.start_pid, contract.SUPER)] + [(CHILD_PIDS[role], role.split(".")[0]) for role in contract.ROLES]
            text = "".join("%8d %-16s %s/%s   \n" % (pid, self.types_by_pid.get(pid, policy_shift.DEFAULT_TYPE), REMOTE[1:], name)
                           for pid, name in rows)
            return subprocess.CompletedProcess(["ssh"], 0, stdout=text, stderr="")
        raise AssertionError("unexpected one-shot guest command: " + command)


class FakeGateway:
    """lwfc_gw's READY on loopback UDP, so that the plant of run_shift.run() pairs; other frames are dropped."""

    def __init__(self):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind((LOOPBACK, 0))
        self.sock.settimeout(0.1)
        if hasattr(socket, "SIO_UDP_CONNRESET"):
            self.sock.ioctl(socket.SIO_UDP_CONNRESET, False)
        self.port = self.sock.getsockname()[1]
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self.serve, daemon=True)
        self.thread.start()

    def serve(self):
        while not self.stop.is_set():
            try:
                data, sender = self.sock.recvfrom(2048)
            except OSError:
                continue
            f = data.decode("ascii", "replace").split(" ")
            if len(f) == 4 and f[:2] == ["LWFC1", "HELLO"]:
                self.sock.sendto(("LWFC1 READY %s 4242" % f[2]).encode("ascii"), sender)

    def close(self):
        self.stop.set()
        self.thread.join(timeout=2)
        self.sock.close()


def world(test, folder=policy_shift.DEV_FOLDER, **owner):
    """A temporary owner configuration (loopback address, dummy key files) outside the checkout, a bundle of five
    dummy binaries in the checkout's build/ folder (ignored by Git), where GuestController.finish() expects it, and a
    temporary folder that stands for build/lwfc-dev/: policy_shift.PILOTS points to it until the test ends, so the run
    folder w.out lies below it."""
    tmp = tempfile.TemporaryDirectory(prefix="lwfc-policy-shift-")
    test.addCleanup(tmp.cleanup)
    base = Path(tmp.name)
    (ROOT / "build").mkdir(exist_ok=True)
    build = tempfile.TemporaryDirectory(prefix="lwfc-policy-shift-test-", dir=ROOT / "build")
    test.addCleanup(build.cleanup)
    session = base / folder
    (session / "identity").mkdir(parents=True)
    identity, known = session / "identity" / "operator", session / "identity" / "known_hosts"
    identity.write_text("not a key (test)\n", encoding="utf-8")
    known.write_text("no host entry (test)\n", encoding="utf-8")
    config = dict(guest=LOOPBACK, user="root", ssh_port=22, identity_file=str(identity), known_hosts=str(known),
                  hostname=DEV_GUEST, label=DEV_GUEST_LABEL)
    config.update(owner)
    path = session / "owner-config.json"  # the tool checks the folder's name, not the file's
    path.write_text(json.dumps({k: v for k, v in config.items() if v is not None}), encoding="utf-8")
    bundle = Path(build.name) / "bundle"
    bundle.mkdir()
    elf = {}
    for name in contract.QNX_BINARIES:
        (bundle / name).write_bytes(b"not an ELF: " + name.encode())
        elf[name] = guest.sha256(bundle / name)
    (bundle / "build.json").write_text(json.dumps(dict(elf_sha256=elf, source_sha256_lf={})), encoding="utf-8")
    pilots = base / "pilots"
    patcher = mock.patch.object(policy_shift, "PILOTS", pilots)
    patcher.start()
    test.addCleanup(patcher.stop)
    return types.SimpleNamespace(base=base, owner=path, bundle=bundle, pilots=pilots, out=pilots / "run")


def arguments(w, *extra, out=None):
    return ["--owner-config", str(w.owner), "--shift", str(SMOKE), "--out", str(out or w.out), "--run-id", RUN_ID,
            "--bundle", str(w.bundle), "--no-check", "--allow-coarse-clock", *extra]


def call(argv, **kwargs):
    printed = io.StringIO()
    with contextlib.redirect_stdout(printed):
        code = policy_shift.main(argv, **kwargs)
    return code, printed.getvalue()


def run_shift_alone(argv):
    """The unchanged runner, as python runtime/lwfc/run_shift.py would run it."""
    with mock.patch.object(sys, "argv", [str(Path(run_shift.__file__)), *argv]), contextlib.redirect_stdout(io.StringIO()):
        try:
            run_shift.main()
        except SystemExit as exc:
            return exc.code


# run_shift.run() checks its arguments, then makes the run folder with mkdir(exist_ok=False) before it builds the guest
# controller. With that folder present, the unchanged runner stops right there with this message: it accepted every
# argument it checks before then, and nothing was contacted or written.
PAST_ITS_CHECKS = "run_shift: FileExistsError while accessing the configured QNX guest"


@contextlib.contextmanager
def working_folder(path):
    saved = os.getcwd()
    os.chdir(path)
    try:
        yield
    finally:
        os.chdir(saved)


def never(args):
    """run_shift.run for tests that must stop before it: should the tool reach it, it writes nothing (some of these tests
    name folders in this checkout, results/lwfc among them) and the test fails."""
    raise AssertionError("run_shift.run() was reached")


def attributes():
    return (sys.argv, run_shift.run, run_shift.GuestController, guest.Stream)


def short_run(args, after_prepare=None, seen=None):
    """A stand-in for run_shift.run without the plant: run_shift's own GuestController (prepare, then finish or abort)
    on the fakes, and run.json."""
    if seen is not None:
        seen.append(args)
    out = Path(args.out)
    out.mkdir(parents=True)
    actions = run_shift.Actions(out / "actions.ndjson")
    receipt = dict(schema=run_shift.SCHEMA, run_id=args.run_id, status="started", purpose=RUN_SHIFT_PILOT_PURPOSE)
    controller = None
    try:
        controller = run_shift.GuestController(args.owner_config, args.bundle, out, args.run_id, args.port or contract.UDP_PORT,
                                               args.super_args, actions, bind=not args.bind_any, clean=args.clean_guest or args.pilot)
        controller.prepare(1.0)
        if after_prepare:
            after_prepare(out)
        receipt["controller"] = controller.finish()
        receipt["status"] = "completed"
    except BaseException as exc:
        receipt["status"], receipt["error"] = "failed", guest.safe_error(exc)
        if controller is not None:
            controller.abort()
        raise
    finally:
        actions.close()
        run_shift.write_json(out / "run.json", receipt)
    return 0


def record(w):
    text = (w.out / "policy.json").read_text(encoding="utf-8")
    return json.loads(text), text


class AgainstTheUnchangedRunner(unittest.TestCase):
    """run_shift.run() itself, through the tool and alone, on the same fakes."""

    def assertRestored(self, before):
        for was, now in zip(before, attributes()):
            self.assertIs(now, was)

    def test_only_the_start_command_changes(self):
        w = world(self)
        gateway = FakeGateway()
        self.addCleanup(gateway.close)
        real = ["--port", str(gateway.port), "--duration-s", "1"]
        plain, typed = FakeGuest(), FakeGuest()
        with plain.installed():
            self.assertEqual(run_shift_alone(arguments(w, "--pilot", *real, out=w.base / "plain")), 0)
        with typed.installed():
            before = attributes()
            code, printed = call(arguments(w, *real, "--expect-policy-id", "5eed0001"))
            self.assertRestored(before)
        self.assertEqual(code, 0, printed)
        starts = [n for n, command in enumerate(plain.streams) if command != SHELL]
        self.assertEqual((len(plain.streams), len(starts)), (3, 1))
        i = starts[0]
        self.assertEqual(typed.streams[i], plain.streams[i].replace(" && exec ./lwfc_super ", " && exec on -T lwfc_t ./lwfc_super ", 1))
        self.assertNotEqual(typed.streams[i], plain.streams[i])
        self.assertEqual(typed.streams[:i] + typed.streams[i + 1:], plain.streams[:i] + plain.streams[i + 1:])
        self.assertEqual(typed.writes, plain.writes, "every shell command is the runner's own")
        self.assertEqual(typed.calls, plain.calls, "identity, deploy and copies are the runner's own")
        self.assertEqual(plain.one_shots, [])
        self.assertEqual(typed.one_shots, [POLICY_COMMAND, TYPES_COMMAND, POLICY_COMMAND])
        self.assertEqual(typed.timeouts, [30.0] * 3, "each SSH login of the tool is given QUERY_TIMEOUT_S")
        self.assertTrue(any(t.startswith("{ echo 'ORDER S01") for t in plain.writes[0]), "the shift's operator line was sent")
        # run_shift.py's own records are the same in both runs
        folders = dict(plain=w.base / "plain", run=w.out)
        acts = {name: [json.loads(line) for line in (folder / "actions.ndjson").read_text(encoding="utf-8").splitlines()]
                for name, folder in folders.items()}
        self.assertEqual([a["kind"] for a in acts["run"]], [a["kind"] for a in acts["plain"]])
        start = {name: next(a for a in a_list if a["kind"] == "super_start") for name, a_list in acts.items()}
        self.assertEqual(start["run"], start["plain"])
        self.assertTrue(start["run"]["command"].startswith("./lwfc_super --run-id "), "policy.json's note: without on -T")
        receipts = {name: json.loads((folder / "run.json").read_text(encoding="utf-8")) for name, folder in folders.items()}
        for key in ("status", "purpose", "mode"):
            self.assertEqual(receipts["run"][key], receipts["plain"][key])
        self.assertEqual(receipts["run"]["status"], "completed")
        self.assertEqual(receipts["run"]["controller"]["super_args"], receipts["plain"]["controller"]["super_args"])
        self.assertTrue(receipts["run"]["controller"]["super_args"].startswith("--run-id {run} "), "the argument template only")
        self.assertTrue((w.out / "frames.ndjson.gz").is_file(), "the plant ran")
        # policy.json
        r, text = record(w)
        self.assertEqual((r["schema"], r["label"], r["type"]), ("loadwise-lwfc-policy-shift/1", DEV_GUEST_LABEL, "lwfc_t"))
        self.assertTrue(r["purpose"].startswith("development pilot under a security policy: "), r["purpose"])
        self.assertEqual(r["start_command"]["sent"], typed.streams[i].replace(LOOPBACK, policy_shift.ADDRESS))
        self.assertEqual(r["start_command"]["run_shift"], plain.streams[i].replace(LOOPBACK, policy_shift.ADDRESS))
        self.assertEqual((r["start_command"]["rewrites"], r["start_command"]["shell_streams_unchanged"]), (1, 2))
        self.assertEqual(r["pids"]["marker_pid"], MARKER_PID)
        self.assertEqual(r["pids"]["start_pid"], MARKER_PID)
        self.assertTrue(r["pids"]["equal"])
        self.assertEqual(r["pids"]["lines"], typed.super_lines()[:2], "the marker line and the START line, as received")
        self.assertEqual(r["policy"]["expected_id"], "0x5eed0001")
        self.assertEqual((r["policy"]["before"]["policy_id"], r["policy"]["after"]["policy_id"]), ("0x5eed0001", "0x5eed0001"))
        self.assertTrue(r["policy"]["unchanged"])
        self.assertEqual(r["policy"]["before"]["hostname"], DEV_GUEST)
        self.assertTrue(r["types"]["all_ready"])
        self.assertEqual((r["types"]["of_type"], len(r["types"]["processes"])), (1 + len(contract.ROLES), 1 + len(contract.ROLES)))
        self.assertEqual([p["pid"] for p in r["types"]["processes"]], [MARKER_PID] + [CHILD_PIDS[role] for role in contract.ROLES])
        self.assertTrue(r["types"]["all_of_type"])
        self.assertEqual((r["run"]["status"], r["run"]["run_shift_exit"], r["run"]["run_id"]), ("completed", 0, RUN_ID))
        self.assertEqual(r["run"]["purpose"], RUN_SHIFT_PILOT_PURPOSE)
        self.assertEqual(receipts["plain"]["purpose"], RUN_SHIFT_PILOT_PURPOSE, "run_shift.py's own purpose of a pilot")
        self.assertEqual(r["run"]["folder"], "run", "outside the checkout only the folder name is recorded")
        self.assertEqual(r["run"]["sha256"], run_shift.sha256(w.out / "run.json"))
        self.assertEqual((r["ok"], r["problems"]), (True, []))
        self.assertEqual(r["tool"], dict(file="runtime/lwfc/policy_shift.py", sha256_lf=policy_shift.lf_sha256(policy_shift.__file__)))
        self.assertNotIn(LOOPBACK, text)
        self.assertFalse(guest.has_address(text))
        self.assertIsNone(policy_shift.WORKSTATION.search(text))
        for path in (str(w.base), w.base.as_posix(), str(ROOT), ROOT.as_posix()):
            self.assertNotIn(path, text)
        self.assertNotIn("\r", text)

    def test_pid_mismatch_stops_the_run_through_run_shift(self):
        w = world(self)
        other = MARKER_PID + 7
        fake = FakeGuest(start_pid=other)
        with fake.installed(), mock.patch.object(run_shift, "time", NoSleep()):
            before = attributes()
            code, printed = call(arguments(w))
            self.assertRestored(before)
        self.assertIsInstance(code, str)
        self.assertTrue(code.startswith("policy_shift: stopped the run"), code)
        receipt = json.loads((w.out / "run.json").read_text(encoding="utf-8"))
        self.assertEqual(receipt["status"], "failed")
        self.assertIn("START line reports pid %d, the LWFC_SUPER_PID marker pid %d" % (other, MARKER_PID), receipt["error"])
        ctl = fake.writes[0]
        kills = [t for t in ctl if t.startswith("{ kill ")]
        self.assertEqual([t.split(" ;")[0] for t in kills], ["{ kill -TERM %d" % other], "abort() signals lwfc_super's START pid")
        self.assertTrue(any(t.startswith("{ rm -rf %s && echo removed ;" % REMOTE) for t in ctl))
        self.assertFalse((w.out / "frames.ndjson.gz").exists(), "the plant never started")
        self.assertEqual(fake.one_shots, [POLICY_COMMAND, POLICY_COMMAND], "no type snapshot after a stop")
        r, text = record(w)
        self.assertEqual(r["pids"], dict(r["pids"], marker_pid=MARKER_PID, start_pid=other, equal=False))
        self.assertEqual(r["pids"]["lines"], ["LWFC_SUPER_PID %d" % MARKER_PID, fake.super_lines()[1]])
        self.assertIn(" START lwfc_super %d " % other, r["pids"]["lines"][1])
        self.assertFalse((w.out / "controller" / "super.ndjson").exists(), "run_shift.py writes it only when a run completes")
        self.assertIn("after a stop lines is the only copy", r["pids"]["source"])
        self.assertIn("START line reports pid %d" % other, r["stopped"]["reason"])
        self.assertEqual(r["stopped"]["abort_signals_pid"], other)
        self.assertEqual((r["run"]["status"], r["run"]["run_shift_exit"], r["ok"]), ("failed", None, False))
        self.assertIn("stopped the run", r["run"]["run_shift_error"])
        self.assertIsNone(r["types"])
        self.assertFalse(guest.has_address(text))

    def test_missing_start_line_stops_the_run(self):
        w = world(self)
        fake = FakeGuest(start_pid=None)
        with fake.installed(), mock.patch.object(run_shift, "time", NoSleep()):
            code, printed = call(arguments(w), start_wait_s=0.1)
        self.assertIn("printed no START line", code)
        kills = [t.split(" ;")[0] for t in fake.writes[0] if t.startswith("{ kill ")]
        self.assertEqual(kills, ["{ kill -TERM %d" % MARKER_PID], "abort() keeps the marker pid")
        r, _ = record(w)
        self.assertEqual((r["pids"]["start_pid"], r["pids"]["equal"]), (None, False))
        self.assertEqual(r["pids"]["lines"], ["LWFC_SUPER_PID %d" % MARKER_PID])
        self.assertEqual(r["stopped"]["abort_signals_pid"], MARKER_PID)
        self.assertEqual(json.loads((w.out / "run.json").read_text(encoding="utf-8"))["status"], "failed")

    def test_start_command_of_another_shape_is_refused_inside_the_run(self):
        w = world(self)
        fake = FakeGuest()
        args = arguments(w, "--super-args", "--run-id {run} --bin-dir {dir} --run-dir {dir} --port {port} --sync {{w}}")
        with fake.installed(), mock.patch.object(run_shift, "time", NoSleep()):
            before = attributes()
            code, printed = call(args)
            self.assertRestored(before)
        self.assertIn("neither guest.Shell's nor the lwfc_super start command", code)
        self.assertEqual(fake.streams, [SHELL, SHELL], "lwfc_super was never started")
        receipt = json.loads((w.out / "run.json").read_text(encoding="utf-8"))
        self.assertEqual(receipt["status"], "failed")
        self.assertIn("nothing was sent", receipt["error"])
        self.assertNotIn(LOOPBACK, receipt["error"])
        self.assertTrue(any(t.startswith("{ rm -rf %s && echo removed ;" % REMOTE) for t in fake.writes[0]))
        r, text = record(w)
        self.assertEqual((r["start_command"]["sent"], r["start_command"]["rewrites"], r["pids"]), (None, 0, None))
        self.assertNotIn(LOOPBACK, text)


class Rewrite(unittest.TestCase):
    COMMAND = "cd %s && echo LWFC_SUPER_PID $$ && exec ./lwfc_super --run-id %s --bin-dir %s --run-dir %s --port %d --bind %s" % (
        REMOTE, RUN_ID, REMOTE, REMOTE, contract.UDP_PORT, LOOPBACK)

    def test_exact_rewrite(self):
        session = policy_shift.PolicyShift()
        typed = session.typed_start(self.COMMAND, LOOPBACK)
        self.assertEqual(typed, self.COMMAND.replace("&& exec ./lwfc_super", "&& exec on -T lwfc_t ./lwfc_super"))
        self.assertEqual(session.commands["sent"], typed.replace(LOOPBACK, policy_shift.ADDRESS))
        other = policy_shift.PolicyShift("lwfc_probe_t").typed_start(self.COMMAND, LOOPBACK)
        self.assertIn("&& exec on -T lwfc_probe_t ./lwfc_super --run-id", other)

    def test_shapes_refused(self):
        bad = ["cd %s && exec ./lwfc_super --run-id x" % REMOTE,
               self.COMMAND + "; reboot",
               self.COMMAND + " && ls",
               self.COMMAND.replace("./lwfc_super", "./lwfc_traffic"),
               self.COMMAND.replace("exec ./lwfc_super", "exec on -T lwfc_t ./lwfc_super"),
               self.COMMAND.replace("cd /tmp/lwfc-", "cd /data/lwfc-"),
               " " + self.COMMAND,
               self.COMMAND.replace("$$", "$PPID"),
               self.COMMAND + " `id`",
               self.COMMAND + " {bind}",
               "exec /bin/ksh"]
        for command in bad:
            with self.subTest(command=command):
                session = policy_shift.PolicyShift()
                made = []
                stream = session.stream_factory(lambda *a: made.append(a))
                with self.assertRaises(policy_shift.Refused) as caught:
                    stream(types.SimpleNamespace(address=LOOPBACK), command)
                self.assertEqual(made, [], "nothing was sent")
                self.assertNotIn(LOOPBACK, str(caught.exception))

    def test_shells_pass_and_a_second_start_is_refused(self):
        session = policy_shift.PolicyShift()
        made = []
        stream = session.stream_factory(lambda guest_obj, command, stdin=True: made.append(command) or command)
        target = types.SimpleNamespace(address=LOOPBACK)
        self.assertEqual(stream(target, SHELL), SHELL)
        self.assertIn("exec on -T lwfc_t ./lwfc_super", stream(target, self.COMMAND))
        with self.assertRaises(policy_shift.Refused):
            stream(target, self.COMMAND)
        self.assertEqual(len(made), 2)
        self.assertEqual(session.shells, 1)

    def test_start_command_in_another_folder_than_the_deployed_one(self):
        session = policy_shift.PolicyShift()
        session.controller = types.SimpleNamespace(remote=contract.REMOTE_DIR.format(run="pilot-other"))
        made = []
        stream = session.stream_factory(lambda guest_obj, command, stdin=True: made.append(command) or command)
        target = types.SimpleNamespace(address=LOOPBACK)
        with self.assertRaises(policy_shift.Refused) as caught:
            stream(target, self.COMMAND)
        self.assertIn("the start command's folder is not the folder this run deployed; nothing was sent", str(caught.exception))
        self.assertEqual((made, session.rewrites, session.commands), ([], 0, None))
        session.controller = types.SimpleNamespace(remote=REMOTE)
        typed = self.COMMAND.replace("exec ./", "exec on -T lwfc_t ./")
        self.assertEqual(stream(target, self.COMMAND), typed)
        self.assertEqual(made, [typed])


class SuperStdout(unittest.TestCase):
    def test_marker_and_start_lines(self):
        """The first LWFC_SUPER_PID line and the first START line of lwfc_super itself, each with its line; a START
        line of another name does not count."""
        lines = ["LWFC_SUPER_PID 7", "LWFC1 SUPER 5 START lwfc_other 8 x=1", "LWFC1 SUPER 6 START lwfc_super 9 run=a",
                 "LWFC_SUPER_PID 10", "LWFC1 SUPER 7 START lwfc_super 11 run=b"]
        state = policy_shift.super_state(lines)
        self.assertEqual((state["marker"], state["marker_line"]), (7, lines[0]))
        self.assertEqual((state["start"], state["start_line"]), (9, lines[2]))
        self.assertEqual(policy_shift.super_state(lines[1:2])["start"], None)


class Refusals(unittest.TestCase):
    """Refused before any guest contact, also with --dry-run: no stream, no one-shot command and no run folder."""

    def refused(self, w, argv, contains):
        codes = []
        for extra in ((), ("--dry-run",)):
            with self.subTest(extra=extra):
                fake = FakeGuest()
                with fake.installed():
                    before = attributes()
                    code, printed = call(list(argv) + list(extra), original_run=never)
                    for was, now in zip(before, attributes()):
                        self.assertIs(now, was)
                self.assertIsInstance(code, str)
                self.assertTrue(code.startswith("policy_shift: "), code)
                self.assertIn(contains, code)
                self.assertEqual((fake.streams, fake.one_shots, fake.calls), ([], [], []))
                self.assertFalse(w.out.exists())
                self.assertNotIn(str(w.base), code)
                codes.append(code)
        self.assertEqual(len(set(codes)), 1, "the dry run refuses with the same message")
        return codes[0]

    def test_owner_configuration_outside_the_development_folder(self):
        w = world(self, folder="lwfc-policy-dev-v2")
        self.refused(w, arguments(w), "outside a folder named lwfc-policy-dev-v1")

    def test_owner_configuration_without_key_files(self):
        for key, what in (("identity_file", "identity file"), ("known_hosts", "known_hosts file")):
            with self.subTest(key=key):
                w = world(self, **{key: None})
                self.refused(w, arguments(w), "the owner configuration names no " + what)

    def test_owner_configuration_without_hostname_or_label(self):
        for change in (dict(hostname=None), dict(hostname="loadwise-rover"), dict(label=None), dict(label="registered")):
            with self.subTest(change=change):
                w = world(self, **change)
                self.refused(w, arguments(w), '"hostname": "loadwise-lwfc-dev" and "label": "demonstration, not registered"')

    def test_paths_of_the_guests_that_hold_evidence(self):
        for name in policy_shift.PROTECTED:
            with self.subTest(owner_config=name):
                w = world(self, folder=name + "/" + policy_shift.DEV_FOLDER)
                code = self.refused(w, arguments(w), "names %s" % name)
                self.assertIn("a guest that holds evidence", code)
            for key in ("identity_file", "known_hosts"):
                with self.subTest(key=key, name=name):
                    w = world(self)
                    w2 = world(self, **{key: str(w.base / name.upper() / "file")})
                    self.refused(w2, arguments(w2), "lies in %s" % name)

    def test_stand_in(self):
        w = world(self)
        self.refused(w, ["--stand-in", "--shift", str(SMOKE), "--out", str(w.out)], "only --owner-config")

    def test_explicit_non_pilot_runs(self):
        w = world(self)
        for flag in ("--no-pilot", "--registered"):
            with self.subTest(flag=flag):
                self.refused(w, arguments(w, flag), "always a development pilot")

    def test_out_only_below_the_pilot_folder_of_this_checkout(self):
        """Refused: results/lwfc and every other results folder, build/lwfc-dev/ itself, a path that climbs out of it,
        another checkout (also as a path relative to the working folder there) and any folder outside the checkout."""
        self.assertEqual(PILOTS, ROOT / "build" / "lwfc-dev")
        w = world(self)
        other = w.base / "other-checkout"
        (other / "results" / "lwfc").mkdir(parents=True)
        (other / "results" / "lwfc" / "plan.json").write_text("{}\n", encoding="utf-8")
        refusal = "--out must name a new folder under build/lwfc-dev/ of this checkout"
        cases = (ROOT / "results" / "lwfc" / "pilot-x", ROOT / "results" / "lwfc", ROOT / "results" / "endurance-v2" / "pilot-x",
                 PILOTS, PILOTS / ".." / ".." / "results" / "lwfc" / "pilot-x", other / "results" / "lwfc" / "pilot-x",
                 other / "build" / "lwfc-dev" / "pilot-x", w.base / "pilot-x")
        with mock.patch.object(policy_shift, "PILOTS", PILOTS):
            for out in cases:
                with self.subTest(out=out):
                    existed = out.exists()
                    self.refused(w, arguments(w, out=out), refusal)
                    self.assertEqual(out.exists(), existed)
            with working_folder(other):
                self.refused(w, arguments(w, out=Path("results", "lwfc", "pilot-x")), refusal)
        self.assertEqual(sorted(p.name for p in (other / "results" / "lwfc").iterdir()), ["plan.json"])

    def test_out_exists(self):
        w = world(self)
        existing = w.pilots / "existing"
        existing.mkdir(parents=True)
        self.refused(w, arguments(w, out=existing), "--out exists")

    def test_pilot_folder_of_the_run_id_exists(self):
        w = world(self)
        (w.pilots / RUN_ID).mkdir(parents=True)
        argv = arguments(w)
        del argv[argv.index("--out"):argv.index("--out") + 2]
        self.refused(w, argv, "build/lwfc-dev/%s exists" % RUN_ID)

    def test_pilot_folder_is_run_shifts_own(self):
        """run_shift.py puts a --pilot run without --out into build/lwfc-dev/<run-id> of its checkout, which is the
        tool's: with run_shift.ROOT pointed to a temporary checkout that holds that folder, it stops at its mkdir."""
        self.assertEqual((run_shift.ROOT, PILOTS), (policy_shift.ROOT, policy_shift.ROOT / "build" / "lwfc-dev"))
        w = world(self)
        checkout = w.base / "checkout"
        present = checkout / PILOTS.relative_to(policy_shift.ROOT) / RUN_ID
        present.mkdir(parents=True)
        argv = arguments(w, "--pilot")
        del argv[argv.index("--out"):argv.index("--out") + 2]
        fake = FakeGuest()
        with fake.installed(), mock.patch.object(run_shift, "ROOT", checkout):
            self.assertEqual(run_shift_alone(argv), PAST_ITS_CHECKS)
        self.assertEqual((fake.streams, fake.one_shots, fake.calls), ([], [], []))
        self.assertEqual(list(present.iterdir()), [])

    def test_type_names(self):
        w = world(self)
        for name in ("", "Lwfc_t", "lwfc-t", "1lwfc_t", "lwfc_t;reboot", "lwfc t", "a" * 64):
            with self.subTest(name=name):
                self.refused(w, arguments(w, "--type", name), "--type takes a security type name")
        self.assertTrue(policy_shift.TYPE_NAME.fullmatch("a" * 63))

    def test_expected_policy_ids(self):
        w = world(self)
        for value in ("0", "0x0", "xyz", "123456789", "", "-1"):
            with self.subTest(value=value):
                self.refused(w, arguments(w, "--expect-policy-id=" + value), "--expect-policy-id takes")

    def test_address_in_super_args(self):
        w = world(self)
        self.refused(w, arguments(w, "--super-args", "--run-id {run} --bin-dir {dir} --run-dir {dir} --port {port} --bind " + LOOPBACK),
                     "must not contain an address")


class RunShiftRules(unittest.TestCase):
    """What run_shift.py refuses before its own first guest contact, the tool refuses before its first login, also with
    --dry-run. Each case goes through the unchanged runner and through the tool, and the two must agree."""

    def assertAgree(self, w, argv, runner_says, tool_says=None, refused=True, present=True):
        # run_shift.py alone, as a --pilot run into a folder of its own: present (it stops at mkdir once it accepted
        # every argument of run_shift.run()) or new (for the checks that GuestController.prepare() makes).
        alone_argv = list(argv) + ["--pilot"]
        own = w.base / ("present" if present else "alone-%d" % len(list(w.base.glob("alone-*"))))
        if present:
            own.mkdir(exist_ok=True)
        alone_argv[alone_argv.index("--out") + 1] = str(own)
        fake = FakeGuest()
        with fake.installed():
            alone = run_shift_alone(alone_argv)
        self.assertEqual((fake.streams, fake.one_shots, fake.calls), ([], [], []), "run_shift.py contacted nothing")
        if refused:
            self.assertTrue(isinstance(alone, str) and alone.startswith("run_shift: ") and alone != PAST_ITS_CHECKS, alone)
            self.assertIn(runner_says, alone)
        else:
            self.assertEqual(alone, PAST_ITS_CHECKS)
        for dry in (False, True):
            with self.subTest(dry_run=dry):
                fake = FakeGuest()
                with fake.installed():
                    code, printed = call(list(argv) + (["--dry-run"] if dry else []), original_run=lambda args: 0)
                self.assertEqual((fake.streams, fake.calls), ([], []))
                self.assertFalse(w.out.exists())
                if refused:
                    self.assertIsInstance(code, str)
                    self.assertEqual(fake.one_shots, [], "refused before the tool's first login")
                    self.assertIn(tool_says or runner_says, code)
                else:
                    self.assertEqual(fake.one_shots, [] if dry else [POLICY_COMMAND])
                    self.assertEqual(code, 0 if dry else policy_shift.EXIT_POLICY_RECORD, printed)
        return alone

    def test_host_clock(self):
        for resolution in (0.015625, 0.0011, 0.001, 0.000001):
            for allow in (False, True):
                with self.subTest(resolution=resolution, allow=allow):
                    w = world(self)
                    argv = arguments(w)
                    if not allow:
                        argv.remove("--allow-coarse-clock")
                    clock = types.SimpleNamespace(implementation="a test clock", monotonic=True, adjustable=False,
                                                  resolution=resolution)
                    with mock.patch.object(time, "get_clock_info", lambda name: clock):
                        self.assertAgree(w, argv, "the host monotonic clock (a test clock) advances in",
                                         refused=resolution > 0.001 and not allow)

    def test_run_id(self):
        for run_id, ok in (("pilot-policy-test", True), ("a", True), ("0-a", True), ("a" * 48, True), ("", True),
                           ("a" * 49, False), ("Pilot-x", False), ("pilot_x", False), ("-pilot", False), ("pilot.x", False)):
            with self.subTest(run_id=run_id):
                w = world(self)
                argv = arguments(w)
                i = argv.index("--run-id")
                argv[i:i + 2] = ["--run-id=" + run_id]  # one token, so that "-pilot" is a value, not an option
                self.assertAgree(w, argv, "run id must be lower-case letters, digits and '-', at most 48 characters",
                                 "--run-id must be lower-case letters, digits and '-', at most 48 characters", refused=not ok)

    def test_run_id_that_run_shift_makes_up(self):
        """Without --run-id, run_shift.py names a pilot pilot-<shift id>[-<fault case>]-<UTC stamp>; for the longest
        fault case of results/lwfc/faults.json that name is longer than its own rule allows."""
        faults = [case["id"] for case in json.loads((ROOT / "results/lwfc/faults.json").read_text(encoding="utf-8"))["cases"]]
        for fault, ok in (("door-cell-kill", True), ("door-cell-kill-gate", False)):
            with self.subTest(fault=fault):
                self.assertIn(fault, faults)
                w = world(self)
                argv = arguments(w, "--fault", fault)
                argv[argv.index("--shift") + 1] = str(ROOT / "results" / "lwfc" / "shift-f.json")
                del argv[argv.index("--run-id"):argv.index("--run-id") + 2]
                self.assertAgree(w, argv, "run id must be lower-case letters, digits and '-', at most 48 characters",
                                 "without --run-id, run_shift.py would name this run pilot-shift-f-%s-" % fault, refused=not ok)

    def test_shift_and_fault_case(self):
        """The shift file and the fault case are read with run_shift.py's own functions: their refusals are its own
        messages. The rule that a fault case runs only on its own shift is restated by the tool."""
        shift_f = ROOT / "results" / "lwfc" / "shift-f.json"
        cases = (("a file that is not a shift", ROOT / "results" / "lwfc" / "plan.json", (), "run_shift: not an LWFC shift file", True, True),
                 ("a fault case that does not exist", shift_f, ("--fault", "no-such-case"), "no fault case 'no-such-case'", True, True),
                 ("a fault case on another shift", SMOKE, ("--fault", "gw-kill"), "fault case gw-kill runs on results/lwfc/shift-f.json",
                  True, False),
                 ("a fault case on its own shift", shift_f, ("--fault", "gw-kill"), None, False, None))
        for what, shift, extra, says, refused, same_message in cases:
            with self.subTest(case=what):
                w = world(self)
                argv = arguments(w, *extra)
                argv[argv.index("--shift") + 1] = str(shift)
                alone = self.assertAgree(w, argv, says, refused=refused)
                if same_message:
                    with FakeGuest().installed():
                        code, printed = call(argv)
                    self.assertEqual(code, alone)

    def test_owner_configuration_that_guest_py_cannot_read(self):
        """GuestController reads the owner configuration with guest.Guest before its first guest contact; the tool
        reads it the same way before its first login and in --dry-run, so the refusal is guest.py's own message."""
        for change, says in ((dict(guest="not-an-address"), "Expected 4 octets"),
                             (dict(user="no such account"), "invalid SSH account name in the owner configuration"),
                             (dict(ssh_port=0), "invalid SSH port in the owner configuration")):
            with self.subTest(change=change):
                w = world(self, **change)
                alone = self.assertAgree(w, arguments(w), says, present=False)
                for extra in ((), ("--dry-run",)):
                    with FakeGuest().installed():
                        code, printed = call(arguments(w, *extra))
                    self.assertEqual(code, alone)

    def test_qnx_build(self):
        def no_binary(bundle):
            (bundle / "lwfc_gw").unlink()

        def no_receipt(bundle):
            (bundle / "build.json").unlink()

        def receipt_without_digests(bundle):
            (bundle / "build.json").write_text(json.dumps(dict(source_sha256_lf={})), encoding="utf-8")

        def binary_not_in_receipt(bundle):
            receipt = json.loads((bundle / "build.json").read_text(encoding="utf-8"))
            del receipt["elf_sha256"]["lwfc_gw"]
            (bundle / "build.json").write_text(json.dumps(receipt), encoding="utf-8")

        def other_binary(bundle):
            (bundle / "lwfc_gw").write_bytes(b"another build")
        for change, runner_says, tool_says in (
                (no_binary, "lwfc_gw is missing from", "lwfc_gw is missing from the QNX build of --bundle"),
                (no_receipt, "build.json is missing", "the QNX build of --bundle has no readable receipt build.json"),
                (receipt_without_digests, "the QNX build receipt has no elf_sha256", "the receipt build.json of --bundle has no elf_sha256"),
                (binary_not_in_receipt, "lwfc_gw is missing from its QNX build receipt or differs from it",
                 "lwfc_gw of --bundle is missing from its receipt build.json or differs from it"),
                (other_binary, "lwfc_gw is missing from its QNX build receipt or differs from it",
                 "lwfc_gw of --bundle is missing from its receipt build.json or differs from it")):
            with self.subTest(change=change.__name__):
                w = world(self)
                change(w.bundle)
                self.assertAgree(w, arguments(w), runner_says, tool_says, present=False)


class PolicyIds(unittest.TestCase):
    def test_secpol_output(self):
        self.assertEqual(policy_shift.policy_id("policy id:2e60b298\n"), (0x2E60B298, False))
        self.assertEqual(policy_shift.policy_id("loadwise-lwfc-dev\npolicy id:0\n"), (0, False))
        self.assertEqual(policy_shift.policy_id("policy id:85eed001 (immutable)"), (0x85EED001, True))
        for text in ("policy id:5eed0001 (immutable)", "policy id:85eed001", "policy id:", "policy id:123456789",
                     "policy id:1\npolicy id:2", "Failed to query policy id:Operation not permitted", ""):
            with self.subTest(text=text):
                self.assertIsNone(policy_shift.policy_id(text))
        self.assertEqual(policy_shift.expected_id("0x2E60B298"), policy_shift.expected_id("2e60b298"))

    def refused_after_query(self, fake, *extra):
        w = world(self)
        with fake.installed():
            code, printed = call(arguments(w, *extra))
        self.assertIsInstance(code, str)
        self.assertTrue(code.startswith("policy_shift: "), code)
        self.assertEqual(fake.one_shots, [POLICY_COMMAND])
        self.assertEqual((fake.streams, fake.calls), ([], []), "nothing was started")
        self.assertFalse(w.out.exists())
        return code

    def test_no_policy_in_force(self):
        self.assertIn("policy id 0", self.refused_after_query(FakeGuest(policies=["policy id:0"])))

    def test_expected_id_differs(self):
        code = self.refused_after_query(FakeGuest(), "--expect-policy-id", "5eed0003")
        self.assertIn("reports policy id 0x5eed0001, not the expected 0x5eed0003", code)

    def test_other_host(self):
        code = self.refused_after_query(FakeGuest(hostname="loadwise-rover"))
        self.assertIn("does not print loadwise-lwfc-dev", code)
        self.assertNotIn("loadwise-rover", code)

    def test_unreadable_policy(self):
        for line in ("policy id:zz", "policy id:5eed0001 (immutable)", "Failed to query policy id:Operation not permitted"):
            with self.subTest(line=line):
                self.assertIn("no policy id", self.refused_after_query(FakeGuest(policies=[line])))

    def test_ssh_failure_is_named_not_quoted(self):
        stderr = "ssh: connect to host %s port 22: Connection refused\r\n" % LOOPBACK
        code = self.refused_after_query(FakeGuest(policy_exit=255, stderr=stderr))
        self.assertIn("ssh failed: connection refused", code)
        self.assertNotIn(LOOPBACK, code)

    def test_policy_changed_during_the_shift(self):
        w = world(self)
        fake = FakeGuest(policies=[POLICY, OTHER_POLICY])
        with fake.installed():
            code, printed = call(arguments(w), original_run=short_run)
        self.assertEqual(code, policy_shift.EXIT_POLICY_RECORD)
        r, _ = record(w)
        self.assertFalse(r["policy"]["unchanged"])
        self.assertEqual(r["policy"]["after"]["policy_id"], "0x5eed0002")
        self.assertIn("the policy id changed: 0x5eed0001 before the shift, 0x5eed0002 after it", r["problems"])
        self.assertFalse(r["ok"])

    def test_policy_unreadable_after_the_shift(self):
        w = world(self)
        with FakeGuest(policies=[POLICY, "policy id:"]).installed():
            code, printed = call(arguments(w), original_run=short_run)
        self.assertEqual(code, policy_shift.EXIT_POLICY_RECORD)
        self.assertIn("the policy query after the shift gave no policy id", record(w)[0]["problems"])

    def test_other_host_after_the_shift(self):
        w = world(self)
        with FakeGuest(hostnames=[DEV_GUEST, "loadwise-other"]).installed():
            code, printed = call(arguments(w), original_run=short_run)
        self.assertEqual(code, policy_shift.EXIT_POLICY_RECORD)
        r, text = record(w)
        self.assertIn("the guest did not print loadwise-lwfc-dev for uname -n after the shift", r["problems"])
        self.assertEqual((r["policy"]["before"]["hostname_matches"], r["policy"]["after"]["hostname_matches"]), (True, False))
        self.assertNotIn("loadwise-other", text)
        self.assertFalse(r["ok"])


class Pilot(unittest.TestCase):
    def test_pilot_is_forced(self):
        for extra in ((), ("--pilot",)):
            with self.subTest(extra=extra):
                w = world(self)
                seen = []
                with FakeGuest().installed():
                    code, printed = call(arguments(w, *extra), original_run=lambda args: short_run(args, seen=seen))
                self.assertEqual(code, 0, printed)
                self.assertTrue(seen[0].pilot)
                self.assertEqual(json.loads((w.out / "run.json").read_text(encoding="utf-8"))["status"], "completed")

    def test_dry_run_contacts_nothing(self):
        w = world(self)
        fake = FakeGuest()
        argv = ["--owner-config", str(w.owner), "--shift", str(SMOKE), "--run-id", RUN_ID, "--bundle", str(w.bundle),
                "--allow-coarse-clock", "--dry-run", "--expect-policy-id", "5eed0001"]
        with fake.installed():
            code, printed = call(argv, original_run=never)
        self.assertEqual(code, 0, printed)
        self.assertEqual((fake.streams, fake.one_shots, fake.calls), ([], [], []))
        self.assertFalse((policy_shift.PILOTS / RUN_ID).exists())
        self.assertIn("--pilot --owner-config <owner configuration> --shift", printed)
        self.assertIn("exec on -T lwfc_t ./lwfc_super --run-id %s --bin-dir %s" % (RUN_ID, REMOTE), printed)
        self.assertIn("--bind " + policy_shift.ADDRESS, printed)
        self.assertIn("then build/lwfc-dev/%s/policy.json in this checkout" % RUN_ID, printed)
        self.assertIn("equal to 0x5eed0001", printed)
        self.assertNotIn(str(w.base), printed)
        self.assertFalse(guest.has_address(printed))

    def test_dry_run_with_a_new_folder_below_the_pilot_folder(self):
        w = world(self)
        out = PILOTS / ("policy-shift-dry-run-%d" % os.getpid())
        fake = FakeGuest()
        with fake.installed(), mock.patch.object(policy_shift, "PILOTS", PILOTS):
            code, printed = call(arguments(w, "--dry-run", out=out), original_run=never)
        self.assertEqual(code, 0, printed)
        self.assertIn("then build/lwfc-dev/%s/policy.json in this checkout" % out.name, printed)
        self.assertEqual((fake.streams, fake.one_shots, fake.calls), ([], [], []))
        self.assertFalse(out.exists())


class Record(unittest.TestCase):
    def test_types_not_of_the_requested_type(self):
        w = world(self)
        with FakeGuest().installed():
            code, printed = call(arguments(w, "--type", "lwfc_other_t"), original_run=short_run)
        self.assertEqual(code, policy_shift.EXIT_POLICY_RECORD)
        r, _ = record(w)
        self.assertEqual((r["types"]["of_type"], r["types"]["all_of_type"]), (0, False))
        self.assertIn("exec on -T lwfc_other_t ./lwfc_super", r["start_command"]["sent"])

    def test_one_untyped_child(self):
        w = world(self)
        with FakeGuest(types_by_pid={CHILD_PIDS["lwfc_gw"]: "-"}).installed():
            code, printed = call(arguments(w), original_run=short_run)
        self.assertEqual(code, policy_shift.EXIT_POLICY_RECORD)
        r, _ = record(w)
        self.assertEqual(r["types"]["of_type"], len(contract.ROLES))
        self.assertEqual(next(p for p in r["types"]["processes"] if p["process"] == "lwfc_gw")["type"], "-")
        self.assertIn("%d of %d LWFC processes are of type lwfc_t in the snapshot" % (len(contract.ROLES), 1 + len(contract.ROLES)),
                      r["problems"])

    def test_snapshot_without_every_ready_line(self):
        w = world(self)
        with FakeGuest(ready=False).installed():
            code, printed = call(arguments(w), original_run=short_run, ready_wait_s=0.1)
        self.assertEqual(code, policy_shift.EXIT_POLICY_RECORD)
        r, _ = record(w)
        self.assertFalse(r["types"]["all_ready"])
        self.assertIn("not every LWFC process printed READY before the type snapshot", r["problems"])

    def test_type_snapshot_waits_for_every_ready_line(self):
        w = world(self)
        fake = FakeGuest(ready_delay_s=0.5)
        with fake.installed():
            code, printed = call(arguments(w), original_run=short_run, ready_wait_s=10.0)
        self.assertEqual(code, 0, printed)
        r, _ = record(w)
        self.assertTrue(r["types"]["all_ready"])
        self.assertEqual((r["types"]["all_of_type"], r["problems"]), (True, []))

    def test_run_that_never_started_lwfc_super(self):
        w = world(self)

        def no_start(args):
            out = Path(args.out)
            out.mkdir(parents=True)
            actions = run_shift.Actions(out / "actions.ndjson")
            run_shift.GuestController(args.owner_config, args.bundle, out, args.run_id, contract.UDP_PORT, args.super_args, actions)
            actions.close()
            return 0
        fake = FakeGuest()
        with fake.installed():
            code, printed = call(arguments(w), original_run=no_start)
        self.assertEqual(code, policy_shift.EXIT_POLICY_RECORD)
        self.assertEqual(fake.streams, [])
        self.assertIn("lwfc_super's start command was rewritten 0 times, not once", record(w)[0]["problems"])

    def test_text_copied_from_run_json_is_redacted(self):
        """status, purpose and label of run.json and the verdict of check.json are copied into policy.json: an address or
        a workstation path there is redacted and reported as a problem."""
        w = world(self)
        home = "/".join(["", "home", "someone", "x"])  # assembled at run time: no home folder in the repository
        planted = dict(label="QNX guest at %s" % LOOPBACK, purpose="pilot in %s/run" % home)

        def plant(args):
            code = short_run(args)
            receipt = json.loads((Path(args.out) / "run.json").read_text(encoding="utf-8"))
            receipt.update(planted)
            (Path(args.out) / "run.json").write_text(json.dumps(receipt), encoding="utf-8")
            return code
        with FakeGuest().installed():
            code, printed = call(arguments(w), original_run=plant)
        self.assertEqual(code, policy_shift.EXIT_POLICY_RECORD)
        r, text = record(w)
        self.assertEqual((r["run"]["label"], r["run"]["purpose"]), ("QNX guest at <ipv4>", "pilot in <home>/x/run"))
        for key in ("purpose", "label"):
            self.assertIn("run.json's %s held an address or a workstation path; policy.json has it redacted" % key, r["problems"])
        self.assertNotIn(LOOPBACK, text)
        self.assertNotIn(home, text)
        self.assertFalse(guest.has_address(text))
        self.assertIsNone(policy_shift.WORKSTATION.search(text))
        self.assertFalse(r["ok"])

    def test_the_last_guard_keeps_every_address_out(self):
        """Should a redaction miss one, the record that would hold an address or a workstation path is not written."""
        home = "/".join(["", "home", "someone", "x"])
        for planted in ("QNX guest at %s" % LOOPBACK, "pilot in %s/run" % home):
            with self.subTest(planted=planted.split()[0]):
                w = world(self)

                def plant(args, planted=planted):
                    code = short_run(args)
                    receipt = json.loads((Path(args.out) / "run.json").read_text(encoding="utf-8"))
                    receipt["label"] = planted
                    (Path(args.out) / "run.json").write_text(json.dumps(receipt), encoding="utf-8")
                    return code
                with FakeGuest().installed(), mock.patch.object(policy_shift, "scrub", str):
                    code, printed = call(arguments(w), original_run=plant)
                self.assertEqual(code, policy_shift.EXIT_POLICY_RECORD)
                self.assertFalse((w.out / "policy.json").exists())
                self.assertIn("policy.json not written: the record would hold an address or a workstation path", printed)

    def test_policy_json_is_never_overwritten(self):
        w = world(self)
        planted = '{"planted": true}\n'
        with FakeGuest().installed():
            code, printed = call(arguments(w), original_run=lambda args: short_run(
                args, after_prepare=lambda out: (out / "policy.json").write_text(planted, encoding="utf-8")))
        self.assertEqual(code, policy_shift.EXIT_POLICY_RECORD)
        self.assertEqual((w.out / "policy.json").read_text(encoding="utf-8"), planted)
        self.assertIn("policy.json not written: it exists already, and it is never overwritten", printed)

    def test_failure_after_prepare(self):
        w = world(self)
        home = "/".join(["", "home", "someone", "lwfc"])  # assembled at run time: no home folder in the repository

        def broken(out):
            raise RuntimeError("the plant failed: %s, %s" % (ROOT / "build" / "lwfc-host", home))
        with FakeGuest().installed(), mock.patch.object(run_shift, "time", NoSleep()):
            before = attributes()
            code, printed = call(arguments(w), original_run=lambda args: short_run(args, after_prepare=broken))
            for was, now in zip(before, attributes()):
                self.assertIs(now, was)
        self.assertTrue(code.startswith("run_shift: the plant failed"), code)
        r, text = record(w)
        self.assertEqual((r["run"]["status"], r["run"]["run_shift_exit"], r["ok"]), ("failed", None, False))
        self.assertTrue(r["pids"]["equal"])
        self.assertTrue(r["types"]["all_of_type"])
        self.assertIn("<checkout>", r["run"]["run_shift_error"])
        self.assertIn("<home>", r["run"]["run_shift_error"])
        for path in (str(ROOT), ROOT.as_posix(), home):
            self.assertNotIn(path, text)
        self.assertIsNone(policy_shift.WORKSTATION.search(text))

    def test_no_run_folder_when_run_shift_stops_first(self):
        w = world(self)
        with FakeGuest().installed():
            before = attributes()
            code, printed = call(arguments(w), original_run=lambda args: 0)
            for was, now in zip(before, attributes()):
                self.assertIs(now, was)
        self.assertEqual(code, policy_shift.EXIT_POLICY_RECORD)
        self.assertIn("no run folder for policy.json", printed)


class Figures(unittest.TestCase):
    """The tool's names, commands and waits, written out here and tied to the files they come from where those are in
    the checkout (the tests elsewhere use these literals, not the tool's constants)."""

    def test_names_commands_and_waits(self):
        self.assertEqual(policy_shift.SCHEMA, "loadwise-lwfc-policy-shift/1")
        self.assertEqual((policy_shift.DEV_HOSTNAME, policy_shift.DEV_FOLDER), (DEV_GUEST, "lwfc-policy-dev-v1"))
        self.assertEqual((policy_shift.SHELL_COMMAND, policy_shift.POLICY_COMMAND, policy_shift.TYPES_COMMAND),
                         (SHELL, POLICY_COMMAND, TYPES_COMMAND))
        self.assertEqual(policy_shift.DEFAULT_TYPE, "lwfc_t")
        self.assertEqual((policy_shift.START_WAIT_S, policy_shift.READY_WAIT_S, policy_shift.QUERY_TIMEOUT_S), (10.0, 20.0, 30.0))
        main = inspect.signature(policy_shift.main).parameters
        self.assertEqual((main["start_wait_s"].default, main["ready_wait_s"].default), (10.0, 20.0), "the waits of the command")
        self.assertEqual(policy_shift.EXIT_POLICY_RECORD, 3)

    def test_guests_that_hold_evidence(self):
        """The evidence guest: host name in docs/QNX_VM_WINDOWS.md, session folder in docs/SETUP.md; the scout guest:
        host name and session folder in runtime/scout_image.py."""
        self.assertEqual(policy_shift.PROTECTED, ("rover-8.0.6-v1", "loadwise-rover", "scout-service-v1", "loadwise-scout"))
        for name, source in (("rover-8.0.6-v1", "docs/SETUP.md"), ("loadwise-rover", "docs/QNX_VM_WINDOWS.md"),
                             ("scout-service-v1", "runtime/scout_image.py"), ("loadwise-scout", "runtime/scout_image.py")):
            with self.subTest(name=name):
                self.assertIn(name, (ROOT / source).read_text(encoding="utf-8"))

    def test_values_of_lwfc_image(self):
        """runtime/lwfc/lwfc_image.py (branch lwfc/policy-image) writes the owner configuration and the push records:
        its host name, label and session folder are the tool's. Checked when that file is in the checkout."""
        source = ROOT / "runtime/lwfc/lwfc_image.py"
        if not source.is_file():
            self.skipTest("runtime/lwfc/lwfc_image.py (branch lwfc/policy-image) is not in this checkout")
        text = source.read_text(encoding="utf-8")
        self.assertIn('\nHOSTNAME = "%s"\n' % DEV_GUEST, text)
        self.assertIn('\nLABEL = "%s"\n' % DEV_GUEST_LABEL, text)
        self.assertIn("qnx-vm/lwfc-policy-dev-v1", text)

    def test_push_record_holds_the_documented_policy_id(self):
        """POLICY_SHIFT.md's policy id is result.policy_id of the push record it names. Checked when that record (branch
        lwfc/policy-image) is in the checkout."""
        ids = re.findall(r"\[--expect-policy-id ([0-9a-f]{8})\]", DOC.read_text(encoding="utf-8"))
        path = ROOT / PUSH_RECORD
        if not path.is_file():
            self.skipTest(PUSH_RECORD + " (branch lwfc/policy-image) is not in this checkout")
        push = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual((push["schema"], push["hostname"], push["label"]), ("loadwise-lwfc-policy-push/1", DEV_GUEST, DEV_GUEST_LABEL))
        self.assertEqual((push["result"]["outcome"], push["result"]["policy_id"]), ("pushed", "0x" + ids[0]))
        self.assertEqual(policy_shift.policy_id(push["steps"][-1]["output"]), (int(ids[0], 16), False))


class Document(unittest.TestCase):
    """runtime/lwfc/POLICY_SHIFT.md states the tool's own values; every other number in it is a name."""

    def test_names_and_commands(self):
        doc = DOC.read_text(encoding="utf-8")
        for phrase in ("on the separate policy development guest `%s`" % DEV_GUEST,
                       "the session folder `lwfc-policy-dev-v1`",
                       '`"hostname": "%s"` and `"label": "%s"`' % (DEV_GUEST, DEV_GUEST_LABEL),
                       "`rover-8.0.6-v1`, `loadwise-rover`, `scout-service-v1` or `loadwise-scout`, the guests that hold evidence",
                       "2. It sends `%s` in one SSH login through `guest.Guest`" % POLICY_COMMAND,
                       "It then sends `%s` (pid, security type and path) in one SSH login" % TYPES_COMMAND,
                       "5. After run_shift.py returns or fails, it sends `%s` again" % POLICY_COMMAND,
                       'run.json `purpose` is "%s"' % RUN_SHIFT_PILOT_PURPOSE):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, doc)

    def test_statements_that_other_tests_hold(self):
        """Statements of POLICY_SHIFT.md, each with the test that holds the tool to it."""
        doc = DOC.read_text(encoding="utf-8")
        for phrase, test in (
                ("an `--out` that is not a new folder under `build/lwfc-dev/` of this checkout",
                 "Refusals.test_out_only_below_the_pilot_folder_of_this_checkout"),
                ("without `--out`, a `build/lwfc-dev/<run-id>` that exists", "Refusals.test_pilot_folder_of_the_run_id_exists"),
                ("The dry run makes every check that needs no guest", "Refusals.refused"),
                ("what run_shift.py itself refuses before its own first guest contact", "RunShiftRules.assertAgree"),
                ("When the pids differ, the tool hands `abort()` the START pid, so the signal reaches `lwfc_super`.",
                 "AgainstTheUnchangedRunner.test_pid_mismatch_stops_the_run_through_run_shift"),
                ("When there is no START line, `abort()` signals the marker pid, the only one known.",
                 "AgainstTheUnchangedRunner.test_missing_start_line_stops_the_run"),
                ("run_shift.py writes that stdout to `controller/super.ndjson` only when the run completes, so after a stop these "
                 "two lines are kept only in `policy.json`", "AgainstTheUnchangedRunner.test_pid_mismatch_stops_the_run_through_run_shift"),
                ("The `super_start` entry of `actions.ndjson` shows `./lwfc_super` without `on -T`, and run.json's "
                 "`controller.super_args`, written only when the run completes, holds only `lwfc_super`'s argument template.",
                 "AgainstTheUnchangedRunner.test_only_the_start_command_changes"),
                ("An address or a workstation path in this copied text is redacted and reported as a problem",
                 "Record.test_text_copied_from_run_json_is_redacted"),
                ("A record that would still hold one is not written at all", "Record.test_the_last_guard_keeps_every_address_out")):
            with self.subTest(test=test):
                self.assertIn(phrase, doc)
                cls, name = test.split(".")
                self.assertTrue(callable(getattr(globals()[cls], name, None)), test)

    def test_the_policy_id_and_its_record(self):
        doc = DOC.read_text(encoding="utf-8")
        ids = re.findall(r"\[--expect-policy-id ([0-9a-f]{8})\]", doc)
        self.assertEqual(len(ids), 1)
        self.assertIn("`%s` is the policy id that `secpol -Q` printed after the last push" % ids[0], doc)
        self.assertIn("`result.policy_id` of the push record `%s`" % PUSH_RECORD, doc)

    def test_numbers_come_from_the_tool(self):
        doc = DOC.read_text(encoding="utf-8")
        self.assertNotIn("\r", doc)
        stated = {
            "waits up to %g s for the START line" % policy_shift.START_WAIT_S: True,
            "waits up to %g s more for the READY lines of the six children" % policy_shift.READY_WAIT_S: len(contract.ROLES) == 6,
            "Each SSH login of the tool is given %g s" % policy_shift.QUERY_TIMEOUT_S: True,
            "exits with status %d instead" % policy_shift.EXIT_POLICY_RECORD: True,
            "the seven LWFC processes (`lwfc_super` and its six children)": 1 + len(contract.ROLES) == 7,
            "a policy id other than 0": policy_shift.policy_id("policy id:0") == (0, False),
            "`%s`" % policy_shift.TYPE_NAME.pattern: True,
            "schema `%s`" % policy_shift.SCHEMA: True,
            "[--expect-policy-id 2e60b298]": policy_shift.EXPECT_ID.fullmatch("2e60b298") is not None,
        }
        for phrase, holds in stated.items():
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, doc)
                self.assertTrue(holds)
        names = [policy_shift.SCHEMA, "loadwise-lwfc-policy-push/1", policy_shift.TYPE_NAME.pattern, "SHA-256", "2e60b298",
                 *policy_shift.PROTECTED, policy_shift.DEV_FOLDER, PUSH_RECORD]
        rest = re.sub(r"(?m)^\s*[0-9]+\. ", " ", doc)  # the numbers of ordered list items
        for name in sorted(names, key=len, reverse=True):
            rest = rest.replace(name, " ")
        numbers = set(re.findall(r"(?<![A-Za-z_0-9.])[0-9]+(?:\.[0-9]+)?", rest))
        allowed = {"%g" % policy_shift.START_WAIT_S, "%g" % policy_shift.READY_WAIT_S, "%g" % policy_shift.QUERY_TIMEOUT_S,
                   str(policy_shift.EXIT_POLICY_RECORD), "0"}
        self.assertEqual(numbers - allowed, set(), "a number in POLICY_SHIFT.md that the tool does not define")

    def test_label(self):
        """The label of everything from the development guest, in the document's first statement, in policy.json and in
        the owner configuration the tool requires."""
        doc = DOC.read_text(encoding="utf-8")
        self.assertTrue(doc.splitlines()[2].startswith("**Demonstration, not registered.** "), doc.splitlines()[2])
        self.assertIn('the label "%s" (the label of every record from the development guest)' % DEV_GUEST_LABEL, doc)
        self.assertIn('the purpose, which begins "development pilot under a security policy"', doc)
        self.assertEqual((policy_shift.LABEL, policy_shift.DEV_LABEL), (DEV_GUEST_LABEL, DEV_GUEST_LABEL))
        self.assertTrue(policy_shift.PURPOSE.startswith("development pilot under a security policy: "))


if __name__ == "__main__":
    unittest.main()
