# What triggered the native infeasibility flag?

Each row joins the first applied speed flag to its originating state and QNX command. The speed cap can request braking before a turn while the dock still leaves enough distance to stop. The terminal outcome comes from subsequent physical samples.

| Block | Payload / policy | Scenario | First applied speed flag (route s) | Cause | Stop required / available (m) | First applied steer flag (route s) | Outcome |
| ---: | --- | --- | ---: | --- | ---: | ---: | --- |
| 1 | low_centered / nominal | mission | — | — | — | — | [docked](../../results/qnx_curved/low_centered_nominal_mission/native.json) |
| 1 | low_centered / conservative | mission | 1.46 | turn | 2.61 / 6.84 | 3.10 | [docked](../../results/qnx_curved/low_centered_conservative_mission/native.json) |
| 1 | low_centered / adaptive | mission | 3.48 | stop | 1.99 / 1.97 | — | [docked](../../results/qnx_curved/low_centered_adaptive_mission/native.json) |
| 1 | raised_centered / nominal | mission | — | — | — | — | [rollover](../../results/qnx_curved/raised_centered_nominal_mission/native.json) |
| 1 | raised_centered / conservative | mission | 1.46 | turn | 2.48 / 6.84 | 3.14 | [docked](../../results/qnx_curved/raised_centered_conservative_mission/native.json) |
| 1 | raised_centered / adaptive | mission | 1.50 | turn | 2.62 / 6.71 | 3.00 | [docked](../../results/qnx_curved/raised_centered_adaptive_mission/native.json) |
| 1 | raised_offset / nominal | mission | — | — | — | — | [rollover](../../results/qnx_curved/raised_offset_nominal_mission/native.json) |
| 1 | raised_offset / conservative | mission | 1.42 | turn | 2.63 / 6.96 | 3.16 | [docked](../../results/qnx_curved/raised_offset_conservative_mission/native.json) |
| 1 | raised_offset / adaptive | mission | 1.42 | turn | 2.66 / 6.96 | 3.14 | [docked](../../results/qnx_curved/raised_offset_adaptive_mission/native.json) |
| 1 | raised_offset / adaptive | producer-loss | 1.40 | turn | 2.67 / 7.03 | — | [host expiry stop](../../results/qnx_curved/raised_offset_adaptive_producer-loss/native.json) |
| 2 | raised_centered / adaptive | mission | 1.50 | turn | 2.61 / 6.71 | 3.02 | [docked](../../results/qnx_curved_replicates/b2_01_raised_centered_adaptive/native.json) |
| 2 | raised_centered / conservative | mission | 1.46 | turn | 2.62 / 6.90 | 3.12 | [docked](../../results/qnx_curved_replicates/b2_02_raised_centered_conservative/native.json) |
| 2 | raised_offset / conservative | mission | 1.42 | turn | 2.63 / 6.96 | 3.16 | [docked](../../results/qnx_curved_replicates/b2_03_raised_offset_conservative/native.json) |
| 2 | raised_offset / adaptive | mission | 1.48 | turn | 2.60 / 6.84 | 3.14 | [docked](../../results/qnx_curved_replicates/b2_04_raised_offset_adaptive/native.json) |
| 2 | low_centered / adaptive | mission | 3.48 | stop | 1.96 / 1.95 | — | [docked](../../results/qnx_curved_replicates/b2_05_low_centered_adaptive/native.json) |
| 2 | low_centered / conservative | mission | 1.44 | turn | 2.62 / 6.90 | 3.16 | [docked](../../results/qnx_curved_replicates/b2_06_low_centered_conservative/native.json) |
| 3 | raised_offset / adaptive | mission | 1.44 | turn | 2.65 / 6.90 | 3.18 | [docked](../../results/qnx_curved_replicates/b3_01_raised_offset_adaptive/native.json) |
| 3 | raised_offset / conservative | mission | 1.46 | turn | 2.62 / 6.84 | 3.10 | [docked](../../results/qnx_curved_replicates/b3_02_raised_offset_conservative/native.json) |
| 3 | low_centered / conservative | mission | 1.44 | turn | 2.68 / 6.96 | 3.18 | [docked](../../results/qnx_curved_replicates/b3_03_low_centered_conservative/native.json) |
| 3 | low_centered / adaptive | mission | 3.50 | stop | 1.99 / 1.89 | — | [docked](../../results/qnx_curved_replicates/b3_04_low_centered_adaptive/native.json) |
| 3 | raised_centered / adaptive | mission | 1.50 | turn | 2.62 / 6.71 | 3.00 | [docked](../../results/qnx_curved_replicates/b3_05_raised_centered_adaptive/native.json) |
| 3 | raised_centered / conservative | mission | 1.44 | turn | 2.62 / 6.90 | 3.16 | [docked](../../results/qnx_curved_replicates/b3_06_raised_centered_conservative/native.json) |

The host-side audit reconstructs reaction travel under continued drive acceleration and adds the distance to brake from the delayed speed at the command's returned deceleration. The turn calculation uses the unshrunk support edge, the requested route curvature and the limiting admitted profile for each policy. These distances describe the controller's assumptions. The steering flag concerns the separately requested tracking curvature.

The LW2 probe and same-numbered command share a governor-local issue time in `Service::decide`. Only differences within that clock contribute to the age bound. First application time is the host's route simulation time after settling. [diagnostics.json](diagnostics.json) retains both IDs, physical observations, force, approved steering and per-run counts. Subsequent speed flags can have a different cause. Multiple application samples may hold the same command.

From repository root, run `python gazebo_bridge/docking_diagnostics.py --check` using standard Python.
