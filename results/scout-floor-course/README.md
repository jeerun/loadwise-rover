# Two-wheel scout crossing a factory cable and ramp

The original torque-limited scout travelled from beneath the loaded carrier to the inspection station 2.50 m away, then returned under the carrier. Both tires made observed contact with the 3 mm cable jacket and both faces of the 9 mm ramp in each direction. The registered station, return, clearance and balance criteria passed at both physics steps. Gazebo Sim 8.10 / DART ran on the Windows host. [Predeclared experiment](plan.json) · [Rebuilt results](audit.json) · [Dispatch criteria](../balance-scout/dispatch-plan.json)

| Outbound observation at 2 ms | Clear floor | Instrumented floor |
|---|---:|---:|
| Peak axle world height through cable station | 24.00 mm | 26.81 mm |
| Peak absolute body pitch through cable station | 0.67° | 6.02° |
| Peak axle world height through ramp | 24.00 mm | 33.00 mm |
| Peak absolute body pitch through ramp | 1.49° | 4.71° |
| Largest station position error during dwell | 1.27 mm | 1.27 mm |

The cable is a fixed transverse cylinder of radius 3 mm, half buried in the floor. Two inclined plates meet at the ramp crest over a 360 mm footprint. Each plate has a 5% grade. All three surfaces span 440 mm across the lane. The scout's wheels have a 24 mm radius. The carrier, wall opening, controller, loads, contact parameters and route are inherited from the recorded dispatch fixture. This study models a rigid jacket and wheel contact. A flexible cable, movable obstacles and physical hardware remain outside these measurements.

At 2 ms the axle crossed the cable measurement window at 5.701–5.804 s outbound and 19.757–19.859 s returning. The corresponding ramp windows were 7.725–8.785 s and 16.721–17.802 s. The independent auditor recovers the crossing of entry and exit stations from the vehicle trajectory. It then checks positive tire–fixture contact records between those times, both wheel names, both ramp faces, chassis pitch from quaternions and the position of the carrier. The two monitors on the same collision pair can report the same solver contact. Record counts describe sensor messages rather than distinct impacts. The complete course reports zero positive scout body–terrain records and positive tire–floor records at both steps.

All five attempts are retained. The initial 2 ms obstacle run produced all 2,600 trace samples and its complete pose archive, then exited before exporting contact packets. Its traversal status is unknown. A fresh 2 ms run produced 13,998 packets and the 1 ms run produced 28,000. The largest full-run pitch difference between these two steps was 0.015°. The maximum pitch of the full run includes the imposed initial lean. Local terrain windows isolate the additional pitch response.

## Reproduction

From the repository root, the standard-library audit reconstructs the tables, physically checks the signed world shapes and continuous ramp edges, decodes the saved Gazebo contact messages, and verifies the registered tolerances.

~~~powershell
.venv/Scripts/python.exe gazebo_bridge/check_scout_floor.py
~~~

To run a fresh trial, choose a new output path on the [verified Windows Gazebo installation](../../docs/SETUP.md). The same invocation was run for flat and obstacle fixtures at both 0.001 and 0.002 s.

~~~powershell
$pixi = Join-Path $env:LOCALAPPDATA 'pixi/bin/pixi.exe'
$manifest = Join-Path $env:LOCALAPPDATA 'LoadWise/gazebo-harmonic/pixi.toml'
& $pixi run --locked --manifest-path $manifest python gazebo_bridge/scout_floor_trial.py --case obstacles --step .002 --out build/new-floor-obstacles-2ms
~~~

