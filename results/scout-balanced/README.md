# The whole transfer on a balanced scout, with QNX issuing the commands

The [fall study of the guided hands](../scout-arm/README.md) ended at 29 s, before the scout reaches the receiving support. This study runs the **whole transfer**: pick a loose specimen up, carry it through a 320 mm doorway to a receiving support 1.05 m away, lower it, let go, withdraw and settle. A pilot showed that the scout of that study could not do it. Its lift column stands on one side, the scout has no heading control, and it turned slowly from the pickup on. Two steel weights inside the shell now balance the column. **44 runs** on that scout were registered before the first of them: 30 under host control at solver steps of 2, 1 and 0.5 ms, and 14 in which a native QNX 8.0.0 process issued every wheel torque and lever reference.

**What happened.** In all 24 transfers the scout carried the specimen through the doorway in both hands and touched no wall. With 2 g and 4 g it placed the specimen on the receiving support in all 16 runs. **With 8 g it let go beyond the support in all 8 runs and the specimen fell to the floor.** The balance law does not know the load, and the scout stands further forward under a heavier one. At solver steps of 1 and 0.5 ms the scout turned 0.002° at most over a whole transfer. In the 20 falls the scout stood up with its levers in all 10 runs, stayed down with wheels only in all 10, and kept the specimen in its hands in all 20. In the 14 QNX runs all 46,300 replies equal the host law bit for bit.

All 14 registered expectations were met. Two of them expected a shortfall, and both shortfalls occurred: the 8 g specimen ends on the floor, and the registered lift predicate is not met at 1 and 0.5 ms. **No transfer meets all four registered handling predicates at once.**

| Carrying, 4 g at 12.00 s | Placed, 4 g at 38.50 s | 8 g at 38.50 s: on the floor |
|---|---|---|
| ![The balanced scout carrying the 4 g specimen](view/carry.jpg) | ![The 4 g specimen on the receiving support, hands withdrawn](view/placed.jpg) | ![The 8 g specimen on the floor beyond the receiving support](view/overshoot-8g.jpg) |

