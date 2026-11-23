# Actual QNX integration gate

Run this track in parallel with `PHYSICS_GATE.md`. For the first 48-hour decision, demonstrate an actual QNX guest receiving state, producing a bounded command, moving/slowing the simulated rover, and handling stale input. The full checklist below is the subsequent integration target, not a claim that every item is already implemented.

The host starter is useful for developing logic and experiments. It does not satisfy the project's planned QNX architecture by itself. The next integration owner must create the following evidence with a legitimately installed QNX SDP 8.0 toolchain and supported target image.

## First target session

1. Record toolchain version, target version/architecture and VirtualBox launch configuration for the selected Windows host. Keep licensed SDK/image bytes outside Git. The [native runbook](QNX_RUNTIME.md) gives the prepared commands.
2. Compile a minimal program with the installed toolchain and run it on the real QNX guest. Save its actual compiler command and output.
3. Build the portable governor for the same target. Run representative valid, stale and malformed observations; compare decisions against the host reference with documented tolerances.
4. Implement actual native message passing between separate sensor receiver, controller and governor processes. Use documented QNX APIs and bounded waits; inspect priority inheritance rather than assuming every receiving thread retains a configured priority.
5. Introduce a periodic monotonic timer/pulse and log observed loop intervals. Identify host, guest and simulation clocks separately.
6. Connect a Linux-hosted bridge to the QNX governor. Correlate request/response sequence numbers and reject stale/out-of-order data. Do not subtract timestamps from different clock domains.
7. Let QNX command a primitive Gazebo robot through the bridge. Demonstrate motion and finite braking before importing polished CAD.
8. Add an independent actuator-side command-expiry rule. A frozen VM cannot execute its own watchdog. Attribute each intervention to the component that actually performs it.
9. Show one stale-sensor fault and one planner-process failure with recorded observed outcomes. Recovery must require renewed health checks; a restarted process is not automatically permission to move.
10. Reset and run a small batch of trials without manual repair. If reset is unstable, keep predefined trials before enabling search.

## Implemented runtime messages

The implemented [LW1](PROTOCOL.md) and [LW2](ROUTE_NETWORK.md) contracts include separate session, sequence, timing, profile, state and command fields. The [Windows curved-route evidence](NETWORK_MISSION.md) verifies source-state correlation, finite actuation, rejected commands and expiry after real producer loss on loopback. The target gate requires the same evidence joined to an actual guest process. The QNX role owns native target operation and its evidence directory.

The Python-to-CLI protocol in `STARTER_CONTRACT.md` is only a host development interface. It does not already implement any of the network or IPC behavior above.

## Evidence required before changing status

- Actual build commands and non-mocked target logs.
- Target process list and ownership of the final motor command.
- A trace linking one sensor update to its QNX decision and simulator action.
- Normal mission completion and fault response, with failed attempts retained.
- Clear separation of logic correctness, simulated vehicle behavior and observed timing.

No target evidence is bundled with the initial starter. Follow the official quick-start and API documentation listed in `SOURCES.md`; select installed package examples over generated guesses. HAM is deprecated in current QNX 8.0 documentation; inspect QPLMS availability or implement a small explicit supervisor instead of silently relying on HAM.
