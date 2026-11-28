"""Assemble the single-page LoadWise Rover site from the audited standalone pages and native QNX receipts."""
import argparse
import base64
import gzip
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from isaac_bridge.command_witness import for_frame
from operator_ui.display_font import display_font
from operator_ui.gpu_turn_records import build as gpu_turn_records
from operator_ui.scout_studio_records import build as scout_studio_records
from operator_ui.warehouse_records import build as warehouse_records
from operator_ui.lift_records import build as lift_records
from runtime.check_route_observer import ARCHIVED_PROOF, verify as verify_route_observer

STATIC = ROOT / "operator_ui/static"
OUTPUT = ROOT / "submission/LoadWise-Rover.html"
# The site embeds these files byte for byte. Their own browser receipts stay valid.
PAGES = {"drive": "Drive-3D.html", "rack": "Rack-Decision.html", "replay": "Simulation-Desk.html",
         "scoutqnx": "Scout-QNX.html", "scout": "Scout-Floor.html"}
API_SOURCES = ("runtime/governord.cpp", "runtime/reply_probe.cpp", "runtime/scout_balance.cpp", "runtime/scout_statusd.cpp",
               "runtime/scout_probe.cpp")
API_GROUPS = (
    ("Synchronous message passing", ("MsgSend", "MsgReceive", "MsgReply", "MsgError")),
    ("Channels and connections", ("ChannelCreate", "ConnectAttach", "_NTO_CHF_FIXED_PRIORITY", "_NTO_SIDE_CHANNEL")),
    ("Timer pulse on the monotonic clock", ("timer_create", "timer_settime", "SIGEV_PULSE_INIT", "MsgReceivePulse", "CLOCK_MONOTONIC",
                                            "TIMER_ABSTIME", "TIMER_TOLERANCE")),
    ("Bounded blocking", ("TimerTimeout", "_NTO_TIMEOUT_SEND", "_NTO_TIMEOUT_REPLY")),
    ("Scheduling and supervision", ("sched_setscheduler", "waitpid", "mlockall")),
    ("Resource manager", ("resmgr_attach", "iofunc_func_init", "iofunc_attr_init", "dispatch_create", "dispatch_block",
                          "dispatch_handler", "resmgr_detach")),
    ("Device control and shared memory", ("devctl", "shm_open", "mmap")),
    ("System log", ("slog2_register", "slog2f")),
    ("Least privilege", ("procmgr_ability", "setuid", "setgid")),
)
# The scout governor as a service: the conditions of the registered interference series, in the order they ran.
SERVICE_LABELS = {"quiet": "Nothing else running", "tick-timer": "Nothing else running, ordinary timer",
                  "clients-below": "Four status clients at a lower priority", "clients-equal": "Four status clients at the intake's priority",
                  "observer-loss": "Status server killed and restarted", "governor-stall": "Governor made to stall on tick 1000",
                  "spin-below": "Two threads spinning in user code"}
SUITE = (("hello", "Native executable"), ("legacy_decisions", "Braking decisions"), ("starter_124_checks", "Starter governor checks"),
         ("lw1_checks", "LW1 protocol checks"), ("lw2_checks", "LW2 route checks"), ("route_and_steering", "Route and steering cases"),
         ("reply_after_receive", "Server stalls after receive"), ("receiver_supervision", "Receiver supervision"))
PROFILES = (("low_centered", "Low, centered"), ("raised_centered", "Raised, centered"), ("raised_offset", "Raised, offset right"))
MORE = (("Takeover-Replay.html", "Control takeover", "six native runs, 20 ms apart: dock, line crossing, rollover"),
        ("Rack-Decision.html", "Rack decision", "nine matched native policy pairs against a time budget"),
        ("Aisle-Crossing.html", "Aisle crossing", "three native trips past a crossing cart"),
        ("Blind-Corner.html", "Blind corner", "four native trials at a 0.45 m visibility limit"),
        ("Grade-Drive.html", "Uphill and downhill", "one QNX executable commands both axles on 7% grades"),
        ("Downhill-Drive.html", "Rolling downhill", "two QNX axle-reference runs on a fixed grade"),
        ("Forklift-Replay.html", "Pallet pickup", "two QNX lockstep drives with a free pallet"),
        ("Chicane-Challenge.html", "Chicane challenge", "chase view of the chicane runs under QNX and host control"),
        ("Scout-Factory.html", "Scout with the earlier hands", "host control: pick, carry and place and the first loaded falls, before the hand guides"))
RECEIPT = ROOT / "results/rover-site/browser.json"
PAGE_LIMIT = 40 * 1024 * 1024


def check(ok, message):
    if not ok:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


class Receipts:
    """Read repository records and remember exactly which bytes informed the page."""

    def __init__(self):
        self.used = {}

    def raw(self, path):
        if path == "docs/QNX_RUNTIME.md":
            # The released browser receipt records this path as it existed at c3d7676.
            # The current manual links readers to the original, byte-identical version.
            data = (ROOT / "docs/QNX_RUNTIME.c3d7676.md").read_bytes()
            check(sha(data) == "aef132542f06643eabfb510d3a72af67135b21d678a17b93b7aab76679ebcdb7",
                  "Historical QNX build manual differs from the released portal source")
        else:
            data = (ROOT / path).read_bytes()
        self.used[path] = sha(data)
        return data

    def json(self, path):
        return json.loads(self.raw(path))

    def record(self, path):
        return {"path": path, "sha256": self.used[path]}


def humanize(name):
    words = name.replace("_", " ")
    return words[0].upper() + words[1:]


def platform(receipts):
    path = "results/qnx_preflight/commissioned.json"
    data = receipts.json(path)
    guest = data["guest"]
    check(guest["status"] == "qnx8_x86_64_identified" and data["sdp"]["status"] == "x86_64_target_enumerated"
          and data["ready_to_attempt_native_proof"] is True, "Preflight does not identify a commissioned QNX 8 guest")
    return {"guest": {"system": "QNX", "release": guest["release"], "machine": guest["machine"], "processor": guest["arch"]},
            "compiler_version": data["sdp"]["compiler_version"], "targets": data["sdp"]["targets"],
            "software_center_version": data["software_center"]["version"], "virtualbox_version": data["virtualbox"]["version"],
            "profile": data["profile"], "host_os": data["host_os"], "host_arch": data["host_arch"],
            "measured_utc": data["measured_utc"], "record": receipts.record(path)}


