"""Build submission/Factory-Control.html: one recorded LWFC shift replayed on the Transfer Court map.

The page shows what the QNX 8.0 process set decided and what the host kinematic plant then did, from the files of one
run folder written by runtime/lwfc/run_shift.py on the QNX guest. Nothing is simulated or decided in the browser:

- motion: the plant's 100 ms samples (plant.ndjson.gz), shown as recorded, without interpolation;
- decisions: every W and D record of the lwfc_traffic journal (controller/guest/traffic.journal.gz), verbatim, with
  the lwfc_traffic pid of its incarnation and its guest CLOCK_MONOTONIC ms;
- process output: every line lwfc_super and its children printed (controller/super.ndjson), verbatim;
- terminal: the run's own /dev/lwfc and pidin snapshots and its slog2info dump, verbatim.

Clocks are never mixed. Plant samples, frames, runner actions and the receipt of each lwfc_super line are host
monotonic times after the shift start. Journal and process-line times are the guest's CLOCK_MONOTONIC and are only
shown, never subtracted from a host time. A journal record is placed on the host timeline by the observations around
it: after the host sent the last observation lwfc_traffic had processed before writing it, and no later than the host
received the reply to the next observation lwfc_traffic processed (same incarnation). The observation of each journal
input is identified as runtime/lwfc/check_lwfc.py wire_vs_journal does: by its content, in order, per vehicle.

The source links are the files of this tree, in four groups, and the page claims for each group only what is compared
(SHA-256 after LF normalisation). For a registered run the exporter refuses to build the page unless each claim holds:
- programs and headers: identical to the registered build (plan.json registered_build.source), because each equals
  its digest in the run's build receipt (controller/qnx-build.json), whose own digest plan.json registers;
- host scripts: as run, because each equals run.json sources_sha256_lf. run_shift.py is said to include 20e7fbd, the
  runner's host-clock record committed after registration, only if this run recorded host_clock, the file has that
  record and an earlier registered batch, which started after registration too, ran a different copy without it;
- plan.json: as registered, because its registration time, the shift and fault digests and the five ELF digests are
  the ones this run's check.json and run.json confirm;
- page tools and notes: this tree; they are not part of the run.
Each program shows the ELF digest from run.json. A development pilot's page says only which files still equal the
digest its run recorded. The raw-file and source lists are written into the page as links, so a static reader
(scripts/stage_judge_site.py) sees every file the page links.

  python -m operator_ui.export_factory_control                     write the page from RUN
  python -m operator_ui.export_factory_control --run <run folder>  write the page from another recorded guest run
  python -m operator_ui.export_factory_control --check [--run ...] fail unless the committed page is current
"""
import argparse
import gzip
import hashlib
from html import escape
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from operator_ui.display_font import display_font  # noqa: E402
from operator_ui.lwfc_registered import batch_of, batches, summary  # noqa: E402
from runtime.lwfc.check_lwfc import fmt17, parse_journal  # noqa: E402
from runtime.lwfc.model import Model, lf_sha256  # noqa: E402

# The recorded run the page replays: shift-a of registered batch 2 (results/lwfc/plan.json, registered before it ran).
RUN = "results/lwfc/shift-a-20261201t124203z"
REGISTERED = "registered guest run"
BUILD_RECEIPT = "controller/qnx-build.json"
PIDIN_INFO = ("controller/pidin-info.txt", "pidin info")

PAGE = ROOT / "submission/Factory-Control.html"
STATIC = ROOT / "operator_ui/static"
SITE = ROOT / "results/endurance-v2/square-dispatch/site.json"
PLAN = ROOT / "results/lwfc/plan.json"
FLEET_JS = STATIC / "square_fleet_dispatch.js"
SCHEMA = "loadwise-factory-control-page/1"
STEP_MS = 100
# The runner's snapshot command (runtime/lwfc/run_shift.py, Controller.snapshot); checked against the source below.
SNAPSHOT_COMMAND = ("cat /dev/lwfc/fleet; echo '# --- cells'; cat /dev/lwfc/cells; echo '# --- orders'; cat /dev/lwfc/orders; "
                    "echo '# --- pidin'; pidin -F '%a %b %N %p %J %B'")
