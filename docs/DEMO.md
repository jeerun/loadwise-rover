# Demonstrate LoadWise Rover

The private rehearsal runs for 2 minutes 28 seconds and shows actual Windows host experiments. It ends with the evidence still needed from QNX. The downloadable operator archives and the reproducible recording procedure are available to teammates independently of the MP4. [Operator guide and recording recipe](OPERATOR.md) · [Local asset receipt](ASSETS.md) · [Proposed judge description](JUDGES.md)

## Run the demonstration

1. Clone the private repository, run the host bootstrap, build the native host services, then install the optional pinned simulation environment using the Windows instructions. Review free disk space before the simulation install. Run the operator console and open its printed loopback address. [Launch commands](../README.md#start-on-windows-x64) · [Setup](SETUP.md)
2. Select **Missions → Gazebo / DART → Low / centered → Turn and stop → 2 ms**. Inspect the 30 kg cargo and 48 kg total mass. Run the three policies or open the matching saved record under `gazebo_route`. Switch to **Route** and scrub the cursor. The renderer uses actual wheel-driven body positions. [Low/centered run](../results/gazebo_route/low_centered__adaptive__2000/mission.json)
3. Change the profile to **Raised / centered**, keep the same step, and repeat. Select **Nominal ablation** to inspect the independently observed rollover. Compare adaptive and conservative docking times. Change to **Raised / offset** for the case where the direct simulation gave them the same time. [Complete timestep and policy table](../results/gazebo_route/report.md)
4. Select **Gazebo / network governor** for the integrated host path. Run a curved mission and inspect the source state, command sequence, speed, signed curvature and measured physical response in the export. In **Producer loss**, the fixture terminates its local producer while moving. Read the host-expiry result and final speed. In **Supervisor**, select a planner termination/rearm event to inspect the one-dimensional fault sequence. Keep the execution adapter label visible. [Packet capture and network commands](NETWORK_MISSION.md) · [Observed fault trial](../results/console_acceptance/network-browser.json)
5. Open **Fault lab**. With seed 7 and two additional samples, run the search and inspect the collision-reduction attempts. **Replay reduced case** executes each policy from the saved schedule. Then open **Gazebo rollover trials** to inspect the separate physical search: six grid trials, six speed reductions and an independent replay. The operator exports the scene or case, metrics and traces from the selected record. [Collision-replay acceptance](../results/console_acceptance/browser.json) · [Rollover-replay acceptance](../results/console_acceptance/rollover-browser.json)
6. Select **Reset view** for the next operator. Each new execution writes a fresh directory. Previously saved failures remain selectable. Stop the console with Ctrl+C.

## Narrated rehearsal and final cut

| Time in current rehearsal | Real screen and point to explain |
|---|---|
| 0:00–0:27 | Inspect the low, raised and offset profiles. The robot, cargo mass and route stay the same. |
| 0:27–0:46 | Follow the recorded wheel-driven trajectory, then show nominal roll on the raised load. |
| 0:46–1:06 | Scrub commanded and actual speed. Show completed mission times for the two governed policies. |
| 1:06–1:36 | Follow state/command sequences through planner termination, explicit rearm and independent host expiry. |
| 1:36–2:06 | Run the one-dimensional campaign and inspect the attempted changes to a delayed-command collision. |
| 2:06–2:16 | Run the reduced scenario and inspect the fresh three-policy outcomes. |
| 2:16–2:28 | Export the physical evidence and state the pending QNX milestone. |

For the planned approximately 2:40 final cut, replace part of the host-supervision section with the actual guest identity, target binary execution and a correlated command that produces finite motion. Include a captured native after-receive timeout or an actual producer-loss observation with its measured response. Leave enough time to show the failed case and a measured tradeoff. Capture these shots after the native gate passes. [Single target-owner procedure](QNX_RUNTIME.md)

## Release preparation

| Item | Current evidence or remaining action |
|---|---|
| Project description and category | Draft targets Robotics & Medical. Review the measured claims with the complete machine-readable runs. [Description](JUDGES.md) |
| Reproducible source and license | Private repository, project MIT license and third-party dependency records. Owner reviews the release commit and grants public-visibility instruction. [Attribution](ASSETS.md) |
| Native QNX evidence | Record actual QNX OS/image/architecture, installed target compiler variant, binary hash, working guest commands, IPC timeout and correlated physics trace. [Integration gate](QNX_INTEGRATION_GATE.md) |
| Video | Private 148 s rehearsal. Replace the pending-target section with native evidence, review rights and check the final cut on a second device. Publication and submission await owner instruction. [Rehearsal manifest](../results/console_acceptance/rehearsal.json) |
| Schedule | Proposed owner review by December 10 and release-candidate freeze by December 12 at 19:00 UTC, leaving a 72-hour buffer. The official deadline verified on November 23 is December 15, 2026 at 19:00 UTC (14:00 EST, 12:00 MST), or December 16 at 02:00 in Thailand. |

The organizer requests a public repository with a detectable open-source license, complete build/run instructions, the target and toolchain details, a description, evidence of QNX use and a public YouTube demonstration under three minutes. A team representative submits on behalf of the team. The project owner controls the public repository, upload and final submission. [Event submission requirements](https://qnx.devpost.com/) · [Official rules](https://qnx.devpost.com/rules)
