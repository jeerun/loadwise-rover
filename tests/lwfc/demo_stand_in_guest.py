"""HOST STAND-IN guest for tests/test_lwfc_demo_terminal.py. NOT QNX: nothing here runs on QNX or measures anything.

It imitates, as one host process per SSH session, the few guest commands that runtime/lwfc/demo_terminal.py sends:
the one-shot commands of guest.Guest (identity, mkdir, chmod), a persistent /bin/sh that answers guest.Shell's
end-marker protocol, and lwfc_super's stdout stream with its START, LOCKDOWN, SPAWN, READY, ROSTER, DEATH, STOP, EXIT and
END lines. Its output only has the shape of the guest's: it says 'QNX 8.0.0' because the recorder requires that
identity, its pids and guest milliseconds are made up, and its pidin, /dev/lwfc and slog2info texts are short
imitations. To exercise redaction, the stand-in prints address-like and e-mail-like strings that a real guest does
not print (both are assembled at run time, so this file holds no literal address).

    python -I tests/lwfc/demo_stand_in_guest.py <state folder> <command>

The state folder holds the stand-in's file system (fs/), its process table (procs/<pid>.json), pending signals
(signals/<pid>-<signal>.sig), the supervisors that still run (alive-<pid>), its slog2 store (slog2.txt), a log of the
commands of each session (log-<pid>.jsonl) and options (options.json): respawn_delay_s, max_life_s, start_fails (the
supervisor prints an ERROR and exits before it spawns anything), leave_on_stop (a role the supervisor leaves running
when it stops; a kill of a process whose supervisor has gone takes effect at once), fail_commands (shell commands
that answer 'not found' with status 127), fail_after_stop (the same, once a supervisor has stopped: the file
'stopped'), pidin_message ({line, when}: when is 'always' or 'after_stop'; the step-4 pidin then fails inside its
pipeline, printing only that line, and grep ends with 1), client_failure ({commands, lines}: for those SSH commands
the stand-in plays the SSH client failing, with the given lines on stderr and exit 255), hide_in_pidin (roles that
pidin does not list), bare_spawn (a role whose SPAWN line lacks its detail field, so run_shift.run_pids does not count
it) and one_shot_stderr (a line on stderr of every one-shot command). Under 'on -T <type>' lwfc_super's START pid
differs from the shell's LWFC_SUPER_PID, as when 'on' runs it as a child. Python standard library only.
"""
import json
import os
from pathlib import Path
import re
import shutil
import sys
import time

STATE = Path(sys.argv[1])
COMMAND = sys.argv[2]
FS, PROCS, SIGNALS = STATE / "fs", STATE / "procs", STATE / "signals"
OPTIONS = json.loads((STATE / "options.json").read_text(encoding="utf-8")) if (STATE / "options.json").is_file() else {}
MARKER_LINE = re.compile(r"\{ (.*) ; \} 2>&1; echo (__LWFC_DONE_[0-9]+) \$\?")
VEHICLES = (("CV1", "carrier", "pack"), ("CV2", "carrier", "ship"), ("FL1", "forklift", "east_n"),
            ("FL2", "forklift", "outbound"), ("SC1", "scout", "scout_bay"))
ROLES = (("lwfc_traffic", "lwfc_traffic", 22, "TRAFFIC"), ("lwfc_cell.door_f", "lwfc_cell", 20, "CELL"),
         ("lwfc_cell.lift_w", "lwfc_cell", 20, "CELL"), ("lwfc_cell.conveyor_b", "lwfc_cell", 18, "CELL"),
         ("lwfc_gw", "lwfc_gw", 15, "GW"), ("lwfc_statusd", "lwfc_statusd", 10, "STATUSD"))


def say(line=""):
    sys.stdout.write(line + "\n")
    sys.stdout.flush()


def log(kind, command):
    with open(STATE / ("log-%d.jsonl" % os.getpid()), "a", encoding="utf-8") as f:
        f.write(json.dumps(dict(kind=kind, command=command)) + "\n")


