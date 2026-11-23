# Recorded robot motion

The replay uses actual Gazebo Sim 8 / DART world transforms from three live QNX-controlled runs. Both raised/offset runs use the same 48 kg robot configuration, SDF, route, initial conditions, physics step and finite wheel actuation. Each run follows its own observed trajectory. The nominal ablation rolled past the declared 60° threshold. The adaptive policy docked on this run. [Nominal mission](raised_offset_nominal/mission.json) · [Adaptive mission](raised_offset_adaptive/mission.json)

| Profile | Policy | Physical outcome | Simulation duration | Frames / control samples | QNX-linked positive target samples |
|---|---|---|---:|---:|---:|
| Low/centered | Adaptive | Docked | 4.96 s | 2,481 / 249 | 221 |
| Raised/offset | Nominal | Rolled to +61.19° | 2.64 s | 1,321 / 133 | 130 |
| Raised/offset | Adaptive | Docked at 0.0289 m/s | 6.56 s | 3,281 / 329 | 281 |

## Coordinates and time

Each poses.json.gz contains one JSON object with a frames array. Its first frame is the settled pose at active route time zero, following the 0.5 s setup interval. Each successive frame advances exactly 0.002 simulated seconds. The last frame is the same physical observation that terminated the mission. The rollover capture ends at the observed threshold crossing.

Each frame contains step, tick, time_s and poses. The tick indexes the latest 20 ms control exchange in trace.csv. Each pose is [x, y, z, qx, qy, qz, qw] in the Gazebo world frame, with metres for translation and a unit quaternion for rotation. The link_order array names all nine entries: the base, and a steering knuckle and spinning wheel at each corner. The deck and rigid cargo are base-link visual shapes. Apply their local visual transforms and dimensions from the captured world.sdf. Apply each wheel link’s own measured world transform to its visual geometry. [Native low/centered receipt](low_centered_adaptive/native.json) · [Native raised/offset nominal receipt](raised_offset_nominal/native.json) · [Native raised/offset adaptive receipt](raised_offset_adaptive/native.json)

The native and mission receipts bind the compressed pose bytes to their exact world, existing steering/speed/control trace, matching QNX process and captured UDP packets. Each mission also names the checkout base revision and the exact normalized source digest of the pose recorder used during capture. The two raised/offset SDF files are byte-identical. The full audit verified all 7,083 frames, nine world poses per frame, all 711 control samples, quaternion norms, knuckle/wheel centers and the body and wheel metrics. Base XY and wheel-gap disagreement against the original control trace were zero. [Pose audit](pose-audit.json)

## Reproduce and verify

From the repository root, the following standard-library command verifies these saved records without a guest.

~~~powershell
.\.venv\Scripts\python.exe gazebo_bridge/check_poses.py results/robot_motion/low_centered_adaptive results/robot_motion/raised_offset_nominal results/robot_motion/raised_offset_adaptive
~~~

The target owner captured each run with the command below in the locked Gazebo environment. Supply the existing verified guest address, account and private SSH file paths as local variables. Set the profile and policy from the table and select a new local output directory for each trial. The target proof must still identify a deployed QNX bundle on that guest. [Native setup and proof](../../docs/TARGET_PROOF.md)

~~~powershell
$pixi = Join-Path $env:LOCALAPPDATA 'pixi/bin/pixi.exe'
$manifest = Join-Path $env:LOCALAPPDATA 'LoadWise/gazebo-harmonic/pixi.toml'
$env:GZ_IP = '127.0.0.1'
& $pixi run --locked --manifest-path $manifest python gazebo_bridge/native_campaign.py --trial --capture-poses --proof results/qnx_native/trial04/proof.json --guest $guestIPv4 --user $guestAccount --identity-file $identity --known-hosts $imageKnownHosts --profile $profile --policy $policy --out $newOutputDirectory
~~~

The film's terminal evidence is direct stdout from five actual commands on the authenticated guest. It includes platform identification, Hello QNX, a braking decision and six route/steering outputs. Each entry has its command, exit status and capture time. The deployment hashes were rechecked immediately before running the commands. [Native terminal transcript](target-screen.json)

The separate live terminal scene captured the browser while four new SSH commands ran on QNX. The recorder sent the actual command, waited for the guest process and displayed stdout and the returned exit status. It sampled the resulting browser surface 100 times at 10 fps and retained eight distinct 1280 × 720 JPEGs. The ordered manifest reuses filenames on identical frames. The film scene includes QNX identity, Hello QNX, the original BRAKE response and all three matched-payload turn targets. The tracked receipt binds the actual commands, outputs, frame order, JPEG hashes and deployment proof. [Live film receipt](live-terminal.json)

The target owner can repeat the capture with an existing pinned native session. Use new output paths; the recorder refuses to overwrite earlier evidence. The private local JSON contains the verified guest, account and paths to the SSH identity and known_hosts files. OpenSSH uses the key directly. Fresh recordings go into the selected build directory. The eight original JPEGs and their ordered manifest are included in [live-terminal-frames](live-terminal-frames) so a teammate can render the same guest execution offline.

~~~powershell
$python = (Get-Item .venv/Scripts/python.exe).FullName
$chrome = Join-Path $env:ProgramFiles 'Google/Chrome/Application/chrome.exe'
node gazebo_bridge/record_target_live.mjs $python $chrome $ownerConfig results/qnx_native/trial04/proof.json build/live-target-repeat build/live-terminal-repeat.json
~~~
