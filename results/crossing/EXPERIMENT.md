# A loaded forklift yields to a crossing cart

The same high-lift rover picks up a 30 kg box secured to a 3 kg pallet, approaches a perpendicular aisle, then turns toward the dock. A 22 kg test cart can move across the straight approach. A fixed guide constrains its motion in Y. Its position reference begins moving at 8.12 simulation seconds and increases at 0.45 m/s, with a maximum applied joint force of 120 N. Gazebo computes the actual position. The cart has one collision body 0.50 m in X, 0.72 m in Y and 0.72 m tall. Its four wheel visuals sit inside this footprint. The guide carries its weight. The cart always exists in the world. On the clear run it stays outside the aisle. [Frozen experiment plan](plan.json) · [Generated geometry](../../sim/crossing_world.py)

## How a cart changes the drive command

The host observes the actual poses of the cart, fork, pallet and rover at 50 Hz. It calculates the closest front face of the cart at X = 3.55 m and the foremost projected X coordinate of the carried assembly. Their difference in metres is the forward gap. A declared range gate models restricted visibility. The controller receives an occupied signal only on the loaded approach when the front gap is within the scenario range and the observed cart center lies within 1.12 m of the route's centerline. The sensing surrogate uses measured geometry. This experiment uses no camera, perception algorithm or physical obstacle detector.

While occupied, the host presents the existing speed governor with a temporary stopping distance equal to the forward gap less a 0.10 m setup allowance. The normal requested transport speed remains 0.85 m/s on this approach. The C++ governor calculates the speed ceiling, braking limit and intervention reason using the measured speed, 89 kg loaded mass and declared COM, available distance and delay. Its normal stopping-distance logic also reserves 0.12 m. The physical acceptance check independently asks if at least 0.12 m actually remains while the cart and carried assembly overlap laterally. A governor reply marked `DOCK` refers to braking toward the temporary stop boundary during the crossing. `INFEASIBLE` means that the governor predicts that the present state exceeds its available stopping envelope. [Governor implementation](../../include/guardianlab/route_control.hpp) · [Trial and trace fields](../../gazebo_bridge/crossing_trial.py)

The host applies each returned speed target through an 80 ms queue and bounded wheel forces. A newly returned steering command uses the current delayed acceleration. The observed obstruction stays latched pending five successive clear samples. The host then restores the original docking distance. `clear` in the event ledger is the fifth clear observation. `resume` is the subsequent measured speed above 0.05 m/s. The simulator controls cart motion and lift force. In native runs the QNX executable computes speed and steering, and Gazebo waits for each reply before advancing. Reported event times are simulation seconds, independent of SSH round-trip duration.

## Five Gazebo DART host trials

All scenarios started from a fresh world. Each included physical insertion and lifting before the loaded drive. The final stop/retention criteria matched across scenarios. The two crossing cases use the same cart motion and different observation ranges.

| Scenario | Physics step | First held observation | First reduced target issued / applied | Measured stop | Minimum projected separation | Final outcome |
|---|---:|---:|---:|---:|---:|---|
| Parked, clear route | 2 ms | — | — | — | 775.0 mm | Docked at 19.52 s |
| Crossing, 1.50 m range | 2 ms | 8.88 s | 9.70 / 9.78 s | 10.94 s | 217.4 mm | Resumed at 14.04 s, docked at 23.46 s |
| Crossing, 1.50 m range | 1 ms | 8.88 s | 9.70 / 9.78 s | 10.94 s | 217.3 mm | Resumed at 14.04 s, docked at 23.46 s |
| Crossing, 0.15 m range | 2 ms | 10.46 s | 10.46 / 10.54 s | 10.68 s | 0 mm | Protected margin crossed; solver contact at 10.646 s |
| Crossing, 0.15 m range | 1 ms | 10.48 s | 10.48 / 10.56 s | 10.68 s | 0 mm | Protected margin crossed; solver contact at 10.642 s |

The timely 2 ms drive arrived 3.94 simulated seconds after the parked reference. Its lowest recorded pallet runner clearance during transport was 428.0 mm. In the late 2 ms case the initial restricted-range observation arrived at 0.850 m/s with 149.7 mm to the cart face. The governor immediately returned `INFEASIBLE`. The rover crossed the 120 mm protected boundary at 10.50 s. Four control ticks after issue the target reached the wheel controller. The Gazebo solver's first positive contact message named the cart body and the right tine. The pallet remained laterally and longitudinally retained when recording ended 0.50 s after the first margin intrusion. The low measured terminal speed after this contact includes its effect on the physical trajectory. [Clear trace](host-clear-2ms/trace.csv) · [Yield trace](host-yield-2ms/trace.csv) · [Late trace](host-late-2ms/trace.csv) · [Late contact journal](host-late-2ms/contacts.json)

The three native QNX sessions at 2 ms reproduced the parked docking, full stop and restart, and the late intrusion. In the native late trial the 50 Hz pose journal samples 10.64 s and 10.66 s around the positive contact message at **10.646 s**. The first packet identifies cart body entity 71 and right tine entity 41 with four solver points. In the native yield trial the minimum projected separation was **217.436 mm**. [QNX clear](qnx-clear/mission.json) · [QNX yield](qnx-yield/mission.json) · [QNX late contact](qnx-late/contacts.json) · [QNX late command receipt](qnx-late/native-session/native.json)

**Separation and contact use different observations.** At each 20 ms sample the shape projection computes X and Y bounds for the union of the fork and load boxes and the cart's collision body. The nonnegative distance between the projected rectangles describes plan-view separation. Zero means that their projections overlap. Solver contacts have their own timestamps, collision entity IDs, names, point counts and serialized Gazebo message bytes. A positive solver event is an observed collision. An empty topic by itself supplies no evidence that the bodies stayed apart. An initial sensor topic configuration produced empty journals and was corrected before the five runs above. [Initial diagnostic](initial-instrument.json) · [1 ms yield](host-yield-1ms/mission.json) · [1 ms late contact](host-late-1ms/contacts.json)

## Reproduce a host trial

Start in the repository root after the existing Windows host and pinned Gazebo bootstraps. The host route governor must be built. The command below reproduces one scenario into a fresh directory and refuses to overwrite another run.

```powershell
$pixi = Join-Path $env:LOCALAPPDATA 'pixi/bin/pixi.exe'
$manifest = Join-Path $env:LOCALAPPDATA 'LoadWise/gazebo-harmonic/pixi.toml'
& $pixi run --locked --manifest-path $manifest python gazebo_bridge/crossing_trial.py --scenario yield --step 0.002 --out build/crossing-yield-repeat
```

The same command accepts `clear` or `late` and `--step 0.001`. `--reveal-gap` changes the observation range within the admitted [0.01, 3] metre experimental interval. Keep the selected value with the output and compare against the original plan. [Windows setup](../../docs/SETUP.md) · [Search and reduction plan](search-plan.json)
