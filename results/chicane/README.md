# Chicane field trial

A 48 kg cargo rover approaches a stationary barrier on a flat aisle. A second barrier four metres farther on blocks the opposite side. When should the engineer release the left–right maneuver? In the 2 ms trial, the early release cleared both barriers and returned the rover to its dock in 12.76 s. Late release caused the right-front tire to strike the first barrier 144 ms after the planner switched paths. [Frozen plan](plan.json) · [Independent audit of all eight runs](audit.json)

| Host Gazebo run | Maneuver released | Station A / B / return, lateral position | Minimum swept-envelope gap | Solver and mission result |
|---|---:|---|---:|---|
| [Empty aisle](data/empty-2ms/mission.json) | Straight | Lane gates optional | — | Docked at 11.84 s |
| [Hold course](data/hold-2ms/mission.json) | Straight | No station reached | −42 mm | First contact at 2.976 s, both front tires contacted A during the run, stalled |
| [Early](data/early-2ms/mission.json) | 1.22 s | +0.903 / −0.900 / +0.009 m | +444 mm | Zero named barrier contacts, all gates valid, docked at 12.76 s |
| [Late](data/late-2ms/mission.json) | 2.82 s | No station reached | −12 mm | Right-front tire touched A at 2.964 s, stalled |

Both integration steps produced the same four pass/fail outcomes. At 1 ms the early gap was +445 mm and the late contact began at 2.962 s. Negative geometric values refer to intersection of a horizontal bounding rectangle with a solid's plan footprint. The signed value is separate from the Gazebo solver contact message. [1 ms early](data/early-1ms/mission.json) · [1 ms late](data/late-1ms/mission.json) · [Late contact entity names and packet digest](data/late-2ms/contacts.json)

Two additional 2 ms trials used the QNX x86_64 guest for speed and steering decisions while Gazebo advanced the world on the host. The early run used 1,276 replies and docked at 12.76 s. The late run used 484 replies and its right-front tire contacted block A at 2.964 s. Each run has a separate native transcript, Gazebo trajectory and contact stream. [Early target receipt](qnx-early-2ms/native-session/native.json) · [Late target receipt](qnx-late-2ms/native-session/native.json)

## Course and controls

The flat road is 3.30 m wide. The fixed 0.38 × 1.74 × 0.65 m collision boxes sit at x = 3 and 7 m. Positive y is left. The occupied course requires the rover's center to pass the first station at y ≥ +0.60 m and the second at y ≤ −0.60 m. It must return within 0.25 m of center at x = 10 m. Docking at x = 11 m requires position, heading and speed limits held for 0.30 s. The full frozen bounds are in the plan. A physically stopped rover still needs the gates, dock and clearance criteria to pass.

A raised 30 kg rigid cargo box is secured to the 18 kg rover assembly. The control cycle is 20 ms. One C++ speed decision and one coupled curvature decision are applied after an 80 ms simulated delay. Gazebo advances four independently steered wheels under bounded steering and wheel torque. It evolves the base, rack orientation, wheel speeds and contact constraints. All cases request at most 1.10 m/s. Early and late differ only in the x-coordinate at which tracking switches from the centerline to the known marked path. Release is a controlled experiment input. Real obstacle sensing, physical emergency-control validation and loose-load dynamics would need separate tests. [World generator](../../sim/chicane_world.py) · [Trial code](../../gazebo_bridge/chicane_trial.py)

The three occupied runs share identical world bytes at each integration step. The first 61 recorded poses match up to the early release. Over the complete run, the acceptance check also requires roll and pitch within 15°, the upright wheel envelope to stay inside the painted lateral edges and positive geometric obstacle clearance. A 60° body-angle threshold separately terminates a rollover. A stationary rover with an outstanding drive request terminates as stalled after at least 1.2 s of negligible x progress. Original terminal causes, failed checks and the final observation are in every mission receipt.

## Read or reproduce a result

From the repository root, this command uses the Python standard library. It checks canonical source and experiment hashes, the obstacle solids, all position samples, ordered gate crossings, 80 ms delayed commands, positive solver contacts from the raw protobuf packets, the terminal dock dwell and the sign of an independently reconstructed swept gap.

```powershell
python gazebo_bridge/chicane_audit.py --check
```

For each Gazebo time step, the host evaluates separating axes of the upright 840 × 600 mm vehicle rectangle against both obstacles. Between consecutive observed poses the swept estimate subtracts center translation plus the circumscribed radius times absolute yaw change. This bounds intermediate motion under the specified straight-translation and shortest-rotation interpolation. The trace retains the minimum at solver resolution during each 20 ms interval. The audit separately reconstructs the vehicle corners at 20 ms from archived quaternions, projects both polygons and computes its own coarser swept estimate. For the early 2 ms run, its measured minimum is +423 mm. The solver contacts come from a sensor on each solid with named collisions and original gz-msgs packets. An empty journal alone cannot establish clearance.

The documented Windows Gazebo/Pixi installation and host C++ route executable are required for a new physical simulation. Use a new output folder. These commands were exercised with the repo's locked Gazebo environment and host executable, across four cases at both 0.002 and 0.001 s.

```powershell
$px = "$env:LOCALAPPDATA\pixi\bin\pixi.exe"
$mf = "$env:LOCALAPPDATA\LoadWise\gazebo-harmonic\pixi.toml"
& $px run --locked --manifest-path $mf python gazebo_bridge/chicane_trial.py --case early --step .002 --out build/replay-chicane-early
python gazebo_bridge/chicane_audit.py --run build/replay-chicane-early
```

Inside each folder, `trace.csv` holds center pose, body angles, horizontal speed, signed curvature, force, interventions and interval clearance. `poses.json.gz` holds unrounded base and four wheel poses. `commands.json.gz` holds correlated C++ requests and replies. `world.sdf` is the retained physics world. `contacts.json` names solver entities and `contact-packets.json.gz` contains the original gz-msgs messages. Milliseconds in this study always refer to simulation time. The eight runs under `data/` used a Windows host C++ governor. [Gazebo prerequisites](../../sim/README.md)
