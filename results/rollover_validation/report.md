# Four-wheel rollover replay at two integration steps

A fresh headless Gazebo DART world ran each row. The same finite wheel motor and steering torques tracked a 1.775 m/s request on a 1.6 m turn. Each rack carried 30 kg. The physical stress input bypassed the route governor. All times below use simulation seconds.

| Payload | Step (ms) | Repeat | ≥60° | First crossing (s) | Peak body angle (°) | Peak wheel gap (mm) |
| --- | ---: | ---: | --- | ---: | ---: | ---: |
| low_centered | 1 | 1 | No | — | 0.00 | -0.00 |
| low_centered | 1 | 2 | No | — | 0.00 | -0.00 |
| low_centered | 0.5 | 1 | No | — | 0.00 | -0.00 |
| low_centered | 0.5 | 2 | No | — | 0.00 | -0.00 |
| raised_centered | 1 | 1 | No | — | 0.00 | 0.00 |
| raised_centered | 1 | 2 | No | — | 0.00 | 0.00 |
| raised_centered | 0.5 | 1 | No | — | 0.00 | 0.00 |
| raised_centered | 0.5 | 2 | No | — | 0.00 | 0.00 |
| raised_offset | 1 | 1 | Yes | 3.54 | 92.99 | 440.61 |
| raised_offset | 1 | 2 | Yes | 3.54 | 92.99 | 440.61 |
| raised_offset | 0.5 | 1 | Yes | 3.56 | 92.84 | 440.37 |
| raised_offset | 0.5 | 2 | Yes | 3.56 | 92.84 | 440.37 |

**Prespecified validation result — PASS.** The archived raised-offset crossing occurred at 3.54 s. The criteria in [plan.json](plan.json) were recorded before running. Wheel gap is inferred from the wheel center height and radius. Joint feedback runs each physics tick, so step sensitivity includes both feedback sampling and integration.

Replay checks data integrity and recomputes the crossing directly from every sampled pose using `python sim/validate_rollover_case.py --verify results/rollover_validation`. For fresh physics, activate the project's locked Gazebo environment and run `python sim/validate_rollover_case.py --out build/new-rollover-validation` from the repository root.
