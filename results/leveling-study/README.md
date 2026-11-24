# Two-axle downhill suspension bench

[Inspect the active rig in 3D](../../submission/Simulation-Library.html?view=inspection#leveling-study/active-2ms) · [Full-resolution active test stand](../vehicle-atlas/17.jpg) · [Locked stand](../vehicle-atlas/18.jpg)

The two road tables support the four tires. Four visible telescopic guides connect the two physical axle bodies to the sprung deck. The chrome rods follow each measured axle, and the sleeves follow the deck. Replaying all 1,092 displayed instants across the bench and traveling grade cases leaves at least 52.62 mm of engagement between each rod and sleeve. The surrounding pit, cabinet and covers are visual assembly details. The force limit and travel measured by Gazebo are described below. [Check the display geometry](../../operator_ui/check_leveling_rig.cjs) · [Per-run measurements](visual-engagement.json)

The bench asks how much a finite-stroke leveling mechanism can reduce deck tilt when the front wheels descend before the rear wheels. Two physical plates move under four collision tires. A vertical guide and a free pitch bearing support an 18 kg deck carrying a secured central 30 kg load. The plates follow the wheel heights of a constant 7% descent over 2 m at an equivalent speed of 0.50 m/s. The vehicle stays at a fixed world x coordinate throughout. Each axle links its two wheel centers together. [Declared parameters and acceptance criteria](plan.json)

| Physics step | Locked common-grade RMS | Active common-grade RMS | Active peak over full input | Front / rear mean travel on grade |
|---|---:|---:|---:|---:|
| 2 ms | 4.031° | 0.0073° | 0.450° | +23.8 / −23.8 mm |
| 1 ms | 4.033° | 0.0045° | 0.373° | +23.8 / −23.8 mm |

Positive travel extends the axle away from the deck. The RMS window runs from 3.2 through 5.2 simulation seconds, while both axles are on the common grade. The peak includes entry and exit. The maximum measured absolute axle travel was 24.12 mm or less in all runs, inside the ±35 mm mechanical stops. The largest observed actuator command was below 257 N against a 500 N limit. The largest road height tracking error was below 0.45 mm. The independent check reconstructs deck angle from quaternions and stroke from relative link poses, and compares those with the recorded joint positions. [Audit for all four runs](audit.json)

During each active trial, axle height difference is measured in Gazebo world coordinates at 50 Hz. The resulting opposed extension requests pass through a 30 mm/s rate limit and an 80 ms delay. Each prismatic joint receives a clipped, gravity-preloaded PD force. Locked runs physically replace those joints with fixed connections. The bench uses two finite-effort vertical road tables and sliding contact under the tires. Force fields in each CSV are requested efforts for the integration step following that sample. Positive spatial tire gap indicates geometric separation. Contact forces and lift safety on hardware were not evaluated.

This is an exploratory host simulation of a constrained mechanism. The grade input is imposed through plate elevations. It uses ideal simulator axle observations, rigidly secured cargo, a common left/right axle, and constrained horizontal and roll motion. The traveling forklift, QNX motion-governor records and mobile terrain runs are separate experiments.

## Reproduce on the verified Windows Gazebo installation

These commands run from the project root. The destination under `build` must be new. The root checksum and each run's world, samples and Python source fingerprints are recorded in its mission manifest. The locked Pixi environment may report a gz-msgs descriptor warning and a duplicate SDF element name across the physics and model tags. All four processes returned zero and produced complete independent link and joint records.

```powershell
$pixi = Join-Path $env:LOCALAPPDATA 'pixi/bin/pixi.exe'
$manifest = Join-Path $env:LOCALAPPDATA 'LoadWise/gazebo-harmonic/pixi.toml'
foreach ($case in 'locked-2ms','active-2ms','locked-1ms','active-1ms') {
    $mode,$label = $case -split '-'
    $step = if ($label -eq '2ms') {'0.002'} else {'0.001'}
    & $pixi run --locked --manifest-path $manifest python -X faulthandler -u gazebo_bridge/leveling_trial.py --mode $mode --step $step --out "build/leveling-repeat/$case"
    if ($LASTEXITCODE) { throw "Failed trial $case" }
}
.\.venv\Scripts\python.exe gazebo_bridge/check_leveling.py --runs build/leveling-repeat --out build/leveling-repeat/audit.json
.\.venv\Scripts\python.exe gazebo_bridge/check_leveling.py --check
```