# (path, what it is, the ELF it builds). The five programs show the SHA-256 of the ELF the run deployed.
SOURCES = [
    ("runtime/lwfc/lwfc_super.cpp", "QNX supervisor: posix_spawn at SCHED_RR, death pulses, respawn", "lwfc_super"),
    ("runtime/lwfc/lwfc_traffic.cpp", "QNX traffic manager: name_attach channel, 50 ms pulse tick, write-ahead journal", "lwfc_traffic"),
    ("runtime/lwfc/lwfc_cell.cpp", "QNX cell process: door, lift and conveyor laws, 20 ms pulse tick, watchdog", "lwfc_cell"),
    ("runtime/lwfc/lwfc_gw.cpp", "QNX gateway: the only networked process; MsgSend under TimerTimeout", "lwfc_gw"),
    ("runtime/lwfc/lwfc_statusd.cpp", "QNX resource manager: /dev/lwfc/fleet, cells, orders, control", "lwfc_statusd"),
    ("include/lwfc/traffic.hpp", "Portable traffic manager: orders, corridors, permits, interlocks", None),
    ("include/lwfc/cells.hpp", "Portable cell laws", None),
    ("include/lwfc/journal.hpp", "Journal record format", None),
    ("include/lwfc/qnx/qnx.hpp", "QNX helpers shared by the five programs", None),
    ("runtime/lwfc/plant.py", "Host kinematic plant (real time, not physics)", None),
    ("runtime/lwfc/run_shift.py", "Host runner: deploys, writes operator lines to /dev/lwfc/control, takes snapshots", None),
    ("runtime/lwfc/check_lwfc.py", "Independent host checker that wrote check.json", None),
    ("runtime/lwfc/README.md", "LWFC design, rules and pilot notes", None),
    ("results/lwfc/plan.json", "The plan: registered shifts, fault matrix and the five ELFs", None),
    ("operator_ui/export_factory_control.py", "Builds this page from the run folder", None),
    ("operator_ui/check_factory_control.mjs", "Browser check of this page against the raw records", None),
]
PLAN_SOURCE = "results/lwfc/plan.json"
RUNNER = "runtime/lwfc/run_shift.py"
# The record that 20e7fbd added to the runner after registration: the runner's host clock in run.json (host_clock).
HOST_CLOCK_RECORD = "host_clock=host_clock,"
SUPER_ALERTS = {"DEATH", "OUT_OF_SERVICE", "RESET", "SPAWN_FAILED", "CELL_LOST", "TRAFFIC_LOST", "OWNER_LOST", "ORPHANED", "ERROR"}
JOURNAL_ALERTS = {"ESTOP", "RESUME", "BREACH", "INTRUDED", "CYCLE_STUCK"}
PRIVATE = [re.compile(p) for p in (r"\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b", r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}",
                                   r"(?i)[a-z]:[\\/]+users[\\/]", r"/home/[A-Za-z0-9_.-]+/", r"/Users/[A-Za-z0-9_.-]+/",
                                   r"(?i)-----begin [a-z ]*private key", r"(?i)ssh-(?:rsa|ed25519) AAAA")]


def need(ok, message):
    if not ok:
        raise ValueError(message)


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def rel(path):
    return Path(path).resolve().relative_to(ROOT).as_posix()


def ndjson(data):
    return [json.loads(line) for line in data.decode("utf-8").splitlines() if line.strip()]


def fleet_specs():
    """Codes, names and map colours of the five vehicles, as the Fleet-Orders map draws them."""
    text = FLEET_JS.read_text(encoding="utf-8")
    specs = {}
    for m in re.finditer(r'\{id:"[^"]+",kind:"(\w+)",code:"([A-Z0-9]+)",name:"([^"]+)",origin:"(\w+)",asset:"\w+",'
                         r'speed:([0-9.]+),color:"(#[0-9a-f]{6})"\}', text):
        specs[m[2]] = dict(kind=m[1], name=m[3], home=m[4], speed=float(m[5]), color=m[6])
    need(len(specs) == 5, "square_fleet_dispatch.js no longer lists the five vehicle specs")
    return specs


def read_run(folder):
    folder = Path(folder)
    run = json.loads((folder / "run.json").read_bytes())
    need(run.get("schema") == "loadwise-lwfc-run/1", "run.json is not an LWFC run receipt")
    need(run.get("mode") == "qnx-guest" and (run.get("controller") or {}).get("identity", {}).get("system") == "QNX",
         "This page shows QNX guest runs only; a host stand-in run is not QNX evidence")
    need(run.get("status") == "completed", "The run did not complete")
    # The runner recorded the SHA-256 of every file it wrote; the page refuses a folder whose files changed since.
    files = {}
    for name, digest in sorted(run["files_sha256"].items()):
        data = (folder / name).read_bytes()
        need(sha256(data) == digest, f"{name} differs from the digest in run.json")
        files[name] = data
    for name in ("run.json", "check.json", "fault.json"):
        if (folder / name).is_file():
            files[name] = (folder / name).read_bytes()
    return run, files


