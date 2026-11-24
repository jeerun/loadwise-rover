# Scout with guided hands, pushed over backward and forward

The two-wheel scout carries a loose 4 g specimen in two hands. In the model used so far each hand hung from three slide joints with no member between it and the body, and the scout had only been pushed backward. Here every slide has a rigid guide that collides, and the loaded scout is pushed over **backward and forward**. **44 runs** were registered before the first of them: 36 under host control at solver steps of 2, 1 and 0.5 ms, and 8 in which a native QNX 8.0.0 process issued every wheel torque and lever reference.

**What happened.** In all 44 runs the scout picked the specimen up, carried it and fell the way it was pushed. With its levers it stood up again in all 22 runs: 3.34 s after it came to rest on its back, and 2.94 to 2.97 s after it came to rest on its hands. With wheels only it stayed down in all 22. **The specimen stayed in the hands in all 44 runs and never touched the floor**, at every solver step. In the eight QNX runs all 23,200 replies equal the host law bit for bit. All nine registered expectations were met.

| Before: hands on three slide joints, nothing under them | Here: one lift column, a cross-arm, rail tails and pad rods |
|---|---|
| ![The earlier hand model while carrying](view/earlier-hands.jpg) | ![The guided hands while carrying](view/guided-hands.jpg) |

Both pictures are the recorded Gazebo link shapes at 12.00 s, drawn by the [replay page](../../submission/LoadWise-Rover.html#scout/qnx) as it stood for this study. That page now shows the balanced scout of the [later study](../scout-balanced/README.md). Left: the 1 ms lever run of the [first native trials](../scout-native/README.md). Right: the 1 ms backward lever run of this study.

## What changed in the model

[`gazebo_bridge/scout_arm_model.py`](../../gazebo_bridge/scout_arm_model.py) takes the model of the first native trials and adds to it. Sizes are millimetres.

| Slide | Guide | On link | Size | Mass |
|---|---|---|---|---|
| Lift, 110 mm | One column, from inside the body to above the highest carriage position | Right lever mount | 4 × 6 × 126 | 2.72 g, new |
| Lift | Cross-arm that joins both carriages to the column, one half on each | Each carriage | 4 × 35 × 4 | 0.50 g of the carriage's 1.2 g |
| Reach, 34.5 mm | A tail, so the rail still spans the carriage at full reach | Each forearm rail | 22 × 4 × 4 | 0.32 g of the rail's 1.5 g |
| Grip, 21.5 mm | A rod, so the pad still spans the forearm tip when fully closed | Each pad | 4 × 24 × 4 | 0.35 g of the pad's 0.8 g |

- **One column, on the right.** The pickup and receiving brackets reach in from the scout's left, 6.5 mm above its body. A column on the left or on the centreline would have to pass through them. The left hand hangs from the cross-arm above the bracket.
- **Mass.** Every guide is a box at 900 kg/m³, the declared density of the lever mounts. The column is new mass. The pieces that ride on a hand are not: each hand link keeps its registered mass and the guide takes its share. The lift servo's weight preload and its 0.16 N limit were registered for that hand, and the first pilot design shows what a heavier hand does. The aft trim link gains 0.58 g and moves 14.5 mm sideways, which puts the resting centre of mass back where it was. Because no moving mass changed, that holds in every pose of the hands. The scout weighs 405.71 g against 402.42 g.
- **Friction in the grip slides.** Each of the two grip slides has the sliding friction of a dry guide: a declared coefficient of 0.25 under the weight a holding slide carries, the 0.8 g pad and half the specimen, 6.9 mN. The third pilot design shows why. Lift and reach slides stay frictionless as registered.
- **Every guide is sensed.** Each new shape and each earlier hand shape has a Gazebo contact sensor, so a guide that touches the floor, a fixture or the specimen is on record.
- **Unchanged.** The 100 Hz balance law and its gains, the rest and upright gates, the lever servo, the six hand servos, the travel and hand schedule, the fixtures, the specimen and the 29 s horizon. The disturbance is the registered moment of 0.08 N m about the pitch axis from 17.00 s for 0.08 s, backward as before or forward with the sign reversed.

**The hands slide and do not turn.** Each hand has three prismatic joints and no hinge. When the body lies on its back the hands point straight up with it, and that is what the replay shows.

## What was run

| Factor | Levels |
|---|---|
| Fall | Backward, forward |
| Response after the scout rests | Both levers swing to the face it lies on, then the wheels catch · wheels only, the control |
| Solver step | 2 ms, 1 ms, 0.5 ms under host control · 2 ms, 1 ms on QNX commands |
| Repeats | Three under host control · one on QNX commands |

The plan, the model, the trial code and the analysis were committed at `f3c977a`, 2026-11-24 13:49:49 UTC, registration time 2026-11-24 13:49:26 UTC. The first registered run started at 13:50:03 UTC and the last ended at 14:24:15 UTC. The host series ran in three passes, each pass running every cell once, one fresh Gazebo process per run. The QNX runs followed. [Plan](plan.json)

## Results

| Fall, response | Step | Host control: rest | Host control: upright | Host control: specimen | QNX commands: rest, upright | QNX commands: specimen | QNX replies equal to the host law |
|---|---|---|---|---|---|---|---|
| Backward, levers | 2 ms | 17.55 s | 3 of 3, at 20.89 s | held in 3 of 3 | 17.55 s, 20.89 s | held | 2,900 of 2,900 |
| Backward, levers | 1 ms | 17.61 s | 3 of 3, at 20.95 s | held in 3 of 3 | 17.61 s, 20.95 s | held | 2,900 of 2,900 |
| Backward, levers | 0.5 ms | 17.58 s | 3 of 3, at 20.92 s | held in 3 of 3 | not run | | |
| Backward, wheels only | 2 ms | 17.55 s | 0 of 3 | held in 3 of 3 | 17.55 s, stayed down | held | 2,900 of 2,900 |
| Backward, wheels only | 1 ms | 17.61 s | 0 of 3 | held in 3 of 3 | 17.61 s, stayed down | held | 2,900 of 2,900 |
| Backward, wheels only | 0.5 ms | 17.58 s | 0 of 3 | held in 3 of 3 | not run | | |
| Forward, levers | 2 ms | 17.41 s | 3 of 3, at 20.35 s | held in 3 of 3 | 17.41 s, 20.35 s | held | 2,900 of 2,900 |
| Forward, levers | 1 ms | 17.41 s | 3 of 3, at 20.37 s | held in 3 of 3 | 17.41 s, 20.37 s | held | 2,900 of 2,900 |
| Forward, levers | 0.5 ms | 17.41 s | 3 of 3, at 20.38 s | held in 3 of 3 | not run | | |
| Forward, wheels only | 2 ms | 17.41 s | 0 of 3 | held in 3 of 3 | 17.41 s, stayed down | held | 2,900 of 2,900 |
| Forward, wheels only | 1 ms | 17.41 s | 0 of 3 | held in 3 of 3 | 17.41 s, stayed down | held | 2,900 of 2,900 |
| Forward, wheels only | 0.5 ms | 17.41 s | 0 of 3 | held in 3 of 3 | not run | | |

Times are simulated seconds. *Rest* is the registered gate: at least 75° over, shell within 0.6 mm of the floor, pitch rate at most 0.17 rad/s, for 21 control ticks. *Upright* is the registered dwell: within 3° and slower than 0.04 m/s with the levers folded, for 51 ticks. *Held* means that the specimen never touched the floor and that both pads touched it in at least 85% of the last half second.

| Backward: on its back at −90.0° | Forward: on its hands at +76.4° |
|---|---|
| ![The scout at rest on its back, 1 ms lever run on QNX commands, 17.80 s](view/back-rest.jpg) | ![The scout at rest on its hands, 1 ms lever run on QNX commands, 17.60 s](view/front-rest.jpg) |

- **Carry.** At the push the specimen is 377 to 378 mm from where it was picked up and 24.6 to 25.5 mm above the pedestal top, with both pads on it in every control tick of the last half second. The scout has drifted 3.8 mm sideways at most and turned 0.8° at most. It touched no wall and not the carrier.
- **Backward fall, 22 runs.** The body passes −93.4° to −93.7°, its shell meets the floor at 17.10 s and it rests on its back at −90.0°. At 17.12 s the specimen meets the cross-arm behind it, for 12 to 180 ms. No part of the arm touches the floor: the closest is the tail of a forearm rail, 15.3 to 16.6 mm above it. The specimen's lowest point is 50.8 to 54.2 mm above the floor.
- **Forward fall, 22 runs.** The shell edge meets the floor at 17.10 s and the two pad ledges at 17.14 s. The scout rests on wheels, shell edge and hands at 76.3° to 76.4°. The specimen is still between the pads, 13.6 mm above the floor at its lowest at the 2 ms step, 10.9 mm at 1 ms and 9.8 mm at 0.5 ms. With the levers the pads leave the floor at 18.28 to 18.29 s. With wheels only they stay on it to the end.
- **Both pads stay on the specimen.** In all 44 runs both pads report contact with the specimen at every control tick from the push to 29 s.
- **Guides and fixtures.** No guide touches the pickup fixture in any run. The pad ledges touch the pedestal during the pickup. The pilots below show that the registered pickup works that way.
- **Solver step.** The three steps agree on every outcome. Event times differ by 0.06 s at most between steps. The forward margin under the specimen shrinks as the step gets finer: 13.6, 10.9 and 9.8 mm.
- **Repeats.** Within each cell the three host repeats, and the QNX run where there is one, report every named contact at the same simulated times. Their pose measures differ by at most 1.3 × 10⁻⁷ degrees and 4.0 × 10⁻⁹ m. This comparison was added after the runs and is in the audit as `agreement_within_cells`. It is not a registered expectation.

### What was expected before the runs

| Registered expectation | Result |
|---|---|
| Every run meets the carry measure at the disturbance | Met, 44 of 44 |
| Every run falls the way the moment pushes, beyond 75 degrees, and meets the registered rest gate | Met, 44 of 44 |
| Every lever run reaches the upright dwell. No wheels-only run does | Met, 22 of 22 and 0 of 22 |
| In every run the specimen never touches the floor and both pads hold it at the end | Met, 44 of 44 |
| No guide touches the pickup or the receiving fixture in any run | Met, 44 of 44 |
| The three host repeats of a cell agree on righting, on holding at the end and on floor contact of the specimen | Met, 12 of 12 cells |
| For each direction and policy the runs at 2, 1 and 0.5 ms agree on the same three outcomes | Met, 4 of 4 |
| In each QNX run all 2,900 replies equal the reference law and the host build | Met, 8 of 8 |
| Each QNX run agrees with the host repeats of its cell on the same three outcomes | Met, 8 of 8 |

Every expectation held in the twelve pilot runs of the registered model as well, so none of them was at risk of failing by surprise. What the study adds to the pilots is the repeats, the QNX runs and a registered analysis.

## On QNX

[`runtime/scout_arm_qnx.py`](../../runtime/scout_arm_qnx.py) runs one trial. It uploads the governor to a fresh directory on the guest, reads it back and compares its SHA-256, runs the guest fixtures and then puts the guest in the loop: every 10 ms of simulated time the host sends the measured state, waits for the reply and applies it. The transport, the session and the fixtures are those of the [first native trials](../scout-native/README.md). The governor is the binary of the [service series](../scout-interference/README.md), SHA-256 `45de4bb9de032939…`.

| Measure | Eight QNX runs |
|---|---|
| Replies | 2,900 in each run, 23,200 in all |
| Equal to the unmodified host law, which ran as a shadow | 23,200, bit for bit |
| Equal to the reference law in Python, checked from the kept exchange | 23,200 |
| Reproduced by the host build of the same C++ from the kept requests | 23,200 |
| Guest fixtures before each trial | 440 law replies, 21 rejected streams, a stalled governor answered by `ETIMEDOUT` after 100 to 117 ms and a zero-torque line |
| SSH round trip on the host clock | median 1.09 to 1.23 ms, 95th percentile 1.53 to 1.59 ms, longest 2.51 to 5.27 ms |
| `MsgSend` to reply on the guest cycle counter | mean 40.4 to 46.5 µs |

The fixtures of the governor and the first native trials contain no forward fall. Here the guest answered four. In the two lever runs it swung the levers forward, and all 11,600 replies of the four runs equal the host law.

The governor decides wheel torque, fall and rest detection, the lever reference, the wheel catch and the upright dwell. The six hand servos, the lever servo, the travel schedule, the disturbance and the physics run on the host. Round-trip time is host time, message time is guest time and the trial runs on simulated time. They are not subtracted from each other.

## What the pilots found

None of this is a result. The pilots shaped the model before the registration, and the plan lists them. Their summaries, computed with the analysis of this study, are in [pilot/summaries.json](pilot/summaries.json).

| Pilot design | Runs | What happened | What it changed |
|---|---|---|---|
| Guides with their own mass on both sides, no trim correction | not recorded | The scout stood about 18 mm further forward and the left pad rose into the pickup bracket | The trim correction |
| The same with the trim corrected | not recorded | The left lift column met the pickup bracket at 8.2 s as the scout drove off | One column, on the right |
| *heavy-hand*: guides adding 7.88 g, of which 1.17 g rode on each hand | 10 | At 1 and 0.5 ms the scout fell, stood up and held the specimen, but the lift stalled for 2.3 s at the pickup. At 2 ms the pickup failed: the scout turned up to 58° and met the south wall at 13.45 s | Guides on a hand take their share of the hand's registered mass |
| *narrow-ledge*: each pad ledge 12 mm instead of 14 mm, to clear the pickup pedestal | 3 | The specimen was lost before the fall at 2 and 0.5 ms and after the scout stood up at 1 ms | Nothing. The ledge is as registered |
| *no-friction*: the registered model with frictionless grip slides | 3 | The scout stood up at all three steps. The two pads and the specimen drifted sideways as one, back and forth by 1.4 mm. The specimen left the hand at 23.19 s (1 ms) and 24.56 s (0.5 ms) and came to rest on the body | Friction in the grip slides |
| *registered-model*, one run per host cell | 12 | As in the registered runs | Nothing |
| *pipeline*: one host run and one QNX-commanded forward fall | 2 | Exercised the series runner and the QNX adapter. 2,900 replies equal to the host law | Nothing |

Two things the pilots showed about the model of the earlier studies:

- **Its pickup has no clearance.** Closed on the 30 mm specimen, each 14 mm pad ledge reaches the side of the 11 mm pedestal exactly. The closing force presses the ledges against the pedestal, and friction holds the hands down. In the registered recording [`scout-combined/lever-1ms`](../scout-combined/lever-1ms) the lift force is at its 0.16 N limit at 5.10 and 5.20 s with the hands stopped near 75 mm, and the hands come free by 5.30 s once the scout has rocked forward. The same ledges centre the grasp on the pedestal: with 2 mm of clearance the pilot lost the specimen.
- **Its hold after a fall rests on mirror symmetry.** Its grip slides have no friction and both pads push with the same saturated 0.22 N, so nothing restrains the pads and the specimen sideways. The earlier model is mirror symmetric and never leans sideways: in `lever-1ms` both closures read 17.0 mm from the moment the scout stands up to 24.4 s. A lift column on one side ends the symmetry, and a real slide has friction.

## Limits

- One flat floor, one 4 g rigid specimen, one disturbance magnitude and time, rigid boxes, exact simulated poses and joint readings. Gazebo Sim 8 with DART on one Windows workstation.
- The forward rest angle of 76.3° to 76.4° is 1.3° to 1.4° above the registered 75° gate of the governor. A scout that came to rest on its hands below 75° would not be recognised as fallen and would not deploy its levers.
- The grip holds because of a declared friction of 6.9 mN in each grip slide. The value follows from a declared coefficient of 0.25. No sweep of that coefficient was run.
- Lift and reach slides have no friction. A carriage that overhangs a column would bind on a real guide at these forces: the registered lift servo has 0.16 N.
- Self-collision of the scout is off, because a guide overlaps its own slide. A guide can therefore pass through the scout's own body in the model.
- The pickup still depends on the ledges rubbing the pedestal, as registered. The receiving fixture is not reached: the study ends at 29 s, before the deposit. The [balanced-scout study](../scout-balanced/README.md) runs the whole transfer and found that this model turns slowly from the pickup on.
- The QNX target is a VirtualBox guest. The transport is lockstep over SSH and makes no timing claim. The hand and hinge servos and the physics run on the host.
- Raw solver contact packets are not in the repository. Their SHA-256 is in each run's record, with every named contact pair and its times.

## Reproduce

These commands ran on Windows x64 with Python 3.14 from the Gazebo environment, in this order. `<pixi>` stands for `pixi run --locked --manifest-path %LOCALAPPDATA%\LoadWise\gazebo-harmonic\pixi.toml`.

```powershell
<pixi> python runtime/scout_arm_series.py host
<pixi> python runtime/scout_arm_series.py qnx --owner-config <operator-local.json>
.venv/Scripts/python.exe runtime/check_scout_arm.py --write
.venv/Scripts/python.exe runtime/check_scout_arm.py --check
```

The last command needs only Python and a host build of the governor (`python runtime/build_scout.py`) and runs in host CI. It checks every kept file against its digest, rebuilds each recorded world from the model source and compares it byte for byte, recomputes the summary of every kept recording, replays all eight exchanges with the guest through the reference law and through the host build of the same C++, and compares the result with [audit.json](audit.json).

One run on its own, into a new folder:

```powershell
<pixi> python gazebo_bridge/scout_arm_trial.py --out build/arm-front --mode lever --direction front --step 0.001
.venv/Scripts/python.exe runtime/check_scout_arm.py --summarise build/arm-front
```

## Files

| Path | Content |
|---|---|
| [plan.json](plan.json) | The registration: model, factors, measures, expectations, rules, pilots |
| [audit.json](audit.json) | Every run's outcome and the nine expectations |
| `host/<fall>-<response>-<step>-r<n>/` | 36 host runs: `combined.json` (the run's record with digests), `summary.json` (its measures), `contact-times.json.gz` (every named contact pair with its times). The first repeat of each 0.5 ms cell also keeps `world.sdf` and `control.ndjson.gz` |
| `native/<fall>/<response>-<step>/` | 8 QNX runs: `native.json` (guest identity, build, fixtures, timings), `exchange.jsonl.gz` (every request and reply), `summary.json`, and `motion/` with the world, the 100 Hz control journal, the 25 Hz display frames and the contact times |
| [pilot/summaries.json](pilot/summaries.json) | The 30 recorded pilot runs |
| `view/` | The two pictures above |
