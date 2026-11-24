# Archived Transfer Yard practice film

This capture retains the earlier walking-worker scene and its original controller observations. The current playable Drive page uses two powered transfer carts. The archived HTML and film receipt identify the exact build used in the video.

[Play the 32.5-second captioned film](../../submission/Drive-Practice.mp4) · [Encoder and control receipt](../../submission/Drive-Practice.json) · [Exact build used for filming](film-source.html) · [Current interactive yard](../../submission/Drive-3D.html)

A loaded rover approaches its first crossing. At 3.492 simulated seconds, the driver pauses the live browser model, compares two continuations from its exact current state, then resumes the original delivery. The route-only continuation touches the picker once. The assisted continuation keeps clear throughout the eight-second preview. The plan and 3D views share the same vehicle. The browser practice model and its pedestrian forecast are separate from the [recorded native QNX and Gazebo runs](../../submission/Simulation-Desk.html).

| Film time | Driver action |
| --- | --- |
| 0–4 s | Orbit the stationary vehicle, then start its automated delivery in 3D. |
| 4–5.5 s | Switch to the metre-scaled plan while the vehicle approaches Gate A. |
| 5.5–11.5 s | Pause at the current instant, drag through the eight-second preview and select the route-only result. |
| 11.5–16.5 s | Resume the same live drive in the plan. The vehicle yields to the picker. |
| 16.5–27.5 s | Switch to the cockpit for the second crossing, then follow the vehicle to its dock. The original run ends at 19.208 simulated seconds with zero contacts. |
| 27.5–32.5 s | Reset, accelerate and steer with real key events, and apply the service brake. |

Chrome 157 rendered the 1280 × 720 viewport. The recorder captured 390 browser frames and the game advanced its own 120 Hz simulation whenever the delivery was running. FFmpeg 9.1 encoded the screen and a 100-pixel English caption band as a 1280 × 820 H.264 recording. FFprobe counted 780 decoded frames at 24 fps. The full 7,041,703-byte film also passed FFmpeg's decode error check. The preview below comes from the encoded video at 9.70 s. [Decision comparison frame](capture-cover.jpg)

### Reproduce on Windows

From the project root, use the host Python environment, a WebGL-capable Chrome installation, FFmpeg with libx264/drawtext, ffprobe and a local font. The Windows demonstration uses a 1280 × 720 browser viewport and the project's caption band. Choose a fresh output directory and film filename for each take.

```powershell
$python = '.\.venv\Scripts\python.exe'
$chrome = 'C:\Program Files\Google\Chrome\Application\chrome.exe'
$ffmpeg = Join-Path $env:LOCALAPPDATA 'LoadWise/gazebo-harmonic/.pixi/envs/default/Library/bin/ffmpeg.exe'
$frozenGame = (Get-Content -Raw submission/Drive-Practice.json | ConvertFrom-Json).evidence.html_sha256
node operator_ui/record_drive_practice.mjs $python $chrome build/practice-film-repeat $frozenGame results/driving-game/film-source.html
& $python operator_ui/encode_demo.py build/practice-film-repeat build/practice-repeat.mp4 --ffmpeg $ffmpeg --font "$env:WINDIR/Fonts/segoeui.ttf" --crf 20
& $ffmpeg -v error -xerror -i build/practice-repeat.mp4 -f null -
```

The exported MP4 includes burned-in English captions. Its JSON receipt binds the exact game bytes, camera scenes, input transitions, simulation measurements, browser, output checksum and probed stream format. For a fast control check on a changed game build, pass `--rehearse` in place of the frozen digest. Rehearsal records one image per scene and checks every input and measured outcome.
