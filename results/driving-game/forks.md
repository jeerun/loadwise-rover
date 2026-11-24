# Same instant, two driving decisions

Pause a drive and select **Compare decisions**. Both copies inherit the same pose, load, steering, speed, contact history and tracked observations. One controller predicts where a transfer shuttle will move and can steer or brake. The other follows its original route. Each advances its own 120 Hz vehicle model. [Run the driver station](../../submission/Drive-3D.html) · [Recorded branches and contact chronology](forks.json)

| Starting instant | Predictive assist in the next 8 s | Route only in the next 8 s |
| --- | --- | --- |
| Outbound shuttle, 3.608 s | Minimum cart clearance 204 mm. Still driving. | Contact after 1.808 s. Still driving. |
| Returning shuttle, 11.308 s | Minimum cart clearance 780 mm. Still approaching the dock. | Passed with a 2.68 mm minimum clearance and docked after 5.242 s. |
| Dock approach, 17.500 s | Docked after 1.983 s. | Same trajectory and docking time. |

The outbound shuttle’s center was at (4.900, −0.415) m at the first branch contact. The returning shuttle reverses its wheels after stopping. In this encounter, the route-only branch arrived first with a much smaller clearance.

The live yard releases a machine when the approaching vehicle crosses a defined station. The comparison gives both worlds identical release ticks and the same bounded cart trajectories. Each vehicle observes from its own pose, subject to range, occlusion and sampling. The predictor estimates future cart motion from those observations. A contact means overlap between the rover footprint and a cart’s 0.42 m circular bumper. An attempted overlap contributes to the minimum before the contact response. This model reports geometry and motion, without impact forces.

```sh
node operator_ui/check_decision_forks.cjs --check
```

The check reconstructs both cart trajectories on every shared tick, matches contact order and checks that resuming a comparison preserves the original drive. The Gazebo crossing has separate solver and native control records. [Gazebo crossing evidence](../crossing/README.md)
