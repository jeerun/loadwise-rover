# Stationary fork height cycle

One four-wheel forklift raises a 33 kg rigid pallet-and-carton assembly, holds it low, raises it higher, returns it to the first height and places it on the floor. Watch the independent pallet pose as the tines descend the final 22 mm. The 30 kg carton is rigidly mounted to its 3 kg pallet. The pallet and truck are separate unconstrained models in Gazebo Sim 8.10.0 with DART 6.19.5.

| Steady state | Carriage travel | Lowest pallet runner | Carton center above floor | Mean mast effort |
| --- | ---: | ---: | ---: | ---: |
| Low | 140 mm | 118 mm | 300 mm | 382.46 N |
| High | 450 mm | 428 mm | 610 mm | 382.46 N |
| Returned low | 140 mm | 118 mm | 300 mm | 382.46 N |
| Set down | 0 mm | 0 mm | 182 mm | 58.84 N |

Values are rounded from 20 observations in the last 0.4 seconds of each hold in the 2 ms run. Two complete independent releases at 2 ms and 1 ms each produced 700 samples at 50 Hz. The largest difference between their steady geometry measurements was 0.0013 mm. The 1 ms run reached a peak mast force of 489.17 N against the 750 N force limit. The 89 kg total and rigid configuration remained constant. [Independent results](audit.json) · [Criteria declared before simulation](../../gazebo_bridge/lift_cycle_criteria.json)

The experimental clock starts with the tines already aligned under the pallet. Traction request is zero throughout. The host mast servo starts raising at 0.50 s, requests the high position at 3 s, initiates descent at 7 s, and returns to floor at 11 s. Only reference height changes. Applied effort moves the carriage and contacts move the free pallet. Source samples and SDF geometry allow an independent reader to calculate carriage travel, carton center and runner clearance. The verifier also tests both tine overlaps in the pallet channels, contact gap, setdown separation, drift and joint force. This stationary trial is a **HOST REFERENCE**. The separate native loaded transport trials log QNX wheel-speed and steering decisions every 20 ms. [2 ms source](2ms/mission.json) · [1 ms source](1ms/mission.json) · [QNX forklift experiments](../../docs/FORKLIFT.md)

Portable verification from the repository root:

```powershell
python -m gazebo_bridge.check_lift_cycle --negative
```

To reproduce in a fresh output directory on the configured Windows simulation host:

```powershell
$pixi = Join-Path $env:LOCALAPPDATA 'pixi/bin/pixi.exe'
$manifest = Join-Path $env:LOCALAPPDATA 'LoadWise/gazebo-harmonic/pixi.toml'
& $pixi run --locked --manifest-path $manifest python gazebo_bridge/lift_cycle.py --out build/lift-cycle-repeat
python -m gazebo_bridge.check_lift_cycle --root build/lift-cycle-repeat --write --negative
```

The capture command ran with the output directory `results/lift-cycle`. We repeated both runs in `build/lift-cycle-repeat` and verified both new journals with the commands above. The installed Gazebo transport library printed a descriptor-set discovery warning during startup. The local server completed all four physical cycles.
