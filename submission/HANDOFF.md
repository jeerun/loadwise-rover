# Submission handoff

**Submission candidate.** Use `Judge/LoadWise-Factory-Relay.mp4` (2:58.04) with its matching English SRT. [Verify both files](../docs/TEAM_ONBOARDING.md#verify-factory-relay). Open **Start-Here.html** in the private handoff to review the film and four companion players. The on-screen address and closing QR open [loadwiserover.com](https://loadwiserover.com/). Reproduce the opening with **Try all 5 robots**. The reach-truck tests and the QNX traffic loss have separate recording IDs. The representative handles public YouTube upload and Devpost submission after the owner's review. Keep [Rack Dispatch (2:16)](LoadWise-Rack-Dispatch.mp4) and [its captions](LoadWise-Rack-Dispatch.srt) for offline replay. [Take the tour](https://loadwiserover.com/?tour=1)

## Supporting factory demonstrations

Start with [the square factory floor](Factory-Square.html). Use the same pickup and shipping destination under two gate states to inspect the changed route. The equipment directory opens the physical workcells. The new Shipping F film runs for 18.76 seconds and supplements the 160-second English submission film. [Gate walkthrough](../results/endurance-review/shipping-door/tour/dispatch.mp4) · [Route decisions](../results/endurance-v2/square-dispatch/README.md)

Extract the submission kit and open [the factory control room](index.html#control-room). Choose a receiving station, switch to the 2D plan, and click the motion chart to inspect the native command and measured motion. The four-wheel delivery film and English captions follow the primary factory mission. [160-second factory film](Factory-Transfer.mp4) · [English captions](Factory-Transfer.srt)

The 170-second LWFC film shows three registered factory runs decided on QNX 8.0 (shift-a, then the traffic-kill and forged runs of shift-f), from recorded guest output, with the batch-1 FAIL and the limits. Its receipt binds every figure to a file; `python -m scripts.capture_lwfc_edit --check --ffmpeg <ffmpeg>` re-checks it, and `python -m scripts.check_lwfc_film --check` checks the film-source page and the record's digest lists, which that check does not cover. It sits beside the other films; the owner chooses the one for review and uploads exactly the receipted MP4. [LoadWise Factory Control](LoadWise-Factory-Control.mp4) · [English captions](LoadWise-Factory-Control.srt) · [Film record](../results/lwfc/film/README.md)

For the floor-standing Scout, open the [articulated pickup](Industrial-Scout.html), [cable and ramp](Floor-Course.html), or [impact and steps](Recovery.html), or [vertical hop and landing](Recovery.html#hop). The titles identify which physical fixture and command producer each study uses.

## Earlier recorded demonstrations

Open **LoadWise-Rover.html**. At the first turn, find the speed the rover requests, the speed QNX approves and the speed the physical model measures. **Guest terminal** opens the recorded QNX 8.0.0 session. **Controller loss** shows the separate run in which the native producer was stopped while physics continued. The 166-second English film and five-minute reviewer sheet use the same native evidence. Public video upload, repository visibility and submission await the owner's instruction. [Open the console](LoadWise-Rover.html) · [Film](Core-Trials.mp4) · [Captions](Core-Trials.srt) · [Reviewer sheet](REVIEW.md)

For a separate blind-corner study, open the [84-second field test](Blind-Corner-Field-Test.mp4). It follows pickup, the QNX guest, a blind-aisle collision and a matched recovery. For an interactive review open [Blind Corner Challenge](Blind-Corner.html) locally and choose a control policy before revealing the measured outcome. Use this older study for technical questions about the blind corner. [Matched experiment](../results/blind-corner/README.md)

For a quick warehouse scenario, open [Aisle Crossing](Aisle-Crossing.html) and select **Yield**, then **Late reveal**. Jump from **Detection** to **Brake applied** and **Physical contact** to see what the 80 ms actuator delay meant for the raised pallet. The [crossing film](Aisle-Crossing.mp4) summarizes the same recorded trials. The time axis measures Gazebo simulation seconds.

For a hands-on review, extract the kit and open [Rack Decision](Rack-Decision.html). Set a six-second budget, compare fixed and adaptive control, then inspect the raised-offset rack in block 3. Open [Pallet pickup](Forklift-Replay.html) to watch the independent free-pallet experiment. Both pages carry their own recordings. The [pickup film](Forklift-Pickup.mp4) is a supplemental clip. The [original control-timing film](LoadWise-Rover.mp4) is also available.

For the control-timing challenge, double-click [Takeover-Replay.html](Takeover-Replay.html), choose a prediction, reveal the pair and select **2.06 s** to inspect the intermediate run. The [English judging film](LoadWise-Rover.mp4) opens with this experiment.

Open the [demonstration film](LoadWise-Rover.mp4) to see the wheel-driven rover change cargo profiles and run under a QNX motion governor. Read the [entry description](ENTRY.md) for the engineering question, measurements and limitations. The [animated motion preview](../results/robot_motion/rover-driving.gif), [target-screen record](../results/robot_motion/target-screen.json) and [live terminal frame record](../results/robot_motion/live-terminal.json) are available separately.

## Inspect the project

| Item | Open or download |
|---|---|
| Publication materials | [Gallery thumbnail](thumbnail.png), [asset and attribution record](../docs/ASSETS.md), [publication review](../docs/RELEASE_REVIEW.md) |
| Robot geometry | [Empty](../cad/step/empty.step), [low/centered](../cad/step/low_centered.step), [raised/centered](../cad/step/raised_centered.step), [raised/offset](../cad/step/raised_offset.step). Each STEP assembly uses millimetres. [CAD checks](../results/cad_step/roundtrip.json) |
| Measured motion | [Docked low cargo](../results/robot_motion/low_centered_adaptive/mission.json), [docked offset cargo](../results/robot_motion/raised_offset_adaptive/mission.json), [nominal offset rollover](../results/robot_motion/raised_offset_nominal/mission.json). Each directory includes the SDF, poses, physical trace, UDP capture and native session record. |
| QNX and experiment results | [Guest identity and binary proof](../results/qnx_native/trial04/proof.json), [matched docking-time results](../results/qnx_curved_replicates/report.md), [comparison figure](../results/qnx_curved_replicates/payload-tradeoff.png) |
| Exact source | The generated kit contains [source.zip](../source.zip). Its root folder is `loadwise-rover/`. The outer [manifest](../MANIFEST.json) identifies the exact source commit and records a SHA-256 for the nested source archive and each expanded file. |

Extract the outer ZIP before following its relative links. Extract `source.zip` in a separate directory for development. From its `loadwise-rover` directory, use these commands on the supported Windows x86-64 host. The repository README covers setup dependencies, independent physics and licensed QNX target work.

```powershell
.\scripts\bootstrap.ps1
.\.venv\Scripts\python.exe scripts/check_demo.py
.\.venv\Scripts\python.exe operator_ui/server.py
```

Open the local address printed by the server and select the robot view. The retained trajectories can be inspected offline. A fresh native mission needs the QNX SDP, a reachable authorized guest and the target owner's private connection settings. Neither platform downloads nor private connection credentials travel with the source archive.

## Verify and release

Teammates with repository access can download the assembled kit from the latest successful **main** push under [Host verification](https://github.com/jeerun/loadwise-rover/actions/workflows/host.yml). In **Artifacts**, choose **LoadWise-Rover-Submission-Kit** and extract GitHub's download wrapper. The resulting `LoadWise-Rover-Submission-Kit.zip` contains the earlier study film, gallery image, CAD, evidence and source. It includes the Factory Relay verification record and captions. Keep the separate MP4 in `Judge/` for upload. Each main build verifies the kit before making it available to the team.

The packager uses the committed project revision and requires a new ZIP filename in an existing directory. From a checked-out release commit, run the first command. From an extracted source snapshot with its host environment ready, run the second command against the delivered ZIP.

```powershell
.\.venv\Scripts\python.exe scripts/package_submission.py build/LoadWise-Rover-submission.zip
.\.venv\Scripts\python.exe scripts/package_submission.py --verify build/LoadWise-Rover-submission.zip
```

Use the downloaded ZIP's actual path when verifying elsewhere. Compare the verifier's whole-file SHA-256 with the digest supplied by the owner. The internal manifest checks relative paths, CRCs, file contents, source revision, film receipt and duration, the STEP digests and the bindings between native commands and recorded rover motion.

For the LWFC film, ordinary `--verify` checks the distributed reading copies, the footage, captions, page identity, cited figures and remaining evidence. Its report gives separate counts for current and historical files. The historical input bytes for 17 reading copies are preserved in Git revision `771cd639ad1892e14f8543e05796bdc65160f06c`. To verify those bytes as well, use either command from the extracted source or checkout:

```sh
python scripts/package_submission.py kit.zip --verify --require-lwfc-originals
python scripts/package_submission.py kit.zip --verify --lwfc-original-zip path/to/original-source.zip
```

The first command needs the pinned commit in the local Git object database. A shallow clone can fetch it with `git fetch --no-tags --depth=1 origin 771cd639ad1892e14f8543e05796bdc65160f06c`. The second accepts the original source archive. To run the historical film editor's own check alongside the current source checks, run `python -m scripts.lwfc_public_sources --check --originals`, adding `--original-zip path/to/original-source.zip` when using that archive.

Only the team representative acting with the owner's instruction publishes the source, uploads the reviewed English film to public YouTube, and submits the public links to Devpost. For public source, retain the MIT license, original contribution credit, required geometry, build/run instructions and QNX evidence. Review the recorded Git-author privacy finding before changing repository visibility. The history-free export is available if the owner selects a separate public source snapshot. The current deadline is December 15, 2026 at 19:00 UTC. [Official submission rules](https://qnx.devpost.com/rules)
