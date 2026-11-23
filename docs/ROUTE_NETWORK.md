# LW2 route commands

LW2 extends the LW1 datagram handshake, challenge freshness bound, independent 100 ms host lease, 180 ms freshness threshold, monotonic sequence/tick checks, profile pinning and two-state rearm. The same native receiver and periodic governor event loop serve either executable. Start the route service with the selected policy. The host and service must agree on policy.

```text
LW2 H run policy
LW2 P run probe
LW2 S run seq tick probe sim_ms measured_ms sensor_age_ms planner_age_ms valid generation profile 1 speed remaining_m nominal forward_mps to_turn_m route_curvature requested_curvature previous_ax
LW2 C run cmd_seq state_seq tick governor_elapsed_ms 100 target reason infeasible curvature drive brake accel steer_reason policy
```

State layout through nominal is shared with LW1 (remaining_m is the distance to the route docking plane). All motion quantities use SI. Forward speed is signed in the body x direction, speed is the nonnegative horizontal magnitude. Positive curvature is a left turn in the body x-forward, y-left frame. to_turn_m may be negative once inside the turn. route_curvature is the known upcoming turn's curvature and is zero after the turn. requested_curvature is the nominal tracking request. previous_ax is the last host-applied longitudinal force divided by total mass. A sender must report the true original observation and planner timestamps in their documented clock domains. See [LW1 time semantics](PROTOCOL.md).

The governor resolves profile version 1 from compiled parameters generated from sim/profiles.json. Adaptive uses the selected COM. Conservative uses the worst height and sign-dependent worst lateral offset among admitted profiles. Both reuse the route and steering functions called by the LWROUTE1/LWSTEER1 CLI. The reaction budget covers the bounded observation age, a full command lease and a control interval. The governor returns final target speed, signed curvature, positive drive/brake acceleration limits and signed requested acceleration. The host wheel servo may reduce effort as the measured speed reaches the target.

Reasons TURN, DOCK and CLEAR permit positive motion for governed policies. NOMINAL is the ablation. INFEASIBLE commands zero speed. A steering request outside the estimated hard envelope is marked STEER_REQUEST_INFEASIBLE, even when the actual applied curvature is clipped into the operating envelope. Physical outcomes require observations from the simulator. Missing, expired, invalid or disarmed commands use zero target, zero curvature, no positive drive and up to 2 m/s² braking for these three profiles. The host checks expiry before each wheel-actuation substep and attributes its own expiry and rearm locally.


## Build, run and replay

From the bootstrapped checkout, build the Windows service with the local Python environment. The builder compiles the canonical geometry table into the service and runs the shared C++ envelope/authorization checks and host-side command validation tests. The following commands start a fresh loopback server and the headless Gazebo 8 rover. The output directory must be new or empty.

```powershell
.\.venv\Scripts\python.exe route_net/build.py
$pixi = Join-Path $env:LOCALAPPDATA 'pixi/bin/pixi.exe'
$manifest = Join-Path $env:LOCALAPPDATA 'LoadWise/gazebo-harmonic/pixi.toml'
& $pixi run --manifest-path $manifest python gazebo_bridge/network_mission.py --profile low_centered --policy adaptive --capture-packets --out build/route-wire-mission
& $pixi run --manifest-path $manifest python gazebo_bridge/network_mission.py --profile raised_offset --policy adaptive --scenario producer-loss --capture-packets --out build/route-wire-loss
```

Each run records measured Gazebo position, orientation, wheel separation and slip, the applied wheel effort, the original tracker request, the governed curvature, reason and state/command sequence. These are real-time-paced experiments. Scheduler variation and solver response can change the result of a replay. Read mission.json and trace.csv together with the optional wire journal. The nominal option is the speed/turn ablation and still uses the same transport, expiry and actuator dynamics. [Executed Gazebo runs](../results/gazebo_network/) · [Regression build](../results/route_net_regression/windows-build-final.txt)

**Native route verified.** QNX 8.0.0 x86-64 executed the route protocol checks and supplied the final command to Gazebo through the periodic pulse adapter. The correlated campaign captured both target PIDs, the 20,000 µs monotonic pulse timer, the guest binary hash, UDP commands and independently measured wheel-driven motion. The native harness automates a matched matrix and supervised process termination. [Native execution and binary proof](../results/qnx_native/trial04/proof.json) · [Native launch commands and measurements](NETWORK_MISSION.md) · [Target build](QNX_RUNTIME.md)

For manual operation, substitute an actual guest IPv4 address and unique run ID in this example. Port 47911 is a user-selected unprivileged example.

```sh
./route_checks
./route_governord ACTUAL_GUEST_IPV4 47911 UNIQUE_RUN_ID adaptive
```

On the host, append `--external ACTUAL_GUEST_IPV4:47911 --run-id UNIQUE_RUN_ID` to the corresponding network_mission.py command above. Use the same policy string on each endpoint. The automated campaign also correlates the guest binary, identity and source revision to every physical trial. During the moving producer-loss trial the guest supervisor observed exit status 143, and the host actuator stopped the rover under its own lease. [Exit and ownership](../results/qnx_curved/raised_offset_adaptive_producer-loss/native.json) · [Expired command and stopping trace](../results/qnx_curved/raised_offset_adaptive_producer-loss/mission.json)


The first low/centered nominal run retained 24 command-format rejections near the varying speed cap. That trial crossed the virtual line. LW2 now round-trips floating-point fields with 17 significant digits, clips numerical cap drift back to the requested cap and tests stop delivery for invalid nominal values. The corrected nominal replay reached the dock with zero format rejections. Consult the run-specific binary digest and traces when comparing results.

New reports marked source_digest_format use SHA-256 after canonicalizing CRLF to LF for source text, matching the repository's checkout convention. Executable, world and trace digests retain their recorded byte representation. Earlier manifests contain the live workstation's raw source digests.
