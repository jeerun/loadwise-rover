# Native axle leveling on a rolling descent

Two QNX 8.0.0 x86_64 processes supplied front and rear axle extension references as the simulated vehicle descended a fixed 7% grade. Each run completed 665 request/reply exchanges. With 2 ms physics steps, the deck's RMS pitch on the common grade was 0.0460° with active suspension and 4.0042° with locked axles. With 1 ms steps it was 0.0442° and 4.0042°, respectively. Each locked comparison comes from a separate host-controlled run with the same load, road, numerical step and docking law. [Measured comparison and 41 spatial stations](comparison.json)

| Physics step | Host locked RMS | Native active RMS | Active peak, whole route | Mean active front / rear stroke | Native dock residual | Native terminal pose-derived speed |
|---|---:|---:|---:|---:|---:|---:|
| 2 ms | 4.0042° | 0.0460° | 0.4488° | +23.52 / −23.51 mm | 21.18 mm before center | 22.41 mm/s |
| 1 ms | 4.0042° | 0.0442° | 0.4586° | +23.54 / −23.54 mm | 21.11 mm before center | 22.37 mm/s |

All four simulated wheels cleared the ramp at 8.24 s in both native runs. Both met the dock criteria at 13.30 s. Independently differentiating measured chassis positions recovered 15 consecutive in-tolerance samples. The vehicle was still creeping within the 30 mm/s docking threshold at the last sample. The route includes a 140 mm drop over 2.00 m. The centered 30 kg load is fastened to an 18 kg deck on a free, four-wheel vehicle. The front wheels share an axle carrier, as do the rear wheels. [Frozen vehicle, route and criteria](../leveling-drive/plan.json) · [Distance-based docking law](../leveling-drive-approach/README.md)

QNX computed each bounded displacement reference from the two simulated axle world heights. Positive front displacement extends the front axle below the deck. The target was ±35 mm and rate-limited to 30 mm/s at a simulated 50 Hz. The host applied both references after four samples (80 ms), calculated finite actuator forces and wheel torques, and advanced Gazebo. The transport was synchronous SSH stdio with one request outstanding. Its host monotonic round-trip samples describe that virtual setup. This experiment evaluated one payload, one speed and one slope in simulation. Terrain sensing, physical actuators and independent real-time axle scheduling remain outside these runs. [2 ms guest execution record](native.json) · [1 ms guest execution record](../leveling-native-1ms/native.json)

## Reproduce the audit from the repository root

```sh
python gazebo_bridge/check_native_leveling.py --check
```

This standard-library command runs without Gazebo, the QNX SDK or a guest. Omit `--check` to regenerate the comparison. It verifies the QNX ELF and source bindings in each receipt, hashes of the archived inputs, all 1,330 ordered requests and replies, the paired signs, and the four-sample actuator delay. It independently calculates the travel- and rate-bounded reference at each observed world height. It reads world quaternions and relative chassis/axle positions for RMS pitch and axle travel, then interpolates each physical run at 41 common stations from x = 1.60 m to 2.40 m. The peak uses the whole route. Dock speed uses centered finite differences of recorded positions and a three-point backward derivative at the terminal sample.

The active physical worlds are byte-identical to their corresponding host-controlled active trials. Both native sessions used the recorded QNX x86_64 executable built with q++ (GCC toolchain 12.2.0). Raw exchanges, simulation poses, torque traces and artifact checksums accompany each run. [Native setup and protocol](../../docs/AXLE_REFERENCE.md) · [Host comparison and reproduction](../leveling-drive/README.md)