def retry(action, default=None):
    """Windows refuses to delete or replace a file another process holds open for a moment: try again."""
    for _ in range(100):
        try:
            return action()
        except FileNotFoundError:
            return default
        except PermissionError:
            time.sleep(0.005)
    return default


def guest_path(path):
    return FS / path.lstrip("/")


def write_new(path, data):
    tmp = path.with_name(path.name + ".tmp%d" % os.getpid())
    tmp.write_text(json.dumps(data), encoding="utf-8")
    os.replace(tmp, path)


def procs():
    table = {}
    for p in PROCS.glob("*.json"):
        entry = retry(lambda p=p: json.loads(p.read_text(encoding="utf-8")))
        if entry:
            table[int(p.stem)] = entry
    return table


def signal(pid, sig):
    write_new(SIGNALS / ("%d-%s.sig" % (pid, sig)), dict(pid=pid, signal=sig, by=os.getpid()))


# ---- one-shot commands (guest.Guest.run) ------------------------------------------------------------------------
def one_shot(command):
    if command == "uname -s && uname -r && uname -m":
        return ["QNX", "8.0.0", "x86pc"], 0
    m = re.fullmatch(r"umask 077 && mkdir (/tmp/[a-z0-9-]+)", command)
    if m:
        target = guest_path(m.group(1))
        if target.exists():
            return ["mkdir: %s: File exists" % m.group(1)], 1
        target.mkdir(parents=True)
        return [], 0
    if re.fullmatch(r"chmod 700( /tmp/[a-z0-9-]+/lwfc_[a-z]+)+", command):
        return [], 0
    return ["sh: %s: not found (stand-in)" % command.split()[0]], 127


# ---- the persistent shell (guest.Shell) -------------------------------------------------------------------------
def statusd_alive():
    return any(e["role"] == "lwfc_statusd" for e in procs().values())


def fleet():
    estop = (STATE / "estop").exists()
    rows = ["# id class node edge progress synced stale motion end reason route_version task order step load zones"]
    for vid, cls, node in VEHICLES:
        rows.append("%s %s %s - 0 1 0ms %s - %s 0 NONE - - - %s" % (vid, cls, node, "STOP" if estop else "HOLD",
                                                                   "ESTOP" if estop else "NO_OBS", node))
    return rows


def pidin_rows(typed=False):
    rows = []
    for pid, e in sorted(procs().items()):
        if not e["name"].startswith("lwfc_") or e["role"] in OPTIONS.get("hide_in_pidin", []):
            continue
        if typed:
            rows.append("%d %s %s" % (pid, e.get("type") or "-", e.get("path", e["name"])))
            continue
        rows.append("%8d %3d %-18s %3dr %-14s 1" % (pid, 1, e["name"], e["prio"], "RECEIVE"))
        if e["name"] == "lwfc_cell":
            rows.append("%8d %3d %-18s %3dr %-14s (0x%x)" % (pid, 2, e["name"], e["prio"], "CONDVAR", pid * 16))
    return rows


