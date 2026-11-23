# Axle-reference experiment

The rolling mechanism uses a separate, synchronous research interface. The QNX process can own the two axle displacement references. Gazebo owns observation, the four-sample actuator delay, force application, wheel torques, and the docking test. The original periodic network motion governor continues to serve the flat-route and crossing experiments.

One SSH stdio session represents one run. Use the checked host key and existing user-owned target configuration. A new process starts from a zero displacement and expects sample 1. The host advances Gazebo only after the matching reply. Both sides use ASCII, one record per line, SI units, a decimal point, and a 20 ms simulated control sample. Sample numbers count simulation intervals, independently of either computer's clock.

| Direction | Record | Meaning |
|---|---|---|
| Request | `LWAXLE1 tick front_z rear_z` | Sequential positive integer tick and finite front/rear axle center elevations in metres, each within Ã‚Â±2 m of the fixture's world origin. |
| Reply | `LWEXT1 tick front rear` | Desired paired displacements in metres. Positive displacement extends an axle away from the deck. |
| Fault | `LWERR1` followed by exit | A malformed sample, trailing field, oversized line, nonfinite value, or sequence gap terminates the trial. A fresh process restarts at tick 1. |

Take half the observed rear-minus-front elevation, limit it to Ã‚Â±35 mm, then move at most 0.60 mm per sample towards it. The rear receives the opposite reference. A four-second host wall-clock reply timeout aborts the synchronous simulation. A stalled guest does not advance the simulated vehicle. This coupling measures motion under guest decisions, not a real-time deadline. The regular driving system's independent host brake on producer loss is documented in [the route network contract](ROUTE_NETWORK.md).

## Reproduce the native axle loop

On the verified Windows x64 host, open a command prompt, call the installed `qnxsdp-env.bat` and run `.venv\Scripts\python.exe runtime/build_axle.py --qnx-target gcc_ntox86_64`. The build records the selected compiler, flags, normalized source hash and executable digest. In PowerShell use the project's locked Gazebo Python and your existing private operator configuration:

```powershell
$pixi = Join-Path $env:LOCALAPPDATA 'pixi/bin/pixi.exe'
$manifest = Join-Path $env:LOCALAPPDATA 'LoadWise/gazebo-harmonic/pixi.toml'
& $pixi run --locked --manifest-path $manifest python runtime/leveling_qnx.py --owner-config $ownerConfig --step 0.002 --out build/axle-native-repeat
.\.venv\Scripts\python.exe runtime/check_axle.py build/axle-native-repeat
```

The runner checks the live guest against the existing target proof and host key. It uploads the ELF to a unique guest directory, downloads a copy to verify its digest, tests valid and malformed inputs on the target, and journals every QNX reply during the drive. The checker joins guest responses to observed world axle elevations and delayed actuator targets. The rolling rig uses ideal observed axle heights, paired left/right travel and a rigidly secured 30 kg load. Physical sensing, suspension hardware and on-road validation remain open.

Use `--grade uphill` with the same source, guest executable, interface and four-tick delay to run the ascending road. The retained original adapter for the descent can be inspected in [the captured source archive](../results/leveling-native/recorded-adapter.py.gz). [Ascent plan](../results/leveling-climb/plan.json)
