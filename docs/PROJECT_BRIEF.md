# LoadWise Rover — project brief

**Decision date:** 2026-11-22. **Working category:** Robotics & Medical.

This document records the original proposal. On November 23 the native QNX and physics gates passed and the restricted demonstration became the committed scope. For current code, measured comparisons and outstanding release work, use [status](STATUS.md), [the judging brief](JUDGES.md) and [the operator walkthrough](DEMO.md).

**สรุปไทย:** LoadWise Rover คือหุ่นยนต์ขนของจำลองที่ตั้งใจให้ QNX ปรับความเร็ว การเลี้ยว และการชะลอตามรูปแบบน้ำหนักบรรทุกที่ทราบ ส่วน GuardianLab เป็นเครื่องมือเบื้องหลังสำหรับค้นหาเหตุขัดข้อง ลดเคส และทดสอบซ้ำ คุณใช้ CAD กำหนดรูปทรงและการกระจายน้ำหนักที่มีผลต่อฟิสิกส์จริง ก่อนเพิ่มระบบป้องกันการพลิกต้องผ่านการเชื่อม QNX และตรวจฟิสิกส์ภายในเกณฑ์ 48 ชั่วโมง ถ้ายังไม่ผ่านให้คงขอบเขตห้องทดลองเบรกเดิม ทีมแบ่งงานได้ 5 คน แต่ไม่มีแนวคิดใดรับประกันรางวัลได้

## Product decision

**LoadWise Rover** is the public project headline: a mobile cargo robot whose proposed QNX governor adapts motion limits to a known payload configuration. **GuardianLab** is its internal experiment engine: discover a failure, reduce the scenario, replay it, and compare policies. Keep this repository's existing folder names and portable interfaces intact.

The product problem is **evaluating a robot's operating limits after its cargo or rack configuration changes**. The demonstration uses one robot, one flat route with a turn and a stopping segment, and three known rigid payload profiles. The intended governor runs on QNX 8.0, with a separate Gazebo host. This architecture is planned; the starter is still a portable braking experiment.

The judge-facing question is: **When the load changes, can we reproduce the resulting failure and show how a QNX motion governor changes behavior and task performance?** The answer must come from executed experiments, including failures. The anti-tip component becomes committed core scope only after the physics and QNX gate below passes.

### What exists versus what is planned

| Layer | Starter scope | Evidence needed before claiming completion |
| --- | --- | --- |
| Portable governor | C++ host executable and contract in `STARTER_CONTRACT.md` | Actual build, tests, and executable output; consult repository validation record |
| Experiment scaffold | Simplified 1-D Python plant invoking the real C++ executable | Executed campaign, complete scenario descriptions, trace files, measured report |
| CAD-derived robot | Planned | Original CAD assets, parameter provenance, collision/inertial model checks |
| QNX runtime | **Not implemented by the host starter** | Successful target build and execution, version/target evidence, fault logs |
| Gazebo world and bridge | **Not implemented by the host starter** | Observations cause QNX decisions which demonstrably change simulated motion |
| Turning/stability governor | **Conditional future work; absent from the braking starter** | Post-gate model, target implementation, and independent physical observations |
| Movable ballast | Stretch only, not committed | Completed core evidence first, then a bounded actuator model and comparative benefit |
| Hardware performance or certification | Outside this project | None is claimed |

The host scaffold is an engineering starting point, not a completed hackathon entry. A successful host build does not validate QNX APIs, target networking, Gazebo integration, or real-time behavior.

## Differentiation and prior work

Prior QNX projects already cover important pieces. **moco / SafeGuard** describes a robot safety arbiter; **One Percent's Unstoppable System** describes fault recovery; **Project AMPM** demonstrates networked swarm robotics. Their descriptions are prior work, not independently reproduced results. NIST has measured payload-dependent mobile-robot instability; ETH research already addresses payload-aware motion planning; VerifAI already provides simulation-driven failure search. See [SOURCES.md](SOURCES.md).

LoadWise Rover's proposed distinction is the combination of:

1. Three documented CAD-derived payload configurations that materially affect a robot experiment.
2. Automated exploration of declared fault schedules and operating conditions.
3. Reduction of a discovered failure into a smaller reproducible scenario.
4. A QNX governor with observable decisions, bounded motion, and separately measured timing.
5. Comparable replay and a portable evidence package.

This is an integration and usability hypothesis, not a claim to invent anti-tip control, active balancing, counterexample search, or the first equivalent system. The specific contribution must be demonstrated through a complete load-change evaluation workflow.

## Mechanical and control scope

