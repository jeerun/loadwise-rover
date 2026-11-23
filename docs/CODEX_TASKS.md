# LoadWise Rover — bounded Codex tasks for a five-person team

**ภาษาไทย:** ใช้ Codex ช่วยทำทีละงานที่มีขอบเขตชัดเจน แล้วให้เจ้าของงานรันทดสอบจริง อย่าสั่งห้าคนแก้ไฟล์กลางพร้อมกัน หรือให้ AI เขียนผลทดลองล่วงหน้า งาน QNX/Gazebo ต้องมีหลักฐานจากเครื่องที่รันได้จริงก่อนเรียกว่าเสร็จ

Read `AGENTS.md`, `docs/STARTER_CONTRACT.md`, and `docs/PROJECT_BRIEF.md` before every new workstream. The starter contract remains authoritative for its portable braking CLI. GuardianLab is the internal failure-search engine. Future transport and stability interfaces are separate design tasks, not already implemented starter features.

## Operating agreement

- One owner per module; use isolated branches/worktrees if the team has configured them. Integrate small reviewable changes.
- Before coding, inspect existing implementation and tooling. Do not recreate completed work or overwrite another owner's changes.
- Report modified files, exact commands run, actual outputs, and unresolved blockers. A mock or host test is not target validation.
- Do not change shared interfaces without the integration owner's agreement. First propose a small contract change and its consumers.
- Write tests for meaningful failure/physics behavior, not copies of the implementation. Retain failing scenarios.
- If the QNX SDK, authorized image, Gazebo runtime, or relevant hardware is unavailable, say so. Produce reviewable source or instructions, clearly marked unverified, without inventing runs.
- The owner's kickoff in `CODEX_MASTER_PROMPT.txt` authorizes private GitHub setup and ordinary project pushes. Teammates continue that existing remote under their granted access. Public release, competition submission, organizer contact and paid provisioning are separate actions.

## Integration kickoff — first Codex task

Use the complete `CODEX_MASTER_PROMPT.txt` at the repository root for the initial session. It adds automatic dependency setup, private GitHub creation and verified teammate onboarding. The bounded integration task below can be used after that setup is underway.

```text
Read AGENTS.md, README.md, docs/STARTER_CONTRACT.md, docs/VALIDATION.md and
this task file. Inspect what is already implemented before editing anything.
Run the host build/tests and the documented starter campaign. Report the actual
outcomes. Inspect QNX toolchain and Gazebo availability without exposing credentials.
Then prioritize the smallest actual QNX-to-host finite-dynamics loop; a 1-D plant
is enough for initial integration. Coordinate Owner 2 and Owner 4 tasks using
docs/QNX_INTEGRATION_GATE.md, then integrate Gazebo as it becomes available. Keep completed
host logic intact and use separate modules for target integration. If a required
licensed SDK/image is absent, identify that exact missing dependency and continue
independent host work; do not invent target validation. Finish with changed files,
commands executed, observed results and the single next blocking dependency.
```

## Dependency graph

```mermaid
flowchart TD
    A["Agree units and portable contract"] --> C["Owner 3: governor"]
    A --> Q["Owner 2: QNX runtime"]
    A --> M["Owner 1: physical model"]
    A --> E["Owner 5: host experiments"]
    C --> E
    C --> Q
    M --> S["Owner 4: Gazebo and bridge"]
    Q --> I["Integrated closed loop"]
    S --> I
    I --> R["Owner 5: target replay and reporting"]
    E --> R
```

Owners 2 and 4 jointly define a minimal versioned transport before implementing both ends. Record SI units, sequence numbers, permitted values, clock domains, command expiry, reconnect behavior, and resume conditions. Do not assume raw remote timestamps are comparable to local timestamps.

## Owner 1 — mechanical model

**Owns:** future `cad/` assets and physical-parameter documentation. Coordinate model placement with owner 4; do not change control or transport code.

