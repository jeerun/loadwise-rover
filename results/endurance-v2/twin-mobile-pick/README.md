# Two forklifts picking and delivering floor pallets

Two trucks begin on parallel level lanes, 3 m apart. Both forks start clear of their loads. Each load models a 30 kg carton secured to a 3 kg timber pallet as one free rigid body. The trucks drive forward to enter the pallet pockets, raise the loads, reverse to their own receiving positions, lower the loads onto the floor and withdraw. In the second native trial only the starting lateral position of pallet B changes, by 720 mm. Acceptance limits and the receiving positions were registered before the first acquisition. [Plan](plan.json) · [Acceptance criteria](acceptance.json)

## Observations

| Controller and case | Truck A | Truck B | Simultaneous loaded reverse |
| --- | --- | --- | --- |
| Native QNX, both aligned, 1 ms solver | Placed and parked | Placed and parked | 4.58 s |
| Native QNX, pallet B displaced, 1 ms solver | Placed and parked | Offset hold | 0.00 s |
| Host reference, both aligned, 2 ms solver | Placed and parked | Placed and parked | 4.58 s |

In the aligned native trial each truck advanced 0.610 m, raised its pallet to a peak clearance of 0.181 m and moved backwards 0.809 m with the load supported on both tines. Both loads settled 3.4 mm from their receiving centers. After setting the loads down, both trucks withdrew another 0.650 m. The recorded parking decision occurred at 14.65 simulated seconds in both lanes. Each number describes one trial. [Native receipt](native/native.json) · [Paired decisions and observed poses](native/) · [Independent 2 ms comparison](host-2ms/)

With pallet B displaced, the same native executable issued B an offset hold in all 2,500 decisions. B's pallet retained its original horizontal position throughout. The largest horizontal truck B displacement was 0.34 mm. Truck A completed the transfer and parked at 14.65 s. [Displaced-pallet receipt](native-offset/native.json) · [Physics and command traces](native-offset/)

## Control and evidence

The native C++ program ran on the project's QNX 8.0.0 x86_64 virtual machine. Every 10 ms of simulation time, Gazebo supplied both trucks' measured positions, velocities, mast states, pallet locations and recent solver contacts in a single request. One paired reply independently authorized each truck's drive effort and mast force. The host converted the commanded drive force to wheel torque using the wheel radius and divided it equally across all four wheels. Local steering control held the wheels straight. Gazebo integrated the vehicle, wheel, mast and load motion on a shared clock using those finite efforts.

Each 25 s trial includes 2,500 paired decisions. Sources, compiled binary and world geometry are identified in its receipt. The checker joins every wire exchange to the observed moving bodies and the per-step joint forces. It derives clearance and tine separation from the recorded poses and SDF shapes. Contact inputs are reconstructed from the prefix of raw positive solver packets available at that decision, with a 70 ms lookback. The recorder retains one original packet per observed collision set and control-period bucket. Perturbed copies exercise the physical and sequence checks. [Audit](report.json) · [Controller](../../../runtime/twin_mobile_pick.cpp) · [Acquisition](../../../gazebo_bridge/twin_mobile_pick.py)

This experiment represents two parallel, straight transfers from known positions to floor receiving locations. The simulation supplies pallet locations and contact observations. The assumed carton restraint, sensors, QNX virtual machine and flat floor define the scope. Shared-aisle navigation, loose carton retention and physical forklift hardware need separate tests. The earlier two-bay trial starts with inserted forks and measures stationary mast motion. [Stationary lift study](../twin-forklift/)

## Reproduction

From the repository root, recheck the archived raw samples with standard Python.

```sh
python -m gazebo_bridge.check_twin_mobile_pick --check
```

With the project host C++ compiler and executable available, replay the captured law inputs against both outputs for all 7,500 pairs. This also exercises malformed-input and wrong-world refusals. [Replay checker](../../../runtime/replay_twin_mobile.py)

```sh
python -m runtime.twin_mobile_pick --compiler /path/to/clang++
python -m runtime.replay_twin_mobile
```

For fresh acquisition, build the host and QNX executables with the project toolchains. Use the Gazebo Harmonic Python environment for the three physics runs and a separate new output directory for each. The native commands require an operator-owned QNX guest configuration. The independent host run uses the same C++ law.

```sh
python -m runtime.twin_mobile_pick --compiler /path/to/clang++
python -m runtime.twin_mobile_pick --qnx
python -m gazebo_bridge.twin_mobile_pick --out build/twin-mobile-repeat/host-2ms --step .002
python -m gazebo_bridge.twin_mobile_pick --out build/twin-mobile-repeat/native --step .001 --owner-config /path/to/private-operator.json
python -m gazebo_bridge.twin_mobile_pick --out build/twin-mobile-repeat/native-offset --step .001 --offset-b --owner-config /path/to/private-operator.json
python -m gazebo_bridge.check_twin_mobile_pick --root build/twin-mobile-repeat --write
python -m gazebo_bridge.check_twin_mobile_pick --root build/twin-mobile-repeat --check
```

The [offline two-truck replay](../../../submission/Twin-Mobile-Pick.html) opens both trials at sample 720 (7.20 s). Choose **Pallet B displaced** to compare that instant across runs, or play the measured plan and inspect either truck's drive and mast effort. The two stills use a matched Isaac camera and the recorded link poses. The chart and the moving plan read the native trials' synchronized Gazebo samples.

Verify the registered photographs, rebuild the page, and check its local browser receipt from the project root.

```sh
python -m isaac_bridge.capture_twin_mobile_pick --check
python -m operator_ui.export_twin_mobile_pick
python -m operator_ui.export_twin_mobile_pick --check
node operator_ui/check_twin_mobile_pick.mjs --check
```

On the rendering workstation, capture new photographs in an independent output folder with the installed Isaac Python. To repeat the desktop and touch-width checks using the local Chrome installation, run the second command in PowerShell. The review archive contains [desktop](../../endurance-review/twin-mobile-pick/browser/offline/desktop.jpg), [phone-width](../../endurance-review/twin-mobile-pick/browser/offline/phone.jpg), and [plan](../../endurance-review/twin-mobile-pick/browser/offline/plan.jpg) screenshots.

```powershell
& "$env:USERPROFILE/isaac62/python.bat" -m isaac_bridge.capture_twin_mobile_pick --out build/twin-mobile-photo
node operator_ui/check_twin_mobile_pick.mjs .venv/Scripts/python.exe "C:/Program Files/Google/Chrome/Application/chrome.exe"
```
