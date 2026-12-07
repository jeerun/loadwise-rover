"""Check the guest demonstration records of 2026-12-07 against their own files (demonstrations, not registered).

    python -m scripts.check_qnx_demonstrations              # the four folders
    python -m scripts.check_qnx_demonstrations --negative   # also: tampered in-memory copies must each be rejected

The folders, all from the policy development guest loadwise-lwfc-dev:
  results/rt-latency/dev-guest-20261207   bench/rt_latency with the host idle and busy
  results/lwfc-nonroot                    the first guest run with -U, which failed its check and is kept
  results/lwfc-typed-spawn                six pilots of the branch build: the gateway's LATENCY line, and lwfc_super's
                                          typed spawn under the per-role policy
  results/lwfc-next                       ten pilots of the next build (runtime/lwfc/next): the services off root, one
                                          type per process, and probes of the policy's channel rules

It checks, from the files alone (no guest, no SDP):
  * every SHA256SUMS, and that no file is unlisted;
  * that no file holds an address, a link-layer address, a workstation path, an e-mail address or key material
    (0.0.0.0, the default bind address in the source copies, is the one address allowed);
  * rt-latency: the conditions of both matrices, the tables of the README against the records, the host records and
    the VirtualBox log lines the README quotes;
  * non-root: the run carries the registered ELFs, every service dropped root, and check_nonroot.py rejects the run for
    the refused servers and the failed check alone;
  * typed spawn: every run passed its own check with the same ELFs; the copied sources are those of the build receipt
    and the other sources those of the registered build; under the policy each process is of its role type, spawned by
    its derive name, with one policy id before and after that is the pushed policy's; the README's run and latency
    tables and the socket probes;
  * next build: every run passed its own check with one build whose sources are the registered ones under the overlay
    of runtime/lwfc/next/overlay; the runs with -U pass check_nonroot.py's rules and the others do not; the outside
    listing shows lwfc_super as root and its six children as user 100; under the policy each process is of its role
    type; the channel probes agree, pair by pair, with the channel rules of runtime/lwfc/next/policy/lwfc-roles.secpol,
    and the probed pids are those of the run; the README's tables.
Standard library only.
"""
import argparse
import gzip
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
LATENCY = "results/rt-latency/dev-guest-20261207"
NONROOT = "results/lwfc-nonroot"
TYPED = "results/lwfc-typed-spawn"
NEXT = "results/lwfc-next"
FOLDERS = (LATENCY, NONROOT, TYPED, NEXT)
NONROOT_RUN = "nonroot-smoke-20261207t161754z"
REGISTERED_RUN = "results/lwfc/shift-a-20261201t124203z"
LABEL = "Demonstration, not registered."
POLICY_ID = "0x6640a49b"
CHANGED_SOURCES = ("include/lwfc/qnx/period.hpp", "runtime/lwfc/build_lwfc.py", "runtime/lwfc/lwfc_gw.cpp",
                   "runtime/lwfc/lwfc_super.cpp")
ROLES = ("lwfc_traffic", "lwfc_cell.door_f", "lwfc_cell.lift_w", "lwfc_cell.conveyor_b", "lwfc_gw", "lwfc_statusd")
TYPED_RUNS = {  # run: (under the policy, orders, journal incarnations, processes in their role type in the snapshot)
    "latency-smoke-20261207t161956z": (False, 1, 1, None),
    "latency-shift-a-20261207t162047z": (False, 12, 1, None),
    "roles-smoke-20261207t163740z": (True, 1, 1, 4),
    "roles-smoke-20261207t163916z": (True, 1, 1, 7),
    "roles-shift-a-20261207t164005z": (True, 12, 1, 7),
    "roles-shift-f-traffic-kill-20261207t165012z": (True, 4, 2, 7),
}
OVERLAY = "runtime/lwfc/next/overlay"
ROLES_POLICY = "runtime/lwfc/next/policy/lwfc-roles.secpol"
BRANCH_RUN = TYPED + "/runs/roles-shift-a-20261207t164005z"
NEXT_RUNS = {  # run: (user of the services, under the policy, orders, journal incarnations)
    "next-smoke-20261207t213308z": ("root", False, 1, 1),
    "next-nonroot-smoke-20261207t213342z": ("100", False, 1, 1),
    "next-nonroot-shift-a-20261207t213426z": ("100", False, 12, 1),
    "next-nonroot-traffic-kill-20261207t214433z": ("100", False, 4, 2),
    "next-roles-smoke-20261207t214808z": ("root", True, 1, 1),
    "next-roles-traffic-kill-20261207t214843z": ("root", True, 4, 2),
    "next-roles-probe-20261207t215647z": ("root", True, 1, 1),
    "next-roles-probe-20261207t215801z": ("root", True, 1, 1),
    "next-roles-shift-a-20261207t215930z": ("root", True, 12, 1),
    "next-nonroot-users-20261207t221058z": ("100", False, 1, 1),
}
PROBE_RUN, STOPPED_RUN, USERS_RUN = "next-roles-probe-20261207t215801z", "next-roles-probe-20261207t215647z", "next-nonroot-users-20261207t221058z"
PROBE_NAMES = ("lwfc_traffic", "lwfc_cell_door_f", "lwfc_cell_lift_w", "lwfc_cell_conveyor_b")
PROBE_TYPES = ("lwfc_gw_t", "lwfc_statusd_t", "lwfc_cell_door_f_t", "lwfc_cell_lift_w_t", "lwfc_cell_conveyor_b_t", "lwfc_traffic_t",
               "lwfc_super_t")