**First narrow task:** derive an inspectable physical specification for one mobile robot from original team CAD, or an explicitly provisional primitive model if CAD is not ready.

**Acceptance:** dimensions and support geometry use SI units; mass and inertia have documented provenance; the three rigid profiles are low/centered, raised/centered, and raised/offset; collision shapes are simple. Unavailable measurements are assumptions. Stability control is a separate post-gate task, not a claim about the current starter.

**Codex prompt**

```text
Read AGENTS.md, docs/STARTER_CONTRACT.md and docs/PROJECT_BRIEF.md.
Work only on original team-owned mechanical assets and their parameter documentation.
Inspect any supplied CAD exports; do not invent measurements or import employer CAD.
Create a minimal robot parameter specification with SI units, coordinate frames,
mass/inertia provenance, wheel radius/separation, support geometry, three known rigid
payload configurations, and unresolved
assumptions. If CAD is absent, use an explicitly labeled primitive reference model.
Validate dimensions and numerical consistency using tools actually available.
Explain which parameters can affect the starter's bounded braking model and which
are reserved for later Gazebo integration. Do not implement anti-tip, a robot arm,
or control software. Return modified paths, checks run, and missing mechanical data.
```

**Next task after review:** simplify collision meshes and export approved geometry for owner 4, retaining units and provenance. Supply reviewed profile parameters manually; do not claim arbitrary automatic CAD import or measured center-of-mass sensing.

## Owner 2 — QNX runtime

**Owns:** future `qnx/` code, target build/deployment instructions, and QNX-local supervision. Shares protocol ownership with owner 4.

**First narrow task:** compile and execute the existing portable governor on an authorized QNX target, before adding IPC architecture.

**Acceptance:** report exact SDK/toolchain/target/host versions, actual commands, target output for known inputs, and the remaining difference from host tests. No redistribution of proprietary SDK/runtime images.

**Codex prompt**

```text
Read AGENTS.md, docs/STARTER_CONTRACT.md and docs/PROJECT_BRIEF.md.
Inspect the installed QNX SDK/toolchain and target access without exposing credentials.
Port the existing C++ governor build to the available QNX 8.0 target, preserving the
portable behavior and interface. Limit edits to target build/runtime files and necessary
portable compatibility fixes; explain any shared changes before making them.
Build and execute known valid, stale and malformed-input cases on the real QNX target
if access exists. Record exact versions, commands and output. If target access is absent,
provide the smallest reviewable build adaptation and state it is unverified on QNX.
Do not simulate target success, package SDK binaries, or claim real-time performance.
Stop after governor execution is established or a concrete environment blocker is found.
```

**Next task after that gate:** implement one QNX observation/governor IPC path and process supervision. Bound blocking calls, document priorities, and prove the stale/dead-planner behavior with actual logs. Native APIs must have a functional reason, not exist only to decorate a submission.

## Owner 3 — motion governor

**Owns:** portable C++ governor and its behavior tests. Preserve the CLI contract and coordinate shared build files.

**First narrow task:** verify and harden the existing governor against physical boundary cases and malformed/stale input.

**Acceptance:** finite conservative output on invalid inputs; correct declared adaptive/conservative policy; finite stopping-distance model; no guarantee outside assumptions. Tests must cover zero clearance, stale data, force-limited versus traction-limited braking, and infeasible states without inventing a passing outcome.

**Codex prompt**

```text
Read AGENTS.md and docs/STARTER_CONTRACT.md first. Inspect the existing C++ governor.
Preserve the thirteen-input/five-output CLI and reason codes. Check the fixed-force /
traction-limited braking model, the numerically stable allowed-speed calculation,
finite-value/range validation and stale-data stop behavior. Add or repair only meaningful
boundary and physics tests. Do not change expectations solely to pass the implementation.
Run the actual host build and tests. Report failures and model limitations plainly.
Do not implement a second Python governor, QNX integration, Gazebo, or anti-tip control.
Return a small patch plus the exact executed validation commands and results.
```

