# Demonstrate LoadWise Rover

**Interactive factory demonstration.** Open the [compact scout replay](../submission/Scout-Transfer.html) and follow its inspection and return through a 320 mm opening. Show how far the body tilts, then compare front or back fall recovery against wheel-only control. Open **Pick & place** to see the 2 g specimen lift, transfer and release on fixed supports. Read the measured wheel rates while the commanded travel speed still reads zero. Use the [native factory desk](../submission/Simulation-Desk.html) to show the QNX decision and the actual wheel contact in the late run. For hands-on practice, open the [driving yard](../submission/Drive-3D.html), start a delivery and compare decisions as the first picker approaches.

Start the [playable Transfer Yard](../submission/Drive-3D.html) in Chrome or Edge. Orbit around the loaded truck, start the automated delivery and switch to Cockpit as the first worker crosses. Watch the second worker change direction. Press **Take control** for the same yard, use WASD to drive, and hold Space to brake. Switch to [Chicane Challenge](../submission/Chicane-Challenge.html) to compare the measured wheel contact under native QNX steering. The browser's pedestrian observation and vehicle model run locally.

Open [Uphill and downhill](../submission/Grade-Drive.html) and compare the axle signs at the same road station. The film uses both original pose histories. For the downhill detail, start [Downhill Drive](../submission/Downhill-Drive.html) and match the vehicles near the center of the slope. Check front and rear stroke, then jump to the dock. Switch to the original approach to inspect the retained overshoot. The [mid-grade STEP assembly](../cad/leveling/mid-grade.step) uses an actual host-run pose.

**Current judging cut.** Play [LoadWise-Field-Report.mp4](../submission/LoadWise-Field-Report.mp4). Open [Crossing Timing](../submission/Crossing-Timing.html) to see the later cart reverse the outcome, or scrub the [suspension bench](../submission/Suspension-Lab.html) to inspect the front axle extending beneath the load. Both recordings identify their controller and clock. The [review sheet](../submission/REVIEW.md) is for a teammate on a second computer.

**Earlier blind-corner cut.** Play the [84-second blind-corner field test](../submission/Blind-Corner-Field-Test.mp4), or open [Blind Corner Challenge](../submission/Blind-Corner.html) offline. Choose a policy before revealing both native trips. At 11.036 s both tines of the unrestricted rover contact the cart. At 11.36 s the limited rover is stationary by the experiment threshold. Move forward to 14.04 s to see the rearmed vehicle move again. Switch to **Route** and follow it to the dock. The clear-aisle pair measures the 3.80 s throughput cost. [Replay and sensitivity evidence](../results/blind-corner/README.md)

Open [Aisle Crossing](../submission/Aisle-Crossing.html) for an 89 kg loaded-forklift mission. Select **Yield → Stopped** and compare the pallet and cart gap with **Late reveal → Physical contact**. The contact event has its own solver timestamp between two of the 50 Hz pose samples. The shorter [crossing film](../submission/Aisle-Crossing.mp4) can be played offline alongside the 173-second submission candidate.

For the operator decision, open [Rack Decision](../submission/Rack-Decision.html). Select raised/centered and change the budget from 6.00 to 5.99 s. Open block 2 to inspect the drive that missed the tighter budget. Then switch to raised/offset, block 3 and compare finish times. For the loading demonstration open [Pallet pickup](../submission/Forklift-Replay.html), select high lift, pause as the tines clear the deck and jump to the turn. [Pickup measurements](FORKLIFT.md)

Open [Takeover-Replay.html](../submission/Takeover-Replay.html) locally, select a prediction, then reveal the drives. Scrub from a common simulation clock. Click **2.06 s** to switch the right vehicle to the intervening measured trial. The left and right starting conditions match through the first controller switch. Each vehicle holds its own last physics sample when its trial ends.

