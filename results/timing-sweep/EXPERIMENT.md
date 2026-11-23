# Shift the crossing cart's departure

The rail cart starts from the same position in every trial. At its appointed simulation time it begins tracking a 0.45 m/s lateral position ramp using the same bounded force controller. A negative offset starts the cart earlier. The two rover policies see limited-range observations of the moving cart. Its time schedule is private to the plant. At the known zero offset the underlying cart reference begins 8.12 simulation seconds after the world starts.

The [frozen seven-offset plan](plan.json) fixed the test range, retained 120 mm reserve, the four repeat cases and their selection rule before the first 2 ms run. Its SHA-256 is `8e94a6c9ab579ffba03dc8ff2e2c0b3e8345c5a0f913ce40e6729f4ce85713ee`. Each run picks up the same high-lift pallet before following the original route. Both policies use the same adaptive C++ governor. The mapped planner requests at most 0.40 m/s between route stations 0.95 and 4.00 m. The ordinary planner asks for 0.85 m/s during transport. The range gate is fixed at 0.45 m. The host simulates the 80 ms wheel-target delay using each run's own governed commands. [Crossing configuration](../crossing/plan.json) · [Nominal request and map](../blind-corner/plan.json)

## Mission scoring and physical motion

For this campaign the plant keeps advancing after its first forward-reserve infringement. The original experiment ended half a second later. Here the camera and independent solver journal continue until docking, a crossed dock line, an overturned or displaced load, or the 35 s mission timeout. A trial can consequently touch the cart, retain its load and still drive all the way to the dock. Reaching the dock after contact still fails the crossing. The per-run `outcome` names the physical terminal event and `checks` records delivery, retention, forward reserve and cart contact separately.

The forward reserve uses fork and pallet footprints during a laterally overlapping straight approach. The solver measurement covers **all** named cart contacts with the rover or pallet through the rest of the recorded physical mission. Cart contact packets come from an isolated Gazebo transport partition for each trial. A positive-control acquisition previously exercised this topic on the same pinned Gazebo installation. [Contact acquisition witness](../crossing/contact-witness/witness.json)

## Reproduce a stage

Use a Windows x64 workstation with the [host C++ build](../../docs/SETUP.md) and the [locked Gazebo installation](../../sim/gazebo-env). These trials used the team's Windows Clang build for host decisions and a licensed QNX 8.0.0 x86_64 guest for the selected native drives. The QNX owner supplies their private, host-specific connection configuration. Each program creates a new folder, exits the simulator between runs, and refuses to reuse an existing stage directory.

```powershell
$pixi = Join-Path $env:LOCALAPPDATA 'pixi/bin/pixi.exe'
$manifest = Join-Path $env:LOCALAPPDATA 'LoadWise/gazebo-harmonic/pixi.toml'
$owner = Join-Path $env:LOCALAPPDATA 'LoadWise/qnx-vm/rover-8.0.6-v1/operator-local.json'
$runs = 'results/timing-sweep/runs'
$selection = 'results/timing-sweep/selection.json'
& $pixi run --locked --manifest-path $manifest python gazebo_bridge/run_timing_sweep.py host-2ms --output $runs
```

Set `$runs` to an unused path such as `build/timing-repeat/runs` for a new comparison. The example output path above is the original collection location. The two repeat stages accept the selected adjacent offsets in increasing order. Run each from the repository root. Control uses the selected regimes' own states and fresh commands throughout.

```powershell
& $pixi run --locked --manifest-path $manifest python gazebo_bridge/run_timing_sweep.py host-1ms --output $runs --selection $selection
& $pixi run --locked --manifest-path $manifest python gazebo_bridge/run_timing_sweep.py qnx-2ms --output $runs --selection $selection --owner-config $owner
```

Each trip contains `world.sdf`, eight recorded link poses per frame, SI telemetry at 50 Hz, separate speed and curvature requests/replies, raw Gazebo contact packets with solver timestamps, and a mission receipt with file hashes. The native trials also contain an independent SSH request/reply journal and binary/guest verification. The `m`, `z` and `p` directory prefixes mean negative, zero and positive departure offsets in milliseconds. The recorded data comes from one workstation, one load geometry, one surface and one cart trajectory.

## Selection and process recovery

After the 14 primary trials, the independent scorer selected **−2.50 s and −1.00 s**. Both selected offsets have four additional drives: two host sensitivity trials and two native trials. The four successfully closed guest journals contain a total of **9,226** speed and steering replies. Run the selection command before the two verification stages when testing a new output path.

```powershell
.\.venv\Scripts\python.exe gazebo_bridge/check_timing_sweep.py --runs $runs --selection $selection --select
.\.venv\Scripts\python.exe gazebo_bridge/check_timing_sweep.py --check
```

During original collection, two Windows host processes at +5 s with the mapped policy returned a nonzero exit after writing physical records. The fresh, accepted repeat exited successfully, recorded 10,074 contact packets and timed out at 35 s with the pallet still retained. Its first cart/wheel contact at 14.904 s matched the interrupted attempt. The maximum X difference across the two chassis traces was below 4 × 10⁻¹⁴ m. A separate −1 s mapped native process closed before its SSH journal was flushed. Its output was excluded and a clean rerun supplied 2,542 matched native replies. The runner preserves and retries the two observed Windows abnormal termination codes in new, isolated worlds. A process completion alone does not establish a successful physical crossing. [Initial and accepted run IDs and per-file digests](process-recovery.json)
