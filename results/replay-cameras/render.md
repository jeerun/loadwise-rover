# RTX camera evidence

At 2.64 simulated seconds the adaptive rover is upright. The nominal rover, carrying the same 30 kg raised-offset box, has crossed the experiment's rollover threshold. The two images use the same fixed camera, focal length, sensor window, lighting and simulation time. The 48 kg vehicles followed their own recorded trajectories. Open either full-resolution frame to read its run ID.

[![Matched turn at 2.64 seconds](turn-comparison.jpg)](turn-comparison.jpg)

The five 1920 × 1080 images came from Isaac Sim 6.2.0 on Windows with an NVIDIA GeForce RTX 5080, driver 596.49. The physical observations came from Gazebo Sim 8 DART trials governed by the native QNX process. Each image identifies its source and time. The renderer paused the timeline, disabled capture on play, froze the nine link transforms at exact recorded timecodes and checked the corresponding world transforms before capture. Recorded pose, native receipt, stage, raw RGB and published JPEG hashes are in the [capture receipt](render.json). The [reconstruction records](README.md) link to the physical experiments.

## Capture performance

| Still | Simulation time (s) | Warm-up p50 / p95 / p99 (ms) | Capture p50 / p95 / p99 (ms) | Captures/s |
| --- | ---: | ---: | ---: | ---: |
| [Adaptive follow](dock-follow.jpg) | 1.80 | 37.75 / 64.35 / 84.22 | 38.07 / 43.42 / 51.31 | 25.73 |
| [Adaptive turn](dock-turn.jpg) | 2.64 | 38.97 / 97.93 / 98.99 | 38.58 / 97.56 / 98.79 | 23.07 |
| [Adaptive dock](dock-stop.jpg) | 6.56 | 38.04 / 68.88 / 89.47 | 38.85 / 69.40 / 93.38 | 23.02 |
| [Nominal turn](roll-turn.jpg) | 2.64 | 38.92 / 96.35 / 97.43 | 38.13 / 95.93 / 97.14 | 22.31 |
| [Nominal inspection](roll-inspection.jpg) | 2.64 | 39.07 / 50.13 / 57.14 | 37.87 / 67.93 / 97.38 | 24.36 |

Each camera received 200 Kit updates, 12 synchronous warm-up frames and 32 measured captures. Capture duration includes waiting for a finished RTX frame at a frozen pose. The RTX Real-Time capture selected tone operator 4. The installed Isaac 6.2 renderer identifies this setting as HejlHableAlu. The earlier `ACES` label in the archived JSON came from the capture script. The Windows process peaked at 4.99 GiB working set. Device-wide memory peaked at 9,889 of 16,303 MiB across 58 samples. This includes other desktop processes. Isaac build identity was `6.2.0-rc.14+release.52805.02189a84.gl`. [Subsequent UHD workstation measurements](../../docs/MASTER_CAPTURE.md)

## Image inspection

The [first follow render](before-follow.jpg) clipped the crate and nearest wheels. The [final follow render](dock-follow.jpg) shows the full profile. The final session used a wider sensor gate, beveled wheel shoulders, rough concrete and matte crate paint. Inspection of the intermediate matched turn exposed a clipped box at the right edge. A shared optical offset now frames both poses while preserving the physical camera transform. The two nominal views show the full tipped vehicle. All five final JPEGs were decoded and inspected. Kit logged a transient missing color render variable during render-product transitions. Every retained readback passed the size, variation and exposure checks.

## Reproduce

Generate the raised-offset base stage using the [Isaac setup](../../docs/ISAAC.md). The measured capture used these commands from the project root on the verified workstation. The two tracked stage receipts matched both local USDC files.

```powershell
& "$env:USERPROFILE/isaac62/python.bat" isaac_bridge/render_replay.py --stages build/isaac-scenes --out build/isaac-render-poses-03
.\.venv\Scripts\python.exe -c "import hashlib,json,pathlib; p=pathlib.Path('results/replay-cameras'); d=json.loads((p/'render.json').read_text()); assert len(d['shots'])==5 and all(hashlib.sha256((p/r['file']).read_bytes()).hexdigest()==r['sha256'] for r in d['shots'])"
```

For a new checkout, generate both stages and receipts together in the same authoring environment. Choose empty capture destinations. The `--receipts` option points the renderer at those freshly generated stage hashes.

```powershell
.\build\isaac-usd\Scripts\python.exe -m isaac_bridge.replay_stage --run results/robot_motion/raised_offset_adaptive --stage build/isaac-scenes/raised_offset.usda --out build/isaac-scenes/dock-film.usdc --report build/camera-receipts/dock.json
.\build\isaac-usd\Scripts\python.exe -m isaac_bridge.replay_stage --run results/robot_motion/raised_offset_nominal --stage build/isaac-scenes/raised_offset.usda --out build/isaac-scenes/roll-film.usdc --report build/camera-receipts/roll.json
& "$env:USERPROFILE/isaac62/python.bat" isaac_bridge/render_replay.py --stages build/isaac-scenes --receipts build/camera-receipts --out build/new-replay-stills
```

The source for synchronous zero-delta rendering was consulted on November 24, 2026. [NVIDIA Replicator guide for Isaac Sim 6.2.0](https://docs.isaacsim.omniverse.nvidia.com/6.2.0/replicator_tutorials/tutorial_replicator_getting_started.html)