def interpret(command):
    if command in OPTIONS.get("fail_commands", []) or (command in OPTIONS.get("fail_after_stop", [])
                                                       and (STATE / "stopped").exists()):
        return ["sh: %s: not found (stand-in)" % command.split()[-1]], 127
    if command == "uname -sr":
        return ["QNX 8.0.0"], 0
    message = OPTIONS.get("pidin_message")
    if (command == "pidin -F '%a %b %N %p %J %B' | grep lwfc_" and message
            and (message["when"] == "always" or (STATE / "stopped").exists())):
        # pidin fails inside the pipeline: its message reaches the output through 2>&1, and grep, which reads nothing,
        # ends with 1, the status of 'no line selected'.
        return [message["line"]], 1
    if command == "pidin -F '%a %b %N %p %J %B' | grep lwfc_":
        rows = pidin_rows()
        return rows, 0 if rows else 1
    if command == "pidin -f a_n | grep lwfc_":
        rows = pidin_rows(typed=True)
        return rows, 0 if rows else 1
    if command == "ls -l /dev/lwfc":
        if not statusd_alive():
            return ["ls: No such file or directory (/dev/lwfc)"], 1
        return ["-r--r--r--  1 root      root              0 Dec 03 10:15 cells",
                "--w-------  1 root      root              0 Dec 03 10:15 control",
                "-r--r--r--  1 root      root              0 Dec 03 10:15 fleet",
                "-r--r--r--  1 root      root              0 Dec 03 10:15 orders"], 0
    if command == "cat /dev/lwfc/fleet":
        return (fleet(), 0) if statusd_alive() else (["cat: /dev/lwfc/fleet: No such file or directory"], 1)
    m = re.fullmatch(r"echo (ESTOP|RESUME) > /dev/lwfc/control", command)
    if m:
        if not statusd_alive():
            return ["sh: cannot create /dev/lwfc/control: No such file or directory"], 1
        if m.group(1) == "ESTOP":
            (STATE / "estop").write_text("1", encoding="utf-8")
        else:
            retry(lambda: (STATE / "estop").unlink())
        return [], 0
    m = re.fullmatch(r"on -T ([a-z0-9_]+) cat /dev/lwfc/fleet", command)
    if m:
        if m.group(1) == "lwfc_probe_t":
            return ["cat: /dev/lwfc/fleet: Permission denied"], 1
        return fleet(), 0
    if re.fullmatch(r"on -u [0-9]+:[0-9]+ cat /dev/lwfc/fleet", command):
        return ["cat: /dev/lwfc/fleet: Permission denied"], 1
    m = re.fullmatch(r"kill(?: -(9|TERM))? ([0-9]+)", command)
    if m:
        pid = int(m.group(2))
        table = procs()
        if pid not in table:
            return ["kill: (%d): No such process" % pid], 1
        owner = table[pid].get("owner")
        if m.group(1) == "9" and owner != pid and not (STATE / ("alive-%s" % owner)).exists():
            retry(lambda: (PROCS / ("%d.json" % pid)).unlink())  # no supervisor to report it: gone at once
            return [], 0
        signal(pid, "KILL" if m.group(1) == "9" else "TERM")
        return [], 0
    if command == "slog2info":
        text = (STATE / "slog2.txt").read_text(encoding="utf-8") if (STATE / "slog2.txt").is_file() else ""
        return text.splitlines(), 0
    m = re.fullmatch(r"ls -1 (/tmp/[a-z0-9-]+)", command)
    if m:
        folder = guest_path(m.group(1))
        if not folder.is_dir():
            return ["ls: No such file or directory (%s)" % m.group(1)], 1
        return sorted(p.name for p in folder.iterdir()), 0
    m = re.fullmatch(r"rm -rf (/tmp/[a-z0-9-]+) && echo removed", command)
    if m:
        shutil.rmtree(guest_path(m.group(1)), ignore_errors=True)
        return ["removed"], 0
    return ["sh: %s: not found (stand-in)" % command.split()[0]], 127


def shell():
    while True:
        line = sys.stdin.readline()
        if not line or line.strip() == "exit":
            return 0
        m = MARKER_LINE.fullmatch(line.rstrip("\r\n"))
        if not m:
            log("shell-raw", line.rstrip("\r\n"))
            say("sh: syntax error (stand-in)")
            continue
        log("shell", m.group(1))
        lines, status = interpret(m.group(1))
        for text in lines:
            say(text)
        say("%s %d" % (m.group(2), status))


