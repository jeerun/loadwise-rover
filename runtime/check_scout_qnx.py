"""Exercise the LWSCOUT1 scout governor and audit the native two-wheel recovery trials."""
import argparse
import gzip
import hashlib
import importlib.util
import itertools
import json
import math
from pathlib import Path
import shutil
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.evidence_compare import check_record
from scripts.provenance import source_sha256

if sys.version_info < (3, 12):
    raise SystemExit("The host reference adds floats the way CPython 3.12 and later do. Use Python 3.12 or newer.")

STUDY = ROOT / "results/scout-native"
BASE_STUDY = ROOT / "results/scout-combined/plan.json"
BALANCE = ROOT / "results/balance-scout/plan.json"
RIGHTING = ROOT / "results/scout-righting/plan.json"
SOURCES = ("runtime/scout_balance.cpp", "include/loadwise/scout_balance.hpp")
CONFIG_FIELDS = ("gain_x", "gain_v", "gain_pitch", "gain_rate", "torque_limit_nm", "control_s", "disturbance_start_s",
                 "fallen_deg", "rest_rate_radps", "rest_gap_m", "rest_dwell_s", "upright_deg", "stop_mps", "folded_rad",
                 "body_clearance_m", "pad_clearance_m", "tire_gap_abs_m", "hold_s", "angle_limit_rad", "swing_rate_radps",
                 "catch_deg", "retract_rate_radps")
INPUT_FIELDS = ("t", "x", "vx", "pitch_euler", "omega", "xref", "vref", "pitch", "shell", "pad", "wheel_gap", "q_left", "q_right")
PHASES = ("handling", "fall", "deploy", "wheel_only", "wheel_catch", "recovered")
GUEST_CHECKS = {"matched_replies": 440, "rejected_streams": 21, "transport": "neutrino-msg"}
HOST_BINARY = ROOT / "build/scout-host" / ("scout_balance.exe" if sys.platform == "win32" else "scout_balance")
ZERO = "0" * 16


def bits(number):
    """IEEE-754 double as 16 lowercase hexadecimal digits. No decimal conversion on either side of the wire."""
    return struct.pack(">d", float(number)).hex()


def number(token):
    if len(token) != 16 or token != token.lower():
        raise ValueError("Malformed double on the scout wire")
    return struct.unpack(">d", bytes.fromhex(token))[0]


def config_line(policy, values):
    if policy not in ("lever", "wheels") or len(values) != len(CONFIG_FIELDS):
        raise ValueError("Scout configuration needs a policy and 22 values")
    return "LWSCFG1 " + policy + " " + " ".join(bits(v) for v in values)


def sample_line(tick, values):
    if len(values) != len(INPUT_FIELDS):
        raise ValueError("A scout sample has 13 values")
    return f"LWSCOUT1 {tick} " + " ".join(bits(v) for v in values)


def parse_command(line):
    fields = line.split(" ")
    if len(fields) != 9 or fields[0] != "LWSCMD1" or fields[5] not in PHASES:
        raise ValueError("Unexpected scout command line")
    events = [None if f == "-" else number(f) for f in fields[6:]]
    return dict(tick=int(fields[1]), wheel_torque_nm=number(fields[2]), hinge_target_rad=number(fields[3]), anchor_m=number(fields[4]),
                phase=fields[5], settled_s=events[0], wheel_catch_s=events[1], recovered_s=events[2])


