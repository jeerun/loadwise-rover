"""Host tests of the LWFC demonstration-session tools, run against a HOST STAND-IN guest. NOT QNX.

runtime/lwfc/demo_terminal.py records one demonstration terminal session on a QNX guest. Here it records against
tests/lwfc/demo_stand_in_guest.py: a host process per SSH session that imitates the guest shell and lwfc_super's
stream. The recorder's guest object is a demo_terminal.DemoGuest, so guest.Guest.identity() and guest.Guest.deploy()
run unchanged, and only its ssh() and _scp() point at the stand-in. Nothing here contacts a guest or a network. No
owner configuration is read, and the only address is a documentation address (TEST-NET-1) assembled at run time.

The tests cover a whole session end to end: the plan's eleven steps, the order and clock of its records, redaction of
address-like and e-mail-like strings, kills of the session's own processes only, removal of the guest folder, the
slog2 filter, the journal and the receipt with SHA256SUMS. They also cover the refusals: a wrong ELF digest, a reused
session folder, a session id or script command outside the reviewed list, another LWFC process on the guest, a round
trip that changes an ELF, and an owner configuration of the protected evidence guest or outside the development
guest's folder. Failure scenarios cover a stop that pidin never confirms, a pidin that fails inside its pipeline (before
the deploy and after the stop: grep's status 1 alone confirms nothing), a foreign LWFC process at the stop, a
supervisor that ended before step 10, an existing guest folder, a child that pidin does not list or that the runner's
pid filter does not count, Ctrl+C after the start, and the SSH client's own failure messages, which are never
recorded. Further tests run the policy-guest variant, the page exporter and, when LWFC_CHROME names Chrome and node 22
or later is on PATH, the browser check.

  python -m unittest discover -s tests -p test_lwfc_demo_terminal.py -v
"""
import ast
import contextlib
import copy
import gzip
import hashlib
import io
import ipaddress
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from operator_ui import export_lwfc_demo_terminal as exporter  # noqa: E402
from runtime.lwfc import contract, demo_terminal, guest  # noqa: E402

STAND_IN = ROOT / "tests/lwfc/demo_stand_in_guest.py"
STAND_IN_LABEL = ("HOST STAND-IN: tests/lwfc/demo_stand_in_guest.py imitates the guest shell and lwfc_super's stream "
                  "on the host; not QNX")
DEFAULT = ROOT / "runtime/lwfc/demo/g2-default.json"
POLICY = ROOT / "runtime/lwfc/demo/g2-policy-dev.json"
DOC_ADDRESS = str(ipaddress.ip_address(0xC000020A))  # TEST-NET-1, a documentation address: the stand-in's endpoint
CHECKER = ROOT / "operator_ui/check_lwfc_demo_terminal.mjs"


class StandInGuest(demo_terminal.DemoGuest):
    """demo_terminal.DemoGuest on the stand-in. Every SSH command runs tests/lwfc/demo_stand_in_guest.py, and every
    scp copy is a local copy into its file system. corrupt names an ELF whose copy on the 'guest' gains a byte."""

    def __init__(self, state, corrupt=None):
        self.state = Path(state)
        self.address, self.port, self.options = DOC_ADDRESS, 22, []
        self.destination = "demo@" + self.address
        self.corrupt = corrupt

    def ssh(self, command):
        return [sys.executable, "-I", str(STAND_IN), str(self.state), command]

    def _scp(self, source, destination, timeout=60):
        prefix = self.destination + ":"
        if destination.startswith(prefix):
            target = self.state / "fs" / destination[len(prefix):].lstrip("/")
            data = Path(source).read_bytes()
            target.write_bytes(data + b"\0" if self.corrupt == target.name else data)
        elif source.startswith(prefix):
            shutil.copyfile(self.state / "fs" / source[len(prefix):].lstrip("/"), destination)
        else:
            raise ValueError("not a stand-in copy")


# An LWFC process of the stand-in that no session started (no supervisor reports it).
FOREIGN = dict(role="lwfc_traffic", name="lwfc_traffic", prio=22, owner=1, type=None, path="tmp/lwfc-other/lwfc_traffic")
# What a pidin that fails inside 'pidin ... | grep lwfc_' leaves in the output (the stand-in's option pidin_message).
PIDIN_FAILURE = "pidin: cannot read the process table (stand-in)"


class LateForeign(StandInGuest):
    """The stand-in, on which an LWFC process that the session did not start appears right after the deploy."""

    def deploy(self, bundle, names, run_id):
        result = guest.Guest.deploy(self, bundle, names, run_id)
        (self.state / "procs" / "777.json").write_text(json.dumps(FOREIGN), encoding="utf-8")
        return result


class ConfiguredStandIn(StandInGuest):
    """A DemoGuest built from an owner configuration as main() builds it (check_location and guest.Guest.__init__ run
    unchanged, so its private paths are known), whose ssh() and _scp() still point at the stand-in."""

    def __init__(self, config, state):
        demo_terminal.DemoGuest.__init__(self, config, "policy-development-guest")
        self.state, self.corrupt = Path(state), None


def fixture(base, foreign=False, **options):
    """Stand-in ELFs, a plan that registers their digests, and a fresh stand-in guest with these options."""
    base = Path(base)
    bundle = base / "bundle"
    bundle.mkdir(parents=True)
    for name in contract.QNX_BINARIES:
        (bundle / name).write_bytes(("STAND-IN ELF %s (not a QNX binary)\n" % name).encode("ascii"))
    plan = base / "plan.json"
    plan.write_text(json.dumps({"registered_utc": "2026-12-01T12:02:11Z", "registered_build": {
        "elf_sha256": {n: guest.sha256(bundle / n) for n in contract.QNX_BINARIES}}}), encoding="utf-8")
    state = base / "guest"
    for d in ("fs/tmp", "procs", "signals"):
        (state / d).mkdir(parents=True)
    (state / "options.json").write_text(json.dumps(dict({"respawn_delay_s": 0.05, "max_life_s": 60}, **options)),
                                        encoding="utf-8")
    (state / "slog2.txt").write_text(
        "Dec 03 09:00:00.000   lwfc.123   super*   0  lwfc_super 123 supervises run demo-earlier (stand-in)\n"
        "Dec 03 09:00:00.100   slogger2.7   main   0  not an lwfc buffer set\n", encoding="utf-8")
    if foreign:  # an LWFC process that this session did not start
        (state / "procs" / "777.json").write_text(json.dumps(FOREIGN), encoding="utf-8")
    return bundle, plan, state


def owner_config(base, *folders, identity=None, known_hosts=None):
    """A stand-in owner configuration in base/<folders>/owner.json: the TEST-NET-1 address and two files that are not
    keys. Only guest.Guest.__init__ reads it; nothing here contacts anything."""
    folder = Path(base).joinpath(*folders)
    folder.mkdir(parents=True, exist_ok=True)
    identity = Path(identity) if identity else folder / "id_stand_in"
    known_hosts = Path(known_hosts) if known_hosts else folder / "pins_stand_in"
    for path in (identity, known_hosts):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("stand-in file, not a key\n", encoding="utf-8")
    config = folder / "owner.json"
    config.write_text(json.dumps(dict(guest=DOC_ADDRESS, user="demo", ssh_port=22, identity_file=str(identity),
                                      known_hosts=str(known_hosts))), encoding="utf-8")
    return config


def record(base, bundle, plan, state, script_path=DEFAULT, session_id="g2-standin", guest_class="policy-development-guest",
           corrupt=None, g=None, pause_s=0, sleep=None):
    script, raw = demo_terminal.load_script(script_path)
    return demo_terminal.record(g or StandInGuest(state, corrupt), script, raw, script_path, bundle=bundle, plan_path=plan,
                                out_root=Path(base) / "demo", session_id=session_id, guest_class=guest_class,
                                pause_s=pause_s, stand_in=STAND_IN_LABEL, sleep=sleep or (lambda s: None),
                                log=lambda *a: None)


def stand_in_log(state):
    out = []
    for p in sorted(Path(state).glob("log-*.jsonl")):
        out += [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line]
    return out


def records(folder):
    return [json.loads(line) for line in (Path(folder) / "session.jsonl").read_text(encoding="utf-8").splitlines() if line]


