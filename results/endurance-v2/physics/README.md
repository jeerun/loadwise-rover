# Factory carrier physics

The floor carrier transports a 30 kg secured case between factory stations. The internal version is `endurance-v2`. The case is reset at a declared height and lateral position before a trial. The bracket and loaded case remain rigid during travel. The accepted version uses four driven wheels on independent steering knuckles.

| Quantity | Low centered | Raised centered | Raised right |
|---|---:|---:|---:|
| Gross mass | 61.64 kg | 61.64 kg | 61.64 kg |
| Case center above floor | 0.340 m | 0.760 m | 0.760 m |
| Case center, lateral | 0 m | 0 m | −0.115 m |
| Combined center above floor | 0.22834 m | 0.45258 m | 0.45258 m |
| Combined center, lateral | 0 m | 0 m | −0.05679 m |

The mass budget contains a backbone, battery, power unit, protective panels, crossmembers, electronics, four knuckles, four wheel assemblies, four crossed mounting bars, tray and retainers. The case has the same mass and exterior dimensions in all loaded profiles. The rotated bars and each component's displacement contribute to the full inertia tensor. Dimensions and masses are design assumptions for this prototype. The fixture represents a locked configuration. It does not predict material strength or model an actuator moving the load en route. [Canonical dimensions and masses](../../../sim/endurance-v2.json) · [Rigid mass calculation](../../../sim/endurance.py)

Wheel centers are 770 mm apart longitudinally and 530 mm across. Each cylindrical contact body has a 100 mm radius and 66 mm width. A separating-plane check on 141 steering angles per wheel, with a continuous sweep bound between those angles, gives at least 6.40 mm between a tire and a fixed body collider over ±0.70 rad. The skirt clears the floor by 45 mm in the neutral pose. The right-offset case retains a 10 mm horizontal margin on its tray. These bounds apply to the rigid collision shapes. [Clearance calculation and limiting members](clearance.json)

## Measured gates

- **Gazebo Sim 8 / DART — PASS.** The solver-loaded inertials of all nine moving links were read back in vehicle coordinates. Three profiles × both turn signs × steps of 1 ms and 0.5 ms produced 12 physical trials. Every run passed passive rest, forward acceleration, correct front/rear steering signs, measured lateral displacement, finite braking and final speed. The maximum absolute change from halving the step was 0.000363 rad in yaw and 0.000981 m in the braking path. The CSVs retain ground gaps, forces, steering and body observations. These low-speed gates establish basic handling over this test route. [Per-trial and timestep results](gazebo/report.json) · [Plant adapter](../../../gazebo_bridge/endurance_plant.py)
- **USD composition — PASS.** Four stages were reopened and their mass, COM, complete inertia tensor, nine bodies, eight joints, four tire dimensions, steering limits and torque caps reassembled. The new importer also reproduced the four original USD layers byte for byte against standalone generation from the previous worktree. [Stage readback](usd.json)
- **Isaac Sim 6.2.0 / CPU PhysX import — FAIL on passive rest.** The raised/offset configuration opened, instantiated the nine bodies and advanced 3,300 steps at 1 ms. Positive travel, braking and the full-trial tilt limit passed. The existing rest window measured 0.0296 m/s forward, 0.2690 m/s vertical and 0.0609 rad tilt. Those exceed the registered limits. Gazebo supplies the competition physics. Isaac photographs its recorded poses. Read the probe report even when the Windows launcher returns successful shutdown. [Actual standalone report](isaac-1ms/report.json) · [Observed samples](isaac-1ms/trace.csv)
- **Bound replay — PASS.** The opened native adaptive run `curve-0110201c34775362` docked after 5.72 s. Its archived SDF, model digest and LW3 session agree with the recorded world poses and source USD. The reopened replay reconstructed 573 sampled instants × nine links. [Transform readback](replay.json) · [Native source](../native/raised_offset-adaptive/native.json)

## Steering calibration history

The first finite 2 N·m steering assembly accelerated and braked but produced just 0.00024 rad yaw over the host turn. Its first native route also continued straight. With the same cylinder geometry, an explicit 12 N·m torque limit and revised steering gains produced 1.181 rad. At 61.64 kg an equal-share wheel carries about 151 N. Coupling that load to the 33 mm half-width and assumed friction 0.86 gives a nominal 4.3 N·m contact-patch moment scale. The final 12 N·m limit is a simulated motor design choice, with a 4.5 rad/s shaft limit. This is not a hardware rating.

The coarser 2 ms solver sometimes reported a one-step downward velocity of 0.01961 m/s while floor separation stayed under 0.04 mm. Seating the tires directly at the floor removed nearly all position error but preserved the failed velocity criterion. A 1 ms step and independent 0.5 ms repeats passed the original criteria. The trials preserve the rejected geometry experiment, initial controller failure and all rejected-step samples. [Initial model](diagnostics/prior-model.json) · [Original 2 N·m trial](diagnostics/probe/low_centered-left-2ms.csv.json) · [12 N·m trial](diagnostics/servo/trial.json) · [Alternate tire experiment](diagnostics/crown/trial.json) · [Seated 2 ms trial](diagnostics/seated/trial.json)

## Reproduce

These commands ran on the Windows workstation, with the existing Gazebo environment, OpenUSD bindings and licensed Isaac installation. Use fresh output directories. The Pixi manifest and its locked platform setup are described in the [Gazebo guide](../../../gazebo_bridge/README.md).

```powershell
python -m sim.endurance_clearance --report build/clearance.json
python -m isaac_bridge.check_stage --model endurance-v2 --out-dir build/endurance-physics/usd --report build/usd-readback.json
pixi run --locked --manifest-path "$env:USERPROFILE/AppData/Local/LoadWise/gazebo-harmonic/pixi.toml" python -m gazebo_bridge.endurance_gate --out build/factory-handling-repeat
& "$env:USERPROFILE/isaac62/python.bat" isaac_bridge/probe.py --model endurance-v2 --profile raised_offset --dt .001 --stage build/endurance-physics/usd/raised_offset.usda --out build/factory-isaac-repeat
python -m isaac_bridge.replay_stage --run results/endurance-v2/native/raised_offset-adaptive --stage build/endurance-physics/usd/raised_offset.usda --out build/factory-replay.usda --report build/factory-replay.json
```

The USD drive implementation converts the design's torque per radian to the schema's torque per degree. The installed PhysX 110.4.4 schema specifies degrees per second for angular maximum joint velocity. Consulted November 24, 2026. [OpenUSD angular drive units](https://openusd.org/release/api/class_usd_physics_drive_a_p_i.html)