def plant_columns(records, vehicles, cells):
    """The plant's 100 ms samples as columns (numbers exactly as recorded) and change lists for text fields."""
    veh_num, veh_text = ("x", "y", "yaw", "v", "lease_ms"), ("zone", "node", "next", "state", "load", "motion", "end", "reason",
                                                          "version", "followed", "task", "silent")
    cell_num = ("pos", "lease_ms")
    out = {"veh": {v: {k: [] for k in veh_num} | {"changes": {k: [] for k in veh_text}} for v in vehicles}, "cell": {}}
    for c in cells:
        out["cell"][c] = {k: [] for k in cell_num} | {"changes": {}}
    count = {k: 0 for k in list(vehicles) + list(cells)}
    events = []
    for r in records:
        if r["kind"] == "event":
            events.append(r)
            continue
        if r["kind"] not in ("veh", "cell"):
            continue
        key = r["id"]
        need(r["t"] == count[key] * STEP_MS, f"plant sample of {key} at {r['t']} ms is not the next 100 ms sample")
        count[key] += 1
        if r["kind"] == "veh":
            col = out["veh"][key]
            for k in veh_num:
                col[k].append(r[k])
            fields = veh_text
        else:
            col = out["cell"][key]
            for k in cell_num:
                col[k].append(r[k])
            fields = [k for k in r if k not in ("t", "kind", "id") + cell_num]
            for k in fields:
                col["changes"].setdefault(k, [])
        for k in fields:
            changes = col["changes"][k]
            if not changes or changes[-1][1] != r[k]:
                changes.append([count[key] - 1, r[k]])
    n = set(count.values())
    need(len(n) == 1 and n.pop() > 1, "every vehicle and cell needs the same number of plant samples")
    out["n"] = count[vehicles[0]]
    return out, events


def journal_anchors(run_id, frames, records, vehicles, forged):
    """Host send time of the last observation processed before each journal record, and host receipt of the reply to
    the next observation processed after it within the same incarnation (both host monotonic ns after the shift start)."""
    sent, reply = {}, {}
    for r in frames:
        t = r["f"].split(" ")
        if r["ch"] != "main" or len(t) < 4 or t[0] != "LWFC1" or t[2] != run_id:
            continue
        if r["dir"] == "tx" and t[1] == "VOBS" and len(t) == 14:
            sent.setdefault(int(t[3]), (r["ns"], t))
        elif r["dir"] == "rx" and t[1] == "VCMD" and len(t) == 12:
            reply.setdefault(int(t[3]), r["ns"])
    wire = {v: [] for v in vehicles}
    for seq in sorted(sent):
        ns, t = sent[seq]
        if t[4] in wire and seq in reply and seq not in forged:
            key = (t[5], t[6], fmt17(t[7]), fmt17(t[8]), fmt17(t[9]), fmt17(t[11]), t[12], t[13])
            wire[t[4]].append((key, seq, ns, reply[seq]))
    journal = {v: [] for v in vehicles}
    for i, r in enumerate(records):
        f = r["f"]
        if r["cls"] == "I" and f[0] == "VOBS" and len(f) == 10:
            journal[f[1]].append((tuple(f[2:]), i))
    match = {}  # journal record index -> (seq, sent ns, reply ns)
    for v in vehicles:
        j, exp = 0, journal[v]
        for key, seq, ns, rx in wire[v]:
            k = next((n for n in range(j, min(j + 4, len(exp))) if exp[n][0] == key), None)
            if k is None:
                continue
            match[exp[k][1]] = (seq, ns, rx)
            j = k + 1
    inc, incarnation = [], 0
    for r in records:
        if r["cls"] == "W" and r["f"][0] == "BOOT":
            incarnation = int(r["f"][1])
        inc.append(incarnation)
    lo, best = [None] * len(records), None
    for i in range(len(records)):
        lo[i] = best
        if i in match and (best is None or match[i][1] > best[1]):
            best = (match[i][0], match[i][1])
    hi, best = [None] * len(records), None
    for i in range(len(records) - 1, -1, -1):
        if i + 1 < len(records) and inc[i + 1] != inc[i]:
            best = None
        hi[i] = best
        if i in match and (best is None or match[i][2] < best[1]):
            best = (match[i][0], match[i][2])
    return lo, hi, inc, len(match), sum(len(w) for w in wire.values())


