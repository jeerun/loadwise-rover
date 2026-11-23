# Transfer Yard practice film

[Play the 30-second captioned MP4](../../submission/Drive-Practice.mp4) · [Encoder and control receipt](../../submission/Drive-Practice.json) · [Interactive yard](../../submission/Drive-3D.html)

The film follows one automated practice delivery, then resets the yard for a manual braking demonstration. All frames come from the shipped browser simulation. The loading bay, the yard beyond its door, the trailers and the people use real-time 3-D geometry. Each of the 360 source samples invokes the game's normal animation callback, which advances the physical state in 1/120 s steps. Chrome receives ordinary pointer and keyboard events. The recorder checks the vehicle state and records the initial and final camera position for each shot.

FFmpeg 9.1 decoded the full H.264 stream with error checking enabled. FFprobe counted 720 frames at 24 fps and an exact duration of 30 seconds. The output measures 1280 × 820 pixels, including its caption strip, and occupies 9,132,569 bytes. At 16.50 seconds the chase camera shows the vehicle yielding to a pedestrian with the loading yard visible through the doorway. [Frame from the film](capture-cover.jpg)

| Film time | Driver action and observed condition |
| --- | --- |
| 00–04 s | Drag the orbit camera around the stationary, loaded rover. |
| 04–11 s | Start automated delivery in Cockpit view. A moving pedestrian enters the route and the controller issues a yield. |
| 11–18 s | Switch to Chase view. The controller responds to the second pedestrian crossing. |
| 18–24 s | Follow the automated delivery into the docking bay. Both the pedestrian-contact and total-contact counters finish at zero. |
| 24–30 s | Reset, accelerate with W, steer with A and D, then brake using Space. |

### Reproduce on Windows

From the project root, use the host Python environment, a WebGL-capable Chrome installation, FFmpeg with libx264/drawtext, ffprobe and a local font. The Windows demonstration uses a 1280 × 720 browser viewport and the project's caption band. Choose a fresh output directory and film filename for each take.

```powershell
$python = '.\.venv\Scripts\python.exe'
$chrome = 'C:\Program Files\Google\Chrome\Application\chrome.exe'
$ffmpeg = Join-Path $env:LOCALAPPDATA 'LoadWise/gazebo-harmonic/.pixi/envs/default/Library/bin/ffmpeg.exe'
$frozenGame = (Get-Content -Raw submission/Drive-Practice.json | ConvertFrom-Json).evidence.html_sha256
node operator_ui/record_drive_practice.mjs $python $chrome build/practice-film-repeat $frozenGame
& $python operator_ui/encode_demo.py build/practice-film-repeat build/practice-repeat.mp4 --ffmpeg $ffmpeg --font "$env:WINDIR/Fonts/segoeui.ttf" --crf 20
& $ffmpeg -v error -xerror -i build/practice-repeat.mp4 -f null -
```

The exported MP4 includes burned-in English captions. Its JSON receipt binds the exact game bytes, camera scenes, input transitions, simulation measurements, browser, output checksum and probed stream format. For a fast control check on a changed game build, pass `--rehearse` in place of the frozen digest. Rehearsal records one image per scene and checks every input and measured outcome.
