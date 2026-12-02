"""Edit the LWFC film, submission/LoadWise-Factory-Control.{mp4,srt,json}, from its recorded screen takes.

The film follows one registered factory shift of LoadWise Factory Control on the QNX 8.0.0 guest (17 cuts, 170 s): orders
reach QNX through a resource manager, every move runs on a lease, an ESTOP stops the fleet, kill -9 hits the traffic
manager and lwfc_super respawns it from its journal, the independent check with the batch-1 FAIL, and the limits.

- Pictures: the takes of results/lwfc/film/screen (operator_ui/capture_lwfc_film.mjs, frame-stepped replays of
  submission/Factory-Control.html and of the film-source page of results/lwfc/film/source), placed 1:1 at the position
  results/lwfc/film/takes.json gives them, and cards drawn here with Pillow. Every take is verified against its receipt.
- Figures: every number drawn or spoken is bound in results/lwfc/film/figures.json to a repository file. The edit
  re-reads each figure from its file at --prepare, at the build and at --check and fails on a changed value, on a number
  no figure of its element licenses, on a figure an element lists but does not show, on a figure whose clock differs from
  the element's clock, on an unknown tag, on a banned word, and on a trademark, address or workstation path.
- Voice: operator_ui/narrate.ps1 (unchanged) speaks each cut's speech string (spelled for the synthesizer); captions are
  the display narration. Sound: sound_bed() of scripts/capture_dispatch_edit.py (seed 5930, 102 BPM), imported unchanged.
- Output: submission/LoadWise-Factory-Control.mp4 (1920 x 1080, 25 fps, H.264, AAC stereo, English mov_text captions,
  17 chapters), .srt, .json (schema loadwise-lwfc-film/1), results/lwfc/film/preview.jpg and the per-cut reference
  frames results/lwfc/film/reference/S01.png ... S17.png. Nothing existing is replaced; --draft DIR writes a trial build
  there instead.

  python -m scripts.capture_lwfc_edit --prepare --work build/lwfc-edit --ffmpeg F
  powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File operator_ui/narrate.ps1 -Capture build/lwfc-edit
  <Python with Pillow and NumPy> -m scripts.capture_lwfc_edit --work build/lwfc-edit --ffmpeg F [--draft DIR]
  python -m scripts.capture_lwfc_edit --check --ffmpeg F [--film DIR]
"""
import argparse
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import textwrap
import wave

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from scripts.capture_dispatch_edit import command, digest, duration, sound_bed, write  # noqa: E402
from scripts.capture_endurance_film import timestamp  # noqa: E402

SCHEMA = "loadwise-lwfc-film/1"
NAME = "LoadWise-Factory-Control"
FILM_DIR = "results/lwfc/film"
TAKES = FILM_DIR + "/takes.json"
FIGURES = FILM_DIR + "/figures.json"
PREVIEW = FILM_DIR + "/preview.jpg"
REFERENCE = FILM_DIR + "/reference"
FPS = 25
W, H, PIC = 1920, 1080, 968          # frame, and the picture area above the caption band
SIZE_LIMIT = 26_214_400              # CHANGED_LIMIT of scripts/check_repo_hygiene.py
CANVAS = (16, 23, 28)                # the page canvas behind the takes
CARD = (24, 35, 42)                  # full-frame cards: the page panel colour, above blackdetect's threshold
RUN_A = "results/lwfc/shift-a-20261201t124203z"
RUN_K = "results/lwfc/shift-f-traffic-kill-20261201t130124z"
RUN_F = "results/lwfc/shift-f-forged-20261201t131342z"
RUN_G1 = "results/lwfc/shift-f-gw-kill-20261201t122530z"
SNAP_A = RUN_A + "/controller/snapshot-t132500.txt"
SNAP_K = RUN_K + "/controller/snapshot-t175000.txt"
J_A = RUN_A + "/controller/guest/traffic.journal.gz"
J_K = RUN_K + "/controller/guest/traffic.journal.gz"
SCOUT = "results/scout-boot/no-policy/guest.txt.gz"
SYSPROC_URL = "intro_System_processes.html"
IOSOCK_URL = "start_io-sock.html"

# Display narration -> speech for the synthesizer, applied longest first; captions keep the display text.
SPELLING = [("QNX 8", "Q N X eight"), ("QNX", "Q N X"), ("LoadWise", "Load Wise"), ("ESTOP", "E stop"),
            ("0.7", "zero point seven"), ("1.5", "one point five"), ("1.1", "one point one"), ("1.4", "one point four"),
            ("585", "five hundred eighty-five"), ("300", "three hundred"), ("2025", "twenty twenty-five")]
from scripts.lwfc_evidence import CaptureGuard, historical_editor
GUARD = CaptureGuard()
PRIVATE = [re.compile(p) for p in (r"(?<![0-9.])(?:[0-9]{1,3}\.){3}[0-9]{1,3}(?![0-9])", r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}",
                                   r"(?i)[a-z]:[\\/]+users[\\/]", r"/home/[A-Za-z0-9_.-]+/", r"/Users/[A-Za-z0-9_.-]+/")]
BANNED = [re.compile(p, re.I) for p in (r"\blive\b", r"\bsafe\b", r"\bcertified\b", r"\bguarantee", r"(?<!not hard )\breal[ -]time\b")]
# Tag vocabulary (results/lwfc/film/README.md): a cut's tag starts with these labels, joined by " + " or ", then ".
VOCABULARY = ("QNX 8.0.0 GUEST OUTPUT", "HOST RUNNER COMMAND", "HOST KINEMATIC PLANT UNDER QNX DECISIONS", "HOST KINEMATIC PLANT",
              "HOST PLANT", "QNX DECISIONS, RECORDED", "INDEPENDENT CHECKER (host clock)", "INDEPENDENT CHECKER (host)",
              "INDEPENDENT CHECKER", "CONTROLLER-REPORTED", "DIAGRAM", "SEPARATE QNX 8.0.0 IMAGE", "LIMITS",
              "DEMONSTRATION SESSION ON THE QNX 8.0.0 GUEST", "REGISTERED RUN")
CLOCKS = {"none", "host", "guest", "guest-cycles", "guest-wall", "utc"}
NUMBER_WORDS = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
                "seventeen eighteen nineteen twenty thirty forty fifty sixty seventy eighty ninety hundred thousand million").split()
IDIOMS = ("no one else", "the next one", "the two clocks")