def super_rows(lines):
    """lwfc_super output lines: LWFC1 <PROC> <guest_ms> <EVENT> <name> <pid> <detail>."""
    out = []
    for n, row in enumerate(lines):
        t = row["line"].split(" ")
        if len(t) == 7 and t[0] == "LWFC1" and t[2].isdigit() and t[5].isdigit():
            out.append(dict(n=n, ns=row["ns"], proc=t[1], g=int(t[2]), event=t[3], name=t[4], pid=int(t[5]), detail=t[6]))
    return out


def detail(text):
    return dict(p.split("=", 1) for p in text.split(",") if "=" in p)


def group_of(path, record):
    """The group a linked source belongs to: build (programs and headers, compared with the run's build receipt), run
    (host scripts, compared with run.json), plan (plan.json, compared with the registration the run confirms) or tree."""
    return record or ("plan" if path == PLAN_SOURCE else "tree")


def plan_as_registered(plan, run, check):
    """plan.json holds the registration this run's check.json confirmed: the registration time, the digest of the
    shift (and of the fault matrix for a fault run) and, as build() already requires, the five ELFs and build receipt."""
    reg = (check or {}).get("checks", {}).get("registration", {})
    bound = plan.get("registered_sha256", {})
    shift = run["shift"]
    ok = (reg.get("ok") and plan.get("registered_utc") and reg.get("plan_registered_utc") == plan["registered_utc"]
          and reg.get("bound_by_plan_digest") and reg.get("shift") == shift["path"]
          and bound.get(shift["path"]) == reg.get("shift_sha256") == shift["sha256"]
          and (reg.get("registered_build") or {}).get("ok"))
    if run.get("fault"):
        ok = ok and bound.get("results/lwfc/faults.json") == reg.get("faults_sha256") == run["fault"]["faults_sha256"]
    return bool(ok)


def runner_after_registration(run, digest):
    """The number of an earlier registered batch (which also started after registration) that ran a different
    run_shift.py without the host-clock record, when this run's runner and this tree's file have that record (20e7fbd);
    else None."""
    if not run.get("host_clock") or HOST_CLOCK_RECORD not in (ROOT / RUNNER).read_text(encoding="utf-8"):
        return None
    for b in batches():
        if any(r["run"] == run["run_id"] for r in b["runs"]):
            return None
        for r in b["runs"]:
            earlier = json.loads((ROOT / r["folder"] / "run.json").read_bytes())
            if not earlier.get("host_clock") and earlier.get("sources_sha256_lf", {}).get(RUNNER) not in (None, digest):
                return b["number"]
    return None


def source_rows(run, files, registered, plan, check):
    """Each linked source with its SHA-256 after LF normalisation, compared with the digest the run recorded for it:
    the build receipt for the programs and headers, run.json for the host scripts. A registered run's page states for
    each group only what is compared here, and the exporter refuses the page unless every comparison holds."""
    receipt = json.loads(files[BUILD_RECEIPT]) if BUILD_RECEIPT in files else {}
    built, hosted = receipt.get("source_sha256_lf", {}), run.get("sources_sha256_lf", {})
    elfs = {k: v["guest_roundtrip_sha256"] for k, v in run["controller"]["binaries"].items() if v["guest_roundtrip_sha256"] == v["local_sha256"]}
    rows = []
    for path, what, elf in SOURCES:
        need((ROOT / path).is_file(), f"missing source {path}")
        digest = sha256((ROOT / path).read_bytes().replace(b"\r\n", b"\n"))
        record = "build" if path in built else "run" if path in hosted else None
        same = None if record is None else digest == (built if record == "build" else hosted)[path]
        group = group_of(path, record)
        if registered and record == "build":
            need(same, f"{path} differs from the build receipt of this registered run: link the registered build's copy, not this tree")
        if registered and record == "run":
            need(same, f"{path} differs from run.json of this registered run: the page says its host scripts are as run")
        if registered and group == "plan":
            need(plan_as_registered(plan, run, check), "plan.json does not hold the registration this run's check.json confirms")
        row = dict(path=path, what=what, sha256_lf=digest, record=record, same=same, group=group)
        earlier = runner_after_registration(run, digest) if registered and path == RUNNER else None
        if earlier:
            row["after_registration"] = dict(commit="20e7fbd", earlier_batch=earlier)
        if elf:
            need(record == "build" or not registered, f"{path} is not in the build receipt of the registered run")
            need(elf in elfs, f"{elf}: the deployed ELF differs after the guest round trip")
            row.update(elf=elf, elf_sha256=elfs[elf])
        rows.append(row)
    return rows