def suite(receipts):
    path = "results/qnx_native/trial04/proof.json"
    data = receipts.json(path)
    steps = {step["step"]: step for step in data["steps"]}
    check(data["status"] == "passed" and data["native_suite"] == "passed" and all(step["exit"] == 0 for step in data["steps"]),
          "Native proof did not pass every step")
    check(data["local_bundle_sha256"] == data["guest_roundtrip_sha256"], "Guest executables differ from the built bundle")
    items = []
    for key, label in SUITE:
        step = steps[key]
        check(step["observations_match"] is True, "Unmatched native observation: " + key)
        lines = step["stdout"].strip().splitlines()
        shown = lines[-1] if key in ("receiver_supervision",) else " | ".join(lines)
        items.append({"key": key, "label": label, "command": data["guest_test_commands"][key], "stdout": shown})
    counts = [int(re.match(r"(?:C\+\+ governor: )?(\d+) ", steps[key]["stdout"]).group(1))
              for key in ("starter_124_checks", "lw1_checks", "lw2_checks")]
    timeout = re.search(r"errno=(\d+) ETIMEDOUT=(\d+) elapsed_ms=(\d+)", steps["reply_after_receive"]["stdout"])
    check(timeout and timeout.group(1) == timeout.group(2), "Reply probe did not return ETIMEDOUT")
    groups = {}
    for name in ("dock", "faults"):
        checks = data[name]["checks"]
        check(all(value is True for value in checks.values()), "Failed native plant check: " + name)
        groups[name] = {"passed": sum(checks.values()), "total": len(checks), "names": [humanize(key) for key in checks],
                        "final_clearance_m": data[name]["final_clearance_m"]}
    return {"run_id": data["run_id"], "status": data["status"], "steps": len(data["steps"]), "build_revision": data["build_revision_declared"],
            "build_log_sha256": data["owner_build_log_sha256"],
            "guest": data["guest_identity"], "items": items, "checks_total": sum(counts),
            "checks_breakdown": [str(n) for n in counts], "reply_timeout_ms": int(timeout.group(3)),
            "dock": groups["dock"], "faults": groups["faults"], "record": receipts.record(path)}


def terminal(receipts, proof_sha):
    path = "results/robot_motion/target-screen.json"
    data = receipts.json(path)
    check(data["proof_sha256"] == proof_sha and all(c["exit_code"] == 0 for c in data["commands"]),
          "Terminal capture is not bound to the native proof")
    return {"capture": data["capture"], "started_utc": data["started_utc"], "guest": data["guest_identity"],
            "commands": [{k: c[k] for k in ("label", "command", "output", "exit_code")} for c in data["commands"]],
            "record": receipts.record(path)}


def missions(receipts):
    path = "results/qnx_curved_replicates/comparison.json"
    data = receipts.json(path)
    runs = [o for o in data["outcomes"] if o["scenario"] == "mission"]
    check(all(o["verified"] is True and o["native_status"] == "passed" for o in data["outcomes"]), "Unverified native mission")
    governed = [o for o in runs if o["policy"] in ("conservative", "adaptive")]
    first = {(o["profile"], o["policy"]): o for o in runs if o["block"] == 1}
    keep = ("outcome", "terminal_sim_s", "roll_deg", "run_id")
    table = [{"profile": key, "label": label, **{policy: {k: first[key, policy][k] for k in keep}
                                                  for policy in ("conservative", "adaptive", "nominal")}} for key, label in PROFILES]
    paired = [{"profile": key, "label": label, "median_s": data["by_profile"][key]["paired_adaptive_minus_fixed_s"]["median"],
               "minimum_s": data["by_profile"][key]["paired_adaptive_minus_fixed_s"]["minimum"],
               "maximum_s": data["by_profile"][key]["paired_adaptive_minus_fixed_s"]["maximum"]} for key, label in PROFILES]
    steps = {o["step_s"] for o in runs}
    check(len(steps) == 1, "Mixed physics steps in the mission comparison")
    return {"governed_planned": len(governed), "governed_docked": sum(o["outcome"] == "docked" for o in governed),
            "nominal_rollovers": sum(o["outcome"] == "rollover" for o in runs if o["policy"] == "nominal"),
            "blocks": len({o["block"] for o in runs}), "step_s": steps.pop(), "table": table, "paired": paired,
            "record": receipts.record(path)}


def chicane(receipts, proof_sha):
    result = {}
    for case in ("early", "late"):
        folder = f"results/chicane/qnx-{case}-2ms/"
        native = receipts.json(folder + "native-session/native.json")
        mission = receipts.json(folder + "mission.json")
        audit = native["command_audit"]
        check(native["status"] == "passed" and native["proof_sha256"] == proof_sha and audit["matched_all"] is True
              and audit["exact_matched_requests_and_replies"] == native["response_count"] and mission["producer"] == "QNX x86_64"
              and native["run_id"] == mission["run_id"], "Chicane trial is not a verified native run: " + case)
        events = mission["events"]
        outcome = (f"Docked at {events['docked_s']:.2f} s, no barrier contact" if mission["terminal_cause"] == "docked" else
                   f"Front-right tire contacted barrier A at {events['contact_s']:.3f} s, then stalled")
        if case == "late":
            check(mission["contact_pairs"] == ["block_a::barrier::body | rover::wheel_fr::tire"], "Unexpected late contact pair")
        timing = native["host_roundtrip_ms"]
        result[case] = {"run_id": native["run_id"], "replies": native["response_count"], "result": outcome,
                        "roundtrip_ms": [timing["p50"], timing["p95"], timing["max"]], "record": receipts.record(folder + "native-session/native.json")}
        result["interface"] = native["interface"]
        result["drive_owner"] = native["drive_owner"]
    result["replies"] = result["early"]["replies"] + result["late"]["replies"]
    return result


