# Initial steering commissioning

Three real QNX/Gazebo trials ran against model digest `bd533a818f2714edc7f7361ca9c25660ac2644aedda29979ed9e474e023d518c`. The dispatcher stopped when a physical tracking defect was found. Each native receipt reports command delivery independently of the mission outcome.

| Trial | Observed outcome |
| --- | --- |
| Raised offset, adaptive | Timed out after 25.00 simulated seconds. At 3.00 s QNX approved 1.107 m⁻¹ while measured front-left and rear-left steer angles remained near zero. At the deadline, cross-track error exceeded 33 m. |
| Low centered, nominal | Timed out after 25.00 simulated seconds. |
| Raised centered, nominal | Reached the 60° body attitude rollover predicate at 20.26 simulated seconds. |

The original captured packets, poses, world, physical trace and per-trial native receipts remain in the trial subdirectories. The `sources` directory preserves the original model and principal changing plant, runner and campaign sources. Each can be checked against the corresponding LF-normalized digest in the raised-offset mission. These trials document the original assembly defect and are excluded from comparisons of subsequent engineering revisions.
