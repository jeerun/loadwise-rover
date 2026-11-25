# Native transfer command checks

The QNX 8.0 x86_64 governor produced 2,700 commands as Gazebo simulated the free 1 kg case moving between stands. A separate guest process replayed the 2,700 recorded observations. Its replies matched every original command byte for byte. The Windows C++ build also reproduced every phase and interlock decision. Its largest difference was 1.45 × 10⁻¹⁴ N·m per wheel. Both comparisons use the original simulated sample times. Replay does not advance Gazebo. [Physical trial](nominal/motion/receipt.json) · [Matched results](protocol.json)

The synthetic suite exercises all eight normal phases. Thirteen negative cases challenge the session, schema, time, sample ordering, packet bounds, numerical validity and compiled registration. One challenge doubles the free case mass and inertia while keeping its dimensions. Four separate sequences trip the inclination, lift clearance, receiver position and receiver height checks. The following valid sample must still report the latched interlock. The surface-height and position checks both report `RECEIVER_ALIGNMENT`. [Fixture source](../../../runtime/check_transfer_protocol.py) · [Compiled governor](../../../runtime/shoulder_transfer.cpp)

From the repository root, a portable build and fixture replay require Python and a C++17 compiler.

```sh
python -m runtime.build_shoulder_transfer
python -m runtime.check_transfer_protocol --check results/shoulder-transfer/native/protocol.json
```

To repeat the guest tests, source the QNX 8 SDP environment, build with `python -m runtime.build_shoulder_transfer --qnx`, then run the following with your verified local target configuration. The command uses a private temporary guest directory, confirms the executable by a byte-for-byte download and starts new native processes. Give the output a new local path.

```sh
python -m runtime.check_transfer_protocol --owner-config path/to/operator-local.json --out build/transfer-protocol-repeat.json
```
