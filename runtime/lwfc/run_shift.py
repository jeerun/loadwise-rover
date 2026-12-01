"""Run an LWFC shift of results/lwfc/plan.json (optionally with one fault case of faults.json) and keep everything per run.

The plan is a draft until its registered_utc is set; guest runs made before that are development pilots (--pilot).

Two controllers, never confused:

  --owner-config <operator-local.json>   QNX 8.0 guest (the orchestrator's single target session). Deploys the QNX
      build from build/gcc_ntox86_64/lwfc/ into /tmp/lwfc-<run>/ (each binary under its real name, digests compared
      after a round trip), starts lwfc_super over SSH, runs the host plant against lwfc_gw over UDP on the host-only
      network, writes the shift's operator lines into /dev/lwfc/control from a guest shell, takes /dev/lwfc and
      pidin snapshots, injects process faults by name (kill -9, kill -STOP/-CONT with pids read from pidin), then
      fetches the guest journal and files and a filtered slog2info dump. Output: results/lwfc/<run>/ for a registered
      run; with --pilot (a development run before registration) build/lwfc-dev/<run>/, and the guest folder is
      removed afterwards. The command line of lwfc_super and the other agreed values: runtime/lwfc/contract.py.
  --stand-in   HOST STAND-IN: the same shift against build/lwfc-host/lwfc_host on loopback (one host process that
      runs the same portable core). Operator lines travel as LWFC1 OP frames; process faults are emulated on the
      stand-in process. Output: build/lwfc-runs/<run>/. Never QNX evidence.

Per run: run.json (runner receipt), shift.json and fault.json (copies), plant.ndjson.gz, frames.ndjson.gz,
actions.ndjson, controller/ (stand-in log and journal, or guest files, super output, snapshots, slog2) and
check.json from runtime/lwfc/check_lwfc.py. Host times are host monotonic ns/ms after the plant's shift start;
guest times are recorded as the guest printed them and are never subtracted from host times.
Python 3.12 standard library only.
"""
import argparse
from datetime import datetime, timezone
import gzip
import hashlib
import json
import os
from pathlib import Path
import queue
import re
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from runtime.lwfc import contract  # noqa: E402
from runtime.lwfc import model as site_model  # noqa: E402
from runtime.lwfc.plant import STEP_MS, Loop, Plant, plant_injections, shift_ops  # noqa: E402

SCHEMA = "loadwise-lwfc-run/1"
QNX_BINARIES = contract.QNX_BINARIES
QNX_BUNDLE = ROOT / "build/gcc_ntox86_64/lwfc"
HOST_BUILD = ROOT / "build/lwfc-host"
DEFAULT_SUPER_ARGS = contract.SUPER_ARGS
DEFAULT_PORT = contract.UDP_PORT
FAULTS = ROOT / "results/lwfc/faults.json"
STAND_IN_LABEL = "HOST STAND-IN: decisions by build/lwfc-host/lwfc_host, one host process on the host monotonic clock (NOT QNX)"
GUEST_LABEL = "QNX %s guest: decisions by the deployed LWFC processes on the guest's CLOCK_MONOTONIC"
SLOG2_LINE = re.compile(r"\s%s[A-Za-z0-9_]*\.([0-9]+)\s" % contract.SLOG2_BUFFER_SET)
SPAWN_LINE = re.compile(r"LWFC1 SUPER [0-9]+ SPAWN \S+ ([1-9][0-9]*) ")


def run_pids(super_pid, super_lines):
    """The pids of one run's LWFC processes: lwfc_super itself and every child it spawned, respawns included (the SPAWN
    lines of its stdout)."""
    pids = {int(super_pid)}
    for line in super_lines:
        m = SPAWN_LINE.match(line)
        if m:
            pids.add(int(m.group(1)))
    return pids


def slog2_for_run(text, pids):
    """The slog2info lines of one run: lines of an lwfc buffer set (named lwfc.<pid> by slog2info) whose pid is one of
    the run's pids. slogger2 keeps the buffers of processes that have exited, so a dump also holds the lines of every
    earlier run on the guest; those are counted, not kept (the guest's logs are never cleared). Returns (kept lines,
    number of lwfc lines of other processes)."""
    kept, other = [], 0
    for line in text.splitlines():
        m = SLOG2_LINE.search(line)
        if not m:
            continue
        if int(m.group(1)) in pids:
            kept.append(line)
        else:
            other += 1
    return kept, other
# The portable core sources whose LF digests tie a guest build to the host build that replays its journal: the files
# directly in include/lwfc/ (traffic, cells, protocol, journal, admission, site model). include/lwfc/qnx/ holds the QNX
# process logic, which the host replay build (lwfc_host) does not compile.
CORE_PREFIX = "include/lwfc/"


def core_source(path):
    return path.startswith(CORE_PREFIX) and "/" not in path[len(CORE_PREFIX):]


def utc():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_json(path, data):
    Path(path).write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8", newline="\n")