The 2:53 English judging film opens with the same question, then shows the live QNX terminal, the standard networked delivery and a comparison across three racks. The gap between the early docking and late rollover is 40 ms of *switch timing*. The intermediate result changes when we halve the physics step. [Film](../submission/LoadWise-Rover.mp4) · [Inputs and sensitivity](../submission/ENTRY.md#try-the-decision-yourself) · [Media receipt](../submission/LoadWise-Rover.json)


## Run the demonstration

1. Clone the private repository, run the host bootstrap, build the native host services, then install the optional pinned simulation environment using the Windows instructions. Review free disk space before the simulation install. Run the operator console and open its printed loopback address. [Launch commands](../README.md#start-on-windows-x64) · [Setup](SETUP.md)
2. Select **Missions → Gazebo / network governor → Low / centered → Turn and stop**. Choose the QNX 8.0.0 record from `qnx_curved` in the evidence library. Inspect the 30 kg cargo and 48 kg total mass. Switch to **Route** and scrub the recorded wheel-driven body positions. [Low/centered native run](../results/qnx_curved/low_centered_adaptive_mission/mission.json)
3. Open the corresponding `qnx_curved` record for **Raised / centered**. Select **Nominal ablation** to inspect its physical rollover. Compare its companion adaptive and conservative dockings. In the repeated-block comparison, inspect **Raised / offset** and the sign reversal. [First-block matrix](../results/qnx_curved/report.md) · [All nine paired differences](../results/qnx_curved_replicates/payload-tradeoff.png)
4. Select the QNX **Producer loss** record. Inspect sequence, speed, host expiry and finite braking at each sample. In **Supervisor**, select a planner termination or rearm event in the native one-dimensional fault sequence. The separate **Run three host policies** button launches local loopback producers for a Windows or Linux host comparison. [Native termination](../results/qnx_curved/raised_offset_adaptive_producer-loss/native.json) · [Wire protocol and physical response](NETWORK_MISSION.md)
5. Open **Fault lab**. With seed 7 and two additional samples, run the search and inspect the collision-reduction attempts. **Replay reduced case** executes each policy from the saved schedule. Then open **Gazebo rollover trials** to inspect the separate physical search: six grid trials, six speed reductions and an independent replay. The operator exports the scene or case, metrics and traces from the selected record. [Collision-replay acceptance](../results/console_acceptance/browser.json) · [Rollover-replay acceptance](../results/console_acceptance/rollover-browser.json)
6. Open **Supervisor → Inspect native target sessions → qnx_native/trial04**. Inspect Hello QNX and the after-receive timeout. Select its 1-D docking run, compare final clearance with the matching Windows source build, then open a QNX LW2 curved route to inspect speed, steering, policy outcome and packet sequence. The target owner can launch a fresh mission with **Run on QNX guest**. Other teammates can inspect the same saved native evidence from a normal checkout. [Native screen captures](../results/console_acceptance/native/browser.json) · [Browser-launched QNX mission](../results/console_acceptance/native/launch.json)
7. Select **Reset view** for the next operator. Each new execution writes a fresh directory. Previously saved failures remain selectable. Stop the console with Ctrl+C.

## Earlier trace-led rehearsal (2:41)

| Time in candidate | Real screen and point to explain |
|---|---|
| 0:00–0:20 | Ask whether the same rover can deliver the same 30 kg after the rack changes. Inspect the three geometries at equal scale, including the combined centers of mass. |
| 0:20–0:37 | Show the QNX guest, then follow the actual low/centered QNX-controlled turn in the Windows Gazebo plant. |
| 0:37–0:56 | At 2.72 s the raised/centered nominal ablation rolls over. Its adaptive and fixed companion missions dock at 5.98 s and 6.60 s. |
| 0:56–1:18 | Read all nine paired deltas. Median adaptive savings were 1.66 s on the low load and 0.62 s on the raised, centered load. Point out the offset block where adaptive was 0.08 s slower. |
| 1:18–1:36 | Inspect the 20–48 INFEASIBLE samples retained in each of the 18 completed missions, then the native 101 ms after-receive timeout. |
| 1:36–1:55 | Compare the source-matched QNX and Windows straight-line docks. The separate moving QNX producer-loss run shows host expiry and finite braking. |
| 1:55–2:23 | Inspect the GuardianLab search, delayed-command collision and attempted reductions on the host. |
| 2:23–2:41 | Execute the reduced scenario and export the native curved-route records with their shared guest proof. |

Every load comparison in this cut comes from the same deployed QNX route governor and passed suite. The geometry and all nine paired differences are crops of the checked-in scientific figure. Three full blocks produced 18 governed dockings. The sample-level infeasibility flags, geometric support estimates and observed physical outcomes remain separately recorded. [Source figure](../results/qnx_curved_replicates/payload-tradeoff.png) · [Repeated native runs](../results/qnx_curved_replicates/report.md) · [Target-owner procedure](QNX_RUNTIME.md)

## Release preparation

| Item | Current evidence or remaining action |
|---|---|
| Project description and category | Draft targets Robotics & Medical. Review the measured claims with the complete machine-readable runs. [Description](JUDGES.md) |
| Reproducible source and license | Private repository, project MIT license and third-party dependency records. Owner reviews the release commit and grants public-visibility instruction. [Attribution](ASSETS.md) |
| Native QNX evidence | QNX 8.0.0 x86_64 guest, GCC 12.2.0 cross-build, guest binary verification, IPC timeout and physically correlated LW1/LW2 loops. [Guest proof](../results/qnx_native/trial04/proof.json) · [Native curved campaign](../results/qnx_curved/report.md) |
| Video | English paired-takeover candidate. Full video/audio decode verified and browser frames reviewed. Owner reviews editorial content and rights, checks the final cut on a second device, and authorizes any public upload. [Submission media receipt](../submission/LoadWise-Rover.json) |
| Schedule | Proposed owner review by December 10 and release-candidate freeze by December 12 at 19:00 UTC, leaving a 72-hour buffer. The official deadline verified on November 23 is December 15, 2026 at 19:00 UTC (14:00 EST, 12:00 MST), or December 16 at 02:00 in Thailand. |

The organizer requests a public repository with a detectable open-source license, complete build/run instructions, the target and toolchain details, a description, evidence of QNX use and a public YouTube demonstration under three minutes. A team representative submits on behalf of the team. The project owner controls the public repository, upload and final submission. [Event submission requirements](https://qnx.devpost.com/) · [Official rules](https://qnx.devpost.com/rules)
