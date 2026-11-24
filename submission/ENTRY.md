# LoadWise Rover

**Video for review:** [Core Trials, 166 seconds](Core-Trials.mp4) · [English captions](Core-Trials.srt) · [Shot list and evidence](../results/core-film/README.md). At 0:30 the captured target shell runs native code. At 1:30 the host brakes during a recorded interruption of the native command producer. Owner publication and the final YouTube URL are pending.

**Flat-route experiment.** Open **4-wheel Cargo Rover → Compare loads**, choose the raised, offset rack and inspect the turn. The same rigid 30 kg load takes different times to dock depending on placement. The measured benefit of adaptation ranges from more than a second for the low rack to a mixed result across three offset pairs. Every export includes the native command and simulated trajectory identifiers. [Open the comparison](LoadWise-Rover.html#cargo/loads) · [New native confirmation](../results/native-recheck-20261124/route01/report.md) · [Independent stability experiment](../results/rollover_validation/report.md)

[Open the single page](LoadWise-Rover.html). The four-wheel cargo rover opens first with **Drive** and **QNX replay**. The two-wheel scout and the recorded [QNX results](LoadWise-Rover.html#qnx-results) are the other two tabs.

[Drive the yard](Drive-3D.html) for a hands-on introduction to the load, slope and crossing decisions. Then open the [native chicane experiment](Chicane-Challenge.html) to follow the 80 ms command-to-wheel delay, recorded vehicle motion and first solver contact.

[Compare ascent and descent](Grade-Drive.html) to see the same QNX executable reverse the direction of axle travel as the grade changes. The cargo and controller settings stay fixed.

The traveling suspension demonstrator carries a rigid 30 kg load down a fixed 7% grade. Watch the front axle extend and the rear axle retract as the load platform stays nearly level on the straight face. QNX issued the displacement references in the native pair of trials. [Replay the descent](Downhill-Drive.html) · [Open the mechanical assembly](../cad/leveling/README.md)

[Open the small scout and measured pick-and-place experiment](Scout-Transfer.html#pick-place) · [Watch the current English field report](LoadWise-Field-Report.mp4) · [Inspect the crossing comparison](Crossing-Timing.html) · [Inspect the adjustable-axle bench](Suspension-Lab.html). Native QNX drive receipts, host-only floor and suspension trials, and synthetic tabletop data each identify their own execution environment.

The RTX 5080 also proposed steering during a short, independently recorded Isaac Sim trial. Its CUDA planner evaluated 65 arcs per request. Native QNX command #87 approved 0.80 m/s and reduced the proposed curvature. The workstation applied the approved command through finite wheel torque. The archived run stopped early after a missed planner deadline. [Native approval and physical observation](../results/gpu-proposal/audit.json) · [Recorded turn from the full Gazebo missions](../results/replay-cameras/motion/QNX-Turn.mp4)

**Tagline**

One cargo rack, three outcomes. Replay the control tick that changes a delivery on a QNX-governed rover.

**Category**

Robotics & Medical

**Development during the submission period.** The team started with the supplied MIT-licensed GuardianLab braking governor, a one-dimensional plant and historical host experiment records. Work recorded from November 23 onward added native QNX 8.0 execution and IPC, the versioned route protocol, finite Gazebo wheel actuation, matched payload trials, real process and guest faults, pose-based replay and this operator workflow. Development used AI-assisted implementation and debugging. The tracked code, run receipts and source attributions are available for team review. [Original kickoff](../docs/kickoff.json) · [Native implementation and receipts](../results/native-recheck-20261124/README.md) · [Assets and attribution](../docs/ASSETS.md)

## The problem

A delivery operator moves a 30 kg box from the deck to a higher rack. The inventory system still reports 30 kg, yet a fast turn can now lift the wheels. A controls engineer needs to decide which route speed to approve and explain that decision to the people changing the rack.

People who drive loaded trucks die this way. In the 1991–1992 U.S. census of fatal occupational injuries the largest class of forklift deaths was an overturned truck: 41 of 170. From 2011 to 2017 forklifts were involved in 614 worker deaths in the United States, and in 9,050 injuries with days away from work in 2017 alone. Driverless trucks and mobile robots now take over this work. The International Federation of Robotics counts 117,500 professional service robots sold for transportation and logistics in 2025, and ISO 3691-4 sets safety requirements for driverless industrial trucks. Those figures describe trucks driven by people. No tip-over rate for driverless trucks was found. [Sources and their limits](../docs/SOURCES.md#who-this-is-for--checked-2026-11-23)

A robot cannot be tested with every load it will carry. LoadWise is the part that knows the declared load and bounds speed, steering and braking for it, on a schedule that other software cannot delay. That last requirement is why it runs on QNX: the decision has a deadline, a missed deadline has to end in a bounded stop, and the planner that asks for motion must not be able to stall the process that limits it.

## What we built

LoadWise Rover lets the engineer select a known rigid payload, inspect its geometry and run a delivery. The same virtual rover follows a straight, a quarter turn and a final docking segment. The operator can compare a nominal ablation, a conservative policy valid for all three admitted loads and an adaptive policy for the selected rack. GuardianLab preserves failures, reduces their triggering conditions, replays them and exports the evidence.

In the three-dimensional replay, the blue chassis, four wheels and cargo follow Gazebo's measured poses. The team also supplies four editable STEP assemblies, including the empty rover used for calibration. The 30 kg box center moves from 0.34 m to 0.96 m above the floor. The offset configuration shifts the box 0.13 m to the right.

The team extended the supplied GuardianLab C++17 braking baseline with native QNX services, Gazebo wheel dynamics, profile-aware control, CAD export and an operator console. Codex assisted implementation, experiments and documentation. The motion decisions come from the declared control equations.

## Try the decision yourself

**The blind crossing.** The same loaded forklift approaches a moving cart twice with a 45 cm visibility limit. The normal approach contacts the cart. A map-based request limits the speed to 0.40 m/s before the crossing. On that trip the forklift comes to rest, keeps the pallet raised, waits for five fresh clear observations and docks in 26.42 s. With the cart parked the same change costs 3.80 s. Four native and four finer-step host trials bound the claim to this fixture. [84-second field test](Blind-Corner-Field-Test.mp4) · [Offline challenge](Blind-Corner.html) · [Measured limits](../results/blind-corner/README.md)

In [Aisle Crossing](Aisle-Crossing.html), compare three QNX-governed trips with the raised free pallet. The parked-cart reference docked at 19.52 s. With early visibility, the rover stopped, kept a minimum sampled fork/load-to-cart footprint gap of 217 mm and docked at 23.46 s. With late visibility, QNX reported an infeasible stop at 10.46 s. Its command reached the wheel controller at 10.54 s, and the Gazebo contact sensor reported contact between the right tine and the cart body at 10.646 s. This third trip remains a recorded failure. The host models visibility from Gazebo poses and the selected range limit. [Recorded evidence](../results/crossing/EXPERIMENT.md) · [Narrated clip](Aisle-Crossing.mp4)

Set a delivery budget in [Rack Decision](Rack-Decision.html) and choose where to place the 30 kg cargo. At 6.00 simulation seconds, adaptive control met the budget in all three low and all three raised-centered trials. Neither policy met it on any raised-offset trial. Change the budget to 5.99 seconds: one raised-centered adaptive drive now misses. Export the selected pair to inspect its evidence. These counts come from recorded missions on one route. [Paired runs](../results/qnx_curved_replicates/report.md)

The [forklift experiment](Forklift-Replay.html) shows how the rover receives a load. Two tines enter the pockets of a free, 3 kg pallet carrying a secured 30 kg box. A force-limited carriage lifts it before the QNX-governed drive. The low and high trials both completed a 90° turn and docked. The complete sequence took 17.36 and 19.52 simulated seconds respectively. The loaded counterbalanced model weighs 89 kg and has its own evidence. [Measured pickup and CAD](../docs/FORKLIFT.md) · [Supplemental clip](Forklift-Pickup.mp4)

Open the [interactive replay](Takeover-Replay.html) in a desktop browser. Predict which rover will dock. Both start with the same 30 kg raised, offset load, route, physics settings and nominal commands. Reveal the outcome, then select the intervening trial. During six independent runs the native QNX controller answered 2,976 logged requests for speed and steering. Nine simulated link poses matched through the first intervention.

| Adaptive control starts | What Gazebo measured at the 2 ms physics step |
|---|---|
| 2.04 s | Docked at 5.78 s with 37.3 mm clearance. |
| 2.06 s | Still upright at 5.70 s, crossed the virtual line at 0.101 m/s. The center was 0.46 mm past it at that sample. |
| 2.08 s | Reached 63.02° roll at 3.34 s. |

Each result repeated on QNX. In a separate host-controller check with a 1 ms physics step, the first rover still docked and the last still rolled. The middle case now rolled to 62.88°. The engineer can use these witnesses to identify a rack and turn that need physical testing. The switch times apply to this experiment.

The comparison advances Gazebo after receiving native C++ decisions over a persistent SSH session. The regular networked delivery below uses independent QNX processes, timer pulses, packet freshness checks and a host command lease. [Native matched trials](../results/takeover-native/README.md) · [Secondary physics check](../results/takeover/sensitivity_1ms/sensitivity.json)

## Where QNX matters

Two native processes separate incoming observations from the final motion decision. Neutrino message passing carries validated state. A 20 ms monotonic timer pulse wakes the governor, which issues speed, signed curvature and longitudinal acceleration. The Windows host applies finite actuator torque and checks the command lease on every 2 ms Gazebo step. The host can brake even if the whole command-producing guest freezes.

The controller runs on QNX OS 8.0.0 x86-64 in VirtualBox 7.2.22. The Windows x64 build uses QNX SDP 8.0.6 and q++ / GCC 12.2.0. A QNX server deliberately stalled after receiving a request. Its reply-blocked client returned ETIMEDOUT in 101 guest milliseconds. Terminating the moving native governor in a separate route run triggered independent host expiry after 77.23 ms. The robot stopped upright and missed the delivery.

## Evidence of QNX use

Reviewers can verify the QNX connection in seven places.

- **QNX-specific code.** `runtime/governord.cpp` creates its channel with `ChannelCreate` and connects with `ConnectAttach`. It passes state with `MsgSend`, `MsgReceive` and `MsgReply`. It arms a 20 ms `CLOCK_MONOTONIC` timer with `SIGEV_PULSE_INIT`, `timer_create` and `timer_settime`, bounds blocking with `TimerTimeout`, requests `SCHED_RR` through `sched_setscheduler` and supervises its receiver with `waitpid`. `runtime/reply_probe.cpp` stalls a server after receive to measure the timeout.
- **Toolchain and build.** `runtime/build.py --qnx-target gcc_ntox86_64` calls q++ / GCC 12.2.0 from the QNX SDP with `-Vgcc_ntox86_64 -D_QNX_SOURCE`. The compiler transcript bound to the native proof is `results/qnx_crossbuild/native-check-fix/compiler.txt`.
- **Target image.** `docs/QNX_VM_WINDOWS.md` generates the x86_64 guest with `mkqnximage --type=vbox --arch=x86_64`.
- **Output on QNX 8.0.0.** `results/robot_motion/target-screen.json` holds the guest terminal capture. `results/qnx_native/trial04/proof.json` holds the 26-step native proof: 195 checks, the 101 ms ETIMEDOUT, 4 docking checks and 15 fault checks.
- **Two-wheel scout.** `runtime/scout_balance.cpp` forks an intake and a governor. They exchange each sample with `MsgSend`, `MsgReceive` and `MsgReply` under a 100 ms `TimerTimeout`. `results/scout-native/audit.json` records four loaded-fall trials in which the guest issued all 11,600 wheel torque and lever commands. Each equals the host law bit for bit. A stalled governor gave `ETIMEDOUT` after 100 to 109 ms and a zero-torque line. `results/scout-arm/audit.json` records eight more trials with guide members on the scout's hands, four of them forward falls: 23,200 commands, each equal to the host law. `results/scout-balanced/audit.json` records fourteen more on a scout with two balance weights, six of them on the whole transfer course, pick, carry and place: 46,300 commands, each equal to the host law. In the two with an 8 g specimen the scout let go beyond the receiving support.
- **Resource manager, system log and timer.** `runtime/scout_statusd.cpp` attaches `/dev/loadwise/scout` with `resmgr_attach`. Its `io_read` returns text and its `io_devctl` returns one binary report. The governor publishes through `shm_open` and a sequence counter in `include/loadwise/scout_status.hpp` and logs with `slog2f`. `scout_balance --period-us 10000 --high-resolution` releases each period from a timer whose tolerance is set below the tick with `TIMER_TOLERANCE`. `results/scout-interference/audit.json` holds 21 registered runs on the guest: 55,197 replies equal to their recording, 59,430,035 status reads without a torn copy, and `ETIMEDOUT` after 101 to 103 ms when the governor was made to stall. It also records one failed expectation and the limits of the virtual machine.
- **Image, startup and privileges.** `runtime/image/system_files.custom` and `runtime/image/post_start.custom` are `mkqnximage` snippets: the first installs the three executables, the second starts `scout_statusd -U 730:730` at the end of system startup. `results/scout-boot/audit.json` records a second guest in which the device existed 4.5 s after boot. `scout_balance -U` calls `procmgr_ability` to deny and lock every ability and then `setuid`: both governor processes ran as user 731 and all 2,900 replies equal the recording. The same folder records that an image built with `--secpol=open` did not finish booting on this virtual machine, so no security policy is enforced.

The [single page](LoadWise-Rover.html#qnx-results) shows the same evidence with line numbers and digests. Its scout tab opens on eleven recordings with guided hands commanded by QNX, eight falls and three whole transfers, and keeps four host-controlled drives without hands in a second view. The scout's hand and hinge servos stay on the host.

## What the engineer learns

On the identical raised-offset rack and route shown in the film, the nominal policy reached 61.19° of roll in 2.64 simulated seconds. Adaptive docked upright in 6.56 s. Across the separate three-block comparison, the adaptive and fixed policies each completed all nine missions. Adaptive saved a median 1.66 s for the low rack and 0.62 s for the raised, centered rack. For the raised, offset rack it saved 0.06 s twice and cost 0.08 s once. An engineer seeking faster deliveries has a measured reason to favor a centered rack on this route.

The comparison covers three known rigid loads, one flat route and this contact model. Governed trials retained 20–48 infeasible command samples each. Physical rollover, wheel separation and mission completion were measured independently. Hardware performance, arbitrary cargo, slopes and patient transport are outside the validation.

## Try it

From the extracted source directory, Python can verify the native evidence and serve recorded 3D playback. Open the printed local address with the path `/robot`, select either raised-offset run and scrub to the turn. The full build instructions cover a fresh host simulation and a new QNX mission.

```text
python scripts/check_demo.py
python operator_ui/server.py
```

[Sub-three-minute demonstration](LoadWise-Rover.mp4) · [Native build, boot and run](../docs/QNX_VM_WINDOWS.md) · [Windows setup](../docs/SETUP.md) · [Captured guest output](../results/robot_motion/target-screen.json) · [Identical-world comparison](../results/robot_motion/README.md) · [Paired results](../results/qnx_curved_replicates/report.md) · [Physical failure search and replay](../results/rollover_replay/report.md) · [License](../LICENSE)
