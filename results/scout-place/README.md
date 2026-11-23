# Pick up a specimen and set it on a second fixed table

The free two-wheel scout uses two independently driven vertical slides, extendable forearms and lipped pads. A loose 2 g specimen starts on a fixed table 120 mm above the floor. Both hands reach, close, lift, travel horizontally, lower, open and withdraw. The axle reference remains stationary during the lift. Starting at 6.80 simulated seconds, a separate route command asks the scout to move forward. The open controls receive the same schedule with wrist closure disabled. [Frozen plan](plan.json) · [Recomputed measurements](audit.json)

| Active grasp | 2 ms | 1 ms |
| --- | ---: | ---: |
| Minimum vertical rise through the lift proof window | 25.01 mm | 1.17 mm |
| Forward change in specimen x at final proof | 153.78 mm | 159.84 mm |
| Final receiver-only contact evidence | 100% | 100% |
| Missed registered criterion | Withdraw both pads by 6 mm and stay below 18 mm/s at every proof reading | Raise specimen by at least 14 mm throughout the proof window |

Both active trials left the specimen on the receiving table. Neither passed every registered criterion. The 2 ms trial contains a physical point-pair distance of at most 5.98 mm between a pad and the released specimen. The coarser run's sampled speed briefly reached 19.62 mm/s with less than 0.04 mm displacement over the final proof. The 1 ms case eventually lifted the specimen and moved it across. Its early lift lagged the scheduled proof window. Both open controls left it on the source.

## Which way did the wheels turn?

Positive x points from the source to the receiver. Positive rotation about the wheel joint's local +Y axis drives the upright scout forward on a nonslipping floor. An encoder reports wheel rotation relative to the pitching chassis. The axle's measured world displacement supplies the independent ground-motion reading. The torque sign describes the motor effort and can change while a wheel continues rolling.

| Actual lift, 4.60–5.60 s | Axle target speed | Axle displacement | Left encoder range | Left total forward / reverse rotation |
| --- | ---: | ---: | ---: | ---: |
| Closed, 2 ms | 0 m/s | +21.80 mm | −0.478 to +3.402 rad/s | 1.002 / 0.054 rad |
| Closed, 1 ms | 0 m/s | −2.87 mm | −2.185 to +2.851 rad/s | 0.557 / 0.736 rad |
| Open, 2 ms | 0 m/s | +1.03 mm | −0.081 to +0.133 rad/s | 0.054 / 0.013 rad |
| Open, 1 ms | 0 m/s | +1.02 mm | −0.081 to +0.131 rad/s | 0.054 / 0.013 rad |

The wheel feedback uses position, speed, chassis pitch and pitch rate. Changing the arm configuration or transferring weight to the pads changes that state. The wheel controller can send the axle forward and backward within a single lift. Each step produced a different net movement and a different specimen trajectory. The open and closed trials also differ in pad contact and interaction with the fixture. [100 Hz commands and encoders](both-2ms/trace.csv) · [World link poses](both-2ms/poses.json.gz)

The offline audit verifies original solver packets, independent body and specimen poses, finite command bounds, constant table positions, support changes and post-release motion. It derives signed wheel travel from consecutive wheel-to-body quaternions and compares it with integrated motor encoder speed. Gaps from conservative bounding boxes certify sufficient clearance. A vertex-to-solid witness certifies a missed limit when a pad comes too close. Read the separate [withdrawal revision](../scout-place-retreat/) and [station geometry revision](../scout-place-slotted/) for subsequent trials.

```sh
python gazebo_bridge/check_scout_place.py
```

The final [pocket-finger follow-up](../scout-place-pocket/README.md) exercised the same gates with gradual wrist closure and new end stops. Its failures and matched open controls are retained.

### Repeat a Gazebo run

The locked Windows Gazebo environment was used for the following four entry points. Each requires a new output directory. Use `--case open` for the control, and `--step .001` for the smaller integration step. The standard-library audit accepts any of these fresh folders with `--study` and `--run`.

```powershell
$px = "$env:LOCALAPPDATA/pixi/bin/pixi.exe"
$mf = "$env:LOCALAPPDATA/LoadWise/gazebo-harmonic/pixi.toml"
& $px run --locked --manifest-path $mf python gazebo_bridge/scout_place_trial.py --case both --step .002 --out build/place-original-2ms
& $px run --locked --manifest-path $mf python gazebo_bridge/scout_retreat_trial.py --case both --step .002 --out build/place-retreat-2ms
& $px run --locked --manifest-path $mf python gazebo_bridge/scout_slotted_trial.py --case both --step .002 --out build/place-slotted-2ms
& $px run --locked --manifest-path $mf python gazebo_bridge/scout_pocket_trial.py --case both --step .002 --out build/place-pocket-2ms
python gazebo_bridge/check_scout_place.py --study results/scout-place-pocket --run build/place-pocket-2ms
```

The original and retreat archives include the exact runner source used before the input geometry was made configurable. Each mission binds its own SDF, pose archive, control trace and raw contact journal by checksum.
