# Host simulation and mechanics

The project defines three 48 kg rigid configurations and one 18 kg empty calibration model in `profiles.json`. The 30 kg rack centers are at z = 0.34 or 0.96 m. The raised right-offset rack moves 0.13 m toward −y. `parameters.py` computes their complete inertia tensors. Combined heights are 0.28375 and 0.67125 m. The combined offset is −0.08125 m.

## Reproduce the three distinct experiments

The following uses Windows x86-64, PowerShell 7 and Python 3.14.5. From the repository root, run the regular host bootstrap to get `build/route_governor.exe`. Each experiment must target a new output directory. Replaying a run starts from a new process and new state.

```powershell
py sim/test_route.py -v
py sim/run_route.py --profile low_centered --out build/demo-low
py sim/run_route.py --profile raised_centered --out build/demo-raised
py sim/run_route.py --profile raised_offset --out build/demo-offset
py sim/run_route.py --profile raised_offset --case late_stop --out build/demo-impossible
pwsh -NoProfile -File sim/bootstrap_physics.ps1
$px = "$env:LOCALAPPDATA\pixi\bin\pixi.exe"
$mf = "$env:LOCALAPPDATA\LoadWise\gazebo-harmonic\pixi.toml"
.\build\physics-env\Scripts\python sim/contact_trials.py --noslip-iterations 4 --out build/contact-reference
.\build\physics-env\Scripts\python sim/contact_trials.py --noslip-iterations 4 --contact-time 0.024 --out build/contact-soft
.\build\physics-env\Scripts\python sim/contact_trials.py --noslip-iterations 4 --contact-time 0.024 --mu 0.15 --out build/contact-slip
& $px run --locked --manifest-path $mf python sim/motion_trials.py --out build/moving-matrix
py sim/gate_report.py
```

The last command evaluates the checked-in results. The three output-producing scripts and optional physics bootstrap were exercised on this workstation. The Gazebo package must live under a no-spaces path. `-GazeboEnv` selects a separate environment if the default contains another project configuration. The bootstrap verifies the lock and launches a finite headless Gazebo run. Windows emitted warnings about its automatic timestamp log directory and a protobuf descriptor. In-process TestFixture measurements reached their specified iteration counts.

## Find and replay a physical failure in Gazebo

After physics setup, use the same Pixi executable and manifest variables as above. The search uses independent finite wheel torques on one radius, with three speeds and two matched-mass configurations. It keeps every measured outcome. A local speed-only reducer uses at most six further dynamics runs and retains the same 60° body-angle predicate. Both commands were exercised with new output directories on this Windows host.

```powershell
& $px run --locked --manifest-path $mf python sim/search_rollover.py --out build/gz-search
& $px run --locked --manifest-path $mf python sim/search_rollover.py --out build/gz-replay --replay build/gz-search/reduced_case.json
```

The supplied example found a rollover at 2.0 m/s on the raised offset profile. On reduction it retained 1.775 m/s. A 1.7375 m/s probe stayed upright. The replay crossed 60° at 3.54 s and reached 92.99°. The inspected Windows trace bytes matched the retained reduction trial. Each exported case records geometry version via the source and profile-table digests, physics step, maneuver schedule, solver environment reference and predicate. Replay from the matching checkout. [Grid, attempts and outcomes](../results/rollover_search/report.md) · [Exported case](../results/rollover_search/reduced_case.json) · [Independent replay](../results/rollover_replay/report.md)

## Measurements

* **Reduced route** — Path-coordinate plant integrates speed with bounded acceleration using a 20 ms control period and an 80 ms command queue. XY follows an ideal prescribed path composed of a straight, a left quarter-turn of radius 0.95 m and a stopping straight. The dock line is an endpoint crossing in this model. The planner requests the same speed schedule against each policy's own pose. The nominal policy removes the additional governor while retaining physical actuation limits. Numerical risk margin comes from the effective support point. Wheel load, slip and attitude fields have null values. Examine `route.json` and the individual trajectory CSVs. The physical Gazebo route lives in `gazebo_bridge/`.
* **Static calibration** — MuJoCo infers the body inertia independently from the box geometries. Four rigid contact spheres represent locked tires. Signed loads are applied at the actual COM of a free body. Save per-side unloading, contact normals, drift and attitude. The 2 cm slide event refers to motion by the chassis, before declaring sustained unloading. `--noslip-iterations 4` covers the validated solver setting.
* **Moving calibrations** — Gazebo DART drives four independent steering and spin joints with finite torques on spherical tires. No velocity is assigned to any body or joint. Steering attempts the wheel angle about the instantaneous turn center. Wheel drive uses speed feedback plus per-wheel caps equivalent to a total 120 N drive or 200 N brake at the 0.08 m wheel radius. Slip is the ground-relative tangential velocity of each spherical tire surface near the floor. Wheel loss is a geometric gap >2 mm after settling. MuJoCo normals are separate measurements. DART roll/pitch >=60° marks rollover. The CSV logs the chassis course and yaw response separately. Numerical contact, tire shape, dry floor and rigid mounting limit these observations.

## C++ line interfaces

Each line is whitespace-separated ASCII with one response and flush. Use the host bootstrap's separate `route_governor` executable. The original `governor_cli` continues to handle its documented 13 inputs.

```text
LWROUTE1 mode speed_mps nominal_mps remaining_m turn_entry_distance_m curvature_inv_m mass_kg cx_m cy_m h_m half_length_m half_width_m mu drive_n brake_n reaction_s worst_h_m
target_mps positive_limit_mps2 brake_limit_mps2 reason infeasible_0_or_1

LWSTEER1 mode speed_mps curvature_inv_m next_ax_mps2 previous_ax_mps2 max_drive_mps2 reaction_s cx_m cy_m h_m half_length_m half_width_m mu
governed_curvature_inv_m steer_reason
```

The host resolves geometry from version 1 of the shared profile table. For fixed speed control on the left turn, use the maximum loaded height and the most outward COM. All admitted masses and x offsets coincide. Fixed steering resolves the worst outward offset separately for each turn direction. The admissible operating region shrinks each support edge by 3 cm. Longitudinal and lateral planning use at most 65% of their independent acceleration/traction limits, while signed steering uses the residual of a support ellipse and the remaining friction-circle budget. For stopping and turn approach, invert the distance under continued acceleration during the command delay and finite, bounded braking after the delay. An unavoidable stop or turn under that model requests zero speed with bounded deceleration and reason INFEASIBLE. A requested steering pair beyond the hard support/traction bound returns STEER_REQUEST_INFEASIBLE and clips the curvature. It describes the requested motion. Actual rollover and contact loss require physical observations.

Modes are `nominal`, `conservative` and `adaptive`. The route coordinates and physical operating range are specified in `parameters.py` and `run_route.py`. The interfaces use trusted local orchestration. Network freshness, restart and command validity belong to the separately versioned runtime protocol. The static route approximation does not represent a Gazebo steering-tracking error. Read [component criteria and evidence](../docs/MECHANICS.md) before interpreting the measurements.

