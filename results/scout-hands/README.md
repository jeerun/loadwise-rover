# Two hands on a balancing scout

The scout stays upright on two driven wheels while two small telescoping arms reach toward a free 2 g sample. Each arm has its own forearm slide, wrist slide and physical contact pad. The controller commands four bounded linear forces and two wheel torques. The 100 Hz balance feedback uses the same gains and torque limit as the [shuttling scout](../balance-scout/). Its horizontal reference is held at zero for this manipulation study.

A force-controlled shelf supports the sample at the start. At 4.30 s the shelf begins lowering by 26 mm. During the proof window from 5.60 through 6.60 s, the verifier checks the sample's bottom face against the shelf and floor, its position between the wrists, the scout's pitch and shell clearance, and time-stamped contacts on both pads. It accepts simultaneous pad events up to 12 ms before each of 101 probe readings. The named contact records distinguish a sample on the shelf from one held above it. The sample has no joint, attachment or assigned trajectory.

| Physical fingers | Integration step | Minimum sample–shelf gap in proof | Simultaneous pad evidence | Outcome |
| --- | --- | ---: | ---: | --- |
| Flat pads, closed | 2 ms | −0.02 mm | 0 / 101 | Slipped onto the shelf |
| Flat pads, closed | 1 ms | +23.81 mm | 91 / 101 | Held; close to the 90% contact threshold |
| Flat pads, open | 2 ms and 1 ms | Within 0.001 mm of the shelf | 0 / 101 | Sample followed the shelf |
| [Lipped pads, closed](../scout-hands-lipped/README.md) | 2 ms and 1 ms | +24.49 and +24.82 mm | 101 / 101 at both steps | Held at both steps |

Small negative gaps are solver penetration in the support contact. The recorded wheel torques and wrist forces are commanded actuator efforts. Neither the experiment nor these values establish hardware grasp capacity. A specimen-handling station and the loaded mother's separate transport trials exercise different tasks. [Registered mechanics and criteria](plan.json) · [Four original outcomes](audit.json) · [Free body and grasp geometry](../../sim/scout_hands.py)

### Reproduce

From the repository root, the two commands below run offline with standard-library Python.

```sh
python gazebo_bridge/check_scout_hands.py --check
python gazebo_bridge/check_scout_hands.py --tips lipped --check
```

With the locked Windows Gazebo installation, use a new output path to repeat a physical trial. The tested combinations use `both` or `open`, and 0.001 or 0.002 s.

```powershell
$px = "$env:LOCALAPPDATA/pixi/bin/pixi.exe"
$mf = "$env:LOCALAPPDATA/LoadWise/gazebo-harmonic/pixi.toml"
& $px run --locked --manifest-path $mf python gazebo_bridge/hands_trial.py --case both --step .001 --out build/repeat-flat-hands-1ms
python gazebo_bridge/check_scout_hands.py --run build/repeat-flat-hands-1ms
```

Each run retains the SDF, all nine link poses, motor and wrist commands, raw Gazebo contact packets, decoded names and source hashes. The [original runner bytes](sources/hands_trial-v1.py) preserve the version used before the lipped geometry option was added.
