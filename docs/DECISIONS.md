# Engineering decisions

The November 24 integration retains Gazebo Harmonic/DART for the judged flat-route comparison. The Isaac Sim 6.2.0 feasibility track derives its articulation from the same canonical SDF and uses the same native LW2 command source. Promotion requires turn/contact and timestep validation across all three loads. The recorded camera path has independent trace provenance and does not advance either physics backend. [Gazebo evidence](../results/native-recheck-20261124/README.md) · [Isaac checks](ISAAC.md) · [Camera transform validation](../results/replay-cameras/README.md)

| Decision | Rationale and consequence |
|---|---|
| Give the workstation GPU the proposal and QNX the final motion decision | The CUDA kernels evaluate candidate arcs in parallel. QNX can cap the proposed curvature and the requested speed independently. A separate worker-shutdown trial verifies the invalid-input brake while physics continues. [Run records](../results/gpu-proposal/README.md) |
| Photograph documented payload configurations in a warehouse built from original 3D geometry | A low camera can show tires, sensor housings and metal finishes on the low-centered rig. The overview shows the raised-offset rig. The physical path, profile and active native command are linked to the chosen image. [Source and camera record](../results/replay-cameras/industrial/gallery.json) |
| Test one predeclared approach speed at the retained 0.45 m crossing | The normal and limited planners see traffic at the same range and request final commands from the same QNX binary. Parked-cart controls measure the delivery time cost. The moving trial must show an actual stopped encounter during overlap. [Plan and evaluation](../results/blind-corner/README.md) |
| Add a counterbalanced fork experiment and keep the rack decision as the primary engineering comparison | A physically separate free pallet gives the loading sequence a measurable support test. The fork changes mass, COM and timing, so the 89 kg handling results have a separate dataset. The original three-profile rack campaign supplies the 48 kg mission comparisons. |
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

## Instrument a small pallet and compare two axle configurations · 2026-11-23

Use four reactions to estimate static center of pressure on a tabletop witness deck. Require a separately declared cargo profile for any comparison to a recorded QNX drive. Bench force measurements alone do not identify center-of-mass height. The first electrical fixtures are synthetic. [Calibration and scope](../hardware/witness-deck/README.md)

Study the downhill suspension with two independently moving axle pairs. Compare physically locked axles to finite-force struts on identical terrain. Use a rigid 30 kg cargo and preserve source poses, axle travel and pitch across two physics steps. Keep the host mechanism study separate from the native QNX flat-route limits. [Measurement plan](../results/leveling-study/plan.json)


## Balance in a narrow factory cell · 2026-11-23

Use a two-wheel scout for the flat inspection opening. The measured 208 mm wheel envelope fits the 320 mm passage with room to reverse. It stays close to the original cargo-handling question and gives the operator a measurable tradeoff between reach, clearance and balance. Simulate its wheels, pads, sample, floor and recovery levers as physical bodies. Test each fixture at two timesteps. Keep the caster-supported comparison and unsuccessful grip configurations as repeatable controls. [Dispatch](../results/balance-scout/README.md) · [Righting](../results/scout-righting/README.md) · [Matched grips](../results/scout-hands-lipped/README.md)