def gains(plan):
    """Same pole placement as gazebo_bridge/balance_trial.py, which needs Gazebo to import. The trial asserts bit equality."""
    g = plan["geometry"]; m = g["body_mass_kg"]; w = g["wheel_mass_each_kg"]
    l = g["com_above_axle_m"]; r = g["wheel_radius_m"]; dx, _, dz = g["body_size_m"]
    M = m+2*w+2*.4*w
    H = m*l; J = m*(dx*dx+dz*dz)/12+m*l*l
    det = M*J-H*H
    a = -H*H*g["gravity_mps2"]/det; b = (J/r+H)/det
    c = M*H*g["gravity_mps2"]/det; d = (-H/r-M)/det
    roots = [-v for v in plan["controller"]["poles_per_s"]]
    s3, s2, s1, s0 = [sum(math.prod(q) for q in itertools.combinations(roots, n)) for n in range(1, 5)]
    kx = s0/(a*d-b*c); kv = s1/(a*d-b*c)
    return [kx, kv, (s2+c-b*kx)/d, (s3-b*kv)/d]


def registered_config():
    """The 22 numbers a trial sends once: registered gains, torque limit, timing, gates and lever servo rates."""
    balance, study, righting = (json.loads(path.read_bytes()) for path in (BALANCE, BASE_STUDY, RIGHTING))
    gate, servo = righting["gate"], righting["servo"]
    values = [*gains(balance), balance["controller"]["per_wheel_torque_limit_nm"], study["control_s"], study["disturbance"]["start_s"],
              gate["fallen_deg"], gate["rest_rate_radps"], gate["rest_gap_m"], gate["rest_dwell_s"], gate["upright_deg"],
              gate["stop_mps"], gate["folded_rad"], gate["body_clearance_m"], gate["pad_clearance_m"], gate["tire_gap_abs_m"],
              gate["hold_s"], servo["angle_limit_rad"], servo["swing_rate_radps"], servo["catch_deg"], servo["retract_rate_radps"]]
    return [float(v) for v in values]


class ReferenceLaw:
    """The registered host law without Gazebo. Expressions follow Physics.control and CombinedPhysics.control."""

    def __init__(self, policy, values):
        self.c = dict(zip(CONFIG_FIELDS, values, strict=True))
        self.gain = values[:4]
        self.policy, self.phase = policy, "handling"
        self.angle = self.anchor = 0.
        self.sign = -1
        self.rest_ticks = self.hold_ticks = 0
        self.events = dict.fromkeys(("settled_s", "wheel_catch_s", "recovered_s"))

    def step(self, t, x, vx, pitch_euler, omega, xref, vref, pitch, shell, pad, wheel_gap, q_left, q_right):
        c, limit, dt = self.c, self.c["torque_limit_nm"], self.c["control_s"]
        torque = min(limit, max(-limit, -sum(k*v for k, v in zip(self.gain, (x-xref, vx-vref, pitch_euler, omega)))/2))
        angle = math.degrees(pitch)
        if t >= c["disturbance_start_s"] and self.phase == "handling":
            self.phase = "fall"
        if self.phase == "fall":
            resting = abs(angle) >= c["fallen_deg"] and abs(omega) <= c["rest_rate_radps"] and shell <= c["rest_gap_m"]
            self.rest_ticks = self.rest_ticks+1 if resting else 0
            if self.rest_ticks >= math.ceil(c["rest_dwell_s"]/dt)+1:
                self.events["settled_s"] = t
                self.anchor = x
                self.sign = 1 if angle >= 0 else -1
                self.phase = "deploy" if self.policy == "lever" else "wheel_only"
        if self.phase == "deploy":
            self.angle = self.sign*min(c["angle_limit_rad"], abs(self.angle)+dt*c["swing_rate_radps"])
            if self.sign*angle <= c["catch_deg"]:
                self.events["wheel_catch_s"] = t
                self.phase, self.anchor = "wheel_catch", x
        if self.phase in ("wheel_catch", "recovered"):
            self.angle = self.sign*max(0., abs(self.angle)-dt*c["retract_rate_radps"])
        if self.phase != "handling":
            wheel = 0.
            if self.phase in ("wheel_catch", "wheel_only", "recovered"):
                wheel = min(limit, max(-limit, -sum(k*v for k, v in zip(self.gain, (x-self.anchor, vx, pitch, omega)))/2))
            torque = wheel
            upright = (abs(angle) <= c["upright_deg"] and abs(vx) <= c["stop_mps"] and max(abs(q_left), abs(q_right)) <= c["folded_rad"]
                       and shell >= c["body_clearance_m"] and pad >= c["pad_clearance_m"] and wheel_gap <= c["tire_gap_abs_m"])
            self.hold_ticks = self.hold_ticks+1 if upright and self.events["settled_s"] is not None else 0
            if self.hold_ticks >= math.ceil(c["hold_s"]/dt)+1 and self.events["recovered_s"] is None:
                self.events["recovered_s"] = t
                self.phase = "recovered"
        return dict(wheel_torque_nm=torque, hinge_target_rad=self.angle, anchor_m=self.anchor, phase=self.phase, **self.events)

    def command(self, tick, values):
        out = self.step(*values)
        events = " ".join("-" if out[k] is None else bits(out[k]) for k in ("settled_s", "wheel_catch_s", "recovered_s"))
        return (f"LWSCMD1 {tick} {bits(out['wheel_torque_nm'])} {bits(out['hinge_target_rad'])} {bits(out['anchor_m'])} "
                f"{out['phase']} {events}")