def source_claims(rows, source, fault):
    """What the page says about each group of a registered run's sources, built from the comparisons in source_rows."""
    m = re.match(r"(\S+) at ([0-9a-f]{7,40})\b", source)
    need(m, "plan.json registered_build.source does not name a branch and commit: " + source)
    build = "%s %s" % (m[1], m[2][:7])
    groups = {r["group"] for r in rows}
    need(groups <= {"build", "run", "plan", "tree"} and "build" in groups, "a registered page links its programs and headers")
    runner = next((r for r in rows if r.get("after_registration")), None)
    later = ("; %s includes %s, the runner's host-clock record, committed after registration: registered batch %d ran "
             "the copy before it" % (Path(runner["path"]).name, runner["after_registration"]["commit"],
                                     runner["after_registration"]["earlier_batch"])) if runner else ""
    programs = "Programs and headers: identical to the registered build, %s (each equals the run's build receipt, %s)." % (build, BUILD_RECEIPT)
    host = "Host scripts: as run (each equals run.json sources_sha256_lf)%s." % later
    plan = ("plan.json: as registered (its registration time, the %s and the five ELF digests are the ones this run's "
            "check.json and build receipt confirm)." % ("shift and fault-matrix digests" if fault else "shift digest"))
    tree = "Page tools and notes: this tree, not part of the run."
    note = [programs] + ([host] if "run" in groups else []) + ([plan] if "plan" in groups else []) + \
           ([tree] if "tree" in groups else []) + ["Each program shows the SHA-256 of the ELF that ran (run.json)."]
    return dict(note=" ".join(note),
                qnx_card="Sources: programs and headers identical to the registered build, %s (by the run's build "
                         "receipt); each program's ELF SHA-256 is from run.json." % build,
                host_card="Sources: as run (run.json)%s." % later if "run" in groups else None)


def static_lists(payload):
    """The raw-file and source lists as HTML links, so a static reader of the page sees every file it links."""
    raw = "".join('<li><a href="../%s"><code>%s</code></a><span class="meta" title="%s"> %s B · sha256 %s…</span></li>'
                  % (escape(f["path"]), escape(f["name"]), f["sha256"], f"{f['bytes']:,}", f["sha256"][:16]) for f in payload["raw"])
    status = {"build": "equals the run's build receipt", "run": "equals run.json sources_sha256_lf"}
    registered = payload["run"]["registered"]
    items = []
    for s in payload["sources"]:
        note = (" · " + status[s["record"]] if s["same"] else " · differs from the digest the run recorded" if s["record"]
                else " · as registered: check.json confirms its registration" if registered and s["group"] == "plan"
                else " · this tree, not part of the run")
        if s.get("after_registration"):
            note += " · includes %s, committed after registration" % s["after_registration"]["commit"]
        elf = ('<span class="sha" title="SHA-256 of the deployed ELF %s, equal on the guest after the round trip: %s"> · ELF %s…</span>'
               % (s["elf"], s["elf_sha256"], s["elf_sha256"][:12])) if s.get("elf") else ""
        state = "unrecorded" if s["record"] is None else "equals" if s["same"] else "differs"
        items.append('<li data-source="%s" data-status="%s" data-group="%s"><a href="../%s"><code>%s</code></a><span class="meta" title="SHA-256 (LF) %s"> %s%s</span>%s</li>'
                     % (escape(s["path"]), state, s["group"], escape(s["path"]), escape(s["path"]), s["sha256_lf"], escape(s["what"]), note, elf))
    return raw, "".join(items)