def need(ok, message):
    if not ok:
        raise SystemExit("capture_lwfc_edit: " + message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def lf_sha(path):
    return sha(Path(path).read_bytes().replace(b"\r\n", b"\n"))


# ---- repository readers ------------------------------------------------------------------------------------------------
_cache = {}


def raw(rel):
    if ("raw", rel) not in _cache:
        data = (ROOT / rel).read_bytes()
        _cache[("raw", rel)] = gzip.decompress(data) if rel.endswith(".gz") else data
    return _cache[("raw", rel)]


def text(rel):
    return raw(rel).decode("utf-8")


def lines(rel):
    if ("lines", rel) not in _cache:
        _cache[("lines", rel)] = text(rel).split("\n")
    return _cache[("lines", rel)]


def line(rel, n):
    return lines(rel)[n - 1]


def jget(rel, path=None):
    if ("json", rel) not in _cache:
        _cache[("json", rel)] = json.loads(raw(rel))
    d = _cache[("json", rel)]
    for k in (path.split(".") if path else []):
        d = d[int(k)] if isinstance(d, list) else d[k]
    return d


def action(rel, n):
    return next(json.loads(s) for s in lines(rel) if s.strip() and json.loads(s).get("n") == n)


def plant(rel, kind, ident, t):
    key = ("plant", rel)
    if key not in _cache:
        index = {}
        for s in lines(rel):
            if s.strip():
                d = json.loads(s)
                if d.get("kind") in ("veh", "cell"):
                    index[(d["kind"], d["id"], d["t"])] = d
        _cache[key] = index
    return _cache[key][(kind, ident, t)]


def has(rel, n, *subs):
    s = line(rel, n)
    return all(x in s for x in subs)


# Documents that keep changing after the film (the entry, the sources list, the LWFC report): their claims are bound by
# content, their digests at the build are kept as provenance only, and the line numbers the film shows are those of the build.
LIVING = ("submission/ENTRY.md", "docs/SOURCES.md", "results/lwfc/README.md", "results/scout-boot/README.md")


def contains(rel, *subs):
    body = text(rel)
    return all(x in body for x in subs)


def registered():
    from operator_ui.lwfc_registered import batches
    if "batches" not in _cache:
        _cache["batches"] = batches(ROOT)
    return _cache["batches"]


def run_sums():
    if "sums" in _cache:
        return _cache["sums"]
    s = dict(runs=0, orders_done=0, orders=0, replay=0, replay_mismatch=0, wire=0, wire_mismatch=0, violations=0,
             fault_runs=0, fault_runs_4of4=0, batches=[], fault_targets=set(), files=[])
    for b in registered():
        s["batches"].append((b["number"], b["passed"], b["total"]))
        for r in b["runs"]:
            folder = r["folder"]
            c = jget(folder + "/check.json", "checks")
            s["files"] += [folder + "/check.json", folder + "/run.json"]
            s["runs"] += 1
            s["orders_done"] += c["orders"]["done"]
            s["orders"] += c["orders"]["orders"]
            s["replay"] += c["replay"]["compared"]
            s["replay_mismatch"] += c["replay"]["mismatches"]
            s["wire"] += c["wire_vs_journal"]["compared"]
            s["wire_mismatch"] += c["wire_vs_journal"]["mismatched"]
            s["violations"] += (c["leases"]["violations"] + c["permits"]["violations"] + c["separation"]["violations"]
                                + sum(c["interlocks"][k]["violations"] for k in ("door_f", "lift_w", "conveyor_b")))
            if r["run"].startswith("shift-f-"):
                s["fault_runs"] += 1
                s["fault_runs_4of4"] += c["orders"]["done"] == c["orders"]["orders"] == 4
                for a in lines(folder + "/actions.ndjson"):
                    if a.strip() and json.loads(a).get("kind") == "fault":
                        s["fault_targets"].add(json.loads(a)["process"])
                s["files"].append(folder + "/actions.ndjson")
    _cache["sums"] = s
    return s


# ---- the figure table ---------------------------------------------------------------------------------------------------
# id: (clock, kind, sources, locator, observe, tokens licensed on screen, words licensed in narration, rounding)
def figure_specs():
    A, K, F = RUN_A, RUN_K, RUN_F
    specs = {}

    def fig(fid, clock, kind, sources, locator, observe, tokens=(), words=(), rounding=None):
        need(fid not in specs and clock in CLOCKS, f"figure {fid}")
        specs[fid] = dict(clock=clock, kind=kind, sources=list(sources), locator=locator, observe=observe,
                          tokens=list(tokens), words=list(words), rounding=rounding)

    pidin_info = A + "/controller/pidin-info.txt"
    fig("identity", "none", "figure", [A + "/run.json"], "controller.identity", lambda: jget(A + "/run.json", "controller.identity"),
        tokens=["8.0.0", "8.0", "8"])
    fig("pidin_processors", "none", "figure", [pidin_info], "lines starting 'Processor'",
        lambda: sum(1 for s in lines(pidin_info) if s.startswith("Processor")), tokens=["2"])
    fig("elf_roundtrip", "none", "figure", [A + "/run.json", "results/lwfc/plan.json"],
        "controller.binaries.*: local == guest_roundtrip == plan.json registered_build.elf_sha256",
        lambda: sum(1 for k, v in jget(A + "/run.json", "controller.binaries").items()
                    if v["local_sha256"] == v["guest_roundtrip_sha256"] == jget("results/lwfc/plan.json", "registered_build.elf_sha256")[k]),
        tokens=["5"])
    fig("elf_prefixes", "none", "identifier", [A + "/run.json"], "controller.binaries.<name>.local_sha256[:8]",
        lambda: [jget(A + "/run.json", f"controller.binaries.{b}.local_sha256")[:8] for b in ("lwfc_super", "lwfc_traffic", "lwfc_cell", "lwfc_gw", "lwfc_statusd")],
        tokens=["2f550787", "57f3b89d", "f5438faa", "41a4bd6b", "3f35cff1"])
    qnxb = A + "/controller/qnx-build.json"
    fig("qnx_build", "none", "figure", [qnxb], "text contains gcc_ntox86_64 and 12.2.0",
        lambda: "gcc_ntox86_64" in text(qnxb) and "12.2.0" in text(qnxb), tokens=["12.2.0"])
    fig("seven_processes", "none", "figure", [A + "/controller/super.ndjson"], "1 START + 6 SPAWN before the first ROSTER",
        lambda: (lambda ls: sum(1 for s in ls[:next(i for i, x in enumerate(ls) if " ROSTER " in x)] if " START " in s or " SPAWN " in s))(lines(A + "/controller/super.ndjson")),
        tokens=["7"], words=["seven"])
    fig("batch_a", "none", "figure", [A + "/run.json", A + "/check.json"], "registered batch of the run (operator_ui.lwfc_registered)",
        lambda: next(b["number"] for b in registered() if any(r["run"] == A.split("/")[-1] for r in b["runs"])), tokens=["2"])
    fig("batch_k", "none", "figure", [K + "/run.json", K + "/check.json"], "registered batch of the run (operator_ui.lwfc_registered)",
        lambda: next(b["number"] for b in registered() if any(r["run"] == K.split("/")[-1] for r in b["runs"])), tokens=["2"])
    fig("ifr_117500", "none", "figure", ["docs/SOURCES.md"], "the IFR sentence (line 208 at the build)",
        lambda: contains("docs/SOURCES.md", "The International Federation of Robotics counts 117,500 professional service robots sold for transportation and logistics in 2025"),
        tokens=["117,500", "2025"], words=["a hundred thousand"], rounding="spoken 'over a hundred thousand' for 117,500")
    fig("plant_samples", "host", "figure", [A + "/plant.ndjson.gz"], "line 1 (header) step_ms, obs_ms",
        lambda: [json.loads(line(A + "/plant.ndjson.gz", 1))["step_ms"], json.loads(line(A + "/plant.ndjson.gz", 1))["obs_ms"]], tokens=["100"])
    fig("statusd_pid", "none", "identifier", [A + "/controller/super.ndjson"], "line 14: SPAWN lwfc_statusd 9748515 priority=10",
        lambda: has(A + "/controller/super.ndjson", 14, "SPAWN lwfc_statusd 9748515", "policy=RR,priority=10"), tokens=["9748515", "10"])
    fig("traffic_pid_a", "none", "identifier", [A + "/controller/super.ndjson"], "SPAWN lwfc_traffic 9748510 priority=22",
        lambda: any("SPAWN lwfc_traffic 9748510" in s and "policy=RR,priority=22" in s for s in lines(A + "/controller/super.ndjson")), tokens=["9748510", "22"])
    fig("op_lines", "guest", "figure", [A + "/controller/super.ndjson"], "lines 24, 25, 27, 29, 30: OP ... ORDER_O01-O05 ACCEPTED",
        lambda: all(has(A + "/controller/super.ndjson", n, " OP lwfc_traffic 9748510 ", "result=ACCEPTED", f"line=ORDER_O0{i}_")
                    for i, n in enumerate((24, 25, 27, 29, 30), 1)))
    fig("ops_accepted", "none", "figure", [A + "/check.json"], "checks.operator_ops_accepted.accepted/expected",
        lambda: [jget(A + "/check.json", "checks.operator_ops_accepted.accepted"), jget(A + "/check.json", "checks.operator_ops_accepted.expected")],
        tokens=["16"])
    fig("ops_scripted", "host", "figure", ["results/lwfc/shift-a.json"], "operator[]: ESTOP at_ms",
        lambda: next(o["at_ms"] for o in jget("results/lwfc/shift-a.json", "operator") if o["line"] == "ESTOP"), tokens=["131,000"])
    fig("lease_guest_ms", "guest", "figure", [J_A], "field 3 of journal lines 573 and 800",
        lambda: [int(line(J_A, 573).split()[2]), int(line(J_A, 800).split()[2])], tokens=["2,829,694", "2,831,893"])
    fig("lease_journal", "guest", "figure", [J_A], "journal lines 573 (D GRANT FL1), 574 (GO), 699 and 800 (HOLD ZONE_HELD_BY:FL1)",
        lambda: has(J_A, 573, "D GRANT FL1", "pack hi_d lo_d lo_east east_s ship") and has(J_A, 574, "D PERMIT FL1 GO ship")
        and has(J_A, 699, "D PERMIT CV1 HOLD", "ZONE_HELD_BY:FL1") and has(J_A, 800, "D PERMIT CV2 HOLD", "ZONE_HELD_BY:FL1"))
    fig("lease_300ms", "host", "figure", ["runtime/lwfc/README.md"], "line 54 contains permit_valid_ms and 300",
        lambda: "300" in line("runtime/lwfc/README.md", 54) and "permit_valid_ms" in line("runtime/lwfc/README.md", 54),
        tokens=["300"], words=["three hundred"])
    fig("sum_runs", "none", "figure", ["results/lwfc/plan.json"], "registered runs (operator_ui.lwfc_registered)", lambda: run_sums()["runs"],
        tokens=["18"], words=["eighteen"])
    fig("sum_violations", "none", "figure", ["18 x results/lwfc/<run>/check.json"], "sum of lease, permit, separation and interlock violations",
        lambda: run_sums()["violations"], tokens=["0"])
    fig("estop_sent", "host", "figure", [A + "/actions.ndjson"], "n=20: sent_ns, done_ns, exit",
        lambda: [action(A + "/actions.ndjson", 20)[k] for k in ("sent_ns", "done_ns", "exit")], tokens=["131.001"],
        rounding="131,000,908,400 ns shown as 131.001 s")
    fig("estop_rest", "host", "figure", [A + "/check.json"], "checks.estop.fleet_at_rest_after_ms",
        lambda: jget(A + "/check.json", "checks.estop.fleet_at_rest_after_ms"), tokens=["699.092", "0.7"], words=["zero point seven"],
        rounding="an upper bound at 100 ms resolution; spoken 'within 0.7 seconds' (699.092 ms <= 700 ms)")
    fig("estop_limit", "host", "figure", ["results/lwfc/shift-a.json"], "expect.estop.fleet_stationary_within_ms",
        lambda: jget("results/lwfc/shift-a.json", "expect.estop.fleet_stationary_within_ms"), tokens=["1,500", "1.5"], words=["one point five"],
        rounding="1,500 ms spoken as 1.5 seconds")
    fig("estop_replies", "none", "figure", [A + "/check.json"], "checks.estop.replies_checked, violations",
        lambda: [jget(A + "/check.json", "checks.estop.replies_checked"), jget(A + "/check.json", "checks.estop.violations")], tokens=["245", "0"])
    fig("w_estop", "guest", "figure", [J_A], "line 12985 'W ESTOP' at guest ms 2955715; lines 12986-12990 'STOP - ESTOP'",
        lambda: [int(line(J_A, 12985).split()[2]) if "W ESTOP" in line(J_A, 12985) else None,
                 sum("STOP - ESTOP" in line(J_A, n) for n in range(12986, 12991))], tokens=["2,955,715"])
    fig("stop_count", "none", "figure", [J_A], "journal lines 12986-12990: one D PERMIT ... STOP - ESTOP per vehicle",
        lambda: sorted(line(J_A, n).split()[5] for n in range(12986, 12991) if "STOP - ESTOP" in line(J_A, n)), words=["five"])
    fig("fleet_stop", "none", "figure", [SNAP_A], "lines 2-6 end 'STOP - ESTOP ...'",
        lambda: sum("STOP - ESTOP" in line(SNAP_A, n) for n in range(2, 7)), words=["five"])
    fig("period_traffic", "guest-cycles", "figure", [SNAP_A], "line 18",
        lambda: line(SNAP_A, 18).strip(), tokens=["50", "2,658", "53.830", "56.654", "0"], words=["fifty"])
    fig("period_door", "guest-cycles", "figure", [SNAP_A], "line 19",
        lambda: line(SNAP_A, 19).strip(), tokens=["20", "6,641", "30.404", "2"], words=["two"])
    fig("overrun_def", "none", "figure", ["runtime/lwfc/README.md"], "line 269",
        lambda: "An overrun is an interval longer than 1.5 periods" in line("runtime/lwfc/README.md", 269), tokens=["1.5"])
    fig("ipc_gw_traffic", "guest-cycles", "figure", [SNAP_A], "line 26",
        lambda: line(SNAP_A, 26).strip(), tokens=["6,721", "0", "30", "182"])
    fig("pidin_procnto", "none", "figure", [SNAP_A], "line 48: pid 1 procnto-smp-instr",
        lambda: line(SNAP_A, 48).split()[:3], tokens=["1"], words=["one"])
    fig("pidin_iosock", "none", "figure", [SNAP_A], "line 105: io-sock at 21r", lambda: line(SNAP_A, 105).split()[2:4], tokens=["21"])
    fig("pidin_lwfc", "none", "figure", [SNAP_A], "lines 165-174: rows, processes, priorities",
        lambda: (lambda rows: [len(rows), len({r.split()[0] for r in rows}),
                               [next(r.split()[3] for r in rows if r.split()[0] == p) for p in dict.fromkeys(r.split()[0] for r in rows)]])(
            [line(SNAP_A, n) for n in range(165, 175)]), tokens=["30", "22", "20", "18", "15", "10", "7"])
    fig("sysproc_doc", "none", "reference", ["docs/SOURCES.md"], "the dated section citing the QNX 8.0 System processes and io-sock pages",
        lambda: SYSPROC_URL in text("docs/SOURCES.md") and IOSOCK_URL in text("docs/SOURCES.md")
        and "## QNX references for the LWFC film · read 2026-12-01" in text("docs/SOURCES.md"))
    fig("timeout_values", "none", "figure", ["runtime/lwfc/README.md"], "line 250: 10 ms gateway and cells, 50 ms roster and resource manager",
        lambda: "10 ms for the gateway and the cells" in line("runtime/lwfc/README.md", 250) and "50 ms for the supervisor's roster and the resource manager" in line("runtime/lwfc/README.md", 250),
        tokens=["10", "50"])
    fig("timer_periods", "none", "figure", ["runtime/lwfc/README.md"], "lines 241-242: 50 ms traffic pulse timer, 20 ms cell pulse timer",
        lambda: "50 ms `SIGEV_PULSE` timer on `CLOCK_MONOTONIC`" in line("runtime/lwfc/README.md", 241) and "20 ms pulse timer" in line("runtime/lwfc/README.md", 242),
        tokens=["50", "20"])
    fig("spawn_prio", "none", "figure", [A + "/controller/super.ndjson"], "START sched and SPAWN priority of each process",
        lambda: [(s.split()[4], (re.search(r"sched=RR(\d+)", s) or re.search(r"priority=(\d+)", s))[1]) for s in lines(A + "/controller/super.ndjson")
                 if (" START " in s or " SPAWN " in s) and '"line"' in s][:7], tokens=["30", "22", "20", "18", "15", "10"])
    fig("kill_sent", "host", "figure", [K + "/actions.ndjson"], "n=11: sent_ns, done_ns, exit, pid, signal",
        lambda: [action(K + "/actions.ndjson", 11)[k] for k in ("sent_ns", "done_ns", "exit", "pid", "signal")], tokens=["13328414", "25.012", "9"],
        rounding="25,011,992,000 ns shown as 25.012 s; signal KILL is kill -9")
    fig("kill_trigger", "host", "figure", [K + "/actions.ndjson"], "n=10: trigger, t_ms",
        lambda: [action(K + "/actions.ndjson", 10)[k] for k in ("trigger", "t_ms")], tokens=["25.000"])
    fig("death_line", "guest", "figure", [K + "/controller/super.ndjson"], "line 45",
        lambda: has(K + "/controller/super.ndjson", 45, "4011278 DEATH lwfc_traffic 13328414", "status=signal:9", "backoff_ms=500"), tokens=["4,011,278"])
    fig("super_lines_45_49", "guest", "figure", [K + "/controller/super.ndjson"], "lines 45-49: DEATH, three TRAFFIC_LOST, OWNER_LOST",
        lambda: [line(K + "/controller/super.ndjson", n).split('"line":"')[1].split()[3] for n in range(45, 50)])
    fig("spawn_ready", "guest", "figure", [K + "/controller/super.ndjson"], "lines 50-51",
        lambda: has(K + "/controller/super.ndjson", 50, "4011855 SPAWN lwfc_traffic 13406238", "priority=22", "attempt=2")
        and has(K + "/controller/super.ndjson", 51, "4011863 READY lwfc_traffic 13406238", "recovered_lines=2539", "incarnation=2"),
        tokens=["4,011,855", "4,011,863", "2539", "2"])
    fig("death_to_ready", "guest", "figure", [K + "/check.json"], "checks.fault.guest_clock death_to_spawn_ms, death_to_ready_ms",
        lambda: [jget(K + "/check.json", "checks.fault.guest_clock.death_to_spawn_ms"), jget(K + "/check.json", "checks.fault.guest_clock.death_to_ready_ms")],
        tokens=["577", "585"], words=["five hundred eighty-five"])
    fig("w_boot", "guest", "figure", [J_K], "line 2540", lambda: has(J_K, 2540, "LWJ1 2540 4011858 W BOOT 2 2539"))
    fig("super_lines_50_57", "guest", "figure", [K + "/controller/super.ndjson"], "lines 50-57",
        lambda: [line(K + "/controller/super.ndjson", n).split('"line":"')[1].split()[3] for n in range(50, 58)])
    fig("kill_rest", "host", "figure", [K + "/check.json"], "checks.fault.expect.fleet_stationary_within_ms measured_ms, limit_ms",
        lambda: [round(jget(K + "/check.json", "checks.fault.expect.fleet_stationary_within_ms.measured_ms"), 3),
                 jget(K + "/check.json", "checks.fault.expect.fleet_stationary_within_ms.limit_ms")],
        tokens=["1,088.008", "2,500", "1.1"], words=["one point one"], rounding="upper bound at 100 ms resolution; spoken 'within 1.1 seconds'")
    fig("kill_resume", "host", "figure", [K + "/check.json"], "checks.fault.expect.motion_resumes_within_ms measured_ms, limit_ms",
        lambda: [round(jget(K + "/check.json", "checks.fault.expect.motion_resumes_within_ms.measured_ms"), 3),
                 jget(K + "/check.json", "checks.fault.expect.motion_resumes_within_ms.limit_ms")],
        tokens=["1,385.918", "15,000", "1.4"], words=["one point four"], rounding="upper bound at 100 ms resolution, from the kill's acknowledgement; spoken 'within 1.4'")
    fig("kill_orders_replay", "none", "figure", [K + "/check.json"], "checks.orders done/orders; checks.replay compared, mismatches, incarnations",
        lambda: [jget(K + "/check.json", "checks.orders.done"), jget(K + "/check.json", "checks.orders.orders"), jget(K + "/check.json", "checks.replay.compared"),
                 jget(K + "/check.json", "checks.replay.mismatches"), jget(K + "/check.json", "checks.replay.incarnations")],
        tokens=["4", "17,724", "0", "2"], words=["four"])
    fig("t175000", "none", "figure", [SNAP_K], "lines 31 and 34-37",
        lambda: line(SNAP_K, 31).strip() == "journal 2539 14686 1166400 14609 7 3727 0 COMPLETE" and all(" DONE " in line(SNAP_K, n) for n in range(34, 38)))
    fig("lockdown", "guest", "figure", [K + "/controller/super.ndjson"], "line 3 LOCKDOWN denied_root_abilities",
        lambda: re.search(r"LOCKDOWN lwfc_super \d+ denied_root_abilities=(\d+)", line(K + "/controller/super.ndjson", 3))[1], tokens=["23"])
    fig("ready_root_locked", "guest", "figure", [K + "/controller/super.ndjson"], "every READY line says abilities=root_locked",
        lambda: all("abilities=root_locked" in s for s in lines(K + "/controller/super.ndjson") if " READY " in s))
    fig("slog_refused_gw", "none", "figure", [K + "/controller/slog2info.txt", K + "/controller/super.ndjson"],
        "slog2info lines 38, 40-44 (pid 13328418); super.ndjson line 49 names 13328418 lwfc_gw",
        lambda: "stays root with its abilities denied and locked" in line(K + "/controller/slog2info.txt", 38)
        and all("refused an unregistered sender" in line(K + "/controller/slog2info.txt", n) and "from pid 13328418" in line(K + "/controller/slog2info.txt", n) for n in range(40, 45))
        and "OWNER_LOST lwfc_gw 13328418" in line(K + "/controller/super.ndjson", 49), tokens=["13328418"])
    fig("roster_after_ready", "guest", "figure", [K + "/controller/super.ndjson"], "guest ms of line 52 (ROSTER) minus line 51 (READY)",
        lambda: int(line(K + "/controller/super.ndjson", 52).split('"line":"')[1].split()[2]) - int(line(K + "/controller/super.ndjson", 51).split('"line":"')[1].split()[2]),
        tokens=["98"])
    fig("forged", "host", "figure", [F + "/check.json"], "checks.fault.expect.forged_replies",
        lambda: [jget(F + "/check.json", "checks.fault.expect.forged_replies." + k) for k in ("forged_frames", "replies_to_forged_seq", "second_replies_to_replayed_seq", "datagrams_on_forged_socket")],
        tokens=["7", "0"], words=["seven"])
    fig("forged_counters", "guest", "figure", [F + "/controller/super.ndjson"], "line 43: dropped=7, one of each drop counter",
        lambda: has(F + "/controller/super.ndjson", 43, "dropped=7", "drop_FOREIGN_SENDER=1", "drop_FRAMING=1", "drop_RANGE=1", "drop_SEQUENCE=1",
                    "drop_UNKNOWN_RUN=1", "drop_UNPAIRED=1", "drop_WRONG_DIRECTION=1"), tokens=["1"])
    fig("batch_f", "none", "figure", [F + "/run.json", F + "/check.json"], "registered batch of the run",
        lambda: next(b["number"] for b in registered() if any(r["run"] == F.split("/")[-1] for r in b["runs"])), tokens=["2"])
    fig("no_policy", "none", "claim", ["results/scout-boot/README.md"], "the scout study's summary (line 3 at the build)",
        lambda: contains("results/scout-boot/README.md", "An image with an enforced security policy could not be produced on this virtual machine"))
    fig("scout_date", "utc", "date", ["results/scout-boot/audit.json"], "image.boot_utc", lambda: jget("results/scout-boot/audit.json", "image.boot_utc")[:10],
        tokens=["2026-11-24"])
    fig("scout_launch", "none", "figure", ["runtime/image/post_start.custom"], "contains the launch line",
        lambda: "scout_statusd -U 730:730 &" in text("runtime/image/post_start.custom"))
    fig("plan_registered", "utc", "date", ["results/lwfc/plan.json"], "registered_utc", lambda: jget("results/lwfc/plan.json", "registered_utc"),
        tokens=["2026-12-01T12:02:11Z"])
    fig("batches", "none", "figure", ["results/lwfc/plan.json"], "registered batches: number, PASS, runs (operator_ui.lwfc_registered)",
        lambda: [list(b) for b in run_sums()["batches"]], tokens=["1", "2", "8", "9"], words=["one"])
    fig("gwkill_b1_fail", "host", "figure", [RUN_G1 + "/check.json"], "verdict; checks.fault.expect.leases_expire_within_ms",
        lambda: [jget(RUN_G1 + "/check.json", "verdict"), jget(RUN_G1 + "/check.json", "checks.fault.expect.leases_expire_within_ms.measured_ms"),
                 jget(RUN_G1 + "/check.json", "checks.fault.expect.leases_expire_within_ms.limit_ms"),
                 jget(RUN_G1 + "/check.json", "checks.fault.expect.leases_expire_within_ms.replies_after_kill_before_ready")],
        tokens=["894", "500", "5", "1"])
    fig("gwkill_b1_verdict", "none", "figure", [RUN_G1 + "/check.json", RUN_G1 + "/run.json"], "verdict of the batch-1 gw-kill run",
        lambda: [jget(RUN_G1 + "/check.json", "verdict"), next(b["number"] for b in registered() if any(r["run"] == RUN_G1.split("/")[-1] for r in b["runs"]))],
        tokens=["1"])
    fig("tick_15625", "host", "figure", ["results/lwfc/README.md"], "the batch-1 clock paragraph (line 63 at the build)",
        lambda: contains("results/lwfc/README.md", "which advances in 15.625 ms steps"),
        tokens=["15.625"])
    fig("sum_orders", "none", "figure", ["18 x results/lwfc/<run>/check.json"], "sum checks.orders done/orders",
        lambda: [run_sums()["orders_done"], run_sums()["orders"]], tokens=["88"])
    fig("sum_replay", "none", "figure", ["18 x results/lwfc/<run>/check.json"], "sum checks.replay compared/mismatches",
        lambda: [run_sums()["replay"], run_sums()["replay_mismatch"]], tokens=["402,383", "0"], words=["four hundred thousand", "zero"],
        rounding="spoken 'over four hundred thousand' for 402,383")
    fig("sum_wire", "none", "figure", ["18 x results/lwfc/<run>/check.json"], "sum checks.wire_vs_journal compared/mismatched",
        lambda: [run_sums()["wire"], run_sums()["wire_mismatch"]], tokens=["203,665"])
    fig("fault_list", "none", "claim", ["results/lwfc/README.md"], "the fault-case list (lines 99-104 at the build)",
        lambda: contains("results/lwfc/README.md", "A `kill -9` of a cell, of `lwfc_traffic` or of `lwfc_gw`", "With `lwfc_traffic` stopped for 2 s",
                         "An obstruction while the door was closing", "The plant sent 7 forged frames", "The host stopped reporting FL1 for 1 s"),
        tokens=["9", "2", "1", "7"])
    fig("runner_20e7fbd", "none", "identifier", ["results/lwfc/README.md"], "names commit 20e7fbd as the runner's host-clock record",
        lambda: "20e7fbd" in text("results/lwfc/README.md"), tokens=["20e7fbd"])
    fig("overrun_paragraph", "guest-cycles", "figure", ["results/lwfc/README.md"], "the irregular-timer paragraph (line 143 at the build)",
        lambda: any(all(x in s for x in ("Three runs had irregular cell timers", "403–651 overruns", "0–96 overru", "not identified")) for s in lines("results/lwfc/README.md")),
        tokens=["403", "651", "3", "0", "96"])
    fig("vm_not_hw", "none", "claim", ["results/lwfc/README.md"], "the limits list (lines 281 and 283 at the build)",
        lambda: contains("results/lwfc/README.md", "The guest is a QNX 8.0.0 virtual machine", "**There is no hardware.**"))
    fig("not_certified", "none", "claim", ["docs/SOURCES.md"], "the QNX certification sentence (line 209 at the build)",
        lambda: contains("docs/SOURCES.md", "This project uses the freely licensed QNX SDP 8.0, which is a different product and is not claimed to be certified here."),
        tokens=["8.0"])
    fig("super_never_killed", "none", "figure", ["16 x results/lwfc/shift-f-*/actions.ndjson"], "kind=fault process of every registered fault run",
        lambda: sorted(run_sums()["fault_targets"]), words=["one"])
    fig("one_site_day", "none", "claim", ["results/lwfc/README.md"], "the scope sentence (line 284 at the build)",
        lambda: contains("results/lwfc/README.md", "The registered results cover one site (Transfer Court), two shifts, eight fault cases and 18 runs on one guest on one day."),
        words=["one"])
    fig("fault_runs_4of4", "none", "figure", ["results/lwfc/README.md", "16 x results/lwfc/shift-f-*/check.json"],
        "checks.orders of every fault run; the report says so (line 106 at the build)",
        lambda: contains("results/lwfc/README.md", "Every fault run completed 4 of 4 orders in both batches, the failed batch-1 gw-kill run included.")
        and run_sums()["fault_runs"] == run_sums()["fault_runs_4of4"] == 16)
    fig("door_cycle", "host", "figure", [A + "/plant.ndjson.gz"], "events: door_f sensor and CV2 zone, 246-264 s",
        lambda: [[d["t"], d.get("sensor") or d.get("zone")] for d in (json.loads(s) for s in lines(A + "/plant.ndjson.gz") if '"event"' in s)
                 if d.get("kind") == "event" and d.get("what") in ("cell", "zone") and ((d.get("id") == "door_f" and 246000 <= d["t"] <= 264000) or (d.get("id") == "CV2" and d["t"] in (252400, 257120)))])
    for fid, cutline, rel, n, sub in [
            ("c_grants", ["grants every move", "QNX grants every"], "results/lwfc/README.md", 5, "QNX grants every motion and handling permission"),
            ("c_resmgr", ["resource manager"], "runtime/lwfc/README.md", 244, "writes are parsed"),
            ("c_corridor", ["corridor"], "runtime/lwfc/README.md", 53, "grants the corridor atomically only when every zone in it is free of conflict"),
            ("c_lease_brake", ["brake"], "runtime/lwfc/README.md", 243, "it sends nothing (the plant's lease runs out)"),
            ("c_timeout", ["timeout"], "runtime/lwfc/README.md", 250, "is preceded by `TimerTimeout` on the SEND and REPLY states"),
            ("c_death_pulse", ["procmgr_event_notify", "tells the supervisor", "death pulse"], "runtime/lwfc/README.md", 240, "procmgr_event_notify(PROCMGR_EVENT_PROCESS_DEATH)"),
            ("c_journal_first", ["journal"], "runtime/lwfc/README.md", 241, "every record is written before the reply it covers"),
            ("c_registered_senders", ["registered senders", "roster"], "runtime/lwfc/README.md", 248, "the sender's pid is the one the roster registered for that role"),
            ("c_abilities", ["abilities"], "runtime/lwfc/README.md", 252, "locks its abilities"),
            ("c_not_hard_rt", ["not hard real time"], "results/lwfc/README.md", 281, "Timing is not hard real time"),
            ("c_ai", ["AI-assisted"], "submission/ENTRY.md", 159, "assisted implementation, experiments and documentation"),
            ("c_gate", ["OPEN_LOCKED"], "runtime/lwfc/README.md", 66, "The manager grants it only when the door reports OPEN_LOCKED"),
            ("c_supervised_set", ["QNX supervisor"], "results/lwfc/README.md", 5, "from one supervised QNX process set"),
            ("c_control_room", ["control room"], "submission/ENTRY.md", 40, "the factory control room")]:
        fig(fid, "none", "claim", [rel], (f"contains {sub!r} (line {n} at the build)" if rel in LIVING else f"line {n} contains {sub!r}"),
            (lambda rel=rel, n=n, sub=sub: contains(rel, sub) if rel in LIVING else sub in line(rel, n)),
            words=["one"] if fid in ("c_supervised_set", "c_control_room") else [])
        specs[fid]["phrase"] = cutline
    for fid, rel, n, sub in [
            ("code_resmgr_attach", "runtime/lwfc/lwfc_statusd.cpp", 229, "resmgr_attach(dpp, &rattr, kPaths[k], _FTYPE_ANY, 0, &connect_funcs, &io_funcs, &attrs[k])"),
            ("code_timertimeout", "include/lwfc/qnx/qnx.hpp", 369, "TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_SEND | _NTO_TIMEOUT_REPLY, nullptr, &timeout_ns, nullptr)"),
            ("code_msgsend", "include/lwfc/qnx/qnx.hpp", 375, "long rc = MsgSend(coid_, msg, bytes, reply, reply_bytes);"),
            ("code_pulse_init", "include/lwfc/qnx/qnx.hpp", 281, "SIGEV_PULSE_INIT"),
            ("code_timer_create", "include/lwfc/qnx/qnx.hpp", 282, "timer_create(CLOCK_MONOTONIC"),
            ("code_name_attach", "include/lwfc/qnx/qnx.hpp", 248, "name_attach"),
            ("code_name_open", "include/lwfc/qnx/qnx.hpp", 346, "name_open"),
            ("code_slog2", "include/lwfc/qnx/qnx.hpp", 115, "slog2_register"),
            ("code_death_notify", "runtime/lwfc/lwfc_super.cpp", 168, "procmgr_event_notify(PROCMGR_EVENT_PROCESS_DEATH"),
            ("code_ability", "runtime/lwfc/lwfc_super.cpp", 186, "procmgr_ability"),
            ("code_spawn", "runtime/lwfc/lwfc_super.cpp", 275, "posix_spawn"),
            ("code_fdatasync", "runtime/lwfc/lwfc_traffic.cpp", 126, "fdatasync")]:
        fig(fid, "none", "reference", [rel], f"line {n} contains {sub!r}", (lambda rel=rel, n=n, sub=sub: sub in line(rel, n)))
        specs[fid]["code"] = [rel, n, sub]
    for fid, phrases in {"sysproc_doc": ["network stack", "microkernel", "ordinary process"], "vm_not_hw": ["virtual machine", "not hardware", "no hardware", "kinematic"],
                         "no_policy": ["security policy"], "not_certified": ["certification"], "fault_runs_4of4": ["in every registered fault"],
                         "super_never_killed": ["never killed"], "one_site_day": ["one site"], "scout_launch": ["post_start.custom"],
                         "fault_list": ["forged frames"], "sum_orders": ["every order"], "gwkill_b1_verdict": ["gw-kill FAIL"], "door_cycle": ["door_f"], "t175000": ["orders"]}.items():
        specs[fid]["phrase"] = phrases
    return specs


def observe(spec):
    value = spec["observe"]()
    if isinstance(value, float):
        value = round(value, 3)
    return json.loads(json.dumps(value, default=sorted))


def source_digests(spec):
    out = {}
    for s in spec["sources"]:
        if s.startswith(("18 x", "16 x")):
            files = run_sums()["files"]
            pick = [f for f in files if f.endswith("check.json")] if "check.json" in s else [f for f in files if f.endswith("actions.ndjson")]
            for f in pick:
                out[f] = digest(ROOT / f)
        else:
            out[s] = digest(ROOT / s)
    return out


def figures_table(check_against=True):
    """Evaluate every figure from its files; compare with results/lwfc/film/figures.json when it exists."""
    specs = figure_specs()
    rows = []
    for fid, spec in specs.items():
        rows.append(dict(id=fid, clock=spec["clock"], kind=spec["kind"], sources=spec["sources"], locator=spec["locator"],
                         tokens=spec["tokens"], words=spec["words"], rounding=spec["rounding"], observed=observe(spec)))
    if check_against:
        recorded = {r["id"]: r for r in json.loads((ROOT / FIGURES).read_bytes())["figures"]}
        need(set(recorded) == set(specs), "figures.json lists other figures: " + str(sorted(set(recorded) ^ set(specs))))
        for r in rows:
            e = recorded[r["id"]]
            need(e["expect"] == r["observed"], f"figure {r['id']}: {e['source_text'] if 'source_text' in e else e['locator']} now reads {r['observed']!r}, "
                                               f"figures.json expects {e['expect']!r}")
            for k in ("clock", "kind", "tokens", "words"):
                need(e[k] == r[k], f"figure {r['id']}: {k} differs from figures.json")
            r["expect"] = e["expect"]
            r["display"] = e["display"]
    return specs, rows


# ---- the timeline -------------------------------------------------------------------------------------------------------
def T(s, style="body", figs=(), clock="none", refs=(), code=None, verbatim=None, color=None, size=None, phrases=()):
    """One drawn text: its figures, clock and the file lines it cites (refs: [file, first, last])."""
    return dict(text=s, style=style, figs=list(figs), clock=clock, refs=[list(r) for r in refs], code=code, verbatim=verbatim,
                color=color, size=size, phrases=list(phrases))


def chip(x, y, w, label, items, accent="qnx", clock="none", anchor="top", figs=()):
    return dict(op="chip", x=x, y=y, w=w, label=T(label, "label", figs=figs, clock=clock), items=items, accent=accent, anchor=anchor)


def layer(name, t, ops, fade=0.3, full=False, zoom=None):
    return dict(kind="card", name=name, t=list(t), ops=ops, fade=fade, full=full, zoom=zoom)


def take(tid, clip, t, zoom=None):
    return dict(kind="take", take=tid, clip=clip, t=list(t), zoom=zoom)


def cut(cid, start, end, title, chapter, tag, narration, voice, layers, spoken_figs=(), spoken_clock="none", factor=None, takes_factor=None):
    return dict(id=cid, start=start, end=end, title=title, chapter=chapter, tag=tag, narration=narration, voice=voice,
                layers=layers, spoken_figs=list(spoken_figs), spoken_clock=spoken_clock, factor=factor)


def variant_s7():
    """S7-A needs the dated docs/SOURCES.md section; without it the edit builds S7-B."""
    return "A" if figure_specs()["sysproc_doc"]["observe"]() else "B"


def timeline():
    A = "shift-a-20261201t124203z"
    K = "shift-f-traffic-kill-20261201t130124z"
    FG = "shift-f-forged-20261201t131342z"
    s7 = variant_s7()
    cuts = []
    # S1 ------------------------------------------------------------------------------------------------------------------
    cuts.append(cut("S1", 0, 8, "LoadWise Factory Control · decided on QNX 8.0", "Decided on QNX 8.0",
        f"QNX 8.0.0 GUEST OUTPUT · RECORDED · registered run {A} (batch 2) · pidin info, taken before the shift",
        "LoadWise Factory Control: seven processes on QNX 8, recorded on a virtual machine.", (0.5, 7.35), [
            take("T01-identity", "term", (0, 8)),
            layer("proof", (0, 8), [
                chip(56, 200, 1144, "QNX 8.0.0 / x86_64 guest", [
                    T("virtual machine, not hardware", "body-l", figs=["vm_not_hw"], size=38),
                    T("ELFs built for gcc_ntox86_64 (gcc 12.2.0)", "body", figs=["qnx_build"], size=31),
                    T("5 of 5 ELF SHA-256 equal after read-back from the guest and to plan.json", "body", figs=["elf_roundtrip"], size=31)], accent="qnx", figs=["identity"]),
                dict(op="text", x=60, y=0, w=1140, anchor_take=["T01-identity", "term", 18],
                     item=T("[2 processor lines not shown]", "mono", figs=["pidin_processors"], color=(178, 193, 198))),
                chip(1250, 200, 620, "host runner record", [
                    T("read back from the guest, hashed on the host", "small"),
                    T("lwfc_super    2f550787", "mono-l", figs=["elf_prefixes"], size=30),
                    T("lwfc_traffic  57f3b89d", "mono-l", figs=["elf_prefixes"], size=30),
                    T("lwfc_cell     f5438faa", "mono-l", figs=["elf_prefixes"], size=30),
                    T("lwfc_gw       41a4bd6b", "mono-l", figs=["elf_prefixes"], size=30),
                    T("lwfc_statusd  3f35cff1", "mono-l", figs=["elf_prefixes"], size=30)], accent="host")], fade=0)],
        spoken_figs=["seven_processes", "identity"], factor="held"))
    # S2 ------------------------------------------------------------------------------------------------------------------
    cuts.append(cut("S2", 8, 21, "When their software fails, what should the floor do?", "The floor",
        f"HOST KINEMATIC PLANT UNDER QNX DECISIONS · replay 5x · registered run {A} (batch 2) · plant time = host clock · 100 ms samples",
        "Over a hundred thousand transport and logistics robots were sold in 2025. When their software fails, what should the floor do? Here, QNX grants every move.",
        (8.3, 12.55), [
            take("T02-floor", "desk", (0, 13)),
            layer("impact", (0, 6), [chip(282, 150, 820, "IFR, as recorded in docs/SOURCES.md", [
                T("117,500 professional service robots for transportation and logistics were sold in 2025", "body-l", figs=["ifr_117500"])], accent="check")])],
        spoken_figs=["ifr_117500", "c_grants"], factor="replay 5x"))
    # S3 ------------------------------------------------------------------------------------------------------------------
    cuts.append(cut("S3", 21, 32, "Orders in plain text", "Orders and leases",
        f"QNX 8.0.0 GUEST OUTPUT · RECORDED · lwfc_traffic OP lines, super.ndjson l.24-30 · slowed 2x · registered run {A}",
        "Orders arrive as plain text in a QNX device file; here they are scripted. A resource manager passes each line to the traffic manager.",
        (21.3, 10.55), [
            take("T03-orders", "filters", (0, 11)), take("T03-orders", "feed", (0, 11)),
            layer("footnote", (0, 11), [chip(970, 700, 900, "scripted operator lines", [
                T("Lines scripted in results/lwfc/shift-a.json; the host runner writes each into /dev/lwfc/control from a guest shell", "small"),
                T("16 of 16 accepted (check.json)", "body", figs=["ops_accepted"])], accent="host")]),
            layer("flow", (4, 11), [
                dict(op="flow", x=970, y=40, w=900, boxes=[
                    T("/dev/lwfc/control", "mono-l"),
                    T("lwfc_statusd · resource manager · pid 9748515 · RR10", "body", figs=["statusd_pid", "c_resmgr"]),
                    T("lwfc_traffic · pid 9748510 · RR22", "body", figs=["traffic_pid_a"])],
                    arrows=[T("write", "label"), T("MsgSend", "label")]),
                chip(970, 470, 900, "lwfc_statusd.cpp:229", [
                    T("resmgr_attach(dpp, &rattr, kPaths[k], _FTYPE_ANY, 0, &connect_funcs, &io_funcs, &attrs[k])", "mono",
                      figs=["code_resmgr_attach"])], accent="neutral",
                     figs=["code_resmgr_attach"])])],
        spoken_figs=["c_resmgr"], factor="slowed 2x"))
    # S4 ------------------------------------------------------------------------------------------------------------------
    cuts.append(cut("S4", 32, 43, "Every move is a lease", "Orders and leases",
        "QNX DECISIONS, RECORDED · D GRANT / D PERMIT, journal l.573-800 · guest CLOCK_MONOTONIC 2,829,694-2,831,893 ms · slowed 2.5x",
        "Traffic leases each vehicle a corridor no one else may enter. Each go-ahead lasts 300 milliseconds; without the next one, the vehicle brakes.",
        (32.3, 10.55), [
            take("T04-leases", "map", (0, 11)), take("T04-leases", "now", (0, 11)), take("T04-leases", "feed", (0, 11)),
            layer("lease", (1.5, 11), [dict(op="callout", x=60, y=40, w=560, mark=["T04-leases", "FL1"], item=T(
                "Lease = a corridor of aisle zones no other vehicle may hold + a GO valid for 300 ms", "body", figs=["lease_300ms", "c_corridor"], clock="host"))]),
            layer("footnote", (5, 11), [chip(1000, 838, 744, "independent checker", [
                T("0 lease, permit, interlock or separation violations in all 18 registered runs (check.json)", "small", figs=["sum_violations", "sum_runs"])],
                accent="check")])],
        spoken_figs=["lease_300ms", "c_corridor", "c_lease_brake"], spoken_clock="host", factor="slowed 2.5x"))
    # S5 ------------------------------------------------------------------------------------------------------------------
    cuts.append(cut("S5", 43, 57, "Emergency stop", "Emergency stop",
        f"HOST RUNNER COMMAND + QNX DECISIONS, RECORDED · registered run {A} · slowed 16x · 100 ms plant samples, not interpolated",
        "Mid-shift, ESTOP goes into the control file. QNX journals it first, then sets all five permits to STOP. At rest within 0.7 seconds; the limit, 1.5.",
        (43.3, 13.55), [
            take("T05-estop", "map", (0, 14)), take("T05-estop", "clock", (0, 14)), take("T05-estop", "feed", (0, 14)),
            layer("proof", (6, 14), [dict(op="stack", x=1000, y=964, w=896, gap=10, anchor="bottom", items=[
                chip(0, 0, 0, "HOST CLOCK (plant time)", [
                    T("ESTOP sent 131.001 s -> fleet at rest <= 699.092 ms later · limit 1,500 ms · 245 replies checked, 0 violations (check.json)", "body",
                      figs=["estop_sent", "estop_rest", "estop_limit", "estop_replies"], clock="host")], accent="host", clock="host"),
                chip(0, 0, 0, "GUEST CLOCK_MONOTONIC", [
                    T("W ESTOP at 2,955,715 ms; STOP for CV1, CV2, FL1, FL2, SC1 (journal l.12985-12990)", "body", figs=["w_estop"], clock="guest",
                      refs=[[J_A, 12985, 12990]])], accent="qnx", clock="guest"),
                chip(0, 0, 0, "HOST RUNNER", [
                    T("ESTOP line scripted at 131,000 ms (shift-a.json) · journal rows shown at the host's later bound", "small", figs=["ops_scripted"], clock="host")],
                    accent="host", clock="host")])])],
        spoken_figs=["stop_count", "estop_rest", "estop_limit", "c_journal_first"], spoken_clock="host", factor="slowed 16x"))
    # S6 ------------------------------------------------------------------------------------------------------------------
    cuts.append(cut("S6", 57, 68, "Ask QNX directly", "Emergency stop",
        "QNX 8.0.0 GUEST OUTPUT · RECORDED · cat /dev/lwfc/* through lwfc_statusd · tables CONTROLLER-REPORTED (guest ClockCycles; never used by the checker)",
        "Ask QNX directly: all five at STOP. Its fifty-millisecond traffic timer reports no overruns; the door cell's reports two.",
        (57.3, 10.55), [
            take("T06-dev-terminal", "term", (0, 11)),
            layer("chips", (5, 11), [dict(op="stack", x=1100, y=12, w=790, gap=12, items=[
                chip(0, 0, 0, "CONTROLLER-REPORTED · guest ClockCycles", [
                    T("lwfc_traffic 50 ms pulse timer: 2,658 ticks · p95 53.830 ms · max 56.654 ms · 0 overruns", "body", figs=["period_traffic"], clock="guest-cycles")],
                    accent="ctrl", clock="guest-cycles"),
                chip(0, 0, 0, "CONTROLLER-REPORTED · guest ClockCycles", [
                    T("door cell 20 ms timer: 6,641 ticks · max 30.404 ms · 2 overruns", "body", figs=["period_door"], clock="guest-cycles"),
                    T("(overrun = interval > 1.5 periods)", "small", figs=["overrun_def"])], accent="ctrl", clock="guest-cycles"),
                chip(0, 0, 0, "CONTROLLER-REPORTED · guest ClockCycles", [
                    T("MsgSend lwfc_gw -> lwfc_traffic: 6,721 sent · 6,721 replied · 0 timeouts · p50 30 us · p95 182 us", "body", figs=["ipc_gw_traffic"],
                      clock="guest-cycles")], accent="ctrl", clock="guest-cycles"),
                chip(0, 0, 0, "include/lwfc/qnx/qnx.hpp:281-282", [
                    T("SIGEV_PULSE_INIT + timer_create(CLOCK_MONOTONIC, ...)", "mono", figs=["code_pulse_init", "code_timer_create"])],
                    accent="neutral", figs=["code_pulse_init", "code_timer_create"])])]),
            layer("rows", (0, 4.5), [chip(1100, 12, 790, "QNX 8.0.0 GUEST OUTPUT", [
                T("all five vehicles at STOP - ESTOP, read through the lwfc_statusd resource manager", "body", figs=["fleet_stop", "c_resmgr"])], accent="qnx")])],
        spoken_figs=["fleet_stop", "period_traffic", "period_door"], spoken_clock="guest-cycles", factor="held"))
    # S7 ------------------------------------------------------------------------------------------------------------------
    if s7 == "A":
        narration7 = "On QNX, even the network stack is an ordinary process. Ours are seven more, each at a fixed priority."
        roles = [layer("procnto", (0.2, 9), [chip(1100, 12, 790, "QNX 8.0 documentation (docs/SOURCES.md)", [
                     T("procnto-smp-instr · microkernel + process manager (pid 1)", "body", figs=["pidin_procnto", "sysproc_doc"])], accent="neutral")]),
                 layer("iosock", (2.9, 9), [chip(1100, 190, 790, "QNX 8.0 documentation (docs/SOURCES.md)", [
                     T("io-sock · the QNX networking stack, an ordinary process (21r)", "body", figs=["pidin_iosock", "sysproc_doc"])], accent="neutral")])]
        title7, spoken7 = "One microkernel, many processes", ["seven_processes", "sysproc_doc"]
    else:
        narration7 = "Here are ours: seven processes, each at a fixed priority, beside the system's own."
        roles, title7, spoken7 = [], "One microkernel, many processes", ["seven_processes"]
    cuts.append(cut("S7", 68, 77, title7, "Why QNX", "QNX 8.0.0 GUEST OUTPUT · RECORDED · pidin in snapshot-t132500.txt · scripted scroll",
        narration7, (68.3, 8.55), [
            take("T07-pidin", "term", (0, 9)), *roles,
            layer("ours", (6.0, 9), [chip(1100, 368, 790, "ours (SCHED_RR)", [
                T("lwfc_super 30r · lwfc_traffic 22r · lwfc_cell 20r 20r 18r · lwfc_gw 15r · lwfc_statusd 10r", "body", figs=["pidin_lwfc"]),
                T("7 processes, 10 thread rows", "body", figs=["pidin_lwfc", "seven_processes"])], accent="qnx")])],
        spoken_figs=spoken7, factor="held"))
    cuts[-1]["title_figs"] = ["pidin_procnto"]
    # S8 ------------------------------------------------------------------------------------------------------------------
    cuts.append(cut("S8", 77, 84, "Native message passing", "Why QNX",
        "DIAGRAM · drawn from runtime/lwfc/README.md l.238-252 and the cited source lines; not output",
        "Inside, they talk through native message passing, and every send carries a timeout.", (77.3, 6.55), [
            layer("mechanism", (0, 7), [dict(op="mechanism")], fade=0, full=True, zoom=[1.0, 1.04])],
        spoken_figs=["c_timeout"], factor=None))
    # S9 ------------------------------------------------------------------------------------------------------------------
    cuts.append(cut("S9", 84, 90, "Kill the traffic manager", "Kill the traffic manager",
        f"HOST RUNNER COMMAND + HOST KINEMATIC PLANT · registered run {K} (batch 2) · slowed 5x",
        "Now, kill the traffic manager outright: the process that plans every route.", (84.3, 5.55), [
            take("T08-kill-a", "map", (0, 6)), take("T08-kill-a", "feed", (0, 6)),
            layer("kill", (1.0, 6), [chip(40, 40, 900, "HOST RUNNER COMMAND", [
                T("kill -9 13328414 · sent by the host runner over SSH at 25.012 s (host clock) · trigger: any vehicle moving, 25.000 s", "body",
                  figs=["kill_sent", "kill_trigger"], clock="host")], accent="alert", clock="host")])],
        factor="slowed 5x"))
    # S10 -----------------------------------------------------------------------------------------------------------------
    cuts.append(cut("S10", 90, 99, "The rest keeps running", "Kill the traffic manager",
        "QNX 8.0.0 GUEST OUTPUT + HOST PLANT · super.ndjson l.45-49 · slowed 20x · 100 ms plant samples",
        "QNX tells the supervisor. The others keep running, but no lease is renewed, so the moving carrier brakes.", (90.3, 8.55), [
            take("T09-kill-b", "map", (0, 9)), take("T09-kill-b", "feed", (0, 9)), take("T09-kill-b", "cv2", (0, 9)),
            layer("braked", (2.0, 9), [chip(1452, 720, 440, "host plant", [T("no reply -> lease runs out -> BRAKED", "body", figs=["c_lease_brake"])],
                                            accent="host")]),
            layer("death", (0.5, 9), [dict(op="pulse", x=40, y=740, w=930, items=[
                T("procnto (process manager)", "body"), T("death pulse", "label"), T("lwfc_super", "body")],
                code=T("procmgr_event_notify(PROCMGR_EVENT_PROCESS_DEATH, ...) · lwfc_super.cpp:168", "mono", figs=["code_death_notify", "c_death_pulse"]))])],
        spoken_figs=["c_death_pulse", "c_lease_brake"], factor="slowed 20x"))
    cuts[-1]["tag_refs"] = [[RUN_K + "/controller/super.ndjson", 45, 49]]
    cuts[-1]["tag_figs"] = ["super_lines_45_49", "plant_samples"]
    # S11 -----------------------------------------------------------------------------------------------------------------
    cuts.append(cut("S11", 99, 108, "Respawned in 585 ms, guest clock", "Kill the traffic manager",
        "QNX 8.0.0 GUEST OUTPUT · RECORDED · super.ndjson l.50-57 · journal l.2540 · slowed 32x",
        "On the guest's clock, a new traffic manager is ready 585 milliseconds after the death, its journal recovered.", (99.3, 8.55), [
            take("T10-kill-c", "feed", (0, 9)), take("T10-kill-c", "procs", (0, 9)),
            layer("clock", (2.0, 9), [chip(900, 300, 990, "GUEST CLOCK_MONOTONIC", [
                T("DEATH 4,011,278 -> SPAWN 4,011,855 -> READY 4,011,863 ms = 585 ms (577 to SPAWN)", "body-l",
                  figs=["death_line", "spawn_ready", "death_to_ready"], clock="guest"),
                T("recovered_lines=2539 · incarnation=2", "mono-l", figs=["spawn_ready"], clock="guest")], accent="qnx", clock="guest")])],
        spoken_figs=["death_to_ready", "c_journal_first"], spoken_clock="guest", factor="slowed 32x"))
    cuts[-1]["title_figs"] = ["death_to_ready"]
    cuts[-1]["title_clock"] = "guest"
    cuts[-1]["tag_refs"] = [[RUN_K + "/controller/super.ndjson", 50, 57], [J_K, 2540, 2540]]
    cuts[-1]["tag_figs"] = ["super_lines_50_57", "w_boot"]
    # S12 -----------------------------------------------------------------------------------------------------------------
    two_clock = [
        chip(0, 0, 0, "HOST CLOCK (plant time) · check.json", [
            T("kill sent 25.012 s · fleet at rest <= 1,088.008 ms later (limit 2,500) · moving again <= 1,385.918 ms after the kill was acknowledged (limit 15,000)",
              "body", figs=["kill_sent", "kill_rest", "kill_resume"], clock="host")], accent="host", clock="host"),
        chip(0, 0, 0, "GUEST CLOCK_MONOTONIC", [T("DEATH -> READY 585 ms (super.ndjson)", "body", figs=["death_to_ready"], clock="guest")], accent="qnx", clock="guest"),
        dict(op="note", item=T("The two clocks are never subtracted from each other.", "small"))]
    cuts.append(cut("S12", 108, 117, "Back to work", "Kill the traffic manager",
        "HOST PLANT + INDEPENDENT CHECKER (host clock), then QNX 8.0.0 GUEST OUTPUT · snapshot-t175000.txt, the first after the kill",
        "On the host clock: at rest within 1.1 seconds, moving again within 1.4. All four orders finished.", (108.3, 8.55), [
            take("T11-kill-d", "map", (0, 6)), take("T11-kill-d", "cv2", (0, 6)), take("T11-kill-d", "term", (6, 9)),
            layer("clocks", (0.5, 6), [dict(op="stack", x=1000, y=290, w=890, gap=12, items=two_clock)]),
            layer("term", (6, 9), [dict(op="stack", x=1100, y=12, w=790, gap=12, items=[
                chip(0, 0, 0, "INDEPENDENT CHECKER (check.json)", [
                    T("4 of 4 orders · 17,724 journal lines in 2 incarnations replayed bit for bit, 0 mismatches", "body", figs=["kill_orders_replay", "t175000"])],
                    accent="check"), *two_clock])], fade=0)],
        spoken_figs=["kill_rest", "kill_resume", "kill_orders_replay"], spoken_clock="host", factor="slowed 8x"))
    # S13 -----------------------------------------------------------------------------------------------------------------
    cuts.append(cut("S13", 117, 129, "Security: locked abilities, registered senders (partial)", "Security and startup",
        f"QNX 8.0.0 GUEST OUTPUT · slog2info, guest wall clock (shown only) · registered run {K}, then INDEPENDENT CHECKER · registered run {FG}",
        "Each process locks away the root abilities it does not need, and answers only registered senders. Seven forged network frames got no reply.",
        (117.3, 11.55), [
            take("T12-slog2", "term", (0, 7)),
            layer("chips", (1.0, 7), [dict(op="stack", x=1100, y=12, w=790, gap=12, items=[
                chip(0, 0, 0, "QNX 8.0.0 GUEST OUTPUT · super.ndjson", [
                    T("lwfc_super denies and locks 23 root abilities; each READY says abilities=root_locked", "body", figs=["lockdown", "ready_root_locked", "c_abilities"],
                      clock="guest")], accent="qnx", clock="guest"),
                chip(0, 0, 0, "GUEST CLOCK_MONOTONIC", [
                    T("Fail closed: the new lwfc_traffic refused even the gateway (pid 13328418) until lwfc_super's roster arrived, 98 ms after READY (guest clock)",
                      "body", figs=["slog_refused_gw", "roster_after_ready", "c_registered_senders"], clock="guest")], accent="qnx", clock="guest")])]),
            layer("policy", (1.0, 12), [chip(1100, 820, 790, "status", [T("QNX security policy: not enforced yet", "body-l", figs=["no_policy"])], accent="alert")]),
            layer("forged", (7, 12), [dict(op="forged", run=FG, items=[
                T(f"registered run {FG} (batch 2) · INDEPENDENT CHECKER", "label", figs=["batch_f"]),
                T("7 forged frames -> 0 replies", "head", figs=["forged"], clock="host"),
                T("0 second replies to a replayed sequence number · 0 datagrams on the forged socket (host checker)", "card", figs=["forged"], clock="host"),
                T("drop counters FOREIGN_SENDER, FRAMING, RANGE, SEQUENCE, UNKNOWN_RUN, UNPAIRED, WRONG_DIRECTION: 1 each (CONTROLLER-REPORTED)", "card",
                  figs=["forged_counters"], clock="guest")])], full=True)],
        spoken_figs=["forged", "c_abilities", "c_registered_senders"], spoken_clock="host", factor="held"))
    # S14 -----------------------------------------------------------------------------------------------------------------
    cuts.append(cut("S14", 129, 134, "Startup customization, separate image", "Security and startup",
        "SEPARATE QNX 8.0.0 IMAGE · scout study, 2026-11-24 · first session after boot, recorded · LWFC itself is started over SSH",
        "A separate boot image starts a status service at startup.", (129.3, 4.55), [
            layer("scout", (0, 5), [dict(op="terminal", x=120, y=150, w=1680, lines=[
                T(line(SCOUT, 14), "term", verbatim=[SCOUT, 14]), T(line(SCOUT, 15), "term", verbatim=[SCOUT, 15]),
                T(line(SCOUT, 16), "term", verbatim=[SCOUT, 16]), T("...", "term"), T(line(SCOUT, 38), "term", verbatim=[SCOUT, 38], clock="guest-wall")],
                head=T("results/scout-boot/no-policy/guest.txt.gz · l.14-16 and l.38 · guest wall clock shown, not used", "small",
                       refs=[[SCOUT, 14, 16], [SCOUT, 38, 38]]),
                foot=T("from runtime/image/post_start.custom, built into the image with mkqnximage", "body", figs=["scout_launch"]))], full=True)],
        factor=None))
    cuts[-1]["tag_figs"] = ["scout_date", "identity"]
    # S15 -----------------------------------------------------------------------------------------------------------------
    totals = [
        T("Registered plan: results/lwfc/plan.json, 2026-12-01T12:02:11Z, before the first run", "card", figs=["plan_registered"], clock="utc"),
        T("Batch 2: 9 of 9 PASS", "card-l", figs=["batches"]),
        T("Batch 1: 8 of 9 PASS · gw-kill FAIL: 894 ms counted against a 500 ms limit, 5 replies before READY: a tie on the runner's 15.625 ms host-clock tick · kept as recorded",
          "card-l", figs=["batches", "gwkill_b1_fail", "tick_15625"], clock="host"),
        T("All 18 runs: 88 of 88 orders · 402,383 journal lines replayed bit for bit, 0 mismatches · 203,665 wire replies equal the journal · "
          "0 lease, permit, interlock or separation violations", "card", figs=["sum_runs", "sum_orders", "sum_replay", "sum_wire", "sum_violations"]),
        T("Faults: kill -9 of the door cell, the traffic manager and the gateway · 2 s SIGSTOP · 1 s observation loss · door obstruction · 7 forged frames",
          "card", figs=["fault_list"]),
        T("Batch 2's runner added a finer host-clock record (commit 20e7fbd); shifts, fault matrix and ELFs were the same · Built with AI-assisted "
          "implementation, experiments and documentation; no verdict comes from AI or from the controller", "small", figs=["batches", "runner_20e7fbd", "c_ai"])]
    cuts.append(cut("S15", 134, 150, "Checked independently, failure included", "Independent check",
        "INDEPENDENT CHECKER (host) · runtime/lwfc/check_lwfc.py · 18 x check.json · plan registered before the runs",
        "A separate checker rebuilt eighteen registered runs from raw files: every order done, over four hundred thousand journal lines replayed, "
        "zero mismatches. Batch one had one failure, on a coarse host clock. We kept it.", (134.3, 15.55), [
            take("T13-check", "check", (0, 6), zoom=[1.0, 1.03]),
            layer("totals", (6, 16), [dict(op="totals", items=totals, reveal=[0.0, 1.2, 2.4, 3.6, 4.8, 6.0])], fade=0.3, full=True)],
        spoken_figs=["sum_runs", "sum_orders", "sum_replay", "batches"], factor="held"))
    cuts[-1]["tag_figs"] = ["sum_runs"]
    # S16 -----------------------------------------------------------------------------------------------------------------
    cuts.append(cut("S16", 150, 159, "Limits", "Limits", "LIMITS · results/lwfc/README.md l.143, l.279-292 · docs/SOURCES.md l.209",
        "Limits: a virtual machine and a simulated floor, no hardware, and not hard real time.", (150.3, 8.55), [
            layer("limits", (0, 9), [dict(op="limits", items=[
                T("QNX 8.0.0 on an x86_64 virtual machine on a PC: not hardware · QNX SDP 8.0, no safety certification claimed", "card", figs=["identity", "vm_not_hw", "not_certified"]),
                T("Vehicles, door, lift, conveyor: a host kinematic model, not physics", "card", figs=["vm_not_hw"]),
                T("Not hard real time: cell timers overran 403-651 times per cell in 3 of 18 runs (cause not identified), 0-96 times in every other run",
                  "card", figs=["c_not_hard_rt", "overrun_paragraph", "sum_runs"], clock="guest-cycles"),
                T("Each fault run injected one fault case; lwfc_super itself was never killed · one site, one guest, one day", "card",
                  figs=["super_never_killed", "one_site_day"]),
                T("No QNX security policy enforced yet · the batch-1 gw-kill FAIL stands", "card", figs=["no_policy", "gwkill_b1_verdict"])])], fade=0, full=True)],
        spoken_figs=["vm_not_hw", "c_not_hard_rt"], factor=None))
    cuts[-1]["tag_refs"] = [["results/lwfc/README.md", 143, 143], ["results/lwfc/README.md", 279, 292], ["docs/SOURCES.md", 209, 209]]
    # S17 -----------------------------------------------------------------------------------------------------------------
    cuts.append(cut("S17", 159, 170, "LoadWise", "LoadWise",
        f"HOST KINEMATIC PLANT UNDER QNX DECISIONS · door_f opens on QNX's demand; CV2 crosses ef_gate once it is open · replay 2x · registered run {A}",
        "As a product, LoadWise would be one control room and one QNX supervisor per floor. In every registered fault, the orders finished.",
        (159.3, 9.7), [
            take("T14-door", "map", (0, 7)), take("T14-door", "clock", (0, 7)), take("T14-door", "rate", (0, 7)),
            layer("note", (0.5, 7), [chip(960, 110, 930, "runtime/lwfc/README.md", [
                T("a gate corridor is granted only when door_f reports OPEN_LOCKED", "body-l", figs=["c_gate"])], accent="qnx")]),
            layer("end", (7, 11), [dict(op="end", items=[
                T("LoadWise Factory Control · QNX 8.0", "head"),
                T("Registered runs, raw QNX output and the checker: results/lwfc/", "card"),
                T("Replay: submission/Factory-Control.html · Control room: submission/Fleet-Orders.html", "card"),
                T("Every figure in this film is bound to its file in LoadWise-Factory-Control.json", "card"),
                T("Voice: synthesized · Music: original synthesized rhythm · MIT License", "small")])], full=True)],
        spoken_figs=["c_supervised_set", "c_control_room", "fault_runs_4of4"], factor="replay 2x"))
    cuts[-1]["tag_figs"] = ["door_cycle"]
    return cuts


def speech_of(narration):
    out = narration
    for a, b in sorted(SPELLING, key=lambda p: -len(p[0])):
        out = re.sub(r"(?<![\w.])" + re.escape(a) + r"(?![\w])", b, out)
    return out


def display_of(speech):
    out = speech
    for a, b in sorted(SPELLING, key=lambda p: -len(p[1])):
        out = out.replace(b, a)
    return out


# ---- text checks --------------------------------------------------------------------------------------------------------
def walk_texts(ops):
    """Every drawn text of a list of ops, in order."""
    for op in ops:
        kind = op.get("op")
        if kind == "chip":
            yield op["label"]
            yield from op["items"]
        elif kind == "stack":
            yield from walk_texts(op["items"])
        elif kind == "note":
            yield op["item"]
        elif kind in ("text", "callout"):
            yield op["item"]
        elif kind == "flow":
            yield from op["boxes"]
            yield from op["arrows"]
        elif kind == "pulse":
            yield from op["items"]
            yield op["code"]
        elif kind in ("forged", "totals", "limits", "end"):
            yield from op["items"]
        elif kind == "terminal":
            yield op["head"]
            yield from op["lines"]
            yield op["foot"]
        elif kind == "mechanism":
            yield from mechanism_texts()


def mechanism_texts():
    """The S8 card: process boxes, arrows and verbatim code; every label carries its file:line."""
    q = "include/lwfc/qnx/qnx.hpp"
    return [
        T("procnto · microkernel + process manager", "body"),
        T("lwfc_super · RR30", "body-l", figs=["spawn_prio"]),
        T("lwfc_traffic · RR22", "body-l", figs=["spawn_prio"]),
        T("lwfc_cell door_f · RR20", "body", figs=["spawn_prio"]), T("lwfc_cell lift_w · RR20", "body", figs=["spawn_prio"]),
        T("lwfc_cell conveyor_b · RR18", "body", figs=["spawn_prio"]),
        T("lwfc_gw · RR15", "body", figs=["spawn_prio"]), T("lwfc_statusd · RR10", "body", figs=["spawn_prio"]),
        T("host kinematic plant", "body"), T("UDP", "label"),
        T("death pulse: procmgr_event_notify", "label", figs=["c_death_pulse"]),
        T("posix_spawn (SCHED_RR)", "label", figs=["code_spawn"]),
        T("MsgSend + TimerTimeout 10 ms", "label", figs=["timeout_values", "c_timeout"]),
        T("MsgSend + TimerTimeout 10 ms", "label", figs=["timeout_values", "c_timeout"]),
        T("MsgSend + TimerTimeout 50 ms", "label", figs=["timeout_values", "c_timeout"]),
        T("SIGEV_PULSE on CLOCK_MONOTONIC: traffic 50 ms, cells 20 ms", "small", figs=["timer_periods"]),
        T("journal: fdatasync before the reply", "small", figs=["c_journal_first", "code_fdatasync"]),
        T("qnx.hpp:369", "label", figs=["code_timertimeout"]),
        T("TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_SEND | _NTO_TIMEOUT_REPLY, nullptr, &timeout_ns, nullptr)", "mono", figs=["code_timertimeout"]),
        T("qnx.hpp:375", "label", figs=["code_msgsend"]),
        T("long rc = MsgSend(coid_, msg, bytes, reply, reply_bytes);", "mono", figs=["code_msgsend"]),
        T("name_attach qnx.hpp:248 · name_open :346 · slog2_register :115", "small", figs=["code_name_attach", "code_name_open", "code_slog2"]),
        T("procmgr_event_notify lwfc_super.cpp:168 · procmgr_ability :186 · posix_spawn :275", "small", figs=["code_death_notify", "code_ability", "code_spawn"]),
        T("resmgr_attach lwfc_statusd.cpp:229 · fdatasync lwfc_traffic.cpp:126", "small", figs=["code_resmgr_attach", "code_fdatasync"])]


IDENTIFIERS = [
    (re.compile(r"shift-[af](?:-[a-z]+(?:-[a-z]+)*)?-\d{8}t\d{6}z"), "run"),
    (re.compile(r"\bl\.\d+(?:-\d+)?"), "line"),
    (re.compile(r"[\w./-]+\.(?:cpp|hpp|py|md|json|mjs):\d+(?:-\d+)?"), "code-ref"),
    (re.compile(r"(?<= ):\d+\b"), "code-ref"),
    (re.compile(r"snapshot-t\d+\.txt"), "file"),
    (re.compile(r"\b(?:CV|FL|SC)[12]\b"), "vehicle"),
    (re.compile(r"\bLWFC1\b|\bLWJ1\b|\bslog2\w*|\bx86_64\b|\bX86_64\b|gcc_ntox86_64|SHA-256|\bp(?:50|95)\b"), "label"),
    (re.compile(r"QNX (?:SDP )?8(?:\.0(?:\.0)?)?(?![.\d])|\bSDP 8\.0\b"), "release"),
    (re.compile(r"\b(?:replay|slowed) \d+(?:\.\d+)?x\b"), "factor"),
]
NUMERIC = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z|\d{4}-\d{2}-\d{2}|\b(?=[0-9a-f]*[a-f])(?=[0-9a-f]*\d)[0-9a-f]{7,64}\b"
                     r"|\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?")
