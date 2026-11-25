# Drive-in battery exchange

A four-wheel carrier drove to energy dock E, exchanged its 6 kg battery and drove another **1.058 m** with the replacement on its tray. With a different digital pack identity in the same physical model, the replacement reached the backstop and the carrier stayed at the dock through the end of the 33 s trial. Open the offline player to inspect both events. [Mobile battery replay](../../../submission/Mobile-Battery.html) · [Measured mechanics](report.json) · [Native controller audit](native-audit.json)

| Trial | Control and solver step | First isolation | Departure permission | Final chassis X |
|---|---|---:|---:|---:|
| Valid replacement | QNX 8 / Gazebo, 1 ms | 4.87 s | 17.78 s | 31.800002 m |
| Wrong identity | QNX 8 / Gazebo, 1 ms | 4.87 s | 1,633 consecutive identity refusals from 16.68 s | 30.741998 m |
| Valid replacement, finer solver | Host reference / Gazebo, 0.5 ms | 4.87 s | 17.78 s | 31.800001 m |

## Physical arrangement

The carrier starts at world (29.70, −2.80) m. At the dock, its axle datum stops at X = 30.742 m. The battery seat lies 42 mm aft of that datum. Both removable cases measure 385 × 240 × 48 mm. This retrofit removes the integrated battery mass from the original chassis inertia, replaces its cargo latches with end guides, and carries one battery on a 260 mm deck. Its single-pack operating mass is 32.390 kg. The earlier fixed, low-mounted guided exchange fixture has its own independent record. [Vehicle mass and inertia calculation](../../../sim/mobile_battery.py) · [Fixed fixture](../battery-exchange/README.md)

Each pack is an independently simulated Gazebo rigid body with its own collision sensor. During extraction and insertion a traction model applies up to 32 N to the case and an equal, opposite force to the supporting surface at the application point. The model needs a fresh positive contact against the tray or shuttle to generate traction. The indexed shuttle has 540 mm travel. A separate onboard bolt secures the exit side of the bay. Gazebo integrates wheel, bolt, pack and shuttle motion on every solver step. Roller efforts were zero during approach and departure. [Physics runner](../../../gazebo_bridge/mobile_battery.py) · [Registered world](native/world.sdf)

## Authority and observations

The workstation ran Gazebo Harmonic/DART. A QNX 8.0 x86-64 guest on the workstation ran the battery sequencer and the road governor. At 100 Hz the host requested motion, supplied sensed positions and contact-derived switches, then applied the corresponding native decisions through finite wheel torque, latch, index and roller controls. Local steering holds the lane. The electrical isolation/continuity and tag channels are simulated digital inputs. This is a lockstep controller demonstration in simulation. [Station guest receipt](native/station-control/native.json) · [Drive guest receipt](native/drive-control/native.json)

On the valid run, native commands began extraction at 5.93 s, indexing at 8.87 s and insertion at 13.46 s. The replacement reached the physical tray and backstop before the latch command at 16.68 s. During the 207 moving post-release frames saved at 50 Hz, all 207 had recent solver contact between the replacement and the carrier and between the old pack and the dock. The maximum horizontal replacement displacement from the recorded seat centre was 4.553 mm. The independent 100 Hz command audit found 415 moving samples with replacement support. Each native run has 3,300 station replies and 3,300 drive replies. [Unfiltered pose archive](native/poses.json.gz) · [Native trace](native/trace.csv)

An earlier host commissioning model stopped at X = 30.064 m. The low dock footing overlapped the approaching tire envelope by about 38 mm in the authored geometry. Recessing the footing allowed the carrier to reach its registration point. The failed trace and SDF are retained for comparison. [Commissioning summary](commissioning/summary.json) · [Failed-run trace](commissioning/trace.csv.gz) · [Original footing](commissioning/world.sdf)

## Reproduce

From a checkout, inspect the archived physical samples and verify the native wire, clock and binary identity with standard Python 3.12. The checks also exercise deliberately altered contact, release, pose and packet records.

```sh
python -m gazebo_bridge.check_mobile_battery --check --negative
python -m runtime.check_mobile_battery_qnx --check --negative
python -m runtime.mobile_battery_timing --check
python -m operator_ui.export_mobile_battery --check
node operator_ui/check_mobile_battery.mjs --check
```

Use the project's checked Gazebo/DART environment for fresh trials. The native path requires an activated QNX 8 SDP and the private local VM configuration used by the other controller studies. Keep output in a new directory per run.

```sh
python scripts/host.py build
python -m runtime.mobile_battery_qnx --build
python -m gazebo_bridge.mobile_battery --out build/mobile-valid --owner-config PATH_TO_LOCAL_CONFIG
python -m gazebo_bridge.mobile_battery --out build/mobile-wrong-id --owner-config PATH_TO_LOCAL_CONFIG --wrong-id
python -m gazebo_bridge.mobile_battery --out build/mobile-finer --step .0005
```

The experiment tests a straight, low-speed approach and departure. Production battery cells, connector mating forces, a high-voltage circuit and an installed vehicle have separate validation requirements.
