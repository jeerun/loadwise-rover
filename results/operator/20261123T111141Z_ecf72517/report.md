# Gazebo route over LW2 UDP

Simulation seconds start after settling. Each row has its own initial state and its own wheel-torque trajectory. A crossing is measured at a virtual terminal line.

| Trial | Profile | Policy | Outcome | Seconds | Infeasible samples | Min. analytic margin (m) | Format rejects |
|---|---|---|---|---:|---:|---:|---:|
| [raised_centered_adaptive_mission](raised_centered_adaptive_mission/mission.json) | raised_centered | adaptive | docked | 5.98 | 36 | 0.101 | 0 |

Infeasible samples count conservative stopping/turn diagnostics at the 50 Hz host sample rate. Absolute roll/pitch and wheel gaps are independent measurements. Source hashes, live process attribution, terminal clearance, reasons, correlations and lease timing are in each record.

## Native execution and observed cadence

| Trial | Native receipt | Command pairs | Missing sequence IDs | Governor period p50 / p95 / max (ms) |
|---|---|---:|---:|---|
| raised_centered_adaptive_mission | [passed](raised_centered_adaptive_mission/native.json) | 370 | 0 | 20 / 25 / 31 |

Periods use consecutive received command IDs and the producer's elapsed clock. They describe this virtual guest and transport capture. Gaps exclude unobserved sequence IDs before the first and after the last received command. Each native receipt also gives host-arrival periods.

## Matched mission time

- low_centered. A matched pair of verified dockings is unavailable in this campaign.
- raised_centered. A matched pair of verified dockings is unavailable in this campaign.
- raised_offset. A matched pair of verified dockings is unavailable in this campaign.
