# LoadWise Rover: 48-hour physics gate

## Gate criteria set at kickoff

The supplied GuardianLab baseline contained a portable C++ braking governor and a simplified one-dimensional experiment. The following criteria were set before evaluating three-dimensional motion. The executed review appears below.

LoadWise Rover is the proposed robot project; GuardianLab is its proposed failure-search and replay workbench. This gate decides whether payload stability can become a committed feature within the remaining competition time. It is an engineering sanity check, not safety certification or proof of hardware behavior.

## Freeze the first model

Use one rigid rover, flat ground, a short route with a curve, and a small set of **known, fixed rigid payload profiles**. Start with simple collision geometry; import detailed CAD only after the model behaves plausibly. Exclude sliding ballast, fluid loads, suspension design, terrain variation, and online COM estimation from this gate.

Use the empty rover for calibration, followed by the three loaded profiles for the demonstration:

| Profile | Purpose |
|---|---|
| Empty rover, calibration only | Check the base model and nominal control |
| Fixed payload, low and centered | Reference loaded configuration |
| Same payload mass, higher position | Isolate the effect of COM height |
| Same payload mass, lateral offset | Check the direction-dependent stability margin |

For every profile, record dimensions, units, masses, COM coordinates, inertia tensors, coordinate frames, wheel contact geometry, friction, and actuator limits. Compute combined COM as `sum(m_i * c_i) / sum(m_i)`; transform inertia into the chosen common frame and include the parallel-axis terms. Verify that inertia is physically plausible and that the simulator uses the intended values.

**Payload mass alone does not change the simple tipping threshold if the combined COM remains fixed.** The load profiles must change the physical model, not just a value on the dashboard.

## Analytical reference and its limits

Use the convex hull of the actual ground contact points as the support polygon. A three-wheel or caster arrangement need not have the rectangular support region suggested by the chassis outline.

For flat ground, approximately constant COM height `h`, and negligible change in angular momentum, a simplified effective support point is:

```text
p_x = c_x - (h / g) * a_x
p_y = c_y - (h / g) * a_y
```

The proposed governor keeps this point inside a declared, shrunken support polygon. For a centered rectangular footprint with lateral half-width `b`, the approximate lateral threshold is `|a_y| = g * b / h`. For steady circular travel, `a_y ≈ v² / R`. Use the distance to the relevant support edge when COM is offset.

These relationships omit important transient dynamics. A COM projection inside the polygon establishes neither dynamic stability nor a rollover guarantee. A force-angle treatment can accommodate more general external and inertial loads, but is outside the initial gate.

Check sliding as well as tipping: in the simplified centered case, comparing friction coefficient `mu` with `b / h` indicates whether sliding may occur before the predicted tip threshold. Do not increase friction merely to manufacture a dramatic result; explain the chosen operating conditions.

## Execute in parallel during the first 48 hours

| Workstream | Required evidence |
|---|---|
| CAD/physics | Valid mass, COM, inertia and contacts for the profiles; the tests below |
| Simulator/bridge | Logged actual pose, velocity, contacts and commands; repeatable reset; finite actuation |
| QNX/control | Actual QNX program receives state and issues commands that move/slow the simulator robot; one stale-input stop case |

The QNX workstream requires legitimate SDK/runtime access and actual execution. A host mock does not pass it. Use separate simulator and host/guest clock domains; do not subtract unrelated timestamps.

### 1. Settle and inspect

- Release each profile onto the floor without a constraint that artificially keeps it upright.
- Confirm stable rest, sensible ground clearance, intended contact points, and no severe contact jitter or interpenetration.
- Check the intended total mass and COM against simulator properties. Preserve the configuration and logs.

### 2. Check quasi-static tipping thresholds

- Brake/lock the wheels and slowly increase a horizontal force applied at COM height.
- Select a documented test configuration where friction should allow tipping before sliding.
- Compare initial contact unloading with `F_tip ≈ M * g * d / h`, where `d` is the distance from COM projection to the relevant support edge.
- Repeat for low/high payload placement and lateral offset. Check both the direction and approximate magnitude of the change.
- Observe actual contacts and body orientation. The governor's own formula must not be the sole judge of whether its prediction was correct.

### 3. Check moving behavior

- Run a gentle curve, a faster curve, and a controlled braking maneuver with finite forces/torques or otherwise validated finite actuator dynamics.
- Measure actual trajectory curvature, velocity, acceleration, roll/pitch, contact loss and slip. A commanded speed or radius is not evidence that the robot achieved it.
- Confirm that changing payload geometry affects the independent physics as expected. Directly imposed body/wheel velocities can hide the dynamics being claimed.

### 4. Check numerical sensitivity and replay

- Repeat the decisive cases from the same initial conditions and event schedule.
- Halve the physics timestep and repeat. Record timestep, physics engine/version, solver/contact settings, and all payload/actuator parameters.
- A proposed preliminary acceptance rule is quasi-static threshold agreement within roughly **20%**, with correct trends and no qualitative reversal when the timestep is halved. This is a team-selected sanity tolerance, not a recognized certification threshold; explain discrepancies before relaxing it.
- Treat strong dependence on timestep, solver settings, contact jitter, or unrealistic actuation as an unresolved physics issue.

## Record distinct outcomes

Keep independent observations separate from model predictions:

- Predicted stability-envelope violation.
- Actual wheel/contact unloading or loss.
- Measured roll/pitch and an explicitly defined rollover criterion.
- Sliding, using actual motion relative to the intended wheel/ground behavior.
- Collision and obstacle clearance.
- Mission completion and travel time.

