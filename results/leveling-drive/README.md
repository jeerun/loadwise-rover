# Rolling downhill with paired telescoping axles

A free vehicle rolled down a stationary 7% grade in Gazebo. Four independently spinning tires transmitted bounded wheel torques. A rigid 30 kg box rode on an 18 kg deck. The four wheel centers were carried by two axle beams. The active vehicle extended the front axle and retracted the rear one as the front wheels dropped below the rear wheels. The comparison vehicle had physically fixed strut joints. [Declared input and criteria](plan.json) · [Reconstructed measurements](audit.json)

| Physics step | Locked RMS deck pitch | Active RMS deck pitch | Peak active pitch, whole route | Active front / rear mean travel | Wheels beyond foot |
|---|---:|---:|---:|---:|---:|
| 2 ms | 4.0042° | 0.0460° | 0.449° | +23.52 / −23.51 mm | 8.24 s |
| 1 ms | 4.0042° | 0.0442° | 0.459° | +23.54 / −23.54 mm | 8.24 s |

Each RMS uses 41 deck positions, every 20 mm between world x = 1.60 m and 2.40 m. Recorded angles and strokes are interpolated at the first forward crossing of each station. The constant-slope face starts at x = 1.00 m and ends at x = 3.00 m, with a 140 mm drop. Whole-route peaks include the effects of transition onto and off the face. The smallest observed wheel spin during the common grade exceeded 6.07 rad/s. Measured positive tire-to-road separation stayed below 0.005 mm across all four routes. The checker reconstructs terrain solid geometry, signed wheel clearance, deck orientation, measured axial stroke, travel, wheel effort limits and docking.

**The original vehicle missed its dock in all four trials.** At the end of 19.00 s it was almost stationary, 130.27–130.54 mm past the 4.75 m dock center. The tolerance was ±65 mm. Both suspension designs descended; leveling did not fix the terminal speed request. A preregistered second experiment changed the terminal speed request for both designs while retaining the dock tolerance. [Follow-up and retained failures](../leveling-drive-approach/README.md)

## Physical and control scope

The world has three static road collision solids and one free vehicle with wheel spin and optional prismatic struts. Horizontal translation, pitch, roll and yaw are free. The simulation applies wheel and strut efforts. Each time step the solver integrates positions and velocities. The host uses direct simulated axle-height observations and references bounded to ±35 mm with 30 mm/s slew and 80 ms command delay. The actuator force is limited to 500 N; the largest recorded active command was 259.7 N. The host steering uses bounded differential wheel torque to correct yaw. The 0.50 m/s cruise request is common to both mechanisms. The 50.48 kg mobile assembly includes the paired carrier beams and rotating wheels. Both trials use a secured, centered payload; the original mobile forklift with a free pallet uses a different chassis.

This experiment measures one simulated inclination, one load and low-speed straight driving. Sphere-tire contacts approximate wheel traction. There is no roll articulation, independent corner suspension, road sensor, physical load test or hydraulic hardware in the fixture. Results here came from host control. Each run stores the world, link poses, wheel rates, torque journal, actuator forces and source fingerprints. [Active 2 ms mission](active-2ms/mission.json) · [Locked 2 ms mission](locked-2ms/mission.json)

## Reproduce the mobile runs

On the verified Windows environment run the following from the repository root. Each destination must be new. `original` evaluates the original approach and `distance` evaluates its single follow-up. The current entry point supports an optional external axle-reference producer; this command uses the archived experiment's host controller path.

```powershell
$pixi = Join-Path $env:LOCALAPPDATA 'pixi/bin/pixi.exe'
$manifest = Join-Path $env:LOCALAPPDATA 'LoadWise/gazebo-harmonic/pixi.toml'
foreach ($approach in 'original','distance') {
    foreach ($case in 'locked-2ms','active-2ms','locked-1ms','active-1ms') {
        $mode,$label = $case -split '-'
        $step = if ($label -eq '2ms') {'0.002'} else {'0.001'}
        & $pixi run --locked --manifest-path $manifest python -X faulthandler -u gazebo_bridge/leveling_drive.py --approach $approach --mode $mode --step $step --out "build/rolling-reproduction/$approach/$case"
        if ($LASTEXITCODE) { throw "Failed $approach $case" }
    }
    .\.venv\Scripts\python.exe gazebo_bridge/check_leveling_drive.py --approach $approach --runs "build/rolling-reproduction/$approach"
    if ($LASTEXITCODE) { throw "Audit failed for $approach" }
}
```

The two archived audits also run with standard Python and no Gazebo installation.

```powershell
.\.venv\Scripts\python.exe gazebo_bridge/check_leveling_drive.py --approach original --check
.\.venv\Scripts\python.exe gazebo_bridge/check_leveling_drive.py --approach distance --check
```

The first recorded driver is retained byte for byte in [leveling_drive_v1.py](../../gazebo_bridge/leveling_drive_v1.py). Its SHA-256 was captured before the follow-up change. The Windows Gazebo installation may emit a gz-msgs descriptor warning. The eight archived subprocesses returned zero and all reached their registered physical completion or timeout condition.