def producer_loss(receipts, proof_sha):
    folder = "results/qnx_curved/raised_offset_adaptive_producer-loss/"
    mission = receipts.json(folder + "mission.json")
    native = receipts.json(folder + "native.json")
    check(native["status"] == "passed" and native["proof_sha256"] == proof_sha and native["run_id"] == mission["run_id"]
          and all(mission["torque_checks"].values()) and mission["terminal"]["reason"] == "HOST_EXPIRED"
          and mission["terminal"]["rollover"] is False and mission["completed"] is False, "Producer-loss trial changed")
    timer = re.search(r"MONO\s+\S+\s+(\d+)/(\d+)\s+\d+\s+PULSE", native["pidin"]["stdout"])
    check(timer is not None and "RECEIVE" in native["pidin"]["stdout"], "Governor timer or receive state missing from pidin")
    period = native["packet_timing"]["governor_elapsed_period_ms"]
    return {"run_id": mission["run_id"], "expiry_after_stop_request_ms": mission["expiry_after_stop_request_ms"],
            "command_ttl_ms": mission["command_ttl_ms"], "kill_speed_mps": mission["termination"][0]["speed_mps"],
            "stop_s": mission["terminal"]["time_s"], "pidin": native["pidin"]["stdout"], "timer_period_us": int(timer.group(2)),
            "period_ms": period, "commands": native["packet_timing"]["unique_commands"],
            "record": receipts.record(folder + "mission.json"), "native_record": receipts.record(folder + "native.json")}


def observed_controller_loss(receipts):
    base = "results/qnx-route-observer/"
    folder = base + "trials/producer-loss/"
    trial = receipts.json(folder + "receipt.json")
    audit = receipts.json(base + "audit.json")["producer-loss"]
    verified = verify_route_observer(ROOT / folder)
    check(verified == audit, "Thread-observed controller loss differs from its raw records")
    mission = receipts.json(folder + "mission.json")
    for name in (*trial["artifacts"], mission["physics_step_pacing"]["interval_capture"]["file"]):
        receipts.raw(folder + name)
    receipts.raw(ARCHIVED_PROOF.relative_to(ROOT).as_posix())
    for name in ("runtime/route_observer.cpp", "runtime/run_route_observer.py"):
        receipts.raw(name)
    image = receipts.raw(base + "timeline.png")
    return {**verified, "observer_policy": trial["observer_policy"], "lease_ms": mission["command_ttl_ms"],
            "guest": trial["guest_identity"], "timeline": "data:image/png;base64," + base64.b64encode(image).decode("ascii"),
            "records": [receipts.record(folder + name) for name in ("receipt.json", "threads.csv", "packets.csv.gz", "trace.csv")]}


def freeze(receipts, proof_sha):
    folder = "results/qnx_freeze/trial02/"
    data = receipts.json(folder + "freeze.json")
    window = receipts.json(folder + "pause_window.json")
    check(data["status"] == "passed" and data["proof_sha256"] == proof_sha and all(data["checks"].values())
          and window["status"] == "completed", "Whole-guest pause trial changed")
    return {"run_id": data["run_id"], "pause_s": window["resume_request_host_s"] - window["pause_confirmed_host_s"],
            "passed": sum(data["checks"].values()), "total": len(data["checks"]),
            "names": [humanize(key) for key in data["checks"]], "record": receipts.record(folder + "freeze.json")}


def apis(receipts):
    """Count each QNX call or flag in code, not comments, and remember where a reviewer finds the first one."""
    code = {path: [line.split("//")[0] for line in receipts.raw(path).decode("utf-8").splitlines()] for path in API_SOURCES}
    groups = []
    for title, names in API_GROUPS:
        calls = []
        for name in names:
            pattern = re.compile(r"\b" + re.escape(name) + r"\b")
            sites = [f"{path}:{number}" for path, lines in code.items() for number, line in enumerate(lines, 1) if pattern.search(line)]
            check(sites, "A listed QNX service is no longer in the governor sources: " + name)
            calls.append({"name": name, "count": len(sites), "where": sites[0]})
        groups.append({"title": title, "calls": calls})
    return groups, [receipts.record(path) for path in API_SOURCES]


def build(receipts, build_log_sha):
    """Quote the documented image and compile commands and the compiler invocations recorded for them."""
    paths = ("docs/QNX_VM_WINDOWS.md", "docs/QNX_RUNTIME.md", "results/qnx_crossbuild/native-check-fix/compiler.txt")
    vm, runtime, log = (receipts.raw(path).decode("utf-8") for path in paths)
    compile_command = r".venv\Scripts\python.exe runtime\build.py --qnx-target gcc_ntox86_64"
    image = next((line.strip() for line in vm.splitlines() if line.startswith("mkqnximage --type=vbox --arch=x86_64")), None)
    check(receipts.used[paths[2]] == build_log_sha, "Compiler transcript is not the one bound to the native proof")
    check(image and compile_command in runtime and "Version:  12.2.0" in log, "Documented QNX build commands changed")
    invocations = [line[2:].strip() for line in log.splitlines() if line.startswith("+ ") and "-Vgcc_ntox86_64" in line
                   and line.rstrip().endswith(("\\governord", "\\route_governord"))]
    check(len(invocations) == 2 and all("-D_QNX_SOURCE" in line and "runtime/governord.cpp" in line for line in invocations),
          "Recorded governor compile lines changed")
    return {"image_command": image, "compile_command": compile_command, "invocations": invocations,
            "records": [receipts.record(path) for path in paths]}


