# Rotary two-arm pickup on a balancing Scout

[Open the offline pickup study](../../submission/Scout-Grip.html). The film follows one loose 2 g part from initial support through closure, lift, hold and return to the same fixture. The 3D inspector uses all 225 world-pose samples from that trial. Choose **Source shapes** to see the underlying Gazebo geometry.

[![Both arms holding the independent test part above its pickup fixture](editorial-4k.jpg)](editorial-4k.jpg)

[9-second pickup and return, 1920 × 1080](grip.mp4) · [Full 3840 × 2160 photograph](editorial-4k.jpg) · [Photography receipt](editorial.json)

## Mechanism

Each shoulder carries a 79.6 mm rigid link. Each elbow carries a 105.7 mm link. Two independent wrist motors keep the flat jaws approximately level as the arms rise. The jaws close laterally on a 27 × 30 × 20 mm loose box. It has no fixture, joint, magnet or supporting fork underneath it. The first two prototypes exposed a landing and a snagging problem. The final fixed support has a 94 × 11 × 5 mm longitudinal tongue, with room at each side for the grips. Both drive wheels remain free. The base body and 24 mm radius wheels come from the existing Scout model.

The SDF generator defines the physical links, joint axes and finite actuator limits. Estimated upper-arm, forearm, wrist and jaw masses per side are 4.5, 3.4, 1.2 and 0.8 grams. The box inertia of each arm is rotated and placed at its physical midpoint. The jaw uses the assembled inertia of its face and backing rib with the parallel-axis theorem. The rendered surface finish, markings and trim have no independent mass in the simulator. [Model source](../../sim/scout_pivot_grip.py) · [Instantiated SDF](native/motion/world.sdf) · [Optical geometry checks](OPTICAL.md)

## Physical results

The gate requires both face contacts in at least 95% of the 100 Hz samples in the 4.0–5.5 s hold, no contact with the pickup support throughout that window, at least 20 mm of clearance, no more than 12° of body pitch during the trial, and a recorded support contact after 8.6 s. Clearance uses the lowest corner of the rotated specimen and the top of the support. The fixed rendering cadence is 25 Hz.

| Wheel command producer | Physics step | Minimum hold clearance | Peak absolute body pitch | Left / right contact in hold | Returned to support |
| --- | ---: | ---: | ---: | ---: | --- |
| [Native QNX x86-64 guest](native/native.json) | 1.0 ms | 44.8185 mm | 1.1366° | 100% / 100% | Yes |
| [Host reference](host-1ms/receipt.json) | 1.0 ms | 44.8185 mm | 1.1366° | 100% / 100% | Yes |
| [Host reference](host-05ms/receipt.json) | 0.5 ms | 44.8285 mm | 1.0978° | 100% / 100% | Yes |

The native run is `pivot-28677752ed96fceb`. Its first simultaneous grip occurred at 1.149 s. The final support contact before lift was at 1.846 s. The part touched the fixture again at 7.258 s and the final jaw contact was at 8.068 s. The simulation stopped at 9.00 s. QNX supplied 900 wheel-torque decisions while the Gazebo host supplied finite commands to the shoulder, elbow, wrist and jaw servos. The host checked the instantiated SDF identity against the tested model before opening a session. The wheel protocol carries observations and configured gains. It does not transmit a model digest to the guest. The trial demonstrates one simulated pickup and return on level ground. No higher load capacity or transfer to another station was tested on this mechanism. [Native execution and timing](native/README.md) · [Solver contacts](native/motion/contact-times.json.gz) · [Motion and gate receipt](native/motion/receipt.json)

The two development archives each preserve their own SDF, full pose history and raw solver contacts. The short support let the Scout raise the part but missed the part on its return. Extending the support alone caught the old under-jaw ledges and limited the hold clearance to 4.37 mm. Removing the ledges permitted a friction-only grasp with physical release. The separately recorded [guided-hand transfer](../scout-grip-review/PHYSICS.md) covers handling through a doorway, including the published withdrawal limitation. [Short-support trial](development/short-tongue.zip) · [Long support with ledges](development/long-tongue-with-ledges.zip)

## Reproduction

From the repository root use the following portable checks with Python 3.12+ and Node 22+. The artwork generator and the inspector use the per-link recorded geometry. Rebuilding the offline page uses the checked-in JPEG, movie and native raw records.

```sh
python operator_ui/export_scout_grip.py --check
python operator_ui/export_scout_grip.py --guided --check
node operator_ui/check_pivot_optics.mjs
```

With the project's Gazebo Harmonic Python environment active, run a new physics trial into a fresh output directory. The QNX command requires the team's private per-user target connection, cross-built Scout ELF and the existing QNX guest. A new host and guest trial generate their own session IDs.

```sh
python -m gazebo_bridge.scout_pivot_pickup --step .001 --out build/pivot-host
python -m runtime.scout_pivot_qnx --host-gate build/pivot-host --step .001 --owner-config PATH_TO_LOCAL_TARGET_CONFIG --out build/pivot-native
```

The 4-wheel industrial carrier, the narrow-aisle inspection Scout and this two-arm Scout use separate models and recordings. The competition film and the vehicle capacity quoted on the dispatch page describe the carrier.
