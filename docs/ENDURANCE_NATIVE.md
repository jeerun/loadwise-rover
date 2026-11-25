# Endurance native motion control

The Windows host reads Gazebo link states and proposes a path-tracking speed and curvature. A QNX 8.0 x86_64 process approves target speed, signed curvature and longitudinal acceleration. Four independent steering joints and four spin joints receive bounded torques from the host's actuator adapter. The packet log binds each applied positive target to the actual QNX command and its originating observation. [Physical adapter](../gazebo_bridge/endurance_plant.py) · [Controller](../route_net/law.hpp) · [Native service](../runtime/governord.cpp)

## Model identity and clocks

The original route service uses LW2. A separate build configuration selects LW3, its compiled profile table and the canonical Endurance model digest. The three placement names are intentionally shared across generations. A digest is the SHA-256 of the full UTF-8 vehicle JSON encoded with sorted keys and compact separators.

| LW3 UDP frame | Fields extending the corresponding LW2 frame (zero-based) |
| --- | --- |
| H, hello | Model ID 4, model digest 5 |
| P, native freshness challenge | Same four-field layout |
| S, observed state and proposed motion | Model ID 22, model digest 23 |
| C, approved control | Model ID 17, model digest 18 |

Wrong-model hello messages do not pair. A current, well-addressed state carrying the wrong configuration puts the native governor into its disarmed state. Response identity is checked again at the actuator before its source-sample lease can be updated. Rearming requires a newer deliberate generation and two distinct healthy observations. Repeated replies cannot extend a sample's 100 ms lease. The deployment probe exercised the previous correct model digest with the current run ID and `low_centered` name. [Native UDP capture](../results/endurance-v2/native-model-rejection.json) · [Versioned native law](../route_net/endurance_law.hpp) · [Host guard](../route_net/client.py)

Simulation time indexes physical states. The host uses its own monotonic clock for command leases, ingress and the supervised process-exit upper bound. QNX uses guest-local time for periodic pulse releases, command age and cadence. Native message passing joins the receiver and governor. Each run retains the actual receiver/governor PIDs, thread states and governor timers reported by `pidin`. [Runtime and IPC implementation](../runtime/governord.cpp) · [Independent host lease](../runtime/wire.py)

## Reproduce on the licensed workstation

Use the portable repository Python, QNX SDP 8.0, C++17 and the project's locked Gazebo Harmonic environment. The experiment used the Windows-hosted QNX x86_64 compiler variant `gcc_ntox86_64`, verified by `q++ -Vgcc_ntox86_64 --version` as toolchain 12.2.0. The guest reported QNX 8.0.0, x86pc, x86_64. Start the verified target, use its own pinned known-hosts entry, and set `LW_OWNER_CONFIG` to the private per-workstation SSH config and `LW_PIXI_MANIFEST` to the existing Gazebo manifest. Use a current passed same-guest proof via `--proof` when reproducing on another target. [Guest setup](QNX_VM_WINDOWS.md) · [Source and binary evidence](../results/endurance-v2/native-build.json)

From the repository root in the QNX SDP environment:

```text
python route_net/build.py --model endurance-v2 --qnx-target gcc_ntox86_64
python -m unittest route_net.test_endurance route_net.test_client
```

In PowerShell use a new output directory for every reproduction. The reviewed native driver refuses to overwrite trials or deployment receipts. The physical plan binds the canonical model hash before execution.

```powershell
$trialRoot = 'build/my-endurance-run'
python -m gazebo_bridge.endurance_campaign --deploy --owner-config $env:LW_OWNER_CONFIG --deployment "$trialRoot/deployment.json"
python -m gazebo_bridge.endurance_identity_probe --owner-config $env:LW_OWNER_CONFIG --deployment "$trialRoot/deployment.json" --stale-deployment results/endurance-v2/native-attempt-01/native-build.json --out "$trialRoot/identity.json"
pixi run --locked --manifest-path $env:LW_PIXI_MANIFEST python -m gazebo_bridge.endurance_campaign --owner-config $env:LW_OWNER_CONFIG --deployment "$trialRoot/deployment.json" --out "$trialRoot/native"
python -m gazebo_bridge.endurance_review --folder "$trialRoot/native" --deployment "$trialRoot/deployment.json"
```

