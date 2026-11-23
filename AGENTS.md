# LoadWise Rover / GuardianLab development instructions

## Goal and verified status
Build LoadWise Rover: a simulated cargo robot whose QNX motion governor accounts for known payload configurations, with GuardianLab finding, reducing and replaying challenging scenarios. The implemented starter is a portable C++ braking governor and a simplified one-dimensional software experiment. It is NOT yet a Gazebo robot, a QNX integration, an anti-tip controller, a safety-certified system, or evidence of real-time performance.

Validated turning and stability control are conditional on the first 48-hour physics and QNX integration gates. Limit the committed scope to one flat route and three known rigid payload profiles. If the physics gate fails, preserve the braking/fault-reproduction project. Movable ballast is only a later stretch, never a dependency of the core demo.

## Working rules
- Inspect current source and `docs/STATUS.md` before treating the starter snapshot below as the latest state. Read `CODEX_MASTER_PROMPT.txt` for the owner's first kickoff and `CODEX_TEAMMATE_PROMPT.txt` for an assigned teammate continuation.
- Keep scope to one mobile robot, one environment, reproducible fault schedules, and a clearly measured motion governor. Implement each module before adding optional features.
- Preserve public interfaces in `docs/STARTER_CONTRACT.md`; discuss changes with the integration owner before editing a shared interface.
- Keep all units explicit. Validate finite values and physically meaningful ranges. Invalid or stale input must request a stop and explain why.
- A stop request is a desired outcome, not instantaneous motion or unconditional maximum braking. The future stability controller must bound deceleration and flag cases in which collision avoidance and stability cannot both be achieved.
- Use CAD-derived and checked mass/COM/inertia for declared payload profiles. Do not claim arbitrary CAD import, unknown-payload sensing, or automatic COM estimation without implementing and validating those capabilities.
- Distinguish analytical envelope violations, measured contact loss, slip, body roll, actual rollover and collision. The analytical governor must not be its own sole ground truth.
- Keep simulated time, host monotonic time, and QNX monotonic time distinct. Never subtract timestamps from unrelated clocks.
- Never invent test results, target-device runs, package compatibility, hardware safety guarantees, certification, deadlines, or citations.
- Record build/test commands actually executed and distinguish host validation from QNX/Gazebo validation.
- Do not copy proprietary QNX SDK/runtime binaries, company CAD, or credentials into this repository. Use project-owned assets and document third-party dependencies.
- Do not alter failing expectations merely to make tests pass. Keep failed experiments and limitations visible.
- The owner's kickoff includes authorized installation of required free dependencies and creation/push of a private project GitHub repository through available access. Preserve existing remotes and history. Ask only for genuinely missing account, target-owner or elevation information. Public release, competition submission and organizer contact require the corresponding user instruction.

## First verification
`make test` must exercise the real C++ governor. `python3 bench/run_campaign.py --help` documents the portable experiment workflow. QNX and Gazebo integration must have separate evidence before their status changes to verified.

## Team boundaries
Person 1 owns CAD and validated physical parameters. Person 2 owns the QNX runtime and process supervision. Person 3 owns motion control. Person 4 owns Gazebo and the bridge. Person 5 owns experiments, failure reduction, reporting, and reproducibility. One integration owner reviews shared protocol changes.

Use one canonical GitHub remote, one task branch per change, and the pull-request template. Record actual role assignments rather than guessing names. Keep `docs/STATUS.md`, `docs/NEXT_ACTIONS.md` and `docs/TEAM_ONBOARDING.md` current. Leave a concrete run/evidence/next-action handoff. Do not create a new project remote when continuing an existing clone. A shared QNX target has one session/evidence owner.