def load_shift(path, model):
    shift = json.loads(Path(path).read_text(encoding="utf-8"))
    if shift.get("schema") != "loadwise-lwfc-shift/1" or not re.fullmatch(r"[a-z0-9-]{1,24}", shift.get("id", "")):
        raise ValueError("not an LWFC shift file")
    if shift["site"]["sha256_lf"] != model.site_sha256:
        raise ValueError("the shift was registered for a different survey than include/lwfc/site_model.inc")
    shift_ops(shift)  # validates the operator lines
    if not (0 < shift["duration_s"] <= 3600):
        raise ValueError("shift duration out of range")
    return shift


def load_fault(case_id, faults=FAULTS):
    data = json.loads(Path(faults).read_text(encoding="utf-8"))
    for case in data["cases"]:
        if case["id"] == case_id:
            return dict(case, common_expect=data["common_expect"], base_shift=data["base_shift"], faults_sha256=sha256(faults))
    raise ValueError("no fault case %r in %s" % (case_id, faults))


class Actions:
    """actions.ndjson: every runner action with host times (ns after the shift start; null before it)."""

    def __init__(self, path):
        self.stream = open(path, "w", encoding="utf-8", newline="\n")
        self.lock = threading.Lock()
        self.start_ns = None
        self.n = 0
        self.records = []

    def rel(self, abs_ns):
        return None if abs_ns is None or self.start_ns is None else abs_ns - self.start_ns

    def write(self, kind, **fields):
        with self.lock:
            self.n += 1
            record = dict(n=self.n, kind=kind, **fields)
            self.records.append(record)
            self.stream.write(json.dumps(record, separators=(",", ":")) + "\n")
            self.stream.flush()
            return record

    def close(self):
        self.stream.close()


class Worker:
    """Runs blocking runner actions (SSH, process control) off the 20 ms plant loop, in submission order."""

    def __init__(self, name):
        self.tasks = queue.Queue()
        self.thread = threading.Thread(target=self._run, name=name, daemon=True)
        self.thread.start()

    def _run(self):
        while True:
            task = self.tasks.get()
            if task is None:
                return
            try:
                task()
            except Exception as exc:  # recorded by the task itself where it matters; never stop the plant
                sys.stderr.write("runner action failed: %s\n" % type(exc).__name__)

    def submit(self, task):
        self.tasks.put(task)

    def finish(self, timeout=60):
        self.tasks.put(None)
        self.thread.join(timeout)


