# Next executable work

**Reproduce the blind-corner repair on a second authorized workstation.** Open [Blind Corner Challenge](../submission/Blind-Corner.html), predict the outcome, and compare the contact and completed delivery. The simulation owner repeats the matched moving and parked pairs from a task branch and records any differences in nearest gap, contact timestamps and clearance cost. The QNX owner verifies the binary receipt and delayed-command queue. [Commands and acceptance criteria](../results/blind-corner/EXPERIMENT.md) · [Held-out crossing times and acceptance criteria](https://github.com/jeerun/loadwise-rover/issues/30)

Have a teammate open the standalone [crossing replay](../submission/Aisle-Crossing.html) on a second machine. First identify the cart and right tine in the late run, then export its receipt. The simulation owner can rerun the six visibility settings and compare the native timestamps with the independent geometry and solver journals. [Experiment commands](../results/crossing/EXPERIMENT.md) · [Role issue](https://github.com/jeerun/loadwise-rover/issues/23)

**Teammate review.** Have a fresh operator use [Rack Decision](../submission/Rack-Decision.html) to choose a rack for a 6.00 s budget and export the evidence for block 3 of the offset rack. Ask them to identify which policy ran faster in that block. The mechanics owner can then reproduce the free-pallet weight jig and pitch review using the [forklift handoff](FORKLIFT.md). A physical-device envelope would require independent validation of contact, friction, mast stiffness and payload restraint.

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