WORDS = re.compile(r"(?i)\b(?:" + "|".join(NUMBER_WORDS) + r")\b")
TAG_CLOCK = {"host": r"host|plant", "guest": r"CLOCK_MONOTONIC|guest|GUEST|journal|super\.ndjson", "guest-cycles": r"ClockCycles",
             "guest-wall": r"wall clock", "utc": r"UTC|\d{4}-\d{2}-\d{2}"}


def spans(pattern, s):
    return [(m.start(), m.end()) for m in pattern.finditer(s)]


def covered(span, cover):
    return any(a <= span[0] and span[1] <= b for a, b in cover)


def token_pattern(tok):
    # A licensed number matches whole: not inside a longer number (letters around it are allowed: RR10, 30r, p95).
    return re.compile(r"(?<![\d.,])" + re.escape(tok) + r"(?!\d|[.,]\d)")


def check_text(s, figs, specs, where, factor=None, refs=(), words_ok=(), problems=None):
    """Every number in s must be licensed by one of figs (tokens or words), an identifier or a declared reference."""
    for fid in figs:
        if fid not in specs:
            problems.append(f"{where}: unknown figure {fid}")
    codes = [specs[f]["code"] for f in figs if f in specs and specs[f].get("code")]
    cover = []
    for rel, n, sub in codes:
        found = [m.span() for m in re.finditer(re.escape(sub), s)]
        if not found and not cites(rel, n, s):
            problems.append(f"{where}: the code excerpt {sub!r} of {rel}:{n} is neither shown nor cited")
        cover += found
    release = specs["identity"]["observe"]()["release"] if "identity" in specs else "8.0.0"
    for pattern, kind in IDENTIFIERS:
        for m in pattern.finditer(s):
            cover.append((m.start(), m.end()))
            if kind == "run" and not (ROOT / "results/lwfc" / m[0]).is_dir():
                problems.append(f"{where}: no run folder {m[0]}")
            if kind == "release" and not release.startswith(re.search(r"8[.\d]*", m[0])[0]):
                problems.append(f"{where}: {m[0]!r} is not the guest's release {release}")
            if kind == "factor" and m[0] != factor:
                problems.append(f"{where}: factor {m[0]!r}, the take is {factor!r}")
            if kind == "line":
                numbers = [int(x) for x in re.findall(r"\d+", m[0])]
                if not any(r[1] <= numbers[0] and numbers[-1] <= r[2] for r in refs):
                    problems.append(f"{where}: {m[0]} is not a declared reference {refs}")
            if kind == "code-ref":
                numbers = [int(x) for x in re.findall(r"\d+", m[0].split(":")[-1])]
                base = m[0].split(":")[0].strip().split("/")[-1]
                ok = [c for c in codes if (not base or c[0].split("/")[-1] == base)]
                if not all(any(c[1] == k for c in ok) for k in range(numbers[0], numbers[-1] + 1)):
                    problems.append(f"{where}: {m[0]!r} names no code excerpt of this element")
    for r in refs:
        if len(lines(r[0])) < r[2]:
            problems.append(f"{where}: {r[0]} has no line {r[2]}")
    for fid in figs:
        for tok in specs.get(fid, {}).get("tokens", []):
            cover += [m.span() for m in token_pattern(tok).finditer(s)]
    for m in NUMERIC.finditer(s):
        if not covered((m.start(), m.end()), cover):
            problems.append(f"{where}: number {m[0]!r} is bound to no figure of this element ({', '.join(figs) or 'none'})")
    wcover = []
    for phrase in [w for fid in figs if fid in specs for w in specs[fid]["words"]] + list(IDIOMS) + list(words_ok):
        wcover += spans(re.compile(r"(?i)\b" + re.escape(phrase) + r"\b"), s)
    for m in WORDS.finditer(s):
        if not covered((m.start(), m.end()), wcover):
            problems.append(f"{where}: number word {m[0]!r} is bound to no figure ({', '.join(figs) or 'none'})")


