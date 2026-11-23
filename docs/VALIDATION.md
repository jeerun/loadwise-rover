# Executed starter validation — 22 November 2026

These results belong to the **GuardianLab foundation of LoadWise Rover**. They were measured in a Linux x86_64 development environment using the portable C++ implementation and a simplified Python one-dimensional plant. No QNX guest, Gazebo simulation, physical robot, CAD dynamics, turning controller or anti-tip controller was executed.

## Commands actually executed

From the repository root:

```sh
make test
python3 bench/run_campaign.py --seed 7 --output results/starter_run
python3 bench/run_campaign.py --replay results/starter_run/reduced_scenario.json --no-reduce --output results/starter_replay
python3 scripts/check_environment.py
```

`make test` completed successfully: **124 C++ checks** and **16 Python tests**. The Python integration tests invoke the compiled C++ governor; they do not replace it with a Python implementation. Raw test output and environment availability are in `results/validation/`.

The tests cover input validation and stale inputs, finite stopping behavior, scenario validation, mission completion, conservative/adaptive comparisons, failure retention, reduction, and replay. They establish the behavior of this starter under its specified assumptions, not real-world safety.

## Campaign: 15 scenarios, three modes, 45 runs

The published campaign used seed 7 and a simulation step of 0.02 seconds. It includes fixed normal/fault scenarios, an intentionally infeasible starting state, and seeded variations. All scenarios and run summaries remain in `results/starter_run/`.

| Mode | Missions completed | Collisions | Stopping-envelope violations |
| --- | ---: | ---: | ---: |
| Nominal, no governor | 4 / 15 | 11 | 14 |
| Fixed conservative governor | 14 / 15 | 1 | 2 |
| Payload-adaptive governor | 13 / 15 | 2 | 2 |

The nominal mode is an architectural ablation and should not be advertised as a strong industrial baseline. The meaningful comparison is the conservative and adaptive modes, which use the same native implementation with different declared payload bounds.

In the normal light-load example, conservative and adaptive completed in **5.96** and **5.58 simulated seconds**, respectively. In the normal maximum-load example, both took **7.16 simulated seconds**. These are individual examples, not a general performance improvement claim.

Both governed modes collided in the deliberately impossible initial stopping state. Adaptive also collided in a case where imposed command delay exceeded its configured reaction allowance. Those failures remain in the report. **This experiment does not show that adaptive control is always better.**

## Actual saved-case reduction and replay

The reducer selected the adaptive `unmodeled_delay` collision and evaluated six local simplification attempts. The retained case shortened the delay fault's active duration from 9 to 4.5 seconds and reduced its additional command delay from 1.4 to 0.35 seconds while preserving the collision. The scenario's overall duration limit remains 22 seconds. The reduced case's total imposed delay is 0.43 seconds (0.08 baseline plus 0.35 additional), outside the controller's configured 0.25-second reaction budget.

The reduction is a greedy local search under a physical-collision predicate. It is not a globally minimal counterexample or exhaustive proof.

A separate invocation loaded `results/starter_run/reduced_scenario.json` and recomputed all three controller variants. The resulting report in `results/starter_replay/` shows:

| Mode | Completed | Collision |
| --- | --- | --- |
| Nominal | No | Yes |
| Conservative | Yes | No |
| Adaptive | No | Yes |

The replay verifies a reproducible adverse example in the simplified model. It does not mean that this adverse case has already been fixed. Each variant begins from the same conditions and event schedule, with observations recalculated from its own trajectory.

## Boundaries that affect interpretation

- Braking depends on the declared fixed-force/traction model. This is not a universal payload-to-stopping-distance rule for all robots.
- The diagnostic stopping envelope assumes constant velocity over the delay interval. The independent plant can continue accelerating under an earlier command. Thus this envelope is not an exact reachable-set or safety guarantee.
- Sensor blackout holds the last range measurement while velocity remains ideal. Planner blackout suppresses a heartbeat; it is not a native QNX process crash.
- Command delivery uses a simulated queue and sequence ordering. No real networking, IPC, guest scheduling or wall-clock latency is measured.
- Envelope violations and collisions are separate outcomes. Completion requires reaching the goal and slowing to the declared stopping tolerance; remaining stationary before the goal fails.
- No uncertainty campaign validates friction, noisy sensors, incorrect payload metadata or three-dimensional contact behavior yet.

## Next verification that changes the project claim

Use `QNX_INTEGRATION_GATE.md` for actual target execution and `PHYSICS_GATE.md` for three-dimensional stability. Preserve these host results as a foundation, then publish a separately labeled integrated campaign. A successful compile alone cannot validate robot dynamics or a QNX runtime demonstration.
