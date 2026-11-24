# Executed starter validation — 22 November 2026

For the current four-wheel prototype see the [fresh QNX/Gazebo missions and real faults](../results/native-recheck-20261124/README.md), [registered twelve-run stress experiment](../results/rollover_validation/report.md) and [command-to-observation diagnostics](../results/docking_diagnostics/report.md). The sections below preserve the historical starter contract and its original results.

These results belong to the **GuardianLab foundation of LoadWise Rover**. They were measured in a Linux x86_64 development environment using the portable C++ implementation and a simplified Python one-dimensional plant. No QNX guest, Gazebo simulation, physical robot, CAD dynamics, turning controller or anti-tip controller was executed.

## Commands actually executed

From the repository root:

```sh
make test
python3 bench/run_campaign.py --seed 7 --output results/starter_run
python3 bench/run_campaign.py --replay results/starter_run/reduced_scenario.json --no-reduce --output results/starter_replay
python3 scripts/check_environment.py
```

`make test` completed successfully: **124 C++ checks** and **16 Python tests**. The Python integration tests invoke the compiled C++ governor; they do not replace it with a Python implementation. Raw test output and environment availability are in `results/validation/`.

The tests cover input validation and stale inputs, finite stopping behavior, scenario validation, mission completion, conservative/adaptive comparisons, failure retention, reduction, and replay. They establish the behavior of this starter under its specified assumptions, not real-world safety.

## Campaign: 15 scenarios, three modes, 45 runs

The published campaign used seed 7 and a simulation step of 0.02 seconds. It includes fixed normal/fault scenarios, an intentionally infeasible starting state, and seeded variations. All scenarios and run summaries remain in `results/starter_run/`.

| Mode | Missions completed | Collisions | Stopping-envelope violations |
| --- | ---: | ---: | ---: |
| Nominal, no governor | 4 / 15 | 11 | 14 |
| Fixed conservative governor | 14 / 15 | 1 | 2 |
| Payload-adaptive governor | 13 / 15 | 2 | 2 |

The nominal mode is an architectural ablation and should not be advertised as a strong industrial baseline. The meaningful comparison is the conservative and adaptive modes, which use the same native implementation with different declared payload bounds.

In the normal light-load example, conservative and adaptive completed in **5.96** and **5.58 simulated seconds**, respectively. In the normal maximum-load example, both took **7.16 simulated seconds**. These are individual examples, not a general performance improvement claim.

Both governed modes collided in the deliberately impossible initial stopping state. Adaptive also collided in a case where imposed command delay exceeded its configured reaction allowance. Those failures remain in the report. **This experiment does not show that adaptive control is always better.**

## Actual saved-case reduction and replay

The reducer selected the adaptive `unmodeled_delay` collision and evaluated six local simplification attempts. The retained case shortened the delay fault's active duration from 9 to 4.5 seconds and reduced its additional command delay from 1.4 to 0.35 seconds while preserving the collision. The scenario's overall duration limit remains 22 seconds. The reduced case's total imposed delay is 0.43 seconds (0.08 baseline plus 0.35 additional), outside the controller's configured 0.25-second reaction budget.

The reduction is a greedy local search under a physical-collision predicate. It is not a globally minimal counterexample or exhaustive proof.

A separate invocation loaded `results/starter_run/reduced_scenario.json` and recomputed all three controller variants. The resulting report in `results/starter_replay/` shows:

| Mode | Completed | Collision |
| --- | --- | --- |
| Nominal | No | Yes |
| Conservative | Yes | No |
| Adaptive | No | Yes |

The replay verifies a reproducible adverse example in the simplified model. It does not mean that this adverse case has already been fixed. Each variant begins from the same conditions and event schedule, with observations recalculated from its own trajectory.

## Boundaries that affect interpretation

