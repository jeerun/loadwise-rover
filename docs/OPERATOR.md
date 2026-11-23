# Local operator console

Run the host bootstrap in [SETUP.md](SETUP.md). From the project root in PowerShell, launch the standard-library Python server and open the printed loopback address. The default port is 8765. Stop the server with Ctrl+C.

```powershell
.\.venv\Scripts\python.exe operator_ui/server.py
```

The evidence library reads checked-in results even on a machine without the Gazebo environment. New runs require the corresponding executable in `build/`. The optional Gazebo launcher uses the installed Pixi environment configured by `sim/bootstrap_physics.ps1`. On Windows it discovers `%LOCALAPPDATA%\LoadWise\gazebo-harmonic\pixi.toml` and Pixi on PATH or under `%LOCALAPPDATA%\pixi\bin`. Override their locations at startup with `--pixi-manifest` and `--pixi` when applicable. The launcher runs Pixi with its lockfile.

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