def cites(rel, n, s):
    """A label cites a code line as <file>:<line>, <file>:<first>-<last> or ' :<line>' after a cited file."""
    base = rel.split("/")[-1]
    for m in re.finditer(r"([\w./-]+\.(?:cpp|hpp)):(\d+)(?:-(\d+))?", s):
        if m[1].split("/")[-1] == base and int(m[2]) <= n <= int(m[3] or m[2]):
            return True
    return base in s and re.search(r"(?<= ):" + str(n) + r"\b", s) is not None


def shown(fid, s, specs):
    """A figure an element lists must show: one of its tokens or words, a claim phrase, or its code excerpt."""
    spec = specs[fid]
    if spec.get("code"):
        return spec["code"][2] in s or cites(spec["code"][0], spec["code"][1], s)
    if any(token_pattern(t).search(s) for t in spec["tokens"]):
        return True
    if any(re.search(r"(?i)\b" + re.escape(w) + r"\b", s) for w in spec["words"]):
        return True
    phrases = spec.get("phrase") or []
    phrases = [phrases] if isinstance(phrases, str) else phrases
    if any(p.lower() in s.lower() for p in phrases):
        return True
    return not (spec["tokens"] or spec["words"] or phrases)


def verify_texts(cuts, specs):
    """The text checks of the plan (B, H, I): numbers, clocks, tags, banned words, trademarks, code and verbatim lines."""
    problems = []
    for c in cuts:
        where = c["id"]
        factor = c.get("factor")
        for item in cut_items(c):
            s = item["text"]
            if GUARD.search(s) or any(p.search(s) for p in PRIVATE):
                problems.append(f"{where}: trademark, address or path in {s!r}")
            for b in BANNED:
                if b.search(s):
                    problems.append(f"{where}: banned word in {s!r}")
            if item["verbatim"]:
                rel, n = item["verbatim"]
                if line(rel, n) != s:
                    problems.append(f"{where}: verbatim line differs from {rel}:{n}")
                continue
            check_text(s, item["figs"], specs, where, factor=factor, refs=item["refs"], problems=problems)
            for fid in item["figs"]:
                if fid not in specs:
                    continue
                if not shown(fid, s, specs):
                    problems.append(f"{where}: figure {fid} is listed but not shown in {s!r}")
                clock = specs[fid]["clock"]
                if item["clock"] == "tag":
                    if clock != "none" and specs[fid]["tokens"] and not re.search(TAG_CLOCK[clock], s):
                        problems.append(f"{where}: the tag shows {fid} without naming its clock ({clock})")
                elif clock not in ("none", "utc", item["clock"]):
                    problems.append(f"{where}: figure {fid} ({clock} clock) in a {item['clock']} element: {s!r}")
        # narration and speech
        n, speech = c["narration"], speech_of(c["narration"])
        if display_of(speech) != n:
            problems.append(f"{where}: the speech does not map back to the narration")
        check_text(n, c["spoken_figs"], specs, where + " narration", factor=factor, problems=problems)
        check_text(speech, c["spoken_figs"], specs, where + " speech", factor=factor,
                   words_ok=[w for a, b in SPELLING for w in [b] if a in n], problems=problems)
        for fid in c["spoken_figs"]:
            if fid in specs and not shown(fid, n, specs):
                problems.append(f"{where}: spoken figure {fid} not in the narration")
            if fid in specs and specs[fid]["clock"] not in ("none", c["spoken_clock"]):
                problems.append(f"{where}: spoken figure {fid} ({specs[fid]['clock']}) under a {c['spoken_clock']} narration")
        for b in BANNED:
            if b.search(n):
                problems.append(f"{where}: banned word in the narration")
        # tag vocabulary
        head = c["tag"].split(" · ")[0]
        parts = re.split(r" \+ |, then ", head)
        if not all(p in VOCABULARY for p in parts):
            problems.append(f"{where}: tag {head!r} is not built from the vocabulary")
    texts = {c["id"]: " ".join(i["text"] for lay in c["layers"] if lay["kind"] == "card" for i in walk_texts(lay["ops"])) for c in cuts}
    for cid in ("S15", "S16"):
        if "gw-kill FAIL" not in texts[cid]:
            problems.append(f"{cid}: the batch-1 gw-kill FAIL is missing")
    s16 = next(c for c in cuts if c["id"] == "S16")
    if s16["end"] - s16["start"] < 8:
        problems.append("S16: the limits card lasts less than 8 s")
    return problems


