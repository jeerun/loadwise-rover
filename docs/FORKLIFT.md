# Free-pallet pickup and carry

The three-vehicle packing-apron recording also shows this forklift working beside the four-wheel carrier and the balancing Scout. Select **Forklift detail** to inspect the mast and tines at the recorded hold, then **Previous mast** to compare the same camera and physical pose. The plan replays the independently simulated pallet. QNX approved forklift travel and steering while the host commanded the finite mast servo. [Mixed-floor cameras and replay](../submission/Mixed-Floor.html#fork) · [Physical trial and contact audit](../results/endurance-v2/mixed-floor/report.json)

Open [the recorded pickup](../submission/Forklift-Replay.html) in Chrome or Edge. Select **High**, jump to **Lift** and press **Play**. Turn the camera to **Side** to watch the tines lift the deck. Use **Route** at the turn. Playback reads seven measured world poses every 20 ms. A separate [21-second film](../submission/Forklift-Pickup.mp4) shows the loading sequence.

## What supported the box

The two 600 mm tines slide into pockets between three wooden runners. The 30 kg box is secured to its 3 kg pallet in one rigid free body. Floor, pallet, wheels and fork have collision geometry. Gravity and contact transmit the load from the pallet to the fork. A single prismatic carriage has 520 mm of available travel and a bounded ±750 N servo. The 18 kg base carries 28 kg of counterweight, a 4 kg mast and a 6 kg fork assembly. Loaded mass is 89 kg. The simulation uses flat ground and a declared Coulomb coefficient of 0.9. The mass, inertia and dimensions are team design inputs. [World generator](../sim/forklift_world.py)

The host inserts the tines, commands a stop, raises the carriage and requires 15 consecutive samples of stable position, measured clearance and low motion before the loaded drive. The QNX 8.0.0 x86-64 guest supplies the final speed and steering decisions. The host queues speed commands for 80 ms and applies bounded wheel torques. Gazebo advances after each synchronous exchange with the QNX executable. The servo, load-position observations and carry authorization run on the host. The original networked rack experiment separately exercises QNX timer pulses, native IPC and a host command lease. [Pickup controller](../gazebo_bridge/forklift_trial.py) · [Native adapter](../runtime/forklift_qnx.py) · [Networked mission](NETWORK_MISSION.md)

## Measured drives

Both trials used the same pickup station, mass, route and 2 ms physics step. The change was the selected carriage travel. Time starts at initial simulation release and includes the approach and stationary lift. A slower nominal transport ceiling of 0.85 m/s applies to both. These missions evaluate pickup and retained load during a turn. The three-rack policy comparison uses a different 48 kg vehicle configuration and its own trials.

| Gazebo measurement with QNX drive | Low | High |
|---|---:|---:|
| Commanded carriage travel | 140 mm | 450 mm |
| Start of lift | 4.34 s | 4.34 s |
| Start of loaded drive | 5.84 s | 7.90 s |
| Minimum runner-to-floor clearance during transport | 118.0 mm | 428.0 mm |
| Docking time from initial release | 17.36 s | 19.52 s |
| Matched native command replies | 1,736 | 1,952 |

Both completed the 90° turn and docked at approximately 0.028 m/s. The higher lift took 2.06 s longer before departure and 2.16 s longer overall. Base drift during the lifting segment was approximately 1.45 mm. The clearance calculation rotates the individual runner corners into the world frame. A separate host series repeated both outcomes with a 1 ms timestep. Disabling the actuator kept the load on the floor and prevented entry into the carry phase. [Low mission](../results/forklift/qnx-low/mission.json) · [High mission](../results/forklift/qnx-high/mission.json) · [Geometry and trace audit](../results/forklift_trials/audit.json)

**Did the tines actually carry the weight?** A separate stationary experiment ran the same mast twice. On one run both tines entered the pallet. On the other, the pallet sat 0.65 m to the side. The feedback controller used the carriage's own tare weight. The loaded-minus-missed effort was 323.62 N, equivalent to 33.00 kg under the declared gravity. The missed pallet stayed on the floor while the unloaded fork reached its height. The result repeated at 1 and 2 ms. This is simulated actuator effort from a controlled jig. Hardware contact forces, material strength, hydraulic power, deformations and variable friction require physical measurements. [Jig and measurements](../results/forklift_trials/load-jig/report.json)

## Reproduce and inspect

From a Windows checkout with the [locked Gazebo environment](SETUP.md), use fresh output folders for each trial. The native owner first verifies the existing guest with its own pinned identity and deployment receipt. The following commands show the workstation route, with per-user variables for the installation and owner file.

```powershell
$pixi = Join-Path $env:LOCALAPPDATA 'pixi/bin/pixi.exe'
$manifest = Join-Path $env:LOCALAPPDATA 'LoadWise/gazebo-harmonic/pixi.toml'
$owner = Join-Path $env:LOCALAPPDATA 'LoadWise/qnx-vm/rover-8.0.6-v1/operator-local.json'
& $pixi run --locked --manifest-path $manifest python gazebo_bridge/forklift_trial.py --height low --step 0.001 --out build/fork-low-repeat
& $pixi run --locked --manifest-path $manifest python runtime/forklift_qnx.py --owner-config $owner --height high --out build/fork-high-native-repeat
python gazebo_bridge/check_forklift.py --check
python operator_ui/export_forklift.py --out build/Forklift-Replay-repeat.html
```

The native trial receipt binds an independent SSH reply log to every speed and steering request and the recorded physical files. The original parent commit is in the mission record. Per-file LF-normalized digests identify the experimental sources added during that working session. Simulation timestamps measure virtual dynamics. SSH round-trip samples measure this host and guest link. [Low native receipt](../results/forklift/qnx-low/native-session/native.json) · [High native receipt](../results/forklift/qnx-high/native-session/native.json) · [Host experiment instructions](../results/forklift_trials/README.md)

A separate checkout from GitHub reproduced both pages byte-for-byte and repeated the high-lift trip. Its independent native and Gazebo journals are retained with the [fresh-clone record](../results/onboarding/forklift-candidate/README.md).

The two STEP assemblies show the nominal loaded transport poses in millimetres. An Open CASCADE reader checked 16 solids per assembly for volume, geometry, placement and units. On the verified Windows CAD environment run `build\cad-env\Scripts\python.exe cad/forklift_step.py` to recheck the distributed files. [Low STEP](../cad/step/forklift_low.step) · [High STEP](../cad/step/forklift_high.step) · [CAD receipt](../results/forklift/cad.json)