def scenario(policy):
    """A short synthetic fall that visits every phase. It is a law fixture, not a physical trajectory."""
    values = registered_config()
    values[CONFIG_FIELDS.index("disturbance_start_s")] = .30
    seed = 0x5C0A7 if policy == "lever" else 0x5C0A8

    def noise():
        nonlocal seed
        seed = (seed*6364136223846793005 + 1442695040888963407) % 2**64
        return (seed >> 11) / 2**53 - .5

    rows, angle, hinge = [], 0., 0.
    for tick in range(1, 221):
        t = round(tick*.01, 2)
        x, vx, omega = .02*noise(), .05*noise(), .4*noise()
        xref, vref = .001*tick + .01*noise(), .02*noise()
        shell, pad, gap = .02 + .001*noise(), .01 + .001*noise(), .0004 + .0002*noise()
        if tick < 30:
            angle = 4*noise()
            if tick in (7, 19):      # Saturate the handling torque in both directions.
                x += (1 if tick == 7 else -1)*1.5
        elif tick < 46:
            angle, omega = -5.5*(tick-29), -9 + noise()
        elif tick < 70:
            angle, omega, shell = -86 + .02*noise(), .05*noise(), .0003 + .0001*noise()
        elif tick < 118:
            angle, omega, shell = -86 + 1.6*(tick-69), 1.2 + noise(), .004 + .001*noise()
            hinge = max(-2.7, hinge - .0145)
        else:
            angle, omega, vx = .5*noise(), .1*noise(), .01*noise()
            hinge = min(0., hinge + .018)
        euler = max(-1.55, min(1.55, math.radians(angle)))
        rows.append((t, x, vx, euler, omega, xref, vref, math.radians(angle), shell, pad, gap, hinge*.98, hinge*1.01))
    return values, rows


def local_runner(executable):
    return lambda args, data: subprocess.run([str(executable), *args], input=data, capture_output=True, timeout=30)