def build(folder):
    folder = (ROOT / folder).resolve() if not Path(folder).is_absolute() else Path(folder).resolve()
    run, files = read_run(folder)
    run_id = run["run_id"]
    model = Model()
    need(model.site_sha256 == run["site_sha256"] == lf_sha256(SITE),
         "The run, the LWFC site model and the survey on disk must be the same survey")
    site = json.loads(SITE.read_bytes())
    specs = fleet_specs()
    vehicles = [v[0] for v in model.fleet]
    cells = [c[0] for c in model.cells]
    classes = ("carrier", "forklift", "scout")
    fleet = []
    for vid, cls, home, speed in model.fleet:
        s = specs[vid]
        need(s["kind"] == classes[cls] and abs(s["speed"] - speed) < 1e-9, f"{vid} differs between the map and the LWFC model")
        fleet.append(dict(id=vid, kind=s["kind"], name=s["name"], color=s["color"], home=model.stations[home][0],
                          radius_m=model.disc_radius[cls], speed_mps=speed))

    plant = ndjson(gzip.decompress(files["plant.ndjson.gz"]))
    need(plant and plant[0].get("kind") == "header" and plant[0].get("run") == run_id, "plant.ndjson.gz has no header for this run")
    columns, plant_events = plant_columns(plant[1:], vehicles, cells)
    frames = ndjson(gzip.decompress(files["frames.ndjson.gz"]))
    journal_name = next(n for n in files if n.startswith("controller/guest/") and n.endswith(".journal.gz"))
    lines = gzip.decompress(files[journal_name]).decode("ascii").split("\n")
    lines = [l for l in lines if l.strip()]
    records, bad = parse_journal(lines)
    need(bad is None, f"{journal_name}: line {bad} fails its checksum")
    forged = {e["seq"] for e in plant_events if e.get("what") == "forged" and e.get("why") != "replayed_seq" and e.get("seq") is not None}
    lo, hi, inc, matched, answered = journal_anchors(run_id, frames, records, vehicles, forged)
    need(matched == answered, f"{answered - matched} answered observations have no journal record")

    supers = ndjson(files["controller/super.ndjson"])
    srows = super_rows(supers)
    traffic_pid = {}
    for s in srows:
        if s["name"] == "lwfc_traffic" and s["event"] == "READY":
            traffic_pid[int(detail(s["detail"])["incarnation"])] = s["pid"]
    for n in sorted(set(inc)):
        need(n in traffic_pid, f"no lwfc_traffic READY line names incarnation {n}")

    rows = []
    for i, r in enumerate(records):
        if r["cls"] not in ("W", "D"):
            continue
        a, b = lo[i], hi[i]
        pos = b[1] if b else a[1] if a else 0
        f = r["f"]
        alert = f[0] in JOURNAL_ALERTS or (f[0] == "PERMIT" and r["cls"] == "D" and len(f) == 7 and f[2] == "STOP")
        rows.append(dict(k="J", pos=pos, text=r["line"], g=r["ms"], name="lwfc_traffic", pid=traffic_pid[inc[i]], inc=inc[i],
                         line=i + 1, lo=a[1] if a else None, lo_seq=a[0] if a else None, hi=b[1] if b else None,
                         hi_seq=b[0] if b else None, alert=alert))
    for s in srows:
        if s["event"] == "STATS":
            continue
        d = detail(s["detail"])
        alert = s["event"] in SUPER_ALERTS or (s["event"] == "STATE" and d.get("to") in ("FAULT", "JAM_HOLD"))
        rows.append(dict(k="S", pos=s["ns"], text=supers[s["n"]]["line"], g=s["g"], name=s["name"], pid=s["pid"], line=s["n"] + 1,
                         alert=alert))
    actions = ndjson(files["actions.ndjson"])
    for a in actions:
        if a["kind"] == "control" and a.get("sent_ns") is not None:
            rows.append(dict(k="H", pos=a["sent_ns"], text="echo '%s' > /dev/lwfc/control" % a["line"], exit=a.get("exit"),
                             done=a.get("done_ns"), act=a["n"], alert=a["line"] in ("ESTOP", "RESUME")))
        elif a["kind"] == "fault" and a.get("sent_ns") is not None:
            # The guest command run_shift.py Controller.fault() sends for this action record (the record keeps its fields).
            target = a["process"] + (" " + a["args"] if a.get("args") else "")
            if a.get("fault") == "kill":
                command = "kill -%s %d" % ("9" if a["signal"] == "KILL" else a["signal"], a["pid"])
            elif a.get("fault") == "stop_cont":
                command = "kill -STOP %d && echo LWFC_STOPPED; sleep %g; kill -CONT %d && echo LWFC_CONTINUED" % (a["pid"], a["stop_ms"] / 1000.0, a["pid"])
            else:
                raise ValueError("unknown fault action record %r" % a.get("fault"))
            rows.append(dict(k="H", pos=a["sent_ns"], text=command, target=target, exit=a.get("exit"), done=a.get("done_ns"), act=a["n"], alert=True))
    for e in plant_events:
        if e["what"] in ("inject_start", "inject_end", "forged"):
            text = "plant %s %s" % (e["what"], " ".join("%s=%s" % (k, e[k]) for k in e if k not in ("t", "kind", "what")))
            rows.append(dict(k="P", pos=e["t"] * 1_000_000, text=text.strip(), alert=True))
    rank = {"H": 0, "P": 1, "S": 2, "J": 3}
    rows.sort(key=lambda r: (r["pos"], rank[r["k"]], r.get("line") or r.get("act") or 0))

    snapshots = []
    for a in actions:
        if a["kind"] == "snapshot" and a.get("exit") == 0:
            snapshots.append(dict(tag=a["tag"], file="controller/snapshot-%s.txt" % a["tag"], sent_ns=a["sent_ns"], done_ns=a["done_ns"],
                                  text=files[a["file"]].decode("ascii")))
    need(snapshots and snapshots[0]["done_ns"] is None, "the first snapshot must be the boot snapshot taken before the shift")
    run_shift = (ROOT / "runtime/lwfc/run_shift.py").read_text(encoding="utf-8")
    need("cat /dev/lwfc/fleet; echo '# --- cells'; cat /dev/lwfc/cells; echo '# --- orders'; cat /dev/lwfc/orders; " in run_shift
         and "echo '# --- pidin'; pidin -F '%a %b %N %p %J %B'" in run_shift, "run_shift.py changed its snapshot command")
    need('"kill -%s %d" % ("9" if action["signal"] == "KILL" else action["signal"], pid)' in run_shift
         and '"kill -STOP %d && echo LWFC_STOPPED; sleep %g; kill -CONT %d && echo LWFC_CONTINUED" % (pid, seconds, pid)' in run_shift
         and "echo '%s' > /dev/lwfc/control" in run_shift
         and 'self.ctl.run("%s", timeout=20)' % PIDIN_INFO[1] in run_shift, "run_shift.py changed its guest commands")

    check = json.loads(files["check.json"]) if "check.json" in files else None
    plan = json.loads(PLAN.read_bytes())
    fault = json.loads(files["fault.json"]) if "fault.json" in files else None
    shift = json.loads(files["shift.json"])
    end_ns = max([(columns["n"] - 1) * STEP_MS * 1_000_000] + [r["pos"] for r in rows])
    binaries = {k: v["guest_roundtrip_sha256"] for k, v in run["controller"]["binaries"].items() if v["guest_roundtrip_sha256"] == v["local_sha256"]}
    # A registered run: registered in plan.json before it started, and confirmed so by its own check.json.
    registration = (check or {}).get("checks", {}).get("registration", {})
    registered = bool(run.get("purpose") == REGISTERED and plan.get("registered_utc") and registration.get("ok")
                      and registration.get("started_after_registration") and registration.get("plan_registered_utc") == plan["registered_utc"])
    build_info = None
    if registered:
        registered_build = plan["registered_build"]
        need(binaries == registered_build["elf_sha256"] and run["controller"]["build_receipt_sha256"] == registered_build["build_receipt_sha256"]
             == sha256(files[BUILD_RECEIPT]), "the registered run's ELFs or build receipt differ from plan.json registered_build")
        found = batches()
        mine = batch_of(run_id, found)
        need(mine is not None, f"{run_id} is not in a whole registered batch")
        build_info = dict(source=registered_build["source"], receipt=BUILD_RECEIPT, batch=mine["number"], batches=len(found),
                          batch_passed=mine["passed"], batch_total=mine["total"], batch_summary=summary(found))
    sources = source_rows(run, files, registered, plan, check)
    if build_info:
        build_info["claims"] = source_claims(sources, build_info["source"], bool(run.get("fault")))
    load = run.get("host_load")
    raw = [dict(path=rel(folder / name), name=name, bytes=len(data), sha256=sha256(data)) for name, data in sorted(files.items())]
    payload = {
        "schema": SCHEMA,
        "run": dict(folder=rel(folder), id=run_id, mode=run["mode"], label=run["label"], purpose=run.get("purpose"), motion=run["motion"],
                    started_utc=run["started_utc"], finished_utc=run["finished_utc"], identity=run["controller"]["identity"],
                    binaries=binaries, registered=registered, registered_build=build_info,
                    host_clock=run.get("host_clock"),
                    host_load=None if not load else {k: load[k] for k in ("p50", "p95", "max", "samples", "quantiles", "source", "file", "note")},
                    shift=dict(id=shift["id"], duration_s=run["shift"]["duration_s"], orders=len([o for o in shift["operator"] if o["line"].startswith("ORDER ")])),
                    fault=dict(id=fault["id"], spec=fault["spec"]) if fault else None, clocks=run["clocks"],
                    plan_registered_utc=plan.get("registered_utc"), journal=journal_name, journal_lines=len(records),
                    journal_incarnations=sorted(set(inc)), traffic_pids={str(k): v for k, v in sorted(traffic_pid.items())},
                    answered_observations=answered),
        "check": None if check is None else dict(verdict=check["verdict"], checked_utc=check["checked_utc"],
                                                 checks={k: bool(v.get("ok")) for k, v in check["checks"].items()},
                                                 counts=check["counts"], separation=check["checks"].get("separation", {}).get("min_gap_m"),
                                                 orders=[check["checks"]["orders"].get("done"), check["checks"]["orders"].get("orders")],
                                                 replay=check["checks"].get("replay", {}).get("result"),
                                                 replay_records=check["checks"].get("replay", {}).get("compared"),
                                                 wire=check["checks"].get("wire_vs_journal", {}).get("compared"),
                                                 estop_rest_ms=(check["checks"].get("estop") or {}).get("fleet_at_rest_after_ms")),
        "site": {k: site[k] for k in ("name", "bounds_xy_m", "court_bounds_xy_m", "banks", "departments", "portals", "fixtures",
                                     "stations", "nodes", "edges")},
        "fleet": fleet,
        "cells": dict(door_f=dict(edge=model.edges[model.gate_edge][0], portal=next(e["gate"] for e in site["edges"] if e.get("gate"))),
                      lift_w=dict(node=model.nodes[model.lift_node][0], edge=model.edges[model.lift_edge][0]),
                      conveyor_b=dict(node=model.nodes[model.conveyor_node][0])),
        "plant": dict(step_ms=STEP_MS, n=columns["n"], label=plant[0]["label"], veh=columns["veh"], cell=columns["cell"]),
        "end_ns": end_ns,
        "feed": rows,
        "super": [[s["ns"], s["line"]] for s in supers],
        "snapshots": snapshots,
        "snapshot_command": SNAPSHOT_COMMAND,
        "slog2": dict(file="controller/slog2info.txt", text=files["controller/slog2info.txt"].decode("ascii")),
        "pidin_info": None if PIDIN_INFO[0] not in files else dict(file=PIDIN_INFO[0], command=PIDIN_INFO[1],
                                                                   text=files[PIDIN_INFO[0]].decode("ascii")),
        "raw": raw,
        "sources": sources,
    }
    text = json.dumps(payload, separators=(",", ":"), allow_nan=False)
    for pattern in PRIVATE:
        found = pattern.search(text)
        need(found is None, f"Private-looking text in the page data: {found and found[0]!r}")
    return payload, text