Use one mobile base with a documented ground-contact/support geometry. The post-gate core has one flat route, a bounded task, and exactly three known rigid load profiles: low/centered, raised/centered, and raised/offset. Choose actual dimensions and masses from the team's model; match total mass where useful to isolate distribution effects. Secure each rigid payload in its declared position before a run. An unexpected moving/sloshing load is outside the core.

CAD work should produce chassis and wheel geometry, collision shapes, mass properties, and documented payload placement. Validate units, coordinate frames, inertia, and support geometry. Use a reviewed export workflow; do not promise arbitrary CAD import. Profile selection supplies known geometry and mass properties. The core does not claim automatic center-of-mass sensing or payload estimation.

For the host starter, use the bounded model in `STARTER_CONTRACT.md`: finite brake force, traction limit, finite acceleration/deceleration, reaction budget, and input ages. Payload may affect braking in a force-limited regime; it does not universally lengthen stopping distance. The initial governor receives a configured payload value. Automatic payload estimation is a later extension, not an implemented capability.

For Gazebo, verify that the selected actuator/controller model actually preserves the claimed physical effect. A velocity command that makes every payload follow the same prescribed deceleration is insufficient evidence of payload dynamics. Calibrate or implement an effort-limited model and document its assumptions. CAD appearance alone is not a dynamics result.

### Conditional stability core after the 48-hour gate

Once the gate passes, add a separate stability-aware governor for speed, turning, and bounded deceleration. Begin with an explicitly restricted flat-ground rigid-body/support model, with declared friction, force, momentum, and uncertainty assumptions. Jointly consider longitudinal and lateral motion; independently clipping each axis is not automatically a valid combined bound. The portable braking CLI stays unchanged until an integration-reviewed extension is defined.

**Abrupt maximum braking can itself destabilize a high or offset load.** A request to stop must lead to a bounded deceleration policy, not instantaneous velocity reset. Recompute required stopping clearance using the available stability-compatible deceleration. If the current state leaves no feasible command satisfying the declared constraints, expose an `infeasible_state` indication in the future integration interface and retain the failed outcome. Do not append a new field/reason to the existing CLI without a contract review, or claim that a warning makes an unavoidable state safe.

The prediction is an **analytic margin**, not an observed tip-over. Independently record simulator contact reactions/wheel separation and body orientation/motion, using declared event definitions. Ground-contact loss, a negative predicted margin, collision, and actual rollover are distinct outcomes. A graph computed from the controller's own formula is not independent validation.

**Fallback:** if the physics or QNX integration gate fails, retain the existing payload-aware braking laboratory and its honest status. Keep target integration as the priority; a host-only result is not a QNX-complete entry.

**Stretch only after core evidence:** movable ballast with physical mass, travel, motor-force/speed limits, delay, and independent comparisons against simply moving more slowly. Do not animate a mass and instantaneously change the center of mass. Ballast is not a committed deliverable.

**Outside core scope:** articulated arms, swarms, reinforcement learning, general-purpose SLAM, live pose estimation, changing terrain, hardware assembly, and medical claims.

## Proposed integrated architecture

```mermaid
flowchart TD
    CAD["Original CAD and physical parameters"] --> SIM["Gazebo robot and sensors"]
    EXP["GuardianLab search and reduction"] --> SIM
    EXP --> PLAN["Nominal planner"]
    SIM --> BR["Host bridge"]
    BR --> GOV["QNX motion governor"]
    PLAN --> GOV
    GOV --> BR
    BR --> ACT["Actuator command expiry"]
    ACT --> SIM
    GOV --> LOG["Trace and replay evidence"]
    SIM --> LOG
    LOG --> EXP
```

The bridge is application code to build; Gazebo and QNX do not automatically integrate. Keep the full Gazebo stack on its supported host. Do not require a port of Gazebo, a ROS distribution, or an ML framework into QNX for this MVP.

On QNX, separate the governor from the planner and telemetry. Use native messaging and bounded waits where they serve a clear purpose; add an observable supervisor for process failure. Process separation alone does not stop an actuator when its last command remains active. The simulated actuator therefore needs an independent expiry rule for missing/invalid commands, with a documented bounded stopping policy. Recovery must request a stopped state until fresh inputs and an explicit resume condition are satisfied. In the future stability mode, record when stopping and collision/stability constraints cannot all be met.

Record simulation time, host monotonic time, and QNX monotonic time separately. Measure a duration within one clock domain unless a synchronization method and its error are explicitly established. QEMU results describe that tested virtual environment; they do not establish a hardware worst-case response guarantee.

## Experiment design

The existing braking starter compares three declared policies on equal initial conditions and fault schedules:

- **Nominal:** an illustrative no-governor ablation, not a production reference controller.
- **Conservative:** the governor configured for maximum permitted payload.
- **Adaptive:** the same governor configured for current payload.