class HostLoad:
    """The host's total CPU load while the shift runs, once a second, from the operating system's own counter (Windows:
    typeperf "\\Processor(_Total)\\% Processor Time"; elsewhere /proc/stat), so a run shows whether the host was idle.
    t_s is host monotonic seconds after the sampler started; it is never compared with guest time. Only the numbers are
    kept: typeperf's header, which names the computer, is dropped."""

    def __init__(self, path):
        self.path = path
        self.samples = []
        self.source = None
        self.stop = threading.Event()
        self.proc = None
        self.thread = threading.Thread(target=self._run, name="host-load", daemon=True)

    def start(self):
        self.t0 = time.monotonic()
        self.thread.start()

    def _add(self, value):
        self.samples.append((round(time.monotonic() - self.t0, 3), round(value, 2)))

    def _run(self):
        try:
            if os.name == "nt":
                self.source = 'typeperf "\\Processor(_Total)\\% Processor Time" -si 1'
                self.proc = subprocess.Popen(["typeperf", "\\Processor(_Total)\\% Processor Time", "-si", "1"],
                                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
                for line in self.proc.stdout:
                    m = re.fullmatch(r'"[^"]*","([0-9.]+)"', line.strip())
                    if m:
                        self._add(float(m.group(1)))
                    if self.stop.is_set():
                        break
            else:
                self.source = "/proc/stat, total minus idle and iowait"

                def read():
                    v = [int(x) for x in Path("/proc/stat").read_text().splitlines()[0].split()[1:]]
                    return sum(v), v[3] + (v[4] if len(v) > 4 else 0)
                last = read()
                while not self.stop.wait(1.0):
                    now = read()
                    total, idle = now[0] - last[0], now[1] - last[1]
                    if total > 0:
                        self._add(100.0 * (total - idle) / total)
                    last = now
        except Exception as exc:
            self.source = (self.source or "host load") + " (failed: %s)" % type(exc).__name__

    def finish(self):
        self.stop.set()
        if self.proc:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=5)
            except Exception:
                pass
        self.thread.join(timeout=5)
        with open(self.path, "w", encoding="utf-8", newline="\n") as f:
            for t_s, value in self.samples:
                f.write(json.dumps(dict(t_s=t_s, cpu_percent=value), separators=(",", ":")) + "\n")
        values = sorted(v for _, v in self.samples)
        q = lambda p: values[min(len(values) - 1, max(0, -(-len(values) * p // 100) - 1))] if values else None  # nearest rank
        return dict(source=self.source, file=self.path.name, samples=len(values), p50=q(50), p95=q(95),
                    max=values[-1] if values else None, quantiles="nearest rank",
                    note="total CPU of the Windows host (all logical processors) while the shift ran; the guest's "
                         "virtual CPUs are host threads and count in it")


def free_udp_port():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


# ---- host stand-in -----------------------------------------------------------------------------------------------
class StandIn:
    label = STAND_IN_LABEL
    mode = "host-stand-in"
    ops_on_wire = True

    def __init__(self, out, run_id, port, actions):
        exe = HOST_BUILD / ("lwfc_host.exe" if os.name == "nt" else "lwfc_host")
        receipt = HOST_BUILD / "build.json"
        if not (exe.is_file() and receipt.is_file()):
            raise SystemExit("run_shift: build the host stand-in first: python runtime/lwfc/build_lwfc.py --host")
        build = json.loads(receipt.read_text(encoding="utf-8"))
        if build["output_sha256"].get(exe.name) != sha256(exe):
            raise SystemExit("run_shift: build/lwfc-host/%s differs from its build receipt; rebuild" % exe.name)
        self.exe, self.build, self.receipt_sha256 = exe, build, sha256(receipt)
        self.run_id, self.port, self.actions = run_id, port, actions
        self.dir = out / "controller"
        self.dir.mkdir()
        self.journal = self.dir / "traffic.journal"
        self.instances = []
        self.proc = None
        self.address = ("127.0.0.1", port)
        self.end_ms = None

    def start(self, duration_s):
        n = len(self.instances) + 1
        log = self.dir / ("standin-%d.log" % n)
        stream = open(log, "wb")
        started = time.monotonic_ns()
        self.proc = subprocess.Popen([str(self.exe), "--run-id", self.run_id, "--port", str(self.port), "--journal", str(self.journal),
                                      "--record-inputs", "--quiet", "--duration-s", "%.3f" % duration_s],
                                     stdout=stream, stderr=subprocess.STDOUT)
        stream.close()
        banner = None
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline and banner is None:
            text = log.read_text(encoding="utf-8", errors="replace")
            banner = re.search(r"LWFC HOST STAND-IN \(.*\) run=\S+ .* pid=(\d+) .* journal_lines_recovered=(\d+)(?: recovery_stopped=(\S+))?", text)
            if banner is None:
                if self.proc.poll() is not None:
                    break
                time.sleep(0.02)
        if banner is None:
            raise RuntimeError("the host stand-in did not start")
        inst = dict(n=n, pid=int(banner.group(1)), log=log.name, journal_lines_recovered=int(banner.group(2)),
                    recovery_stopped=banner.group(3), start_ns=self.actions.rel(started), exit=None)
        self.instances.append(inst)
        self.actions.write("stand_in_start", instance=n, pid=inst["pid"], duration_s=duration_s, start_ns=inst["start_ns"],
                           journal_lines_recovered=inst["journal_lines_recovered"])
        return inst

    def prepare(self, duration_s):
        self.end_ms = None
        self.start(duration_s + 5)

    def kill(self):
        t = time.monotonic_ns()
        self.proc.kill()
        code = self.proc.wait(timeout=10)
        self.instances[-1]["exit"] = code
        return t

    def _suspend(self, resume):
        if os.name == "nt":
            import ctypes
            ntdll = ctypes.WinDLL("ntdll")
            fn = ntdll.NtResumeProcess if resume else ntdll.NtSuspendProcess
            status = fn(ctypes.c_void_p(int(self.proc._handle)))
            if status != 0:
                raise OSError("NtSuspend/ResumeProcess status %d" % status)
        else:
            os.kill(self.proc.pid, signal.SIGCONT if resume else signal.SIGSTOP)

    def fault(self, action, remaining_s):
        """Emulate a guest process fault on the single stand-in process."""
        kind = action["kind"]
        if kind == "stop_cont":
            t0 = time.monotonic_ns()
            self._suspend(False)
            t1 = time.monotonic_ns()
            time.sleep(action["stop_ms"] / 1000.0)
            self._suspend(True)
            t2 = time.monotonic_ns()
            self.actions.write("fault", fault="stop_cont", emulation="whole stand-in process suspended", process=action["process"],
                               sent_ns=self.actions.rel(t0), stopped_ns=self.actions.rel(t1), continued_ns=self.actions.rel(t2),
                               done_ns=self.actions.rel(t2), pid=self.instances[-1]["pid"])
        elif kind == "signal" and action["signal"] == "KILL":
            pid = self.instances[-1]["pid"]
            t0 = self.kill()
            self.actions.write("fault", fault="kill", emulation="whole stand-in process killed", process=action["process"],
                               sent_ns=self.actions.rel(t0), done_ns=self.actions.rel(t0), pid=pid, exit=self.instances[-1]["exit"])
            time.sleep(0.5)  # the first respawn back-off of lwfc_super
            inst = self.start(max(1.0, remaining_s() + 5))
            self.actions.write("respawn", emulation="stand-in started again on the same journal", pid=inst["pid"],
                               done_ns=inst["start_ns"], journal_lines_recovered=inst["journal_lines_recovered"])
        else:
            raise ValueError("fault action %r is not applicable to the host stand-in" % kind)

    def control(self, line):
        raise RuntimeError("the host stand-in receives operator lines as OP frames")

    def abort(self):
        if self.proc is not None and self.proc.poll() is None:
            self.proc.kill()

    def finish(self):
        try:
            code = self.proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            code = self.proc.wait(timeout=10)
        self.instances[-1]["exit"] = code
        return dict(kind="host stand-in", label=self.label, executable=self.exe.relative_to(ROOT).as_posix(),
                    executable_sha256=sha256(self.exe), build_receipt="build/lwfc-host/build.json",
                    build_receipt_sha256=self.receipt_sha256, compiler=self.build.get("compiler_version"),
                    build_test=self.build.get("test", {}).get("summary"), instances=self.instances,
                    journal="controller/traffic.journal", address="loopback")


# ---- QNX guest ---------------------------------------------------------------------------------------------------
class GuestController:
    label = GUEST_LABEL % "(release not yet read)"
    mode = "qnx-guest"
    ops_on_wire = False

    def __init__(self, owner_config, bundle, out, run_id, port, super_args, actions, bind=True, clean=False):
        from runtime.lwfc import guest as guest_mod
        self.gm = guest_mod
        self.guest = guest_mod.Guest(owner_config)
        self.bundle, self.out, self.run_id, self.port, self.actions = Path(bundle), out, run_id, port, actions
        # The template only: {bind} is filled from the owner configuration at start and never recorded.
        if self.gm.has_address(super_args):
            raise ValueError("--super-args must not contain an address; the gateway's bind address comes from the owner configuration")
        self.super_args = super_args + (" " + contract.SUPER_BIND_ARGS if bind and "{bind}" not in super_args else "")
        self.clean = clean  # remove the deployed folder from the guest once its files are fetched
        self.dir = out / "controller"
        self.dir.mkdir()
        self.address = (self.guest.address, port)
        self.super = self.ctl = self.snap = None
        self.super_pid = None
        self.remote = None

    def prepare(self, duration_s):
        for name in QNX_BINARIES:
            if not (self.bundle / name).is_file():
                raise SystemExit("run_shift: %s is missing from %s (build the QNX processes first)" % (name, self.bundle))
        receipt = self.bundle / "build.json"
        if not receipt.is_file():
            raise SystemExit("run_shift: %s is missing; build with runtime/lwfc/build_lwfc.py --qnx-target" % receipt)
        self.build = json.loads(receipt.read_text(encoding="utf-8"))
        self.build_sha256 = sha256(receipt)
        recorded = self.build.get("elf_sha256")
        if not isinstance(recorded, dict):
            raise SystemExit("run_shift: the QNX build receipt has no elf_sha256")
        for name in QNX_BINARIES:
            if recorded.get(name) != self.gm.sha256(self.bundle / name):
                raise SystemExit("run_shift: %s is missing from its QNX build receipt or differs from it" % name)
        shutil.copyfile(receipt, self.dir / "qnx-build.json")
        self.identity = self.guest.identity()
        self.label = GUEST_LABEL % self.identity["release"]
        self.remote, self.binaries = self.guest.deploy(self.bundle, QNX_BINARIES, self.run_id)
        self.actions.write("deploy", remote_dir=self.remote, binaries=self.binaries, identity=self.identity)
        self.ctl = self.gm.Shell(self.guest)
        self.snap = self.gm.Shell(self.guest)
        # The guest's processors, memory and boot time as QNX reports them (the VirtualBox configuration is not visible
        # from inside; docs/QNX_VM_WINDOWS.md describes it).
        r = self.ctl.run("pidin info", timeout=20)
        (self.dir / "pidin-info.txt").write_text(self.gm.redact(r.get("output", "")) + "\n", encoding="utf-8", newline="\n")
        self._record("pidin_info", r, file="controller/pidin-info.txt")
        template = self.super_args.format(run=self.run_id, dir=self.remote, port=self.port, bind="{bind}")
        if not re.fullmatch(r"[A-Za-z0-9_./{}= -]+", template):
            raise ValueError("unsupported characters in --super-args")
        args = template.replace("{bind}", self.guest.address)
        command = "cd %s && echo LWFC_SUPER_PID $$ && exec ./lwfc_super %s" % (self.remote, args)
        self.super = self.gm.Stream(self.guest, command)
        self.actions.write("super_start", command="./lwfc_super " + template.replace("{bind}", "<guest address from the owner configuration>"))
        ns, line = self.super.next_line(timeout=15)
        m = re.fullmatch(r"LWFC_SUPER_PID ([1-9][0-9]*)", line or "")
        if not m:
            raise RuntimeError("lwfc_super did not start")
        self.super_pid = int(m.group(1))
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            r = self.ctl.run("test -w /dev/lwfc/control && echo ready")
            if r.get("exit") == 0:
                break
            time.sleep(0.25)
        else:
            raise RuntimeError("/dev/lwfc/control did not appear within 20 s")
        self.snapshot("boot")

    def _record(self, kind, r, **fields):
        return self.actions.write(kind, sent_ns=self.actions.rel(r.get("sent_ns")), done_ns=self.actions.rel(r.get("done_ns")),
                                  exit=r.get("exit"), error=r.get("error"), **fields)

    def control(self, line, scheduled_ms):
        submit = time.monotonic_ns()
        r = self.ctl.run("echo '%s' > /dev/lwfc/control" % line)
        self._record("control", r, line=line, scheduled_ms=scheduled_ms, submit_ns=self.actions.rel(submit),
                     output=self.gm.redact(r.get("output", ""))[:400])

    def snapshot(self, tag, scheduled_ms=None):
        r = self.snap.run("cat /dev/lwfc/fleet; echo '# --- cells'; cat /dev/lwfc/cells; echo '# --- orders'; cat /dev/lwfc/orders; "
                          "echo '# --- pidin'; pidin -F '%a %b %N %p %J %B'", timeout=20)
        name = "snapshot-%s.txt" % tag
        (self.dir / name).write_text(self.gm.redact(r.get("output", "")) + "\n", encoding="utf-8", newline="\n")
        self._record("snapshot", r, tag=tag, scheduled_ms=scheduled_ms, file="controller/" + name)

    def pid_of(self, process, args=None):
        r = self.ctl.run("pidin -F '%a %A'")
        pids = set()
        for line in r.get("output", "").splitlines():
            parts = line.split()
            if len(parts) < 2 or not parts[0].isdigit():
                continue
            if not any(p == process or p.endswith("/" + process) for p in parts[1:2] + parts[1:]):
                continue
            if args and args not in parts[2:]:
                continue
            pids.add(int(parts[0]))
        if len(pids) != 1:
            raise RuntimeError("expected one %s%s process in pidin, found %d" % (process, " " + args if args else "", len(pids)))
        return pids.pop()

    def fault(self, action, remaining_s):
        submit = time.monotonic_ns()
        pid = self.pid_of(action["process"], action.get("args"))
        if action["kind"] == "signal":
            # SIGKILL is 9 everywhere; other signals by name (QNX numbers STOP/CONT differently from Linux).
            r = self.ctl.run("kill -%s %d" % ("9" if action["signal"] == "KILL" else action["signal"], pid))
            self._record("fault", r, fault="kill", process=action["process"], args=action.get("args"), signal=action["signal"], pid=pid,
                         submit_ns=self.actions.rel(submit))
        elif action["kind"] == "stop_cont":
            seconds = action["stop_ms"] / 1000.0
            r = self.ctl.run("kill -STOP %d && echo LWFC_STOPPED; sleep %g; kill -CONT %d && echo LWFC_CONTINUED" % (pid, seconds, pid), timeout=30)
            lines = [(ns, line) for ns, line in self.ctl.stream.captured if line in ("LWFC_STOPPED", "LWFC_CONTINUED")]
            stopped = [ns for ns, line in lines if line == "LWFC_STOPPED" and ns >= r["sent_ns"]]
            cont = [ns for ns, line in lines if line == "LWFC_CONTINUED" and ns >= r["sent_ns"]]
            self._record("fault", r, fault="stop_cont", process=action["process"], pid=pid, stop_ms=action["stop_ms"],
                         stopped_ns=self.actions.rel(stopped[0]) if stopped else None,
                         continued_ns=self.actions.rel(cont[0]) if cont else None, submit_ns=self.actions.rel(submit))
        else:
            raise ValueError("unknown fault action %r" % action["kind"])

    def remove_remote(self):
        """Remove the deployed folder (binaries, journal) from the guest; only the folder this run created."""
        if not (self.remote and re.fullmatch(r"/tmp/lwfc-[a-z0-9][a-z0-9-]{0,47}", self.remote) and self.ctl):
            return None
        r = self.ctl.run("rm -rf %s && echo removed" % self.remote, timeout=30)
        self.actions.write("guest_cleanup", remote_dir=self.remote, exit=r.get("exit"))
        return r.get("exit")

    def abort(self):
        """After a failure: stop lwfc_super (it owns the other LWFC processes), fetch the journal if it can, remove the
        deployed folder when asked to (--clean-guest, the default for --pilot), and close the SSH sessions. Otherwise
        the folder stays on the guest for inspection."""
        try:
            if self.super_pid and self.ctl:
                self.ctl.run("kill -TERM %d" % self.super_pid, timeout=5)
                time.sleep(3)  # lwfc_super stops the set in order (2 s grace per process at most)
            if self.clean and self.ctl:
                keep = self.dir / "guest-abort"
                keep.mkdir(exist_ok=True)
                try:
                    self.guest.get(self.remote + "/" + contract.JOURNAL, keep / contract.JOURNAL)
                except Exception:
                    pass
                self.remove_remote()
        except Exception:
            pass
        for stream in (self.super, self.ctl, self.snap):
            try:
                if stream is self.super and stream:
                    stream.close(timeout=5)
                elif stream:
                    stream.close()
            except Exception:
                pass

    def finish(self):
        self.snapshot("end")
        r = self.ctl.run("kill -TERM %d" % self.super_pid)
        self._record("super_stop", r, pid=self.super_pid)
        code = self.super.close(timeout=10)
        with open(self.dir / "super.ndjson", "w", encoding="utf-8", newline="\n") as f:
            for ns, line in self.super.captured:
                f.write(json.dumps(dict(ns=self.actions.rel(ns), line=line), separators=(",", ":")) + "\n")
        # After the stop, so that every SPAWN line (respawns included) is in hand and the processes' last lines are in
        # slog2: the dump keeps only this run's processes (review of lwfc/integrated: 7 of 14 pilot dumps held earlier
        # runs' lines, which slogger2 keeps after their processes exit).
        pids = run_pids(self.super_pid, [line for _, line in self.super.captured])
        r = self.snap.run("slog2info", timeout=60)
        lines, other = slog2_for_run(self.gm.redact(r.get("output", "")), pids)
        (self.dir / "slog2info.txt").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
        self._record("slog2info", r, kept_lines=len(lines), dropped_other_processes=other, pids=sorted(pids),
                     filter="lwfc buffer sets (lwfc.<pid>) of lwfc_super and of every pid in its SPAWN lines",
                     file="controller/slog2info.txt")
        listing = self.ctl.run("ls -1 %s" % self.remote).get("output", "").split()
        fetched = {}
        guest_dir = self.dir / "guest"
        guest_dir.mkdir()
        for name in listing:
            if name in QNX_BINARIES or not re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", name):
                continue
            local = guest_dir / name
            self.guest.get(self.remote + "/" + name, local)
            if name.endswith(".journal"):
                with open(local, "rb") as src, gzip.open(str(local) + ".gz", "wb") as dst:
                    shutil.copyfileobj(src, dst)
                fetched[name] = dict(sha256=sha256(local), stored_as=name + ".gz")
                local.unlink()
            else:
                fetched[name] = dict(sha256=sha256(local), stored_as=name)
        self.actions.write("fetch", files=fetched)
        if self.clean:
            self.remove_remote()
        self.ctl.close()
        self.snap.close()
        core = {k: v for k, v in self.build.get("source_sha256_lf", {}).items() if core_source(k)}
        return dict(kind="QNX guest", label=self.label, identity=self.identity, remote_dir=self.remote, binaries=self.binaries,
                    build_receipt=(self.bundle / "build.json").relative_to(ROOT).as_posix(), build_receipt_copy="controller/qnx-build.json",
                    build_receipt_sha256=self.build_sha256, core_sources_sha256_lf=core, super_pid=self.super_pid, super_ssh_exit=code,
                    super_args=self.super_args, udp_port=self.port, guest_files=fetched, address="from the owner configuration (not recorded)")


# ---- the run -----------------------------------------------------------------------------------------------------
def make_hook(controller, shift, fault, actions, workers, steps):
    """Runner-side schedule, evaluated after every plant step on the plant's state (never blocks the loop)."""
    ops = [] if controller.ops_on_wire else list(shift_ops(shift))
    snaps = sorted(shift.get("guest_snapshots_ms", [])) if controller.mode == "qnx-guest" else []
    state = dict(op=0, snap=0, fault_fired=False)
    runner_fault = fault if fault and fault["action"]["kind"] in ("signal", "stop_cont") else None
    end_ms = (steps - 1) * STEP_MS

    def remaining_s():
        return max(0.0, (end_ms - (time.monotonic_ns() - actions.start_ns) / 1e6) / 1000.0)

    def triggered(plant, t_ms):
        when = runner_fault["when"]
        if t_ms < when["after_ms"]:
            return False
        trig = when["trigger"]
        if trig == "time":
            return True
        if trig == "any_moving":
            return any(p.v >= 0.5 for p in plant.veh)
        if trig == "door_opening":
            k = plant.cells[0]
            return k.dir > 0 and 0 < k.pos < 1
        if trig == "door_closing":
            k = plant.cells[0]
            return k.dir < 0 and 0 < k.pos < 1
        if trig == "moving":
            return plant.veh[plant.m.vehicle_index[when["veh"]]].v >= 0.3
        if trig == "gate_occupied":
            return any(plant.physical_zone(p) == plant.m.N + plant.m.gate_edge for p in plant.veh)
        raise ValueError("unknown trigger %r" % trig)

    def hook(k, t_ms, loop):
        while state["op"] < len(ops) and ops[state["op"]][0] <= t_ms:
            at, line = ops[state["op"]]
            workers["control"].submit(lambda line=line, at=at: controller.control(line, at))
            state["op"] += 1
        while state["snap"] < len(snaps) and snaps[state["snap"]] <= t_ms:
            at = snaps[state["snap"]]
            workers["snapshot"].submit(lambda at=at: controller.snapshot("t%06d" % at, at))
            state["snap"] += 1
        if runner_fault and not state["fault_fired"] and triggered(loop.plant, t_ms):
            state["fault_fired"] = True
            actions.write("fault_trigger", case=runner_fault["id"], trigger=runner_fault["when"]["trigger"], t_ms=t_ms)
            workers["control"].submit(lambda: controller.fault(runner_fault["action"], remaining_s))
    return hook, state


def run(args):
    model = site_model.load()
    fault = load_fault(args.fault) if args.fault else None
    shift_path = args.shift
    if fault and Path(shift_path).resolve() != (ROOT / fault["base_shift"]).resolve():
        raise SystemExit("run_shift: fault case %s runs on %s" % (fault["id"], fault["base_shift"]))
    shift = load_shift(shift_path, model)
    # Every host time of a run (frame receipts, plant steps, leases, fault actions) comes from time.monotonic_ns().
    # CPython before 3.13 implements it on Windows with GetTickCount64, which advances in 15.625 ms steps: the first
    # registered batch of 2026-12-01 ran that way, its host times are quantized to those ticks, and its gw-kill verdict
    # failed on a timestamp tie (results/lwfc/README.md). Guest runs therefore need a clock of 1 ms or better.
    clock = time.get_clock_info("monotonic")
    host_clock = dict(implementation=clock.implementation, resolution_s=clock.resolution, python=sys.version.split()[0])
    if not args.stand_in and clock.resolution > 0.001 and not args.allow_coarse_clock:
        raise SystemExit("run_shift: the host monotonic clock (%s) advances in %.3f ms steps; guest runs need 1 ms or better "
                         "(CPython before 3.13 on Windows uses GetTickCount64: run with 3.13 or later)"
                         % (clock.implementation, clock.resolution * 1000))
    if fault and args.stand_in and fault["host_stand_in"].startswith("not_applicable"):
        raise SystemExit("run_shift: fault case %s is not applicable to the host stand-in: %s" % (fault["id"], fault["host_stand_in"]))
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dt%H%M%Sz")
    run_id = args.run_id or "-".join(x for x in ("standin" if args.stand_in else None, "pilot" if args.pilot else None, shift["id"],
                                                 fault["id"] if fault else None, stamp) if x)
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,47}", run_id):
        raise SystemExit("run_shift: run id must be lower-case letters, digits and '-', at most 48 characters")
    if args.pilot and args.stand_in:
        raise SystemExit("run_shift: --pilot is for guest development runs; stand-in runs already go to build/lwfc-runs/")
    # Registered guest runs go to results/lwfc/<run>/; guest pilots (development runs before registration) and stand-in
    # runs go to build/ (ignored by git) and are never presented as registered evidence.
    default_out = ROOT / "build/lwfc-runs" / run_id if args.stand_in else ROOT / "build/lwfc-dev" / run_id if args.pilot else ROOT / "results/lwfc" / run_id
    out = Path(args.out) if args.out else default_out
    out.mkdir(parents=True, exist_ok=False)
    shutil.copyfile(shift_path, out / "shift.json")
    if fault:
        write_json(out / "fault.json", fault)
    duration_s = args.duration_s or shift["duration_s"]
    steps = int(round(duration_s * 1000 / STEP_MS)) + 1
    actions = Actions(out / "actions.ndjson")
    receipt = dict(schema=SCHEMA, run_id=run_id, status="started", started_utc=utc(),
                   mode="host-stand-in" if args.stand_in else "qnx-guest",
                   label=STAND_IN_LABEL if args.stand_in else GUEST_LABEL % "(release not yet read)",
                   purpose="host stand-in development run" if args.stand_in else "guest development pilot (not registered evidence)"
                   if args.pilot else "registered guest run",
                   motion="host kinematic plant (runtime/lwfc/plant.py), real time; not physics",
                   host_clock=host_clock,
                   shift=dict(path=Path(shift_path).resolve().relative_to(ROOT).as_posix(), id=shift["id"], sha256=sha256(shift_path),
                              duration_s=duration_s, registered_duration_s=shift["duration_s"]),
                   fault=dict(id=fault["id"], faults_sha256=fault["faults_sha256"]) if fault else None,
                   clocks=dict(host="host monotonic clock: plant step k at k*20 ms after the shift start; frame and action times in ns after the same start",
                               guest="controller clock (guest CLOCK_MONOTONIC on QNX; host steady clock in the stand-in): STATUS guest_ms, journal ms and lwfc_super output, recorded as received and never subtracted from host times",
                               simulated="none: the plant runs in real time"),
                   sources_sha256_lf={p: site_model.lf_sha256(ROOT / p) for p in
                                      ("runtime/lwfc/plant.py", "runtime/lwfc/model.py", "runtime/lwfc/run_shift.py", "runtime/lwfc/guest.py",
                                       "runtime/lwfc/check_lwfc.py", "runtime/lwfc/contract.py", "include/lwfc/site_model.inc")},
                   site_sha256=model.site_sha256)
    write_json(out / "run.json", receipt)
    port = args.port or (free_udp_port() if args.stand_in else DEFAULT_PORT)
    controller = None
    try:
        if args.stand_in:
            controller = StandIn(out, run_id, port, actions)
        else:
            controller = GuestController(args.owner_config, args.bundle, out, run_id, port, args.super_args, actions, bind=not args.bind_any,
                                         clean=args.clean_guest or args.pilot)
        controller.prepare(duration_s)
        if not args.stand_in:
            receipt["label"] = GUEST_LABEL % controller.identity["release"]
        plant = Plant(model, run_id, shift, plant_injections(shift, fault), ops_on_wire=controller.ops_on_wire)
        loop = Loop(plant, controller.address, out)
        if not loop.pair(timeout_s=20):
            raise RuntimeError("the controller did not answer HELLO with READY within 20 s")
        workers = dict(control=Worker("control"), snapshot=Worker("snapshot"))
        hook, hook_state = make_hook(controller, shift, fault, actions, workers, steps)
        print("LWFC run %s (%s): %d steps of %d ms" % (run_id, controller.label, steps, STEP_MS), flush=True)

        def starting_hook(k, t_ms, lp):
            if actions.start_ns is None:
                actions.start_ns = lp.start_ns
            hook(k, t_ms, lp)
        load = HostLoad(out / "host-load.ndjson")
        load.start()
        try:
            summary = loop.run(steps, starting_hook)
        finally:
            receipt["host_load"] = load.finish()
        for w in workers.values():
            w.finish(timeout=120)
        receipt["plant"] = summary
        receipt["controller"] = controller.finish()
        receipt["status"] = "completed"
        if fault and fault["action"]["kind"] in ("signal", "stop_cont") and not hook_state["fault_fired"]:
            receipt["status"] = "completed_without_fault"
    except BaseException as exc:
        receipt["status"] = "failed"
        if args.stand_in:
            receipt["error"] = type(exc).__name__ + ": " + str(exc)
        else:
            from runtime.lwfc.guest import safe_error
            receipt["error"] = safe_error(exc)
        if controller is not None:
            controller.abort()
        raise
    finally:
        receipt["finished_utc"] = utc()
        actions.close()
        receipt["files_sha256"] = {p.relative_to(out).as_posix(): sha256(p) for p in sorted(out.rglob("*"))
                                   if p.is_file() and p.name not in ("run.json", "check.json")}
        write_json(out / "run.json", receipt)
    if not args.no_check:
        from runtime.lwfc import check_lwfc
        result = check_lwfc.check(out)
        print(check_lwfc.summary_text(result))
        return 0 if result["verdict"] == "PASS" else 1
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--owner-config", type=Path, help="operator-local JSON naming the QNX guest (orchestrator only)")
    target.add_argument("--stand-in", action="store_true", help="run against the host stand-in on loopback (not QNX)")
    parser.add_argument("--shift", type=Path, default=ROOT / "results/lwfc/shift-a.json")
    parser.add_argument("--fault", help="fault case id from results/lwfc/faults.json (use --shift results/lwfc/shift-f.json)")
    parser.add_argument("--run-id")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--port", type=int, help="UDP port of lwfc_gw (guest, default %d) or of the stand-in (default: free port)" % DEFAULT_PORT)
    parser.add_argument("--bundle", type=Path, default=QNX_BUNDLE)
    parser.add_argument("--super-args", default=DEFAULT_SUPER_ARGS,
                        help="lwfc_super arguments; {run} {dir} {port} {bind} are substituted; no literal address")
    parser.add_argument("--bind-any", action="store_true",
                        help="let lwfc_gw listen on every interface (default: only the guest address from the owner configuration)")
    parser.add_argument("--pilot", action="store_true",
                        help="guest development run before registration: output to build/lwfc-dev/<run>/, labelled as a pilot; "
                             "implies --clean-guest")
    parser.add_argument("--clean-guest", action="store_true", help="remove /tmp/lwfc-<run>/ from the guest after its files are fetched")
    parser.add_argument("--duration-s", type=float, help="run shorter than registered (development only; recorded in run.json)")
    parser.add_argument("--no-check", action="store_true")
    parser.add_argument("--allow-coarse-clock", action="store_true",
                        help="run on the guest even if the host monotonic clock is coarser than 1 ms (development only; "
                             "the clock is recorded in run.json host_clock)")
    args = parser.parse_args()
    try:
        sys.exit(run(args))
    except SystemExit:
        raise
    except Exception as exc:
        if args.stand_in:
            raise
        from runtime.lwfc.guest import safe_error
        sys.exit("run_shift: " + safe_error(exc))


if __name__ == "__main__":
    main()