def exercise(run, qnx=False):
    """Run the fixtures through `run(arguments, stdin bytes)`. The same calls work on the host and on the guest."""
    if not __debug__:
        raise RuntimeError("Run the scout verifier with Python assertions enabled.")
    matched, visited, transport = 0, {}, None
    for policy in ("lever", "wheels"):
        values, rows = scenario(policy)
        law = ReferenceLaw(policy, values)
        payload = "\n".join([config_line(policy, values), *(sample_line(i, row) for i, row in enumerate(rows, 1))]) + "\n"
        result = run([], payload.encode("ascii"))
        lines = result.stdout.decode("ascii").splitlines()
        assert result.returncode == 0 and len(lines) == len(rows)+2, (result.returncode, len(lines))
        ack = lines[0].split(" ")
        assert ack[:3] == ["LWSACK1", "21", "51"] and ack[3] == ("neutrino-msg" if qnx else "inline"), ack
        transport = ack[3]
        seen = []
        for tick, (row, line) in enumerate(zip(rows, lines[1:-1], strict=True), 1):
            # Bit for bit: torque, lever reference, anchor, phase and event times.
            assert line == law.command(tick, row), (policy, tick, line)
            seen.append(parse_command(line)["phase"])
            matched += 1
        visited[policy] = sorted(set(seen), key=PHASES.index)
        torques = [parse_command(line)["wheel_torque_nm"] for line in lines[1:-1]]
        assert max(torques) == values[4] and min(torques) == -values[4], "Both torque limits are reached"
        stat = dict(item.split("=") for item in lines[-1].split(" ")[1:])
        assert lines[-1].startswith("LWSTAT1 ") and int(stat["replies"]) == len(rows) and stat["transport"] == transport
        if qnx:
            assert int(stat["ipc_samples"]) == len(rows) and 0 < float(stat["ipc_min_ns"]) <= float(stat["ipc_mean_ns"]) <= float(stat["ipc_max_ns"])
    assert visited == {"lever": ["handling", "fall", "deploy", "wheel_catch", "recovered"],
                       "wheels": ["handling", "fall", "wheel_only", "recovered"]}, visited
    values, rows = scenario("lever")
    config, first = config_line("lever", values), sample_line(1, rows[0])
    tokens = first.split(" ")
    def edit(index, token):
        return " ".join([*tokens[:index], token, *tokens[index+1:]])
    rejected = [
        first + "\n",                                              # A sample before its configuration.
        config + "\n" + config + "\n",                             # A second configuration.
        config.replace("lever", "levers") + "\n",
        " ".join(config.split(" ")[:-1]) + "\n",                   # One configuration value short.
        config_line("lever", [*values[:4], -values[4], *values[5:]]) + "\n",   # Negative torque authority.
        config_line("lever", [*values[:5], 0., *values[6:]]) + "\n",           # Zero control period.
        config + "\n" + sample_line(2, rows[0]) + "\n",            # A skipped tick.
        config + "\n" + first + "\n" + first + "\n",               # A repeated tick.
        config + "\n" + edit(1, "01") + "\n",
        config + "\n" + edit(2, bits(math.nan)) + "\n",
        config + "\n" + edit(6, bits(math.inf)) + "\n",
        config + "\n" + edit(9, bits(3.3)) + "\n",                 # Pitch beyond a half turn.
        config + "\n" + edit(4, tokens[4].upper() if tokens[4] != tokens[4].upper() else "ABCDEF0123456789") + "\n",
        config + "\n" + edit(4, tokens[4][:-1]) + "\n",            # A 15-digit value.
        config + "\n" + first + " " + ZERO + "\n",                 # One value too many.
        config + "\n" + first.replace(" ", "  ", 1) + "\n",        # A doubled separator.
        config + "\n" + first + "\r\n",
        config + "\n" + first.replace("LWSCOUT1", "LWSCOUT2") + "\n",
        config + "\n" + first[:40] + "\0" + first[40:] + "\n",
        config + "\n" + "x"*1100 + "\n",
        config + "\n" + first,                                     # No final newline.
    ]
    for stream in rejected:
        result = run([], stream.encode("ascii"))
        assert result.returncode == 2 and result.stdout.splitlines()[-1] == b"LWSERR1", (stream[:60], result.returncode, result.stdout[-80:])
    summary = {"matched_replies": matched, "phases": visited, "rejected_streams": len(rejected), "transport": transport}
    payload = "\n".join([config, *(sample_line(i, row) for i, row in enumerate(rows[:5], 1))]) + "\n"
    stalled = run(["--stall-tick", "3"], payload.encode("ascii"))
    if qnx:
        # A governor that stops replying must cost the intake a bounded wait, then a zero-torque line.
        lines = stalled.stdout.decode("ascii").splitlines()
        fail = lines[-1].split(" ")
        assert stalled.returncode == 3 and len(lines) == 4 and fail[:3] == ["LWSFAIL1", "3", "ETIMEDOUT"] and fail[4] == ZERO, lines
        assert 95 <= int(fail[3]) <= 350, fail
        summary["stalled_governor"] = {"tick": 3, "error": "ETIMEDOUT", "elapsed_ms": int(fail[3]), "wheel_torque_nm": 0.0}
    else:
        assert stalled.returncode == 4 and not stalled.stdout, "The stall fixture exists only with the QNX governor process"
    return summary


