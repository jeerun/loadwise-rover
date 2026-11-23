# Gazebo route over LW2 UDP

Simulation seconds start after settling. Each row has its own initial state and its own wheel-torque trajectory. A crossing is measured at a virtual terminal line.

| Trial | Profile | Policy | Outcome | Seconds | Infeasible samples | Min. analytic margin (m) | Format rejects |
|---|---|---|---|---:|---:|---:|---:|
| [external_loopback](external_loopback/mission.json) | raised_centered | adaptive | docked | 5.92 | 37 | 0.100 | 0 |
| [final_low_centered_adaptive_mission](final_low_centered_adaptive_mission/mission.json) | low_centered | adaptive | docked | 4.94 | 21 | 0.091 | 0 |
| [final_low_centered_conservative_mission](final_low_centered_conservative_mission/mission.json) | low_centered | conservative | docked | 6.62 | 46 | 0.188 | 0 |
| [final_low_centered_nominal_mission](final_low_centered_nominal_mission/mission.json) | low_centered | nominal | docked | 4.14 | 0 | -0.037 | 0 |
| [final_raised_centered_adaptive_mission](final_raised_centered_adaptive_mission/mission.json) | raised_centered | adaptive | docked | 6.00 | 37 | 0.100 | 0 |
| [final_raised_centered_conservative_mission](final_raised_centered_conservative_mission/mission.json) | raised_centered | conservative | docked | 6.54 | 46 | 0.139 | 0 |
| [final_raised_centered_nominal_mission](final_raised_centered_nominal_mission/mission.json) | raised_centered | nominal | rollover | 2.72 | 0 | -0.406 | 0 |
| [final_raised_offset_adaptive_mission](final_raised_offset_adaptive_mission/mission.json) | raised_offset | adaptive | docked | 6.64 | 50 | 0.060 | 0 |
| [final_raised_offset_adaptive_producer-loss](final_raised_offset_adaptive_producer-loss/mission.json) | raised_offset | adaptive | host expiry stop | 3.18 | 6 | 0.139 | 0 |
| [final_raised_offset_conservative_mission](final_raised_offset_conservative_mission/mission.json) | raised_offset | conservative | docked | 6.56 | 47 | 0.070 | 0 |
| [final_raised_offset_nominal_mission](final_raised_offset_nominal_mission/mission.json) | raised_offset | nominal | rollover | 2.64 | 0 | -0.539 | 0 |
| [low_centered_conservative](low_centered_conservative/mission.json) | low_centered | conservative | docked | 6.60 | 45 | 0.189 | 0 |
| [low_centered_nominal](low_centered_nominal/mission.json) | low_centered | nominal | line crossing | 3.84 | 0 | -0.034 | 24 |
| [producer_loss](producer_loss/mission.json) | raised_offset | adaptive | host expiry stop | 3.12 | 9 | 0.139 | 0 |
| [raised_centered_adaptive](raised_centered_adaptive/mission.json) | raised_centered | adaptive | docked | 5.98 | 35 | 0.101 | 0 |
| [raised_centered_conservative](raised_centered_conservative/mission.json) | raised_centered | conservative | docked | 6.74 | 48 | 0.139 | 0 |
| [raised_centered_nominal](raised_centered_nominal/mission.json) | raised_centered | nominal | rollover | 2.70 | 0 | -0.405 | 0 |
| [raised_offset_adaptive](raised_offset_adaptive/mission.json) | raised_offset | adaptive | docked | 6.76 | 46 | 0.070 | 0 |
| [raised_offset_conservative](raised_offset_conservative/mission.json) | raised_offset | conservative | docked | 6.70 | 48 | 0.069 | 0 |
| [raised_offset_nominal](raised_offset_nominal/mission.json) | raised_offset | nominal | rollover | 2.64 | 0 | -0.380 | 0 |
| [replay_low_centered_mission](replay_low_centered_mission/mission.json) | low_centered | adaptive | docked | 4.86 | 21 | 0.091 | 0 |
| [replay_raised_offset_mission](replay_raised_offset_mission/mission.json) | raised_offset | adaptive | docked | 6.62 | 47 | 0.070 | 0 |
| [replay_raised_offset_producer-loss](replay_raised_offset_producer-loss/mission.json) | raised_offset | adaptive | host expiry stop | 3.10 | 10 | 0.139 | 0 |
| [run01](run01/mission.json) | low_centered | adaptive | docked | 4.94 | 20 | 0.091 | 0 |

Infeasible samples count conservative stopping/turn diagnostics at the 50 Hz host sample rate. Absolute roll/pitch and wheel gaps are independent measurements. Source hashes, live process attribution, terminal clearance, reasons, correlations and lease timing are in each record.
