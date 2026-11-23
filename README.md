# LoadWise Rover

**ถ้าของหนักเท่าเดิม แต่วางสูงขึ้นหรือเยื้องไปด้านข้าง รถยังเลี้ยวและจอดได้ทันไหม?** LoadWise Rover ให้ทีมวิศวกรเลือกตำแหน่งของบรรทุกที่รู้แน่นอน แล้วเปรียบเทียบนโยบายควบคุมกับรถและเส้นทางเดิม ตัวอย่างในโครงการใช้ของ 30 กก. เมื่อยกของสูงขึ้น จุดศูนย์มวลรวมของรถเพิ่มจาก 0.284 เป็น 0.671 ม. ผู้ใช้ดูได้ทั้งเวลาทำภารกิจ การชะลอก่อนเลี้ยว การคว่ำ และกรณีที่ไปไม่ถึงจุดจอด จากนั้นใช้ GuardianLab ลดเงื่อนไขของกรณีที่ล้มเหลวและเล่นซ้ำได้

ชุดปัจจุบันรันรถล้อขับเคลื่อนด้วยแรงบิดจริงใน **Gazebo บน Windows x64** และแยกโปรเซส C++ ที่ส่งคำสั่งสุดท้ายผ่าน UDP ได้แล้ว ส่วนที่ออกแบบสำหรับ **QNX OS 8.0** มีซอร์สสำหรับตัวรับข้อมูล ตัวควบคุมตามคาบ และ IPC แล้ว ทีมยังต้องบันทึกการคอมไพล์และรันบน QNX guest จริงก่อนอ้างผลบน QNX [สถานะและหลักฐาน](docs/STATUS.md)

**English summary.** LoadWise Rover helps an engineer evaluate a changed cargo rack before committing to a motion policy. It compares a nominal ablation, a single conservative envelope for every admitted load, and an adaptive governor using the selected rigid profile. GuardianLab searches for failure, reduces the triggering conditions, replays the case and exports evidence. The project targets the Robotics & Medical category of the QNX Global Hackathon.

![Actual operator console showing the raised, centered Gazebo load and the 2 ms policy comparison](results/console_acceptance/landing-console.png)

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

## What changed with the load

The Windows quickstart, physical mission, failure replay, browser and evidence ZIP were also exercised from an independent clone of private main using its own freshly created Python environments. [Clean-clone results](results/onboarding/README.md)

The 48 kg rover follows a flat straight, a quarter turn and a final docking straight. The four supports span 0.68 × 0.44 m. The table reports independent direct-Gazebo simulations using a 2 ms physics step. Time is simulation time from the end of settling. The nominal column reports completion or the observed failure and its time. [All 18 trials at 1 ms and 2 ms](results/gazebo_route/report.md) · [Declared profile parameters](sim/profiles.json)

| 30 kg cargo | Fixed conservative | Adaptive | Nominal ablation |
|---|---:|---:|---|
| Low, centered | Docked in 6.06 s | Docked in 4.60 s | Docked in 4.12 s |
| Raised, centered | Docked in 6.06 s | Docked in 5.50 s | Rollover at 2.72 s |
| Raised, offset to the right | Docked in 6.06 s | Docked in 6.06 s | Rollover at 2.66 s |

On the separate wall-clock-paced LW2 UDP route, all six final governed combinations docked using one producer binary. Adaptive took 4.94, 6.00 and 6.64 s for low, raised and offset loads. Fixed took 6.62, 6.54 and 6.56 s. The offset load gained no time. The first low/centered nominal trial crossed the terminal line with packet-format rejects. After correcting wire precision, the final low nominal trial docked in 4.14 s. Earlier trials, replays and their variability remain in the report. [UDP runs, faults and replays](results/gazebo_network/report.md)

## How the command reaches a wheel

1. The simulation host advances Gazebo, measures body pose and velocity, and sends the declared profile, observations and nominal motion over the versioned LW2 UDP protocol.
2. The separately scheduled C++ producer validates state and owns the final speed, signed curvature and acceleration command. The verified Windows loopback service runs the portable control law. The prepared QNX adapter uses separate receive/govern processes, synchronous native IPC and periodic timer pulses.
3. The host applies bounded steering and wheel torques. At every physics step it checks the command lease. An expired producer causes host-attributed finite braking. State sequence, command sequence and simulation tick correlate observations with decisions.
4. GuardianLab and the local console consume actual run records. Host monotonic, simulation and producer monotonic times stay separate. [Architecture](docs/ARCHITECTURE.md) · [LW2 wire and control contract](docs/ROUTE_NETWORK.md) · [Native proof instructions](docs/QNX_RUNTIME.md)

The independent physics checks passed their selected host tolerances and retain four soft-contact sensitivity failures. The QNX gate still requires an authorized SDP/toolchain, a reachable guest, native IPC timeout evidence and target-controlled motion. Recorded results cover declared geometry and simulated contact parameters. [Physics checks](results/physics_setup/gate-check.json) · [Gate criteria](docs/QNX_INTEGRATION_GATE.md) · [Judge-facing summary](docs/JUDGES.md)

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