def load_combined_audit():
    """Reuse the pose and contact reconstruction of the host-controlled study."""
    spec = importlib.util.spec_from_file_location("scout_combined_check", ROOT / "results/scout-combined/check.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def source_recorded(name, expected):
    """A recorded source digest is met by the current file or by the snapshot kept with the trials."""
    if source_sha256(ROOT / name) == expected:
        return True
    snapshot = STUDY / "sources" / (Path(name).name + ".gz")
    return snapshot.is_file() and hashlib.sha256(gzip.decompress(snapshot.read_bytes())).hexdigest() == expected


def verify(folder, proof=None, executable=None):
    """Audit one archived native trial without Gazebo or a QNX target. Returns its measured summary."""
    if not __debug__:
        raise RuntimeError("Run the scout verifier with Python assertions enabled.")
    folder = Path(folder)
    motion = folder / "motion"
    receipt = json.loads((folder / "native.json").read_bytes())
    meta = json.loads((motion / "combined.json").read_bytes())
    base = json.loads(BASE_STUDY.read_bytes())
    assert receipt["schema"] == "loadwise-scout-native/1" and receipt["status"] == "completed"
    assert meta["schema"] == "factory-combined-recovery-native/1" and meta["status"] == "complete"
    assert (receipt["mode"], receipt["step_s"], receipt["session_id"]) == (meta["mode"], meta["step_s"], meta["session_id"])
    build, checks = receipt["build"], receipt["guest_checks"]
    assert receipt["guest_identity"]["system"] == "QNX" and build["target"] == "gcc_ntox86_64" and "-ffp-contract=off" in build["flags"]
    assert build["binary_sha256"] == receipt["downloaded_guest_elf_sha256"]
    assert sorted(build["source_lf_sha256"]) == sorted(SOURCES) and all(source_recorded(*item) for item in build["source_lf_sha256"].items())
    assert source_recorded("runtime/scout_qnx.py", receipt["adapter_lf_sha256"])
    assert all(checks[key] == expected for key, expected in GUEST_CHECKS.items())
    stalled = checks["stalled_governor"]
    assert stalled["error"] == "ETIMEDOUT" and 95 <= stalled["elapsed_ms"] <= 350 and stalled["wheel_torque_nm"] == 0
    for name, expected in receipt["artifact_sha256"].items():
        assert digest(folder / name) == expected, name
    if proof is not None:
        assert receipt["proof_sha256"] == digest(proof)
        assert receipt["guest_identity"] == json.loads(Path(proof).read_bytes())["guest_identity"]
    values = registered_config()
    config, ack = receipt["configuration"], receipt["acknowledgement"]
    assert config["policy"] == receipt["mode"] and config["request"] == config_line(receipt["mode"], values)
    assert config["values"] == dict(zip(CONFIG_FIELDS, values, strict=True))
    assert (ack["transport"], ack["rest_ticks"], ack["hold_ticks"]) == ("neutrino-msg", 21, 51)
    assert ack["governor_process"] > 0 and ack["intake_process"] > 0 and ack["intake_process"] != ack["governor_process"]
    with gzip.open(folder / "exchange.jsonl.gz", "rt", encoding="ascii") as stream:
        journal = [json.loads(line) for line in stream]
    rows = [json.loads(line) for line in gzip.decompress((motion / "control.ndjson.gz").read_bytes()).splitlines()]
    ticks = round(base["horizon_s"] / base["control_s"])
    assert len(journal) == len(rows) == ticks == receipt["samples"] == meta["native_ticks"] == meta["bitwise_equal_ticks"]
    shadow = receipt["host_shadow"]
    assert shadow["compared_ticks"] == shadow["equal_ticks"] == shadow["bitwise_equal_ticks"] == ticks
    law = ReferenceLaw(receipt["mode"], values)
    seen = []
    for tick, (entry, row) in enumerate(zip(journal, rows, strict=True), 1):
        tele, native = row["telemetry"], row["native"]
        qx, qy, qz, qw = dict(zip(row["links"], row["poses"], strict=True))["body"][3:]
        # The recorded pitch is the number that was sent to the guest, and the request below is rebuilt from it
        # bit for bit. Recomputed from the recorded pose it agrees only to the last bits: atan2 is not correctly
        # rounded, and the C library of the trial host is not the one of every machine that runs this check.
        pitch = native["pitch_rad"]
        assert abs(pitch - math.atan2(-2*(qx*qz-qw*qy), 1-2*(qx*qx+qy*qy))) <= 1e-12
        assert abs(native["pitch_euler_rad"] - math.asin(max(-1., min(1., 2*(qw*qy-qx*qz))))) < 1e-6
        sample = (row["time_s"], tele["axle_x_m"], tele["axle_vx_mps"], native["pitch_euler_rad"], tele["pitch_rate_radps"],
                  tele["target_x_m"], tele["target_vx_mps"], pitch, tele["shell_gap_m"], tele["lever_tip_gap_m"],
                  tele["wheel_gap_abs_m"], tele["left_hinge_rad"], tele["right_hinge_rad"])
        # The request is the measured state of this control tick.
        assert entry["tick"] == native["tick"] == tick == round(row["time_s"] / base["control_s"])
        assert entry["request"] == sample_line(tick, sample), tick
        # The guest reply is the registered law, bit for bit, and it is the command that reached the joints.
        assert entry["reply"] == law.command(tick, sample), tick
        command = parse_command(entry["reply"])
        assert command["wheel_torque_nm"] == tele["left_torque_nm"] == tele["right_torque_nm"] == native["wheel_torque_nm"]
        assert command["hinge_target_rad"] == tele["hinge_target_rad"] == native["hinge_target_rad"]
        assert abs(command["wheel_torque_nm"]) <= values[4] and command["phase"] == native["phase"]
        assert row["phase"] == command["phase"] if command["phase"] != "handling" else row["phase"] not in PHASES
        seen.append(command["phase"])
    final = parse_command(journal[-1]["reply"])
    events = {key: final[key] for key in ("settled_s", "wheel_catch_s", "recovered_s")}
    assert events == meta["events"] == receipt["events"]
    # The same C++ on this host must reproduce every archived guest reply.
    binary = executable or HOST_BINARY
    payload = "\n".join([config["request"], *(entry["request"] for entry in journal)]) + "\n"
    replay = local_runner(binary)([], payload.encode("ascii"))
    lines = replay.stdout.decode("ascii").splitlines()
    assert replay.returncode == 0 and lines[1:-1] == [entry["reply"] for entry in journal], "host replay differs from the guest"
    # The pose and contact audit registered for the host-controlled study, applied to this recording.
    physical = load_combined_audit().study(motion, original=False, sources=STUDY / "sources")
    assert (physical["mode"], physical["step_s"], physical["session_id"]) == (receipt["mode"], receipt["step_s"], receipt["session_id"])
    assert physical["settled_shell_s"] == events["settled_s"] and physical["upright_hold_s"] == events["recovered_s"]
    assert physical["wheel_catch_s"] == events["wheel_catch_s"]
    times = sorted(entry["host_roundtrip_ns"] for entry in journal)
    assert receipt["host_roundtrip_ms"] == {key: round(times[math.ceil(q*len(times))-1]/1e6, 5) for key, q in (("p50", .5), ("p95", .95), ("max", 1))}
    ipc = receipt["guest_message_passing_ns"]
    assert 0 < ipc["min"] <= ipc["mean"] <= ipc["max"] and receipt["guest_message_passing_samples"] == ticks
    return dict(mode=receipt["mode"], step_s=receipt["step_s"], session_id=receipt["session_id"], guest=receipt["guest_identity"],
                guest_binary_sha256=build["binary_sha256"], transport=ack["transport"], native_replies=ticks,
                replies_equal_to_host_law=ticks, host_replay_replies=len(lines)-2, phases=sorted(set(seen), key=PHASES.index),
                events=events, host_roundtrip_ms=receipt["host_roundtrip_ms"], guest_message_passing_ns=ipc,
                stalled_governor_ms=stalled["elapsed_ms"], physical=physical)


HOST_REPEAT_FILES = ("combined.json", "receipt.json", "contacts.json", "control.ndjson.gz")


def retain_host_repeat(source, name):
    """Keep the compact record of one finished host-controlled repeat. Run it while the raw solver packets still exist."""
    source, target = Path(source), STUDY / "host-repeat" / name
    summary = load_combined_audit().study(source, original=False)
    meta = json.loads((source / "combined.json").read_bytes())
    assert meta["schema"] == "factory-combined-recovery/1" and f"{meta['mode']}-{round(meta['step_s']*1000)}ms" == name
    target.mkdir(parents=True, exist_ok=False)
    for file in HOST_REPEAT_FILES:
        shutil.copyfile(source / file, target / file)
    record = dict(schema="loadwise-scout-host-repeat/1", producer="gazebo_bridge/combined_recovery_trial.py with host control",
                  base_audit=summary, kept=list(HOST_REPEAT_FILES),
                  not_kept_sha256={file: value for file, value in meta["artifact_sha256"].items() if file not in HOST_REPEAT_FILES})
    (target / "repeat.json").write_bytes((json.dumps(record, indent=2) + chr(10)).encode("utf-8"))
    return record


def host_repeat(name):
    """Check the kept files of a host repeat against its own receipt. Returns its folder and the audit recorded at acquisition."""
    folder = STUDY / "host-repeat" / name
    record = json.loads((folder / "repeat.json").read_bytes())
    meta = json.loads((folder / "combined.json").read_bytes())
    assert record["schema"] == "loadwise-scout-host-repeat/1" and meta["schema"] == "factory-combined-recovery/1" and meta["status"] == "complete"
    assert sorted(record["kept"]) == sorted(HOST_REPEAT_FILES)
    for file in HOST_REPEAT_FILES[1:]:
        assert digest(folder / file) == meta["artifact_sha256"][file], file
    summary = record["base_audit"]
    assert (summary["mode"], summary["step_s"], summary["session_id"]) == (meta["mode"], meta["step_s"], meta["session_id"])
    assert (summary["settled_shell_s"], summary["wheel_catch_s"], summary["upright_hold_s"]) == tuple(
        meta["events"][key] for key in ("settled_s", "wheel_catch_s", "recovered_s"))
    return folder, summary


def control_rows(path):
    return [json.loads(line) for line in gzip.decompress(Path(path).read_bytes()).splitlines()]


def pose_difference(a, b):
    """First control tick at which any link pose differs between two recordings, and the largest gap of any pose component."""
    assert len(a) == len(b) and all(x["links"] == y["links"] and x["time_s"] == y["time_s"] for x, y in zip(a, b))
    first, largest = None, 0.
    for tick, (x, y) in enumerate(zip(a, b), 1):
        gap = max(abs(p-q) for u, v in zip(x["poses"], y["poses"], strict=True) for p, q in zip(u, v, strict=True))
        if gap and first is None:
            first = dict(tick=tick, time_s=x["time_s"], pose_component_gap=gap)
        largest = max(largest, gap)
    return dict(first_difference=first, identical_ticks_before=len(a) if first is None else first["tick"]-1,
                largest_pose_component_gap=largest)


def outcome(summary):
    floor = summary["item_floor_contact_span_s"]
    return dict(settled_s=summary["settled_shell_s"], wheel_catch_s=summary["wheel_catch_s"], upright_hold_s=summary["upright_hold_s"],
                specimen_first_floor_contact_s=floor[0] if floor else None, final_confirmed_grip=summary["final_confirmed_grip"],
                confirmed_carry_at_disturbance=summary["confirmed_carry_at_disturbance"])


def audit(executable=None):
    plan = json.loads((STUDY / "plan.json").read_bytes())
    assert plan["base_study_sha256_lf"] == source_sha256(BASE_STUDY)
    archive = json.loads((ROOT / "results/scout-combined/audit.json").read_bytes())["runs"]
    runs = {}
    for mode in plan["cases"]:
        for step in plan["steps_s"]:
            name = f"{mode}-{round(step*1000)}ms"
            summary = verify(STUDY / name, ROOT / "results/qnx_native/trial04/proof.json", executable)
            assert (summary["mode"], summary["step_s"]) == (mode, step)
            repeat_folder, repeat = host_repeat(name)
            rows = dict(qnx=control_rows(STUDY / name / "motion/control.ndjson.gz"), host_repeat=control_rows(repeat_folder / "control.ndjson.gz"),
                        host_archive=control_rows(ROOT / "results/scout-combined" / name / "control.ndjson.gz"))
            summary["comparison"] = dict(
                sessions=dict(qnx=summary["session_id"], host_repeat=repeat["session_id"], host_archive=archive[name]["session_id"]),
                outcomes=dict(qnx=outcome(summary["physical"]), host_repeat=outcome(repeat), host_archive=outcome(archive[name])),
                pose_differences=dict(qnx_vs_host_archive=pose_difference(rows["qnx"], rows["host_archive"]),
                                      qnx_vs_host_repeat=pose_difference(rows["qnx"], rows["host_repeat"]),
                                      host_repeat_vs_host_archive=pose_difference(rows["host_repeat"], rows["host_archive"])))
            runs[name] = summary
    return {"schema": "loadwise-scout-native-audit/1", "plan_sha256_lf": source_sha256(STUDY / "plan.json"), "runs": runs}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--executable", type=Path, default=HOST_BINARY, help="Host-built scout governor. Default: build/scout-host.")
    parser.add_argument("--exercise", action="store_true", help="Run the law and rejection fixtures on the host executable and stop.")
    parser.add_argument("--check", action="store_true", help="Audit the four archived native trials against results/scout-native/audit.json.")
    parser.add_argument("--write", action="store_true", help="Audit the four archived native trials and rewrite audit.json.")
    parser.add_argument("--retain-host-repeat", nargs=2, metavar=("FOLDER", "NAME"), help="Keep the compact record of a finished host-controlled repeat.")
    options = parser.parse_args()
    if options.retain_host_repeat:
        print(json.dumps(outcome(retain_host_repeat(*options.retain_host_repeat)["base_audit"])))
        raise SystemExit(0)
    if not options.executable.is_file():
        raise SystemExit("Build the host scout governor first: python runtime/build_scout.py")
    if options.exercise or not (options.check or options.write):
        print(json.dumps(exercise(local_runner(options.executable))))
    if options.check or options.write:
        result = audit(options.executable)
        target = STUDY / "audit.json"
        if options.check:
            check_record(json.loads(target.read_bytes()), result)
        else:
            target.write_bytes((json.dumps(result, indent=2) + "\n").encode("utf-8"))
        for name, run in result["runs"].items():
            gap = run["comparison"]["pose_differences"]["qnx_vs_host_archive"]
            print(name, run["native_replies"], "native replies equal to the host law;", gap["identical_ticks_before"],
                  "ticks identical to the archived host run;", run["events"])
