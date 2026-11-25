# Two loaded forklifts lifting at once

In one Gazebo Sim 8 / DART world, two four-wheel forklifts raised separate loads at the same time for **2.20 continuous simulated seconds**. Each load comprised a 30 kg carton on a 3 kg pallet, free to move relative to its forks. Both forklifts started stationary with their tines inserted, 3 m apart. This test covers lifting and setting down. It does not include a vehicle approach or a shared load.

| Run | Bay A mean pallet clearance | Bay B mean pallet clearance | Continuous simultaneous ascent |
|---|---:|---:|---:|
| QNX, 1 ms solver | 428.00 mm | 278.00 mm | 2.20 s |
| Host comparison, 2 ms solver | 428.00 mm | 278.00 mm | 2.20 s |
| QNX, pallet B displaced sideways by 720 mm | 428.00 mm | 0.00 mm | 0.00 s |

Clearance is the lowest corner of any pallet runner above the floor. The audit counts concurrent ascent only while both independently measured loads rise faster than 50 mm/s. The 450 mm and 300 mm mast targets yielded different free-pallet clearances because the tines started below the deck. During the high hold each tine registered contact with its own deck at 1,101 distinct solver times in the 1 ms positive trial. Both pallets subsequently returned to the floor. In the displaced case the guest held bay B in all 1,100 decisions. Bay A completed the same lift. The largest observed drive-base displacement in the positive run was 0.35 mm.

## Who controlled the lifts

A single x86_64 executable on a QNX 8.0.0 guest received both mast positions, rates and load offsets together at 100 Hz. It independently checked each bay's alignment and calculated both signed efforts, capped at 750 N per joint. The host waited for each reply before advancing the common physics clock and applied the forces to the two prismatic joints. The nominal effort peaks were 502.39 N and 465.93 N. The operator schedule, contact geometry, solver and force application were on the host. Control here is synchronous simulated operation. No new machine hardware was driven.

[The plan](plan.json) declares the masses, timings, admission bounds and gates. [The report](report.json) independently checks every guest response against the two observations, every commanded force against the effort passed to each physics step, raw named solver contacts on each tine, and the moving free-load geometry. It also rejects a frozen pallet, an altered applied effort and crossed replies. Each trial contains the world SDF, all model-link poses on the common clock, trace, original compressed contact packets, applied forces, packet transcript, and controller receipt. The chart-ready columns are `time_s`, `{a,b}_bottom_m`, `{a,b}_q_m`, `{a,b}_force_n` and `{a,b}_reason`. The time attached to a decision is the physical observation immediately before applying that decision.

## Reproduce

The [4K photograph](../../endurance-review/factory-square/twin-optics/lift.jpg) shows the QNX trial at 5.25 simulated seconds, sample 525. Its [camera receipt](../../endurance-review/factory-square/twin-optics/camera.json) binds all four bodies' link groups, the two independent pallet heights, scene source, camera and image bytes. The floor paint, racking and lights are presentation scenery. Verify it with `python -m isaac_bridge.capture_twin_forklift --check`. Re-render with Isaac Sim 6.2's Python interpreter using `-m isaac_bridge.capture_twin_forklift --out build/twin-fork-repeat-photo`.

Verify the archived trials with standard Python from the repository root.

```sh
python -m gazebo_bridge.check_twin_forklift --check
```

Build the C++ controller once for the host and once in the QNX 8 SDK environment. On Windows, give the host command the installed MinGW clang++ location. Use a Gazebo Harmonic Python environment for the acquisitions. The native runs require an operator-owned target configuration and the repository's verified deployment. Each output directory must be new.

```sh
python -m runtime.twin_forklift --compiler /path/to/clang++
python -m runtime.twin_forklift --qnx
python -m gazebo_bridge.twin_forklift --out build/twin-repeat/host-2ms --step .002
python -m gazebo_bridge.twin_forklift --out build/twin-repeat/native --step .001 --owner-config /path/to/private-operator.json
python -m gazebo_bridge.twin_forklift --out build/twin-repeat/native-offset --step .001 --offset-b --owner-config /path/to/private-operator.json
python -m gazebo_bridge.check_twin_forklift --root build/twin-repeat --write
python -m gazebo_bridge.check_twin_forklift --root build/twin-repeat --check
```