def scout(receipts, proof_sha, guest):
    """Four lockstep trials in which the QNX guest issued every wheel torque and lever reference of the two-wheel scout."""
    audit = receipts.json("results/scout-native/audit.json")
    plan = receipts.json("results/scout-native/plan.json")
    check(audit["schema"] == "loadwise-scout-native-audit/1" and len(audit["runs"]) == len(plan["cases"]) * len(plan["steps_s"]),
          "The native scout audit does not cover the registered trials")
    rows = []
    for name, run in audit["runs"].items():
        path = f"results/scout-native/{name}/native.json"
        receipt = receipts.json(path)
        check(receipt["status"] == "completed" and receipt["proof_sha256"] == proof_sha and receipt["guest_identity"] == guest == run["guest"]
              and run["transport"] == "neutrino-msg" and receipt["build"]["binary_sha256"] == run["guest_binary_sha256"]
              and run["native_replies"] == run["replies_equal_to_host_law"] == run["host_replay_replies"] == receipt["samples"],
              "Native scout trial is not a complete, fully matched QNX run: " + name)
        outcomes, gaps = run["comparison"]["outcomes"], run["comparison"]["pose_differences"]
        check(run["events"]["settled_s"] == outcomes["qnx"]["settled_s"] and run["events"]["recovered_s"] == outcomes["qnx"]["upright_hold_s"],
              "Native scout events differ from the pose audit: " + name)
        same = ("the same-session host repeat" if gaps["qnx_vs_host_repeat"]["first_difference"] is None else
                "the archived host run" if gaps["qnx_vs_host_archive"]["first_difference"] is None else None)
        rows.append({"name": name, "mode": run["mode"], "step_ms": round(run["step_s"] * 1000), "replies": run["native_replies"],
                     **outcomes["qnx"], "identical_to": same, "ticks_identical_to_archive": gaps["qnx_vs_host_archive"]["identical_ticks_before"],
                     "host_repeat": outcomes["host_repeat"], "host_archive": outcomes["host_archive"],
                     "roundtrip_p50_ms": run["host_roundtrip_ms"]["p50"], "message_mean_ns": run["guest_message_passing_ns"]["mean"],
                     "stalled_governor_ms": run["stalled_governor_ms"], "record": receipts.record(path)})
    code = [line.split("//")[0] for line in receipts.raw("runtime/scout_balance.cpp").decode("utf-8").splitlines()]
    sites = {name: [number for number, line in enumerate(code, 1) if re.search(r"\b" + name + r"\(", line)]
             for name in ("ChannelCreate", "ConnectAttach", "MsgSend", "MsgReceive", "MsgReply", "TimerTimeout", "sched_setscheduler", "ClockCycles")}
    check(all(sites.values()), "The scout governor no longer calls a listed QNX service")
    spread = lambda key: [min(row[key] for row in rows), max(row[key] for row in rows)]
    return {"question": plan["question"], "ownership": plan["ownership"], "registered_utc": plan["registered_utc"], "rows": rows,
            "total_replies": sum(row["replies"] for row in rows), "guest_binary_sha256": rows[0]["record"] and audit["runs"][rows[0]["name"]]["guest_binary_sha256"],
            "fixtures": {"law_replies": 440, "rejected_streams": 21, "stalled_governor_ms": spread("stalled_governor_ms")},
            "roundtrip_p50_ms": spread("roundtrip_p50_ms"), "message_mean_ns": spread("message_mean_ns"),
            "source": "runtime/scout_balance.cpp", "call_sites": sites,
            "records": [receipts.record("results/scout-native/audit.json"), receipts.record("results/scout-native/plan.json")]}


def arm(receipts, proof_sha, guest):
    """The scout with guide members on its hand slides: registered falls backward and forward, under host control and on QNX commands."""
    base = "results/scout-arm/"
    audit, plan = receipts.json(base + "audit.json"), receipts.json(base + "plan.json")
    check(audit["schema"] == "loadwise-scout-arm-audit/1" and audit["registered_utc"] == plan["registered_utc"]
          and audit["plan_sha256_lf"] == sha((ROOT / base / "plan.json").read_bytes().replace(b"\r\n", b"\n"))
          and set(audit["expectations"]) - {"counts"} == set(plan["expectations"]), "The scout arm audit does not belong to the registered plan")
    counts = audit["expectations"]["counts"]
    check(counts["host_runs"] == plan["runs"]["host"] and counts["qnx_runs"] == plan["runs"]["qnx"], "The scout arm audit does not cover the registered runs")
    rows = []
    for name, cell in audit["cells"].items():
        fall, response, step = name.split("-")
        host = cell["host"]
        check(len(host) == plan["runs"]["host_repeats_per_cell"] and (response == "lever") == all(run["recovered"] for run in host)
              or not audit["expectations"]["righting"]["met"], "Host repeats of a scout arm cell disagree with the audit: " + name)
        row = {"name": name, "fall": fall, "response": response, "step_ms": float(step.removesuffix("ms")), "host_runs": len(host),
               "host_righted": sum(run["recovered"] for run in host), "host_held": sum(run["held_at_end"] for run in host),
               "host_specimen_on_floor": sum(run["specimen_first_floor_contact_s"] is not None for run in host),
               "host_upright_s": sorted(run["upright_hold_s"] for run in host if run["upright_hold_s"] is not None)}
        if "qnx" in cell:
            run = cell["qnx"]
            path = f"{base}native/{fall}/{response}-{step}/native.json"
            receipt = receipts.json(path)
            check(receipt["status"] == "completed" and receipt["proof_sha256"] == proof_sha and receipt["guest_identity"] == guest == run["guest"]
                  and run["transport"] == "neutrino-msg" and receipt["build"]["binary_sha256"] == run["guest_binary_sha256"]
                  and (receipt["direction"], receipt["mode"]) == (fall, response) and receipt["session_id"] == run["session_id"]
                  and run["native_replies"] == run["replies_equal_to_host_law"] == run["host_replay_replies"] == receipt["samples"]
                  and run["events"] == receipt["events"], "Native scout arm trial is not a complete, fully matched QNX run: " + name)
            row["qnx"] = {key: run[key] for key in ("native_replies", "settled_s", "rest_pitch_deg", "wheel_catch_s", "upright_hold_s", "recovered",
                                                     "held_at_end", "specimen_first_floor_contact_s", "arm_first_floor_contact_s",
                                                     "lowest_specimen_bottom_after_disturbance_m", "guide_touched_specimen")}
            row["qnx"].update(roundtrip_p50_ms=run["host_roundtrip_ms"]["p50"], message_mean_ns=run["guest_message_passing_ns"]["mean"],
                              record=receipts.record(path))
        rows.append(row)
    native = [row["qnx"] for row in rows if "qnx" in row]
    check(len(native) == counts["qnx_runs"] and sum(row["native_replies"] for row in native) == counts["qnx_replies_equal_to_host_law"],
          "The scout arm table does not account for every native reply")
    spread = lambda values: [min(values), max(values)]
    forward = [row["qnx"] for row in rows if row["fall"] == "front" and "qnx" in row]
    model = plan["model"]
    return {"question": plan["question"], "registered_utc": plan["registered_utc"], "rows": rows, "runs": counts,
            "total_replies": counts["qnx_replies_equal_to_host_law"],
            "expectations": [{"id": key, "statement": text, **audit["expectations"][key]} for key, text in plan["expectations"].items()],
            "model": {"added_mass_g": model["mass"]["added_mass_g"], "total_mass_g": model["mass"]["total_mass_g"],
                      "earlier_total_mass_g": model["mass"]["earlier_total_mass_g"], "hand_link_mass_g": model["mass"]["hand_link_mass_g"],
                      "grip_slide_friction_n": model["grip_slide_friction"]["newton"], "guides": {k: model["guides"][k] for k in ("lift", "reach", "grip")},
                      "why_one_column": model["guides"]["why_one_column"], "limits": model["limits"]},
            "forward": {"hands_on_floor_s": spread([row["arm_first_floor_contact_s"] for row in forward]),
                        "rest_pitch_deg": spread([row["rest_pitch_deg"] for row in forward]),
                        "lowest_specimen_mm": spread([row["lowest_specimen_bottom_after_disturbance_m"] * 1000 for row in forward])},
            "backward_rest_pitch_deg": spread([row["qnx"]["rest_pitch_deg"] for row in rows if row["fall"] == "back" and "qnx" in row]),
            "roundtrip_p50_ms": spread([row["roundtrip_p50_ms"] for row in native]), "message_mean_ns": spread([row["message_mean_ns"] for row in native]),
            "pilots": plan["pilots"]["designs"], "source": "gazebo_bridge/scout_arm_model.py",
            "records": [receipts.record(base + "audit.json"), receipts.record(base + "plan.json")]}


