# Next executable work

**Factory scout handoff.** Mechanics and simulation should measure a combined grasp-and-recovery assembly carrying a free specimen through the 320 mm passage. Acceptance requires simultaneous pad contact, box retention throughout, side and deck clearance, docked pose and a 1 ms repeat. The scout now transports and sets a sample on two fixed tables in separate trials. Use the original contact evidence to investigate the 2 ms withdrawal and settling misses and the 1 ms early-lift miss before attempting a combined aisle mission. [Sixteen placement trials](../results/scout-place/README.md) The control owner can reuse the recorded state and torque limits for a QNX scout-control port. [Dispatch plan](../results/balance-scout/dispatch-plan.json) · [Grip plan](../results/scout-hands/plan.json) · [Fall plan](../results/scout-righting/plan.json)

1. **Integration.** Carry out the [second-computer review](../submission/REVIEW.md) and attach the independent observations to [issue 5](https://github.com/jeerun/loadwise-rover/issues/5).
2. **Mechanics.** Assemble a small instrumented witness deck only when the board and load cells are available. Calibrate each corner independently and record a held-out reference load. [Bench protocol](../hardware/witness-deck/README.md)
3. **Control and simulation.** Reproduce the [late-cart wheel contact](../results/timing-sweep/README.md). Use the same vehicle and cart initial conditions to test a change to intersection occupancy prediction. Keep the current failure in the evidence set.
4. **Mechanics and QNX.** Use the [graded-rover STEP assemblies](../cad/leveling/README.md) and the [rolling axle interface](AXLE_REFERENCE.md) to design a small sensor-in-the-loop test. The current native run used simulated axle elevations.
5. **Simulation.** Identify the cause of the 135 mm lateral dock error on the 7% ascent. Retain the fixed and active downward suspension study as a distinct experiment. [Floor records](../results/terrain-study/README.md) · [Leveling records](../results/leveling-study/README.md)

The product handoff now includes an [offline interactive experiment](../submission/Takeover-Replay.html). A productive mechanics follow-up is to investigate the middle case at 2.06 s, comparing recorded contact and unloading at 2 ms versus 1 ms before using this timing to set a physical-vehicle requirement.

The release candidate and publication steps are in the [team handoff](../submission/HANDOFF.md). The team representative supplies the public repository and video URLs, confirms contributor details and submits the entry. The engineering modules below remain available for follow-up.

Start from the latest private main. A teammate may work in any available role after coordinating its shared files. Use the role issues for ownership and dependencies. [Team onboarding](TEAM_ONBOARDING.md)

| Priority / owner | Action | Done when |
|---|---|---|
| 1 · QNX | A second authorized developer reproduces the private guest from the runbook under their own account. Preserve a new independent proof and note the OS/toolchain versions. | The same native checks run and the finite actuator brakes on producer loss. One owner controls the shared VM at a time. [Executed runbook](QNX_VM_WINDOWS.md) |
| 2 · Control | Review the actual command-level infeasibility indications during each docking maneuver against the planned braking distance. | Identify the first trigger in each profile, distinguish an infeasible request, physical response and mission outcome; retain original traces. [22 trial comparisons](../results/qnx_curved_replicates/report.md) |
| 3 · Simulation | Repeat the raised-offset comparison on an independently provisioned simulation host and compare timestep and clock effects. | Report all outcomes, paired differences and host/QNX clock observations using the same criteria. [Bridge](NETWORK_MISSION.md) |
| 4 · Mechanics | Reproduce the two decisive timesteps and check retained softer-contact failures independently on another approved machine. | Record versions and contact thresholds, compare observed wheel unloading and rollover, log all deviations. [Physics gate](PHYSICS_GATE.md) |
| 5 · Integration and experiments | A teammate reviews the private candidate against the actual exported traces and the judging brief. | Confirm the narrated QNX contribution and observed limitations, plus reproduction of the reduced case and evidence export. [Demo and video](DEMO.md) |
| Owner | Provide exact GitHub handles and appoint the eligible team representative. Review source/asset rights and the intended public release. | Named teammates can clone the private repository. Make the eventual public changes only on owner instruction. |

Both components passed on November 23, before the original gate deadline of **2026-11-25 09:39:08 UTC**. Keep the restricted scope and these measurements as the reference for every subsequent release. [Kickoff](kickoff.json) · [QNX gate](QNX_INTEGRATION_GATE.md) · [Physics gate](PHYSICS_GATE.md)

The verified submission deadline is **2026-12-15 19:00 UTC** (12:00 MST, 14:00 EST, December 16 02:00 in Thailand). Proposed team checkpoints are owner review by December 10 and release-candidate freeze by December 12 at 19:00 UTC, leaving 72 hours. Final release requires public licensed source, reproducible instructions, a public YouTube demo under three minutes and the owner's submission instruction. [Official rules](https://qnx.devpost.com/rules)
