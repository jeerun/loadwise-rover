# Whole-vehicle lift at Outbound E

A 61.64 kg Endurance carrier, including its latched 30 kg case, drove up a 0.72 m ramp onto a guided 35 kg platform. The ramp rises 55 mm. The station interlock checked the measured speed, centering, deck footprint and recent Gazebo solver contacts for all four tyres before authorizing the hoist. The free vehicle rode on those tyres throughout the lift. The loaded tray reached the fixed receiving shelf plane at 0.950 m.

| Trial | Control and integration | Physical result |
| --- | --- | --- |
| [Nominal](nominal/trial.json) | QNX 8.0 x86_64 over a private guest connection, 1 ms Gazebo DART | First rise permit at 7.96 s. Platform rose 0.635 m and held the tray at 0.949999 m. |
| [Fine repeat](host-fine/trial.json) | Same portable C++ interlock on the host, 0.5 ms DART | Same endpoint to under 0.001 mm. Six 20 ms decisions commanded the measured stroke while one contact observation exceeded its allowed age. The lift resumed with fresh positive support. |
| [Excessive request](too-high/trial.json) | QNX 8.0 x86_64, 1 ms DART | All four tyres boarded and stopped. QNX refused a 1.20 m deck request at 8.06 s. The hoist remained at its lower stop. |

The low and high deck datums are measured in the factory world. Cargo stayed latched. This experiment covers vehicle elevation and alignment. The separate transfer-arm and conveyor trials cover part and material transfers.

## Verify and reproduce

The independent check runs with standard Python. It reconstructs support from raw Gazebo contact packets and cylinder poses, verifies each wheel/hoist effort against the originating command, checks the session IDs, and joins all captured files and controller build identities. The [registered plan](plan.json) defines the gates. The [report](report.json) includes measured platform positions, timestamps, comparisons and host round-trip distributions.

```sh
python -m gazebo_bridge.check_floor_lift
```

To repeat the finer host case, use a C++17 toolchain and the project's installed Gazebo Harmonic / DART Python environment. Each acquisition needs a new output directory.

```sh
python -m runtime.floor_lift_station --compiler clang++
python -m gazebo_bridge.floor_lift_trial --case nominal --step .0005 --out build/lift-fine-repeat
```

For the native path, first enter the licensed QNX SDP 8.0 cross-development environment. The Gazebo command runs on the simulation host and uses the project's per-user target configuration. It installs a uniquely owned guest executable, retrieves and hashes those exact bytes, challenges a wrong world digest, and records the distinct ingress and interlock process IDs.

```sh
python -m runtime.floor_lift_station --qnx
python -m gazebo_bridge.floor_lift_trial --case nominal --out build/lift-qnx-repeat --owner-config "$LW_OWNER_CONFIG"
python -m gazebo_bridge.floor_lift_trial --case too-high --out build/lift-denial-repeat --owner-config "$LW_OWNER_CONFIG"
```

The [native controller](../../../runtime/floor_lift.cpp) owns the approved horizontal speed and lift stroke target. Its ingress exchanges measured state and decisions with the governor through a QNX channel. The [plant](../../../gazebo_bridge/floor_lift_trial.py) applies bounded wheel torques and a bounded prismatic actuator force for every integration step. The runs are lockstep and the input age covers simulated contact observations.
