# LoadWise Rover — payload-aware motion, backed by GuardianLab

**ชุดเริ่มงานสำหรับทีม 5 คนและ Codex**

เป้าหมายคือสร้างรถขนของจำลองที่ใช้ QNX ปรับความเร็ว การเลี้ยว และการเบรกตามมวลกับตำแหน่งของบรรทุก โดยใช้ GuardianLab ค้นหาสถานการณ์ที่ท้าทาย ลดเหตุการณ์ให้เหลือกรณีที่อธิบายง่าย แล้วเล่นซ้ำเพื่อเปรียบเทียบวิธีควบคุมอย่างเป็นธรรม

**สถานะชุดนี้:** มีแกนควบคุม C++ แบบพกพา และการทดลองการเบรกหนึ่งมิติบนคอมพิวเตอร์ทั่วไป ส่วน QNX, Gazebo, โมเดล CAD, การควบคุมการทรงตัว และหน้าจอ 3D เป็นงานถัดไป ผลในชุดนี้ไม่ใช่ผลจาก QNX หรือหุ่นยนต์จริง ขอบเขตป้องกันการคว่ำจะเป็นงานหลักเมื่อผ่านการตรวจฟิสิกส์และการเชื่อมต่อ QNX ภายใน 48 ชั่วโมงแรก ดู `docs/PHYSICS_GATE.md` และ `docs/QNX_INTEGRATION_GATE.md`

## Start here

1. Read `START_HERE_TH.md`, `AGENTS.md` and `CODEX_MASTER_PROMPT.txt`. The master prompt includes authorized dependency setup and private GitHub collaboration setup.
2. Reuse the included starter. Read `docs/STATUS.md`, `docs/NEXT_ACTIONS.md` and `docs/TEAM_ONBOARDING.md` for the actual handoff state.
3. Run `python3 scripts/check_environment.py`; have Codex resolve missing supported dependencies. In a development shell with a C++17 compiler, GNU Make and Python 3:

```sh
make test
python3 bench/run_campaign.py --help
```

The campaign's help documents its actual options. See `docs/VALIDATION.md` for commands and results executed when this package was prepared. Generated build files and executable binaries are excluded from the deliverable; build them on your computer.

## Give Codex a concrete next task

Open this folder in your Codex coding environment. The project owner starts with `CODEX_MASTER_PROMPT.txt`; it directs actual installation, implementation and private repository setup using available account access. Once the shared repository exists, teammates use `CODEX_TEAMMATE_PROMPT.txt` and their assigned workstream in `docs/CODEX_TASKS.md`. Individual work items contain ownership, acceptance criteria and evidence requirements.

The pack includes onboarding instructions and a pull-request template. Automatic bootstrap, CI, a GitHub remote and collaborator access remain tasks for Codex to implement and verify. The package itself has not created a repository or installed QNX on anyone's machine.

`AGENTS.md` supplies persistent repository guidance. It does not install a QNX license, boot a VM, supply proprietary dependencies or grant access to another computer. Work on separate branches/worktrees for independent modules and review shared protocol changes through one integration owner.

## What is implemented versus planned

| Component | Starter status | Required next evidence |
| --- | --- | --- |
| Portable payload-aware braking governor | C++17 source and tests | Host validation in `docs/VALIDATION.md` |
| Conservative and adaptive governor modes | Host CLI | Fair scenario comparisons |
| Failure search / reduced case / replay | Simplified 1-D host harness | Saved scenario, logs and regression tests |
| CAD rover and validated dynamics | Planned | Mass, inertia, geometry and braking validation in Gazebo |
| Payload-dependent turning and bounded deceleration | Conditional next phase | Independent contact/slip/roll observations and physics gate |
| QNX native process architecture | Planned | Actual SDK build, target run, IPC and timing logs |
| QNX-to-Gazebo bridge | Planned | Closed-loop motion and stop controlled by QNX |
| 3-D UI and final judge video | Planned | Demonstration of the actual integrated system |

Do not mark a planned component complete based only on generated source code.

## Layout

- `include/guardianlab/`, `src/`: portable motion governor and line-oriented host CLI.
- `tests/`: governor verification.
- `bench/`: independent simplified plant, campaign/search/reduction/replay utilities and harness checks.
- `bench/scenarios/`: declared example inputs; each campaign also saves its full scenarios under `results/`.
- `scripts/`: environment inspection.
- `docs/`: project brief, Codex tasks, interface contract, integration gate, sources and measured validation.
- `results/`: generated host experiment evidence. Each report records its model assumptions.

## Scientific boundaries

- The starter models straight-line motion under finite acceleration, fixed brake-force and traction constraints. It does not model a complete vehicle, tire slip dynamics, contact meshes, tipping, perception or real-time OS scheduling.
- The nominal baseline is an architectural ablation, not a product competitor or an operating-system benchmark. The conservative mode gives a more meaningful comparison with the adaptive mode.
- Safety metrics must be accompanied by task progress/completion; remaining stationary is not a successful delivery robot.
- A saved scenario defines initial conditions and events. Later QEMU/Gazebo replays can vary with scheduling; a seed is not a real-time determinism guarantee.
- Reduced failure cases are local reductions under a declared predicate, not mathematically minimal proofs.
- Include infeasible cases and failed runs. An impossible braking distance must not be hidden to improve results.

## Competition and collaboration

The proposed submission is Robotics & Medical, with actual QNX motion governance central to the project. The official rules and current deadline are linked in `docs/SOURCES.md`. No award probability is claimed. This pack uses the folder `loadwise-rover`; the C++ namespace and include path remain `guardianlab` because the implemented starter is the internal experiment engine.

Use one private GitHub repository as the team's canonical code history during development. Each teammate works on an assigned branch and shares changes through pull requests. `docs/TEAM_ONBOARDING.md` explains clone/setup/handoff, and `docs/ASSETS.md` covers optional large CAD/video assets. The eventual public-source competition release is a separate owner-directed step.

The starter code is provided under MIT. External SDKs, models, assets and libraries retain their own terms. Use the team's own CAD; do not reuse employer-owned parts or confidential files. Keep an honest contribution and AI-assistance record as development proceeds.