def cut_items(c):
    """Every drawn text of a cut: the band's title and tag, then each card layer's texts."""
    items = [T(c["title"], "title", figs=c.get("title_figs", []), clock=c.get("title_clock", "none")),
             T(c["tag"], "tag", figs=list(dict.fromkeys(c.get("tag_figs", []) + tag_figs(c))), refs=c.get("tag_refs", []), clock="tag")]
    for lay in c["layers"]:
        if lay["kind"] == "card":
            items += list(walk_texts(lay["ops"]))
    return items


def figures_used(c):
    """The figures a cut draws or speaks; identity wherever the release is named."""
    used = [f for it in cut_items(c) for f in it["figs"]] + c["spoken_figs"]
    if any(IDENTIFIERS[7][0].search(it["text"]) for it in cut_items(c)) or IDENTIFIERS[7][0].search(c["narration"]):
        used.append("identity")
    return list(dict.fromkeys(used))


def tag_figs(c):
    out = []
    if "100 ms" in c["tag"]:
        out.append("plant_samples")
    if "(batch 2)" in c["tag"]:
        out.append("batch_k" if "traffic-kill" in c["tag"] else "batch_a")
    if "2,829,694" in c["tag"]:
        out.append("lease_guest_ms")
    if "18 x" in c["tag"]:
        out.append("sum_runs")
    if "l.573-800" in c["tag"]:
        c.setdefault("tag_refs", []).append([J_A, 573, 800])
        out.append("lease_journal")
    if "l.24-30" in c["tag"]:
        c.setdefault("tag_refs", []).append([RUN_A + "/controller/super.ndjson", 24, 30])
        out.append("op_lines")
    if "l.238-252" in c["tag"]:
        c.setdefault("tag_refs", []).append(["runtime/lwfc/README.md", 238, 252])
    if "2026-11-24" in c["tag"]:
        out.append("scout_date")
    return out


# ---- takes -------------------------------------------------------------------------------------------------------------
def load_takes(screen, strict=True):
    """The take receipts, each checked against its outputs, its page and (for the release build) the take plan."""
    plan = json.loads((ROOT / TAKES).read_bytes())
    out = {}
    for t in plan["takes"]:
        receipt_path = ROOT / screen / (t["id"] + ".json")
        need(receipt_path.is_file(), f"no receipt {receipt_path.relative_to(ROOT).as_posix()}")
        r = json.loads(receipt_path.read_bytes())
        need(r["result"] == "PASS" and not r["problems"], f"{t['id']}: the take receipt says {r['result']}: {r['problems']}")
        need(not strict or r["takes_sha256"] == digest(ROOT / TAKES), f"{t['id']} was recorded from another take plan")
        page = plan["pages"][t["page"]]
        need(r["page"]["sha256"] == page["sha256"], f"{t['id']} filmed another page")
        if page.get("path"):
            need(digest(ROOT / page["path"]) == page["sha256"], f"{page['path']} changed since the take")
        for name, o in r["outputs"].items():
            need(digest(ROOT / o["file"]) == o["sha256"], f"{o['file']} differs from its receipt")
        out[t["id"]] = dict(plan=t, receipt=r, receipt_path=receipt_path.relative_to(ROOT).as_posix(), receipt_sha256=digest(receipt_path))
    return out


# ---- drawing (Pillow, build only) ---------------------------------------------------------------------------------------
STYLES = {
    "title": ("bahnschrift.ttf", 40, (246, 245, 236)), "tag": ("consola.ttf", 20, (161, 190, 183)),
    "label": ("consolab.ttf", 19, None), "body": ("seguisb.ttf", 27, (243, 245, 242)), "body-l": ("seguisb.ttf", 31, (243, 245, 242)),
    "small": ("segoeui.ttf", 23, (213, 223, 225)), "mono": ("consola.ttf", 23, (231, 214, 189)), "mono-l": ("consola.ttf", 27, (231, 214, 189)),
    "term": ("consola.ttf", 27, (217, 226, 228)), "head": ("bahnschrift.ttf", 56, (246, 245, 236)), "card": ("seguisb.ttf", 30, (243, 245, 242)),
    "card-l": ("seguisb.ttf", 36, (243, 245, 242)),
}
ACCENT = {"qnx": (255, 182, 90), "host": (151, 207, 143), "check": (124, 196, 242), "ctrl": (200, 166, 255), "alert": (255, 138, 120),
          "neutral": (178, 193, 198)}