def balanced(receipts, proof_sha, guest):
    """The balanced scout with guided hands: the whole factory transfer and the loaded falls, under host control and on QNX commands."""
    base = "results/scout-balanced/"
    audit, plan = receipts.json(base + "audit.json"), receipts.json(base + "plan.json")
    check(audit["schema"] == "loadwise-scout-balanced-audit/1" and audit["registered_utc"] == plan["registered_utc"]
          and audit["plan_sha256_lf"] == sha((ROOT / base / "plan.json").read_bytes().replace(b"\r\n", b"\n"))
          and set(audit["expectations"]) - {"counts"} == set(plan["expectations"]), "The balanced scout audit does not belong to the registered plan")
    counts = audit["expectations"]["counts"]
    check(counts["runs"] == plan["runs"]["total"], "The balanced scout audit does not cover the registered runs")

    def native(run, path, course):
        receipt = receipts.json(path)
        check(receipt["status"] == "completed" and receipt["proof_sha256"] == proof_sha and receipt["guest_identity"] == guest == run["guest"]
              and run["transport"] == "neutrino-msg" and receipt["build"]["binary_sha256"] == run["guest_binary_sha256"]
              and receipt["course"] == course and receipt["session_id"] == run["session_id"]
              and run["native_replies"] == run["replies_equal_to_host_law"] == run["host_replay_replies"] == receipt["samples"]
              and run["events"] == receipt["events"], "Native balanced scout trial is not a complete, fully matched QNX run: " + path)
        return dict(native_replies=run["native_replies"], roundtrip_p50_ms=run["host_roundtrip_ms"]["p50"],
                    message_mean_ns=run["guest_message_passing_ns"]["mean"], record=receipts.record(path))

    transfers, falls = [], []
    for name, cell in audit["place"].items():
        _, mass, step = name.split("-")
        host = cell["host"]
        row = {"name": name, "mass_g": int(mass.removesuffix("g")), "step_ms": float(step.removesuffix("ms")), "host_runs": len(host),
               "host_through_door": sum(run["through_door_while_holding"] for run in host), "host_deposited": sum(run["deposited"] for run in host),
               "host_rests_on": sorted({run["specimen_rests_on"] for run in host}),
               "host_largest_turn_deg": max(run["maximum_abs_yaw_deg"] for run in host),
               "host_past_centre_mm": [min(run["specimen_past_receiver_centre_m"] for run in host) * 1000,
                                       max(run["specimen_past_receiver_centre_m"] for run in host) * 1000],
               "host_lifted_as_registered": sum(run["lifted_as_registered"] for run in host),
               "host_at_rest": sum(run["hands_withdrawn_and_at_rest"] for run in host)}
        if "qnx" in cell:
            run = cell["qnx"]
            row["qnx"] = {key: run[key] for key in ("through_door_while_holding", "deposited", "specimen_rests_on", "specimen_past_receiver_centre_m",
                                                     "maximum_abs_yaw_deg", "first_receiver_contact_s", "first_specimen_floor_contact_s",
                                                     "hands_withdrawn_and_at_rest", "lifted_as_registered")}
            row["qnx"].update(native(run, f"{base}native/place/{mass}-{step}/native.json", "place"))
        transfers.append(row)
    for name, cell in audit["fall"].items():
        _, fall, response, step = name.split("-")
        host = cell["host"]
        row = {"name": name, "fall": fall, "response": response, "step_ms": float(step.removesuffix("ms")), "host_runs": len(host),
               "host_righted": sum(run["recovered"] for run in host), "host_held": sum(run["held_at_end"] for run in host),
               "host_upright_s": sorted(run["upright_hold_s"] for run in host if run["upright_hold_s"] is not None)}
        if "qnx" in cell:
            run = cell["qnx"]
            row["qnx"] = {key: run[key] for key in ("settled_s", "rest_pitch_deg", "wheel_catch_s", "upright_hold_s", "recovered", "held_at_end",
                                                     "specimen_first_floor_contact_s", "arm_first_floor_contact_s",
                                                     "lowest_specimen_bottom_after_disturbance_m")}
            row["qnx"].update(native(run, f"{base}native/fall/{fall}/{response}-{step}/native.json", "fall"))
        falls.append(row)
    rows = [row["qnx"] for row in transfers + falls if "qnx" in row]
    check(len(rows) == counts["qnx_runs"] and sum(row["native_replies"] for row in rows) == counts["qnx_replies_equal_to_host_law"]
          and all(row["host_runs"] == 2 for row in transfers) and all(row["host_runs"] == 1 for row in falls),
          "The balanced scout tables do not account for every registered run and native reply")
    spread = lambda values: [min(values), max(values)]
    fine = [row for row in transfers if row["step_ms"] < 2]
    balance = plan["model"]["balance"]
    every = [run for cell in audit["place"].values() for run in cell["host"] + ([cell["qnx"]] if "qnx" in cell else [])]
    met = lambda key: sum(bool(run[key]) for run in every)
    predicates = {"runs": len(every), "lift": met("lifted_as_registered"), "passage": met("through_door_while_holding"), "deposit": met("deposited"),
                  "rest": met("hands_withdrawn_and_at_rest"), "all_four": met("fully_qualified")}
    check(predicates["runs"] == counts["transfers"], "The balanced scout audit does not list every transfer")
    return {"question": plan["question"], "why": plan["why"], "registered_utc": plan["registered_utc"], "transfers": transfers, "falls": falls,
            "runs": counts, "total_replies": counts["qnx_replies_equal_to_host_law"], "predicates": predicates,
            "transfer_replies": sorted({row["qnx"]["native_replies"] for row in transfers if "qnx" in row}),
            "expectations": [{"id": key, "statement": text, **audit["expectations"][key]} for key, text in plan["expectations"].items()],
            "balance": {key: balance[key] for key in ("balance_weight_g", "balance_weight_size_mm", "balance_positions_mm", "product_moments_before_g_mm2",
                                                      "guided_total_mass_g", "total_mass_g", "material")},
            "largest_turn_at_fine_steps_deg": max([row["host_largest_turn_deg"] for row in fine] + [row["qnx"]["maximum_abs_yaw_deg"] for row in fine if "qnx" in row]),
            "largest_turn_at_2ms_deg": max([row["host_largest_turn_deg"] for row in transfers if row["step_ms"] == 2]
                                           + [row["qnx"]["maximum_abs_yaw_deg"] for row in transfers if row["step_ms"] == 2 and "qnx" in row]),
            "pilot_without_weights": plan["pilots"]["designs"][0],
            "roundtrip_p50_ms": spread([row["roundtrip_p50_ms"] for row in rows]), "message_mean_ns": spread([row["message_mean_ns"] for row in rows]),
            "source": "gazebo_bridge/scout_balanced_model.py",
            "records": [receipts.record(base + "audit.json"), receipts.record(base + "plan.json")]}