**Next task after review:** define conservative behavior for parameter uncertainty without changing the experiment's ground truth to make the adaptive policy look better. Only after the 48-hour gate passes, proceed to the separate stability task below.

## Owner 4 — Gazebo and bridge

**Owns:** future `sim/` world/model and host bridge; transport reviewed with owner 2.

**First narrow task:** run one primitive robot in a simple world and show finite acceleration/braking before adding detailed CAD.

**Acceptance:** actual installed versions recorded; no automatic compatibility assumptions; model takes nonzero time/distance to stop; sensor and command paths are observable; the chosen actuation model's relation to payload is explicit.

**Codex prompt**

```text
Read AGENTS.md, docs/STARTER_CONTRACT.md and docs/PROJECT_BRIEF.md.
Inspect the available Gazebo and host environment; consult the official documentation
for that installation rather than assuming a release. Work only in the simulation/bridge
module, coordinating any shared protocol with the QNX owner.
Build the smallest one-robot, one-corridor world with finite actuation and a simple
observation. Demonstrate acceleration and braking with actual logs if the runtime exists.
Document whether the actuator is force-limited, traction-limited, or a prescribed-velocity
approximation; do not claim payload effects that the selected controller hides.
Add command expiry independent of the QNX governor so loss of the command producer
requests braking. Keep sim-time and host-time measurements separate.
Do not port Gazebo into QNX, add SLAM/swarm/vision, or fabricate a running demo.
Return runnable instructions, actual checks and explicit unimplemented bridge pieces.
```

**Next task after local proof:** exchange one observation and one command with QNX, then test lost connections and reconnect/resume behavior. Collect independent contact/body response for the physics gate; controller-derived margin alone does not pass it.

## Owner 5 — experiments and integration

**Owns:** `bench/`, campaign output/report generation, replay integration, and review of shared interfaces.

**First narrow task:** run and audit the starter's scenario search/reduction/replay using the real C++ CLI.

**Acceptance:** all sampled scenarios are exported; all modes use equal initial conditions and fault schedules; reduction preserves the same predicate; normal and infeasible cases remain visible; every reported number can be traced to executed data. A reduced case is not a proof of global minimality.

**Codex prompt**

```text
Read AGENTS.md, docs/STARTER_CONTRACT.md and docs/PROJECT_BRIEF.md.
Inspect the existing experiment harness and build/governor_cli interface. Work only on
the experiment/replay/report module unless the integration owner approves another change.
Use the real persistent C++ governor subprocess as the tested controller; do not replace
it with Python logic. Verify that plant dynamics are separate and have finite stopping.
Run a declared seeded campaign containing nominal, conservative and adaptive policies,
normal operation, faults and an infeasible initial condition. Preserve full scenario JSON
and observed failures. Reduce a discovered failing schedule only while the same predicate
remains true, then replay it and report actual measurements and assumptions.
Do not force the adaptive policy to win, hide collisions, or label host results as QNX
or Gazebo evidence. Return output paths, exact commands, counts and unresolved defects.
```

**Next task after the integrated loop works:** implement the same scenario contract against Gazebo/QNX, keep replay variability visible, and produce a short demonstration from actual runs.

## Conditional post-gate tasks — stability core

Activate these tasks only after the joint QNX/physics gate in `PROJECT_BRIEF.md` passes. Keep the existing braking starter and its interfaces intact. Use one flat route, three known rigid payload profiles and speed/turning/bounded-deceleration control. Ballast remains uncommitted stretch work after all core evidence exists.