class Canvas:
    def __init__(self, full):
        from PIL import Image, ImageDraw
        self.img = Image.new("RGBA", (W, H), CARD + (255,) if full else (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.img)
        self.fonts = {}

    def font(self, style, size=None):
        from PIL import ImageFont
        name, px, _ = STYLES[style]
        px = size or px
        if (name, px) not in self.fonts:
            self.fonts[(name, px)] = ImageFont.truetype(str(Path(os.environ["WINDIR"]) / "Fonts" / name), px)
        return self.fonts[(name, px)]

    def wrap(self, s, style, width, size=None):
        f = self.font(style, size)
        out, cur = [], ""
        for word in re.split(r"(?<= )", s):
            if f.getlength(cur + word) <= width or not cur:
                cur += word
            else:
                out.append(cur.rstrip())
                cur = word
            while f.getlength(cur) > width:          # a word longer than the line (code): break it
                k = len(cur)
                while k > 1 and f.getlength(cur[:k]) > width:
                    k -= 1
                out.append(cur[:k])
                cur = cur[k:]
        if cur.strip():
            out.append(cur.rstrip())
        return out

    def lh(self, style, size=None):
        return round((size or STYLES[style][1]) * 1.3)

    def text(self, x, y, item, width, color=None, dry=False):
        style = item["style"]
        rows = self.wrap(item["text"], style, width, item.get("size"))
        fill = color or item.get("color") or STYLES[style][2] or (243, 245, 242)
        for i, r in enumerate(rows):
            if not dry:
                self.d.text((x, y + i * self.lh(style, item.get("size"))), r, font=self.font(style, item.get("size")), fill=tuple(fill) + (255,))
        return y + len(rows) * self.lh(style, item.get("size"))

    def chip(self, op, dry=False, x=None, y=None, w=None):
        x, y, w = (op["x"] if x is None else x), (op["y"] if y is None else y), (op["w"] if w is None else w)
        accent = ACCENT[op["accent"]]
        pad = 18
        h = pad + self.lh("label") + 4
        for it in op["items"]:
            h = self.text(0, h, it, w - 2 * pad, dry=True) + 4
        h += pad - 4
        if op.get("anchor") == "bottom":
            y -= h
        if not dry:
            self.d.rounded_rectangle((x, y, x + w, y + h), 8, fill=(19, 29, 35, 242), outline=accent + (255,), width=2)
            self.d.rectangle((x, y + 8, x + 5, y + h - 8), fill=accent + (255,))
            yy = self.text(x + pad, y + pad, op["label"], w - 2 * pad, color=accent) + 4
            for it in op["items"]:
                yy = self.text(x + pad, yy, it, w - 2 * pad) + 4
        return h

    def stack(self, op, dry=False):
        heights = [self.chip(c, dry=True, w=op["w"]) if c.get("op") == "chip" else self.lh("small") for c in op["items"]]
        total = sum(heights) + op["gap"] * (len(heights) - 1)
        y = op["y"] - total if op.get("anchor") == "bottom" else op["y"]
        for c, h in zip(op["items"], heights):
            if c.get("op") == "chip":
                self.chip(c, x=op["x"], y=y, w=op["w"])
            else:
                self.text(op["x"] + 4, y, c["item"], op["w"], color=(178, 193, 198))
            y += h + op["gap"]
        return total

    def arrow(self, a, b, color=(215, 227, 211), width=3, head=14):
        self.d.line((a, b), fill=color + (255,), width=width)
        ang = math.atan2(b[1] - a[1], b[0] - a[0])
        p1 = (b[0] - head * math.cos(ang - .4), b[1] - head * math.sin(ang - .4))
        p2 = (b[0] - head * math.cos(ang + .4), b[1] - head * math.sin(ang + .4))
        self.d.polygon([b, p1, p2], fill=color + (255,))

    def box(self, x, y, w, h, item, accent="qnx", sub=None):
        self.d.rounded_rectangle((x, y, x + w, y + h), 10, fill=(24, 35, 42, 255), outline=ACCENT[accent] + (255,), width=3)
        yy = self.text(x + 16, y + 12, item, w - 32)
        if sub:
            self.text(x + 16, yy + 2, sub, w - 32)


def sized(item, px):
    return dict(item, size=px)


def column_rows(cv, rows, w):
    """Heights of a column of rows: a text, a boxed text, a bar-marked text or a boxed block of lines."""
    out = []
    for r in rows:
        inner = w - (48 if (r.get("box") or r.get("lines")) else 0) - (44 if r.get("bar") else 0)
        items = r.get("lines") or [r["item"]]
        th = sum(len(cv.wrap(i["text"], i["style"], inner, i.get("size"))) * cv.lh(i["style"], i.get("size")) for i in items)
        out.append(th + (48 if (r.get("box") or r.get("lines")) else 0))
    return out


def draw_column(cv, rows, x, w, y=None, upto=None):
    """Draw rows top to bottom, centred in the picture area unless y is given; upto draws only the first rows (same positions)."""
    hs = column_rows(cv, rows, w)
    total = sum(hs) + sum(r.get("gap", 0) for r in rows[:-1])
    y = max(40, (PIC - total) / 2) if y is None else y
    for k, (r, h) in enumerate(zip(rows, hs)):
        if upto is not None and k >= upto:
            break
        if r.get("box") or r.get("lines"):
            cv.d.rounded_rectangle((x, y, x + w, y + h), 8, fill=(11, 16, 19, 255) if r.get("lines") else (19, 29, 35, 255),
                                   outline=ACCENT[r.get("box") or "neutral"] + (255,), width=2)
            yy = y + 24
            for i in r.get("lines") or [r["item"]]:
                col = r.get("color") or ((151, 207, 143) if i["text"].startswith("$") else None)
                yy = cv.text(x + 24, yy, i, w - 48, color=col)
        elif r.get("bar"):
            lh = cv.lh(r["item"]["style"], r["item"].get("size"))
            cv.d.rectangle((x, y + lh * .2, x + 10, y + lh * .8), fill=ACCENT[r["bar"]] + (255,))
            cv.text(x + 44, y, r["item"], w - 44, color=r.get("color"))
        else:
            cv.text(x, y, r["item"], w, color=r.get("color"))
        y += h + r.get("gap", 0)
    return total


def draw_ops(cv, ops, takes):
    for op in ops:
        kind = op["op"]
        if kind == "chip":
            cv.chip(op)
        elif kind == "stack":
            cv.stack(op)
        elif kind == "text":
            y = op["y"]
            if op.get("anchor_take"):
                tid, clip, gap = op["anchor_take"]
                o = takes[tid]["receipt"]["outputs"][clip]
                y = o["at"][1] + o["size"][1] + gap
            cv.text(op["x"], y, op["item"], op["w"])
        elif kind == "callout":
            tid, mark = op["mark"]
            m = takes[tid]["receipt"]["marks"][mark]
            clip = takes[tid]["receipt"]["outputs"][m["clip"]]
            bx = clip["at"][0] + (m["box_px"][0] + m["box_px"][2]) / 2
            by = clip["at"][1] + (m["box_px"][1] + m["box_px"][3]) / 2
            h = cv.chip(dict(op="chip", x=op["x"], y=op["y"], w=op["w"], label=T("lease", "label"), items=[op["item"]], accent="qnx"))
            cv.arrow((op["x"] + op["w"], op["y"] + h / 2), (bx - 26, by - 6), color=(255, 182, 90))
        elif kind == "flow":
            x, y, w = op["x"], op["y"], op["w"]
            for i, b in enumerate(op["boxes"]):
                yy = y + i * 140
                cv.box(x, yy, w, 86, b, accent="qnx" if i else "host")
                if i:
                    cv.arrow((x + w / 2, yy - 52), (x + w / 2, yy - 4), color=(255, 182, 90))
                    cv.text(x + w / 2 + 18, yy - 46, op["arrows"][i - 1], 300, color=(255, 182, 90))
        elif kind == "pulse":
            x, y, w = op["x"], op["y"], op["w"]
            cv.d.rounded_rectangle((x, y, x + w, y + 220), 8, fill=(19, 29, 35, 242), outline=ACCENT["neutral"] + (255,), width=2)
            a, lab, b = op["items"]
            cv.box(x + 20, y + 20, 400, 64, a, accent="neutral")
            cv.box(x + w - 230, y + 20, 210, 64, b, accent="qnx")
            cv.arrow((x + 424, y + 52), (x + w - 236, y + 52), color=(255, 138, 120))
            cv.text(x + 440, y + 14, lab, 240, color=(255, 138, 120))
            cv.text(x + 20, y + 110, op["code"], w - 40)
        elif kind == "forged":
            label, head, line_, counters = op["items"]
            draw_column(cv, [dict(item=label, color=ACCENT["check"], gap=26), dict(item=sized(head, 66), gap=30),
                             dict(item=sized(line_, 36), gap=40), dict(item=sized(counters, 34), box="ctrl", color=(225, 210, 255))], 140, 1640)
        elif kind == "terminal":
            draw_column(cv, [dict(item=sized(op["head"], 25), color=(178, 193, 198), gap=18),
                             dict(lines=[sized(l, 30) for l in op["lines"]], box="neutral", gap=34), dict(item=sized(op["foot"], 33))], 120, 1680)
        elif kind == "totals":
            pass     # drawn per reveal step in render_layers
        elif kind == "limits":
            draw_column(cv, [dict(item=sized(it, 38), bar="alert", gap=40) for it in op["items"]], 120, 1680)
        elif kind == "end":
            items = op["items"]
            draw_column(cv, [dict(item=sized(items[0], 70), color=ACCENT["qnx"], gap=46)] + [dict(item=sized(it, 36), gap=26) for it in items[1:-1]]
                        + [dict(item=sized(items[-1], 28), color=(178, 193, 198))], 160, 1600)
        elif kind == "mechanism":
            draw_mechanism(cv)


def draw_mechanism(cv):
    t = mechanism_texts()
    proc, sup, traf, c1, c2, c3, gw, sd, plant, udp, death, spawn, ms10a, ms10b, ms50, timers, journal, l369, c369, l375, c375, api1, api2, api3 = t
    cv.box(80, 60, 520, 110, proc, accent="neutral")
    cv.box(760, 60, 400, 110, sup, accent="qnx", sub=T("posix_spawn · procmgr_ability", "small"))
    cv.arrow((600, 115), (756, 115), color=(255, 138, 120))
    cv.text(470, 180, death, 600, color=(255, 138, 120))
    cv.box(760, 330, 400, 130, traf, accent="qnx", sub=journal)
    cv.arrow((960, 172), (960, 326), color=(215, 227, 211))
    cv.text(980, 230, spawn, 340, color=(215, 227, 211))
    for i, c in enumerate((c1, c2, c3)):
        cv.box(80, 260 + i * 92, 440, 74, c, accent="host")
        cv.arrow((520, 297 + i * 92), (756, 380 + (i - 1) * 20), color=(255, 182, 90))
    cv.text(530, 236, ms10a, 230, color=(255, 182, 90))
    cv.box(1400, 290, 420, 74, gw, accent="check")
    cv.box(1400, 430, 420, 74, sd, accent="check", sub=None)
    cv.arrow((1396, 327), (1164, 372), color=(255, 182, 90))
    cv.arrow((1396, 467), (1164, 420), color=(255, 182, 90))
    cv.text(1180, 255, ms10b, 420, color=(255, 182, 90))
    cv.text(1180, 515, ms50, 420, color=(255, 182, 90))
    cv.box(1400, 120, 420, 74, plant, accent="host")
    cv.arrow((1610, 198), (1610, 286), color=(151, 207, 143))
    cv.arrow((1610, 286), (1610, 198), color=(151, 207, 143))
    cv.text(1630, 222, udp, 120, color=(151, 207, 143))
    y = 610
    cv.d.rounded_rectangle((80, y - 16, 1840, 950), 8, fill=(11, 16, 19, 255), outline=(74, 92, 102, 255), width=2)
    y = cv.text(110, y, l369, 300, color=(178, 193, 198))
    y = cv.text(110, y, c369, 1700) + 10
    y = cv.text(110, y, l375, 300, color=(178, 193, 198))
    y = cv.text(110, y, c375, 1700) + 18
    y = cv.text(110, y, timers, 1700, color=(213, 223, 225)) + 6
    for a in (api1, api2, api3):
        y = cv.text(110, y, a, 1700, color=(178, 193, 198)) + 2


def draw_band(cv, c):
    cv.d.rectangle((0, PIC, W, H), fill=(11, 23, 25, 255))
    cv.d.rectangle((0, PIC, W, PIC + 3), fill=(255, 182, 90, 255))
    cv.d.text((60, PIC + 12), c["title"], font=cv.font("title"), fill=STYLES["title"][2] + (255,))
    size = 20
    while cv.font("tag", size).getlength(c["tag"]) > W - 120 and size > 15:
        size -= 1
    need(cv.font("tag", size).getlength(c["tag"]) <= W - 120, f"{c['id']}: the tag does not fit the band")
    cv.d.text((62, PIC + 70), c["tag"], font=cv.font("tag", size), fill=STYLES["tag"][2] + (255,))
    brand = "LoadWise · QNX 8.0"
    f = cv.font("label", 22)
    if 60 + cv.font("title").getlength(c["title"]) + 80 < W - 60 - f.getlength(brand):
        cv.d.text((W - 60 - f.getlength(brand), PIC + 24), brand, font=f, fill=(255, 182, 90, 255))


def render_layers(c, takes, work):
    """Full-frame RGBA PNGs: the band, and each card layer (the totals card as one PNG per reveal step)."""
    out = []
    band = Canvas(False)
    draw_band(band, c)
    p = work / f"{c['id']}-band.png"
    band.img.save(p)
    out.append(dict(name="band", file=p, t=[0, c["end"] - c["start"]], fade=0, full=False, zoom=None))
    for lay in c["layers"]:
        if lay["kind"] != "card":
            continue
        totals = next((op for op in lay["ops"] if op["op"] == "totals"), None)
        if totals:
            plan_, b2, b1, sums, faults, footer = totals["items"]
            # Batch 1 with its FAIL in the same type size as batch 2's PASS.
            rows = [dict(item=sized(plan_, 32), gap=30), dict(item=sized(b2, 40), color=ACCENT["check"], gap=20),
                    dict(item=sized(b1, 40), color=ACCENT["alert"], gap=34), dict(item=sized(sums, 33), gap=28),
                    dict(item=sized(faults, 33), gap=34), dict(item=sized(footer, 25), color=(178, 193, 198))]
            for k, at in enumerate(totals["reveal"]):
                cv = Canvas(True)
                draw_column(cv, rows, 140, 1640, upto=k + 1)
                p = work / f"{c['id']}-{lay['name']}-{k}.png"
                cv.img.save(p)
                end = lay["t"][0] + (totals["reveal"][k + 1] if k + 1 < len(totals["reveal"]) else lay["t"][1] - lay["t"][0])
                out.append(dict(name=f"{lay['name']}-{k}", file=p, t=[lay["t"][0] + at, end], fade=0.25 if k == 0 else 0, fade_out=0, full=True, zoom=None))
            continue
        cv = Canvas(lay["full"])
        draw_ops(cv, lay["ops"], takes)
        p = work / f"{c['id']}-{lay['name']}.png"
        cv.img.save(p)
        out.append(dict(name=lay["name"], file=p, t=lay["t"], fade=lay["fade"], full=lay["full"], zoom=lay["zoom"]))
    return out


# ---- per-cut segment ---------------------------------------------------------------------------------------------------
def segment(ff, c, takes, layers, voice, work):
    """One cut as a lossless RGB segment with its voice placed at its start: video frames = cut seconds x 25."""
    dur = c["end"] - c["start"]
    frames = round(dur * FPS)
    inputs = ["-f", "lavfi", "-i", f"color=c=0x{CANVAS[0]:02x}{CANVAS[1]:02x}{CANVAS[2]:02x}:s={W}x{H}:r={FPS}:d={dur}"]
    graph = ["[0:v]format=rgb24[base0]"]
    base, n = "base0", 1
    order = [l for l in c["layers"] if l["kind"] == "take"]
    full_first = [L for L in layers if L["full"]]
    for lay in order:
        o = takes[lay["take"]]["receipt"]["outputs"][lay["clip"]]
        t0, t1 = lay["t"]
        if o["file"].endswith(".png"):
            inputs += ["-loop", "1", "-framerate", str(FPS), "-t", str(t1 - t0), "-i", str(ROOT / o["file"])]
            src = f"[{n}:v]format=rgb24"
        else:
            inputs += ["-i", str(ROOT / o["file"])]
            src = f"[{n}:v]scale=in_color_matrix=bt709:in_range=tv:out_range=pc,format=rgb24"
        if lay.get("zoom"):
            z0, z1 = lay["zoom"]
            w, h = o["size"]
            src += (f",scale=w='trunc({w}*({z0}+({z1}-{z0})*t/{t1 - t0})/2)*2':h='trunc({h}*({z0}+({z1}-{z0})*t/{t1 - t0})/2)*2':eval=frame,"
                    f"crop={w}:{h}")
        graph.append(f"{src},setpts=PTS-STARTPTS+{t0}/TB[t{n}]")
        graph.append(f"[{base}][t{n}]overlay={o['at'][0]}:{o['at'][1]}:eof_action=pass:enable='between(t,{t0},{t1 - 0.001})'[b{n}]")
        base, n = f"b{n}", n + 1
    for L in [l for l in layers if l["name"] != "band"] + [l for l in layers if l["name"] == "band"]:
        t0, t1 = L["t"]
        inputs += ["-loop", "1", "-framerate", str(FPS), "-t", str(dur), "-i", str(L["file"])]
        src = f"[{n}:v]format=rgba"
        if L.get("zoom"):
            z0, z1 = L["zoom"]
            d = t1 - t0
            src += (f",scale=w='trunc({W}*({z0}+({z1}-{z0})*(t-{t0})/{d})/2)*2':h='trunc({H}*({z0}+({z1}-{z0})*(t-{t0})/{d})/2)*2':eval=frame,"
                    f"crop={W}:{H}")
        fade = L.get("fade") or 0
        if fade:
            src += f",fade=t=in:st={t0}:d={fade}:alpha=1"
            if t1 < dur - 0.01 and L.get("fade_out", fade):
                src += f",fade=t=out:st={t1 - fade}:d={fade}:alpha=1"
        graph.append(f"{src}[l{n}]")
        graph.append(f"[{base}][l{n}]overlay=0:0:enable='between(t,{t0},{t1 - 0.001})'[b{n}]")
        base, n = f"b{n}", n + 1
    if c["id"] == "S1":
        graph.append(f"[{base}]fade=t=in:st=0:d=0.5[faded]")
        base = "faded"
    graph.append(f"[{base}]format=rgb24[v]")
    at = voice["at_s"] - c["start"]
    inputs += ["-i", str(voice["file"])]
    graph.append(f"[{n}:a]aresample=48000,pan=stereo|c0=c0|c1=c0,adelay={round(at * 1000)}|{round(at * 1000)},apad,atrim=end_sample={round(dur * 48000)}[a]")
    out = work / f"seg-{c['id']}.mkv"
    recipe = [ff, "-y", "-v", "error", *inputs, "-filter_complex", ";".join(graph), "-map", "[v]", "-map", "[a]", "-frames:v", str(frames),
              "-c:v", "libx264rgb", "-qp", "0", "-preset", "ultrafast", "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "2", out]
    stamp = out.with_suffix(".sha256")
    files = [inputs[i + 1] for i, a in enumerate(inputs) if a == "-i" and not str(inputs[i + 1]).startswith("color=")]
    key = sha(json.dumps([list(map(str, recipe)), [digest(Path(f)) for f in files]]).encode())
    if not (out.is_file() and stamp.is_file() and stamp.read_text() == key):
        command(recipe)
        stamp.write_text(key, encoding="ascii")
    return out, frames


# ---- voice -------------------------------------------------------------------------------------------------------------
def voices(cuts, work):
    out = {}
    for i, c in enumerate(cuts):
        f = work / f"speech-{i:02}.wav"
        need(f.is_file(), f"{f.name} is missing: run operator_ui/narrate.ps1 -Capture {work}")
        with wave.open(str(f), "rb") as wav:
            seconds = wav.getnframes() / wav.getframerate()
            frames = wav.readframes(wav.getnframes())
            width = wav.getsampwidth()
        import array
        samples = array.array("h", frames) if width == 2 else array.array("h")
        rms = math.sqrt(sum(s * s for s in samples) / max(1, len(samples))) / 32768 if samples else 0
        at, budget = c["voice"]
        need(seconds <= budget, f"{c['id']}: the voice runs {seconds:.2f} s, its budget is {budget} s")
        need(at + seconds <= c["end"] - (1.0 if c["id"] == "S17" else 0.05), f"{c['id']}: the voice ends after the cut")
        tokens = len(speech_of(c["narration"]).replace("-", " ").split())
        out[c["id"]] = dict(file=f, at_s=at, seconds=round(seconds, 3), sha256=digest(f), rms_dbfs=round(20 * math.log10(max(rms, 1e-9)), 1),
                            tokens=tokens, tokens_per_s=round(tokens / seconds, 2))
        need(out[c["id"]]["tokens_per_s"] <= 3.3, f"{c['id']}: {out[c['id']]['tokens_per_s']} spoken tokens/s; trim words")
        need(out[c["id"]]["rms_dbfs"] > -40, f"{c['id']}: the voice is nearly silent")
    return out


def balanced(text, lines):
    """Wrap text into about this many lines of similar length."""
    return textwrap.wrap(text, width=max(16, math.ceil(len(text) / lines) + 3))


def cue_texts(narration):
    """Cues of at most two lines of about 42 characters, split at sentence ends where possible; a short fragment joins
    its neighbour while the pair still fits two lines."""
    cues = []
    for sentence in re.split(r"(?<=[.?!])\s+", narration.strip()):
        rows = balanced(sentence, max(1, math.ceil(len(sentence) / 42)))
        cues += [" ".join(rows[i:i + 2]) for i in range(0, len(rows), 2)]
    merged = []
    for q in cues:
        if merged and (len(q) < 24 or len(merged[-1]) < 24) and len(merged[-1]) + 1 + len(q) <= 88:
            merged[-1] += " " + q
        else:
            merged.append(q)
    return ["\n".join(balanced(q, 1 if len(q) <= 42 else 2)) for q in merged]


def captions(cuts, vo):
    """English cues from the display narration (cue_texts), timed by characters over the cut's measured voice."""
    subs = []
    for c in cuts:
        v = vo[c["id"]]
        cues = cue_texts(c["narration"])
        total = sum(len(q) for q in cues)
        at = v["at_s"]
        for q in cues:
            end = at + v["seconds"] * len(q) / total
            subs.append((at, end, q))
            at = end
    return subs


def srt_text(subs):
    return "\n\n".join(f"{i + 1}\n{timestamp(a)} --> {timestamp(b)}\n{t}" for i, (a, b, t) in enumerate(subs)) + "\n"


# ---- build -------------------------------------------------------------------------------------------------------------
def outputs(draft):
    base = Path(draft).resolve() if draft else ROOT / "submission"
    film = base / (NAME + ".mp4")
    preview = (base / "preview.jpg") if draft else ROOT / PREVIEW
    reference = (base / "reference") if draft else ROOT / REFERENCE
    return film, film.with_suffix(".srt"), film.with_suffix(".json"), preview, reference


def prepare(args):
    specs, rows = figures_table(check_against=(ROOT / FIGURES).is_file())
    cuts = timeline()
    problems = verify_texts(cuts, specs)
    need(not problems, "text checks failed:\n  " + "\n  ".join(problems))
    work = args.work.resolve()
    work.mkdir(parents=True, exist_ok=True)
    write(work / "capture.json", dict(scenes=[dict(caption=speech_of(c["narration"]), seconds=c["voice"][1]) for c in cuts]))
    print("capture.json:", len(cuts), "scenes; S7 variant", variant_s7(), "; figures", len(rows))


def write_figures():
    """Register results/lwfc/film/figures.json from the files (refuses an existing table)."""
    path = ROOT / FIGURES
    need(not path.exists(), f"{FIGURES} exists; it is the registered table")
    specs, rows = figures_table(check_against=False)
    cuts = timeline()
    problems = verify_texts(cuts, specs)
    need(not problems, "text checks failed:\n  " + "\n  ".join(problems))
    used = {}
    for c in cuts:
        for f in figures_used(c):
            used.setdefault(f, set()).add(c["id"])
    out = []
    for r in rows:
        r["cuts"] = sorted(used.get(r["id"], []), key=lambda s: int(s[1:]))
        r["expect"] = r.pop("observed")
        r["display"] = DISPLAY.get(r["id"], r["locator"])
        r["source_sha256"] = source_digests(specs[r["id"]])
        out.append(r)
    unused = [r["id"] for r in out if not r["cuts"]]
    need(not unused, "figures used by no cut: " + ", ".join(unused))
    write(path, dict(schema="loadwise-lwfc-film-figures/1",
                     note=("Every number the LWFC film shows or speaks, bound to its repository file. scripts/capture_lwfc_edit.py re-reads each "
                           "figure at --prepare, at the build and at --check and fails unless it equals 'expect'. Seeded from the 110 bindings "
                           "the film plan verified on build/rc2 at e21ee9c; clocks: host (host monotonic, plant time), guest (QNX CLOCK_MONOTONIC), "
                           "guest-cycles (ClockCycles, controller-reported), guest-wall (shown only), utc, none."),
                     figures=out))
    print("wrote", FIGURES, len(out), "figures")


DISPLAY = {
    "identity": "QNX 8.0.0 x86pc (run.json controller.identity)", "estop_rest": "fleet at rest <= 699.092 ms after the ESTOP line was sent",
    "kill_rest": "fleet at rest <= 1,088.008 ms after the kill was sent (limit 2,500)", "death_to_ready": "DEATH -> SPAWN 577 ms, DEATH -> READY 585 ms (guest clock)",
    "sum_replay": "402,383 journal lines replayed, 0 mismatches", "batches": "batch 1: 8 of 9 PASS; batch 2: 9 of 9 PASS",
    "ifr_117500": "117,500 professional service robots for transportation and logistics sold in 2025 (IFR, docs/SOURCES.md l.208)",
}


def run(args):
    from PIL import Image
    ff = args.ffmpeg.resolve()
    probe = ff.with_name("ffprobe" + ff.suffix)
    work = args.work.resolve()
    film, srt, receipt_path, preview, reference = outputs(args.draft)
    for p in (film, srt, receipt_path, preview):
        need(not p.exists(), f"{p} exists; a new film gets a new name")
    need(not reference.exists() or not any(reference.iterdir()), f"{reference} is not empty")
    specs, figs = figures_table()
    cuts = timeline()
    problems = verify_texts(cuts, specs)
    need(not problems, "text checks failed:\n  " + "\n  ".join(problems))
    takes = load_takes(args.screen, strict=not args.draft)
    for c in cuts:
        for lay in c["layers"]:
            if lay["kind"] == "take":
                o = takes[lay["take"]]["receipt"]["outputs"][lay["clip"]]
                frames = round((lay["t"][1] - lay["t"][0]) * FPS)
                need(o["frames"] == 1 or o["frames"] >= frames, f"{c['id']}: {lay['take']}-{lay['clip']} has {o['frames']} frames, the cut needs {frames}")
                need(o["at"][0] >= 0 and o["at"][1] >= 0 and o["at"][0] + o["size"][0] <= W and o["at"][1] + o["size"][1] <= PIC,
                     f"{c['id']}: {lay['take']}-{lay['clip']} leaves the picture area")
    vo = voices(cuts, work)
    segs, records = [], []
    for c in cuts:
        layers = render_layers(c, takes, work)
        seg, frames = segment(ff, c, takes, layers, vo[c["id"]], work)
        segs.append(seg)
        mid = (c["end"] - c["start"]) / 2
        ref = work / f"ref-{c['id']}.png"
        command([ff, "-y", "-v", "error", "-i", seg, "-vf", f"select='eq(n\\,{round(mid * FPS)})'", "-frames:v", "1", ref])
        records.append(dict(c=c, seg=seg, frames=frames, layers=layers, ref=ref, mid=c["start"] + round(mid * FPS) / FPS))
        print("CUT", c["id"], c["start"], c["end"], flush=True)
    lst = work / "segments.ffconcat"
    lst.write_text("ffconcat version 1.0\n" + "".join(f"file '{s.name}'\n" for s in segs), encoding="utf-8")
    seconds = cuts[-1]["end"]
    bed = work / "rhythm.wav"
    sound_bed(bed, seconds)
    subs = captions(cuts, vo)
    srt_body = srt_text(subs)
    meta = work / "chapters.ffmeta"
    meta.write_text(";FFMETADATA1\ntitle=LoadWise Factory Control\n" + "".join(
        f"[CHAPTER]\nTIMEBASE=1/1000\nSTART={round(c['start'] * 1000)}\nEND={round(c['end'] * 1000)}\ntitle={c['chapter']}\n" for c in cuts), encoding="utf-8")
    srt_work = work / (NAME + ".srt")
    srt_work.write_text(srt_body, encoding="utf-8", newline="\n")
    # Loudness: the plan's mix (voice x 1.17 + bed, amix normalize=0), measured, then one gain to -16 LUFS and a limiter at 0.88.
    mix = "[0:a]volume=1.17[voice];[voice][1:a]amix=inputs=2:normalize=0:duration=first"
    measured = loudness(ff, ["-f", "concat", "-safe", "0", "-i", lst, "-i", bed], mix)
    gain = round(-16.0 - measured["I"], 2)
    chain = f"{mix},volume={gain}dB,alimiter=limit=0.88:level=disabled[a]"
    keys = ",".join(str(c["start"]) for c in cuts)
    tmp = work / (NAME + ".mp4")
    if tmp.exists():
        tmp.unlink()
    video = ["-c:v", "libx264", "-preset", "slow", "-tune", "stillimage", "-crf", str(args.crf), "-maxrate", args.maxrate, "-bufsize", args.bufsize,
             "-profile:v", "high", "-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
             "-force_key_frames", keys, "-r", str(FPS)]
    final = [ff, "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", lst, "-i", bed, "-i", srt_work, "-i", meta,
             "-filter_complex", f"[0:v]scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv[v];{chain}",
             "-map", "[v]", "-map", "[a]", "-map", "2:s:0", "-map_metadata", "3", "-map_chapters", "3",
             "-metadata:s:s:0", "language=eng", "-metadata:s:a:0", "language=eng", *video,
             "-c:a", "aac", "-b:a", "144k", "-ar", "48000", "-ac", "2", "-c:s", "mov_text", "-movflags", "+faststart", tmp]
    command(final)
    passes = "one pass, crf " + str(args.crf) + ", maxrate " + args.maxrate
    if tmp.stat().st_size > SIZE_LIMIT:
        print("over", SIZE_LIMIT, "bytes:", tmp.stat().st_size, "- two-pass at 0.95 Mb/s", flush=True)
        tmp.unlink()
        two = [x for x in video]
        i = two.index("-crf")
        del two[i:i + 2]
        two[two.index("-maxrate") + 1] = "1.0M"
        base = [ff, "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", lst, "-i", bed, "-i", srt_work, "-i", meta,
                "-filter_complex", f"[0:v]scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv[v];{chain}"]
        command([*base, "-map", "[v]", *two, "-b:v", "950k", "-pass", "1", "-passlogfile", str(work / "x264"), "-an", "-f", "mp4", os.devnull])
        command([*base, "-map", "[v]", "-map", "[a]", "-map", "2:s:0", "-map_metadata", "3", "-map_chapters", "3",
                 "-metadata:s:s:0", "language=eng", "-metadata:s:a:0", "language=eng", *two, "-b:v", "950k", "-pass", "2",
                 "-passlogfile", str(work / "x264"), "-c:a", "aac", "-b:a", "144k", "-ar", "48000", "-ac", "2", "-c:s", "mov_text",
                 "-movflags", "+faststart", tmp])
        passes = "two-pass, 950 kb/s"
    need(tmp.stat().st_size <= SIZE_LIMIT, f"the film is {tmp.stat().st_size} bytes, over {SIZE_LIMIT}")
    command([ff, "-v", "error", "-xerror", "-i", tmp, "-f", "null", "-"])
    got = duration(probe, tmp)
    need(abs(got - seconds) < 0.12 and got < 180, f"unexpected film duration {got}")
    audio = loudness(ff, ["-i", tmp], "[0:a]anull")
    need(abs(audio["I"] + 16) <= 1.5 and audio["TP"] <= -1.0, f"loudness {audio}")
    ssim = frames_ssim(ff, tmp, {r["c"]["id"]: (round(r["mid"] * FPS), r["ref"]) for r in records}, work)
    low = {k: v for k, v in ssim.items() if v < 0.97}
    need(not low, f"SSIM below 0.97 against the composited reference frames: {low}")
    holds = {r["c"]["id"]: freeze_spans(ff, r["seg"], r["c"]["start"]) for r in records}
    freezes, black = frame_checks(ff, tmp, holds)
    # Publish: film, captions, references, preview, receipt (each a new file).
    film.parent.mkdir(parents=True, exist_ok=True)
    os.replace(tmp, film)
    srt.write_text(srt_body, encoding="utf-8", newline="\n")
    reference.mkdir(parents=True, exist_ok=True)
    refs = {}
    for r in records:
        dest = reference / (r["c"]["id"].replace("S", "S0") if len(r["c"]["id"]) == 2 else r["c"]["id"])
        dest = dest.with_suffix(".png")
        Image.open(r["ref"]).convert("RGB").save(dest, optimize=True)
        refs[r["c"]["id"]] = dest
    prev = preview_sheet(ff, film, records, preview)
    rel = lambda p: Path(p).resolve().relative_to(ROOT).as_posix() if ROOT in Path(p).resolve().parents else Path(p).name
    registered_cuts = {f["id"]: f["cuts"] for f in json.loads((ROOT / FIGURES).read_bytes())["figures"]}
    receipt = dict(
        schema=SCHEMA, title="LoadWise Factory Control on QNX 8.0: one shift, stop, crash, recover", film=film.name, seconds=got, frame_rate=FPS,
        frames=round(seconds * FPS), format="1920x1080 H.264 (yuv420p, bt709) / AAC LC stereo 48 kHz 144 kb/s / mov_text eng / 17 chapters",
        sha256=digest(film), bytes=film.stat().st_size, captions=srt.name, captions_sha256=digest(srt),
        source="scripts/capture_lwfc_edit.py", source_sha256_lf=lf_sha(__file__),
        imports={"scripts/capture_dispatch_edit.py": lf_sha(ROOT / "scripts/capture_dispatch_edit.py"),
                 "scripts/capture_endurance_film.py": lf_sha(ROOT / "scripts/capture_endurance_film.py"),
                 "operator_ui/narrate.ps1": lf_sha(ROOT / "operator_ui/narrate.ps1")},
        variant=dict(guest_session="G0: no guest session; every QNX frame is recorded output of registered batch-2 runs or the separate scout image",
                     s7=variant_s7(), s13_policy_slot="omitted", s14_boot_insert="kept"),
        takes={tid: dict(receipt=t["receipt_path"], receipt_sha256=t["receipt_sha256"], result=t["receipt"]["result"],
                         page=t["receipt"]["page"]["path"], page_sha256=t["receipt"]["page"]["sha256"],
                         outputs={k: dict(file=o["file"], sha256=o["sha256"], frames=o["frames"]) for k, o in t["receipt"]["outputs"].items()})
               for tid, t in takes.items()},
        takes_plan=TAKES, takes_plan_sha256=digest(ROOT / TAKES), figures=FIGURES, figures_sha256=digest(ROOT / FIGURES),
        figure_table=[dict(id=f["id"], cuts=registered_cuts[f["id"]], clock=f["clock"], kind=f["kind"],
                           expect=f["expect"], observed=f["observed"], sources=source_digests(specs[f["id"]])) for f in figs],
        cuts=[cut_record(r, vo, takes, refs, ssim, rel) for r in records],
        captions_cues=len(subs), loudness=dict(mix_measured=measured, gain_db=gain, final=audio, chain=chain),
        soundtrack=dict(bed="scripts/capture_dispatch_edit.py sound_bed(seconds=170.0): seed 5930, 102 BPM, 48 kHz stereo", bed_sha256=digest(bed),
                        voice="operator_ui/narrate.ps1, SAPI synthesized voice; speech strings spelled per SPELLING",
                        statement="Original synthesized rhythm and synthesized English narration; no sampled or third-party audio."),
        video=dict(encode=passes, preset="slow", tune="stillimage", maxrate=args.maxrate, bufsize=args.bufsize),
        preview=prev,
        checks=dict(ssim_min=min(ssim.values()), decode="ffmpeg -xerror clean", duration_s=got, size_limit=SIZE_LIMIT,
                    declared_holds=holds, freezedetect=freezes, blackdetect=black,
                    mix_inputs=["the concatenated cut segments (voice only)", "rhythm.wav from sound_bed(seconds=170.0)"]))
    write(receipt_path, receipt)
    print(film, got, film.stat().st_size, "bytes; SSIM min", round(min(ssim.values()), 4), "; loudness", audio, flush=True)


def cut_record(r, vo, takes, refs, ssim, rel):
    c = r["c"]
    v = vo[c["id"]]
    elems = []
    for lay in c["layers"]:
        if lay["kind"] == "card":
            for it in walk_texts(lay["ops"]):
                elems.append(dict(layer=lay["name"], t=lay["t"], text=it["text"], figs=it["figs"], clock=it["clock"], code=it["code"], verbatim=it["verbatim"]))
    used = []
    for lay in c["layers"]:
        if lay["kind"] == "take":
            o = takes[lay["take"]]["receipt"]["outputs"][lay["clip"]]
            used.append(dict(take=lay["take"], clip=lay["clip"], file=o["file"], sha256=o["sha256"], at=o["at"], t=lay["t"]))
    return dict(id=c["id"], title=c["title"], chapter=c["chapter"], tag=c["tag"], start_s=c["start"], end_s=c["end"], factor=c.get("factor"),
                narration=c["narration"], speech=speech_of(c["narration"]), spoken_figures=c["spoken_figs"], spoken_clock=c["spoken_clock"],
                voice_sha256=v["sha256"], voice_s=v["seconds"], voice_at_s=v["at_s"], voice_tokens_per_s=v["tokens_per_s"], voice_rms_dbfs=v["rms_dbfs"],
                takes=used, elements=elems, layers=[dict(name=L["name"], t=L["t"], sha256=digest(L["file"])) for L in r["layers"]],
                reference=dict(file=rel(refs[c["id"]]), sha256=digest(refs[c["id"]]), time_s=r["mid"], ssim=round(ssim[c["id"]], 4)))


def freeze_spans(ff, movie, offset=0.0, d=1.5):
    """freezedetect (n=0.001) spans of a movie, shifted by offset seconds."""
    res = subprocess.run([str(ff), "-hide_banner", "-nostats", "-i", str(movie), "-vf", f"freezedetect=n=0.001:d={d}", "-an", "-f", "null", "-"],
                         capture_output=True, text=True)
    need(res.returncode == 0, res.stderr[-400:])
    starts = [float(x) for x in re.findall(r"freeze_start: ([\d.]+)", res.stderr)]
    ends = [float(x) for x in re.findall(r"freeze_end: ([\d.]+)", res.stderr)]
    ends += [duration(Path(ff).with_name("ffprobe" + Path(ff).suffix), movie)] * (len(starts) - len(ends))
    return [[round(offset + a, 3), round(offset + b, 3)] for a, b in zip(starts, ends)]


def frame_checks(ff, movie, holds):
    """blackdetect (d=0.5, pix_th=0.10) may find only the opening fade. Every freezedetect (n=0.001, d=2) span of the film
    must lie inside the holds the edit composed: the freezedetect spans (d=1.5) of the lossless cut segments, which are the
    stills, the cards and the slowed replays of 100 ms plant samples; the encode may not add one."""
    res = subprocess.run([str(ff), "-hide_banner", "-nostats", "-i", str(movie), "-vf", "blackdetect=d=0.5:pix_th=0.10", "-an", "-f", "null", "-"],
                         capture_output=True, text=True)
    need(res.returncode == 0, res.stderr[-400:])
    black = [(float(a), float(b)) for a, b in re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", res.stderr)]
    need(all(b <= 0.6 for _, b in black), f"black frames outside the opening fade: {black}")
    freezes = freeze_spans(ff, movie, d=2)
    spans = sorted(s for v in holds.values() for s in v)
    def inside(f):
        # The film's span must be covered by the composed holds (each widened by 0.2 s; neighbouring holds may join).
        at = f[0]
        for s0, s1 in spans:
            if s0 - 0.2 <= at <= s1 + 0.2:
                at = max(at, s1 + 0.2)
        return at >= f[1]
    outside = [f for f in freezes if not inside(f)]
    # freezedetect (-60 dB) also reports small moving glyphs after lossy coding. A span outside the composed holds fails
    # only when its first and last frames are the same picture (PSNR >= 45 dB); otherwise it is kept as low motion.
    low_motion = []
    for f in outside:
        a, b = round(f[0] * FPS), max(round(f[0] * FPS) + 1, round(f[1] * FPS) - 1)
        res = subprocess.run([str(ff), "-hide_banner", "-nostats", "-i", str(movie), "-i", str(movie), "-filter_complex",
                              f"[0:v]select='eq(n\\,{a})',setpts=PTS-STARTPTS[x];[1:v]select='eq(n\\,{b})',setpts=PTS-STARTPTS[y];[x][y]psnr",
                              "-frames:v", "1", "-f", "null", "-"], capture_output=True, text=True)
        need(res.returncode == 0, res.stderr[-400:])
        found = re.search(r"average:(inf|[\d.]+)", res.stderr)
        psnr = float("inf") if found[1] == "inf" else float(found[1])
        need(psnr < 45, f"frozen picture outside the holds the edit composed: {f} (first and last frame PSNR {psnr} dB)")
        low_motion.append(dict(span=f, psnr_first_last_db=round(psnr, 2)))
    return dict(freezes=freezes, low_motion=low_motion), black


def loudness(ff, inputs, chain):
    res = subprocess.run([str(ff), "-hide_banner", "-nostats", *map(str, inputs), "-filter_complex", f"{chain},ebur128=peak=true", "-f", "null", "-"],
                         capture_output=True, text=True)
    need(res.returncode == 0, res.stderr[-400:])
    tail = res.stderr[res.stderr.rfind("Summary:"):]
    i = float(re.search(r"I:\s+(-?[\d.]+) LUFS", tail)[1])
    tp = float(re.search(r"Peak:\s+(-?[\d.]+) dBFS", tail)[1])
    return dict(I=i, TP=tp)


def frames_ssim(ff, movie, refs, work):
    """SSIM of film frames against reference PNGs, frame-exact: {name: (frame number, png)} decoded in one pass."""
    import tempfile
    names = sorted(refs, key=lambda k: refs[k][0])
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        pick = "+".join(f"eq(n\\,{refs[k][0]})" for k in names)
        command([ff, "-y", "-v", "error", "-i", movie, "-vf", f"select='{pick}',scale=in_color_matrix=bt709:in_range=tv:out_range=pc,format=rgb24",
                 "-fps_mode", "passthrough", str(Path(tmp) / "f-%02d.png")])
        out = {}
        for i, k in enumerate(names, 1):
            res = subprocess.run([str(ff), "-hide_banner", "-nostats", "-i", str(Path(tmp) / f"f-{i:02d}.png"), "-i", str(refs[k][1]), "-filter_complex",
                                  "[0:v]format=rgb24[a];[1:v]format=rgb24[b];[a][b]ssim", "-frames:v", "1", "-f", "null", "-"], capture_output=True, text=True)
            need(res.returncode == 0, res.stderr[-400:])
            out[k] = float(re.search(r"All:([\d.]+)", res.stderr)[1])
    return out


def preview_sheet(ff, movie, records, path):
    """Contact sheet of the 17 cut midpoints for human review."""
    from PIL import Image, ImageDraw, ImageFont
    import io
    cols, tw, th = 4, 456, 256
    rows = math.ceil(len(records) / cols)
    sheet = Image.new("RGB", (36 + cols * (tw + 16), 96 + rows * (th + 46)), (242, 241, 231))
    d = ImageDraw.Draw(sheet)
    fonts = Path(os.environ["WINDIR"]) / "Fonts"
    d.text((36, 22), "LoadWise Factory Control · QNX 8.0 · cut midpoints", fill=(24, 42, 39), font=ImageFont.truetype(str(fonts / "bahnschrift.ttf"), 34))
    small = ImageFont.truetype(str(fonts / "seguisb.ttf"), 17)
    frames = []
    for k, r in enumerate(records):
        raw_png = subprocess.check_output([str(ff), "-v", "error", "-ss", f"{r['mid']:.3f}", "-i", str(movie), "-frames:v", "1",
                                           "-vf", f"scale={tw}:{th}", "-f", "image2pipe", "-vcodec", "png", "pipe:1"])
        x, y = 36 + (k % cols) * (tw + 16), 80 + (k // cols) * (th + 46)
        sheet.paste(Image.open(io.BytesIO(raw_png)), (x, y))
        d.text((x, y + th + 6), f"{r['c']['id']} · {r['mid']:.2f} s · {r['c']['title']}"[:58], fill=(24, 42, 39), font=small)
        frames.append(dict(cut=r["c"]["id"], time_s=r["mid"]))
    path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(path, quality=90, subsampling=0)
    return dict(path=Path(path).resolve().relative_to(ROOT).as_posix() if ROOT in Path(path).resolve().parents else Path(path).name,
                sha256=digest(path), frames=frames)


# ---- check -------------------------------------------------------------------------------------------------------------
def verify(args):
    """Re-hash and re-read everything the receipt names; probe the container, the captions, the audio and the frames."""
    ff = args.ffmpeg.resolve() if args.ffmpeg else None
    film, srt, receipt_path, preview, reference = outputs(args.film)
    rec = json.loads(receipt_path.read_bytes())
    need(rec["schema"] == SCHEMA and rec["sha256"] == digest(film) and rec["bytes"] == film.stat().st_size <= SIZE_LIMIT, "film and receipt differ")
    need(rec["captions_sha256"] == digest(srt), "captions differ from the receipt")
    need(rec["source_sha256_lf"] == lf_sha(__file__), "scripts/capture_lwfc_edit.py differs from the edit that made the film")
    for p, d in rec["imports"].items():
        need(lf_sha(ROOT / p) == d, f"{p} changed since the edit")
    specs, figs = figures_table()
    need(rec["figures_sha256"] == digest(ROOT / FIGURES), "figures.json differs from the receipt")
    recorded = {f["id"]: f for f in rec["figure_table"]}
    for f in figs:
        need(recorded[f["id"]]["expect"] == f["observed"], f"figure {f['id']} changed")
        for src, d in recorded[f["id"]]["sources"].items():
            need(src in LIVING or digest(ROOT / src) == d, f"{src} changed since the film was made (figure {f['id']})")
    cuts = timeline()
    problems = verify_texts(cuts, specs)
    need(not problems, "text checks failed:\n  " + "\n  ".join(problems))
    need([c["id"] for c in rec["cuts"]] == [c["id"] for c in cuts], "cuts differ from the timeline")
    for i, (r, c) in enumerate(zip(rec["cuts"], cuts)):
        need(r["start_s"] == (rec["cuts"][i - 1]["end_s"] if i else 0) and r["end_s"] == c["end"] and r["title"] == c["title"]
             and r["tag"] == c["tag"] and r["narration"] == c["narration"] and r["speech"] == speech_of(c["narration"]), f"{c['id']} differs from the timeline")
        need(0 < r["voice_s"] <= c["voice"][1] and r["voice_tokens_per_s"] <= 3.3, f"{c['id']}: voice timing")
        for t in r["takes"]:
            need(digest(ROOT / t["file"]) == t["sha256"], f"{t['file']} changed")
        need(digest(ROOT / r["reference"]["file"]) == r["reference"]["sha256"] and r["reference"]["ssim"] >= 0.97, f"{c['id']}: reference frame")
    for tid, t in rec["takes"].items():
        need(digest(ROOT / t["receipt"]) == t["receipt_sha256"] and t["result"] == "PASS", f"take receipt {tid}")
        page = json.loads((ROOT / t["receipt"]).read_bytes())["page"]
        if page["path"].endswith(".html"):
            need(digest(ROOT / page["path"]) == page["sha256"], f"{page['path']} changed since {tid}")
    need(rec["cuts"][-1]["end_s"] < 180 and abs(rec["seconds"] - rec["cuts"][-1]["end_s"]) < 0.12 and 150 <= rec["seconds"] <= 175, "duration")
    need(digest(ROOT / rec["preview"]["path"]) == rec["preview"]["sha256"], "preview sheet changed")
    from runtime.lwfc.guest import has_address
    # The workstation-path pattern of scripts/check_repo_hygiene.py.
    workstation = re.compile(r"file:///[A-Za-z]:[\\/]|[A-Za-z]:(?:\\\\|\\|/)+[Uu]sers(?:\\\\|\\|/)|/home/[A-Za-z0-9_.-]+/|/Users/[A-Za-z0-9_.-]+/")
    for f in (receipt_path, srt, ROOT / FIGURES, ROOT / TAKES):
        body = f.read_text(encoding="utf-8")
        need(not has_address(body) and not workstation.search(body), f"{f.name} holds an address or a workstation path")
    # captions: the cues are the display narration, inside their cuts, without spelled forms
    cues = parse_srt(srt.read_text(encoding="utf-8"))
    for c in cuts:
        mine = [q for q in cues if c["start"] <= q[0] and q[1] <= c["end"] + 1e-6]
        need(" ".join(q[2].replace("\n", " ") for q in mine) == c["narration"], f"{c['id']}: captions differ from the narration")
    need(not any("Q N X" in q[2] or "Load Wise" in q[2] or "E stop" in q[2] for q in cues), "a spelled form is in the captions")
    if ff:
        probe = ff.with_name("ffprobe" + ff.suffix)
        info = json.loads(subprocess.check_output([str(probe), "-v", "error", "-count_frames", "-show_chapters", "-show_streams", "-show_format", "-of", "json", str(film)]))
        v = next(s for s in info["streams"] if s["codec_type"] == "video")
        a = next(s for s in info["streams"] if s["codec_type"] == "audio")
        s = next(s for s in info["streams"] if s["codec_type"] == "subtitle")
        need((v["width"], v["height"], v["codec_name"], v["pix_fmt"], v["r_frame_rate"], v["avg_frame_rate"]) == (1920, 1080, "h264", "yuv420p", "25/1", "25/1")
             and int(v["nb_read_frames"]) == rec["frames"], f"video stream {v['codec_name']} {v.get('nb_read_frames')}")
        need((a["codec_name"], a.get("profile"), a["sample_rate"], a["channels"]) == ("aac", "LC", "48000", 2), "audio stream")
        need(s["codec_name"] == "mov_text" and s["tags"]["language"] == "eng", "caption stream")
        need(len(info["chapters"]) == len(cuts) and all(abs(float(ch["start_time"]) - c["start"]) < 0.002 and abs(float(ch["end_time"]) - c["end"]) < 0.002
                                                        and ch["tags"]["title"] == c["chapter"] for ch, c in zip(info["chapters"], cuts)), "chapters")
        command([ff, "-v", "error", "-xerror", "-i", film, "-f", "null", "-"])
        mov = subprocess.check_output([str(ff), "-v", "error", "-i", str(film), "-map", "0:s:0", "-f", "srt", "-"]).decode("utf-8").replace("\r\n", "\n")
        need([q[2] for q in parse_srt(mov)] == [q[2] for q in cues], "the mov_text captions differ from the SRT")
        audio = loudness(ff, ["-i", film], "[0:a]anull")
        need(abs(audio["I"] + 16) <= 1.5 and audio["TP"] <= -1.0, f"loudness {audio}")
        freezes, spans_ = frame_checks(ff, film, rec["checks"]["declared_holds"])
        work = ROOT / "build"
        work.mkdir(exist_ok=True)
        got = frames_ssim(ff, film, {r["id"]: (round(r["reference"]["time_s"] * FPS), ROOT / r["reference"]["file"]) for r in rec["cuts"]}, work)
        low = {k: v for k, v in got.items() if v < 0.97}
        need(not low, f"SSIM below 0.97 against the reference frames: {low}")
        print("frames and audio checked: loudness", audio, "black", spans_, "freezes", len(freezes["freezes"]), "low-motion spans", len(freezes["low_motion"]))
    print("PASS", film.name, rec["seconds"], "s,", len(rec["cuts"]), "cuts,", len(figs), "figures re-read from their files")


def parse_srt(s):
    out = []
    for block in s.strip().split("\n\n"):
        rows = block.split("\n")
        a, b = rows[1].split(" --> ")
        to_s = lambda t: int(t[:2]) * 3600 + int(t[3:5]) * 60 + int(t[6:8]) + int(t[9:12]) / 1000
        out.append((to_s(a), to_s(b), "\n".join(rows[2:])))
    return out


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--ffmpeg", type=Path)
    p.add_argument("--work", type=Path, default=ROOT / "build/lwfc-edit")
    p.add_argument("--screen", default=FILM_DIR + "/screen", help="folder of the take receipts (default %(default)s)")
    p.add_argument("--draft", help="write a trial build into this folder instead of submission/ and results/lwfc/film/")
    p.add_argument("--film", help="--check a trial build in this folder")
    p.add_argument("--crf", type=int, default=14)
    p.add_argument("--maxrate", default="3M")
    p.add_argument("--bufsize", default="6M")
    p.add_argument("--prepare", action="store_true")
    p.add_argument("--write-figures", action="store_true", help="register results/lwfc/film/figures.json from the files (refuses an existing table)")
    p.add_argument("--check", action="store_true")
    a = p.parse_args()
    if a.write_figures:
        write_figures()
    elif a.prepare:
        prepare(a)
    elif a.check:
        if a.film:
            verify(a)
        else:
            historical_editor(ROOT, ["--ffmpeg", str(a.ffmpeg.resolve())] if a.ffmpeg else [],
                              os.environ.get("LWFC_ORIGINAL_ZIP"))
    elif not a.ffmpeg:
        p.error("--ffmpeg is required to build the film")
    else:
        run(a)
