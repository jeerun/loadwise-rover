# LoadWise Rover

**ถ้าของหนักเท่าเดิม แต่วางสูงขึ้นหรือเยื้องไปด้านข้าง รถยังเลี้ยวและจอดได้ทันไหม?** LoadWise Rover ให้ทีมวิศวกรเลือกตำแหน่งของบรรทุกที่รู้แน่นอน แล้วเปรียบเทียบนโยบายควบคุมกับรถและเส้นทางเดิม ตัวอย่างในโครงการใช้ของ 30 กก. เมื่อยกของสูงขึ้น จุดศูนย์มวลรวมของรถเพิ่มจาก 0.284 เป็น 0.671 ม. ผู้ใช้ดูได้ทั้งเวลาทำภารกิจ การชะลอก่อนเลี้ยว การคว่ำ และกรณีที่ไปไม่ถึงจุดจอด จากนั้นใช้ GuardianLab ลดเงื่อนไขของกรณีที่ล้มเหลวและเล่นซ้ำได้

**QNX OS 8.0 บน VirtualBox เป็นผู้สั่งรถ** ทุกเที่ยวในชุดทดสอบหลัก โปรเซสบน QNX เลือกความเร็ว ความโค้งและความเร่ง ส่วน Gazebo บน Windows รับคำสั่งแล้วจำลองแรงบิดที่ล้อ เมื่อหยุดโปรเซส QNX ขณะที่รถยังวิ่ง ฝั่ง Windows ตรวจพบว่าคำสั่งหมดอายุและเบรกรถจนหยุด หลักฐานแต่ละเที่ยวมีผลลัพธ์รถ หมายเลขโปรเซส แพ็กเก็ต และไฟล์คำสั่งที่ตรวจสอบย้อนกลับได้ [ผลการขับจริงในซิม](results/qnx_curved/report.md) · [ผลทดสอบบน QNX](results/qnx_native/trial04/proof.json)

**English summary.** LoadWise Rover helps an engineer evaluate a changed cargo rack before committing to a motion policy. It compares a nominal ablation, a single conservative envelope for every admitted load, and an adaptive governor using the selected rigid profile. GuardianLab searches for failure, reduces the triggering conditions, replays the case and exports evidence. The project targets the Robotics & Medical category of the QNX Global Hackathon.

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

To inspect the QNX demonstration directly from a clone, run the first command below and open **Supervisor → Inspect native target sessions** in the console. To drive the guest yourself, the target owner starts the second command with the private configuration for their running guest, then selects **Run on QNX guest**. [Private configuration](docs/OPERATOR.md#launch-a-native-mission-from-the-dashboard) · [Real browser-launched mission](results/console_acceptance/native/launch.json) · [2:41 English demo and evidence](docs/DEMO.md)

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
