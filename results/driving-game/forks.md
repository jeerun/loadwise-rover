# Same instant, two driving decisions

The practice yard can pause a delivery and compare eight more simulation seconds from that exact tick. Both vehicles start with the same pose, steering, speed, contact state and load. The assisted vehicle acts on its current pedestrian estimates. The route-only vehicle follows the same nominal steering and speed planner. Both use the browser's 120 Hz vehicle, steering-rate limits, braking, collision response and docking checks. [Run the driver station](../../submission/Drive-3D.html) · [Measured branches and sample paths](forks.json)

| Starting instant | Assisted response within 8 s | Route-only response within 8 s |
| --- | --- | --- |
| Picker, 3.508 s | Closest worker clearance 224 mm. Still driving at the horizon. | Contact 1.783 s after the fork. Still driving at the horizon. |
| Inspector, 10.708 s | Closest worker clearance 982 mm. Still approaching the dock at the horizon. | Contact after 2.142 s. Reached the dock after 6.508 s. |
| Dock approach, 17.500 s | Docked after 1.708 s. | Identical trajectory and docking time. |

The selected crossing instant is the first live tick on which the sensor-based controller acted for that worker. The picker was at world position (4.900, −0.397) m at the first branch contact. The inspector was at (8.850, 0.074) m at the second. A contact stays in the result even if the rover later docks. At the horizon, an unfinished mission has no completion time. The interactive result reports times relative to its selected instant.

### Keeping the crossings comparable

The live yard releases each actor when the approaching vehicle crosses a painted route station. In the comparison, both branches release each actor on the tick when the assisted reference crosses that station. A worker already moving at the fork keeps the same position, gait, motion direction and schedule in each branch. Each vehicle receives observations determined by its own pose, field of view, occlusion and tracking history. The movement schedule stays inside the simulated world. The controller predicts future motion from observed positions.

Each branch takes a deep copy of the vehicle, the walking actors, the observation memory, the sensor sampling clock and the current control decision. Running a comparison leaves the original delivery at its selected tick. Contact chronology comes from the shared model's 120 Hz contact events. Clearance is a signed two-dimensional distance from each worker's circle to the rover footprint. An overlap before the vehicle's contact response contributes to the minimum. A scripted worker can continue into a stopped vehicle. The value measures geometric overlap in this model and supplies no impact-force estimate.

### Reproduce

From the repository root, run the following command with Node.js. It reconstructs the three cases and matches their checked-in sources, contact times, trajectories and docking records.

```sh
node operator_ui/check_decision_forks.cjs --check
```

The check independently reconstructs actor releases and compares both workers' coordinates on every shared tick. It also checks that changing an invisible actor leaves current controls unchanged, modifying a clone leaves a live sensor memory intact, and pausing during an existing contact retains that contact. The study runs in the browser practice model. The native QNX and Gazebo chicane has its own [physical contact and control records](../chicane/README.md).
