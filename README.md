# LoadWise Rover

**Can a loaded forklift stop for a cart it can see only 45 cm away?** On the normal approach both tines contact the cart. Change one planner setting before the blind crossing and the QNX-governed rover waits, resumes and delivers the same 30 kg box. Run both recordings side by side, then decide whether the extra 3.80 seconds on an empty aisle are worth it. [Download Blind Corner Challenge](https://github.com/jeerun/loadwise-rover/raw/refs/heads/main/submission/Blind-Corner.html) · [Watch the 84-second field test](submission/Blind-Corner-Field-Test.mp4) · [Verify the eight runs](results/blind-corner/README.md)

**Would the loaded forklift stop in time for a crossing cart?** Watch the [18-second warehouse trial](submission/Aisle-Crossing.mp4), then [download the interactive crossing replay](https://github.com/jeerun/loadwise-rover/raw/refs/heads/main/submission/Aisle-Crossing.html). With a 1.50 m visibility limit, the rover yielded and finished the mission. At 0.15 m, QNX immediately reported insufficient stopping distance. Gazebo recorded the right tine touching the cart before the rover came to rest. Select **Late reveal → Physical contact** to inspect the named contact, commands and measured load position. [Experiment and reproduction](results/crossing/EXPERIMENT.md)

**Where would you put a 30 kg box if the rover had six seconds to deliver it?** Open [Rack Decision](submission/Rack-Decision.html) in desktop Chrome or Edge. Pick the rack and set a delivery budget. Read the measured fixed and adaptive QNX drives side by side, jump to the first turn intervention and export the evidence. In this three-block campaign the low and raised centered racks each docked within six simulation seconds on all three adaptive runs. The offset rack missed this budget in every governed run. [Download the standalone decision tool](https://github.com/jeerun/loadwise-rover/raw/refs/heads/main/submission/Rack-Decision.html)

**Watch the robot collect its load.** In a separate experiment, a counterbalanced rover slides two tines into a free pallet, lifts the same 30 kg cargo and carries it around a 90° turn. The free pallet rides on contact with the moving forks. Choose low or high lift and scrub the Gazebo poses. [Download the standalone pickup replay](https://github.com/jeerun/loadwise-rover/raw/refs/heads/main/submission/Forklift-Replay.html) · [Pickup film](submission/Forklift-Pickup.mp4) · [Forklift CAD and measured results](docs/FORKLIFT.md)

[![The fork carriage lifts a free pallet in the recorded high-lift run](submission/forklift-lift.gif)](submission/Forklift-Pickup.mp4)

**When should QNX take over a loaded rover entering a turn?** Predict what will happen, then play the same 30 kg delivery side by side. At a 2 ms physics step, changing the switch time across two control periods produced three outcomes. At 2.04 s the rover docked. At 2.06 s it crossed the docking line upright. At 2.08 s it rolled past 63°. Timing is measured from departure.

[Watch the English film](submission/LoadWise-Rover.mp4) · [Download the offline interactive replay](https://github.com/jeerun/loadwise-rover/raw/refs/heads/main/submission/Takeover-Replay.html) · [Open the four STEP assemblies](cad/step) · [Judge entry](submission/ENTRY.md)

![Recorded QNX takeover trials played on a shared simulation clock](submission/takeover-preview.gif)

Open the downloaded HTML in Chrome or Edge. It contains the three Gazebo recordings and needs no account, SDK or running server after download. Choose an outcome, reveal the runs, then click **2.06 s** to inspect the intervening case. In the source checkout, the same experience is at **/takeover**. A separate 1 ms host simulation reproduced the endpoint outcomes but the middle case rolled. [Native experiment and reproduction](results/takeover-native/README.md) · [Timestep sensitivity](results/takeover/sensitivity_1ms/sensitivity.json)

An engineer can select a declared payload, compare three policies on the same route, inspect a failure and export its evidence. To orbit the rover or scrub a physics step, start the console below and open **/robot**. The recorded 3D replay works from a clone with Python. Live wheel-torque missions use Gazebo, and native runs also use the QNX guest.

<img src="results/qnx_curved_replicates/payload-tradeoff.png" width="640" alt="Rear view of three equal-mass loads and nine paired QNX trials. Adaptive saves time with both centered loads. The offset result changes sign.">

## Start on Windows x64

Use an account with access to the private repository. In PowerShell, clone into a local directory outside cloud-sync folders. The default branch is `main`. The bootstrap builds a C++17 test executable, runs it and creates a project-local Python environment. [Detailed setup](docs/SETUP.md) · [Team onboarding](docs/TEAM_ONBOARDING.md)

```powershell
git clone https://github.com/jeerun/loadwise-rover.git
cd loadwise-rover
.\scripts\bootstrap.ps1
.\.venv\Scripts\python.exe runtime/build.py
```

For the portable demonstration, generate a new nine-case braking campaign and launch the local console. The CLI prints a unique output directory. Open the printed console address, select **Fault lab**, then choose that directory in the evidence library. Review the policy table, reduction attempts and replay. Record inspection and the finite planar mission work with the host tools above.

```powershell
.\.venv\Scripts\python.exe bench/run_campaign.py --seed 7 --cases 2
.\.venv\Scripts\python.exe operator_ui/server.py
```

For new wheel-torque simulations, stop the console with Ctrl+C, install the pinned physics environment, then relaunch. Under **Missions**, select **Gazebo / network governor**, a profile and **Turn and stop**. **Run three policies** starts fresh Gazebo/producer processes. Switch to **Producer loss** for a real termination and independent actuator expiry. **Download evidence .zip** preserves the run. **Reset view** returns to the default selections. [Operator guide](docs/OPERATOR.md) · [Demonstration sequence](docs/DEMO.md)

```powershell
.\sim\bootstrap_physics.ps1
.\.venv\Scripts\python.exe operator_ui/server.py
```

To inspect the QNX demonstration directly from a clone, run the first command below and open **Supervisor → Inspect native target sessions** in the console. To drive the guest yourself, the target owner starts the second command with the private configuration for their running guest, then selects **Run on QNX guest**. [Private configuration](docs/OPERATOR.md#launch-a-native-mission-from-the-dashboard) · [Real browser-launched mission](results/console_acceptance/native/launch.json) · [English demo and evidence](docs/DEMO.md)

```powershell
.\.venv\Scripts\python.exe scripts/check_demo.py
.\.venv\Scripts\python.exe operator_ui/server.py --native-config $ownerConfig
```

![Actual operator console showing a QNX-controlled route and the selected trajectory sample](results/console_acceptance/native/native-gazebo.png)

## What changed with the load

An independent clone of private main rebuilt all ten QNX executables, passed 4/4 docking and 15/15 fault checks on the guest, launched the browser and repeated the raised/centered adaptive mission in 5.98 simulated seconds. The checkout remained clean. The machine supplied its installed SDP and simulation tools. [Clean-clone results and commands](results/onboarding/native-candidate/README.md)

The loaded rover weighs 48 kg, including its 30 kg payload. Four wheel supports span 0.68 × 0.44 m. Each policy starts a fresh Gazebo simulation of the same flat straight, quarter turn and dock, with a 2 ms physics step. The table shows the first complete comparison with **QNX issuing the final command**. Times are simulated seconds after settling. Rollover means observed absolute roll or pitch reached 60°. [Source runs and packet audits](results/qnx_curved/report.md) · [Declared mechanical parameters](sim/profiles.json)

| 30 kg cargo | Fixed conservative | Adaptive | Nominal ablation |
|---|---:|---:|---|
| Low, centered | Docked in 6.60 s | Docked in 4.92 s | Docked in 4.18 s |
| Raised, centered | Docked in 6.60 s | Docked in 5.98 s | Rollover at 2.72 s |
| Raised, offset to the right | Docked in 6.66 s | Docked in 6.60 s | Rollover at 2.64 s |

Across three paired blocks, both governed policies docked on all 18 attempts. The median paired time saved by adaptation was **1.66 s low and 0.62 s raised/centered**. For the offset load it was 0.06 s faster twice and 0.08 s slower once. Every governed mission retained 20–48 command samples flagged infeasible. The smallest measured analytic margin across these 18 trials was 0.063 m. [All 22 outcomes, ranges and paired differences](results/qnx_curved_replicates/report.md)

When the QNX governor process was terminated mid-route, the host applied its own brake after the command lease expired. The rover stopped upright at 3.08 simulated seconds and the delivery remained incomplete. The host-only experiments separately include an earlier terminal-line crossing, a precision fix and reruns. [QNX loss trial](results/qnx_curved/raised_offset_adaptive_producer-loss/mission.json) · [Host-only network runs](results/gazebo_network/report.md) · [Independent 1 ms / 2 ms Gazebo tests](results/gazebo_route/report.md)

## How the command reaches a wheel

1. The simulation host advances Gazebo, measures body pose and velocity, and sends the declared profile, observations and nominal motion over the versioned LW2 UDP protocol.
2. A QNX receiver passes validated inputs over synchronous kernel IPC. The separate C++ governor wakes on a 20 ms monotonic timer pulse and owns final speed, signed curvature and acceleration. Each run identifies both guest processes and the deployed executable.
3. The host applies bounded steering and wheel torques. At every physics step it checks the command lease. An expired producer causes host-attributed finite braking. State sequence, command sequence and simulation tick correlate observations with decisions.
4. GuardianLab and the local console consume actual run records. Host monotonic, simulation and producer monotonic times stay separate. [Architecture](docs/ARCHITECTURE.md) · [LW2 wire and control contract](docs/ROUTE_NETWORK.md) · [Native proof instructions](docs/QNX_RUNTIME.md)

The native QNX and independent physics gates passed for these three declared rigid loads on this flat route. The original solver sensitivity failures and the two native test-harness discrepancies are retained. Reproduce the private host-only VM from the Windows runbook. Simulation and VM timings describe this installation. [Windows QNX setup](docs/QNX_VM_WINDOWS.md) · [QNX gate](docs/QNX_INTEGRATION_GATE.md) · [Physics gate](docs/PHYSICS_GATE.md) · [Judges’ brief](docs/JUDGES.md)

## Join the five-person team

| Role | First useful task | Start here |
|---|---|---|
| Mechanics | Review combined inertia, actual support contacts and sensitivity to contact compliance | [Mechanics and thresholds](docs/MECHANICS.md) |
| QNX | Own the guest session, Hello QNX, governor cases, after-receive hang test and target evidence | [QNX runtime](docs/QNX_RUNTIME.md) |
| Control | Review coupled turn/brake limits and infeasible samples on matched loads | [Control and route-network contract](docs/ROUTE_NETWORK.md) |
| Simulation | Repeat a wheel-torque mission at the smaller step and inspect contact gap, slip, roll and stopping | [Simulation fixtures](sim/README.md) |
| Integration / experiments | Reproduce a reduced failure, inspect packet timing, and export a correlated run | [GuardianLab rollover experiment](results/rollover_search/report.md) |

Use a personal clone and one branch and pull request per task. The integration owner reviews shared protocol and build changes. Continuing teammates can use the supplied teammate prompt with the current status and assigned issue. [Teammate prompt](CODEX_TEAMMATE_PROMPT.txt) · [Contribution workflow](CONTRIBUTING.md) · [Next actions](docs/NEXT_ACTIONS.md)

The original GuardianLab C++17 braking governor, its thirteen-input/five-output contract and historical campaign remain available. Development is private. Public release, video publication and competition submission require owner instruction. [Starter ABI](docs/STARTER_CONTRACT.md) · [MIT license](LICENSE) · [Asset provenance](docs/ASSETS.md) · [Official sources](docs/SOURCES.md)
