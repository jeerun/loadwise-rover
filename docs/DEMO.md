# Demonstrate LoadWise Rover

The private judge candidate runs **2:42** and includes English narration, burned-in captions and actual QNX guest and Gazebo records. The producing workstation holds `assets/local/loadwise-qnx-demo.mp4`. Teammates can reproduce it using the console and tracked scripts. [Video receipt and captions](../results/console_acceptance/native/video.json) · [Operator guide](OPERATOR.md) · [Local asset details](ASSETS.md) · [Judge description](JUDGES.md)

## Run the demonstration

1. Clone the private repository, run the host bootstrap, build the native host services, then install the optional pinned simulation environment using the Windows instructions. Review free disk space before the simulation install. Run the operator console and open its printed loopback address. [Launch commands](../README.md#start-on-windows-x64) · [Setup](SETUP.md)
2. Select **Missions → Gazebo / DART → Low / centered → Turn and stop → 2 ms**. Inspect the 30 kg cargo and 48 kg total mass. Run the three policies or open the matching saved record under `gazebo_route`. Switch to **Route** and scrub the cursor. The renderer uses actual wheel-driven body positions. [Low/centered run](../results/gazebo_route/low_centered__adaptive__2000/mission.json)
3. Change the profile to **Raised / centered**, keep the same step, and repeat. Select **Nominal ablation** to inspect the independently observed rollover. Compare adaptive and conservative docking times. Change to **Raised / offset** for the case where the direct simulation gave them the same time. [Complete timestep and policy table](../results/gazebo_route/report.md)
4. Select **Gazebo / network governor** for the integrated host path. Run a curved mission and inspect the source state, command sequence, speed, signed curvature and measured physical response in the export. In **Producer loss**, the fixture terminates its local producer while moving. Read the host-expiry result and final speed. In **Supervisor**, select a planner termination/rearm event to inspect the one-dimensional fault sequence. Keep the execution adapter label visible. [Packet capture and network commands](NETWORK_MISSION.md) · [Observed fault trial](../results/console_acceptance/network-browser.json)
5. Open **Fault lab**. With seed 7 and two additional samples, run the search and inspect the collision-reduction attempts. **Replay reduced case** executes each policy from the saved schedule. Then open **Gazebo rollover trials** to inspect the separate physical search: six grid trials, six speed reductions and an independent replay. The operator exports the scene or case, metrics and traces from the selected record. [Collision-replay acceptance](../results/console_acceptance/browser.json) · [Rollover-replay acceptance](../results/console_acceptance/rollover-browser.json)
6. Open **Supervisor → Inspect native target sessions → qnx_native/trial04**. Inspect Hello QNX and the after-receive timeout. Select its 1-D docking run, compare final clearance with the matching Windows source build, then open a QNX LW2 curved route to inspect speed, steering, policy outcome and packet sequence. The target owner can launch a fresh mission with **Run on QNX guest**. Other teammates can inspect the same saved native evidence from a normal checkout. [Native screen captures](../results/console_acceptance/native/browser.json) · [Browser-launched QNX mission](../results/console_acceptance/native/launch.json)
7. Select **Reset view** for the next operator. Each new execution writes a fresh directory. Previously saved failures remain selectable. Stop the console with Ctrl+C.

## Narrated candidate

| Time in candidate | Real screen and point to explain |
|---|---|
| 0:00–0:27 | Inspect the low, raised and offset profiles. The robot, cargo mass and route stay the same. |
| 0:27–0:46 | Follow the recorded wheel-driven trajectory, then show nominal roll on the raised load. |
| 0:46–1:06 | Scrub commanded and actual speed. Show completed mission times for the two governed policies. |
| 1:06–1:23 | Show the QNX 8.0.0 guest identity, Hello output and 101 ms after-receive timeout on that guest. |
| 1:23–1:43 | Inspect the QNX one-dimensional dock, then the native raised/centered curved mission. This first-block Gazebo run docked in 5.98 simulated seconds. |
| 1:43–1:50 | Observe the native producer-loss trace. Host expiry began 77 ms after the stop request and the wheels braked. |
| 1:50–2:20 | Inspect the seeded campaign, the delayed-command collision and each attempted reduction. |
| 2:20–2:30 | Run the reduced scenario and inspect the fresh three-policy outcomes. |
| 2:30–2:42 | Export the native Gazebo trace, correlated receipt and binary identity. |

The direct simulation in the opening minute uses synchronous steps. The later QNX scene uses separately paced UDP state and command traffic. For discussion after the clip, the three native blocks yielded median paired savings of 1.66 s for the low load and 0.62 s for the raised, centered load. The offset load saw adaptive run 0.08 s slower in one block. [Repeated native runs](../results/qnx_curved_replicates/report.md) · [Target-owner procedure](QNX_RUNTIME.md)

## Release preparation

| Item | Current evidence or remaining action |
|---|---|
| Project description and category | Draft targets Robotics & Medical. Review the measured claims with the complete machine-readable runs. [Description](JUDGES.md) |
| Reproducible source and license | Private repository, project MIT license and third-party dependency records. Owner reviews the release commit and grants public-visibility instruction. [Attribution](ASSETS.md) |
| Native QNX evidence | QNX 8.0.0 x86_64 guest, GCC 12.2.0 cross-build, guest binary verification, IPC timeout and physically correlated LW1/LW2 loops. [Guest proof](../results/qnx_native/trial04/proof.json) · [Native curved campaign](../results/qnx_curved/report.md) |
| Video | Private 162 s candidate. Full video/audio decode verified and browser frames reviewed. Owner reviews editorial content and rights, checks the final cut on a second device, and authorizes any public upload. [Candidate manifest](../results/console_acceptance/native/video.json) |
| Schedule | Proposed owner review by December 10 and release-candidate freeze by December 12 at 19:00 UTC, leaving a 72-hour buffer. The official deadline verified on November 23 is December 15, 2026 at 19:00 UTC (14:00 EST, 12:00 MST), or December 16 at 02:00 in Thailand. |

The organizer requests a public repository with a detectable open-source license, complete build/run instructions, the target and toolchain details, a description, evidence of QNX use and a public YouTube demonstration under three minutes. A team representative submits on behalf of the team. The project owner controls the public repository, upload and final submission. [Event submission requirements](https://qnx.devpost.com/) · [Official rules](https://qnx.devpost.com/rules)
