# Takeover timing on one raised, offset rover

**At a 2 ms physics step, switching at 2.04 simulated seconds docked the rover. Switching at 2.08 seconds produced a rollover. At 2.06 seconds it stayed upright but crossed the virtual docking line.** The QNX guest computed the route and steering commands on each branch’s own observations. All three outcomes repeated in fresh processes. These timings apply to one fixed load, route, controller and integration step. [Native comparison](pair.json) · [All six guest sessions](../takeover-native/three-outcomes.json)

| First adaptive tick | Switch after departure | Native QNX + 2 ms Gazebo outcome | Same activation with 1 ms Gazebo, host C++ |
|---:|---:|---|---|
| 102 | 2.04 s | Docked at 5.78 s, 37.26 mm before the line at 0.02365 m/s | Docked at 5.80 s, 9.70 mm before the line |
| 103 | 2.06 s | Crossed the virtual line at 5.70 s by 0.458 mm, still moving at 0.10073 m/s | Rolled at 3.36 s, reaching 62.88° tilt |
| 104 | 2.08 s | Rolled at 3.34 s, reaching 63.02° tilt and 0.392 m wheel clearance | Rolled at 3.30 s, reaching 62.37° tilt |

The primary docking predicate uses a positive remaining distance up to 0.25 m, cross-track error up to 0.25 m and horizontal speed up to 0.03 m/s. The rollover predicate uses observed absolute base roll or pitch of at least 60°. Contact loss, analytic margin and the controller’s infeasibility flags are separate observations. Crossing the virtual line is a mission failure. The experiment contains no physical wall. [Frozen primary plan](plan.json) · [Secondary sensitivity plan](sensitivity_1ms/plan.json) · [Measured sensitivity](sensitivity_1ms/sensitivity.json)

## Shared history and the first different command

The three runs start from the same Gazebo SDF. The physical clock starts at departure after 0.5 s of settling. The 48 kg rover carries a 30 kg rigid load raised to 0.96 m and offset 0.13 m to the right. The QNX CLI receives one route request and one steering request each 20 ms. The host waits for both responses before advancing through the corresponding wheel-actuation interval. This controlled experiment pauses simulation time during the exchange. The separate periodic UDP campaign measures the guest-governed online path and real command expiry. [Simulator geometry and force model](../../docs/MECHANICS.md) · [Periodic UDP evidence](../qnx_curved/report.md)

For the endpoint pair, the first 102 complete control intervals had identical requests, replies and applied setpoints. At every 2 ms sample from departure through the pre-actuation sample at 2.04 s, all nine link transforms agreed exactly across 1,021 samples and 9,189 matched transforms. The measured maximum differences in position and orientation were both zero. Quaternion comparison treats opposite signs as the same rotation. The same comparison passed across all four combinations of the endpoint repeats. The captured frames are real world transforms of the base, four steering knuckles and four wheel bodies. [Pair and repeated comparisons](pair.json) · [Early branch trace and poses](../takeover-native/earlier_1/) · [Late branch trace and poses](../takeover-native/later_1/)

At 2.04 s the common speed was 3.118 m/s. Nominal requested 0.2673/m curvature and continued at a 3.15 m/s speed target. The adaptive branch issued 0.1391/m and a zero future speed target with an infeasibility indication. The steering change took effect at that control tick. The first measured transform difference appeared at 2.042 s and the signed force first differed at 2.06 s. The previous speed command remained in the 80 ms queue until 2.12 s. The body slowed under finite wheel effort. [Early command journal](../takeover-native/earlier_1/commands.json.gz) · [Late command journal](../takeover-native/later_1/commands.json.gz)

## Search and model sensitivity

The predeclared host search tested 15 coarse schedules from tick 0 through 140 and 18 additional ticks in the bracket. The 33 scheduled runs included 17 dockings, six line crossings and ten rollovers. At tick 140 the vehicle had already rolled before activation; the recorded result preserves that fact. The campaign also ran a never-switch control and four full-pose endpoint repeats. Every host run has its own world, complete C++ response journal, force/curvature trace and terminal record. The native always-adaptive control docked at 6.06 s and the native never-switch control rolled at 2.66 s. [Every attempted schedule](search.json) · [Host endpoint comparison](host_pair.json) · [Native controls](../takeover-native/README.md)

In the fully sampled interval, ticks 90–91 docked, 92–94 crossed the line, 95–99 docked, 100–101 crossed, 102 docked, 103 crossed and 104–110 rolled. The selected successful and rolled runs are separated by two controller periods. Earlier takeovers can also miss the dock, so the selected times cannot define a monotonic “last safe” time.

At the original 2 ms setting, both repeated intermediate runs ended less than half a millimetre beyond the line. The secondary experiment retained the control period, queued delay, host executable, force law, initial conditions and SDF except for its physics step. The endpoint classifications persisted at 1 ms, while the middle run rolled. This is a material sensitivity in the simulated trajectory; the three-outcome sequence should always be attributed to the original integration setting. [Both resolutions and physical margins](sensitivity_1ms/sensitivity.json)

## Reproduce

From the repository root, the following offline check needs only Python. It recomputes the full search selection, checks each C++ response against its trace, rebuilds both shared-history comparisons from compressed poses, verifies the target response journals against the deployment proof, and checks the two world descriptions used in each sensitivity comparison.

```powershell
.\.venv\Scripts\python.exe gazebo_bridge/takeover_check.py
```

To rerun the host experiment, complete the [host and physics setup](../../docs/SETUP.md), then build the C++ CLI with the [recorded flags and toolchain](host-build.json). A fresh output directory preserves the archived trials.

```powershell
$clang = Get-Item "$env:LOCALAPPDATA\LoadWise\toolchains\llvm-mingw-20261117-ucrt-x86_64\bin\clang++.exe"
$build = New-Item -ItemType Directory -Force build/takeover-control
& $clang.FullName -std=c++17 -O2 -static -Wall -Wextra -Iinclude src/route_governor.cpp -o "$($build.FullName)\route_governor.exe"
$px = "$env:LOCALAPPDATA\pixi\bin\pixi.exe"
$mf = "$env:LOCALAPPDATA\LoadWise\gazebo-harmonic\pixi.toml"
$run = Join-Path 'build' ('takeover-' + [guid]::NewGuid().ToString('N'))
& $px run --locked --manifest-path $mf python gazebo_bridge/takeover_search.py --out $run --binary build/takeover-control/route_governor.exe
& $px run --locked --manifest-path $mf python gazebo_bridge/takeover_sensitivity.py --out "$run/sensitivity_1ms" --primary $run --binary build/takeover-control/route_governor.exe
```

Only the target owner runs the native portion using the pinned guest and its verified deployed executable. The native receipt records the actual guest architecture, executable digest, source build revision, every request/reply, process exit and hashes of the physical artifacts for that session. [Native reproduction commands](../takeover-native/README.md) · [Offline verification receipt](verification.json)
