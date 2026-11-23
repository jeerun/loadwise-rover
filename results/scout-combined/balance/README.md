# Does the axle move while the robot balances?

Yes. During pickup, the wheel axle moved forward, backward, and forward again relative to the factory floor while the planner requested zero travel. The strongest pickup reversal in the 1 ms trial occurred as the fingers closed. From 2.81 to 3.66 s the axle advanced 16.45 mm, then reversed 4.06 mm from 3.72 to 3.90 s and advanced another 2.96 mm from 3.94 to 4.15 s. During the reverse leg the chassis pitched from within −1.04° to +0.24°, its wheels remained at floor height, and the wheel controller applied up to 1.07 mN·m per wheel. The 2 ms trial reproduced the sequence at +16.66, −3.92 and +2.37 mm. [Times, distances and efforts](audit.json)

| Stage | 1 ms physics | 2 ms physics |
|---|---|---|
| Initial balance at zero requested travel | +18.90 mm, then −16.15 mm | +19.07 mm, then −16.26 mm |
| Reach, grasp and lift, 2.30–6.80 s | +58.73 mm net, including seven sustained directional legs | +59.83 mm net, including four sustained directional legs |
| Carry down the aisle, 9.00–16.99 s | +364.74 mm net, monotonic forward travel | +364.73 mm net, monotonic forward travel |
| Immediately after injected fall, wheel torque zero | −25.63 mm from 17.13–17.31 s | −25.51 mm from 17.13–17.30 s |
| Wheel catch and settling, to 24.00 s | +66.11 mm net, including a +67.56 mm correction | +27.35 mm net, including −15.01 mm then +41.97 mm |
| Final stationary reference, 24.00–29.00 s | +0.028 mm drift, no sustained leg | +0.019 mm drift, no sustained leg |

During the induced fall, contact and inertia carried the axle backward with the wheel drive suspended. During the wheel catch the controller switched to zero velocity at a fixed position reference. The nominal route reference continues to be logged after the disturbance even when it no longer controls the wheels. The reach/grasp/lift interval accumulated nearly 60 mm of forward drift against a zero travel request. The experiment demonstrated corrective balancing and also measured this position error. [Physical controller and disturbance](../README.md)

### How the distances were measured

At each 100 Hz sample, the midpoint of the two measured Gazebo wheel centers gives axle position. Its displacement on the ground is projected onto the horizontal forward direction perpendicular to the wheel axle. This heading stays defined while the body pitches through 90°. The audit compares the reconstructed ground coordinate with the recorded axle position and reconstructs chassis pitch independently from its quaternion.

A 100 ms centered derivative estimates velocity. The calculation excludes derivative windows crossing an enable/disable or wheel-reference change at the fall and catch. A sustained leg must exceed 5 mm/s in one direction for at least 0.10 s and travel at least 2 mm. This suppresses tiny solver movement and reports visually meaningful displacement relative to the 48 mm wheel diameter. Net displacement and maximum excursions include every frame, independent of the reporting deadband. The timestamps are simulation seconds. The two experiments are individual runs of the physical model.

```sh
python results/scout-combined/balance/check.py --check
```
