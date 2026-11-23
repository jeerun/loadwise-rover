# Local operator console

Open **Drive the yard** and start an autonomous delivery. Use **Take control** or a drive key to take over. Orbit and cockpit cameras permit drag-to-look. The [switchback challenge](../submission/Chicane-Challenge.html) replays two native runs and scores actual gates, contact and docking.

The mission console shows the selected rack in rear elevation with the combined center of mass. Under **Recordings**, open **Crossing timing**, **Floor trials** or **Leveling bench**. Each recording can also open from the extracted submission kit without a server. [Console screenshot](../results/field-console/desktop.png)

Run the host bootstrap in [SETUP.md](SETUP.md). From the project root in PowerShell, launch the standard-library Python server and open the printed loopback address. The default port is 8765. Stop the server with Ctrl+C.

```powershell
.\.venv\Scripts\python.exe operator_ui/server.py
```

The evidence library reads checked-in results even on a machine without the Gazebo environment. New runs require the corresponding executable in `build/`. The optional Gazebo launcher uses the installed Pixi environment configured by `sim/bootstrap_physics.ps1`. On Windows it discovers `%LOCALAPPDATA%\LoadWise\gazebo-harmonic\pixi.toml` and Pixi on PATH or under `%LOCALAPPDATA%\pixi\bin`. Override their locations at startup with `--pixi-manifest` and `--pixi` when applicable. The launcher runs Pixi with its lockfile.

## Watch the rover

