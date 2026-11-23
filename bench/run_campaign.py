#!/usr/bin/env python3
"""Reproducible host experiment using the real C++ governor over stdin/stdout.

The independent plant is one dimensional. Force and traction limit braking;
constant acceleration over each time step integrates position and speed. It
is not a Gazebo model, hardware timing experiment, or safety certification.
"""

from __future__ import annotations

import argparse
import copy
import csv
import hashlib
from datetime import datetime, timezone
import heapq
import json
import math
import os
from pathlib import Path
import queue
import random
import platform
import subprocess
import sys
import threading
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONTROLLER = ROOT / "build" / ("governor_cli.exe" if os.name == "nt" else "governor_cli")
GRAVITY_MPS2 = 9.80665
MODES = ("nominal", "conservative", "adaptive")
REASONS = {"CLEAR", "LIMIT", "BRAKE", "STALE_SENSOR", "STALE_PLANNER", "INVALID"}
FAULT_KINDS = {"sensor_blackout", "planner_blackout", "command_delay"}


def write_json(path: Path, data: Any) -> None:
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def provenance(executable: Path) -> dict[str, Any]:
    sources = ["src/governor.cpp", "src/governor_cli.cpp", "include/guardianlab/governor.hpp", "bench/run_campaign.py"]
    git = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True)
    return {"revision": git.stdout.strip() if git.returncode == 0 else None,
            "source_sha256": {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in sources},
            "controller_sha256": hashlib.sha256(executable.read_bytes()).hexdigest(),
            "system": platform.platform(), "machine": platform.machine(), "python": platform.python_version(),
            "time_domain": "integer simulation step times dt_s; process I/O timeout uses host time"}


def scenario(name: str, **changes: Any) -> dict[str, Any]:
    result: dict[str, Any] = {
        "id": name,
        "description": "A 1-D delivery toward a stop line before a fixed obstacle.",
        "base_mass_kg": 20.0,
        "payload_mass_kg": 0.0,
        "max_payload_kg": 40.0,
        "brake_force_n": 40.0,
        "traction_mu": 0.6,
        "initial_x_m": 0.0,
        "initial_speed_mps": 0.0,
        "cruise_speed_mps": 3.0,
        "accel_mps2": 1.4,
        "goal_m": 10.0,
        "obstacle_m": 12.0,
        "obstacle_active_from_s": 0.0,
        "obstacle_active_until_s": None,
        "clear_range_m": 100.0,
        "reaction_budget_s": 0.25,
        "margin_m": 0.5,
        "stale_after_s": 0.25,
        "command_delay_s": 0.08,
        "duration_s": 22.0,
        "faults": [],
    }
    result.update(changes)
    return result


def active(fault: dict[str, Any], t: float) -> bool:
    return fault["start_s"] <= t < fault["start_s"] + fault["duration_s"]


def obstacle_active(s: dict[str, Any], t: float) -> bool:
    return (
        s["obstacle_m"] is not None
        and t >= s["obstacle_active_from_s"]
        and (s["obstacle_active_until_s"] is None or t < s["obstacle_active_until_s"])
    )


def plant_decel(s: dict[str, Any]) -> float:
    return min(
        s["brake_force_n"] / (s["base_mass_kg"] + s["payload_mass_kg"]),
        s["traction_mu"] * GRAVITY_MPS2,
    )


