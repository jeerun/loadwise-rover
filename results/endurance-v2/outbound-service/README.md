# Scout in the E machine-service opening

An empty 70.964 kg industrial Scout faces south from a marked stand-off at (35.70, 0.20) m. A technician has selected the space between two machine cabinets. The [pre-registered plan](plan.json) sets the axle target at (35.70, −2.00) m and holds it through 13.0 s. The cabinets, walls and floor use the same collision geometry as the [two outbound carrier runs](../outbound-dispatch/). This experiment covers the final approach and settle with the arms held neutral. Manipulation inside the machine is outside its scope.

| Measured result | Native trial |
|---|---:|
| Opening between cabinet collision surfaces | 0.940 m |
| Minimum clearance of the complete vehicle on the west / east side | 0.085 / 0.085 m |
| First recorded frame with the entire machine inside | 6.24 s |
| Axle displacement / terminal error | 2.1663 m / 0.0337 m |
| Peak pitch / maximum speed during the final 1.50 s hold | 2.712° / 0.00193 m/s |
| Positive tire–floor contact windows | 650 of 650, each tire |

A QNX 8.0.0 x86_64 guest runs the same compiled Scout wheel law and Neutrino intake/governor processes used for the industrial studies. The executable binds to this empty Scout and service world via its SDF digest. The guest rejected a changed digest before motion. QNX sent 1,300 final balancing commands to both wheels at 100 Hz simulation time. The host supplied the quintic reference, applied bounded neutral arm efforts and advanced the DART plant at 1 ms. This run used synchronous replies.

The [audit](report.json) pairs each recorded reply with its original physical sample and applied wheel moments. It rebuilds the conservative vehicle footprint from all 13 measured link poses at 50 Hz and decodes the solver's contact messages. The frame tree and positions are world meters with scalar-last quaternions. The `tick` in [trace.csv](trace.csv) runs at 100 Hz. Every even tick has a full entry in [poses.json.gz](poses.json.gz). The [receipt](native.json) records the guest executable hash, process IDs and IPC counts for `scout-service-4f943f9a1d7db455`.

### Verify the archive

From the repository root, use CPython 3.12 or later. This command also exercises four corruption cases covering a stale native reply, modified torque, altered reference and displaced tire pose.

```sh
python -m gazebo_bridge.outbound_service_check --check --negative
```

### Repeat the experiment

Use the project Gazebo Harmonic environment for the two acquisitions and a shell with QNX SDP 8.0 sourced for the compiler step. Supply the local owner configuration for the verified QNX target. Use a new output directory each time.

```sh
python -m gazebo_bridge.outbound_service --out build/service-host
python -m gazebo_bridge.outbound_service_check --dir build/service-host --write
python -m runtime.outbound_service_qnx --build
python -m gazebo_bridge.outbound_service --out build/service-native --owner-config /path/to/private/operator-local.json
python -m gazebo_bridge.outbound_service_check --dir build/service-native --write --negative
```