SHIFTS = {"shift-smoke": "smoke, 30 s", "shift-a": "shift-a, 600 s", "shift-f": "shift-f with traffic-kill, 180 s"}
PRIVATE = {
    "an address": re.compile(rb"\b(?:\d{1,3}\.){3}\d{1,3}\b"),
    "a link-layer address": re.compile(rb"\b(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}\b"),
    "a workstation path": re.compile(rb"[A-Za-z]:[\\/]+Users[\\/]+\w|/home/\w|/Users/\w"),
    "an e-mail address": re.compile(rb"[\w.+-]+@[\w-]+\.[a-z]{2,}"),
    "key material": re.compile(rb"BEGIN [A-Z ]*PRIVATE KEY|ssh-(?:rsa|ed25519) AAAA|SHA256:[A-Za-z0-9+/]{20,}"),
}


_SHA, _PRIVATE_HITS = {}, {}


def sha(data):
    digest = _SHA.get(data)  # the same bytes object again (an untouched file of a tampered copy) is not hashed twice
    if digest is None:
        digest = _SHA[data] = hashlib.sha256(data).hexdigest()
    return digest


def private_hits(path, data):
    key = (path.endswith(".gz"), data)
    found = _PRIVATE_HITS.get(key)
    if found is None:
        text = gzip.decompress(data) if key[0] else data
        found = _PRIVATE_HITS[key] = tuple(what for what, pattern in PRIVATE.items()
                                           if {hit for hit in pattern.findall(text) if hit != b"0.0.0.0"})
    return found