def render(folder=RUN):
    payload, data = build(folder)
    html = (STATIC / "factory_control.html").read_text(encoding="utf-8")
    style = display_font() + "\n" + (STATIC / "factory_control.css").read_text(encoding="utf-8")
    script = (STATIC / "factory_control.js").read_text(encoding="utf-8")
    run = payload["run"]
    raw_list, source_list = static_lists(payload)
    reg = run["registered_build"]
    if reg:
        # Each group's statement, as source_rows compared it (source_claims).
        note = reg["claims"]["note"]
    else:
        note = ("Files of the current tree. Each one the run recorded a digest for says whether it still equals that digest; "
                "each program shows the SHA-256 of the ELF that ran.")
    replacements = {
        "/*STYLE*/": style,
        "/*SCRIPT*/": script,
        "{{DATA}}": data.replace("<", "\\u003c"),
        "{{RUN_ID}}": run["id"],
        "{{RELEASE}}": "%s %s" % (run["identity"]["system"], run["identity"]["release"]),
        "{{KIND}}": "registered" if run["registered"] else "development pilot",
        "{{CLAIM}}": "One %s factory shift, decided on QNX 8.0" % ("registered" if run["registered"] else "recorded"),
        "{{RAW_FILES}}": raw_list,
        "{{SOURCE_FILES}}": source_list,
        "{{SOURCE_NOTE}}": escape(note),
    }
    for key in replacements:
        need(key in html, f"template has no {key}")
    need("</style" not in style.lower() and "</script" not in script.lower(), "inline code must not close its element")
    pattern = re.compile("|".join(re.escape(k) for k in replacements))
    return pattern.sub(lambda m: replacements[m[0]], html).encode("utf-8")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("--run", default=RUN, help="recorded QNX guest run folder (default %(default)s)")
    cli.add_argument("--check", action="store_true", help="fail unless submission/Factory-Control.html is current")
    args = cli.parse_args()
    result = render(args.run)
    if args.check:
        if not PAGE.is_file() or PAGE.read_bytes() != result:
            raise SystemExit("Regenerate submission/Factory-Control.html: python -m operator_ui.export_factory_control")
    else:
        PAGE.write_bytes(result)
    print(PAGE.name, len(result), "bytes", sha256(result))