# ---- lwfc_super's stream ----------------------------------------------------------------------------------------
class Super:
    def __init__(self, folder, args, security_type):
        self.folder, self.args, self.type = folder, args, security_type
        # LWFC_SUPER_PID is the shell's $$, this process. Under 'on -T' the stand-in plays 'on' as a parent that runs
        # lwfc_super with a pid of its own, so START names another (made-up) pid; on QNX the two may also be equal.
        self.marker_pid = os.getpid()
        self.pid = 600000 + self.marker_pid % 99991 if security_type else self.marker_pid
        self.t0 = time.monotonic()
        self.next_pid = 900000 + (self.pid % 9000) * 100
        self.children = {}  # role -> pid
        self.started = {}
        self.attempts = {}
        self.respawn_at = {}

    def ms(self):
        return 4000000 + int((time.monotonic() - self.t0) * 1000)  # a made-up guest clock, not CLOCK_MONOTONIC

    def line(self, proc, event, name, pid, detail):
        say("LWFC1 %s %d %s %s %d %s" % (proc, self.ms(), event, name, pid, detail))

    def slog2(self, pid, buffer, text):
        with open(STATE / "slog2.txt", "a", encoding="utf-8") as f:
            f.write("Dec 03 10:15:%06.3f   lwfc.%d   %s*   0  %s\n" % (time.monotonic() % 60, pid, buffer, text))

    def register(self, pid, role, name, prio):
        write_new(PROCS / ("%d.json" % pid), dict(role=role, name=name, prio=prio, owner=self.pid, type=self.type,
                                                  path=self.folder.lstrip("/") + "/" + name))

    def spawn(self, role, name, prio, proc):
        self.next_pid += 1
        pid = self.next_pid
        self.attempts[role] = self.attempts.get(role, 0) + 1
        self.register(pid, role, name, prio)
        self.children[role], self.started[role] = pid, time.monotonic()
        if role == OPTIONS.get("bare_spawn"):  # a SPAWN line without its detail: outside run_shift's pid filter
            say("LWFC1 SUPER %d SPAWN %s %d" % (self.ms(), role, pid))
        else:
            self.line("SUPER", "SPAWN", role, pid, "binary=%s,policy=RR,priority=%d,attempt=%d,pgroup=own"
                      % (name, prio, self.attempts[role]))
        self.slog2(self.pid, "super", "spawned %s as pid %d at SCHED_RR %d (attempt %d)" % (role, pid, prio, self.attempts[role]))
        if proc == "GW":
            # A real lwfc_gw prints bind=one_interface; the stand-in prints the address to exercise redaction.
            self.line(proc, "READY", role, pid, "sched=RR15,udp_port=47210,listen=%s,run=%s,stand_in=1"
                      % (self.args.get("--bind", "any"), self.args["--run-id"]))
            self.slog2(pid, "gw", "lwfc_gw %d ready (stand-in); report problems to %s" % (pid, "ops" + "@" + "example.invalid"))
        else:
            self.line(proc, "READY", role, pid, "sched=RR%d,stand_in=1" % prio)

    def stop(self, why):
        for role, name, prio, proc in reversed(ROLES):
            pid = self.children.get(role)
            if not pid or role == OPTIONS.get("leave_on_stop"):
                continue
            self.line("SUPER", "STOP", role, pid, "signal=TERM")
            retry(lambda pid=pid: (PROCS / ("%d.json" % pid)).unlink())
            self.line("SUPER", "EXIT", role, pid, "status=exit:0,uptime_ms=%d" % int((time.monotonic() - self.started[role]) * 1000))
        self.line("SUPER", "END", "lwfc_super", self.pid, "uptime_ms=%d,stand_in=1,why=%s" % (int((time.monotonic() - self.t0) * 1000), why))
        self.slog2(self.pid, "super", "lwfc_super %d stopped the set" % self.pid)
        retry(lambda: (PROCS / ("%d.json" % self.pid)).unlink())
        (STATE / "stopped").write_text(why, encoding="utf-8")

    def run(self):
        say("LWFC_SUPER_PID %d" % self.marker_pid)
        if OPTIONS.get("start_fails") or not all((guest_path(self.folder) / n).is_file() for n in
                                                 ("lwfc_super", "lwfc_traffic", "lwfc_cell", "lwfc_gw", "lwfc_statusd")):
            self.line("SUPER", "ERROR", "lwfc_super", self.pid, "run_dir_not_writable,stand_in=1")
            return 3
        (STATE / ("alive-%d" % self.pid)).write_text("1", encoding="utf-8")
        try:
            return self.supervise()
        finally:
            retry(lambda: (STATE / ("alive-%d" % self.pid)).unlink())

    def supervise(self):
        run = self.args["--run-id"]
        self.register(self.pid, "lwfc_super", "lwfc_super", 30)
        self.line("SUPER", "START", "lwfc_super", self.pid, "run=%s,sched=RR30,priority_set=1,death_notify=1,user=root,"
                  "port=%s,stand_in=1" % (run, self.args.get("--port")))
        self.slog2(self.pid, "super", "lwfc_super %d supervises run %s (stand-in)" % (self.pid, run))
        self.line("SUPER", "LOCKDOWN", "lwfc_super", self.pid, "denied_root_abilities=23,result=0,stand_in=1")
        for role, name, prio, proc in ROLES:
            self.spawn(role, name, prio, proc)
        traffic = self.children["lwfc_traffic"]
        self.line("SUPER", "ROSTER", "lwfc_traffic", traffic, "generation=6,incarnation=1,lost_cells=0")
        guest_path(self.folder + "/traffic.journal").write_text(
            "".join("LWJ1 stand-in journal line %d of run %s\n" % (k, run) for k in range(1, 4)), encoding="utf-8")
        life = min(float(self.args.get("--duration-s", 60)), float(OPTIONS.get("max_life_s", 60)))
        while True:
            time.sleep(0.01)
            if time.monotonic() - self.t0 > life:
                self.stop("duration")
                return 0
            for f in sorted(SIGNALS.glob("*.sig")):
                pid, sig = f.stem.split("-")
                pid = int(pid)
                if pid == self.pid:
                    retry(f.unlink)
                    if sig == "TERM":
                        self.stop("TERM")
                        return 0
                    say("stand-in: SIGKILL of lwfc_super")
                    return 137
                role = next((r for r, p in self.children.items() if p == pid), None)
                if role is None:
                    continue  # another session's process: not ours to handle
                retry(f.unlink)
                retry(lambda pid=pid: (PROCS / ("%d.json" % pid)).unlink())
                self.children[role] = None
                self.line("SUPER", "DEATH", role, pid, "status=signal:9,uptime_ms=%d,deaths_60s=1,consecutive=1,"
                          "action=respawn,backoff_ms=500" % int((time.monotonic() - self.started[role]) * 1000))
                self.slog2(self.pid, "super", "%s (pid %d) ended with signal:9" % (role, pid))
                self.respawn_at[role] = time.monotonic() + float(OPTIONS.get("respawn_delay_s", 0.05))
            for role, due in list(self.respawn_at.items()):
                if time.monotonic() >= due:
                    del self.respawn_at[role]
                    _, name, prio, proc = next(r for r in ROLES if r[0] == role)
                    self.spawn(role, name, prio, proc)