def node22():
    node = shutil.which("node")
    if not node:
        return None
    try:
        version = subprocess.run([node, "--version"], capture_output=True, text=True, timeout=30).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None
    m = re.fullmatch(r"v([0-9]+)\..*", version)
    return node if m and int(m.group(1)) >= 22 else None


SESSION = {}


ONE_SHOT_NOTE = "stand-in: one-shot answer for demo@" + DOC_ADDRESS  # an address on a one-shot command's stderr


def setUpModule():
    tmp = tempfile.TemporaryDirectory(prefix="lwfc-demo-")
    base = Path(tmp.name)
    bundle, plan, state = fixture(base, one_shot_stderr=ONE_SHOT_NOTE)
    receipt = record(base, bundle, plan, state)
    SESSION.update(tmp=tmp, base=base, bundle=bundle, plan=plan, state=state, receipt=receipt,
                   folder=base / "demo" / "g2-standin")


def tearDownModule():
    SESSION["tmp"].cleanup()


class StandInSession(unittest.TestCase):
    """One whole default session against the stand-in."""

    def setUp(self):
        self.receipt, self.folder, self.state = SESSION["receipt"], SESSION["folder"], SESSION["state"]

    def test_completed_with_the_plans_eleven_steps(self):
        r = self.receipt
        self.assertEqual(r["status"], "completed", r.get("error"))
        self.assertEqual(r["schema"], "loadwise-lwfc-demo/1")
        self.assertEqual(r["purpose"], "demonstration session, not registered")
        self.assertEqual(r["stand_in"], STAND_IN_LABEL)
        self.assertEqual([s["id"] for s in r["steps"]], [str(k) for k in range(1, 12)])
        self.assertTrue(all(s["ok"] for s in r["steps"]), [s for s in r["steps"] if not s["ok"]])
        self.assertEqual(r["run_id"], "demo-g2-standin")
        self.assertEqual(r["remote_dir"], "/tmp/lwfc-demo-g2-standin")
        self.assertEqual(r["guest"]["class"], "policy-development-guest")
        self.assertIsNone(r["guest"]["location"], "a stand-in has no owner configuration")
        self.assertEqual(r["guest"]["identity"], {"system": "QNX", "release": "8.0.0", "machine": "x86pc"})
        procs = r["processes"]
        own = sorted({procs["super_pid"]} | {s["pid"] for s in procs["spawned"]})
        self.assertIn("/tmp/lwfc-demo-g2-standin/, which was removed at the end", r["guest_residue"]["data_partition"])
        self.assertIn("(pids %s)" % ", ".join(map(str, own)), r["guest_residue"]["slog2_buffer_sets"])

    def test_folder_holds_no_run_json_and_matches_its_sha256sums(self):
        names = sorted(p.name for p in self.folder.iterdir())
        self.assertEqual(names, ["SHA256SUMS", "receipt.json", "session.jsonl", "slog2info.txt", "traffic.journal.gz"])
        sums = dict(reversed(line.split("  ")) for line in (self.folder / "SHA256SUMS").read_text(encoding="utf-8").splitlines())
        self.assertEqual(sorted(sums), [n for n in names if n != "SHA256SUMS"])
        for name, digest in sums.items():
            self.assertEqual(hashlib.sha256((self.folder / name).read_bytes()).hexdigest(), digest, name)
        self.assertEqual(self.receipt["files_sha256"]["session.jsonl"], sums["session.jsonl"])

    def test_records_in_arrival_order_on_one_host_clock(self):
        recs = records(self.folder)
        self.assertGreater(len(recs), 60)
        last = 0
        for r in recs:
            self.assertEqual(list(r), ["host_ns", "stream", "text", "exit"])
            self.assertIsInstance(r["host_ns"], int)
            self.assertGreaterEqual(r["host_ns"], last)
            self.assertIn(r["stream"], ("note", "cmd", "out", "super", "exit"))
            self.assertEqual(r["exit"] is not None, r["stream"] == "exit" and r["text"] != "[exit ?]")
            last = r["host_ns"]
        clock = self.receipt["clock"]["host"]
        self.assertEqual(clock["source"], "time.perf_counter_ns")
        self.assertLessEqual(clock["resolution_s"], 0.001)
        self.assertTrue(clock["monotonic"])
        self.assertEqual(self.receipt["host_span_ns"], recs[-1]["host_ns"])
        self.assertRegex(self.receipt["started_utc"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
        self.assertRegex(self.receipt["finished_utc"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")

    def test_the_terminal_shows_the_plans_commands_in_order(self):
        recs = records(self.folder)
        cmds = [r["text"] for r in recs if r["stream"] == "cmd"]
        procs = self.receipt["processes"]
        door = next(k for k in procs["killed"] if k["role"] == "lwfc_cell.door_f")["pid"]
        pidin = demo_terminal.PIDIN
        remote = "/tmp/lwfc-demo-g2-standin"
        expected = ["uname -s && uname -r && uname -m", pidin, "umask 077 && mkdir " + remote,
                    "chmod 700 " + " ".join(remote + "/" + n for n in contract.QNX_BINARIES), "uname -sr",
                    "cd %s && echo LWFC_SUPER_PID $$ && exec ./lwfc_super --run-id demo-g2-standin --bin-dir %s --run-dir %s "
                    "--port 47210 --bind <ipv4> --duration-s 900" % (remote, remote, remote),
                    pidin, "ls -l /dev/lwfc", "cat /dev/lwfc/fleet", "echo ESTOP > /dev/lwfc/control", "cat /dev/lwfc/fleet",
                    "echo RESUME > /dev/lwfc/control", "kill -9 %d" % door, pidin, "kill %d" % procs["super_pid"], pidin,
                    "slog2info", "ls -1 " + remote, "rm -rf %s && echo removed" % remote]
        self.assertEqual(cmds, expected)
        k = next(i for i, r in enumerate(recs) if r["stream"] == "cmd" and r["text"] == "uname -sr")
        self.assertEqual((recs[k + 1]["stream"], recs[k + 1]["text"]), ("out", "QNX 8.0.0"))
        self.assertEqual((recs[k + 2]["stream"], recs[k + 2]["exit"]), ("exit", 0))
        estop = next(i for i, r in enumerate(recs) if r["text"] == "echo ESTOP > /dev/lwfc/control")
        fleet = [r["text"] for r in recs[estop:] if r["stream"] == "out" and r["text"].startswith("CV1 ")]
        self.assertIn("STOP - ESTOP", fleet[0])
        slog2 = next(i for i, r in enumerate(recs) if r["text"] == "slog2info")
        self.assertEqual(recs[slog2 + 1]["stream"], "exit", "slog2info's own output is not shown")

    def test_supervisor_lines_and_the_respawn(self):
        sup = [r["text"] for r in records(self.folder) if r["stream"] == "super"]
        events = [t.split()[3] + " " + t.split()[4] for t in sup if t.startswith("LWFC1 SUPER")]
        door = next(k for k in self.receipt["processes"]["killed"] if k["role"] == "lwfc_cell.door_f")["pid"]
        self.assertEqual(events[:2], ["START lwfc_super", "LOCKDOWN lwfc_super"])
        self.assertEqual(sum(e.startswith("SPAWN ") for e in events), 7, "six roles and one respawn")
        self.assertIn("ROSTER lwfc_traffic", events)
        self.assertEqual(events[-1], "END lwfc_super")
        death = next(i for i, t in enumerate(sup) if " DEATH lwfc_cell.door_f %d " % door in t)
        respawn = next(i for i, t in enumerate(sup) if i > death and " SPAWN lwfc_cell.door_f " in t)
        new = int(sup[respawn].split()[5])
        self.assertNotEqual(new, door)
        self.assertTrue(any(" READY lwfc_cell.door_f %d " % new in t for t in sup[respawn:]))
        detail = next(s for s in self.receipt["steps"] if s["id"] == "8")["detail"]
        self.assertEqual((detail["pid"], detail["new_pid"], detail["death_seen"]), (door, new, True))

    def test_kills_only_the_sessions_own_processes_and_stops_them_all(self):
        procs = self.receipt["processes"]
        own = {procs["super_pid"]} | {s["pid"] for s in procs["spawned"]}
        self.assertEqual([(k["role"], k["signal"]) for k in procs["killed"]],
                         [("lwfc_cell.door_f", "KILL"), ("lwfc_super", "TERM")])
        self.assertTrue(all(k["pid"] in own and k["exit"] == 0 for k in procs["killed"]))
        kills = [e["command"] for e in stand_in_log(self.state) if e["kind"] == "shell" and e["command"].startswith("kill")]
        self.assertEqual(sorted(int(c.split()[-1]) for c in kills), sorted(k["pid"] for k in procs["killed"]))
        self.assertTrue(procs["stop_confirmed_in_pidin"])
        self.assertEqual(procs["session_pids_left_after_stop"], [])
        self.assertEqual(list((self.state / "procs").glob("*.json")), [], "a stand-in process is left")
        stop = next(s for s in self.receipt["steps"] if s["id"] == "10")["detail"]
        self.assertTrue(stop["end_seen"] and stop["pidin_answered"] and stop["no_lwfc_line"])

    def test_guest_folder_removed_and_nothing_forbidden_sent(self):
        self.assertTrue(self.receipt["remote_dir_created"])
        self.assertTrue(self.receipt["remote_dir_removed"])
        self.assertFalse((self.state / "fs/tmp/lwfc-demo-g2-standin").exists())
        never = re.compile(r"uname\s+-\w*[an]|hostname|ifconfig|netstat|run_shift|pidin\b.*\bfds?\b|\bslay\b")
        sent = [e["command"] for e in stand_in_log(self.state)]
        self.assertTrue(sent)
        self.assertEqual([c for c in sent if never.search(c)], [])

    def test_every_written_text_is_redacted(self):
        texts = [r["text"] for r in records(self.folder)]
        self.assertTrue(any("listen=<ipv4>" in t for t in texts), "the stand-in's address-like string was not redacted")
        self.assertTrue(any("--bind <ipv4>" in t for t in texts))
        self.assertEqual(texts.count("stand-in: one-shot answer for demo@<ipv4>"), 3, "identity, mkdir and chmod")
        self.assertIn("<email>", (self.folder / "slog2info.txt").read_text(encoding="utf-8"))
        for p in self.folder.iterdir():
            data = p.read_bytes()
            text = (gzip.decompress(data) if p.suffix == ".gz" else data).decode("utf-8", "replace")
            self.assertFalse(guest.has_address(text), p.name)
            for literal in (DOC_ADDRESS, demo_terminal.LOOPBACK, "@example.invalid"):
                self.assertNotIn(literal, text, p.name)
        self.assertEqual(self.receipt["guest"]["address"], "from the owner configuration; not recorded")

    def test_slog2_keeps_only_this_sessions_processes(self):
        lines = (self.folder / "slog2info.txt").read_text(encoding="utf-8").splitlines()
        own = set(self.receipt["slog2"]["pids"])
        self.assertTrue(lines)
        self.assertTrue(all(int(re.search(r"\slwfc\.([0-9]+)\s", l).group(1)) in own for l in lines))
        self.assertFalse(any("demo-earlier" in l or "slogger2" in l for l in lines))
        self.assertEqual(self.receipt["slog2"]["dropped_other_lwfc_lines"], 1)
        self.assertEqual(self.receipt["slog2"]["kept_lines"], len(lines))

    def test_journal_fetched_and_elf_digests_bound_to_the_plan(self):
        journal = gzip.decompress((self.folder / "traffic.journal.gz").read_bytes())
        self.assertIn(b"stand-in journal line 1 of run demo-g2-standin", journal)
        self.assertEqual(self.receipt["guest_files"]["traffic.journal"]["sha256"], hashlib.sha256(journal).hexdigest())
        elf = self.receipt["elf"]
        plan = json.loads(SESSION["plan"].read_bytes())["registered_build"]["elf_sha256"]
        for name in contract.QNX_BINARIES:
            b = elf["binaries"][name]
            self.assertEqual((b["plan_sha256"], b["local_sha256"], b["guest_roundtrip_sha256"], b["equal"]),
                             (plan[name], plan[name], plan[name], True))
        self.assertEqual(self.receipt["script"]["sha256"], hashlib.sha256(DEFAULT.read_bytes()).hexdigest())
        self.assertEqual(self.receipt["tool"]["sha256_lf"], demo_terminal.lf_sha256(ROOT / "runtime/lwfc/demo_terminal.py"))

    def test_every_command_has_an_exit_code(self):
        cmds = self.receipt["commands"]
        self.assertTrue(cmds)
        for c in cmds:
            self.assertIsNone(c["error"], c)
            self.assertIsInstance(c["exit"], int, c)
            self.assertIsNotNone(c["done_ns"], c)
        self.assertEqual({c["via"] for c in cmds}, {"ssh", "shell", "scp", "stream"})
        self.assertEqual(sum(c["via"] == "scp" for c in cmds), 11, "five copies out, five back, the journal")

    def test_a_session_folder_is_never_reused(self):
        before = {p.name: p.read_bytes() for p in self.folder.iterdir()}
        sent = len(stand_in_log(self.state))
        with self.assertRaises(demo_terminal.Refused) as ctx:
            record(SESSION["base"], SESSION["bundle"], SESSION["plan"], self.state)
        self.assertIn("never reused", str(ctx.exception))
        self.assertEqual(len(stand_in_log(self.state)), sent, "the refused session contacted the stand-in")
        self.assertEqual({p.name: p.read_bytes() for p in self.folder.iterdir()}, before)


class Refusals(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="lwfc-demo-refuse-")
        self.base = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_a_wrong_elf_digest_is_refused_before_any_guest_contact(self):
        bundle, plan, state = fixture(self.base)
        data = json.loads(plan.read_text(encoding="utf-8"))
        data["registered_build"]["elf_sha256"]["lwfc_gw"] = "0" * 64
        plan.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaises(demo_terminal.Refused) as ctx:
            record(self.base, bundle, plan, state)
        self.assertIn("lwfc_gw differs from plan.json registered_build.elf_sha256", str(ctx.exception))
        self.assertEqual(stand_in_log(state), [])
        self.assertFalse((self.base / "demo").exists())

    def test_a_session_id_with_a_word_never_sent_is_refused_before_any_guest_contact(self):
        bundle, plan, state = fixture(self.base)
        for sid in ("g2-route", "g2-ssh", "g2-arp-1", "g2-dhcpd", "g2-hostname", "g2-slay", "g2-reboot"):
            with self.assertRaises(demo_terminal.Refused) as ctx:
                record(self.base, bundle, plan, state, session_id=sid)
            self.assertIn("would put a word this tool never sends into a guest command", str(ctx.exception))
        self.assertEqual(stand_in_log(state), [])
        self.assertFalse((self.base / "demo").exists())

    def test_guard_refuses_every_word_never_sent(self):
        for bad in ("uname -n", "uname -a", "uname -sn", "hostname", "ifconfig", "netstat -rn", "sockstat", "ip addr",
                    "route show", "arp -a", "pidin fds", "pidin -p 1 fd", "python runtime/lwfc/run_shift.py", "ssh x",
                    "scp a b", "slay lwfc_traffic", "killall lwfc_cell", "shutdown", "reboot", "secpolpush", "dhcpcd",
                    "echo a\nuname -n", "echo a\runame -n", "echo é"):
            with self.assertRaises(demo_terminal.Refused, msg=bad):
                demo_terminal.guard(bad)
        for good in (demo_terminal.PIDIN, demo_terminal.PIDIN_TYPES, "uname -sr", "kill -9 900123", "slog2info",
                     demo_terminal.REMOVE % "/tmp/lwfc-demo-g2-x", "on -T lwfc_probe_t cat /dev/lwfc/fleet"):
            demo_terminal.guard(good)

    def test_a_missing_elf_is_refused(self):
        bundle, plan, state = fixture(self.base)
        (bundle / "lwfc_statusd").unlink()
        with self.assertRaises(demo_terminal.Refused):
            record(self.base, bundle, plan, state)
        self.assertEqual(stand_in_log(state), [])

    def test_a_changed_round_trip_fails_the_session_and_removes_the_folder(self):
        bundle, plan, state = fixture(self.base)
        r = record(self.base, bundle, plan, state, corrupt="lwfc_gw")
        self.assertEqual(r["status"], "failed")
        self.assertIn("round-tripped", r["error"])
        self.assertTrue(r["remote_dir_created"] and r["remote_dir_removed"])
        self.assertFalse((state / "fs/tmp/lwfc-demo-g2-standin").exists())
        self.assertFalse(any(e["kind"] == "stream" for e in stand_in_log(state)), "lwfc_super was started")
        self.assertFalse(r["steps"][0]["ok"])
        self.assertTrue((self.base / "demo/g2-standin/receipt.json").is_file(), "a failed session is kept")
        last = records(self.base / "demo/g2-standin")[-1]["text"]
        self.assertIn("; no LWFC process of the session was started; guest folder removed", last)

    def test_another_lwfc_process_on_the_guest_refuses_the_session(self):
        bundle, plan, state = fixture(self.base, foreign=True)
        r = record(self.base, bundle, plan, state)
        self.assertEqual(r["status"], "failed")
        self.assertIn("already run", r["error"])
        sent = [e["command"] for e in stand_in_log(state)]
        self.assertFalse(any("mkdir" in c or c.startswith("kill") for c in sent), sent)
        self.assertTrue((state / "procs/777.json").is_file(), "the other process was touched")
        self.assertEqual(list((state / "signals").iterdir()), [])
        self.assertFalse(r["remote_dir_created"])

    def options(self, state, **extra):
        data = json.loads((state / "options.json").read_text(encoding="utf-8"))
        (state / "options.json").write_text(json.dumps(dict(data, **extra)), encoding="utf-8")

    def test_an_unconfirmed_process_check_refuses_the_session(self):
        bundle, plan, state = fixture(self.base)
        self.options(state, fail_commands=[demo_terminal.PIDIN])
        r = record(self.base, bundle, plan, state)
        self.assertEqual(r["status"], "failed")
        self.assertIn("did not confirm that no LWFC process runs (exit 127)", r["error"])
        self.assertFalse(any("mkdir" in e["command"] for e in stand_in_log(state)))
        self.assertFalse(r["remote_dir_created"])

    def test_a_pidin_that_fails_inside_its_pipeline_confirms_nothing(self):
        bundle, plan, state = fixture(self.base)
        self.options(state, pidin_message=dict(line=PIDIN_FAILURE, when="always"))
        r = record(self.base, bundle, plan, state)
        self.assertEqual(r["status"], "failed")
        self.assertIn("did not confirm that no LWFC process runs (exit 1, and pidin printed a line that is not a row of "
                      "its listing)", r["error"])
        self.assertFalse(any("mkdir" in e["command"] for e in stand_in_log(state)))
        self.assertFalse(r["remote_dir_created"])
        texts = [x["text"] for x in records(self.base / "demo/g2-standin")]
        self.assertIn(PIDIN_FAILURE, texts)
        self.assertIn("; no LWFC process of the session was started; guest folder not created", texts[-1])

    def test_pidin_answers_only_with_rows_of_its_listing(self):
        listing = demo_terminal.pidin_listing
        row = " 9740317   1 lwfc_super          30r RECEIVE        1                           "
        cell = " 9748511   2 lwfc_cell           20r CONDVAR        (0x2b240347c8)              "
        other = "    4242   1 test_lwfc_probe     10r RECEIVE        1"
        for r, rows, answered in ((dict(exit=0, output=row + "\n" + cell), 2, True),
                                  (dict(exit=1, output=""), 0, True),
                                  (dict(exit=0, output=other), 0, True),
                                  (dict(exit=1, output=PIDIN_FAILURE), 0, False),
                                  (dict(exit=0, output=row + "\n" + PIDIN_FAILURE), 1, False),
                                  (dict(exit=0, output=""), 0, False),
                                  (dict(exit=1, output=row), 1, False),
                                  (dict(exit=127, output="sh: pidin: not found"), 0, False),
                                  (dict(exit=None, output="", error="timeout"), 0, False),
                                  (dict(exit=None, output=row, error="shell closed"), 1, False),
                                  (dict(exit=1, output="", error="timeout"), 0, False)):  # an error answers nothing
            got = listing(r)
            self.assertEqual((len(got[0]), got[1]), (rows, answered), r)
        snapshot = ROOT / "results/lwfc/shift-a-20261201t124203z/controller/snapshot-end.txt"
        if snapshot.is_file():  # a registered run's own pidin listing, as 'grep lwfc_' would select it
            section = snapshot.read_text(encoding="utf-8").split("# --- pidin\n", 1)[1].split("\n# --- ", 1)[0]
            lines = [line for line in section.splitlines() if "lwfc_" in line]
            rows, answered = listing(dict(exit=0, output="\n".join(lines)))
            self.assertTrue(answered)
            self.assertEqual(len(rows), len(lines))
            self.assertEqual({row["name"] for row in rows}, {"lwfc_super", "lwfc_traffic", "lwfc_cell", "lwfc_gw", "lwfc_statusd"})

    def test_a_supervisor_that_fails_to_start_is_never_signalled(self):
        bundle, plan, state = fixture(self.base)
        self.options(state, start_fails=True)
        r = record(self.base, bundle, plan, state)
        self.assertEqual(r["status"], "failed")
        self.assertIn("did not report START", r["error"])
        sent = [e["command"] for e in stand_in_log(state) if e["kind"] == "shell"]
        self.assertFalse(any(c.startswith("kill") for c in sent), "an ended lwfc_super was signalled: %s" % sent)
        self.assertEqual(r["processes"]["killed"], [])
        self.assertNotIn("lwfc_super stopped by the cleanup", r["cleanup_notes"], "its stream had ended")
        self.assertTrue(r["remote_dir_created"] and r["remote_dir_removed"])
        self.assertFalse((state / "fs/tmp/lwfc-demo-g2-standin").exists())
        self.assertEqual(next(c for c in r["commands"] if c["via"] == "stream")["exit"], 3)

    def test_a_stop_that_pidin_never_confirms_is_not_completed(self):
        bundle, plan, state = fixture(self.base)
        self.options(state, fail_after_stop=[demo_terminal.PIDIN])
        r = record(self.base, bundle, plan, state)
        self.assertEqual(r["status"], "completed_with_failures")
        self.assertFalse(r["processes"]["stop_confirmed_in_pidin"])
        stop = next(s for s in r["steps"] if s["id"] == "10")
        self.assertFalse(stop["ok"])
        detail = stop["detail"]
        self.assertEqual((detail["kill_exit"], detail["end_seen"], detail["pidin_answered"], detail["stop_confirmed_in_pidin"]),
                         (0, True, False, False))
        self.assertEqual([c["exit"] for c in r["commands"] if c["command"] == demo_terminal.PIDIN
                          and c["step"] in ("10", "cleanup")], [127, 127])
        self.assertTrue(all(s["ok"] for s in r["steps"] if s["id"] != "10"))
        last = records(self.base / "demo/g2-standin")[-1]["text"]
        self.assertIn("completed_with_failures", last)
        self.assertIn("the stop of the session's processes was NOT confirmed", last)

    def test_a_pidin_message_after_the_stop_is_not_a_confirmation(self):
        bundle, plan, state = fixture(self.base)
        self.options(state, pidin_message=dict(line=PIDIN_FAILURE, when="after_stop"))
        r = record(self.base, bundle, plan, state)
        self.assertEqual(r["status"], "completed_with_failures")
        self.assertFalse(r["processes"]["stop_confirmed_in_pidin"])
        stop = next(s for s in r["steps"] if s["id"] == "10")
        self.assertFalse(stop["ok"])
        d = stop["detail"]
        self.assertEqual((d["kill_exit"], d["end_seen"], d["pidin_answered"], d["stop_confirmed_in_pidin"], d["no_lwfc_line"]),
                         (0, True, False, False, False))
        self.assertEqual([c["exit"] for c in r["commands"] if c["command"] == demo_terminal.PIDIN
                          and c["step"] in ("10", "cleanup")], [1, 1], "grep's 'no line selected' after a failed pidin")
        self.assertTrue(all(s["ok"] for s in r["steps"] if s["id"] != "10"))
        self.assertEqual(list((state / "procs").glob("*.json")), [], "the stand-in's processes did stop")
        texts = [x["text"] for x in records(self.base / "demo/g2-standin")]
        self.assertEqual(texts.count(PIDIN_FAILURE), 2)
        self.assertEqual(texts.count("# pidin did not answer with its listing (exit 1); the stop is not confirmed"), 2)
        self.assertIn("the stop of the session's processes was NOT confirmed", texts[-1])

    def test_a_foreign_lwfc_process_at_the_stop_fails_step_10_and_is_left_alone(self):
        bundle, plan, state = fixture(self.base)
        r = record(self.base, bundle, plan, state, g=LateForeign(state))
        self.assertEqual(r["status"], "completed_with_failures")
        self.assertTrue(all(s["ok"] for s in r["steps"] if s["id"] != "10"))
        stop = next(s for s in r["steps"] if s["id"] == "10")
        self.assertFalse(stop["ok"])
        self.assertEqual((stop["detail"]["foreign_lwfc_pids"], stop["detail"]["no_lwfc_line"]), ([777], False))
        self.assertTrue(stop["detail"]["stop_confirmed_in_pidin"], "the session's own processes did stop")
        self.assertTrue(r["processes"]["stop_confirmed_in_pidin"])
        self.assertTrue((state / "procs/777.json").is_file(), "the other process was touched")
        self.assertEqual([p.name for p in (state / "signals").iterdir() if p.name.startswith("777-")], [])
        self.assertFalse(any(e["command"].startswith("kill") and e["command"].endswith(" 777") for e in stand_in_log(state)))
        notes = [x["text"] for x in records(self.base / "demo/g2-standin") if x["stream"] == "note"]
        self.assertTrue(any("did not start (pid 777); they are left alone" in t for t in notes), notes)

    def test_an_ended_supervisor_is_never_signalled_again(self):
        bundle, plan, state = fixture(self.base)
        session = self.base / "demo/g2-standin/session.jsonl"
        calls = []

        def end_it_after_step_9(seconds):  # record()'s pause between steps
            calls.append(seconds)
            if len(calls) != 9:
                return
            pid = int(sorted(state.glob("alive-*"))[0].name.split("-")[1])
            (state / "signals" / ("%d-TERM.sig" % pid)).write_text("{}", encoding="utf-8")  # it ends, as at --duration-s
            deadline = time.monotonic() + 30
            while "lwfc_super: the SSH stream ended" not in session.read_text(encoding="utf-8"):
                self.assertLess(time.monotonic(), deadline, "the stand-in supervisor did not end")
                time.sleep(0.02)

        r = record(self.base, bundle, plan, state, pause_s=0.01, sleep=end_it_after_step_9)
        procs = r["processes"]
        door = next(k["pid"] for k in procs["killed"] if k["role"] == "lwfc_cell.door_f")
        self.assertEqual([e["command"] for e in stand_in_log(state) if e["command"].startswith("kill")],
                         ["kill -9 %d" % door], "the ended lwfc_super was signalled")
        self.assertEqual([k["signal"] for k in procs["killed"]], ["KILL"])
        stop = next(s for s in r["steps"] if s["id"] == "10")
        self.assertFalse(stop["ok"])
        self.assertEqual((stop["detail"]["kill_exit"], stop["detail"]["end_seen"]), (None, True))
        self.assertTrue(procs["stop_confirmed_in_pidin"])
        self.assertEqual(r["status"], "completed_with_failures")
        notes = [x["text"] for x in records(self.base / "demo/g2-standin") if x["stream"] == "note"]
        self.assertIn("# lwfc_super's stream had already ended (after its END line); pid %d is not signalled"
                      % procs["super_pid"], notes)

    def test_an_existing_guest_folder_is_never_removed(self):
        bundle, plan, state = fixture(self.base)
        folder = state / "fs/tmp/lwfc-demo-g2-standin"
        folder.mkdir(parents=True)
        (folder / "keep").write_text("not this session's\n", encoding="utf-8")
        r = record(self.base, bundle, plan, state)
        self.assertEqual(r["status"], "failed")
        self.assertIn("umask 077 && mkdir /tmp/lwfc-demo-g2-standin", r["error"])
        self.assertFalse(r["remote_dir_created"] or r["remote_dir_removed"])
        self.assertTrue((folder / "keep").is_file(), "a folder this session did not create was removed")
        self.assertFalse(any(e["command"].startswith("rm ") for e in stand_in_log(state)))
        self.assertIn("nothing: the session did not create its folder", r["guest_residue"]["data_partition"])

    def test_a_child_that_pidin_does_not_list_is_never_killed(self):
        bundle, plan, state = fixture(self.base, hide_in_pidin=["lwfc_cell.door_f"])
        r = record(self.base, bundle, plan, state)
        self.assertEqual(r["status"], "completed_with_failures")
        step8 = next(s for s in r["steps"] if s["id"] == "8")
        self.assertFalse(step8["ok"])
        self.assertIn("is not a lwfc_cell row in pidin; nothing was killed", step8["detail"]["error"])
        self.assertFalse(any(e["command"].startswith("kill -9") for e in stand_in_log(state)))
        self.assertEqual([k["role"] for k in r["processes"]["killed"]], ["lwfc_super"])

    def test_a_child_outside_the_runners_pid_filter_is_never_killed(self):
        bundle, plan, state = fixture(self.base, bare_spawn="lwfc_cell.door_f")
        r = record(self.base, bundle, plan, state)
        self.assertEqual(r["status"], "completed_with_failures")
        step8 = next(s for s in r["steps"] if s["id"] == "8")
        self.assertFalse(step8["ok"])
        self.assertIn("no pid of lwfc_cell.door_f in lwfc_super's SPAWN lines", step8["detail"]["error"])
        self.assertFalse(any(e["command"].startswith("kill -9") for e in stand_in_log(state)))

    def test_an_abort_after_the_start_stops_the_supervisor_and_cleans_up(self):
        bundle, plan, state = fixture(self.base)
        calls = []

        def interrupt_after_step_3(seconds):  # record()'s pause between steps: Ctrl+C on the host
            calls.append(seconds)
            if len(calls) == 3:
                raise KeyboardInterrupt

        r = record(self.base, bundle, plan, state, pause_s=0.01, sleep=interrupt_after_step_3)
        self.assertEqual((r["status"], r["error"]), ("aborted", "interrupted on the host"))
        self.assertEqual([s["id"] for s in r["steps"]], ["1", "2", "3"])
        procs = r["processes"]
        self.assertEqual(procs["killed"], [dict(role="lwfc_super", pid=procs["super_pid"], signal="TERM", exit=0,
                                                step="cleanup")])
        self.assertTrue(procs["stop_confirmed_in_pidin"])
        self.assertEqual(procs["session_pids_left_after_stop"], [])
        self.assertIn("lwfc_super stopped by the cleanup", r["cleanup_notes"])
        self.assertEqual(list((state / "procs").glob("*.json")), [])
        self.assertTrue(r["remote_dir_created"] and r["remote_dir_removed"])
        self.assertFalse((state / "fs/tmp/lwfc-demo-g2-standin").exists())
        self.assertTrue((self.base / "demo/g2-standin/traffic.journal.gz").is_file())

    def test_a_child_left_after_the_stop_gets_kill_9_and_is_reported(self):
        bundle, plan, state = fixture(self.base)
        self.options(state, leave_on_stop="lwfc_cell.lift_w")
        r = record(self.base, bundle, plan, state)
        self.assertEqual(r["status"], "completed_with_failures")
        lift = next(s["pid"] for s in r["processes"]["spawned"] if s["role"] == "lwfc_cell.lift_w")
        self.assertEqual(r["processes"]["session_pids_left_after_stop"], [lift])
        self.assertIn(dict(role="left after the stop", pid=lift, signal="KILL", exit=0, step="10"), r["processes"]["killed"])
        stop = next(s for s in r["steps"] if s["id"] == "10")
        self.assertFalse(stop["ok"])
        self.assertEqual(stop["detail"]["session_pids_left"], [lift])
        self.assertTrue(r["processes"]["stop_confirmed_in_pidin"], "the cleanup's second pidin found nothing left")
        self.assertEqual(list((state / "procs").glob("*.json")), [])
        self.assertTrue(r["remote_dir_removed"])

    def test_scripts_hold_only_reviewed_commands(self):
        for path in (DEFAULT, POLICY):
            script, _ = demo_terminal.load_script(path)
            self.assertEqual(demo_terminal.validate_script(script), [], path.name)
        base, _ = demo_terminal.load_script(DEFAULT)
        for bad in ("uname -n", "uname -a", "ifconfig", "pidin fds", "pidin -p 1 fd", "netstat -an", "hostname",
                    "python runtime/lwfc/run_shift.py --owner-config x", "cat /etc/passwd", "kill -9 1",
                    "rm -rf /tmp/lwfc-demo-x", "slay lwfc_traffic", "cat /dev/lwfc/fleet; uname -n",
                    "on -T lwfc_probe_t sh -c 'echo ESTOP > /dev/lwfc/control'"):
            script = copy.deepcopy(base)
            script["steps"][1]["commands"] = [{"command": bad, "expect": 0}]
            self.assertTrue(demo_terminal.validate_script(script), bad)
        for mutate, what in ((lambda s: s["steps"].insert(0, s["steps"].pop(2)), "start before deploy"),
                             (lambda s: s["steps"][0].update(optional=True), "optional deploy"),
                             (lambda s: s["steps"][7].update(role="lwfc_super"), "kill_child of the supervisor"),
                             (lambda s: s["steps"][7].update(signal="TERM"), "another signal"),
                             (lambda s: s["steps"].append(dict(s["steps"][1], id="12")), "a step after fetch"),
                             (lambda s: s.update(purpose="registered guest run"), "another purpose")):
            script = copy.deepcopy(base)
            mutate(script)
            self.assertTrue(demo_terminal.validate_script(script), what)

    def test_scripts_run_only_on_the_development_guest(self):
        for path in (DEFAULT, POLICY):
            script, _ = demo_terminal.load_script(path)
            self.assertEqual(script["guest_classes"], ["policy-development-guest"], path.name)
        script, _ = demo_terminal.load_script(DEFAULT)
        script["guest_classes"] = ["registered-evidence-guest"]
        self.assertIn("guest_classes must name classes of policy-development-guest", demo_terminal.validate_script(script))
        bundle, plan, state = fixture(self.base)
        for path in (DEFAULT, POLICY):
            with self.assertRaises(demo_terminal.Refused) as ctx:
                record(self.base, bundle, plan, state, script_path=path, guest_class="registered-evidence-guest")
            self.assertIn("unknown guest class", str(ctx.exception))
        self.assertEqual(stand_in_log(state), [])
        self.assertFalse((self.base / "demo").exists())

    def test_dry_run_prints_the_commands_and_contacts_nothing(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = demo_terminal.main(["--dry-run", "--bundle", str(self.base / "absent")])
        self.assertEqual(code, 0)
        text = out.getvalue()
        for needle in ("DRY RUN", "uname -sr", demo_terminal.PIDIN, "echo ESTOP > /dev/lwfc/control", "--bind <ipv4>",
                       "kill -9 <pid of lwfc_cell.door_f", "kill <pid of lwfc_super", "slog2info", "rm -rf /tmp/lwfc-demo-g2-"):
            self.assertIn(needle, text)
        self.assertFalse(guest.has_address(text))


class GuestLocation(unittest.TestCase):
    """Which guest a session may touch, checked before any guest contact. The owner configurations here are stand-ins
    in a temporary folder; nothing is contacted."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="lwfc-demo-where-")
        self.base = Path(self.tmp.name)
        if demo_terminal.protected_name(self.base):
            self.skipTest("the temporary folder's own path names the protected guest")

    def tearDown(self):
        self.tmp.cleanup()

    def test_the_evidence_guests_folders_are_refused_before_the_file_is_read(self):
        for k, folder in enumerate(("rover-8.0.6-v1", "Rover-8.0.6-V1", "loadwise-rover")):
            config = owner_config(self.base, "qnx-vm-%d" % k, folder)
            config.write_text("not JSON: refused by its path before guest.py reads it", encoding="utf-8")
            with self.assertRaises(demo_terminal.Refused) as ctx:
                demo_terminal.DemoGuest(config, "policy-development-guest")
            self.assertIn("the guest that holds the native and registered evidence", str(ctx.exception))

    def test_ssh_files_of_the_evidence_guest_are_refused(self):
        evidence = self.base / "qnx-vm" / "rover-8.0.6-v1"
        for files in (dict(known_hosts=evidence / "pins"), dict(identity=evidence / "id_stand_in")):
            config = owner_config(self.base, "qnx-vm", "lwfc-policy-dev-v1", **files)
            with self.assertRaises(demo_terminal.Refused) as ctx:
                demo_terminal.DemoGuest(config, "policy-development-guest")
            self.assertIn("native and registered evidence", str(ctx.exception))

    def test_the_class_is_tied_to_the_configuration_folder(self):
        config = owner_config(self.base, "qnx-vm", "scout-service-v1")
        with self.assertRaises(demo_terminal.Refused) as ctx:
            demo_terminal.DemoGuest(config, "policy-development-guest")
        self.assertIn("inside that guest's folder lwfc-policy-dev-v1", str(ctx.exception))
        with self.assertRaises(demo_terminal.Refused):
            demo_terminal.DemoGuest(config, "registered-evidence-guest")

    def test_a_development_guest_configuration_is_accepted_and_recorded(self):
        config = owner_config(self.base, "qnx-vm", "lwfc-policy-dev-v1", known_hosts=self.base / "pins" / "kh")
        g = demo_terminal.DemoGuest(config, "policy-development-guest")
        self.assertEqual(g.location, {"class": "policy-development-guest", "guest_folder": "lwfc-policy-dev-v1",
                                      "owner_config_in_guest_folder": True, "ssh_key_in_guest_folder": True,
                                      "host_key_pin_in_guest_folder": False})

    def test_a_session_needs_a_checked_guest(self):
        bundle, plan, state = fixture(self.base)
        script, raw = demo_terminal.load_script(DEFAULT)
        with self.assertRaises(demo_terminal.Refused) as ctx:
            demo_terminal.record(StandInGuest(state), script, raw, DEFAULT, bundle=bundle, plan_path=plan,
                                 out_root=self.base / "demo", session_id="g2-unchecked",
                                 guest_class="policy-development-guest", pause_s=0, log=lambda *a: None)
        self.assertIn("needs a DemoGuest built from an owner configuration", str(ctx.exception))
        self.assertEqual(stand_in_log(state), [])
        self.assertFalse((self.base / "demo").exists())

    def test_main_refuses_the_evidence_guest_first(self):
        config = owner_config(self.base, "qnx-vm", "rover-8.0.6-v1")
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code = demo_terminal.main(["--owner-config", str(config), "--guest-class", "policy-development-guest",
                                       "--bundle", str(self.base / "absent")])
        self.assertEqual(code, 2)
        self.assertIn("native and registered evidence", err.getvalue())
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            demo_terminal.main(["--owner-config", str(config), "--guest-class", "registered-evidence-guest"])

    def test_protected_names_are_those_of_scout_image(self):
        source = (ROOT / "runtime/scout_image.py").read_text(encoding="utf-8")
        self.assertEqual(ast.literal_eval(re.search(r"^PROTECTED = (\(.*\))$", source, re.M).group(1)),
                         demo_terminal.PROTECTED)


class SshClientMessages(unittest.TestCase):
    """OpenSSH's own messages name the workstation's paths, the owner's SSH files and the host key's fingerprint. They are
    never recorded. The stand-in plays the SSH client failing; its lines are assembled here at run time."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="lwfc-demo-ssh-")
        self.base = Path(self.tmp.name)
        if demo_terminal.protected_name(self.base):
            self.skipTest("the temporary folder's own path names the protected guest")
        self.bundle, self.plan, self.state = fixture(self.base)
        self.config = owner_config(self.base, "qnx-vm", "lwfc-policy-dev-v1")
        self.g = ConfiguredStandIn(self.config, self.state)
        files = demo_terminal.ssh_files(self.g)
        key, pins = files["SSH identity file"], files["known_hosts file"]
        home = "\\".join(["C:", "Users", "someone", ".ssh", "id_ed25519"])  # a home folder, as Windows OpenSSH prints one
        fingerprint = "SHA256:" + "Q2xhdWRl" * 5 + "MDA"
        self.private = [str(self.config), key, pins, home, fingerprint]
        self.banner = ["@" * 59, "@    WARNING: REMOTE HOST IDENTIFICATION HAS CHANGED!     @", "@" * 59,
                       "The fingerprint for the ED25519 key sent by the remote host is", fingerprint + ".",
                       "Add correct host key in %s to get rid of this message." % pins,
                       "Offending ED25519 key in %s:1" % pins, 'Load key "%s": bad permissions' % home,
                       "Permissions for '%s' are too open." % key,
                       "ED25519 host key for %s has changed and you have requested strict checking." % DOC_ADDRESS,
                       "Host key verification failed."]

    def tearDown(self):
        self.tmp.cleanup()

    def fail(self, *commands):
        options = json.loads((self.state / "options.json").read_text(encoding="utf-8"))
        options["client_failure"] = dict(commands=list(commands), lines=self.banner)
        (self.state / "options.json").write_text(json.dumps(options), encoding="utf-8")

    def assert_nothing_private(self, folder):
        for path in folder.iterdir():
            text = path.read_text(encoding="utf-8")
            low = text.casefold().replace("\\", "/")
            for s in self.private:
                self.assertNotIn(s.casefold().replace("\\", "/"), low, path.name)
            self.assertFalse(guest.has_address(text), path.name)
            self.assertIsNone(demo_terminal.private_marker(text), path.name)
        for r in records(folder):
            self.assertIsNone(demo_terminal.private_marker(r["text"]), r["text"])

    def test_a_one_shot_client_failure_is_recorded_as_its_kind_only(self):
        self.fail(demo_terminal.IDENTITY_COMMAND)
        r = record(self.base, self.bundle, self.plan, self.state, g=self.g)
        self.assertEqual(r["status"], "failed")
        self.assertIn("exit 255", r["error"])
        folder = self.base / "demo/g2-standin"
        self.assertEqual(sorted(p.name for p in folder.iterdir()), ["SHA256SUMS", "receipt.json", "session.jsonl"])
        texts = [x["text"] for x in records(folder)]
        self.assertIn("ssh: exit 255, host-key verification failed (the SSH client's own message is not recorded)", texts)
        self.assertFalse(any("REMOTE HOST IDENTIFICATION" in t for t in texts))
        self.assert_nothing_private(folder)
        page = self.base / "page.html"
        exporter.export(folder, page)
        html = page.read_text(encoding="utf-8")
        self.assertIsNone(demo_terminal.private_marker(html))
        self.assertFalse(guest.has_address(html))

    def test_client_messages_on_a_stream_are_withheld(self):
        self.fail("exec /bin/sh")
        r = record(self.base, self.bundle, self.plan, self.state, g=self.g)
        self.assertEqual(r["status"], "failed")
        self.assertFalse(r["remote_dir_created"])
        folder = self.base / "demo/g2-standin"
        texts = [x["text"] for x in records(folder) if x["stream"] == "out"]
        withheld = [t for t in texts if t.startswith("<line withheld: it named ")]
        self.assertEqual(len(withheld), 5, texts)  # the fingerprint, two lines with the pin file, two with key paths
        self.assertIn("@    WARNING: REMOTE HOST IDENTIFICATION HAS CHANGED!     @", texts)
        self.assertIn("ED25519 host key for <ipv4> has changed and you have requested strict checking.", texts)
        self.assert_nothing_private(folder)

    def test_the_owner_paths_are_withheld_by_their_own_literals(self):
        # Without the home-folder rule (the temporary folder may lie in a home folder, or not), only the private paths
        # of the owner configuration can withhold 'Permissions for <identity file> are too open.'
        self.fail("exec /bin/sh")
        with mock.patch.object(demo_terminal, "HOME_PATH", re.compile(r"(?!)")):
            r = record(self.base, self.bundle, self.plan, self.state, g=self.g)
            folder = self.base / "demo/g2-standin"
            texts = [x["text"] for x in records(folder) if x["stream"] == "out"]
            self.assertEqual(r["status"], "failed")
            self.assertEqual(sum(t.startswith("<line withheld: it named ") for t in texts), 5, texts)
            self.assert_nothing_private(folder)
        self.assertEqual(demo_terminal.private_marker("Permissions for '/srv/vm/key' are too open.", ("/srv/vm/key",)),
                         "a workstation path")
        self.assertIsNone(demo_terminal.private_marker("Permissions for '/srv/vm/key' are too open."))
        literal = demo_terminal.private_literals([self.config])
        self.assertIn(str(self.config.resolve()).casefold().replace("\\", "/"), literal)
        self.assertIn(str(self.config.resolve().parent).casefold().replace("\\", "/"), literal)

    def test_private_markers(self):
        # Assembled at run time, so that this file holds no home folder and no key block.
        home = "\\".join(["C:", "Users", "someone", "AppData", "Local", "LoadWise"])
        for text in (home, home.replace("\\", "/"), "/".join(["D:", "", "users", "", "x"]), "/" + "home/someone/x",
                     "/" + "Users/someone", "SHA256:" + "AbCd" * 11, "MD5:" + ":".join(["ab"] * 16),
                     "Offending ED25519 key in x:1", "UserKnownHostsFile=known_hosts",
                     "-----BEGIN " + "OPENSSH PRIVATE " + "KEY-----", "~/.ssh/config",
                     "WARNING: UNPROTECTED PRIVATE " + "KEY FILE!", '"identity_file": "x"'):
            self.assertIsNotNone(demo_terminal.private_marker(text), text)
            self.assertTrue(demo_terminal.clean(text).startswith("<line withheld: it named "), text)
        literal = demo_terminal.private_literals([self.config])
        self.assertEqual(demo_terminal.private_marker("Add correct host key in %s to get rid" % self.config, literal),
                         "a workstation path")
        for text in (" 9740317   1 lwfc_super          30r RECEIVE        1", "QNX 8.0.0", "uname -sr",
                     "LWFC1 SUPER 4000123 START lwfc_super 9740317 run=demo-g2-x,sched=RR30,user=root",
                     "CV1 carrier pack - 0 1 0ms HOLD - NO_OBS 0 NONE - - - pack",
                     "-r--r--r--  1 root      root              0 Dec 03 10:15 fleet",
                     "# lwfc_super   sha256 %s  local = guest read-back = plan.json registered_build: yes" % ("ab" * 32),
                     "ssh: exit 255, host-key verification failed (the SSH client's own message is not recorded)",
                     "<line withheld: it named an SSH file>", "@    WARNING: REMOTE HOST IDENTIFICATION HAS CHANGED!     @"):
            self.assertIsNone(demo_terminal.private_marker(text, literal), text)
            self.assertEqual(demo_terminal.clean(text, literal), text)

    def test_the_home_path_rule_is_the_judge_sites(self):
        source = (ROOT / "scripts/stage_judge_site.py").read_text(encoding="utf-8")
        rule = re.search(r'^HOME_PATH=re\.compile\((r".*")\)$', source, re.M).group(1)
        self.assertEqual(ast.literal_eval(rule), demo_terminal.HOME_PATH.pattern)

    def test_registered_guest_lines_are_not_withheld(self):
        controller = ROOT / "results/lwfc/shift-a-20261201t124203z/controller"
        if not (controller / "super.ndjson").is_file():
            self.skipTest("the registered run folder is not in this checkout")
        lines = [json.loads(l)["line"] for l in (controller / "super.ndjson").read_text(encoding="utf-8").splitlines() if l]
        for name in ("slog2info.txt", "snapshot-end.txt", "pidin-info.txt"):
            lines += (controller / name).read_text(encoding="utf-8").splitlines()
        self.assertGreater(len(lines), 1000)
        self.assertEqual([l for l in lines if demo_terminal.private_marker(l)], [])


class PolicyVariant(unittest.TestCase):
    """The policy-guest script on the stand-in: its optional steps are recorded and never decide the status."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="lwfc-demo-policy-")
        base = Path(cls.tmp.name)
        bundle, plan, cls.state = fixture(base)
        cls.receipt = record(base, bundle, plan, cls.state, script_path=POLICY, session_id="policy-standin",
                             guest_class="policy-development-guest")
        cls.folder = base / "demo/policy-standin"

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_optional_steps_recorded(self):
        r = self.receipt
        self.assertEqual(r["status"], "completed", r.get("error"))
        steps = {s["id"]: s for s in r["steps"]}
        self.assertEqual(sorted(k for k, s in steps.items() if s["optional"]), ["2a", "4a", "6a", "6b", "6c", "9a"])
        secpol = steps["2a"]["detail"]["commands"][0]
        self.assertEqual((secpol["command"], secpol["exit"], secpol["expectation_met"]), ("secpol -Q", 127, True))
        probe = steps["6a"]["detail"]["commands"][0]
        self.assertEqual((probe["exit"], probe["expectation_met"]), (1, True))
        self.assertEqual(steps["6b"]["detail"]["commands"][0]["exit"], 0)
        self.assertTrue(all(s["ok"] for s in steps.values()))
        self.assertEqual(r["processes"]["security_type"], "lwfc_super_t")
        cmds = [x["text"] for x in records(self.folder) if x["stream"] == "cmd"]
        self.assertTrue(any("exec on -T lwfc_super_t ./lwfc_super --run-id demo-policy-standin" in c for c in cmds))
        typed = [x["text"] for x in records(self.folder) if x["stream"] == "out" and " lwfc_super_t " in x["text"]]
        self.assertTrue(typed, "pidin -f a_n rows")

    def test_the_start_pid_is_used_when_on_runs_lwfc_super_as_a_child(self):
        recs = records(self.folder)
        marker = next(int(x["text"].split()[1]) for x in recs if x["stream"] == "super"
                      and x["text"].startswith("LWFC_SUPER_PID "))
        procs = self.receipt["processes"]
        self.assertNotEqual(marker, procs["super_pid"])
        self.assertIn("# the shell's pid %d differs from lwfc_super's START pid %d; the START pid is used"
                      % (marker, procs["super_pid"]), [x["text"] for x in recs])
        self.assertIn(dict(role="lwfc_super", pid=procs["super_pid"], signal="TERM", exit=0, step="10"), procs["killed"])
        self.assertFalse(any(e["command"] == "kill %d" % marker for e in stand_in_log(self.state)))


class PageExport(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="lwfc-demo-page-")
        self.base = Path(self.tmp.name)
        self.folder = SESSION["folder"]

    def tearDown(self):
        self.tmp.cleanup()

    def test_page_is_self_contained_labelled_and_deterministic(self):
        a, b = self.base / "a/demo-terminal.html", self.base / "b/demo-terminal.html"
        result = exporter.export(self.folder, a)
        exporter.export(self.folder, b)
        page = a.read_text(encoding="utf-8")
        self.assertEqual(a.read_bytes(), b.read_bytes())
        self.assertEqual(result["records"], len(records(self.folder)))
        date = SESSION["receipt"]["started_utc"][:10]
        self.assertIn("HOST STAND-IN, NOT QNX · demonstration session g2-standin · recorded %s · not registered" % date, page)
        self.assertNotRegex(page, r"(?i)(src|href)\s*=\s*[\"']?(https?:|//)")
        self.assertIn("window.demoTerminal = window.lwfcTerminal = api", page)
        data = json.loads(re.search(r'<script id="sessionData" type="application/json">(.*?)</script>', page, re.S).group(1))
        self.assertEqual(data["session_jsonl_sha256"], hashlib.sha256((self.folder / "session.jsonl").read_bytes()).hexdigest())
        self.assertEqual([r[2] for r in data["records"]], [r["text"] for r in records(self.folder)])
        self.assertFalse(guest.has_address(page))

    def test_header_names_qnx_only_for_a_qnx_receipt(self):
        receipt = dict(SESSION["receipt"], stand_in=None)
        self.assertTrue(exporter.header_text(receipt).startswith("QNX 8.0 guest · demonstration session g2-standin · recorded "))
        self.assertTrue(exporter.header_text(receipt).endswith(" · not registered"))
        failed = dict(receipt, status="failed")
        self.assertTrue(exporter.header_text(failed).endswith(" · not registered · session failed"))
        unknown = dict(receipt, guest=dict(receipt["guest"], identity=None))
        self.assertTrue(exporter.header_text(unknown).startswith("QNX guest (identity not confirmed)"))

    def test_existing_page_is_never_overwritten(self):
        out = self.base / "page.html"
        out.write_text("keep", encoding="utf-8")
        with contextlib.redirect_stderr(io.StringIO()):
            code = exporter.main(["--session", str(self.folder), "--out", str(out)])
        self.assertEqual(code, 2)
        self.assertEqual(out.read_text(encoding="utf-8"), "keep")

    def tampered(self, name, text):
        """A copy of the session whose first record reads text, with SHA256SUMS made to match again."""
        folder = self.base / name
        shutil.copytree(self.folder, folder)
        lines = (folder / "session.jsonl").read_text(encoding="utf-8").splitlines()
        lines[0] = json.dumps(dict(json.loads(lines[0]), text=text), separators=(",", ":"))
        (folder / "session.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
        sums = (folder / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
        digest = hashlib.sha256((folder / "session.jsonl").read_bytes()).hexdigest()
        sums = [("%s  session.jsonl" % digest) if s.endswith("  session.jsonl") else s for s in sums]
        (folder / "SHA256SUMS").write_text("\n".join(sums) + "\n", encoding="utf-8", newline="\n")
        return folder

    def test_a_changed_or_unredacted_session_is_refused(self):
        changed = self.base / "changed"
        shutil.copytree(self.folder, changed)
        with open(changed / "session.jsonl", "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(dict(host_ns=10 ** 15, stream="out", text="added later", exit=None)) + "\n")
        with self.assertRaisesRegex(exporter.ExportError, "differs from SHA256SUMS"):
            exporter.export(changed, self.base / "x.html")
        with self.assertRaisesRegex(exporter.ExportError, "holds an address"):
            exporter.export(self.tampered("leaked", "guest at " + DOC_ADDRESS), self.base / "y.html")
        for k, (text, marker) in enumerate((("Offending ED25519 key in " + "/".join(["C:", "Users", "someone", "pins:1"]),
                                             "a workstation path"),
                                            ("SHA256:" + "Q2xhdWRl" * 5 + "MDA.", "SSH key material"),
                                            ("Add correct host key in D:/keys/known_hosts", "an SSH file"))):
            with self.assertRaisesRegex(exporter.ExportError, "session.jsonl line 1 names " + marker):
                exporter.export(self.tampered("private-%d" % k, text), self.base / ("z%d.html" % k))
        self.assertEqual(sorted(p.name for p in self.base.glob("*.html")), [])

    @unittest.skipUnless(os.environ.get("LWFC_CHROME") and node22(),
                         "the browser check needs LWFC_CHROME (a Chrome executable) and node 22 or later on PATH")
    def test_browser_check_on_the_stand_in_session(self):
        page = self.base / "demo-terminal-g2-standin.html"
        exporter.export(self.folder, page)
        node, chrome = node22(), os.environ["LWFC_CHROME"]
        run = subprocess.run([node, str(CHECKER), chrome, str(page), str(self.folder)], cwd=ROOT, capture_output=True,
                             text=True, timeout=600)
        self.assertEqual(run.returncode, 0, run.stdout[-3000:] + run.stderr[-3000:])
        receipt = json.loads((self.base / "demo-terminal-g2-standin.check.json").read_text(encoding="utf-8"))
        self.assertEqual(receipt["verdict"], "PASS")
        self.assertEqual(receipt["failures"], [])
        self.assertEqual(sorted(receipt["views"]), ["capture", "film"])
        self.assertTrue(receipt["session"]["stand_in"])
        self.assertGreaterEqual(len(receipt["seek_points_ns"]), 20)
        again = subprocess.run([node, str(CHECKER), "--check", str(page), str(self.folder)], cwd=ROOT, capture_output=True,
                               text=True, timeout=120)
        self.assertEqual(again.returncode, 0, again.stdout + again.stderr)
        twice = subprocess.run([node, str(CHECKER), chrome, str(page), str(self.folder)], cwd=ROOT, capture_output=True,
                               text=True, timeout=120)
        self.assertNotEqual(twice.returncode, 0, "an existing check receipt was overwritten")


if __name__ == "__main__":
    unittest.main()