The primary comparison uses a fixed 1 ms physics step, a 20 ms control period and a separate native process per trial. The 0.5 ms validation repeat retains every intermediate physical step even when rendering is disabled. Run `--only raised_offset-adaptive-loss` to replay the scoped guest termination independently. The target supervisor accepts a stop request only for the run and PID it launched. The host continues simulation while the guest process exits and applies finite wheel braking when the last authorized command expires. The previously working LW2 host build remains available via `python route_net/build.py`.

## Interpreting the record

Use `mission.json` for terminal observations and `native.json` for native receipts. An experiment can have fully verified native attribution and still fail the mission. Wheel gap is the geometric signed floor clearance of the oriented physical cylinder. Contact-point speed is kinematic slip for wheels near the plane. These measurements are distinct from the analytical support margin and from load-cell forces. The test route has a virtual docking line and no obstacle impact test. Required operating conditions and the registered acceptance thresholds are in the plan. [Native trial plan](../results/endurance-v2/native-plan.json) · [Original steering failure](../results/endurance-v2/native-attempt-01/README.md)

## Factory transfer results

One 30 kg carton and a 61.64 kg gross vehicle followed the same left-turn approach to a virtual dock. All six conservative and profile-aware trials docked. The low configuration completed the route 0.66 simulated seconds sooner under adaptive control. The raised-offset case took the same time under both policies. Each cell below represents one run with independently sampled native decisions. [Recomputed comparison with IDs and source files](../results/endurance-v2/native/review.json)

| Placement | Nominal | Fixed conservative | Profile aware |
| --- | --- | --- | --- |
| Low centered | Docked, 4.38 s | Docked, 5.74 s | Docked, 5.08 s |
| Raised centered | Timed out at 25.00 s after the host rearm latch | Docked, 5.70 s | Docked, 5.46 s |
| Raised offset | Rollover, 2.92 s | Docked, 5.72 s | Docked, 5.72 s |

In the raised-centered nominal trial the host was already disarmed when the first substantial steering request arose. Its command-to-sample integrity checks passed but its governed-turn integration check failed. The original raised-offset nominal rollover reached 62.29° roll and 0.468 m maximum observed wheel clearance under an active nominal command. The preregistered 0.5 ms raised-offset adaptive repeat docked at 5.78 s and passed the four outcome, timing, speed and wheel-gap tolerances. The two additional nominal predicate repeats use a separately frozen plan. [Nominal repeat plan](../results/endurance-v2/nominal-repeat-plan.json)

The additional 0.5 ms nominal trial reproduced the raised-offset rollover at 2.92 s, with 62.11° roll and 0.467 m wheel clearance. The raised-centered nominal timeout did not reproduce. That fresh run docked at 4.92 s with no moving rearm latch. [Rollover repeat](../results/endurance-v2/validation/raised_offset-nominal-fine/predicate.json) · [Docked repeat](../results/endurance-v2/validation/raised_centered-nominal-fine/predicate.json)

The actual QNX process received SIGTERM at 3.113 m/s. The host lease expired 72.15 ms after the stop request. The host recorded 91 control samples after confirmed guest process exit, including 89 with finite braking. The rover covered 2.610 m along the route from the request to a terminal speed of 0.0029 m/s. The velocity at termination and the remaining lease explain why this distance includes travel before braking. [Native guest exit](../results/endurance-v2/native/raised_offset-adaptive-loss/native.json) · [Physical trace](../results/endurance-v2/native/raised_offset-adaptive-loss/trace.csv)

## Receiving station selection

Both missions start at (0, 0) m and share the first 4.5 m and the 0.95 m radius turn. Receiving A has a 1.00 m exit leg and a stop-line center at (5.45, 1.95) m. Receiving B has a 3.20 m exit leg and a stop-line center at (5.45, 4.15) m. The case deck is locked at 260 mm or 680 mm for the transfer. Loading takes place at an external station. [Station geometry](../sim/factory_destinations.json)