def validate_scenario(s: dict[str, Any]) -> None:
    required = scenario("schema")
    missing = set(required) - set(s)
    extra = set(s) - set(required)
    if missing or extra:
        raise ValueError(f"Scenario fields missing={sorted(missing)}, unknown={sorted(extra)}")
    if not isinstance(s["id"], str) or not s["id"] or any(c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-" for c in s["id"]):
        raise ValueError("Scenario id must contain only letters, digits, '-' and '_'.")
    if not isinstance(s["description"], str):
        raise ValueError("Scenario description must be a string.")
    for key, value in s.items():
        if key in {"id", "description", "faults"}:
            continue
        if value is None and key in {"obstacle_m", "obstacle_active_until_s"}:
            continue
        if isinstance(value, bool) or not isinstance(value, (float, int)) or not math.isfinite(value):
            raise ValueError(f"{key} must be a finite number.")
    for key in ("base_mass_kg", "brake_force_n", "traction_mu", "cruise_speed_mps", "accel_mps2", "clear_range_m", "stale_after_s", "duration_s"):
        if s[key] <= 0:
            raise ValueError(f"{key} must be positive.")
    for key in ("payload_mass_kg", "max_payload_kg", "initial_speed_mps", "reaction_budget_s", "margin_m", "command_delay_s", "obstacle_active_from_s"):
        if s[key] < 0:
            raise ValueError(f"{key} must be nonnegative.")
    if s["max_payload_kg"] < s["payload_mass_kg"]:
        raise ValueError("max_payload_kg must be at least payload_mass_kg.")
    if s["goal_m"] <= s["initial_x_m"]:
        raise ValueError("goal_m must be beyond initial_x_m.")
    if s["obstacle_active_until_s"] is not None and s["obstacle_active_until_s"] <= s["obstacle_active_from_s"]:
        raise ValueError("Obstacle removal must follow activation.")
    if s["duration_s"] > 120 or s["clear_range_m"] > 10000:
        raise ValueError("Starter bounds are duration <= 120 s and clear range <= 10000 m.")
    if not math.isfinite(s["base_mass_kg"] + s["payload_mass_kg"]):
        raise ValueError("Derived total mass must be finite.")
    decel = plant_decel(s)
    if not math.isfinite(decel) or decel <= 0:
        raise ValueError("Derived plant deceleration must be finite and positive.")
    stopping = s["initial_speed_mps"] * s["initial_speed_mps"] / (2 * decel)
    if not math.isfinite(stopping):
        raise ValueError("Initial stopping distance is outside the numerical plant range.")
    if not isinstance(s["faults"], list):
        raise ValueError("faults must be a list.")
    for f in s["faults"]:
        if not isinstance(f, dict) or f.get("kind") not in FAULT_KINDS:
            raise ValueError("Unknown fault kind.")
        allowed = {"kind", "start_s", "duration_s"} | ({"extra_delay_s"} if f["kind"] == "command_delay" else set())
        if set(f) != allowed:
            raise ValueError(f"Invalid fields for {f['kind']}.")
        for key in allowed - {"kind"}:
            val = f[key]
            if isinstance(val, bool) or not isinstance(val, (float, int)) or not math.isfinite(val) or val < 0:
                raise ValueError(f"Fault {key} must be finite and nonnegative.")


class GovernorClient:
    """One persistent native controller process; no Python controller substitute."""

    def __init__(self, executable: Path, mode: str, timeout_s: float = 5.0):
        if mode not in ("adaptive", "conservative"):
            raise ValueError("A native client requires adaptive or conservative mode.")
        self.mode = mode
        self.timeout_s = timeout_s
        self.responses: queue.Queue[str | None] = queue.Queue()
        self.calls = 0
        self.process = subprocess.Popen(
            [str(executable.resolve()), mode], stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=None, text=True, bufsize=1,
        )
        self.reader = threading.Thread(target=self._read, daemon=True)
        self.reader.start()

    def _read(self) -> None:
        assert self.process.stdout is not None
        try:
            for line in self.process.stdout:
                self.responses.put(line)
        finally:
            self.responses.put(None)

    def decide(self, observation: list[float]) -> dict[str, Any]:
        if len(observation) != 13 or not all(math.isfinite(v) for v in observation):
            raise ValueError("Native observations require 13 finite numbers.")
        if self.process.poll() is not None:
            raise RuntimeError(f"Native {self.mode} controller exited prematurely.")
        assert self.process.stdin is not None
        self.process.stdin.write(" ".join(format(v, ".17g") for v in observation) + "\n")
        self.process.stdin.flush()
        try:
            line = self.responses.get(timeout=self.timeout_s)
        except queue.Empty as exc:
            raise RuntimeError("Native controller did not answer within the host I/O timeout.") from exc
        if line is None:
            raise RuntimeError("Native controller closed its output unexpectedly.")
        fields = line.split()
        if len(fields) != 5 or fields[4] not in REASONS:
            raise RuntimeError(f"Native controller returned an invalid result: {line!r}")
        values = [float(value) for value in fields[:4]]
        if not all(math.isfinite(value) and value >= 0 for value in values):
            raise RuntimeError("Native controller returned nonfinite or negative values.")
        self.calls += 1
        return dict(zip(("target_speed_mps", "required_clearance_m", "allowed_speed_mps", "decel_mps2"), values), reason=fields[4])

    def close(self) -> None:
        if self.process.stdin is not None:
            try:
                self.process.stdin.close()
            except (BrokenPipeError, OSError):
                pass
        try:
            self.process.wait(timeout=1.0)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait(timeout=1.0)
        self.reader.join(timeout=1.0)
        if self.process.stdout is not None:
            self.process.stdout.close()


def integrate_motion(x: float, velocity: float, target: float, acceleration: float, braking: float, dt: float) -> tuple[float, float]:
    """Exact integration until target speed, then constant speed for the rest."""
    if dt <= 0 or acceleration <= 0 or braking <= 0 or min(velocity, target) < 0:
        raise ValueError("Invalid plant inputs.")
    if target == velocity:
        return x + velocity * dt, velocity
    rate = acceleration if target > velocity else -braking
    change_time = min(dt, abs((target - velocity) / rate))
    new_velocity = max(0.0, velocity + rate * change_time)
    distance = velocity * change_time + 0.5 * rate * change_time * change_time
    distance += new_velocity * (dt - change_time)
    return x + distance, new_velocity


def observation(s: dict[str, Any], v: float, sensed: float, nominal: float, sensor_age: float, planner_age: float) -> list[float]:
    return [v, sensed, nominal, s["base_mass_kg"], s["payload_mass_kg"], s["brake_force_n"], s["traction_mu"], s["reaction_budget_s"], s["margin_m"], sensor_age, planner_age, s["stale_after_s"], s["max_payload_kg"]]


def simulate(s: dict[str, Any], mode: str, client: GovernorClient | None, dt: float = 0.02) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    validate_scenario(s)
    if mode not in MODES or not 0.001 <= dt <= 0.1:
        raise ValueError("Unknown mode or dt outside [0.001, 0.1] seconds.")
    if mode != "nominal" and (client is None or client.mode != mode):
        raise ValueError("Governed simulation requires the matching real C++ client.")
    x, v = float(s["initial_x_m"]), float(s["initial_speed_mps"])
    a = plant_decel(s)
    last_sensor = last_planner = 0.0
    sensed = s["obstacle_m"] - x if obstacle_active(s, 0.0) else s["clear_range_m"]
    initial_clearance = s["obstacle_m"] - x if obstacle_active(s, 0.0) else None
    initial_infeasible = initial_clearance is not None and initial_clearance < v * v / (2 * a)
    fault_infeasible = False
    was_obstacle = obstacle_active(s, 0.0)
    actuator_target = v
    last_applied_seq = -1
    commands: list[tuple[float, int, float]] = []
    trace: list[dict[str, Any]] = []
    collisions = False
    completed = False
    first_envelope_s = None
    min_clearance = initial_clearance
    reason_counts: dict[str, int] = {}
    stop_clearances: list[float] = []
    previous_moving = v > 0.02
    end_s = 0.0
    max_imposed_delay = 0.0
    for seq in range(math.ceil(s["duration_s"] / dt) + 1):
        t = min(seq * dt, s["duration_s"])
        present = obstacle_active(s, t)
        actual_clearance = s["obstacle_m"] - x if present else s["clear_range_m"]
        if present and not was_obstacle and actual_clearance < v * v / (2 * a):
            fault_infeasible = True
        was_obstacle = present
        if present:
            min_clearance = actual_clearance if min_clearance is None else min(min_clearance, actual_clearance)
        faults = [f for f in s["faults"] if active(f, t)]
        sensor_down = any(f["kind"] == "sensor_blackout" for f in faults)
        planner_down = any(f["kind"] == "planner_blackout" for f in faults)
        if not sensor_down:
            sensed, last_sensor = actual_clearance, t
        if not planner_down:
            last_planner = t
        sensor_age, planner_age = max(0.0, t - last_sensor), max(0.0, t - last_planner)
        nominal = 0.0 if x >= s["goal_m"] else s["cruise_speed_mps"]
        if mode == "nominal":
            result = {"target_speed_mps": nominal, "required_clearance_m": None, "allowed_speed_mps": None, "decel_mps2": a, "reason": "NOMINAL_ABLATION"}
        else:
            assert client is not None
            result = client.decide(observation(s, v, sensed, nominal, sensor_age, planner_age))
        delay = s["command_delay_s"] + max((f["extra_delay_s"] for f in faults if f["kind"] == "command_delay"), default=0.0)
        max_imposed_delay = max(max_imposed_delay, delay)
        heapq.heappush(commands, (t + delay, seq, result["target_speed_mps"]))
        while commands and commands[0][0] <= t + 1e-12:
            _, command_seq, command = heapq.heappop(commands)
            if command_seq > last_applied_seq:
                actuator_target, last_applied_seq = command, command_seq
        # Ground-truth envelope is separate from the controller's returned envelope.
        # It uses true distance, actual plant braking and this step's imposed delay.
        physical_required = s["margin_m"] + v * delay + v * v / (2 * a)
        # A pending command can keep accelerating until a brake takes effect.
        # Include one sampling step, then full finite braking at the plant limit.
        horizon = delay + dt
        arrival_speed = v + s["accel_mps2"] * horizon
        accelerating_required = (s["margin_m"] + v * horizon + 0.5 * s["accel_mps2"] * horizon**2
                                 + arrival_speed**2 / (2 * a))
        envelope_bad = bool(present and v > 1e-8 and actual_clearance + 1e-9 < physical_required)
        if envelope_bad and first_envelope_s is None:
            first_envelope_s = t
        controller_bad = result["required_clearance_m"] is not None and result["required_clearance_m"] > sensed + 1e-9
        reason = result["reason"]
        reason_counts[reason] = reason_counts.get(reason, 0) + 1
        stopped = v <= 0.02
        if stopped and previous_moving and present:
            stop_clearances.append(actual_clearance)
        previous_moving = not stopped
        completed = bool(x >= s["goal_m"] and stopped and not collisions)
        collisions = bool(collisions or (present and actual_clearance <= 0))
        if collisions:
            completed = False
        trace.append({
            "time_s": t, "position_m": x, "velocity_mps": v,
            "nominal_speed_mps": nominal, "requested_speed_mps": result["target_speed_mps"],
            "applied_speed_mps": actuator_target, "obstacle_present": int(present),
            "clearance_m": actual_clearance if present else None, "sensed_clearance_m": sensed,
            "sensor_age_s": sensor_age, "planner_age_s": planner_age,
            "command_delay_s": delay, "physical_required_clearance_m": physical_required,
            "accelerating_delay_clearance_bound_m": accelerating_required,
            "controller_required_clearance_m": result["required_clearance_m"],
            "allowed_speed_mps": result["allowed_speed_mps"], "decel_mps2": a,
            "physical_envelope_violation": int(envelope_bad),
            "controller_envelope_violation": int(controller_bad), "collision": int(collisions),
            "mission_complete": int(completed), "reason": reason,
        })
        end_s = t
        if completed or collisions or t >= s["duration_s"]:
            break
        step = min(dt, s["duration_s"] - t)
        x, v = integrate_motion(x, v, actuator_target, s["accel_mps2"], a, step)
        # Commands and faults are sampled at dt. A physical obstacle present for
        # this entire integration step cannot be crossed without a collision.
        if present and x >= s["obstacle_m"]:
            collisions = True
    budget_exceeded = max_imposed_delay + dt > s["reaction_budget_s"] + 1e-12
    if not collisions:
        collision_context = "no_collision"
    elif initial_infeasible:
        collision_context = "initially_physically_infeasible"
    elif fault_infeasible:
        collision_context = "infeasible_at_obstacle_activation"
    elif budget_exceeded:
        collision_context = "reaction_budget_exceeded"
    else:
        collision_context = "within_declared_model_review_required" if mode != "nominal" else "no_governor_ablation"
    metric = {
        "scenario_id": s["id"], "mode": mode, "completed": completed,
        "collision": collisions, "end_time_s": end_s,
        "completion_time_s": end_s if completed else None,
        "final_position_m": x, "final_speed_mps": v,
        "goal_progress": min(1.0, max(0.0, (x - s["initial_x_m"]) / (s["goal_m"] - s["initial_x_m"]))),
        "min_obstacle_clearance_m": min_clearance,
        "last_stopping_clearance_m": stop_clearances[-1] if stop_clearances else None,
        "envelope_violated": first_envelope_s is not None,
        "first_envelope_violation_s": first_envelope_s,
        "envelope_violation_samples": sum(row["physical_envelope_violation"] for row in trace),
        "initial_physically_infeasible": initial_infeasible,
        "infeasible_at_obstacle_activation": fault_infeasible,
        "max_imposed_command_delay_s": max_imposed_delay,
        "reaction_budget_exceeded_including_step": budget_exceeded,
        "collision_context": collision_context,
        "samples": len(trace), "reason_counts": reason_counts,
    }
    return metric, trace


def campaign_scenarios(seed: int, count: int) -> list[dict[str, Any]]:
    rng = random.Random(seed)
    fixed = [
        scenario("normal_light", description="Normal light-load mission; compare fixed worst-load and adaptive limits."),
        scenario("normal_heavy", payload_mass_kg=40.0, duration_s=30.0, description="Normal mission at the declared maximum payload."),
        scenario("sensor_blackout", faults=[{"kind": "sensor_blackout", "start_s": 2.0, "duration_s": 1.0}], description="A temporary sensor dropout. Measurements resume after the fault."),
        scenario("planner_blackout", faults=[{"kind": "planner_blackout", "start_s": 2.0, "duration_s": 1.0}], description="Planner heartbeat loss; independent motion governor requests a stop."),
        scenario("unmodeled_delay", faults=[{"kind": "command_delay", "start_s": 1.0, "duration_s": 9.0, "extra_delay_s": 1.4}], description="Command delay deliberately exceeds the controller's stated reaction budget."),
        scenario("initially_infeasible", payload_mass_kg=40.0, initial_speed_mps=3.0, goal_m=4.0, obstacle_m=1.0, description="Deliberately infeasible: immediate ideal braking already needs more than the available 1 m."),
        scenario("temporary_obstruction", obstacle_m=8.0, obstacle_active_until_s=8.0, goal_m=16.0, duration_s=25.0, description="An obstacle blocks the route until t=8 s. Stopping forever cannot complete the mission."),
    ]
    for i in range(count):
        payload = rng.choice([0.0, 10.0, 25.0, 40.0])
        speed = rng.choice([2.0, 2.5, 3.0])
        kind = rng.choice([None, "sensor_blackout", "planner_blackout", "command_delay"])
        faults: list[dict[str, Any]] = []
        if kind is not None:
            f: dict[str, Any] = {"kind": kind, "start_s": rng.choice([1.0, 2.0, 3.0]), "duration_s": rng.choice([0.5, 1.0, 2.0, 6.0])}
            if kind == "command_delay":
                f["extra_delay_s"] = rng.choice([0.1, 0.4, 0.9, 1.5])
            faults.append(f)
        fixed.append(scenario(f"seed_{seed}_{i:03d}", payload_mass_kg=payload, cruise_speed_mps=speed, brake_force_n=rng.choice([30.0, 40.0, 55.0]), duration_s=30.0, faults=faults, description=f"Seeded sample {i}; seed={seed}. All parameters and faults are exported."))
    return fixed


def save_trace(path: Path, trace: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(trace[0]))
        writer.writeheader()
        writer.writerows(trace)


def reduce_case(original: dict[str, Any], mode: str, client: GovernorClient | None, dt: float, max_attempts: int = 24) -> dict[str, Any]:
    """Greedy local reduction preserving physical collision, never global minimality."""
    initial_metric, _ = simulate(original, mode, client, dt)
    if not initial_metric["collision"]:
        raise ValueError("The collision reduction predicate is false for the original scenario.")
    current = copy.deepcopy(original)
    attempts: list[dict[str, Any]] = []

    def try_candidate(candidate: dict[str, Any], change: str) -> bool:
        nonlocal current
        if len(attempts) >= max_attempts:
            return False
        metric, _ = simulate(candidate, mode, client, dt)
        preserved = bool(metric["collision"])
        attempts.append({"change": change, "preserved_collision": preserved, "scenario": copy.deepcopy(candidate), "metrics": metric})
        if preserved:
            current = candidate
        return preserved

    index = 0
    while index < len(current["faults"]) and len(attempts) < max_attempts:
        candidate = copy.deepcopy(current)
        del candidate["faults"][index]
        if not try_candidate(candidate, f"remove fault {index}"):
            index += 1
    for index in range(len(current["faults"])):
        for key in ("duration_s", "extra_delay_s"):
            if key not in current["faults"][index]:
                continue
            for _ in range(5):
                if len(attempts) >= max_attempts:
                    break
                candidate = copy.deepcopy(current)
                value = candidate["faults"][index][key]
                if value <= dt:
                    break
                candidate["faults"][index][key] = value / 2.0
                if not try_candidate(candidate, f"halve fault {index} {key}"):
                    break
    final_metric, final_trace = simulate(current, mode, client, dt)
    return {"predicate": "physical_collision", "mode": mode, "method": "greedy fault deletion and magnitude halving", "globally_minimal": False, "attempt_limit": max_attempts, "original_scenario": original, "original_metrics": initial_metric, "reduced_scenario": current, "reduced_metrics": final_metric, "attempts": attempts, "trace": final_trace}


def report(campaign: dict[str, Any]) -> str:
    rows = campaign["runs"]
    lines = [
        "# GuardianLab host experiment", "",
        "These are executed results from a simplified 1-D Python plant and the actual portable C++ governor. They are not QNX, Gazebo, hardware-timing or certified-safety results.", "",
        f"Seed: {campaign['seed']}. Scenarios: {len(campaign['scenario_ids'])}. Step: {campaign['dt_s']} s.", "",
        "## Results", "",
        "| Mode | Completed | Collisions | Envelope violations |",
        "|---|---:|---:|---:|",
    ]
    for mode in MODES:
        group = [r for r in rows if r["mode"] == mode]
        lines.append(f"| {mode} | {sum(r['completed'] for r in group)}/{len(group)} | {sum(r['collision'] for r in group)} | {sum(r['envelope_violated'] for r in group)} |")
    lines.extend(["", "Nominal is a no-governor architectural ablation, not an industrial controller or an operating-system comparison. Conservative and adaptive execute the same C++ implementation with different declared payload bounds.", "", "## Normal missions", "", "| Scenario | Mode | Completed | Time (s) | Last stopping clearance (m) |", "|---|---|---|---:|---:|"])
    for r in rows:
        if r["scenario_id"].startswith("normal_"):
            completion = "—" if r["completion_time_s"] is None else f"{r['completion_time_s']:.3f}"
            clearance = "—" if r["last_stopping_clearance_m"] is None else f"{r['last_stopping_clearance_m']:.3f}"
            lines.append(f"| {r['scenario_id']} | {r['mode']} | {r['completed']} | {completion} | {clearance} |")
    lines.extend(["", "## Collision contexts", "", "| Scenario | Mode | Context |", "|---|---|---|"])
    for r in rows:
        if r["collision"]:
            lines.append(f"| {r['scenario_id']} | {r['mode']} | {r['collision_context']} |")
    lines.extend(["", "Contexts explain known violated assumptions; they do not erase or excuse the recorded collision. If a governed collision occurs within the declared model, it is flagged for review.", "", "## Definitions and limitations", "",
        "- Completion requires reaching the mission goal and slowing to <= 0.02 m/s, with no collision. This is an explicit stopping tolerance. Remaining stopped before the goal is not success.",
        "- Collision means the moving point body crosses an active obstacle plane. A stopping-envelope violation is recorded separately; it can occur without collision.",
        "- The diagnostic physical envelope uses true clearance, the declared force/traction braking model, current imposed command delay and margin. The controller's returned envelope is separately logged. Both reaction-distance formulas assume constant velocity during delay; the independent plant can still accelerate under an earlier command, so these formulas are not exact braking guarantees.",
        "- Finite acceleration and braking are integrated over each step, including time spent at the target speed. Faults and command arrivals are sampled on the step grid, which adds up to one step of timing quantization.",
        "- Payload changes braking only through the declared fixed-force/traction model. This is not a universal relationship for all robots. There is no slip, sensor noise, rolling geometry, tilt, torque control or actuator saturation beyond these explicit limits.",
        "- The initially infeasible case cannot be solved even with immediate ideal braking. Command-delay faults intentionally can exceed the controller's configured reaction budget. These failures are retained.",
        "- All modes start from identical conditions and use identical event schedules. Their sensor streams are recomputed from their own motion; replaying another controller's sensor stream would be an invalid comparison.",
        "- A modeled command queue discards commands with older sequence numbers after a newer command has applied. No network implementation is being claimed.",
        "- Planner blackout means missing heartbeat messages; nominal mission commands are still computed by the host fixture. It does not demonstrate a real planner process crash. Sensor blackout holds the last range measurement; velocity remains an ideal plant-state input.",
        "- All numerical timestamps are simulated time. The subprocess timeout is host I/O protection, not a latency measurement.",
        "- All campaign scenarios and run metrics are saved. CSV traces are retained for every campaign collision/envelope violation and the normal example runs. Reduction candidates retain complete scenarios and metrics; the final reduced case also has a CSV trace.", ""])
    if campaign["reduction"]:
        reduction = campaign["reduction"]
        lines.extend(["## Reduced failure", "", f"Mode: {reduction['mode']}. Original scenario: {reduction['scenario_id']}. Predicate: physical collision. Attempts: {reduction['attempts']}.", "", "The reduction removes faults and halves selected magnitudes only while preserving the predicate. It is a local reduction, not a globally minimal counterexample. Every attempted scenario and outcome remains in reduction.json.", ""])
    else:
        lines.extend(["## Reduced failure", "", "No feasible-start collision was selected for reduction in the requested mode, or reduction was disabled. The campaign still records every failure.", ""])
    return "\n".join(lines)


def load_scenarios(path: Path) -> list[dict[str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, dict) and "reduced_scenario" in data:
        data = data["reduced_scenario"]
    result = data if isinstance(data, list) else [data]
    for s in result:
        validate_scenario(s)
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    parser.add_argument("--controller", type=Path, default=DEFAULT_CONTROLLER, help="Actual native CLI built for the host")
    parser.add_argument("--seed", type=int, default=7, help="Seed for the finite sampled parameter campaign")
    parser.add_argument("--cases", type=int, default=8, help="Additional seeded cases after seven documented fixed scenarios")
    parser.add_argument("--dt", type=float, help="Simulation step in seconds; defaults to the saved replay step or 0.02")
    parser.add_argument("--replay", type=Path, help="Replay one exported scenario, scenarios list, or reduction.json")
    parser.add_argument("--output", type=Path, help="New or empty destination; default results/<UTC run id>")
    parser.add_argument("--no-reduce", action="store_true", help="Skip greedy collision reduction")
    parser.add_argument("--reduce-mode", choices=MODES, default="adaptive", help="Mode whose feasible-start collision is reduced")
    args = parser.parse_args(argv)
    if args.dt is None:
        saved = args.replay.parent / "campaign.json" if args.replay else None
        args.dt = json.loads(saved.read_text(encoding="utf-8"))["dt_s"] if saved and saved.is_file() else 0.02
    if not args.controller.is_file():
        parser.error(f"Native controller not found: {args.controller}. Run make first.")
    if not 0 <= args.cases <= 100 or not 0 <= args.seed <= 2**32 - 1 or not 0.001 <= args.dt <= 0.1:
        parser.error("Require cases in [0,100], seed in [0,2^32-1], dt in [0.001,0.1].")
    scenarios = load_scenarios(args.replay) if args.replay else campaign_scenarios(args.seed, args.cases)
    if len({s["id"] for s in scenarios}) != len(scenarios):
        parser.error("Scenario ids must be unique.")
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ") + f"_seed{args.seed}"
    output = args.output or ROOT / "results" / run_id
    if output.exists() and any(output.iterdir()):
        parser.error(f"Refusing to overwrite nonempty result directory: {output}")
    output.mkdir(parents=True, exist_ok=True)
    write_json(output / "scenarios.json", scenarios)
    clients: dict[str, GovernorClient] = {}
    try:
        for mode in ("conservative", "adaptive"):
            clients[mode] = GovernorClient(args.controller, mode)
        runs = []
        for s in scenarios:
            for mode in MODES:
                metric, trace = simulate(s, mode, clients.get(mode), args.dt)
                if metric["collision"] or metric["envelope_violated"] or s["id"].startswith("normal_") or len(scenarios) <= 2:
                    trace_path = Path("traces") / f"{s['id']}__{mode}.csv"
                    save_trace(output / trace_path, trace)
                    metric["trace_csv"] = trace_path.as_posix()
                else:
                    metric["trace_csv"] = None
                runs.append(metric)
        reduction_summary = None
        if not args.no_reduce:
            selected = next((r for r in runs if r["mode"] == args.reduce_mode and r["collision"] and not r["initial_physically_infeasible"] and not r["infeasible_at_obstacle_activation"]), None)
            if selected is not None:
                chosen = next(s for s in scenarios if s["id"] == selected["scenario_id"])
                reduced = reduce_case(chosen, args.reduce_mode, clients.get(args.reduce_mode), args.dt)
                save_trace(output / "traces" / "reduced_failure.csv", reduced.pop("trace"))
                write_json(output / "reduction.json", reduced)
                write_json(output / "reduced_scenario.json", reduced["reduced_scenario"])
                reduction_summary = {"mode": args.reduce_mode, "scenario_id": chosen["id"], "attempts": len(reduced["attempts"]), "globally_minimal": False}
        campaign = {"schema_version": "0.2", "status": "executed_host_1d_experiment_not_qnx_or_gazebo",
                    "seed": args.seed, "dt_s": args.dt, "controller_path": args.controller.name,
                    "provenance": provenance(args.controller), "scenario_ids": [s["id"] for s in scenarios],
                    "runs": runs, "native_controller_calls": {m: c.calls for m, c in clients.items()},
                    "reduction": reduction_summary}
        write_json(output / "campaign.json", campaign)
        (output / "report.md").write_text(report(campaign), encoding="utf-8")
        print(f"Executed {len(scenarios)} scenarios in 3 modes. Results: {output}")
        for mode in MODES:
            group = [r for r in runs if r["mode"] == mode]
            print(f"{mode}: completed={sum(r['completed'] for r in group)}/{len(group)}, collisions={sum(r['collision'] for r in group)}, envelope_violations={sum(r['envelope_violated'] for r in group)}")
        return 0
    finally:
        for client in clients.values():
            client.close()


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, RuntimeError, OSError, json.JSONDecodeError) as error:
        print(f"Experiment failed: {error}", file=sys.stderr)
        raise SystemExit(1)
