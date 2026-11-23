# Gazebo route over LW2 UDP

Simulation seconds start after settling. Each row has its own initial state and its own wheel-torque trajectory. A crossing is measured at a virtual terminal line.

| Trial | Profile | Policy | Outcome | Seconds | Infeasible samples | Min. analytic margin (m) | Format rejects |
|---|---|---|---|---:|---:|---:|---:|
| [low_centered_adaptive_mission](low_centered_adaptive_mission/mission.json) | low_centered | adaptive | docked | 4.92 | 20 | 0.091 | 0 |
| [low_centered_conservative_mission](low_centered_conservative_mission/mission.json) | low_centered | conservative | docked | 6.60 | 40 | 0.188 | 0 |
| [low_centered_nominal_mission](low_centered_nominal_mission/mission.json) | low_centered | nominal | docked | 4.18 | 0 | -0.034 | 0 |
| [raised_centered_adaptive_mission](raised_centered_adaptive_mission/mission.json) | raised_centered | adaptive | docked | 5.98 | 34 | 0.101 | 0 |
| [raised_centered_conservative_mission](raised_centered_conservative_mission/mission.json) | raised_centered | conservative | docked | 6.60 | 42 | 0.139 | 0 |
| [raised_centered_nominal_mission](raised_centered_nominal_mission/mission.json) | raised_centered | nominal | rollover | 2.72 | 0 | -0.636 | 0 |
| [raised_offset_adaptive_mission](raised_offset_adaptive_mission/mission.json) | raised_offset | adaptive | docked | 6.60 | 43 | 0.070 | 0 |
| [raised_offset_adaptive_producer-loss](raised_offset_adaptive_producer-loss/mission.json) | raised_offset | adaptive | host expiry stop | 3.08 | 11 | 0.139 | 0 |
| [raised_offset_conservative_mission](raised_offset_conservative_mission/mission.json) | raised_offset | conservative | docked | 6.66 | 48 | 0.069 | 0 |
| [raised_offset_nominal_mission](raised_offset_nominal_mission/mission.json) | raised_offset | nominal | rollover | 2.64 | 0 | -0.682 | 0 |

Infeasible samples count conservative stopping/turn diagnostics at the 50 Hz host sample rate. Absolute roll/pitch and wheel gaps are independent measurements. Source hashes, live process attribution, terminal clearance, reasons, correlations and lease timing are in each record.

## Native execution and observed cadence

| Trial | Native receipt | Command pairs | Missing sequence IDs | Governor period p50 / p95 / max (ms) |
|---|---|---:|---:|---|
| low_centered_adaptive_mission | [passed](low_centered_adaptive_mission/native.json) | 305 | 0 | 20 / 24 / 31 |
| low_centered_conservative_mission | [passed](low_centered_conservative_mission/native.json) | 409 | 0 | 20 / 24 / 28 |
| low_centered_nominal_mission | [passed](low_centered_nominal_mission/native.json) | 257 | 0 | 20 / 29 / 38 |
| raised_centered_adaptive_mission | [passed](raised_centered_adaptive_mission/native.json) | 370 | 0 | 20 / 25 / 38 |
| raised_centered_conservative_mission | [passed](raised_centered_conservative_mission/native.json) | 408 | 0 | 20 / 25 / 32 |
| raised_centered_nominal_mission | [passed](raised_centered_nominal_mission/native.json) | 168 | 0 | 20 / 25 / 28 |
| raised_offset_adaptive_mission | [passed](raised_offset_adaptive_mission/native.json) | 409 | 0 | 20 / 24 / 30 |
| raised_offset_adaptive_producer-loss | [passed](raised_offset_adaptive_producer-loss/native.json) | 98 | 0 | 20 / 26 / 27 |
| raised_offset_conservative_mission | [passed](raised_offset_conservative_mission/native.json) | 407 | 0 | 21 / 28 / 41 |
| raised_offset_nominal_mission | [passed](raised_offset_nominal_mission/native.json) | 162 | 0 | 20 / 28 / 40 |

Periods use consecutive received command IDs and the producer's elapsed clock. They describe this virtual guest and transport capture. Gaps exclude unobserved sequence IDs before the first and after the last received command. Each native receipt also gives host-arrival periods.

## Matched mission time

- low_centered. Fixed 6.60 s, adaptive 4.92 s. Adaptive minus fixed -1.68 simulated seconds.
- raised_centered. Fixed 6.60 s, adaptive 5.98 s. Adaptive minus fixed -0.62 simulated seconds.
- raised_offset. Fixed 6.66 s, adaptive 6.60 s. Adaptive minus fixed -0.06 simulated seconds.
