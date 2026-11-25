# QNX wheel control during a two-arm pickup

In run `pivot-28677752ed96fceb`, a QNX 8.0.0 x86_64 guest received nine seconds of measured Scout states from the Gazebo Sim 8 host and approved the wheel torque for each 10 ms control interval. Both wheels received the returned torque. The host commanded the rotary shoulders, elbows, wrists and lateral grip slides through finite joint torques or closure forces. DART integrated the physical plant at 1 ms. [Physical receipt](motion/receipt.json) · [Guest receipt](native.json) · [Raw native exchanges](exchange.jsonl.gz)

The pads held the free 2 g specimen clear of the original support throughout the 4.00–5.50 s hold. The minimum underside clearance was 44.818 mm. Left and right pad contact fractions were both 1.0 at the sampled control ticks. The absolute body pitch peaked at 1.137°. The specimen subsequently touched its original support. The run contained 225 recorded pose frames and 900 wheel commands.

The wheels moved the axle in both directions while balancing. In the recorded forward coordinate the axle reached +29.06 mm/s at 2.18 s as the arms lifted, then −28.86 mm/s at 8.40 s after the support took the specimen back. At 5.50 s, near the end of the hold, the measured axle speed was +0.12 mm/s and both elbows were rotated about −28.1° from their initial configuration. These are velocities measured from the two wheel centres. The native wheel torque and the physical joint angles appear alongside them in the [100 Hz control trace](motion/control.ndjson.gz).

The deployed `scout_balance` binary was cross-compiled with QNX SDP 8 (`q++ -Vgcc_ntox86_64`), copied to a fresh guest directory, read back and verified by SHA-256. Its intake and governor were distinct QNX processes using native message passing. In the 900 exchanges, guest-local message passing took 4,179 ns minimum, 35,360 ns mean and 387,197 ns maximum. Independently measured host SSH round trips were 0.9932 ms median, 1.2631 ms at the 95th percentile and 1.7878 ms maximum. The run advances in lockstep and these values describe this virtualized run.

The native protocol carries the wheel law configuration and observed state. Model binding takes place on the host, where the runner byte-compares the instantiated SDF to the passed host model and matches the retained physical trace to each native request and reply. An independent C++ replay produced exactly the same 900 replies. Corrupting the geometry, the applied wheel torque or the recorded pitch-rate input in temporary copies was detected after recomputing those copies' artifact digests.

## Reproduce

Use Python 3.12+ to inspect an existing run. Build the portable wheel governor once, then replay from the repository root.

```sh
python runtime/build_scout.py
python -m runtime.scout_pivot_qnx --out results/scout-pivot-grip/native --verify
python -m unittest runtime.test_scout_pivot_qnx
```

To run the plant again, use the project Gazebo Pixi environment, the previously attested QNX target and an operator-owned SSH configuration. Set `LOADWISE_GZ_MANIFEST` to the Gazebo environment manifest, `LOADWISE_QNX_OWNER` to the private owner configuration, and `LOADWISE_QNX_BUNDLE` to the compiled Scout target bundle. Both output paths must be new.

```powershell
pixi run --locked --manifest-path $env:LOADWISE_GZ_MANIFEST python -m gazebo_bridge.scout_pivot_pickup --step .001 --out build/pivot-gate
pixi run --locked --manifest-path $env:LOADWISE_GZ_MANIFEST python -m runtime.scout_pivot_qnx --step .001 --host-gate build/pivot-gate --out build/pivot-native --owner-config $env:LOADWISE_QNX_OWNER --bundle $env:LOADWISE_QNX_BUNDLE
```

Each run creates its own session ID. The verifier checks each binary command from the 13 scalar state observations, command sequence, physical torque, model geometry, round-tripped executable and process identities. The request stream, wheel law and measured joint angles can be inspected offline. [Native runner and verifier](../../../runtime/scout_pivot_qnx.py) · [Physical trial](../../../gazebo_bridge/scout_pivot_pickup.py) · [1 ms host gate](../host-1ms/receipt.json) · [0.5 ms host repeat](../host-05ms/receipt.json)