Receiving A was physically rerun for all nine combinations. Its 2,915 transmitted observation packets matched the independently reconstructed station clearance and planner proposal. For a low-centered load the nominal, conservative and adaptive runs docked in 3.64, 4.72 and 4.26 s. For a raised-centered load the times were 3.82, 4.72 and 4.52 s. For the raised-offset load the nominal policy rolled over at 2.92 s, the fixed conservative trial timed out at 25.00 s, and the adaptive trial docked at 4.70 s. The job sheet can rank the observed successful runs for each specific station and placement. [Station A results and packet audits](../results/endurance-v2/near/review.json)

```powershell
pixi run --locked --manifest-path $env:LW_PIXI_MANIFEST python -m gazebo_bridge.factory_station_campaign --owner-config $env:LW_OWNER_CONFIG --deployment "$trialRoot/deployment.json" --out "$trialRoot/near"
```

## QNX passing-bay admission

The two-carrier aisle experiment uses a separate native C++ process on the same QNX guest. Every 20 ms of simulated time each carrier reports its measured position and speed. The process predicts an encounter from their signed progress, checks available lateral clearance, assigns the through lane and recessed bay, then returns an individual speed ceiling and hold decision for each carrier. Once assigned, its selected bay persists for the transfer. Reversing priority swaps which carrier takes the bay. A blocked bay brings both carriers to a finite stop before the entry. The host follows the selected lane and applies the returned limits through bounded steering and wheel torque. [Native arbiter](../runtime/factory_traffic.cpp) · [Adapter and start-up checks](../runtime/factory_traffic.py)

All five trials used a byte-verified QNX x86_64 executable. A rolling pass delivered both loads by 11.68 simulated seconds with a minimum inter-vehicle clearance of 0.452 m. A stop-and-release pass took 13.44 s. The swapped-priority and smaller-timestep rolling trials also took 11.68 s. In the blocked-bay trial both vehicles stopped and neither delivered. The independent checker joined 2,779 replies to 5,558 physical carrier states and actuator inputs. It rejected altered source positions, replayed command IDs, detached vehicle poses, replacement lane assignments and targets above a native speed cap. [Traffic audit](../results/endurance-v2/traffic/native-audit.json) · [QNX deployment](../results/endurance-v2/traffic-build.json)

The passing experiment waits for the native decision at each control sample. Independent host expiry during an actual native process failure is demonstrated by the separate asynchronous station-transfer experiment above. Guest process and timing evidence lives in each traffic trial's `receipt.json` and `exchange.ndjson.gz`.

Build both forms from the QNX SDP shell using the previously configured host C++ compiler. The shipping deployment command creates a new local receipt and checks guest ELF round-trip bytes plus the native self-test. Use a new output path when repeating these commands.

```powershell
python -m runtime.factory_traffic --build-host
python -m runtime.factory_traffic --build-qnx
python -m runtime.factory_traffic --deploy --owner-config $env:LW_OWNER_CONFIG --deployment "$trialRoot/deployment.json" --traffic-build "$trialRoot/traffic-build.json"
pixi run --locked --manifest-path $env:LW_PIXI_MANIFEST python -m gazebo_bridge.endurance_traffic --out "$trialRoot/rolling-pass" --mode rolling --owner-config $env:LW_OWNER_CONFIG --deployment "$trialRoot/deployment.json" --traffic-build "$trialRoot/traffic-build.json"
python -m runtime.check_factory_traffic --negative --check
```

The final command reconstructs the audit of the five checked-in trials from their recorded native packets and plant measurements on a portable host.

## QNX receiving-station interlock