Contact loss is not automatically a rollover. An envelope violation is not automatically a collision. Save unsuccessful trials as well as successful ones. Replay initial conditions and fault schedules; recompute each controller's sensor stream from its own resulting motion.

## Stopping can also tip a loaded robot

The governor must constrain longitudinal acceleration/deceleration as well as cornering. Setting a target speed to zero and applying maximum brake force can tip a tall load forward; it is not an instantaneous or universally safe stop.

Compare available distance with the stopping distance achievable under the **combined braking, traction and stability constraints**, including the declared response delay. If obstacle avoidance and stability cannot both be satisfied, mark the state infeasible, retain the failure, and execute the explicitly defined best available response. Do not claim the controller can overcome an impossible initial condition.

Compare a fixed conservative controller using the worst declared payload profile with the adaptive controller using valid actual profile information. Match initial conditions and event schedules; report completion and throughput as well as safety-related outcomes. Stopping forever is not a successful delivery.

## Decision at 48 hours

**Go: commit stability to the core** only when the simple physical model passes the analytical, contact, motion and timestep checks, and the actual QNX-to-simulator control path works. Keep the committed scope to flat ground, known rigid payloads, one robot and one route. Next add automatic failure search/reduction/replay; sliding ballast remains optional future work.

**Physics no-go:** retain payload-aware braking, failure search/reduction/replay and QNX process resilience as the core. Keep anti-tip control as documented future work. Do not present a tipping animation as validated dynamics.

**QNX integration no-go:** pause new features and fix the actual target/bridge path first. Neither a polished dashboard nor a more complex physics model substitutes for competition-specific integration evidence.

## Primary references

- [MIT Underactuated Robotics: center of pressure, support polygon and ZMP derivation](https://underactuated.mit.edu/humanoids.html) — includes the assumptions behind the simplified relationship.
- [Papadopoulos and Rey: Force-Angle Measure of Tipover Stability Margin](https://www.tandfonline.com/doi/abs/10.1076/0042-3114%28200001%2933%3A1%3B1-5%3BFT029) — a more general stability treatment; not claimed as implemented.
- [Gazebo Physics: physics simulation concepts](https://gazebosim.org/api/physics/6/physicsconcepts.html) — mass, inertia, forces and dynamics.
- [Gazebo wheel-slip systems](https://gazebosim.org/api/sim/10/wheel_slip_systems.html) — friction/slip behavior; use documentation matching the selected installed version before implementing APIs.
- [Gazebo update phases](https://gazebosim.org/api/sim/8/classgz_1_1sim_1_1System.html) — control/physics update order and simulation time.
- [QNX periodic timers and pulses](https://qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/t/timer_create.html) — a proposed control/supervision building block, not evidence of existing integration.

## Gate review on 23 November 2026

The **physics component passed** for the declared flat, rigid, three-profile model with its selected solver and steering settings. The native QNX gate also passed on November 23. The integrated decision commits this restricted demonstration within the original 48-hour window. [Native gate](QNX_INTEGRATION_GATE.md) · [22 native Gazebo missions and fault trials](../results/qnx_curved_replicates/report.md)

| Criterion | Observed evidence | Scope |
|---|---|---|
| Static properties and settle | Eight one-second drops passed the mass, combined COM, full inertia, contact XY, reaction, penetration, speed and tilt checks. | Four configurations at 1 and 2 ms. The shapes and masses are declared original engineering inputs. |
| Quasi-static stability and slip | Signed COM pulls unloaded the supported edge close to the predicted force at both timesteps. Under the softer contact setting the initial solver instead drifted 2 cm on four low-profile trials. Four NoSlip postprocessing iterations restored all 24 dry-floor classifications across both compliance settings, and all 12 low-friction positive controls still slid. | Independent MuJoCo normals, position and orientation. Solver parameters affect sustained slip. |
| Moving response | Six gentle Gazebo turns tracked 0.90 m/s and approximately 0.625/m. Six straight braking trials consumed 0.49–0.55 m. The high-speed maneuver rolled both raised configurations at both timesteps. The low configuration stayed upright. | Finite spin and steering torques in Gazebo DART. Wheel-to-ground gaps and surface velocities measure separation and slip. Moving-wheel normal forces were not instrumented. |
| Discretization and replay | Initial coarse steering had large tracking error. Replacing the derivative gain using wheel/knuckle inertia and holding acceptance criteria fixed brought the 1 and 2 ms gentle curves into agreement. Two decisive 1 ms traces repeated byte-for-byte on this installation. | Post-roll trajectories differ between steps. The stable classification applies to the specified maneuver. |
| Routing and producer loss | All six governed combinations docked on the Windows loopback service and each docked three times with the native QNX service. Both raised nominal cases rolled in the native matrix. Killing the moving guest governor triggered finite host braking and mission incompletion. | Native LW2 matrix uses Gazebo at 2 ms, packet-correlated QNX decisions and a 100 ms command lease. Individual risk flags and independent physical observations remain available. |

No hardware floor, real cargo sensor, calibrated tire compound, arbitrary CAD distribution or collision contact with a wall was measured. The docking boundary is a virtual line. Individual metric failures, solver changes, preregistered tolerances, raw traces and assumptions remain available in the component records. [Mechanics and criteria](MECHANICS.md) · [Automated component checks](../results/physics_setup/gate-check.json) · [Actual network missions](NETWORK_MISSION.md)
