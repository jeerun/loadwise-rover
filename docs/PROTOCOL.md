# LoadWise wire protocol v1

**Scope.** An IPv4 UDP experiment on an isolated simulator network carries one-dimensional, forward-only motion for one declared rigid load. Use a new run ID and reset both peers for each experiment. The original stdin governor contract remains v0.1. The separately versioned LW2 contract carries curve requests, final curvature and signed acceleration. The simulation host measures physical contacts. [LW2](ROUTE_NETWORK.md)

## Wire format

One printable ASCII record per datagram, maximum 384 bytes, space-separated fields. The driver and governor pin each other's endpoint for a run. The operator supplies the governor with a bind address and a run ID (1–30 letters, digits, hyphen or underscore). Use the same ID on the host. This identifier correlates experiment traffic. Use a trusted, isolated network.

```text
LW1 H run
LW1 P run probe
LW1 S run seq tick probe sim_ms measured_sim_ms sensor_age_ms planner_age_ms valid resume profile profile_version v_mps clearance_m nominal_mps
LW1 C run cmd_seq state_seq tick governor_elapsed_ms ttl_ms target_mps reason infeasible
```

* H announces the host. The governor pins the first matching endpoint. Repeated H is idempotent. To change endpoint, restart both sides using a fresh run ID.
* P is issued by the governor each 20 ms tick. A state must echo a probe issued within the last 100 ms. Both governor and host sequence numbers start at 1, increase without wrap, and are limited to signed 32-bit positive values. Stop and start a new run before exhaustion.
* S carries a monotonically advancing simulation tick and simulation time in milliseconds. measured_sim_ms is the original sample time and must be at most sim_ms. The host also measures sensor and planner ages at transmit using its monotonic clock. valid is 0 or 1. resume is a positive operator authorization generation. The known profile IDs are low_centered, raised_centered and raised_offset, all version 1. Select one for each run. Sensor values are forward speed, signed obstacle clearance and nominal forward speed in SI. No cross-clock timestamp subtraction occurs.
* C echoes the state sequence and tick, or zero before the first state. governor_elapsed_ms uses the governor's local monotonic clock since process start. TTL is fixed at 100 ms and counted by the actuator from its own original state-send instant. Reissued decisions on the same state cannot extend that deadline. Command sequence advances independently of state reception. Reasons are CLEAR, LIMIT, BRAKE, STALE_SENSOR, STALE_PLANNER, INVALID, REARM. infeasible is 1 if immediate available braking cannot retain the declared 0.25 m clearance margin. This model flag is separate from collision.

## Decision and recovery

At decision time use the greater of simulation sample age and host sensor age, plus the elapsed governor time since issuing the echoed probe. Planner age uses the reported age plus the same bound. This conservatively includes transfer and queueing in the experiment's real-time-paced host clock model. A simulation tick jump is reflected in the next report. Run at real-time pace or slower. Reject invalid or future sample times, nonfinite data, a profile switch, and ages at or above 180 ms. A missing state eventually ages out on the governor clock, even with no further UDP input. Over-age probes and non-increasing state seq/tick are discarded and cannot refresh the last accepted state. Correlated malformed fresh records request a stop. Unidentifiable packets are dropped. A stalled host must check command expiry before resuming its plant.

Start disarmed. Motion requires two successive healthy, increasing states with the same resume generation. Following a fault the host must explicitly increase the generation and provide two fresh healthy states. The latch is maintained across repeated ticks. An expired host command initiates independent finite braking. The actuator rejects stale/reordered commands, unexpected responses, expired source states and mismatched session/endpoint/tick. A host actuator expiry while moving also invalidates its existing local motion authorization until the operator advances the generation. A new session starts at zero speed.

## Mechanics

Endurance v2 uses a separately built LW3 route governor. The hello, observation and command each carry the canonical vehicle ID and SHA-256, including fail-closed commands. The host checks the identity before accepting any control or extending the originating sample's lease. A genuine old configuration with the same placement names was rejected in a separate native UDP fixture. The QNX pulse/IPC runtime, separate clock domains and original LW1/LW2 contracts retain their existing behavior. [LW3 field positions and native proof](ENDURANCE_NATIVE.md)

Wire v1 has the experiment parameters 18 kg empty chassis, 30 kg rigid load, 120 N positive force, 200 N braking, and friction coefficient 0.90. Thus all three admitted loads have identical longitudinal bounds. The integration fixture adds 100 ms command lifetime and one 20 ms actuator step to the bounded observation age to cover reaction. It assumes drive acceleration can persist at 120/48 m/s² during that interval. The stop-distance envelope therefore includes accelerated reaction travel and braking from the resulting higher speed. The protocol does not establish tilt performance or feasibility on real hardware.


## Native execution evidence

In trial04 the actual QNX receiver and governor processed LW1 across the Windows/VirtualBox link. At fault tick 48 the host applied guest command 48 referencing state 46. The STALE_SENSOR decision requested 0 m/s while the finite actuator still measured 1.116667 m/s. After the actual host planner terminated, recent state envelopes continued to carry an aging planner timestamp. The guest signalled STALE_PLANNER and required fresh states with a new resume generation after restart. [Observed decisions](../results/qnx_native/trial04/faults/trace.csv) · [Process events and acceptance](../results/qnx_native/trial04/faults/integration.json)

At tick 325 the host intentionally disconnected from the live external producer. The last applied QNX response referenced state 322, command 342. Its stored sequence remained visible when the host imposed HOST_EXPIRED at tick 328. This transition originated in the host lease. The moving trial stopped under finite braking and its final speed was zero. A separate native fixture records actual guest receiver termination. The LW2 Gazebo trial terminated the actual QNX command producer during motion and recorded host expiry with finite wheel braking. The test names and run IDs distinguish these fault mechanisms. [Finite fault trace](../results/qnx_native/trial04/faults/trace.csv) · [Target process and command evidence](../results/qnx_native/trial04/proof.json) · [Native LW2 producer exit](../results/qnx_curved/raised_offset_adaptive_producer-loss/native.json)