def thousands(value):
    return format(int(value), ",")


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def read_tree():
    """{repository path: bytes} of the four folders."""
    files = {}
    for folder in FOLDERS:
        for path in sorted((ROOT / folder).rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts:
                files[path.relative_to(ROOT).as_posix()] = path.read_bytes()
    return files


class Records:
    def __init__(self, files):
        self.files = files
        self.problems = []

    def need(self, ok, message):
        if not ok:
            self.problems.append(message)
        return bool(ok)

    def raw(self, path):
        if path not in self.files:
            self.problems.append("missing " + path)
            return b""
        return self.files[path]

    def text(self, path):
        data = self.raw(path)
        if path.endswith(".gz") and data:
            data = gzip.decompress(data)
        return data.decode("utf-8", "replace")

    def json(self, path):
        try:
            return json.loads(self.text(path))
        except ValueError:
            self.problems.append(path + " is not JSON")
            return {}

    def ndjson(self, path):
        rows = []
        for line in self.text(path).splitlines():
            if line.strip():
                try:
                    rows.append(json.loads(line))
                except ValueError:
                    self.problems.append(path + " holds a line that is not JSON")
        return rows

    # ---- every folder ------------------------------------------------------------------------------------------------
    def sums(self):
        for folder in FOLDERS:
            listed = {}
            for line in self.text(folder + "/SHA256SUMS").splitlines():
                digest, _, name = line.partition("  ")
                listed[name] = digest
            present = {p[len(folder) + 1:] for p in self.files if p.startswith(folder + "/") and not p.endswith("/SHA256SUMS")}
            self.need(set(listed) == present, "%s/SHA256SUMS does not list exactly the files of the folder: %s"
                      % (folder, sorted(set(listed) ^ present)[:4]))
            for name, digest in listed.items():
                if name in present:
                    self.need(sha(self.files[folder + "/" + name]) == digest, "%s/%s differs from SHA256SUMS" % (folder, name))

    def privacy(self):
        for path, data in self.files.items():
            for what in private_hits(path, data):
                self.problems.append("%s holds %s" % (path, what))

    def labels(self):
        for readme in (LATENCY + "/README.md", NONROOT + "/README.md", TYPED + "/README.md", NEXT + "/README.md"):
            self.need(LABEL in self.text(readme), readme + " does not carry the label '%s'" % LABEL)

    # ---- rt-latency --------------------------------------------------------------------------------------------------
    def latency(self):
        report = load_module("rt_latency_report", "bench/rt_latency/report.py")
        readme = self.text(LATENCY + "/README.md")
        named = []
        stems = sorted((p[len(LATENCY) + 1:-len(".ndjson")] for p in self.files
                        if p.startswith(LATENCY + "/") and p.endswith(".ndjson") and "/" not in p[len(LATENCY) + 1:]), key=report.order)
        self.need(stems[:2] == ["idle", "busy"], "rt-latency: idle.ndjson and busy.ndjson are both needed")
        for stem in stems:
            rows = self.ndjson("%s/%s.ndjson" % (LATENCY, stem))
            for problem in report.problems(stem + ".ndjson", rows, stem in ("idle", "busy")):
                self.problems.append("rt-latency: " + problem)
            named.append((stem, rows))
        self.need(report.table_of(named) in readme, "rt-latency: the README's result table differs from the records")
        first = self.ndjson(LATENCY + "/first-attempt/idle-partial.ndjson")
        self.need(report.table_of([("idle-partial", first)]) in readme, "rt-latency: the README's first-attempt table differs from the records")
        for stem, rows in named[:2]:
            for r in rows:
                timer = r.get("timer", {})
                if r.get("load_threads"):
                    self.need(timer.get("load_expired") == r["load_threads"] and timer["wake_latency"]["max_us"] >= 5e6,
                              "rt-latency: %s no longer shows the timer thread waiting out its load threads" % r.get("label"))
                else:
                    self.need(timer.get("load_expired") == 0 and 2e4 <= timer["wake_latency"]["p99_us"] <= 6e4,
                              "rt-latency: %s: the wake latency p99 without load left the 20-60 ms the README describes" % r.get("label"))
                self.need(r["ipc"]["msgsend_round_trip"]["p50_us"] < 2.0, "rt-latency: %s: MsgSend median of 2 us or more" % r.get("label"))
        for state, burners in (("idle", 0), ("busy", None)):
            host = self.json("%s/%s-host.json" % (LATENCY, state))
            want = host.get("host_logical_processors") if burners is None else burners
            self.need(host.get("host_state") == state and host.get("matrix_finished") is True
                      and host.get("host_cpu_burner_processes") == want, "rt-latency: %s-host.json does not describe a finished %s matrix" % (state, state))
            load = host.get("host_load", {})
            self.need("%s %% / %s %% / %s %%" % tuple("%g" % load.get(k, -1) if state == "busy" else "%.2f" % load.get(k, -1)
                                                    for k in ("p50", "mean", "max")) in readme,
                      "rt-latency: the README's host load of the %s state differs from %s-host.json" % (state, state))
        log = self.text(LATENCY + "/vbox-log.txt")
        self.need(log.count("HM: HMR3Init: Attempting fall back to NEM: VT-x is not available") == 2,
                  "rt-latency: vbox-log.txt does not show the fall back to NEM for both boots")
        boots = log.split("## ")[1:]
        lags = [[int(m.replace(" ", "")) for m in re.findall(r"catch-up attempt at a ([0-9 ]+) ns lag", boot)] for boot in boots]
        self.need(len(lags) == 2 and [round(sum(x) / 1e9) for x in lags] == [973, 287] and len(lags[1]) == 4,
                  "rt-latency: the lost virtual time in vbox-log.txt is not the 973 s and 287 s (four lines) of the README")

    # ---- non-root ----------------------------------------------------------------------------------------------------
    def nonroot(self):
        run = "%s/%s" % (NONROOT, NONROOT_RUN)
        record, check = self.json(run + "/run.json"), self.json(run + "/check.json")
        registered = json.loads((ROOT / "results/lwfc/plan.json").read_text(encoding="utf-8"))["registered_build"]["elf_sha256"]
        elfs = {k: v.get("local_sha256") for k, v in record.get("controller", {}).get("binaries", {}).items()}
        self.need(elfs == registered, "non-root: the run did not carry the registered ELFs")
        self.need(record.get("purpose") == "guest development pilot (not registered evidence)" and check.get("verdict") == "FAIL",
                  "non-root: the run is not the failed development pilot the README describes")
        self.need("-U 100" in record.get("controller", {}).get("super_args", ""), "non-root: run.json does not record -U 100")
        lines = [row["line"] for row in self.ndjson(run + "/controller/super.ndjson")]
        nonroot = load_module("check_nonroot", "runtime/lwfc/check_nonroot.py")
        problems, ready, refused = [], set(), set()
        for text in lines:
            m = nonroot.LINE.fullmatch(text)
            if not m:
                continue
            _, _, event, name, _, detail = m.groups()
            kv = nonroot.detail(detail)
            if event == "READY" and name in nonroot.ROLES:
                ready.add(name)
                if kv.get("abilities") != "dropped_to_user" or kv.get("uid") != "100":
                    problems.append(name)
            elif event == "OWNER_LOST" and kv.get("errno") == "13":
                refused.add(kv.get("owner"))
        self.need(ready == set(nonroot.ROLES) and not problems, "non-root: not every service reported READY as user 100")
        self.need(refused == {"lwfc_traffic", "lwfc_cell.door_f", "lwfc_cell.lift_w", "lwfc_cell.conveyor_b"},
                  "non-root: lwfc_gw did not refuse the four servers with errno 13")
        slog = self.text(run + "/controller/slog2info.txt")
        readme = self.text(NONROOT + "/README.md")
        self.need(len(re.findall(r"refused the server behind \S+: pid \d+, parent -1 ", slog)) == 70 and "70 lines" in readme,
                  "non-root: the system log does not hold the 70 refusals with parent -1 that the README counts")
        stop = next((text for text in reversed(lines) if " GW " in text and " STOP " in text), "")
        gw = re.search(r"\brx=(\d+),tx=(\d+),.*\bdropped=(\d+),", stop)
        self.need(gw and "received %s frames, sent %s and dropped %s" % (thousands(gw[1]), gw[2], thousands(gw[3])) in readme,
                  "non-root: the README's gateway figures differ from its STOP line")
        failed = [k for k, v in check.get("checks", {}).items() if isinstance(v, dict) and not v.get("ok", True)]
        self.need(all("`%s`" % name in readme for name in failed) and len(failed) == 6, "non-root: the README does not name the six failed checks")

    # ---- typed spawn -------------------------------------------------------------------------------------------------
    @staticmethod
    def details(line):
        return dict(item.split("=", 1) for item in line.split(" ", 5)[5].split(",") if "=" in item)

    @staticmethod
    def derive(role):
        return role[len("lwfc_"):].replace(".", "_")

    def typed(self):
        readme = self.text(TYPED + "/README.md")
        registered = json.loads((ROOT / REGISTERED_RUN / "controller/qnx-build.json").read_text(encoding="utf-8"))
        push = self.json(TYPED + "/push/push-p1-roles-sshd3-mutable-20261207t163658z.json")
        binary = self.raw(TYPED + "/policy/p1-roles-sshd3-mutable.bin")
        self.need(push.get("label") == "demonstration, not registered" and push.get("policy", {}).get("sha256") == sha(binary)
                  and push.get("result", {}).get("outcome") == "pushed" and push["result"].get("policy_id") == POLICY_ID
                  and push["result"].get("in_force_before") is False, "typed spawn: the push record is not that of the kept policy")
        self.need("%s bytes (SHA-256 `%s…`, policy id `%s`)" % (thousands(len(binary)), sha(binary)[:16], POLICY_ID) in readme,
                  "typed spawn: the README's policy figures differ from the file")
        elfs = None
        for run, (policy, orders, incarnations, in_type) in TYPED_RUNS.items():
            base = "%s/runs/%s" % (TYPED, run)
            record, check, receipt = self.json(base + "/run.json"), self.json(base + "/check.json"), self.json(base + "/controller/qnx-build.json")
            lines = [row["line"] for row in self.ndjson(base + "/controller/super.ndjson")]
            where = "typed spawn: %s: " % run
            self.need(record.get("purpose") == "guest development pilot (not registered evidence)" and record.get("status") == "completed"
                      and check.get("verdict") == "PASS", where + "not a completed pilot that passed its check")
            done = [o for o in check.get("checks", {}).get("orders", {}).get("detail", []) if o.get("verdict") == "DONE"]
            replay = check.get("checks", {}).get("replay", {})
            self.need(len(done) == orders and replay.get("result") == "MATCH" and replay.get("mismatches") == 0
                      and replay.get("incarnations") == incarnations, where + "orders or replay differ from the README's row")
            elfs = elfs or receipt.get("elf_sha256")
            self.need(receipt.get("elf_sha256") == elfs and receipt.get("warnings") == 0, where + "another build than the other runs")
            for name in ("lwfc_traffic", "lwfc_cell", "lwfc_statusd"):
                self.need(receipt.get("elf_sha256", {}).get(name) == registered["elf_sha256"][name], where + name + " is not the registered ELF")
            for name in ("lwfc_super", "lwfc_gw"):
                self.need(receipt.get("elf_sha256", {}).get(name) != registered["elf_sha256"][name], where + name + " is the registered ELF")
            for path, digest in receipt.get("source_sha256_lf", {}).items():
                if path in CHANGED_SOURCES:
                    self.need(sha(self.raw("%s/sources/%s" % (TYPED, path))) == digest and digest != registered["source_sha256_lf"][path],
                              where + "sources/%s is not the changed source of the build receipt" % path)
                else:
                    self.need(registered["source_sha256_lf"].get(path) == digest, where + path + " is not the registered source")
            start = next((text for text in lines if " SUPER " in text and " START " in text), "")
            spawns = [(text.split()[4], self.details(text)) for text in lines if " SUPER " in text and " SPAWN " in text]
            self.need(("typed_spawn=1" in start) == policy, where + "lwfc_super's START line and the policy disagree on typed spawn")
            self.need(all(kv.get("derive") == (self.derive(role) if policy else None) for role, kv in spawns)
                      and {role for role, _ in spawns} == set(ROLES), where + "a SPAWN line without its role's derive name")
            if run.endswith("traffic-kill-20261207t165012z"):
                self.need([(role, kv.get("attempt")) for role, kv in spawns][-1] == ("lwfc_traffic", "2"), where + "no second spawn of lwfc_traffic")
            latency = [self.details(text) for text in lines if " GW " in text and " LATENCY " in text]
            self.need(bool(latency), where + "no LATENCY line")
            if latency:
                last = {key.split(" ")[-1]: value for key, value in latency[-1].items()}
                row = "| %s | %s | %s / %s / %s / %s | %s | %s / %s / %s / %s |" % (
                    run, thousands(last["vobs_to_vcmd_n"]), last["vobs_to_vcmd_p50_us"], last["vobs_to_vcmd_p95_us"],
                    thousands(last["vobs_to_vcmd_p99_us"]), thousands(last["vobs_to_vcmd_max_us"]), thousands(last["cobs_to_ccmd_n"]),
                    last["cobs_to_ccmd_p50_us"], last["cobs_to_ccmd_p95_us"], last["cobs_to_ccmd_p99_us"], thousands(last["cobs_to_ccmd_max_us"]))
                self.need(row in readme, where + "the README's latency row differs from the last LATENCY line")
            run_row = "| PASS | %d of %d | %s, MATCH, %d incarnation%s | %s" % (
                len(done), orders, thousands(replay.get("compared", 0)), incarnations, "" if incarnations == 1 else "s",
                "–" if in_type is None else "%d of 7" % in_type)
            self.need(any(line.startswith("| [%s]" % run) and run_row in line for line in readme.splitlines()),
                      where + "the README's run row differs from the records")
            if not policy:
                self.need(base + "/policy.json" not in self.files, where + "a policy record for a run without a policy")
                continue
            record = self.json(base + "/policy.json")
            types = record.get("types", {})
            self.need(record.get("label") == "demonstration, not registered" and record.get("type") == "lwfc_super_t"
                      and record.get("policy", {}).get("before", {}).get("policy_id") == POLICY_ID
                      and record.get("policy", {}).get("after", {}).get("policy_id") == POLICY_ID,
                      where + "policy.json does not show policy %s before and after under lwfc_super_t" % POLICY_ID)
            self.need("export LWFC_TYPED_SPAWN=1 && exec on -T lwfc_super_t ./lwfc_super" in record.get("start_command", {}).get("sent", ""),
                      where + "the start command that was sent does not export LWFC_TYPED_SPAWN=1")
            rows = types.get("processes", [])
            expected = {"lwfc_super": "lwfc_super_t", **{role: role.replace(".", "_") + "_t" for role in ROLES}}
            exact = [p for p in rows if p.get("type") == expected.get(p.get("process"))]
            prefix = [p for p in rows if p.get("type") and expected.get(p.get("process"), "").startswith(p["type"])]
            self.need(len(rows) == 7 and len(exact) == in_type and len(prefix) == 7 and len({p.get("type") for p in rows}) == 7
                      and types.get("of_role_type") == in_type and bool(record.get("problems")) == (in_type != 7),
                      where + "the type snapshot does not show %d of 7 processes in their role type, seven types in all" % in_type)
        probes = self.ndjson(TYPED + "/probes/socket-probes.jsonl")
        outputs = [p.get("stdout", "") for p in probes]
        self.need(len(probes) == 10 and "policy id:" + POLICY_ID[2:] in outputs[0] and outputs[2] == "untyped_root exit=0"
                  and outputs[3] == "lwfc_gw_t exit=0" and all(o.endswith(" exit=1 ifconfig: interface lo0 does not exist") for o in outputs[4:])
                  and all(o in readme for o in outputs[2:]), "typed spawn: the socket probes are not those of the README")

    # ---- the next build ----------------------------------------------------------------------------------------------
    @staticmethod
    def fields(line):
        """The key=value items of an LWFC1 line: LWFC1 <process> <ms> <event> <name> <pid> <items>."""
        parts = line.split(" ", 6)
        return dict(item.split("=", 1) for item in (parts[6] if len(parts) > 6 else "").split(",") if "=" in item)

    def probe_blocks(self, path):
        """(the one record of a probe transcript, {type or 'untyped': {name: answer}})."""
        rows = self.ndjson(path)
        self.need(len(rows) == 1, path + " does not hold exactly one record")
        record, blocks, head = (rows[0] if rows else {}), {}, None
        for line in record.get("stdout", "").splitlines():
            if line.startswith("== "):
                typed = re.match(r"== on -T (\S+) \./nameprobe ", line)
                head = typed.group(1) if typed else ("untyped" if line.startswith("== ./nameprobe ") else None)
                if head:
                    blocks[head] = {}
            elif head and line.split(":")[0] in PROBE_NAMES and ": " in line:
                name, answer = line.split(": ", 1)
                blocks[head][name] = answer
        return record, blocks

    def next_build(self):
        readme = self.text(NEXT + "/README.md")
        registered = json.loads((ROOT / REGISTERED_RUN / "controller/qnx-build.json").read_text(encoding="utf-8"))
        branch = self.json(BRANCH_RUN + "/controller/qnx-build.json").get("elf_sha256", {})
        nonroot = load_module("check_nonroot", "runtime/lwfc/check_nonroot.py")
        overlay = {path.relative_to(ROOT / OVERLAY).as_posix(): sha(path.read_bytes().replace(b"\r\n", b"\n"))
                   for path in sorted((ROOT / OVERLAY).rglob("*")) if path.is_file()}
        self.need(len(overlay) == 6, "next build: the overlay does not hold six files")
        for path in CHANGED_SOURCES:  # the four files of the branch build are in the overlay unchanged
            self.need(sha(self.raw("%s/sources/%s" % (TYPED, path))) == overlay.get(path),
                      "next build: the overlay's %s is not the source the branch build ran" % path)
        present = {path.split("/")[3] for path in self.files if path.startswith(NEXT + "/runs/")}
        self.need(present == set(NEXT_RUNS), "next build: the run folders are not the ten that the README lists")
        expected_type = {"lwfc_super": "lwfc_super_t", **{role: role.replace(".", "_") + "_t" for role in ROLES}}
        elfs, boots, pids = None, {}, {}
        for run, (user, policy, orders, incarnations) in NEXT_RUNS.items():
            base = "%s/runs/%s" % (NEXT, run)
            record, check, receipt = self.json(base + "/run.json"), self.json(base + "/check.json"), self.json(base + "/controller/qnx-build.json")
            lines = [row["line"] for row in self.ndjson(base + "/controller/super.ndjson")]
            where = "next build: %s: " % run
            self.need(record.get("purpose") == "guest development pilot (not registered evidence)" and record.get("status") == "completed"
                      and check.get("verdict") == "PASS", where + "not a completed pilot that passed its check")
            detail = check.get("checks", {}).get("orders", {}).get("detail", [])
            done = [o for o in detail if o.get("verdict") == "DONE"]
            replay = check.get("checks", {}).get("replay", {})
            self.need(len(done) == len(detail) == orders and replay.get("result") == "MATCH" and replay.get("mismatches") == 0
                      and replay.get("incarnations") == incarnations, where + "orders or replay differ from the README's row")
            # one build: the registered sources under the overlay, and no registered ELF
            elfs = elfs or receipt.get("elf_sha256", {})
            self.need(receipt.get("elf_sha256") == elfs and receipt.get("warnings") == 0 and len(elfs) == 5, where + "another build than the other runs")
            self.need(all(elfs.get(name) != registered["elf_sha256"][name] for name in registered["elf_sha256"]), where + "a registered ELF")
            self.need(elfs.get("lwfc_super") == branch.get("lwfc_super") and all(elfs.get(n) != branch.get(n) for n in elfs if n != "lwfc_super"),
                      where + "the ELFs do not relate to the build of the branch as the README says")
            sources = receipt.get("source_sha256_lf", {})
            self.need(set(sources) == set(registered["source_sha256_lf"]), where + "the build receipt names other sources than the registered build's")
            for path, digest in sources.items():
                if path in overlay:
                    self.need(digest == overlay[path] and digest != registered["source_sha256_lf"].get(path),
                              where + "%s is not the overlay's source" % path)
                else:
                    self.need(digest == registered["source_sha256_lf"].get(path), where + path + " is not the registered source")
            self.need(sorted(set(overlay) - set(sources)) == ["tests/lwfc/test_lwfc_qnx.cpp"], where + "the overlay files outside the QNX build are not the one host test")
            # who ran: lwfc_super's START line, every READY line, and check_nonroot.py's rules
            start_line = next((text for text in lines if " SUPER " in text and " START " in text), "")
            start = self.fields(start_line)
            ready = [(text.split()[4], text.split()[5], self.fields(text)) for text in lines if " READY " in text and text.split()[4] in ROLES]
            pids[run] = {"lwfc_super": (start_line.split() + [""] * 6)[5], **{role: pid for role, pid, _ in ready}}
            off_root = nonroot.problems_of(lines, check.get("verdict"), "100")
            if user == "100":
                self.need("-U 100" in record.get("controller", {}).get("super_args", "") and start.get("user") == "100" and not off_root,
                          where + "the services did not all work off root as user 100: %s" % off_root[:2])
                stop = self.fields(next((text for text in reversed(lines) if " GW " in text and " STOP " in text), ""))
                lost = [self.fields(text).get("errno") for text in lines if " OWNER_LOST " in text]
                row = "| %s | %d | %s | %s | %s | %s |" % (run, len(ready), thousands(stop.get("rx", 0)), thousands(stop.get("tx", 0)),
                                                         thousands(stop.get("dropped", 0)), ", ".join("errno %s" % e for e in lost) or "none")
                self.need(row in readme, where + "the README's off-root row differs from the records")
            else:
                self.need("-U" not in record.get("controller", {}).get("super_args", "") and start.get("user") == "root"
                          and all(kv.get("abilities") == "root_locked" and kv.get("uid") == "0" for _, _, kv in ready)
                          and any("START user=root" in problem for problem in off_root), where + "a root run that does not look like one")
            self.need({role for role, _, _ in ready} == set(ROLES) and len(ready) == 6 + (incarnations - 1),
                      where + "the READY lines are not one per service and incarnation")
            # the type of every process
            spawns = [(text.split()[4], self.fields(text)) for text in lines if " SUPER " in text and " SPAWN " in text]
            self.need((start.get("typed_spawn") == "1") == policy, where + "lwfc_super's START line and the policy disagree on typed spawn")
            self.need(all(kv.get("derive") == (self.derive(role) if policy else None) for role, kv in spawns)
                      and {role for role, _ in spawns} == set(ROLES), where + "a SPAWN line without its role's derive name")
            if incarnations == 2:
                self.need(spawns and (spawns[-1][0], spawns[-1][1].get("attempt")) == ("lwfc_traffic", "2"), where + "no second spawn of lwfc_traffic")
            types = "–"
            if policy:
                shift = self.json(base + "/policy.json")
                snapshot = shift.get("types", {})
                rows = snapshot.get("processes", [])
                exact = [p for p in rows if p.get("type") == expected_type.get(p.get("process"))]
                self.need(shift.get("label") == "demonstration, not registered" and shift.get("type") == "lwfc_super_t"
                          and shift.get("policy", {}).get("before", {}).get("policy_id") == POLICY_ID
                          and shift.get("policy", {}).get("after", {}).get("policy_id") == POLICY_ID and not shift.get("problems"),
                          where + "policy.json does not show policy %s before and after under lwfc_super_t without a problem" % POLICY_ID)
                self.need("export LWFC_TYPED_SPAWN=1 && exec on -T lwfc_super_t ./lwfc_super" in shift.get("start_command", {}).get("sent", ""),
                          where + "the start command that was sent does not export LWFC_TYPED_SPAWN=1")
                self.need(len(rows) == 7 and len(exact) == 7 and len({p.get("type") for p in rows}) == 7 and snapshot.get("of_role_type") == 7,
                          where + "the type snapshot does not show seven processes in seven role types")
                types = "%d of %d" % (len(exact), len(rows))
            else:
                self.need(base + "/policy.json" not in self.files, where + "a policy record for a run without a policy")
            # the README's rows
            row = "| [%s](runs/%s/) | %s | %s | %s | %s | %d of %d | %s, %s, %d incarnation%s | %s |" % (
                run, run, SHIFTS.get(check.get("shift"), "?"), "root" if user == "root" else "user " + user,
                "per-role policy, typed spawn" if policy else "none, typed spawn off", check.get("verdict"), len(done), len(detail),
                thousands(replay.get("compared", 0)), replay.get("result"), incarnations, "" if incarnations == 1 else "s", types)
            self.need(row in readme, where + "the README's run row differs from the records")
            latency = [self.fields(text) for text in lines if " GW " in text and " LATENCY " in text]
            self.need(bool(latency), where + "no LATENCY line")
            if latency:
                last = latency[-1]
                row = "| %s | %s | %s / %s / %s / %s | %s | %s / %s / %s / %s |" % (
                    run, thousands(last["vobs_to_vcmd_n"]), last["vobs_to_vcmd_p50_us"], last["vobs_to_vcmd_p95_us"],
                    thousands(last["vobs_to_vcmd_p99_us"]), thousands(last["vobs_to_vcmd_max_us"]), thousands(last["cobs_to_ccmd_n"]),
                    last["cobs_to_ccmd_p50_us"], last["cobs_to_ccmd_p95_us"], last["cobs_to_ccmd_p99_us"], thousands(last["cobs_to_ccmd_max_us"]))
                self.need(row in readme, where + "the README's latency row differs from the last LATENCY line")
            boot = re.search(r"BootTime:(.*)", self.text(base + "/controller/pidin-info.txt"))
            boots.setdefault(boot.group(1).strip() if boot else None, []).append(run)
        self.need(len(boots) == 2 and None not in boots and sorted(boots.values(), key=len)[0] == [USERS_RUN]
                  and all("`BootTime: %s`" % boot in readme for boot in boots),
                  "next build: the runs are not nine of one boot and the users run of another, as the README says")
        # the push: the kept policy, with none in force before it
        push = self.json(NEXT + "/push/push-p1-roles-sshd3-mutable-20261207t214759z.json")
        binary = self.raw(TYPED + "/policy/p1-roles-sshd3-mutable.bin")
        before = next((step for step in push.get("steps", []) if step.get("step") == "policy before"), {})
        self.need(push.get("label") == "demonstration, not registered" and push.get("policy", {}).get("sha256") == sha(binary)
                  and push.get("result", {}).get("outcome") == "pushed" and push["result"].get("policy_id") == POLICY_ID
                  and push["result"].get("in_force_before") is False and before.get("output") == "policy id:0",
                  "next build: the push record is not that of the kept policy with none in force before")
        self.need("%s bytes, SHA-256 `%s…`, policy id `%s`" % (thousands(len(binary)), sha(binary)[:16], POLICY_ID) in readme,
                  "next build: the README's policy figures differ from the file")
        # the channel probes against the policy's own rules
        allowed = set()
        for rule in re.finditer(r"^allow\s+(\{[^}]*\}|\S+)\s+(\{[^}]*\}|\S+):channel\s+connect;", (ROOT / ROLES_POLICY).read_text(encoding="utf-8"), re.M):
            sources, targets = (re.findall(r"\w+", part) for part in rule.groups())
            allowed |= {(source, target) for source in sources for target in targets}
        record, live = self.probe_blocks(NEXT + "/probes/channel-probes.jsonl")
        self.need(len(allowed) == 9 and set(live) == set(PROBE_TYPES) | {"untyped"} and all(set(block) == set(PROBE_NAMES) for block in live.values()),
                  "next build: the channel probes are not four names under each of seven types and without a type")
        answers = {True: "connected", False: "refused, errno=1 (Operation not permitted)"}
        wrong = [(kind, name) for kind in PROBE_TYPES for name in PROBE_NAMES
                 if live.get(kind, {}).get(name) != answers[(kind, name + "_t") in allowed]]
        self.need(not wrong and all(answer == "connected" for answer in live.get("untyped", {}).values()),
                  "next build: the kernel's answers to the channel probes differ from the policy's rules: %s" % wrong[:3])
        for kind in PROBE_TYPES:
            row = "| `%s` | %s |" % (kind, " | ".join("connected" if (kind, name + "_t") in allowed else "**refused**, `EPERM`" for name in PROBE_NAMES))
            self.need(row in readme, "next build: the README's probe table row of %s differs from the policy's rules" % kind)
        listing = dict((m.group(2), m.group(1)) for m in re.finditer(r"^\s*(\d+) (lwfc_\w+_t)\s", record.get("stdout", ""), re.M))
        self.need("policy id:" + POLICY_ID[2:] in record.get("stdout", "") and len(listing) == 7
                  and all(listing.get(kind) == pids.get(PROBE_RUN, {}).get(process) for process, kind in expected_type.items()),
                  "next build: the probed processes are not those of %s under policy %s" % (PROBE_RUN, POLICY_ID))
        record, stopped = self.probe_blocks(NEXT + "/probes/channel-probes-after-stop.jsonl")
        self.need(len(stopped) == 8 and all(len(block) == 4 and set(block.values()) == {"refused, errno=2 (No such file or directory)"}
                                            for block in stopped.values()) and record.get("stdout", "").splitlines()[-1:] == ["0"],
                  "next build: the control after the set had stopped is not 32 probes that found no name")
        # the outside listing of users during an off-root run
        rows = self.ndjson(NEXT + "/probes/users.jsonl")
        text = rows[0].get("stdout", "") if len(rows) == 1 else ""
        listed = {m.group(1): m.groups()[1:] for m in re.finditer(r"^\s*(\d+)\s+\S*lwfc_\w+\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)", text, re.M)}
        want = {pid: (("0",) if process == "lwfc_super" else ("100",)) * 6 for process, pid in pids.get(USERS_RUN, {}).items()}
        self.need(text.startswith("policy id:0\n") and len(want) == 7 and listed == want,
                  "next build: the outside listing does not show lwfc_super as root and the six services of %s as user 100" % USERS_RUN)

    def run(self):
        for step in (self.sums, self.privacy, self.labels, self.latency, self.nonroot, self.typed, self.next_build):
            try:
                step()
            except Exception as error:  # a tampered record must count as a problem, never as a crash
                self.problems.append("%s: %s: %s" % (step.__name__, type(error).__name__, error))
        return self.problems


def resummed(files, folder):
    lines = ["%s  %s" % (sha(data), path[len(folder) + 1:]) for path, data in sorted(files.items())
             if path.startswith(folder + "/") and not path.endswith("/SHA256SUMS")]
    files[folder + "/SHA256SUMS"] = ("\n".join(lines) + "\n").encode("utf-8")


def negatives(files):
    """(what was tampered with, the problem expected) for in-memory copies; every sum is rewritten after the change."""
    def change(path, old, new, count=1):
        def apply(tree):
            data = tree[path]
            if path.endswith(".gz"):
                data = gzip.decompress(data)
            assert data.count(old) >= count, (path, old)
            data = data.replace(old, new, count)
            tree[path] = gzip.compress(data) if path.endswith(".gz") else data
        return apply

    kill = TYPED + "/runs/roles-shift-f-traffic-kill-20261207t165012z"
    shift = TYPED + "/runs/roles-shift-a-20261207t164005z"
    off_a = NEXT + "/runs/next-nonroot-shift-a-20261207t213426z"
    off_kill = NEXT + "/runs/next-nonroot-traffic-kill-20261207t214433z"
    typed_a = NEXT + "/runs/next-roles-shift-a-20261207t215930z"
    registered = json.loads((ROOT / REGISTERED_RUN / "controller/qnx-build.json").read_text(encoding="utf-8"))["source_sha256_lf"]
    qnx_hpp_registered = registered["include/lwfc/qnx/qnx.hpp"].encode()
    qnx_hpp_next = sha((ROOT / OVERLAY / "include/lwfc/qnx/qnx.hpp").read_bytes().replace(b"\r\n", b"\n")).encode()
    return [
        ("an unlisted file", lambda tree: tree.__setitem__(TYPED + "/extra.txt", b"x\n"), "does not list exactly", False),
        ("a file changed without its sum", change(NONROOT + "/README.md", b"70 lines", b"71 lines"), "differs from SHA256SUMS", False),
        ("an address in a record", change(TYPED + "/probes/socket-probes.jsonl", b"untyped_root exit=0", b"untyped_root exit=0 at 192.0.2.7"),
         "holds an address", True),
        ("a README without the label", change(LATENCY + "/README.md", LABEL.encode(), b"Registered."), "does not carry the label", True),
        ("a latency figure in the README", change(LATENCY + "/README.md", b"0.608 / 37.246", b"0.608 / 7.246"), "result table differs", True),
        ("a load condition whose timer kept running", change(LATENCY + "/idle.ndjson", b'"load_expired":2', b'"load_expired":0', 2),
         "waiting out its load threads", True),
        ("a VirtualBox log without the lost time", change(LATENCY + "/vbox-log.txt", b"273 037 796 435", b"3 037 796 435"), "lost virtual time", True),
        ("a non-root run that passed", change(NONROOT + "/" + NONROOT_RUN + "/check.json", b'"verdict": "FAIL"', b'"verdict": "PASS"'),
         "not the failed development pilot", True),
        ("a typed run that failed its check", change(shift + "/check.json", b'"verdict": "PASS"', b'"verdict": "FAIL"'), "passed its check", True),
        ("a child in its parent's type", change(shift + "/policy.json", b'"type": "lwfc_gw_t"', b'"type": "lwfc_super_t"'), "type snapshot", True),
        ("another policy after the shift", change(shift + "/policy.json", b'"policy_id": "0x6640a49b"', b'"policy_id": "0x2e60b298"', 2), "before and after", True),
        ("a spawn without its derive name", change(kill + "/controller/super.ndjson", b",derive=traffic", b"", 2), "derive name", True),
        ("a changed source copy", change(TYPED + "/sources/runtime/lwfc/lwfc_gw.cpp", b"LATENCY", b"LATENCZ"), "not the changed source", True),
        ("a latency figure in the typed README", change(TYPED + "/README.md", b"30,005 | 118 / 390", b"30,005 | 18 / 390"), "latency row differs", True),
        ("a probe that reached the network", change(TYPED + "/probes/socket-probes.jsonl", b"lwfc_statusd_t exit=1 ifconfig: interface lo0 does not exist",
                                                   b"lwfc_statusd_t exit=0"), "socket probes", True),
        ("a next run that failed its check", change(off_a + "/check.json", b'"verdict": "PASS"', b'"verdict": "FAIL"'), "passed its check", True),
        ("a next run with a registered source", change(off_a + "/controller/qnx-build.json", qnx_hpp_next, qnx_hpp_registered), "is not the overlay's source", True),
        ("a next run with another ELF", change(off_a + "/controller/qnx-build.json", b"c6b329de43cc4456", b"c6b329de43cc4457"), "another build", True),
        ("an off-root service that stayed root", change(off_a + "/controller/super.ndjson", b"abilities=dropped_to_user,uid=100", b"abilities=root_locked,uid=0"),
         "did not all work off root", True),
        ("an off-root client that refused its server", change(off_kill + "/controller/super.ndjson", b"owner=lwfc_traffic,errno=9,", b"owner=lwfc_traffic,errno=13,"),
         "did not all work off root", True),
        ("a next child in its parent's type", change(typed_a + "/policy.json", b'"type": "lwfc_gw_t"', b'"type": "lwfc_super_t"'), "seven role types", True),
        ("a connection the policy has no rule for", change(NEXT + "/probes/channel-probes.jsonl", b"lwfc_cell_door_f: refused, errno=1 (Operation not permitted)",
                                                         b"lwfc_cell_door_f: connected"), "differ from the policy's rules", True),
        ("a refusal where the policy has a rule", change(NEXT + "/probes/channel-probes.jsonl", b"lwfc_traffic: connected", b"lwfc_traffic: refused, errno=1 (Operation not permitted)"),
         "differ from the policy's rules", True),
        ("a probe table that hides a refusal", change(NEXT + "/README.md", b"| `lwfc_statusd_t` | connected | **refused**, `EPERM`", b"| `lwfc_statusd_t` | connected | connected"),
         "probe table row of lwfc_statusd_t", True),
        ("probes of other processes than the run's", change(NEXT + "/probes/channel-probes.jsonl", b" lwfc_gw_t ", b" lwfc_gw_x ", 1), "probed processes", True),
        ("a control that found a name", change(NEXT + "/probes/channel-probes-after-stop.jsonl", b"lwfc_traffic: refused, errno=2 (No such file or directory)",
                                               b"lwfc_traffic: connected"), "control after the set had stopped", True),
        ("a service listed as root from outside", change(NEXT + "/probes/users.jsonl", b"        100        100        100        100        100        100 100",
                                                       b"          0          0          0          0          0          0 0"), "outside listing", True),
        ("an off-root figure in the next README", change(NEXT + "/README.md", b"| 48,009 | 51,313 | 0 |", b"| 48,009 | 51,313 | 3 |"), "off-root row differs", True),
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--negative", action="store_true", help="also require tampered in-memory copies to be rejected")
    args = parser.parse_args()
    files = read_tree()
    problems = Records(dict(files)).run()
    for problem in problems:
        print("FAIL", problem)
    if problems:
        return 1
    print("PASS (demonstrations, not registered): %d files of %s agree with their sums, READMEs and records"
          % (len(files), ", ".join(FOLDERS)))
    if args.negative:
        missed = 0
        cases = negatives(files)
        for what, tamper, expected, resum in cases:
            tree = dict(files)
            tamper(tree)
            if resum:
                for folder in FOLDERS:
                    resummed(tree, folder)
            found = Records(tree).run()
            if not any(expected in problem for problem in found):
                missed += 1
                print("NOT REJECTED: %s (expected a problem with '%s'; found %s)" % (what, expected, found[:2]))
        if missed:
            return 1
        print("PASS negative: %d tampered copies rejected, each for its own reason" % len(cases))
    return 0


if __name__ == "__main__":
    sys.exit(main())