| Owner | Narrow post-gate task | Acceptance |
| --- | --- | --- |
| 1 — mechanics | Review the three profiles and their support/inertial parameters against the implemented simulator | Each profile has traceable geometry, mass and placement; no automatic sensing/import claim |
| 2 — QNX | Add the approved profile-aware message path and bounded failure behavior | Actual target logs; data freshness/expiry; explicit intervention attribution |
| 3 — control | Implement restricted flat-ground stability-aware speed/turn/deceleration decisions | Coupled constraints and assumptions documented; infeasible cases reported; old CLI preserved |
| 4 — simulation | Validate finite actuation and independent contact/body outcomes on the fixed route | Analytic warning, contact loss, collision and rollover are separate observations |
| 5 — experiments | Search/reduce/replay profile-motion-fault scenarios with a valid conservative baseline | Full scenarios and failures retained; measurements/clock domains traceable; no required winner |

**Owner 1 Codex prompt**

```text
After the joint 48-hour gate has passed, inspect the three implemented rigid payload
profiles. Review total mass, center-of-mass position, inertia, collision and support
geometry against their original parameter sources. Keep one flat route and fixed
payload placement within each run. Produce a short discrepancy report and repair
only owned mechanical parameter/export files. Do not invent measurements, implement
live CoM sensing, or claim arbitrary CAD import. Record actual checks and uncertainties.
```

**Owner 2 Codex prompt**

```text
After the joint gate and shared-interface review, integrate the approved profile-aware
governor into the actual QNX runtime. Keep the existing portable braking CLI unchanged.
Validate profile identity, freshness, sequence and command expiry. Log the future
infeasible_state indication without claiming it resolves an unavoidable physical state.
On lost inputs request a bounded stopping policy and require fresh health checks before
resume. Run actual target cases; clearly mark any path not executed. Do not add ballast.
```

**Owner 3 Codex prompt**

```text
After the joint QNX/physics gate passes, implement a separate small flat-ground rigid-body
stability governor for the three known profiles. First document model assumptions,
combined longitudinal/lateral constraints, force/friction bounds and uncertainty margins.
Limit speed, turning and deceleration without assuming that maximum braking is always
stable. Reconcile stopping clearance with available stability-compatible deceleration.
If constraints cannot all be met, emit an explicit future-interface infeasible_state flag
and preserve the outcome. Review that interface before modifying shared consumers.
Do not alter the existing thirteen-input/five-output braking CLI, claim certified safety,
or use the controller's own margin as independent evidence of physical stability.
Test meaningful boundary/infeasible cases and report actual executed results.
```

**Owner 4 Codex prompt**

```text
After the joint gate, validate the fixed flat route and three known rigid profiles using
the actual simulator. Record body pose/motion, ground-contact reactions or separations,
actuator state and commands independently of the controller's analytic margin. Define
contact-loss and rollover observations explicitly; keep collisions separate. Use finite
actuator behavior and document effects hidden by any velocity-controller approximation.
Test a controlled excitation that can contradict the analytic model and retain failures.
Do not make an animation stand in for physics, add terrain/swarm, or add movable ballast.
```

**Owner 5 Codex prompt**

```text
After the joint gate, extend GuardianLab's scenario runner for the fixed flat route and
three known rigid profiles, with approved speed/turning and fault parameters. Compare
nominal ablation, a valid conservative policy and the selected-profile policy on equal
conditions. Predeclare separate analytic-margin and observed physical predicates.
Search a stated bounded domain, retain all trials, reduce a found case only while the
same predicate holds, and repeat its replay to characterize variability. Report progress
and timing tradeoffs alongside collisions/contact/rollover observations and infeasible
states. No policy must be forced to win. Keep host, QNX and simulation evidence distinct.
```

## Integration review at 48 hours

Use the exact gates in [PROJECT_BRIEF.md](PROJECT_BRIEF.md). The review requires the actual QNX loop plus independently observed payload-sensitive physics. Record host-only, target-compiled, target-executed, and simulation-integrated status separately. If either gate fails, retain the braking laboratory scope and fix the missing evidence. A missing QNX loop also means a QNX-complete entry has not been established.

Rules observations are consolidated in [SOURCES.md](SOURCES.md). Keep original contributions, attribution, actual team understanding and reproducible results clear; do not invent an approval requirement for ordinary implementation work.
