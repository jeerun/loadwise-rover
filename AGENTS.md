# LoadWise Rover / GuardianLab development instructions

## Factory dispatch baseline

Use `submission/Fleet-Orders.html` as the five-vehicle operator entry. `operator_ui.export_fleet_orders` builds it from the filmed `Pallet-Fleet.html` and the delivery controls. `Fleet-Dispatch.html` and `Factory-Square.html` preserve their dispatchers and geometry for archived camera, rail and driving evidence. After a fleet UI change, verify the shared dispatch export with `python -m operator_ui.export_factory_square --fleet --check`, rebuild the operator entry and exercise it on desktop and touch. The independent physical lift trial has its own registered world, native ELF and shared-clock QNX commands. [Operator build and browser checks](docs/TEAM_ONBOARDING.md) · [Acquisition and physical audit](results/endurance-v2/twin-forklift/README.md)

The primary floor is `submission/Factory-Square.html`. Preserve the metre frame and the northern bank registration in `sim/factory_square.json`, and retain the original E/F world and source poses. Rebuild QNX route admissions after changing the survey. Use `python -m sim.square_layout --check --negative`, `python -m gazebo_bridge.square_gauge --check` and `python -m gazebo_bridge.check_square_dispatch --check --negative` before regenerating square map assets.

The E–F opening, actuator travel and Shipping F fixture footprints come from `sim/shipping_f.json`. Each recorded trial has its own site, world and source snapshots. Register geometry or controller changes under a fresh run ID. Run `python -m gazebo_bridge.check_shipping_door --check --negative` and `python -m runtime.check_shipping_door_qnx --check --negative` before associating a result with the new plant. The historical A–E dispatch tour identifies its own survey revision.

The mixed-floor desk uses a single Gazebo recording of the forklift, loaded carrier, empty balancing Scout and free pallet. QNX approves forklift drive and steering. Mast actuation, parked-carrier hold and Scout balance are host functions. The native trial and both optical pages share a run ID. Reproduce the physical audit with `python -m gazebo_bridge.mixed_floor_check --check --negative`. Verify the offline pages with `python operator_ui/export_mixed_floor.py --check`, `python operator_ui/export_mixed_orbit.py --check`, `node operator_ui/check_mixed_floor.mjs --check` and `node operator_ui/check_mixed_orbit.mjs --check`. [Mixed-floor inputs](results/endurance-v2/mixed-floor/) · [Camera receipt](results/endurance-review/mixed-floor/camera.json)

For department D, edit `operator_ui/factory_annex.json` and inspect `submission/index.html#packing`. Verify historical fleet playback against the layout archived in `results/endurance-v2/portal-fleet/`. The dedicated offline player, `submission/Packing-Fleet.html`, joins every film frame to the four physical carrier assemblies and the QNX command for the moving carrier. Run `python -m gazebo_bridge.check_packing_passage --check --negative` and `python operator_ui/export_packing_fleet.py --check --require-media` after changing this path.

Start the current factory review at `submission/index.html#control-room`. The 2D map, 3D viewport and motion chart share a recorded sample. Open `#floor` for the dispatch and handoff desk. For Scout changes, recheck the standalone floor, handling or recovery page against its own model and session. The industrial four-wheel carrier uses `endurance-v2`. Historical recordings keep their original SDF, physical configuration and source hashes. Read `results/endurance-v2/README.md` for current native, Gazebo, station and RTX evidence. Use `python operator_ui/export_endurance.py --check` before changing the portable desk. Commit a fresh physical trace when geometry or a controller changes. Preserve the two independent station arrival IDs and the separate Scout fixture frame when editing the 3D floor.

## Goal and verified status
Continue LoadWise Rover from the current checkout. The supplied GuardianLab C++ braking governor and one-dimensional experiment remain part of the baseline. The project now also executes the governor on a real QNX 8 virtual guest, drives a Gazebo rover through native decisions, and records measured failures and replay. See docs/STATUS.md for evidence and scope.

The first 48-hour physics and QNX integration gates passed for one flat route and three known rigid payload profiles. Preserve the frozen criteria, historical failures, restricted operating assumptions and original initiation time in future work.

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
The mobile battery carrier uses two independent 6 kg packs and two QNX controllers. Changes to tray shape, actuator effort, positive-contact requirements or departure authority require a fresh physical run. Preserve the historical fixed battery fixture. Verify the new run with `python -m gazebo_bridge.check_mobile_battery --check --negative` and `python -m runtime.check_mobile_battery_qnx --check --negative`. [Mobile battery experiment](results/endurance-v2/mobile-battery/README.md)
