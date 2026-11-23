# Rolling uphill with the same paired suspension

A four-wheel vehicle carrying a secured 30 kg box climbed a fixed 7% road. As the front axle rose above the rear, the suspension retracted the front carrier and extended the rear one. On the downhill experiment those movements reversed. In both directions the controller obtained the requested displacement from the two observed axle heights. The mechanism, force limits, 80 ms simulated command delay, drive software, cruise speed and dock tolerance were shared. [Declared climb and criteria](plan.json) · [Four host runs](audit.json) · [Native uphill comparison](../leveling-climb-native/comparison.json) · [Native downhill comparison](../leveling-native/README.md)

| Physics step | Locked uphill RMS pitch | Active uphill RMS pitch | Active peak over whole trip | Mean front / rear stroke on grade | Active terminal residual |
|---|---:|---:|---:|---:|---:|
| 2 ms | 4.0042° | 0.04368° | 0.4941° | −23.54 / +23.54 mm | 21.18 mm before dock center |
| 1 ms | 4.0042° | 0.04373° | 0.4954° | −23.54 / +23.54 mm | 21.16 mm before dock center |

The signed locked pitch was −4.0042°, consistent with a nose-up deck in the vehicle's x-forward, y-left, z-up frame. RMS uses 41 common positions across the inclined face from x = 1.60 m to 2.40 m. The active axle travel values are measured physical displacements in the deck frame. The maximum active actuator effort was 267.34 N or less against its 500 N limit. Mean signed wheel torque on the common grade was approximately +0.680 N·m per wheel, and all four wheel joints spun forward. At both numerical steps all four wheel centers cleared the crest at 8.14 s. The active vehicle met the dock criteria at 13.30 s and the locked vehicle at 13.32 s.

The two native runs used the same QNX 8.0.0 x86_64 axle-reference executable as the downhill trials. In each run 665 replies were tied to the corresponding pair of measured axle heights, signed reference and four-sample actuator hold. Gazebo and the host drive controller supplied the tire contacts, suspension forces and torque commands. The native active metrics in the table reproduce the host active results to the precision shown. [2 ms guest receipt](../leveling-climb-native/native.json) · [1 ms guest receipt](../leveling-climb-native-1ms/native.json)

## What the road and measurements represent

The starting plateau is 0.04 m high. Two meters of inclined road join it to the 0.18 m upper plateau. The checker reconstructs the upper surface of the three collision boxes and verifies that adjacent endpoints coincide. It compares the complete rover model with the matched downhill world after accounting for initial elevation, and measures wheel-to-road separation using the physical collision surfaces. Contacts use a rigid spherical tire approximation. The monitored gap is geometric clearance; it does not measure wheel loading or slip. Both left and right wheels on a carrier share its stroke. The secured central load stayed attached by model construction.

The 15-sample docking rule uses a 65 mm longitudinal window and a maximum speed of 30 mm/s. Recorded terminal speed in the active runs was about 22.43 mm/s. A three-point position derivative independently found 22.40–22.42 mm/s. Timings in this report are simulated time. The model measures one speed, load arrangement and grade, using idealized world-space axle-height observations.

## Reproduce

From the repository root, the standard-library audits read the stored measurements without starting Gazebo or connecting to the guest.

```sh
python gazebo_bridge/check_leveling_climb.py --check
python gazebo_bridge/check_leveling_climb.py --native results/leveling-climb-native results/leveling-climb-native-1ms --check
```

The following is the Windows Gazebo command used for the four host trials, with a fresh output directory under `build` for another run. The original raw worlds, full 50 Hz traces, poses, plan and source hashes remain in the four case directories here.

```powershell
$pixi = Join-Path $env:LOCALAPPDATA 'pixi/bin/pixi.exe'
$manifest = Join-Path $env:LOCALAPPDATA 'LoadWise/gazebo-harmonic/pixi.toml'
foreach ($case in 'locked-2ms','active-2ms','locked-1ms','active-1ms') {
    $mode,$label = $case -split '-'
    $step = if ($label -eq '2ms') {'0.002'} else {'0.001'}
    & $pixi run --locked --manifest-path $manifest python -X faulthandler -u gazebo_bridge/leveling_climb.py --mode $mode --step $step --out "build/rolling-climb/$case"
    if ($LASTEXITCODE) { throw "Climb failed $case" }
}
.\.venv\Scripts\python.exe gazebo_bridge/check_leveling_climb.py --runs build/rolling-climb
```