After the stability gate, retain that evidence and define a separate comparison for the flat route: an illustrative nominal policy, a valid conservative policy covering all three allowed profiles, and a policy using the selected profile. The nominal ablation is not the sole baseline. Specify exactly what each policy knows; never secretly give the adaptive policy perfect simulation state when claiming sensor-based adaptation.

The improved policy is not assumed to win. It may stop earlier, reduce throughput, or fail when its assumptions are wrong. Include normal operation, sensor blackout, lost planner heartbeat, delayed commands, and at least one deliberately infeasible initial condition. Preserve all results rather than keeping only successful demonstrations.

Start with a small declared grid or seeded search. A failure predicate must identify a particular violation, such as collision; an envelope violation is a separate measurement. Reduce a found case by removing faults or reducing their magnitude only while that same predicate remains true. Report a **reduced case**, not a globally minimal counterexample. Replay complete scenarios with policy-dependent sensor feedback, not fixed sensor traces reused after trajectories diverge.

Report actual completed runs, collisions, clearance, stopping behavior, task completion/progress, and variability. In the stability phase, also report predicted margins, independent contact/body observations, and infeasible-state flags separately. After target integration, add QNX-local timing and separately measured host end-to-end latency. Choose sampling and repetitions before interpreting results. Do not write a desired success percentage or latency into the report as if measured.

## Five owners and delivery plan

| Owner | Responsibility | Concrete acceptance evidence |
| --- | --- | --- |
| 1 — you: mechanics | Original CAD, three known load profiles, collision/inertia/support geometry | Parameter provenance and units; profile consistency checks; demonstrated physical influence |
| 2 — QNX runtime | Target build/run, native IPC, bounded waits, process supervision | Actual QNX execution log; fault response; known target/runtime versions |
| 3 — control | Preserve braking core; post-gate speed/turn/deceleration governor | Boundary cases; explicit infeasible states; prediction distinguished from observed behavior |
| 4 — simulation/bridge | Flat Gazebo route, actuator/contacts, transport and expiry | Recorded closed loop; finite braking; independent body/contact evidence and expiry behavior |
| 5 — experiments/integration | Scenarios, search/reduction/replay, reports and final demonstration | Reproducible campaign with retained failures and traceable report values |

Owner 5 coordinates integration; owners 2 and 4 approve transport changes together. Five owners is a work allocation. See the concise roster/rules status in [SOURCES.md](SOURCES.md).

### First 48 hours: evidence gates, measured from team kickoff

| Gate | Required evidence | If missed |
| --- | --- | --- |
| **T+6 h** | All owners read the contract; host governor builds; an actual host scenario runs; shared units and module ownership are agreed | Repair host foundation before adding features |
| **T+12 h** | Owner 2 boots an authorized QNX image and executes a compiled program; owner 4 runs a minimal Gazebo world; exact local versions are recorded | Prioritize installation/access; retain simple geometry and postpone visual work |
| **T+24 h** | One observation travels from the simulation through the bridge to QNX, and a returned command visibly changes simulated motion; logs correlate sequence IDs | Reduce to one sensor and one command; do not add autonomy or UI until the loop works |
| **T+36 h** | Finite stopping, stale-input response and actuator expiry are demonstrated; three rigid profiles are parameterized; separate body/contact logging works | Fix the failure path and physics; keep detailed visuals and ballast deferred |
| **T+48 h** | Export normal/faulted QNX closed-loop runs across two policies, plus a documented excitation showing a physically observed payload-dependent stability/contact response; distinguish that observation from the analytic margin | Do not activate anti-tip core; retain the braking lab and resolve the missing evidence |

**Gate decision:** activate the stability core only when both the real QNX loop and independent payload-sensitive physics are demonstrated. A single passing visualization is insufficient. These are go/no-go milestones, not a promise of completion in 48 hours. If meaningful QNX execution is missing, hackathon feasibility remains unestablished. A host-only fallback is useful engineering work but is not a QNX-complete entry.

## Competition fit and submission story

The intended entry is **Robotics & Medical**, with the QNX-specific technology bonus a possible additional target. Lead with LoadWise Rover's specific load-change problem; GuardianLab supplies reproducible evidence. Event requirements, eligibility uncertainties, award rules, and the current deadline are consolidated in [SOURCES.md](SOURCES.md).

The demo sequence is: select a known load, show its motion, find a real failure, reduce/replay it, compare policies, and expose the measured tradeoffs and limits. Film only implemented behavior and label host, QNX, and Gazebo evidence accurately.

Use project-owned CAD and code. Do not copy employer-owned assets into this public project. Preserve third-party attribution and comply with dependency licenses; distribute installation instructions rather than proprietary QNX SDK/runtime binaries. Winning is uncertain; the independently useful deliverable is the reproducible engineering evidence.
