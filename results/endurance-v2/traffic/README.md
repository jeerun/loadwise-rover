# Two line-side deliveries in one aisle

Two physically simulated carriers start 10.4 m apart with opposed headings. Each carries the same secured 30 kg parts case. Both must reach the opposite station. A recessed 1.15 m lateral passing lane lets the second vehicle keep moving while the first remains on the main line.

| Measured outcome | Rolling pass | Hold and release | Swapped priority | Blocked bay |
|---|---:|---:|---:|---:|
| Both deliveries complete | Yes | Yes | Yes | No |
| Last arrival, simulation seconds | 11.68 | 13.44 | 11.68 | — |
| Smallest vehicle-envelope gap, m | 0.4520 | 0.4525 | 0.4520 | 6.3807 |
| Lowest speed in encounter, A / B, m/s | 1.050 / 1.007 | 1.050 / 0.0004 | 1.007 / 1.050 | No encounter |

Rolling through the open bay saved **1.76 s (13.10%)** relative to the stopped reservation in this layout. The same two vehicles, initial states, materials, wheel actuators, passing-bay geometry and 1.05 m/s caps applied to both runs. The yielding vehicle spent 1.00 s below 0.06 m/s during the reference encounter. Switching priority changed which carrier entered the bay. A real static obstruction in the blocked world closed the bay and both vehicles stopped before entry. A 0.5 ms repeat of the rolling pass preserved the final arrival time at the recorder's 20 ms resolution and changed minimum separation by 0.0043 mm. [Machine-readable comparison](comparison.json) · [Frozen predicates](plan.json)

## Control and measurement

Gazebo Harmonic Sim 8 / DART ran on Windows. Each car has four finite-effort steering joints and four driven wheels. The host observes both positions and forward speeds and supplies the lane occupancy and an oriented clearance forecast for the symmetric approach. A native QNX 8.0.0 x86-64 process evaluates arrival-window overlap, locks the lane assignment, checks the gap, and decides each vehicle's permissible speed and hold location. The host follows the assigned path with finite steering and wheel torque. The [native source](../../../runtime/factory_traffic.cpp) and [Gazebo adapter](../../../gazebo_bridge/endurance_traffic.py) define these responsibilities.

The comparison uses synchronous 50 Hz traffic requests. A separate [controller-loss trial](../native/raised_offset-adaptive-loss/native.json) exercises asynchronous host expiry. Traffic occupancy here comes from known static fixtures. The test covers two symmetric approaches to one mapped passing bay and does not demonstrate sensor-based obstacle recognition or optimal fleet routing.

Open the offline fleet overview and select **Occupied bay**. The arbiter initially directs both carriers to stop at the entry line and limits their approach speed. Select **First zero speed cap**. At 1.72 s, native command 87 limited both carriers to 0 m/s. Gazebo still measured 0.452 m/s before braking brought them to rest. The two speed plots, map markers and carrier readouts follow the same command when seeking or changing trials. [Fleet overview](../../../submission/index.html#traffic) · [Browser capture](../../endurance-review/fleet/fleet-hall-desktop.jpg)

The clearance recorder projects a conservative body and swept-tire rectangle from each measured base pose. A second implementation derives the poses from the nine-link archive and evaluates the origin-to-convex-Minkowski-difference distance against both the other carrier and every wall. All 2,779 samples in the five runs passed. This is a planar envelope measurement at the recorded cadence. The physical shapes are present in each run's SDF.

## Reproduce

Portable verification uses Python's standard library from the repository root.

```sh
python -m gazebo_bridge.check_endurance_traffic
python -m runtime.check_factory_traffic --negative --check
```

For a physical run, prepare the project's locked Gazebo environment and verified QNX deployment, including the native traffic executable. On a teammate's guest, pass the newly attested paths with `--proof`, `--deployment` and `--traffic-build` in each invocation. Each run writes to an empty directory. The owner configuration is a private local path.

```powershell
$px = Join-Path $env:USERPROFILE 'AppData/Local/pixi/bin/pixi.exe'
$manifest = Join-Path $env:USERPROFILE 'AppData/Local/LoadWise/gazebo-harmonic/pixi.toml'
$cfg = Join-Path $env:LOCALAPPDATA 'LoadWise/qnx-vm/rover-8.0.6-v1/operator-local.json'
& $px run --locked --manifest-path $manifest python -m gazebo_bridge.endurance_traffic --mode rolling --owner-config $cfg --out build/passing/rolling-pass
& $px run --locked --manifest-path $manifest python -m gazebo_bridge.endurance_traffic --mode hold --owner-config $cfg --out build/passing/hold-release
& $px run --locked --manifest-path $manifest python -m gazebo_bridge.endurance_traffic --mode rolling --owner-config $cfg --blocked --out build/passing/blocked-bay
& $px run --locked --manifest-path $manifest python -m gazebo_bridge.endurance_traffic --mode rolling --owner-config $cfg --priority b --out build/passing/swapped-pass
& $px run --locked --manifest-path $manifest python -m gazebo_bridge.endurance_traffic --mode rolling --owner-config $cfg --dt .0005 --out build/passing/rolling-fine
Copy-Item results/endurance-v2/traffic/plan.json build/passing/plan.json
python -m gazebo_bridge.check_endurance_traffic --dir build/passing --write
```

The optional host-reference path uses `python -m runtime.factory_traffic --build-host` and omits `--owner-config`. Its receipt records `HOST REFERENCE`. The recorded trials above identify the target process, executable hash, ordered request/reply journal and time-stamped body and wheel poses. A separate check joined every QNX permit to both vehicle commands and rejected five corruption classes per case. [Native deployment](../traffic-build.json) · [Native permit audit](native-audit.json) · [First native session](rolling-pass/receipt.json) · [Actual Gazebo trace](rolling-pass/trace.csv)