def main():
    for d in (FS, PROCS, SIGNALS):
        d.mkdir(parents=True, exist_ok=True)
    failure = OPTIONS.get("client_failure")
    if failure and COMMAND in failure["commands"]:
        # The SSH client's own failure, as OpenSSH reports a changed host key under StrictHostKeyChecking=yes: its
        # message on stderr (lines the test assembles at run time), then exit 255. Nothing reaches the 'guest'.
        log("client_failure", COMMAND)
        for line in failure["lines"]:
            sys.stderr.write(line + "\n")
        sys.stderr.flush()
        return 255
    if COMMAND == "exec /bin/sh":
        log("open", COMMAND)
        return shell()
    m = re.fullmatch(r"cd (/tmp/[a-z0-9-]+) && echo LWFC_SUPER_PID \$\$ && exec (?:on -T ([a-z0-9_]+) )?\./lwfc_super (.*)", COMMAND)
    if m:
        log("stream", COMMAND)
        tokens = m.group(3).split()
        args = {tokens[k]: tokens[k + 1] for k in range(0, len(tokens) - 1, 2)}
        return Super(m.group(1), args, m.group(2)).run()
    log("ssh", COMMAND)
    lines, status = one_shot(COMMAND)
    if OPTIONS.get("one_shot_stderr"):  # a line on stderr of every one-shot command (guest.Guest.run captures it)
        sys.stderr.write(OPTIONS["one_shot_stderr"] + "\n")
        sys.stderr.flush()
    for text in lines:
        say(text)
    return status


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(141)