The pictures are the recorded Gazebo link shapes of the three QNX-commanded transfers at the 1 ms step, drawn by the [replay page](../../submission/LoadWise-Rover.html#scout/qnx). Choose **Pick, carry & place** under Course there.

## What changed in the model

[`gazebo_bridge/scout_balanced_model.py`](../../gazebo_bridge/scout_balanced_model.py) takes the model of the guided hands unchanged and fixes two weights to the body. Positions are in the body frame, from the axle: forward, to the left, up.

| Weight | Position | Size | Mass |
|---|---|---|---|
| High, on the left | +20.4, +50.0, +62.0 mm | 6 × 6 × 8.1 mm, steel at 7850 kg/m³ | 2.29 g |
| Low, on the right | −20.4, −50.0, +12.0 mm | 6 × 6 × 8.1 mm, steel | 2.29 g |

- **Why the scout turned.** The lift column stands on the right. An aft trim puts the centre of mass back on the centre plane, and the scout stands and falls as it should. Its mass is still not mirror symmetric: over the whole scout Σ x·y dm = −4,668 g·mm² and Σ y·z dm = −5,715 g·mm², so pitching is coupled to roll and yaw. A balancing scout pitches all the time, both wheels get the same torque, and nothing brings the heading back.
- **The weights.** Two equal bars at mirrored positions, one high on the left and one low on the right. Their mass and their position along the scout follow from two conditions: both sums are zero. They add nothing to the first moments, so the centre of mass stays where it was. Both lie inside the 76 × 128 × 66 mm shell. The scout weighs 410.29 g against 405.71 g.
- **Balanced for mirrored hands.** The sums are zero with both hands in mirrored positions, which the schedule always commands.
- **Unchanged.** The 100 Hz balance law and its registered gains, the rest and upright gates, the lever servo, the six hand servos, the fixtures and the specimen shape. A transfer follows the [registered factory handling schedule](../scout-live/handling/plan.json) to 38.5 s. A fall follows the [fall study](../scout-arm/plan.json) to 29 s.

## What was run

| Course | Factors | Host control | QNX commands |
|---|---|---|---|
| Transfer | Specimen of 2, 4 or 8 g, same shape | 2, 1 and 0.5 ms, two repeats: 18 runs | 2 and 1 ms: 6 runs |
| Fall with the 4 g specimen | Backward or forward · levers or wheels only | 2, 1 and 0.5 ms: 12 runs | 2 and 1 ms: 8 runs |

Nothing pushes the scout in a transfer, and its levers stay folded. A fall is the registered moment of 0.08 N m about the pitch axis from 17.00 s for 0.08 s.

The plan, the model, the trial code, the QNX adapter, the series runner and the analysis were committed at `5859e18`, 2026-11-24 15:16:22 UTC, registration time 2026-11-24 15:14:54 UTC. The first registered run started at 15:16:31 UTC and the last ended at 15:55:19 UTC. One fresh Gazebo process per run. No run failed, so there is no `failures/` folder. [Plan](plan.json)

## Results: the transfer

Each row counts the two host runs and, at 2 and 1 ms, the QNX run of the cell. The runs of a cell agree in every column.

| Specimen | Step | Runs | Through the doorway | Deposit | At rest | Lift, smallest rise | Largest turn | QNX replies equal to the host law |
|---|---|---|---|---|---|---|---|---|
| 2 g | 2 ms | 2 host, 1 QNX | 3 of 3 | placed in 3 of 3, 10.5 mm past the centre | 0 of 3 | met, 25.5 mm | 1.1° | 3,850 of 3,850 |
| 4 g | 2 ms | 2 host, 1 QNX | 3 of 3 | placed in 3 of 3, 27.1 mm past the centre | 0 of 3 | not met, 1.7 mm | 0.5° | 3,850 of 3,850 |
| 8 g | 2 ms | 2 host, 1 QNX | 3 of 3 | on the floor in 3 of 3, released 73.3 mm past the centre | 3 of 3 | met, 24.3 mm | 13.7° | 3,850 of 3,850 |
| 2 g | 1 ms | 2 host, 1 QNX | 3 of 3 | placed in 3 of 3, 10.7 mm past the centre | 3 of 3 | not met, 0.5 mm | 0.000° | 3,850 of 3,850 |
| 4 g | 1 ms | 2 host, 1 QNX | 3 of 3 | placed in 3 of 3, 27.8 mm past the centre | 3 of 3 | not met, 0.5 mm | 0.001° | 3,850 of 3,850 |
| 8 g | 1 ms | 2 host, 1 QNX | 3 of 3 | on the floor in 3 of 3, released 63.2 mm past the centre | 3 of 3 | not met, 0.4 mm | 0.001° | 3,850 of 3,850 |
| 2 g | 0.5 ms | 2 host | 2 of 2 | placed in 2 of 2, 10.8 mm past the centre | 2 of 2 | not met, 0.5 mm | 0.002° | not run |
| 4 g | 0.5 ms | 2 host | 2 of 2 | placed in 2 of 2, 27.9 mm past the centre | 2 of 2 | not met, 0.5 mm | 0.000° | not run |
| 8 g | 0.5 ms | 2 host | 2 of 2 | on the floor in 2 of 2, released 65.1 mm past the centre | 2 of 2 | not met, 0.4 mm | 0.000° | not run |

*Through the doorway* is the registered passage predicate: axle and specimen cross both door faces in order with both pads on the specimen, at least 20 mm from the door faces, without wall contact. *Placed* is the registered deposit predicate: more than 0.90 m of net transfer, the specimen inside the footprint of the receiving support, within 1.5 mm of its top and supported by it alone in at least 90% of 36.5 to 38.4 s, the scout upright. *At rest* is the registered predicate of the same name: both pads at least 6 mm clear, specimen slower than 18 mm/s and drifting less than 8 mm, axle slower than 30 mm/s. *Lift* is the registered lift predicate: 14 mm of rise throughout 5.70 to 6.55 s with both pads on the specimen. The column gives the smallest rise in that window.

- **Pickup.** At 1 and 0.5 ms the specimen leaves the pickup support at 4.82 to 4.91 s. The pad ledges still touch that support when the proof window opens at 5.70 s: until 5.88 to 5.92 s with 2 g and 4 g and until 7.22 to 7.25 s with 8 g. The rise in the window is 0.4 to 0.5 mm at its smallest and the lift predicate is not met in all 15 runs. The specimen is lifted afterwards and carried at full height. At 2 ms the ledges leave the support at 4.94 s with 2 g and at 5.06 s with 8 g, and the predicate is met. With 4 g they leave at 5.84 s and it is not. The earlier hands missed it the same way at 1 ms, with a rise of 1.17 mm ([handling study](../scout-live/handling/README.md)).
- **Doorway.** The specimen passes the first door face at 13.00 to 13.96 s and the second at 21.34 to 22.04 s, with both pads on it at every control tick in between. The smallest distance to a door face is 43.0 mm at 1 and 0.5 ms and 38.1 to 43.0 mm at 2 ms.
- **Deposit, 2 g and 4 g.** The pads let go at 33.60 s and the specimen meets the support at 33.63 s. It ends 10.5 to 10.8 mm past the centre of the support with 2 g and 27.1 to 27.9 mm with 4 g, within 0.06 mm of the centre line. The support reaches 42.5 mm past its centre and the specimen is 27 mm long, so with 4 g its leading face ends 1.1 to 1.9 mm from the edge.
- **8 g.** The scout stands further forward and lets go 63.2 to 73.3 mm past the centre, beyond the edge of the support. The specimen never touches the support and reaches the floor at 33.75 to 33.78 s. On the way down it brushes the pad ledges at 1 and 2 ms, and at 2 ms it also strikes the shell at 33.71 s. The earlier hands did the same at both steps of their [mass study](../scout-live/payload-weights/README.md).
- **2 g at the 2 ms step.** In that mass study the earlier hands lost the 2 g specimen in the passage at 2 ms. Here it was placed in all three runs at that step.
- **At rest.** At 1 and 0.5 ms the predicate is met in all 15 runs. At 2 ms it is not met with 2 g and 4 g: the largest speed reading of the specimen in the window is 19.62 mm/s against the limit of 18 mm/s, while the specimen drifted 0.04 mm. The same reading is 9.81 mm/s at 1 ms and 4.91 mm/s at 0.5 ms, which is 9.81 m/s² times the solver step each time.
- **Heading.** At 1 and 0.5 ms the scout turned 0.002° at most and left its line by 0.0005 mm at most in 38.5 s. At 2 ms the grasp is rougher: it turned 1.1° with 2 g, 0.5° with 4 g and 13.7° with 8 g, and left its line by 0.6, 0.1 and 6.9 mm. In the pilots most of that turn came after the release, while the hands withdrew.
- **Guides and fixtures.** No guide touches the pickup or the receiving fixture in any run. The pad ledges do, as registered. With 2 g and 4 g both ledges touch the receiving support from 32.62 s to 33.61 s, in all 16 runs.
- **Repeats.** In [audit.json](audit.json) the two host repeats and the QNX run of a cell report the same outcomes and the same contact times. Their pose measures differ by at most 1.6 × 10⁻⁶ degrees and 1.0 × 10⁻⁹ m.

## Results: the falls

| Fall, response | Step | Host control: rest | Rest angle | Host control: upright | Host control: specimen | QNX commands: rest, upright, specimen | QNX replies equal to the host law |
|---|---|---|---|---|---|---|---|
| Backward, levers | 2 ms | 17.57 s | −90.0° | 20.90 s | held | 17.57 s, 20.90 s, held | 2,900 of 2,900 |
| Backward, wheels only | 2 ms | 17.57 s | −90.0° | stayed down | held | 17.57 s, stayed down, held | 2,900 of 2,900 |
| Forward, levers | 2 ms | 17.41 s | 75.8° | 20.36 s | held | 17.41 s, 20.36 s, held | 2,900 of 2,900 |
| Forward, wheels only | 2 ms | 17.41 s | 75.8° | stayed down | held | 17.41 s, stayed down, held | 2,900 of 2,900 |
| Backward, levers | 1 ms | 17.57 s | −90.0° | 20.90 s | held | 17.57 s, 20.90 s, held | 2,900 of 2,900 |
| Backward, wheels only | 1 ms | 17.57 s | −90.0° | stayed down | held | 17.57 s, stayed down, held | 2,900 of 2,900 |
| Forward, levers | 1 ms | 17.41 s | 76.5° | 20.36 s | held | 17.41 s, 20.36 s, held | 2,900 of 2,900 |
| Forward, wheels only | 1 ms | 17.41 s | 76.5° | stayed down | held | 17.41 s, stayed down, held | 2,900 of 2,900 |
| Backward, levers | 0.5 ms | 17.58 s | −90.0° | 20.91 s | held | not run |  |
| Backward, wheels only | 0.5 ms | 17.58 s | −90.0° | stayed down | held | not run |  |
| Forward, levers | 0.5 ms | 17.42 s | 76.3° | 20.38 s | held | not run |  |
| Forward, wheels only | 0.5 ms | 17.42 s | 76.3° | stayed down | held | not run |  |

Times are simulated seconds. *Rest* is the registered gate: at least 75° over, shell within 0.6 mm of the floor, pitch rate at most 0.17 rad/s, for 21 control ticks. *Upright* is the registered dwell: within 3° and slower than 0.04 m/s with the levers folded, for 51 ticks. *Held* means that the specimen never touched the floor and that both pads touched it in at least 85% of the last half second.

- **The outcomes are those of the fall study.** Levers: upright in all 10 runs. Wheels only: down in all 10. Specimen: held in all 20, with both pads on it at every control tick from the push to 29 s.
- **Straighter at the push.** The scout has turned 0.0007° at most and left its line by 0.004 mm at most when the push comes. Before the weights it had turned up to 0.8° and drifted up to 3.8 mm.
- **Backward.** The body passes −93.2° to −93.6° and rests on its back at −90.0°. No part of the arm touches the floor: the closest is the tail of a forearm rail, 15.9 to 17.1 mm above it. The specimen's lowest point is 52.0 to 53.5 mm above the floor.
- **Forward.** The two pad ledges meet the floor at 17.14 s. The scout rests on wheels, shell edge and hands at 75.8° at the 2 ms step, 76.5° at 1 ms and 76.3° at 0.5 ms. The specimen stays between the pads, 11.5 to 14.0 mm above the floor at its lowest. With the levers the pads leave the floor at 18.29 to 18.30 s.

## What was expected before the runs

| Registered expectation | Result |
|---|---|
| At 1 and 0.5 ms the scout turns less than 0.1 degree and stays within 1 mm of its line: over a whole transfer, and up to the push in a fall | Met, 15 transfers and 12 falls |
| In every transfer the scout carries the specimen through the doorway as registered and touches no wall and not the carrier | Met, 24 of 24 |
| With the 2 g and the 4 g specimen every transfer meets the registered deposit predicate | Met, 16 of 16 |
| After those deposits at 1 and 0.5 ms both hands are withdrawn and scout and specimen are at rest | Met, 10 of 10 |
| With the 8 g specimen the scout stands further forward, releases beyond the receiving support and the specimen ends on the floor | Met: on the floor in 8 of 8 |
| At 1 and 0.5 ms the registered lift predicate is not met | Met: not met in 15 of 15 |
| Every fall run carries the specimen to the push, falls the way the moment pushes and meets the registered rest gate | Met, 20 of 20 |
| Every lever run reaches the upright dwell. No wheels-only run does | Met, 10 of 10 and 0 of 10 |
| In every fall run the specimen never touches the floor and both pads hold it at the end | Met, 20 of 20 |
| No guide touches the pickup or the receiving fixture in any run | Met, 44 of 44 |
| The two host repeats of a transfer cell agree on passage, deposit and where the specimen ends | Met, 9 of 9 cells |
| For each specimen the transfers at 2, 1 and 0.5 ms agree on those three outcomes. For each direction and response the falls agree on righting, holding and floor contact | Met, 3 specimens and 4 fall cases |
| In each QNX run every reply equals the reference law and the host build: 3,850 in a transfer, 2,900 in a fall | Met, 14 of 14 |
| Each QNX run agrees with the host runs of its cell on the same outcomes | Met, 14 of 14 |

Every expectation held in the pilot runs of the registered model as well, so none of them was at risk of failing by surprise. What the study adds to the pilots is the repeats, the QNX runs and a registered analysis.

## On QNX

[`runtime/scout_balanced_qnx.py`](../../runtime/scout_balanced_qnx.py) runs one trial. It uploads the governor to a fresh directory on the guest, reads it back and compares its SHA-256, runs the guest fixtures and then puts the guest in the loop: every 10 ms of simulated time the host sends the measured state, waits for the reply and applies it. Transport, session and fixtures are those of the [first native trials](../scout-native/README.md). The governor is the binary of the [service series](../scout-interference/README.md) and of the fall study, SHA-256 `45de4bb9de032939…`.

**What QNX decides in a transfer.** The governor is configured with a disturbance time of 1000 s, which a 38.5 s transfer never reaches. It issues the balance torque of all 3,850 control ticks and never leaves its handling phase. In a fall it also detects the fall and the rest, issues the lever reference and decides the wheel catch and the upright dwell, as before.

| Measure | Fourteen QNX runs |
|---|---|
| Replies | 3,850 in each of 6 transfers and 2,900 in each of 8 falls, 46,300 in all |
| Equal to the unmodified host law, which ran as a shadow | 46,300, bit for bit |
| Equal to the reference law in Python, checked from the kept exchange | 46,300 |
| Reproduced by the host build of the same C++ from the kept requests | 46,300 |
| Guest fixtures before each trial | 440 law replies, 21 rejected streams, a stalled governor answered by `ETIMEDOUT` after 100 to 132 ms and a zero-torque line |
| SSH round trip on the host clock | median 1.08 to 1.22 ms, 95th percentile 1.50 to 1.61 ms, longest 2.58 to 6.73 ms |
| `MsgSend` to reply on the guest cycle counter | mean 40.6 to 47.4 µs |

The six hand servos, the lever servo, the travel and hand schedule, the disturbance and the physics run on the host. Round-trip time is host time, message time is guest time and the trial runs on simulated time. They are not subtracted from each other.

## What the pilots found

None of this is a result. The pilots shaped the model and the expectations before the registration, and the plan lists them. Their summaries, computed with the analysis of this study, are in [pilot/summaries.json](pilot/summaries.json).

| Pilot design | Runs | What happened | What it changed |
|---|---|---|---|
| *guided-without-weights*: one transfer with the model of the fall study, 4 g, 1 ms | 1 | From the pickup on the scout turned at 0.07° a second. At the receiver the specimen was 18.0 mm off the centre line. The left pad ledge came down on the receiving support at 32.6 s and stayed there, the scout was pushed back and turned to 8.7°. The specimen did end on the support, 3 mm from its edge | The two weights |
| *weights-first-build*: the same transfer with two weights added by a scratch script | 1 | The scout turned 0.001° at most and placed the specimen with both hands | The model source |
| *registered-model*: every transfer cell once and five falls | 14 | As in the registered runs | The expectations on heading and on rest are stated for 1 and 0.5 ms. The 8 g overshoot and the unmet lift predicate are registered as expected |
| *pipeline*: one host transfer at 0.5 ms and one QNX-commanded transfer at 1 ms | 2 | Exercised the series runner and the QNX adapter. 3,850 replies equal to the host law, governor in its handling phase throughout | Nothing |

## Limits

- One flat floor, rigid boxes, exact simulated poses and joint readings. Gazebo Sim 8 with DART on one Windows workstation. No hardware.
- **No heading control.** Both wheels get the same torque. The weights remove the cause of the turn that was found, and nothing corrects a turn from any other cause. At the 2 ms step the scout turned up to 13.7°.
- **No load compensation.** The balance law does not know the specimen mass. With 8 g the scout stands far enough forward to miss the support. With 4 g the specimen ends 1.1 to 1.9 mm from its edge.
- **No transfer meets lift, passage, deposit and rest at once.** At 1 and 0.5 ms the lift predicate is not met. At 2 ms the rest predicate is not met with 2 g and 4 g, and with 8 g there is no deposit.
- The pickup still depends on the pad ledges rubbing the pedestal, as registered.
- The forward rest angle at the 2 ms step is 75.8°, 0.8° above the 75° gate of the governor. A scout that came to rest on its hands below 75° would not be recognised as fallen and would not deploy its levers.
- The grip holds because of a declared friction of 6.9 mN in each grip slide. No sweep of that friction was run.
- The weights are boxes fixed to the body at declared positions. Their mounts are not modelled, and they balance the scout only while both hands are in mirrored positions.
- Self-collision of the scout is off, as in the fall study.
- The QNX target is a VirtualBox guest. The transport is lockstep over SSH and makes no timing claim. The hand and hinge servos and the physics run on the host.
- Raw solver contact packets are not in the repository. Their SHA-256 is in each run's record, with every named contact pair and its times.

## Reproduce

These commands ran on Windows x64 with Python 3.14 from the Gazebo environment, in this order. `<pixi>` stands for `pixi run --locked --manifest-path %LOCALAPPDATA%\LoadWise\gazebo-harmonic\pixi.toml`.

```powershell
<pixi> python runtime/scout_balanced_series.py host
<pixi> python runtime/scout_balanced_series.py qnx --owner-config <operator-local.json>
.venv/Scripts/python.exe runtime/check_scout_balanced.py --write
.venv/Scripts/python.exe runtime/check_scout_balanced.py --check
```

The last command needs only Python and a host build of the governor (`python runtime/build_scout.py`) and runs in host CI. It checks every kept file against its digest, rebuilds each recorded world from the model source and compares it byte for byte, recomputes the summary of every kept recording, replays all 14 exchanges with the guest through the reference law and through the host build of the same C++, and compares the result with [audit.json](audit.json).

One run on its own, into a new folder:

```powershell
<pixi> python gazebo_bridge/scout_balanced_trial.py place --out build/place-4g --mass-g 4 --step 0.001
.venv/Scripts/python.exe runtime/check_scout_balanced.py --summarise build/place-4g
```

## Files

| Path | Content |
|---|---|
| [plan.json](plan.json) | The registration: model, courses, runs, measures, expectations, rules, pilots |
| [audit.json](audit.json) | Every run's outcome and the 14 expectations |
| `host/place-<mass>-<step>-r<n>/`, `host/fall-<fall>-<response>-<step>/` | 30 host runs: `combined.json` (the run's record with digests), `summary.json` (its measures), `contact-times.json.gz` (every named contact pair with its times). The first run of each 0.5 ms cell also keeps `world.sdf` and `control.ndjson.gz` |
| `native/place/<mass>-<step>/`, `native/fall/<fall>/<response>-<step>/` | 14 QNX runs: `native.json` (guest identity, build, fixtures, timings), `exchange.jsonl.gz` (every request and reply), `summary.json`, and `motion/` with the world, the 100 Hz control journal, the 25 Hz display frames and the contact times |
| [pilot/summaries.json](pilot/summaries.json) | The 18 recorded pilot runs |
| `view/` | The three pictures above |
