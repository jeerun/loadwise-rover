# Engineering decisions

| Decision | Rationale and consequence |
|---|---|
| Preserve GuardianLab v0.1 | The MIT starter has an existing numerical suite, an independent plant, six reason codes and historical counterexamples. New route and wire interfaces are separately versioned. |
| Run physics on Windows and target a generated QNX x86-64 guest | The platform matrix supports Windows SDP with VirtualBox. Ubuntu QEMU and self-hosted QNX have distinct prerequisites. |
| Fix geometry and admit three rigid 30 kg loads | Holding mass constant isolates the height and offset changes. Profiles are declared design parameters. Contact geometry, inertia and independent forces are checked. |
| Compare fixed, adaptive and nominal on their own trajectories | A conservative envelope covers every admitted profile. An open-loop replay of another policy's observations would invalidate the comparison. |
| Use finite wheel efforts, two physics steps and separate solvers | DART supplies driven dynamics. MuJoCo contact forces test the static threshold. The first high steering damping and four softer-contact outcomes remain visible. [Mechanics](MECHANICS.md) |
| Enforce host-side expiry from the original state-send time | A frozen producer cannot issue its own stop. Sequence and challenge/response correlation bound stale data without subtracting unrelated clocks. |
| Freeze the original gate clock | [Kickoff](kickoff.json) records the implementation start and the +48 h deadline. Host checks inform physics. Native target proof is independently required before committing the stability demo. |
| Keep development private | The eventual public source, license, demonstration and submission are owner decisions. Current collaboration uses private GitHub, role issues, PRs and reproducible host CI. |
| Commit the restricted stability demonstration on November 23 | The real QNX guest produced final commands on the same route used for the control comparison. The physics component independently checked contacts, slip, turnover and solver sensitivity. The gate preserves its original timing and tolerances. [Native gate](QNX_INTEGRATION_GATE.md) · [Physical measurements](PHYSICS_GATE.md) |
| Report within-profile paired outcomes | The fixed and adaptive policies each ran three times per profile. The added blocks rotated profile order and included both policy orders for each profile. The offset comparison reversed direction in one block. Report individual outcomes and observed ranges. [Frozen replicate plan](../results/qnx_curved_replicates/plan.json) · [Measured differences](../results/qnx_curved_replicates/report.md) |