Receiving A has a passive shelf. Receiving B has an outgoing conveyor. Both workcells use the same C++ interlock on the QNX 8.0.0 x86_64 guest. The host checks a completed native approach against the selected station's fixed docking pocket, 0.15 m before its stop line. Every input and reply carries the original arrival ID, a new cell-specific transfer session and sequence/tick. The model hash binds the trial to its chassis calibration. The guest verifies these identities before issuing a pusher or conveyor command. [Interlock and fixtures](../runtime/factory_handoff.cpp) · [Station binding and native adapter](../runtime/factory_handoff.py)

The pusher requires six consecutive 20 ms samples within 0.12 m of the pocket, chassis speed at most 0.04 m/s, and a deck-to-receiver height error within 12 mm. The receiving surface must be clear and observation age at most 100 ms. QNX permits a 0.13 m/s pusher target. Near the receiving center it removes forward demand and requires 11 consecutive retained-contact samples before releasing the shelf. For the conveyor it must also see a withdrawn pusher and a free downstream zone before issuing a separate 0.11 m/s belt permit. The downstream arrival sensor removes this permit. A workcell fault during active transfer latches the drives off until a new session.

Each physical run stages the previous drive's measured planar docking pose in a fresh, level DART world and releases a 30 kg rigid case at rest. Gazebo solves contacts and applies finite actuator forces. The conveyor uses bounded tangential force at the supported cargo. A stationary command inhibits or holds the corresponding actuator through its finite dynamics. The control exchange is synchronous, with an observation from the current Gazebo tick. A separate synthetic wire stream exercises delayed and replayed state; it uses no plant and makes no asynchronous loss claim. [QNX ELF and self-test](../results/endurance-v2/handoff-build.json) · [Matched host and QNX protocol probes](../results/endurance-v2/handoff-wire.json)

```powershell
python -m runtime.factory_handoff --build-host
python -m runtime.factory_handoff --build-qnx
python -m runtime.factory_handoff --deploy --owner-config $env:LW_OWNER_CONFIG --deployment "$trialRoot/deployment.json" --handoff-build "$trialRoot/handoff-build.json"
python -m runtime.check_handoff_wire --owner-config $env:LW_OWNER_CONFIG --deployment "$trialRoot/deployment.json" --handoff-build "$trialRoot/handoff-build.json" --out "$trialRoot/handoff-wire.json"
python -m runtime.check_handoff_wire --check
```

The portable wire check replays 16 recorded QNX replies against the local C++ binary, including an active transfer interrupted by a stale sample and the subsequent latched zero command. The native receiving executable was built with QNX SDP's GCC 12.2.0 x86_64 target and copied back from the guest to verify its bytes. Its SHA-256 is `91f1c2d8a3fcc043b806bf1f5bb53ad164919eafbba12852ead36e0b941744d7`.

| Workcell and setup | QNX station outcome | Measured case travel |
| --- | --- | --- |
| A, 260 mm deck | Shelf retained at 6.56 s | 0.708 m |
| A, 680 mm deck | Shelf retained at 6.52 s | 0.709 m |
| A, shelf 90 mm above the deck | Height interlock held for all 151 samples | 0.000 m |
| B, clear outgoing conveyor | Downstream receipt at 12.28 s | 1.125 m |
| B, physically occupied receiving line | Occupancy interlock held for all 151 samples | 0.000 m |

All three successful deposits left the receiving surface supporting the free carton as the empty carrier retreated 0.750 m. In the conveyor trial, QNX requested pusher withdrawal for 108 samples and granted 172 outgoing belt commands. The portable auditor joined all 3,055 native replies to free-body poses, station observations and bounded physical drive targets. It can rerun the portable C++ binary against every original input. [Station and actuator audit](../results/endurance-v2/shelf/native-audit.json) · [Independent physical verification](../gazebo_bridge/check_factory_shelf.py)

```powershell
pixi run --locked --manifest-path $env:LW_PIXI_MANIFEST python -m gazebo_bridge.factory_shelf --case conveyor --out "$trialRoot/cell-b-conveyor" --owner-config $env:LW_OWNER_CONFIG --deployment "$trialRoot/deployment.json" --handoff-build "$trialRoot/handoff-build.json"
python -m runtime.check_factory_handoff --negative --check --replay-host
```