- Braking depends on the declared fixed-force/traction model. This is not a universal payload-to-stopping-distance rule for all robots.
- The diagnostic stopping envelope assumes constant velocity over the delay interval. The independent plant can continue accelerating under an earlier command. Thus this envelope is not an exact reachable-set or safety guarantee.
- Sensor blackout holds the last range measurement while velocity remains ideal. Planner blackout suppresses a heartbeat; it is not a native QNX process crash.
- Command delivery uses a simulated queue and sequence ordering. No real networking, IPC, guest scheduling or wall-clock latency is measured.
- Envelope violations and collisions are separate outcomes. Completion requires reaching the goal and slowing to the declared stopping tolerance; remaining stationary before the goal fails.
- No uncertainty campaign validates friction, noisy sensors, incorrect payload metadata or three-dimensional contact behavior yet.

## Integrated checks beyond the original starter

The project now has a guest-executed native proof, a finite QNX/host braking loop, a QNX-controlled Gazebo curve and a separately evaluated three-dimensional physics gate. The one-dimensional starter's collisions refer to the modeled obstacle in that plant. Gazebo's docking boundary is a virtual line and its rollover classification uses measured absolute roll or pitch of at least 60°. [Native integration](QNX_INTEGRATION_GATE.md) · [Flat-ground physics criteria](PHYSICS_GATE.md)

## Windows execution and fresh-clone physics checks on 23 November 2026

The original Linux evidence above is preserved. The Windows host independently reran the starter C++ and Python checks, campaign and replay. The subsequent three-profile simulations, contact measurements and real-UDP Gazebo runs have separate evidence. [Windows starter verification](../results/windows_validation/README.md) · [Host component decision](PHYSICS_GATE.md) · [Live UDP comparisons and capture audit](NETWORK_MISSION.md)

A fresh clone of private remote main at `6e2d55816e75f8d60031857dd260b4027b35b76a` was tested in a temporary Windows path containing spaces. The first Windows PowerShell 5.1 run created a separate Python environment in that clone and installed the pinned packages. It then failed its MuJoCo smoke test because legacy argument passing removed embedded double quotes from the XML literal. The corrected bootstrap uses single quotes inside the Python expression. The corrected script ran successfully in Windows PowerShell 5.1.26100.9818 and PowerShell 7.6.9. Both runs reused the installed Gazebo lock without modifying it, stepped MuJoCo 3.10.0 to 0.002 simulated seconds and ran the generated raised-offset world for 100 headless Gazebo 8.10.0 steps.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File sim/bootstrap_physics.ps1
pwsh.exe -NoProfile -File sim/bootstrap_physics.ps1
.\build\physics-env\Scripts\python sim/contact_trials.py --noslip-iterations 4 --out build/fresh-contact
```

The clone's `sys.prefix` was under its own `build/physics-env` and differed from `sys.base_prefix`. Its new contact run passed 8/8 rest checks, 12/12 signed pulls and 6/6 timestep comparisons. On that Windows checkout SHA-256 recomputation matched all 21 world/model files and 13 physical trial CSVs with a direct digest in their run manifests. A separate check against the Git index after LW2 and operator integration reproduced all 49 declared world/model digests, 26 direct trace digests and seven compressed packet digests present at that point. This covers the captured artifact bytes and the tested local installation. The later target-specific execution is recorded separately in the native integration gate.

A second independent clone fetched the unmodified fix commit `7dc910fb72025ff0fa283e6ddb4e65e3783ecf3a` from the private remote. It began without a build directory. Windows PowerShell 5.1 installed the pinned wheels into that clone's environment, returned `3.10.0 0.002` from MuJoCo, and Gazebo 8.10.0 initialized its generated world with the flat physics profile before completing the finite server invocation. Git status remained clean.

## Native route and physical outcomes

All 22 QNX/Gazebo records matched the native proof, per-trial ELF verification and raw trace, mission, world and wire-capture digests. Eighteen governed missions docked across three ordered blocks. The measured minimum analytic margin across those eighteen was 0.063 m. Their controllers still issued 20–48 speed-governor infeasibility indications per mission and up to 75 steering-request infeasibility indications. These counts describe decisions and constrained requests. Docking, the virtual boundary and independently observed attitude supply the physical outcomes. The two raised nominal trials crossed the 60° criterion. The incomplete producer-loss trial reached the independent expiry-and-stop predicate. [All 22 outcomes and individual differences](../results/qnx_curved_replicates/comparison.json) · [Independent producer termination](../results/qnx_curved/raised_offset_adaptive_producer-loss/native.json)