Open **Watch the rover →** in Missions or visit [Rover playback](http://127.0.0.1:8765/robot) on the local console. The low, centered load starts driving automatically. Choose a recorded run, pause and drag the simulation timeline, or select **Whole route** to see the turn and dock. Drag the scene to orbit and scroll to zoom. With the scene focused, use the arrow keys to orbit and Space to pause or resume. The four wheel visuals follow their individual recorded Gazebo orientations. [Browser check](../results/console_acceptance/robot-motion/browser.json) · [Whole route](../results/console_acceptance/robot-motion/whole-route.png)

| Native QNX producer, Gazebo/DART plant | Recorded motion |
|---|---|
| Low / centered, adaptive | Docks at 4.960 s. [Mission](../results/robot_motion/low_centered_adaptive/mission.json) |
| Raised / offset, nominal ablation | Reaches +61.2° roll at 2.640 s. Playback ends when the observed rollover predicate triggers. [Mission](../results/robot_motion/raised_offset_nominal/mission.json) · [Last frame](../results/console_acceptance/robot-motion/raised-rollover.png) |
| Raised / offset, adaptive | Docks at 6.560 s on the same world and route as the nominal ablation. [Mission](../results/robot_motion/raised_offset_adaptive/mission.json) · [Last frame](../results/console_acceptance/robot-motion/raised-docked.png) |

The viewer verifies each run's native receipt, world, mission, trace, captured network packets and compressed pose digest. It applies each SDF visual's fixed local transform to its measured link position and quaternion in metres at the selected 2 ms physics sample. Nine links were measured, including four steering knuckles with no visual geometry. Speed, body roll and intervention text come from the control tick associated with the frame. The final **Run outcome** remains visible throughout playback. Painted surface features, dashed rigid-attachment guides, floor grid, virtual dock and reference lane are display annotations. The terminal pose is the last observed sample.

For a deterministic camera frame, open `/robot?present=1&paused=1` and run the following in the browser developer console. `seek` uses the last recorded pose at or before the requested time. The return value includes the actual tick, seconds, link count, base pose, control reason and final outcome.

```javascript
await window.loadwiseReplay.ready
await window.loadwiseReplay.load("raised_offset_nominal", { autoplay: false })
window.loadwiseReplay.setCamera("follow")
window.loadwiseReplay.seek(2.640)
```

The Windows acceptance check starts its own loopback server and Chrome, follows the link from Missions, checks the exact base pose against the capture, exercises orbit, autoplay and scrubbing, and checks both raised-load outcomes and a 390 px mobile viewport. Use a new directory for each run.

```powershell
node operator_ui/check_robot.mjs .\.venv\Scripts\python.exe "$env:ProgramFiles\Google\Chrome\Application\chrome.exe" build/robot-browser-repeat
```

## Compare takeover timing

Open **Takeover replay** from Missions or **Compare takeover timing** from Rover playback. Two raised-offset drives pause 20 ms before the earlier switch. Choose a prediction and select **Reveal outcomes** to continue on one simulation clock. Both views use measured transforms from their own Gazebo run. The final recorded pose stays in view when one run ends first. The **2.06 s** cell loads the middle run on the right. Select **2.08 s** to restore the later run. [Browser acceptance](../results/console_acceptance/takeover/browser.json) · [Middle comparison](../results/console_acceptance/takeover/middle.png)

The 2 ms Gazebo trials held physics progression until the QNX CLI returned each synchronous speed and steering decision. The 2.04 s switch docked at 5.78 s. At 2.06 s the upright rover crossed the virtual line by 0.458 mm while moving at 0.101 m/s. At 2.08 s the rover rolled at 3.34 s. The first 102 control intervals and 1,021 sampled nine-link frames matched before the branches diverged. The **1 ms physics check** repeats the three switch times with the host C++ control law. The middle run rolled at the finer step and the endpoint classifications persisted. Both raw summaries are downloadable in the viewer. [Native pair](../results/takeover/pair.json) · [Host timestep check](../results/takeover/sensitivity_1ms/sensitivity.json)

For deterministic filming, open `/takeover?present=1&paused=1` on the local console and execute the following in the browser developer console. Both displayed vehicles use the selected simulation clock. Substitute `"late"` for `"middle"` to restore the original comparison.

```javascript
await window.takeoverReplay.ready
window.takeoverReplay.reveal(true)
await window.takeoverReplay.compare("middle")
window.takeoverReplay.seek(5.700)
```

This Windows browser check follows the link from Missions, checks the shared pose and simulation clock, predicts, reveals, inspects all three runs, verifies the original JSON download digests, and checks presentation and mobile layouts. Choose a new output directory.

```powershell
node operator_ui/check_takeover.mjs .\.venv\Scripts\python.exe "$env:ProgramFiles\Google\Chrome\Application\chrome.exe" build/takeover-browser-repeat
```

## Evaluate a changed load

1. Open **Missions** and select **Gazebo / DART** or **Finite planar plant**. Select the low, centered load and inspect cargo mass, total mass, combined body center of mass, contact span and brake force.
2. Run the three policies. Repeat with a raised or laterally offset load. Existing results for the selected engine, profile, case and step are available in the evidence library. The Gazebo route offers 1 ms and 2 ms physics steps. The planar route also offers a deliberately late stop.
3. Compare each policy's observed outcome and end time. Switch policy above the chart, switch from speed to route, and drag the sample slider to inspect the command reason and position on that policy's trajectory. Gazebo plots use observed world positions and body speed. The planar path uses the model's path coordinate. Times on the chart are simulation seconds.
4. Scroll to **Decision record** and **Matched payloads**. Gazebo results show roll, pitch, signed geometric wheel gap, estimated slip, cross-track error, rollover and stop-line crossing. The planar comparison uses an analytical support margin. The matched table requires equal cargo mass, matching control/physics configuration, source and controller fingerprints. A completion time appears only for successful missions.
5. **Download evidence .zip** exports the underlying scenario, metrics and retained traces. Gazebo exports each policy's SDF, CSV and mission JSON. **Reset view** restores low/centered and the default controls. Every run gets a new results directory.

Select **Gazebo / network governor** to inspect the LW2 route. Its header identifies the recorded execution environment and adapter. The sample cursor shows the correlated source state and command sequence. **Turn and stop** runs the three policies in separate local producer processes. **Producer loss** launches an adaptive mission and terminates its own producer so the independent host expiry can be inspected. These operator actions require the installed Gazebo environment and `build/route_governord.exe` on Windows. A target session uses the deployment workflow in [QNX_RUNTIME.md](QNX_RUNTIME.md). The library keeps loopback, external and direct-Gazebo records separate by producer identity and source fingerprint.

## Reproduce a collision

In **Fault lab**, set seed 7 and two additional cases, then select **Search & reduce**. Inspect one of the nine scenarios and all three policies. Each policy runs on its own finite one-dimensional trajectory. Nominal is a no-governor ablation. The pack archive entries are labeled historical.

At **Collision replay**, inspect every proposed change and whether the physical collision persisted. **Replay reduced case** creates a fresh three-policy run from the retained scenario and original time step. **Replay full campaign** re-executes the complete scenario list. A campaign can have zero eligible collisions. Some ordinary campaign combinations retain summary metrics only.

**Open Gazebo rollover trials** switches to the independent physical search. The declared grid covers two profiles at three target speeds on a 1.6 m radius turn. **Run grid & reduce** executes the fixture and retains every trial. Select a trial to inspect body roll and pitch from the recorded Gazebo CSV. The dashed horizontal guides mark ±60°. **Replay reduced case** runs the saved input again. The ZIP includes the per-trial inputs, traces, verdicts, reduction history and reduced case. [Physical campaign](../results/rollover_search/campaign.json) · [Reduced-case replay](../results/rollover_replay/campaign.json)

## Inspect process loss

Open **Supervisor** and select **Run host fault trial**. It starts its own local governor and nominal-planner child processes. The fault schedule covers stale sampling, planner termination and restart, commanded rearm, delayed commands, a stalled host bridge, and command-producer loss. Select an event to move the inspection cursor to its trace tick. Read the state/command sequence numbers, actual speed, governor/actuator reason, rejected packets and observed checks. The host-loopback record identifies the environment. `HOST_EXPIRED` comes from independent host-side actuation. A native execution claim requires the target evidence in [QNX_INTEGRATION_GATE.md](QNX_INTEGRATION_GATE.md).

## Browser acceptance

### Inspect a QNX session

From **Supervisor**, follow **Inspect native target sessions**. The read-only page also opens at `/target`. Select a receipt and a guest check to inspect the recorded standard output, error output, process exit and verdict. A completed instruction sequence and its docking trace have separate checks. The page preserves earlier failed and partial attempts. The first session recorded a genuine Hello QNX 8.0.0 and six governor responses before the host validator rejected a one-unit-in-the-last-place difference in a CLEAR response. The second attempt recorded a failing protocol-suite decimal equality check. [First attempt](../results/qnx_native/trial01/proof.json) · [Second attempt](../results/qnx_native/trial02/proof.json)

To inspect results shared by another teammate, place the reviewed session directory under `results/` with its original `proof.json` and `dock/{integration.json,trace.csv}`. The optional `faults/` directory has the same structure. For Gazebo, retain `native.json`, `mission.json`, `world.sdf`, `trace.csv` and `packets.csv.gz` together in the original policy directory. Preserve file bytes and reload the console. The native view discovers the QNX target owner's canonical receipts. [Native capture procedure](TARGET_PROOF.md)

The LW1 dock link requires a passed suite, the matching guest processor and deployed governor digest, the same run ID in the QNX pulse service's READY line, distinct governor/receiver PIDs, and exact SHA-256 matches for both host-side motion files. The QNX ZIP preserves the original proof/dock directory layout. The native panel links to a Windows reference when the policy, profile version, initial state, simulation step, scenario and complete source hash map agree. It compares measured clearances and rejected commands. The browser keeps simulation, host and governor clocks separate.

LW2 associates each policy with its own session, process IDs, deployed route governor, raw suite receipt, exact world, trace and packet bytes. **Run three host policies** starts fresh Windows or Linux host producers. An external attachment without a matching native receipt shows **External / target identity unverified**. The manually attached Windows negative control reports **External Windows / host-poll** from its correlated launch receipt. [External Windows control](../results/gazebo_network/external_loopback/external_launch.json)

The following host checks were executed in Windows PowerShell with the project Python, Node and Chrome. The Python unit tests use temporary synthetic receipts to exercise wrong run IDs, changed bytes, incomplete suites and shared PIDs. The capture command accepts only real evidence files from the repository for screenshots. Choose a new output directory.

```powershell
.\.venv\Scripts\python.exe -m unittest -v operator_ui.test_target_records
.\.venv\Scripts\python.exe operator_ui/check_api.py
node operator_ui/check_target.mjs .\.venv\Scripts\python.exe "$env:ProgramFiles\Google\Chrome\Application\chrome.exe" build/native-ui-check-repeat
```

For a judge walkthrough, show the guest Hello output, select **Timeout after server receipt**, then open a correlated motion trace. The chart shows the physical plant on Windows and identifies the producer independently. Use the recorded run ID, source sequence and command sequence when discussing a decision. Download its ZIP. A native docking claim covers the matching one-dimensional trial. Use the LW2 link and its separate route receipt when discussing the actual curved Gazebo mission.

### Launch a native mission from the dashboard

The target owner boots the verified guest and completes its native proof. The console reuses the existing pinned SSH access and the already deployed binary. Create a private JSON file in a local, ignored location. It takes five fields: `guest` (verified IPv4 address), `user` (authorized SSH account), `identity_file` (absolute path to the existing identity file), `known_hosts` (absolute path to the pinned host-key file), and `proof` (path to the passed proof in this checkout, such as `results/qnx_native/trial04/proof.json`). The optional `ssh_port` defaults to 22. Store only file paths in this configuration. The browser receives a readiness flag. The key, account and host-key paths stay with the owner.

```powershell
# $ownerConfig is the absolute path to the owner's private JSON file.
.\.venv\Scripts\python.exe operator_ui/server.py --native-config $ownerConfig
```

Open the printed address. Choose **Missions → Gazebo / network governor → Turn and stop**, set the profile and **QNX guest policy**, then click **Run on QNX guest**. The existing native campaign runner verifies the guest identity and deployed route governor for this run. The operator opens its correlated recorded result after the campaign returns. The separate host button runs three local policies. Each browser action writes into its own `results/operator/` subdirectory. Coordinate ownership of the shared target before starting a session.

The automated Chrome acceptance used these same controls with a real QNX guest and a raised, centered adaptive mission. It observed docking, 300 trace samples and 258 positive samples joined to the wire capture. Run the check on the single target-owner workstation with a fresh report filename. [Actual launch](../results/console_acceptance/native/launch.json) · [Real guest screenshot](../results/console_acceptance/native/native-gazebo.png) · [Target session screenshot](../results/console_acceptance/native/hello.png)

The example native ZIP in `assets/local/loadwise-qnx-evidence.zip` was downloaded from the console's actual export endpoint for the first-block raised, centered comparison. It contains 16 files covering all three policies, including the common target suite and each policy's native receipt, mission, world, trace and packet capture. All 16 decompressed files matched the original evidence byte-for-byte. [Export checksums](../results/console_acceptance/native/export.json)

```powershell
node operator_ui/check_native_launch.mjs .\.venv\Scripts\python.exe "$env:ProgramFiles\Google\Chrome\Application\chrome.exe" $ownerConfig build/native-launch-repeat.json raised_centered adaptive
```

### Host browser checks

The recorded Windows check used Chrome 157, Node 24 and the project Python environment. The browser starts in an isolated temporary profile. A new output directory is required. This command was exercised with `results/console_acceptance` as its destination.

```powershell
node operator_ui/check_browser.mjs .\.venv\Scripts\python.exe "$env:ProgramFiles\Google\Chrome\Application\chrome.exe" results/console_acceptance_repeat
```

The acceptance run generated three independent Gazebo missions, downloaded the evidence archive, performed collision search/reduction/replay, executed a real host-loopback process fault trial and checked the mobile viewport and reset. The report contains all result IDs. The Gazebo group ID combines the directory, profile, step and configuration fingerprint. Each policy's files reside under the named run directory. [Browser report](../results/console_acceptance/browser.json) · [Gazebo screenshot](../results/console_acceptance/gazebo-console.png) · [Planar screenshot](../results/console_acceptance/mission-console.png)

Two more checks exercised the physical search/replay and LW2 operator controls. The physical replay retained the 60° predicate at 1.775 m/s, reaching it at 3.54 simulated seconds. The LW2 check ran a fresh loopback trial, terminated the real producer, observed host expiry 77.35 ms later and recorded finite stopping. That timing describes one host run. Both commands below were executed with a new receipt filename. [Rollover browser check](../results/console_acceptance/rollover-browser.json) · [LW2 browser check](../results/console_acceptance/network-browser.json)

```powershell
node operator_ui/check_rollover.mjs .\.venv\Scripts\python.exe "$env:ProgramFiles\Google\Chrome\Application\chrome.exe" build/rollover-browser-repeat.json
node operator_ui/check_network.mjs .\.venv\Scripts\python.exe "$env:ProgramFiles\Google\Chrome\Application\chrome.exe" build/network-browser-repeat.json
```

## Local judge-video rehearsal

The local rehearsal is **148 seconds (2:28)**. Its 15 scenes use 210 actual browser frames, English captions and offline Microsoft Zira Desktop narration. It shows the three matched Gazebo loads at the 2 ms physics step, policy outcomes, state/command correlation and command expiry, collision reduction, a freshly executed replay and evidence export. The ending identifies the pending native QNX proof. The owner controls final release and publication.

| Local asset | Verification |
|---|---|
| `assets/local/loadwise-rehearsal.mp4` | 3,477,597 bytes, H.264 1280×820 with mono AAC, 148.000 s |
| SHA-256 | `1e9b8c5d9362debac2de4dbc0bd50e9e15bce52c19ebe57ec057ac4bbc5a7fc3` |
| Source receipts and captions | [Rehearsal manifest](../results/console_acceptance/rehearsal.json) |

These Windows steps were exercised using Chrome 157, Node 24, the installed Windows English speech engine, PowerShell 7 and FFmpeg 9.1 from the Gazebo Pixi environment. Use a fresh capture directory and MP4 filename on each run. The recorder launches an isolated loopback console, reads matching evidence and executes one reduced-case replay. It preserves resulting scenarios in the experiment library. Screen frames and encoded media stay outside Git. Pixel and audio output may vary by host.

```powershell
$encoder = Join-Path $env:LOCALAPPDATA 'LoadWise/gazebo-harmonic/.pixi/envs/default/Library/bin/ffmpeg.exe'
node operator_ui/record_demo.mjs .\.venv\Scripts\python.exe "$env:ProgramFiles\Google\Chrome\Application\chrome.exe" build/demo-capture-repeat
.\.venv\Scripts\python.exe operator_ui/encode_demo.py build/demo-capture-repeat assets/local/rehearsal-repeat.mp4 --ffmpeg $encoder --font "$env:WINDIR/Fonts/segoeui.ttf" --narrate
& $encoder -v error -i assets/local/rehearsal-repeat.mp4 -f null -
Get-FileHash -Algorithm SHA256 assets/local/rehearsal-repeat.mp4
```

Encoding uses FFmpeg's image concat input, H.264, a caption band and AAC. Omit `--narrate` for a caption-only rehearsal. The generated receipt records the actual stream formats, duration, byte count, digest, experiment IDs and spoken text. [FFmpeg concat documentation](https://ffmpeg.org/ffmpeg-formats.html#concat) · [FFmpeg filter reference](https://ffmpeg.org/ffmpeg-filters.html)

## Native judge candidate

The earlier native trace-led cut is `assets/local/loadwise-rover-judges.mp4`, 161.000 seconds, H.264 1280×820 at 24 fps with English mono AAC narration and burned-in captions. It uses 165 captured frames across 17 scenes. The rendered file decoded successfully across all 3,864 video frames and the complete audio track. Representative frames were inspected for readable captions, all three geometries, all nine paired time differences, the offset slowdown, QNX identity and INFEASIBLE sample counts. Its SHA-256 is `8d20769cc3e952c1fd5c63da99c171548382699994926d16d5dc7dde60f6156d`. [V2 media receipt](../results/console_acceptance/native/judges-v2.json) · [Scene list](DEMO.md)

The `--native` renderer begins with the three-block experiment plan and checks each native receipt against the recorded comparison. The three ordinary profiles each require all three policies in a common controller family. The dock and producer-loss trials must resolve to the same native suite. The local browser displays original sections of the measured figure and executes one fresh host-side collision replay. No guest access is required to regenerate the video from the verified records. Choose fresh output paths.

The original 162-second native rehearsal remains at `assets/local/loadwise-qnx-demo.mp4`. It combined direct-Gazebo opening comparisons with native guest scenes. [Original native rehearsal manifest](../results/console_acceptance/native/video.json)

```powershell
$encoder = Join-Path $env:LOCALAPPDATA 'LoadWise/gazebo-harmonic/.pixi/envs/default/Library/bin/ffmpeg.exe'
node operator_ui/record_demo.mjs .\.venv\Scripts\python.exe "$env:ProgramFiles\Google\Chrome\Application\chrome.exe" build/native-capture-repeat --native
.\.venv\Scripts\python.exe operator_ui/encode_demo.py build/native-capture-repeat assets/local/native-repeat.mp4 --ffmpeg $encoder --font "$env:WINDIR/Fonts/segoeui.ttf" --narrate
& $encoder -v error -i assets/local/native-repeat.mp4 -f null -
Get-FileHash -Algorithm SHA256 assets/local/native-repeat.mp4
```

## Rebuild the earlier 3D source footage

The preceding motion-led cut contained 17 scenes and ran for 164 seconds. Its opening follows three native experiments. Every displayed rover pose comes from a 2 ms Gazebo sample. The earlier console recorder supplies the matched policy comparison, loss test and failure replay. The actual guest command sequence is preserved as eight distinct screens sampled over ten seconds. Read the [film receipt](../submission/LoadWise-Rover.json) for scene durations, source hashes and media facts.

The following sequence uses the Windows host tools described above. Use fresh capture and output names. The first recorder also executes a fresh local reduced-case replay. The film recorder verifies the saved live-target frame order and image digests before use. The encoding step uses the installed Microsoft Zira Desktop voice. To record a new target session separately, use the [guest capture recipe](../results/robot_motion/README.md).

```powershell
$python = (Get-Item .venv/Scripts/python.exe).FullName
$chrome = Join-Path $env:ProgramFiles 'Google/Chrome/Application/chrome.exe'
$encoder = Join-Path $env:LOCALAPPDATA 'LoadWise/gazebo-harmonic/.pixi/envs/default/Library/bin/ffmpeg.exe'
node operator_ui/record_demo.mjs $python $chrome build/console-repeat --native
node operator_ui/record_submission.mjs $python $chrome build/console-repeat build/film-repeat
& $python operator_ui/encode_demo.py build/film-repeat build/film-repeat.mp4 --ffmpeg $encoder --font "$env:WINDIR/Fonts/segoeui.ttf" --narrate --preview build/film-repeat.gif
```

## Rebuild the takeover presentation

The operator selects a prediction on `/takeover`, reveals the measured sessions, uses the shared simulation clock and switches the right panel to the intervening control tick. A terminated run holds its final physical sample as the other run continues. Each side uses its own measured world and trace. The offline page embeds the same renderer and records, including the switch-time evidence download.

With the source footage, Chrome and encoder from the preceding section, the following Windows commands generate a fresh full film, animated reveal and self-contained HTML. The recorder checks the selected identities and physical outcomes. Use new output paths.

```powershell
node operator_ui/record_takeover.mjs $python $chrome build/film-repeat build/takeover-capture
& $python operator_ui/encode_demo.py build/takeover-capture build/takeover-film.mp4 --ffmpeg $encoder --font "$env:WINDIR/Fonts/segoeui.ttf" --narrate --crf 21 --preview build/takeover-preview.gif --preview-scene 1
& $python operator_ui/export_takeover.py build/Takeover-Replay.html
node operator_ui/check_offline_takeover.mjs $python $chrome build/Takeover-Replay.html build/offline-test.json
node operator_ui/takeover_cover.mjs $python $chrome build/takeover-cover.png
```
