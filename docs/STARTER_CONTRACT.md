# Starter interface contract (v0.1)

This is a host-side research scaffold, not the final QNX network protocol.

## Portable governor CLI
Build `build/governor_cli` with C++17 and no third-party libraries. It processes one line per observation and immediately flushes one result line. Empty lines are ignored. `--help` prints the format. Malformed input produces a conservative result with reason `INVALID`; it must not terminate the server or emit nonfinite numbers.

Input: thirteen whitespace-separated finite doubles, in this exact order:

1. velocity_mps (>= 0)
2. clearance_m (measured distance to obstacle; may be <= 0)
3. nominal_speed_mps (>= 0)
4. base_mass_kg (> 0)
5. payload_mass_kg (>= 0)
6. brake_force_n (> 0)
7. traction_mu (> 0)
8. reaction_budget_s (>= 0)
9. margin_m (>= 0)
10. sensor_age_s (>= 0)
11. planner_age_s (>= 0)
12. stale_after_s (> 0)
13. max_payload_kg (>= payload_mass_kg; used by the conservative mode)

CLI mode: `build/governor_cli adaptive` (default) or `build/governor_cli conservative`.

Output: five whitespace-separated fields:
`target_speed_mps required_clearance_m allowed_speed_mps decel_mps2 REASON`

Reasons: `CLEAR`, `LIMIT`, `BRAKE`, `STALE_SENSOR`, `STALE_PLANNER`, `INVALID`.

## Proposed bounded model
Use mass = base + payload (adaptive), or base + max_payload (conservative). Model braking deceleration as min(brake_force / mass, traction_mu * 9.80665). This is an explicit simplified fixed-force/traction model, not a universal statement that payload always worsens stopping.

Define tau = reaction_budget_s + sensor_age_s. Required clearance = margin + v*tau + v*v/(2*a). The safe speed bound from available clearance is max(0, sqrt((a*tau)^2 + 2*a*max(0, clearance-margin)) - a*tau), with numerical overflow handled conservatively. A stable equivalent formula is preferable. Stale sensor/planner data requests target speed zero. If current speed exceeds the bound, request zero speed (braking); otherwise cap the nominal target to the bound.

The simulator must implement finite acceleration/deceleration, not teleport velocity. `target_speed = 0` is a command; the body takes time/distance to stop. A violated envelope is not automatically a collision. Record both metrics separately.

## Experiment harness
Python stdlib only. Spawn the actual C++ CLI through a persistent subprocess, never reimplement the controller in Python as the tested path. The 1-D plant is independent Python dynamics with documented discretization. Fault scenarios may include sensor blackout, planner heartbeat loss, delayed command application and a temporary obstruction. Use an integer random seed and export complete scenario JSON and per-run traces. Same scenario means same initial state and event schedule, not reusing a prerecorded sensor stream after control changes.

Search a small declared parameter grid or seeded sample. Preserve all failures; do not tune a case solely to make the improved controller succeed. Reduce a discovered case by removing unnecessary faults and/or reducing magnitudes only when the same violation predicate still holds. Call the outcome a reduced case, never a globally minimal counterexample.

Required comparison: nominal (no governor; illustrative ablation), conservative governor, adaptive governor. Explicitly identify the nominal baseline; it is not an OS comparison or an industrial reference controller. Keep initial conditions and fault schedules equal across modes. Include normal cases and at least one deliberately infeasible initial condition where even immediate braking cannot avoid collision.

Output under `results/<run-id>/`: `campaign.json`, full `scenarios.json`, a reduced failing scenario if found, selected CSV traces, and a concise Markdown report. All numerical results must be derived from actually executed runs. Report completed counts, collisions, stopping clearance and experimental assumptions; do not claim hardware timing or formal guarantees. Optional plots may be generated separately by the root owner.