def service(receipts, guest):
    """The scout governor as a QNX service: status device, system log, timer-released period and the registered interference series."""
    base = "results/scout-interference/"
    audit, plan = receipts.json(base + "audit.json"), receipts.json(base + "plan.json")
    check(audit["schema"] == "loadwise-scout-interference-audit/1" and audit["plan_sha256"] == receipts.used[base + "plan.json"]
          and audit["guest_identity"] == guest and audit["runs"] == len(plan["conditions"]) * plan["blocks"]
          and list(audit["conditions"]) == plan["conditions"] == list(SERVICE_LABELS) and audit["first_run_utc"] > plan["registered_utc"],
          "The interference audit does not cover the registered series")
    rows = []
    for name, row in audit["conditions"].items():
        check(row["runs"] == plan["blocks"] and row["every_reply_equal_to_recorded"], "A replayed decision differs from its recording: " + name)
        item = {"name": name, "label": SERVICE_LABELS[name], "detail": plan["condition_detail"][name], "runs": row["runs"],
                "replies": row["replies"], "answered_all": row["every_recorded_request_answered"],
                "wake_p50_ns": row["wake_late_ns"]["median_of_p50"], "message_p50_ns": row["message_passing_ns"]["median_of_p50"],
                "message_p99_ns": row["message_passing_ns"]["median_of_p99"], "ready_p50_ns": row["command_ready_ns"]["median_of_p50"],
                "ready_p99_ns": row["command_ready_ns"]["median_of_p99"], "ready_max_ns": row["command_ready_ns"]["largest"],
                "late": row["commands_later_than_1ms"], "overruns": row["commands_after_next_release"],
                "observer_priority": row["observer_priority_at_snapshot"]}
        item.update({key: row[key] for key in ("status_reads", "fail_safe", "spin") if key in row})
        rows.append(item)

    def raw(run):
        path = f"{base}runs/{run}/guest.txt.gz"
        part, name = {}, None
        for line in gzip.decompress(receipts.raw(path)).decode("utf-8").splitlines():
            if line.startswith("===== ") and line.endswith(" ====="):
                name = line[6:-6]
                part[name] = []
            elif name is not None:
                part[name].append(line)
        return path, part

    # What a person at the target's shell saw during one run of the series, quoted from its raw record.
    compact = lambda line: re.sub(r"\s{2,}", "  ", line.strip())
    sample_path, sample = raw("block1-clients-below")
    stall_path, stall = raw("block1-governor-stall")
    check(sample["device"][0].endswith("/dev/loadwise/scout") and sample["during"][1] == "loadwise scout governor"
          and any("scout_statusd" in line for line in sample["pidin"]), "The sample run no longer shows the status device")
    fail_line = next(line for line in stall["replay"] if line.startswith("LWSFAIL1 "))
    fail_log = next(compact(line) for line in stall["log"] if "silent for" in line)
    terminal = [
        {"label": "The status device is a path that any process can open", "command": "ls -l /dev/loadwise/scout", "output": compact(sample["device"][0])},
        {"label": "Its server runs as an unprivileged user", "command": 'pidin -p scout_statusd -F "%a %N %U %V"',
         "output": "\n".join(compact(line) for line in sample["device"][1:3])},
        {"label": "Seven seconds into the run", "command": "cat /dev/loadwise/scout", "output": "\n".join(sample["during"][1:])},
        {"label": "The same moment: threads, priorities and states", "command": 'pidin -F "%a %b %N %p %J %B" | grep scout_',
         "output": "\n".join(compact(line) for line in sample["pidin"] if "scout_" in line)},
        {"label": "The governor's events in the system log", "command": "slog2info -b loadwise_scout",
         "output": "\n".join(compact(line) for line in sample["log"] if "loadwise_scout." in line)},
        {"label": "Another run: the governor is made to stall on tick 1000", "command": "slog2info -b loadwise_scout",
         "output": fail_log + "\n" + fail_line}]
    sources = {"runtime/scout_statusd.cpp": ("resmgr_attach", "iofunc_func_init", "dispatch_block", "io_read", "io_devctl", "setuid"),
               "runtime/scout_balance.cpp": ("shm_open", "slog2_register", "timer_settime", "MsgReceivePulse", "mlockall", "procmgr_ability"),
               "include/loadwise/scout_status.hpp": ("publish", "snapshot")}
    sites = {}
    for path, names in sources.items():
        code = [line.split("//")[0] for line in receipts.raw(path).decode("utf-8").splitlines()]
        for name in names:
            found = [number for number, line in enumerate(code, 1) if re.search(r"\b" + name + r"\(", line)]
            check(found, "The scout service no longer contains: " + name)
            sites[name] = {"file": path, "line": found[0]}
    reads = [row["status_reads"] for row in rows if "status_reads" in row]
    # The image that starts the service at boot, and the attempt to give it an enforced security policy.
    boot = receipts.json("results/scout-boot/audit.json")
    image = boot["image"]
    receipts.raw(image["record"]["path"])
    check(boot["schema"] == "loadwise-scout-boot-audit/1" and receipts.used[image["record"]["path"]] == image["record"]["sha256"]
          and image["replies_equal_to_recorded"] and image["replies"] == audit["recorded_requests"] and image["torn_status_copies"] == 0
          and 0 < image["status_server_started_after_boot_s"] < image["first_session_after_boot_s"],
          "The boot record does not show the service starting with the image")
    return {"question": plan["question"], "registered_utc": plan["registered_utc"], "first_run_utc": audit["first_run_utc"],
            "last_run_utc": audit["last_run_utc"], "runs": audit["runs"], "blocks": audit["blocks"], "recorded_requests": audit["recorded_requests"],
            "source_trial": audit["source_trial"], "rows": rows, "terminal": terminal, "sites": sites,
            "status_reads": {"total": sum(item["total"] for item in reads), "torn": sum(item["torn"] for item in reads),
                             "inside_a_write": sum(item["writer_inside_a_write"] for item in reads)},
            "limits": plan["limits"], "expectations": plan["expectations"],
            "boot": {"hostname": image["hostname"], "boot_utc": image["boot_utc"], "launch_line": image["launch_line"],
                     "started_after_boot_s": image["status_server_started_after_boot_s"],
                     "first_session_after_boot_s": image["first_session_after_boot_s"], "users": image["users"],
                     "replies": image["replies"], "status_reads": image["status_reads_during_replay"],
                     "without_a_policy": image["without_a_policy"], "policy_attempt": boot["policy_generation"]["outcome"],
                     "records": [receipts.record("results/scout-boot/audit.json"), receipts.record(image["record"]["path"])]},
            "records": [receipts.record(base + "audit.json"), receipts.record(base + "plan.json"), receipts.record(sample_path),
                        receipts.record(stall_path)]}


