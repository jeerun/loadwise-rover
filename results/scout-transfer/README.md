# Passive factory scout

The loaded mother stays on four articulated wheels while a floor-supported scout drives out from beneath its deck. Two torque-limited wheels propel the scout. A freely rotating third ball stabilizes it. This fixture measures the space and timing needed for inspection and return. The [two-wheel inverted pendulum](../balance-scout/) measures active balance separately.

| Opening and launch decision | 2 ms Gazebo step | 1 ms Gazebo step |
| --- | --- | --- |
| 320 mm, launch | Station dwell at 11.68–12.08 s, returned to dock at 23.22 s | Same station and dock times |
| 180 mm, launch refused | Fit check at 0.80 s; both motor commands stayed zero | Same |
| 180 mm, launch forced | Both drive tires touched the machinery at 4.970 s; stalled | Both tires touched at 4.969 s; stalled |

The 208 mm scout had 56 mm of measured lateral clearance on each side of the clear passage at its aligned pose. The mother's 600 mm outer wheel width exceeds either opening. Its 30 kg raised rigid cargo stays attached. At the dock the returning scout center was about 21 mm from its initial x coordinate. Docking requires position, orientation and speed inside the declared bounds for 0.30 s. The return motor commands and wheel motion reverse. The 320 mm trial met these criteria at both timesteps. [Acceptance plan](plan.json) · [Independent six-run audit](audit.json) · [Clear trajectory](clear-2ms/trace.csv) · [Named wheel-to-wall contacts](forced-2ms/contacts.json)

The release is motor enable under an already parked carrier. The scene uses a flat floor and a known opening. No mechanical latch, lifting mechanism or physical inspection sensor was exercised. The passive scout runs on the Gazebo host. Wall and deck collision sensors archive positive solver events. A separate geometric check reconstructs the scout shape, wheel positions, machine opening and overhead clearance from SDF and measured 3-D poses.

### Reproduce

The offline audit uses Python's standard library from the repository root.

```sh
python gazebo_bridge/check_scout_transfer.py --check
```

The following Windows commands generate a fresh clear run in the project's locked Gazebo environment. Use `refusal` or `forced` and a new output directory for the other controls. Both 0.001 and 0.002 s integration steps were exercised.

```powershell
$px = "$env:LOCALAPPDATA/pixi/bin/pixi.exe"
$mf = "$env:LOCALAPPDATA/LoadWise/gazebo-harmonic/pixi.toml"
& $px run --locked --manifest-path $mf python gazebo_bridge/scout_trial.py --case clear --step .002 --out build/scout-repeat-2ms
python gazebo_bridge/check_scout_transfer.py --run build/scout-repeat-2ms
```

Each folder contains unrounded world poses, the exact SDF, measured trajectory, torques, raw contact protobufs, entity map and source hashes. In this Windows environment an initial sandboxed Gazebo transport setup failed before the first physics tick. All six recorded trials completed with local Gazebo transport available.
