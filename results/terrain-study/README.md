# Loaded fork rover on a ramp and floor joint

An 89 kg loaded forklift collected a 30 kg box on a free 3 kg pallet, lifted the carriage to 450 mm, and drove straight toward a line at x = 5.60 m. Five fresh Gazebo/DART runs used the same finite wheel torques, ordinary flat-ground braking law, 0.55 m/s transport request, 20 ms control interval and four-tick wheel target delay. The host C++ executable supplied speed and steering. The separate native QNX crossing campaign uses a different route. [Declared settings](plan.json) · [Independent geometry and motion audit](audit.json)

| Physical surface | Physics step | Result | Largest chassis pitch magnitude | Largest modeled tire-to-surface gap |
|---|---:|---|---:|---:|
| [Flat floor](flat-2ms/mission.json) | 2 ms | Docked at 17.72 s | <0.001° | <0.001 mm |
| [7% ramp and plateau](ramp-2ms/mission.json) | 2 ms | Climbed, stopped outside lateral docking tolerance, timed out at 35.00 s | 4.003° | 1.182 mm |
| [Same ramp](ramp-1ms/mission.json) | 1 ms | Climbed and docked at 18.52 s | 4.004° | 0.004 mm |
| [12 mm raised joint](seam-2ms/mission.json) | 2 ms | Cleared joint and docked at 18.10 s | 1.514° | 28.244 mm |
| [Same joint](seam-1ms/mission.json) | 1 ms | Cleared joint and docked at 18.14 s | 1.553° | 28.694 mm |

The incline rises 140 mm over a 2.00 m horizontal distance. Its four-degree pitch matches the observed maximum chassis tilt. All four wheels passed the crest at 16.36 s and 16.26 s in the 2 ms and 1 ms runs, respectively. Both chassis origins reached the 140 mm plateau. The 2 ms run ended 135.24 mm left of the dock center, outside the declared ±120 mm lateral tolerance. The 1 ms run ended within 0.01 mm of center. Target speed reached zero in both terminal approaches. A fixed straight steering request leaves accumulated lateral drift uncorrected. This study did not isolate the source of the numerical/contact asymmetry.

The rectangular joint extends 120 mm along travel and spans the 2 m lane. Peak geometric wheel gap occurred at 12.04 s in both seam runs. The worst per-frame gap exceeded 2 mm on 17 of the 50 Hz carrying samples at 2 ms and 18 samples at 1 ms. All five drives retained the load. Across the five, the largest longitudinal pallet-position error in the chassis frame was 5.48 mm or less. The 30 kg box stays secured to the free pallet. [Seam trace at 2 ms](seam-2ms/trace.csv)

## Measurements and limits

Each wheel collision is a sphere with radius 80 mm. The reported signed gap is the shortest distance from its center to the static collision solids minus that radius. The independent checker reads the recorded SDF boxes, rotates every wheel center into each box frame, and uses the nearest solid. It also reconstructs ramp endpoints and plateau/joint heights, chassis orientation from quaternions, pallet position in chassis coordinates, crossing of the far edge by all wheels and sustained docking. Normal force, rubber deformation and load-cell readings are outside this fixture. A positive gap measures modeled geometric separation. The maximum reported pitch is a sampled simulated attitude. Every time is a Gazebo simulation time.

These runs are exploratory host evidence. The flat-route QNX governor receives a straight-ahead speed request and the remaining distance. It receives no grade estimate. The same pallet and lift checks apply at each physics step. Only one incline geometry and one transverse joint were tested. The ramp docking result depends on physics timestep. A terrain-qualified controller or physical-vehicle envelope requires additional experiments.

## Reproduce

The trials ran with the locked Windows Gazebo environment and the repository's host route executable. The Python-only audit also runs on archived files without Gazebo. Each simulator invocation requires a fresh destination. The original destinations below are already populated. Choose new paths under `build/` for your own runs.

```powershell
$pixi = Join-Path $env:LOCALAPPDATA 'pixi/bin/pixi.exe'
$manifest = Join-Path $env:LOCALAPPDATA 'LoadWise/gazebo-harmonic/pixi.toml'
foreach ($case in 'flat-2ms','ramp-2ms','seam-2ms','ramp-1ms','seam-1ms') {
    $surface,$stepLabel = $case -split '-'
    $step = if ($stepLabel -eq '2ms') {'0.002'} else {'0.001'}
    $env:GZ_PARTITION = 'lw-terrain-'+[guid]::NewGuid().ToString('N')
    & $pixi run --locked --manifest-path $manifest python -X faulthandler -u gazebo_bridge/terrain_trial.py --surface $surface --step $step --out "results/terrain-study/$case"
    if ($LASTEXITCODE) { throw "Terrain trial failed: $case" }
}
.\.venv\Scripts\python.exe gazebo_bridge/check_terrain.py --check
```