def isaac_trials(receipts):
    base = "results/isaac-feasibility/"
    audit = {row["run_id"]: row for row in receipts.json(base + "audit.json")}
    proof = receipts.json("results/native-recheck-20261124/proof01/proof.json")
    rows = []
    for directory in ("native-2ms", "loss-2ms", "loss-1ms"):
        path = base + directory + "/report.json"
        trial = receipts.json(path)
        row = audit[trial["run_id"]]
        check(trial["status"] == row["status"] == "PASS" and row["mode"] == "native QNX"
              and row["matched_native_proof"] == proof["run_id"]
              and trial["qnx_sha256"] == row["native_sha256"] == proof["local_bundle_sha256"]["route_governord"]
              and trial["physics_device"] == "cpu" and all(trial["checks"].values()), "Invalid Isaac witness: " + path)
        rows.append({"id": trial["run_id"], "step_ms": trial["dt"] * 1000, "rtf": row["rtf"],
                     "native_samples": row["native_owned_samples_joined"], "host_samples": row["host_fallback_samples"],
                     "displacement": trial["displacement_m"],
                     "fault": row.get("fault_response"), "record": receipts.record(path)})
    photos = []
    render = receipts.json("results/replay-cameras/render.json")
    for key in ("dock", "roll"):
        pose = receipts.json("results/replay-cameras/" + key + ".json")
        shot, = [s for s in render["shots"] if s["run_id"] == pose["run_id"] and s["camera"] == "Turn"]
        check(shot["stage_sha256"] == pose["stage_sha256"] and shot["file"] == key + "-turn.jpg",
              "Render and recorded trajectory disagree: " + key)
        photo = receipts.raw("results/replay-cameras/" + shot["file"])
        check(sha(photo) == shot["sha256"], "Rendered image digest mismatch")
        decision = for_frame(pose["policy"], shot["time_sim_s"])
        check(decision["run_id"] == pose["run_id"] and decision["authority"] == "QNX"
              and decision["sample_time_s"] == shot["time_sim_s"], "No matching native decision for the exposed frame")
        photos.append({"decision": decision, "id": pose["run_id"], "policy": pose["policy"], "sim_s": shot["time_sim_s"],
                       "data": "data:image/jpeg;base64," + base64.b64encode(photo).decode("ascii")})
    turns = [s for s in render["shots"] if s["camera"] == "Turn"]
    check(len(turns) == 2 and turns[0]["camera_world_matrix"] == turns[1]["camera_world_matrix"]
          and photos[0]["sim_s"] == photos[1]["sim_s"], "Unmatched turn camera or sample time")
    directory = "results/replay-cameras/motion/"
    capture = receipts.json(directory + "receipt.json")
    film = receipts.raw(directory + "QNX-Turn.mp4")
    check(capture["mode"] == "RECORDED REPLAY" and capture["physics_steps"] == 0
          and capture["movie_sha256"] == sha(film), "Recorded turn film differs from its receipt")
    # The page plays the verified recording from its evidence folder rather than a base64 copy.
    return {"rows": rows, "photos": photos, "render": receipts.record("results/replay-cameras/render.json"),
            "film": "../" + directory + "QNX-Turn.mp4"}


