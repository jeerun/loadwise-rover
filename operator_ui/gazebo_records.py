"""Group completed Gazebo mission artifacts for like-for-like policy comparisons."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

from operator_ui.target_records import external_windows_label, route_proof


def digest(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def read_mission(path):
    m = json.loads(path.read_text(encoding="utf-8"))
    if m.get("schema") == "LW2-GAZEBO-1":
        m.update(engine=m["physics"], physics_step_s=m["step_s"], control_step_s=m["control_period_s"],
                 clock=m["clocks"], parameters=m["profile_parameters"], final=m["terminal"],
                 controller_sha256=m.get("local_producer_sha256"), model_sha256=m["world_sha256"],
                 delay_s=None, transport="LW2", reason_counts=m["reasons"])
    return m


def groups(results):
    grouped = {}
    # Repeated native experiments declare their pre-ordered blocks in the campaign plan.
    blocks = {}
    for plan_file in results.rglob("plan.json"):
        if not plan_file.resolve().is_relative_to(results.resolve()):
            continue
        try:
            plan = json.loads(plan_file.read_text(encoding="utf-8"))
            if plan.get("schema") == "loadwise-native-block-plan/1":
                for row in plan["order"]:
                    if Path(row["directory"]).name == row["directory"]:
                        blocks[plan_file.parent / row["directory"]] = row["block"]
        except (KeyError, ValueError, OSError, TypeError, AttributeError):
            continue
    for file in sorted(results.rglob("mission.json")):
        if not file.resolve().is_relative_to(results.resolve()):
            continue
        try:
            m = read_mission(file)
            profile, policy = m["profile"], m["policy"]
            if policy not in {"adaptive", "conservative", "nominal"} or not (file.parent / "trace.csv").is_file():
                continue
            # Exclude profile-specific SDF parameters only when comparing across payloads.
            common = {k: m[k] for k in ("engine", "physics_step_s", "control_step_s", "delay_s",
                                        "source_sha256", "controller_sha256", "seed", "clock", "python")}
            common.update({k: m.get(k) for k in ("runtime", "execution_mode", "governor_location", "transport")})
            if m.get("transport") == "LW2":
                common.update({k: m.get(k) for k in ("execution", "adapter", "command_ttl_ms", "scenario", "host")})
            native = route_proof(results, file.parent, m)
            block = blocks.get(file.parent)
            if native:
                common.update(target_suite=native["receipt_sha256"], controller_sha256=native["binary_sha256"])
                if block is not None:
                    common["repeat_block"] = block
            # Keep external runs with unknown producer bytes individually identifiable.
            if not common["controller_sha256"]:
                common["uncorrelated_run"] = m.get("run_id", file.parent.name)
            family = digest(common)
            fingerprint = digest([family, m["model_sha256"], m["parameters"]])[:12]
            folder = file.parent.parent.relative_to(results).as_posix()
            step = round(1e6 * m["physics_step_s"])
            key = f"{folder}/{profile}__{step}us__{fingerprint}"
            udp = m.get("transport") == "LW2"
            producer = m.get("execution")
            if udp and producer == "external-target":
                producer = (f"QNX {native['release']} / {native['architecture']} / qnx-pulse" if native else
                            external_windows_label(file.parent, m, results) or "External / target identity unverified")
            if policy in grouped.get(key, {}).get("members", {}):
                key += "__" + digest(file.parent.name)[:8]
            entry = grouped.setdefault(key, {
                "id": key, "kind": "route", "engine": "udp" if udp else "gazebo", "engine_name": m["engine"],
                "archive": False, "profile": profile, "scenario": "producer-loss" if m.get("scenario") == "producer-loss" else "ordinary",
                "execution": m.get("execution"), "adapter": m.get("adapter"),
                "producer_label": producer,
                "family": family, "physics_step_s": m["physics_step_s"], "members": {}, "repeat_block": block,
                "label": (f"QNX {native['release']} · " if native else "") + (f"Block {block} · " if block else "") +
                         f"{profile} · {m['physics_step_s']*1000:g} ms · {folder}"
            })
            entry["members"][policy] = file.parent.relative_to(results).as_posix()
            if native:
                entry.setdefault("native_members", {})[policy] = native
        except (ValueError, OSError, KeyError):
            # In-progress, missing provenance, or unrelated mission records.
            continue
    return grouped


def manifest(results, entry):
    rows = []
    for policy, folder in entry["members"].items():
        m = read_mission(results / folder / "mission.json")
        final = m["final"]
        rows.append(dict(policy=policy, completed=final["complete"], elapsed_s=final["time_s"],
                         line_crossing=final["line_crossing"], rollover=final["rollover"],
                         max_roll_deg=m["max_roll_deg"], max_pitch_deg=m.get("max_pitch_deg"),
                         max_wheel_gap_m=m["max_wheel_gap_m"], max_contact_slip_mps=m.get("max_contact_slip_mps"),
                         max_cross_track_m=m["max_cross_track_m"], reason_counts=m["reason_counts"],
                         min_margin_m=m.get("min_margin_m"), checks=m.get("torque_checks"),
                         expiry_after_kill_ms=m.get("expiry_after_kill_ms"),
                         expiry_after_stop_request_ms=m.get("expiry_after_stop_request_ms"), run_id=m.get("run_id"),
                         trace=folder+"/trace.csv"))
    return {"profile": entry["profile"], "parameters": m["parameters"], "policies": rows,
            "model": m["engine"], "dt_s": m["control_step_s"], "seed": m["seed"]}


def find_runtime(pixi=None, manifest_file=None):
    local = os.environ.get("LOCALAPPDATA")
    if pixi is None:
        pixi = shutil.which("pixi")
        if not pixi and local:
            pixi = Path(local) / "pixi/bin/pixi.exe"
    if manifest_file is None and local:
        manifest_file = Path(local) / "LoadWise/gazebo-harmonic/pixi.toml"
    if not pixi or not manifest_file:
        return None
    pixi, manifest_file = Path(pixi).resolve(), Path(manifest_file).resolve()
    prefix = manifest_file.parent / ".pixi/envs/default"
    interpreter = prefix / ("python.exe" if os.name == "nt" else "bin/python")
    if pixi.is_file() and manifest_file.is_file() and interpreter.is_file() and (manifest_file.parent/"pixi.lock").is_file():
        return pixi, manifest_file
    return None


def run_triplet(root, destination, profile, step, runtime, network=False, scenario="ordinary"):
    pixi, project = runtime
    log = {"action": "udp" if network else "gazebo", "scenario": scenario, "profile": profile, "physics_step_s": step,
           "pixi_manifest_sha256": hashlib.sha256(project.read_bytes()).hexdigest(),
           "pixi_lock_sha256": hashlib.sha256((project.parent/"pixi.lock").read_bytes()).hexdigest(),
           "runs": []}
    destination.mkdir(parents=True)
    policies = ("adaptive",) if scenario == "producer-loss" else ("nominal", "conservative", "adaptive")
    for policy in policies:
        out = destination / policy
        script = "gazebo_bridge/network_mission.py" if network else "gazebo_bridge/mission.py"
        args = [script, "--profile", profile, "--policy", policy, "--out", out.relative_to(root).as_posix()]
        args.extend(["--scenario", "producer-loss" if scenario == "producer-loss" else "mission"] if network else ["--step", str(step)])
        if network:
            args.append("--capture-packets")
        child = subprocess.run([str(pixi), "run", "--locked", "--manifest-path", str(project),
                                "python", *args], cwd=root, capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=300)
        log["runs"].append({"python_args": args, "exit_code": child.returncode})
        (destination / "operator.json").write_text(json.dumps(log,indent=2)+"\n", encoding="utf-8")
        if child.returncode and not (network and (out/"mission.json").is_file()):
            raise ValueError(f"Gazebo {policy} process failed. {(child.stderr or child.stdout)[-1200:]}")
