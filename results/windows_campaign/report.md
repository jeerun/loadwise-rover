# GuardianLab host experiment

These are executed results from a simplified 1-D Python plant and the actual portable C++ governor. They are not QNX, Gazebo, hardware-timing or certified-safety results.

Seed: 7. Scenarios: 15. Step: 0.02 s.

## Results

| Mode | Completed | Collisions | Envelope violations |
|---|---:|---:|---:|
| nominal | 4/15 | 11 | 14 |
| conservative | 14/15 | 1 | 2 |
| adaptive | 13/15 | 2 | 2 |

Nominal is a no-governor architectural ablation, not an industrial controller or an operating-system comparison. Conservative and adaptive execute the same C++ implementation with different declared payload bounds.

## Normal missions

| Scenario | Mode | Completed | Time (s) | Last stopping clearance (m) |
|---|---|---|---:|---:|
| normal_light | nominal | False | — | — |
| normal_light | conservative | True | 5.960 | 1.614 |
| normal_light | adaptive | True | 5.580 | 0.964 |
| normal_heavy | nominal | False | — | — |
| normal_heavy | conservative | True | 7.160 | 0.769 |
| normal_heavy | adaptive | True | 7.160 | 0.769 |

## Collision contexts

| Scenario | Mode | Context |
|---|---|---|
| normal_light | nominal | no_governor_ablation |
| normal_heavy | nominal | no_governor_ablation |
| sensor_blackout | nominal | no_governor_ablation |
| planner_blackout | nominal | no_governor_ablation |
| unmodeled_delay | nominal | reaction_budget_exceeded |
| unmodeled_delay | adaptive | reaction_budget_exceeded |
| initially_infeasible | nominal | initially_physically_infeasible |
| initially_infeasible | conservative | initially_physically_infeasible |
| initially_infeasible | adaptive | initially_physically_infeasible |
| temporary_obstruction | nominal | no_governor_ablation |
| seed_7_003 | nominal | no_governor_ablation |
| seed_7_005 | nominal | no_governor_ablation |
| seed_7_006 | nominal | no_governor_ablation |
| seed_7_007 | nominal | no_governor_ablation |

Contexts explain known violated assumptions; they do not erase or excuse the recorded collision. If a governed collision occurs within the declared model, it is flagged for review.

## Definitions and limitations

- Completion requires reaching the mission goal and slowing to <= 0.02 m/s, with no collision. This is an explicit stopping tolerance. Remaining stopped before the goal is not success.
- Collision means the moving point body crosses an active obstacle plane. A stopping-envelope violation is recorded separately; it can occur without collision.
- The diagnostic physical envelope uses true clearance, the declared force/traction braking model, current imposed command delay and margin. The controller's returned envelope is separately logged. Both reaction-distance formulas assume constant velocity during delay; the independent plant can still accelerate under an earlier command, so these formulas are not exact braking guarantees.
- Finite acceleration and braking are integrated over each step, including time spent at the target speed. Faults and command arrivals are sampled on the step grid, which adds up to one step of timing quantization.
- Payload changes braking only through the declared fixed-force/traction model. This is not a universal relationship for all robots. There is no slip, sensor noise, rolling geometry, tilt, torque control or actuator saturation beyond these explicit limits.
- The initially infeasible case cannot be solved even with immediate ideal braking. Command-delay faults intentionally can exceed the controller's configured reaction budget. These failures are retained.
- All modes start from identical conditions and use identical event schedules. Their sensor streams are recomputed from their own motion; replaying another controller's sensor stream would be an invalid comparison.
- A modeled command queue discards commands with older sequence numbers after a newer command has applied. No network implementation is being claimed.
- Planner blackout means missing heartbeat messages; nominal mission commands are still computed by the host fixture. It does not demonstrate a real planner process crash. Sensor blackout holds the last range measurement; velocity remains an ideal plant-state input.
- All numerical timestamps are simulated time. The subprocess timeout is host I/O protection, not a latency measurement.
- All campaign scenarios and run metrics are saved. CSV traces are retained for every campaign collision/envelope violation and the normal example runs. Reduction candidates retain complete scenarios and metrics; the final reduced case also has a CSV trace.

## Reduced failure

Mode: adaptive. Original scenario: unmodeled_delay. Predicate: physical collision. Attempts: 6.

The reduction removes faults and halves selected magnitudes only while preserving the predicate. It is a local reduction, not a globally minimal counterexample. Every attempted scenario and outcome remains in reduction.json.
