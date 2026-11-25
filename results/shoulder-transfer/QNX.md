# QNX transfer qualification

The new trial uses the registered two-wheel robot, free 1 kg case and two independent 600 mm-high stands in the existing [world](../../sim/shoulder_transfer.py). The 2026-11 host runs and photographs retain their source IDs. Compare all new nominal runs against the thirteen existing physical gates in [the frozen transfer plan](plan.json). The host applies finite wheel torque and ten bounded joint servos. The new native program decides wheel torque, travel reference, lift, grip and permission to release. A new session is required to rearm after loss.

## Three physical runs

All three runs used QNX OS 8.0.0 x86-64, the same QNX SDP 8 gcc_ntox86_64 build (GCC 12.2.0), a 1 ms Gazebo Sim 8.10.0 / DART 6.19.5 plant on Windows, and the same registered model. The native binary SHA-256 begins 5447143d934c. The full hash, build inputs, exact model and distinct governor and intake PIDs are recorded with each run. The accepted registration covers the robot, free case and both receiving fixtures. A deliberately altered registration returned exit 6 before motion. [Binary and session](native/nominal/controller/native.json) · [Independent replay and negative fixtures](native/PROTOCOL.md)

| Test | Native decision and physical outcome |
| --- | --- |
| Normal delivery | All 2,700 approvals arrived. Both pads carried the free case. It moved 0.720345 m and contacted B at 17.790 s. The last gripper contact was at 20.071 s. The axle withdrew 0.198197 m. All thirteen physical gates passed. |
| Clamps held open | At 7.50 s the measured case clearance was effectively zero against a required 100 mm. QNX latched LOW_CLEARANCE at command 750 and commanded zero reference velocity for 1,951 consecutive decisions. The free case moved 0.000 m and remained on A. Delivery did not complete. |
| Controller terminated while moving | The termination request started at 10.00 s of simulation and 0.213 m/s axle speed. The guest confirmed both owned processes ended. The host latched braking at 10.105 s of simulation, 60.052 ms on the host clock after observation 1009. Physics ran another 16.895 s. The two-wheel machine pitched to approximately 90°, made contact with the receiver spine through its case, and did not deposit the case on B. The case had no recorded floor contact. |

The fault run achieved 0.2500 simulation seconds per wall second. Its largest host scheduling delay was 25.314 ms. In the lockstep normal run, 2,700 host-side round trips had a median of 1.244 ms and a 95th percentile of 1.646 ms. These measurements include this VM and host transport. Each transfer trace retains the original requests, replies, all applied forces, 27,000 actuator steps and the original Gazebo contact packets. [Measured delivery and producer loss](native/review.json) · [Measured refusal to transport an unlifted case](native/clamp-open/interlock.json)

## Criteria registered before native acquisition

* Run an independent 1 ms nominal delivery. Join every accepted command to its observation, run ID and applied left and right torque. Verify the phase and arm setpoints against the actual decision. Decode the original Gazebo contact packets and check receiver-only support, payload travel, clearance, withdrawal and pitch using the original physical thresholds.
* For the asynchronous fault run, advance 1 ms physics steps at a target 0.25 simulated seconds per wall second. Send an observation every 10 simulated ms. Request termination of the owned guest producer at 10.00 simulated seconds. To establish a **moving** loss require at least 0.05 m/s measured axle speed at the termination request. Preserve the actual signal and liveness result.
* Each nominal torque and arm reference has a 60 ms host-monotonic lifetime from its originating sample. Reject old, duplicate, foreign or late commands. After expiry the host freezes the last permitted arm targets and commands a dissipative brake at each wheel proportional to its measured joint speed, 3 N·m per rad/s, clipped to the SDF effort limit. The stopped guest issues no recovery command. The brake is a physical intervention on a two-wheel plant. Record whether it remains upright, drops the load or actually delivers.
* To accept the fault mechanism require the owned target's termination, an expiry latched after the last valid permission, continued physics for at least one simulated second and zero further governor actuation after the latch. Each brake sample must oppose its own wheel’s motion and agree with that wheel's force limit. Report the last accepted tick, host time from its originating observation to expiry, achieved simulation rate and maximum scheduling lateness. Mission completion and fault-mechanism verification are separate verdicts.

### Open-clamp physical interlock

For the additional 1 ms run, force both clamp servo targets open from the initial rest state. Preserve the controller binary, observed free case, lift and drive response, fixtures and acceptance thresholds. A passing interlock requires an actual native close request, a missing bilateral grasp, a measured case clearance below 100 mm at transport entry, a latched native LOW_CLEARANCE phase with zero reference velocity, and the case remaining on A within 5 mm of its initial X position. At least 95% of terminal control samples must show contact with A and none of the original contact events may place the case on B's support. The delivery itself must be classified as incomplete.

## Repeat and inspect

Open the downloaded Industrial-Scout.html and select **Native transfer**. The photographs above the inspector show the separate host reference run. The inspector selects its own physical run and exposes its command ID, wheel torque and handling outcome. [Offline desk](../../submission/Industrial-Scout.html#native-transfer)

The portable checks read the committed packets and applied forces. The C++ fixtures also require a host C++17 compiler.

~~~sh
python -m unittest gazebo_bridge.test_transfer_authority -v
python -m runtime.build_shoulder_transfer
python -m runtime.check_transfer_protocol --check results/shoulder-transfer/native/protocol.json
python -m gazebo_bridge.check_native_transfer --negative
python -m gazebo_bridge.transfer_clamp_fault --verify --out results/shoulder-transfer/native/clamp-open
~~~

For new recordings, activate the licensed QNX SDP 8 environment and build the ELF first. Then run the three acquisitions using the project’s locked Gazebo environment with your own verified target configuration. Use separate empty output paths. The two fault commands act only within their generated session. The first uses the owned guest-process identities to verify termination. The second holds the modeled clamp targets open on the host.

~~~sh
python -m runtime.build_shoulder_transfer --qnx
pixi run --locked --manifest-path "$LW_PIXI_MANIFEST" python -m gazebo_bridge.native_shoulder_transfer --mode qnx --owner-config "$LW_OWNER_CONFIG" --out build/repeat/nominal
pixi run --locked --manifest-path "$LW_PIXI_MANIFEST" python -m gazebo_bridge.native_shoulder_transfer --mode qnx --owner-config "$LW_OWNER_CONFIG" --out build/repeat/loss --fault
pixi run --locked --manifest-path "$LW_PIXI_MANIFEST" python -m gazebo_bridge.transfer_clamp_fault --owner-config "$LW_OWNER_CONFIG" --out build/repeat/clamp-open
python -m gazebo_bridge.check_native_transfer --folder build/repeat --write --negative
~~~

The production photographs share one link-local rig with the offline 3D view. Reproducing the UHD photographs requires Isaac Sim 6.2. [Asset provenance and capture commands](service-finish/README.md)