def results():
    receipts = Receipts()
    native = suite(receipts)
    proof_sha = native["record"]["sha256"]
    target = platform(receipts)
    check(target["guest"] == native["guest"], "Preflight and proof identify different guests")
    groups, sources = apis(receipts)
    data = {"schema": "loadwise-rover-site-results/1", "platform": target, "suite": native, "terminal": terminal(receipts, proof_sha),
            "missions": missions(receipts), "chicane": chicane(receipts, proof_sha), "producer_loss": producer_loss(receipts, proof_sha),
            "observed_loss": observed_controller_loss(receipts),
            "scout": scout(receipts, proof_sha, native["guest"]), "arm": arm(receipts, proof_sha, native["guest"]),
            "balanced": balanced(receipts, proof_sha, native["guest"]),
            "service": service(receipts, native["guest"]),
            "freeze": freeze(receipts, proof_sha), "apis": groups, "api_sources": sources, "build": build(receipts, native["build_log_sha256"]),
            "more": [{"file": file, "title": title, "note": note} for file, title, note in MORE if (ROOT / "submission" / file).is_file()]}
    data["isaac"] = isaac_trials(receipts)
    data["gpu_turn"] = gpu_turn_records(receipts)
    data["warehouse"] = warehouse_records(receipts)
    data["lift"] = lift_records(receipts)
    data["scout_studio"] = scout_studio_records(receipts)
    data["receipts"] = [{"path": path, "sha256": digest} for path, digest in sorted(receipts.used.items())]
    return data


def replay_summary(html, chicane_results):
    packed = re.search(r'<script id="records" type="application/octet-stream">(.*?)</script>', html, re.S).group(1)
    desk = json.loads(gzip.decompress(base64.b64decode(packed)))
    runs = desk["runs"]
    check(desk["native"] is True and all(runs[k]["native"]["replies"] == chicane_results[k]["replies"]
                                         and runs[k]["run_id"] == chicane_results[k]["run_id"] for k in ("early", "late")),
          "The embedded replay and the native receipts describe different runs")
    guest = runs["early"]["native"]["guest"]
    return {"guest": f"{guest['system']} {guest['release']} {guest['processor']}", "replies": chicane_results["replies"],
            "early_run": runs["early"]["run_id"], "late_run": runs["late"]["run_id"]}


def embed(value):
    return json.dumps(value, separators=(",", ":"), ensure_ascii=True, allow_nan=False).replace("<", "\\u003c")


def render():
    evidence = results()
    pages, blocks = [], []
    for key, name in PAGES.items():
        data = (ROOT / "submission" / name).read_bytes()
        text = data.decode("utf-8")
        check(text.count("</head>") >= 1 and "</body>" in text, "Unexpected page structure: " + name)
        pages.append({"view": key, "file": name, "sha256": sha(data), "bytes": len(data)})
        blocks.append(f'<script type="application/json" id="hub-page-{key}">{embed(text)}</script>')
        if key == "replay":
            summary = replay_summary(text, evidence["chicane"])
    side = (STATIC / "rover_hub_side.js").read_text(encoding="utf-8")
    three = (ROOT/"operator_ui/vendor/three-r160/three.min.js").read_text(encoding="utf-8")
    script = three + "\n" + "\n".join((STATIC / name).read_text(encoding="utf-8") for name in ("gpu_turn.js", "lift_desk.js", "floor_monitor.js", "warehouse.js", "scout_studio_header.js", "rover_hub.js"))
    check("</script" not in side.lower() and "</script" not in script.lower(), "Unexpected script boundary in the site sources")
    manifest = {"schema": "loadwise-rover-site/1", "pages": pages, "replay": summary}
    font = display_font()
    manifest["scout_studio_css"] = font + "\n" + (STATIC / "scout_studio_header.css").read_text(encoding="utf-8")
    manifest["frame_theme_css"] = (STATIC / "hub_frame.css").read_text(encoding="utf-8")
    style = "\n".join([font, *((STATIC / n).read_text(encoding="utf-8") for n in ("rover_hub.css", "warehouse.css", "lift_desk.css","floor_monitor.css"))])
    values = {"STYLE": style, "MANIFEST": embed(manifest),
              "RESULTS": embed(evidence), "SIDE": embed(side), "PAGES": "\n".join(blocks), "SCRIPT": script}
    template = (STATIC / "rover_hub.html").read_text(encoding="utf-8")
    check(sorted(re.findall(r"\{\{([A-Z]+)\}\}", template)) == sorted(values), "Template markers differ from the site parts")
    # One pass over the template: embedded pages are never rescanned for markers.
    page = re.sub(r"\{\{([A-Z]+)\}\}", lambda match: values[match.group(1)], template).encode("utf-8")
    # The recorded films load from results/. Keep the page far below GitHub's 50 MB warning and 100 MiB limit.
    check(len(page) <= PAGE_LIMIT, f"The single-page site grew to {len(page):,} bytes; link heavy media instead of embedding it")
    return page


def browser_receipt(data):
    """The committed desktop and phone browser check must describe exactly this build of the page."""
    receipt = json.loads(RECEIPT.read_bytes())
    check(receipt["html_sha256"] == sha(data) and receipt["http_requests"] == 0 and set(receipt["viewports"]) == {"desktop", "mobile"},
          "The browser check describes a different build: rerun operator_ui/check_rover_hub.mjs")
    for name, digest in receipt["screenshots_sha256"].items():
        check(sha((RECEIPT.parent / (name + ".jpg")).read_bytes()) == digest, "Changed site screenshot: " + name)
    return receipt


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    data = render()
    if args.check:
        if not OUTPUT.is_file() or OUTPUT.read_bytes() != data:
            raise SystemExit("Regenerate the single-page site: python operator_ui/export_rover_hub.py")
        try:
            browser_receipt(data)
        except (OSError, ValueError, KeyError) as error:
            raise SystemExit(str(error))
    else:
        OUTPUT.write_bytes(data)
    print(f"{OUTPUT.name}  {len(data):,} bytes  {sha(data)}")
