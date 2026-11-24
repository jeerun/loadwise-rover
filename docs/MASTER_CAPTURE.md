# Native 4K review masters

The optional UHD capture reopens the project's industrial product scene and moves each optical link to its Gazebo observation. The authenticated QNX run supplies the approved driving commands already applied in that experiment. Capture keeps the physics timeline paused. A 3840 × 2160 Isaac Sim render product creates each lossless RGB PNG directly from the scene. FFmpeg encodes the same pixels for convenient playback.

The default high-deck shot covers the approach to the turn and turn entry. Its independent beauty photograph uses the exact QNX turn sample at 8.54 simulation seconds. The matched photograph shows the same body, camera and sample as the original 1920 × 1080 review-desk poster at 6.00 seconds. An inspection sheet places crops from those two real photographs side by side. The original pixels on the left are doubled with nearest-neighbor replication. The right crops show one source pixel per display pixel. The photographs use separately sampled lighting, so exact colors can differ.

## Reproduce on the GPU workstation

Use Windows x86-64, the team's licensed Isaac Sim 6.2.0 installation, the existing project C++/Python environment and FFmpeg with H.264 encoding plus `ffprobe` alongside it. The RTX 5080 captures one job at a time. These commands assume the repository root and the same per-user Gazebo environment as the operator guide. Set `$env:ISAAC_ROOT` to your installed runtime directory.

```powershell
python -m isaac_bridge.prepare_lift_assets
$kit = Join-Path $env:ISAAC_ROOT 'python.bat'
$encoder = Join-Path $env:LOCALAPPDATA 'LoadWise/gazebo-harmonic/.pixi/envs/default/Library/bin/ffmpeg.exe'
& $kit isaac_bridge/capture_review_master.py --workspace build/master-4k --name cargo --profile high --shot turn --camera follow --fps 25 --samples 48 --ffmpeg $encoder
& $kit isaac_bridge/capture_review_master.py --workspace build/master-4k --name cargo-high-full --profile high --shot full --camera follow --fps 25 --movie-renderer rtx --rtx-subframes 4 --hdr all --ffmpeg $encoder
& $kit isaac_bridge/capture_review_master.py --workspace build/master-4k --name cargo-low-full --profile low --shot full --camera follow --fps 25 --movie-renderer rtx --rtx-subframes 4 --hdr all --ffmpeg $encoder
```

Each job requires an unused output name. The shared output tree is limited to **500,000,000,000 bytes (500 decimal GB)** with at least **200,000,000,000 bytes free**. Before launch, the capture reserves worst-case space for the selected PNG and OpenEXR counts, photographs, stage and encoded file. It checks available space again while writing, bounds the encode and verifies the decoded frame count. Isaac and driver caches already installed outside the master workspace have their own storage lifetimes. A `.capture.lock` under the workspace identifies its active writer. On interruption, check that the named process has ended and preserve the incomplete take before attempting a new one.

The full high and low experiments last 17.72 and 12.76 simulation seconds respectively. A 25 fps film uses every other 50 Hz observation, starting at 0.04 s. The 50 fps option uses every native control observation and starts at 0.02 s. The native trial recorded the complete physics mission at 2 ms steps; rendering rate only selects which recorded poses to photograph. The `follow` camera holds a fixed pose relative to the chassis heading, making high/low comparisons practical. The `linkage` and `aisle` options are alternate edit angles. Only camera presets listed in the measured record below have been inspected.

The short hero uses path tracing throughout. The complete missions use native-resolution ray-traced motion with path-traced stills. The installed Isaac 6.2.0 renderer maps anti-aliasing setting 4 to DLAA, which smooths the native raster. Both modes derive every movie frame from its own measured state. To render either complete sequence with offline path tracing, use `--movie-renderer path --samples 48` and an unused package name. A path-traced full-length mission is a separate capture recipe.

The short turn preserves the existing wheel guard geometry for the matched-camera resolution comparison. In the full missions, the cosmetic wheel guards retain the original radii and receive rounded 0.7 mm lips and smoother normals. Those lower comparison crops show both the revised surface and the UHD raster. Each full receipt includes the four-wheel geometry witness. The Gazebo collision bodies and recorded poses come from the original missions. [Wheel guard construction](../isaac_bridge/uhd_wheel_arch.py)

The per-take `master.json` contains source and native receipt digests, original state ticks, per-image hashes, decoded video metadata, timing, device-wide sampled GPU memory and utilization. `frames/` holds the 8-bit ACES-tonemapped display sequence. `--hdr all` also requests the separate `HdrColor` RGBA16F render buffer for each frame. The capture writes its three color channels as ZIP-compressed RGB HALF OpenEXR. The receipt records the source tick, numeric range and hash for each file. The first and last motion frames and both hero photographs require an exact full-image comparison against their native floating-point buffers. This format preserves original samples for grading. The project has not calibrated the scene color primaries or luminance against a physical target. `--hdr stills` limits the EXR files to the two photographs. The focused turn pilot used `--hdr off`. The scissor links and sliding damper illustrate the measured tray travel. No individual hinge strength or hydraulic pressure is inferred from the footage. [Physical records and 1080p fallback](../results/lift-height-review/README.md) · [Native high run](../results/platform-lift/qnx-high/native-session/native.json) · [Native low run](../results/platform-lift/qnx-low/native-session/native.json)

## Workstation result

The Windows capture on November 24, 2026 used Isaac Sim 6.2.0, a GeForce RTX 5080 reporting 16,303 MiB, and driver 596.49. An initial configuration also allocated a second 4K Kit viewport. It reached about 15,200 MiB of device usage before the operator interrupted the pilot. The final configuration disables updates to the headless widget and gives the dedicated render product the full 3840 × 2160 raster.

| Take | Frames / source interval | Motion image sequence | Device peak | Measured render wall time per frame, median / 95th percentile |
|---|---|---|---|---|
| High-deck turn | 61 frames, 7.80–10.20 s at 25 fps | PathTracing, 48-sample setting, 415,955,088 PNG bytes | 9,771 MiB | 5.218 / 5.266 s |

The turn movie decodes to 61 full-resolution frames in 2.44 playback seconds. Its H.264 copy occupies 12,637,209 bytes. The beauty image at source tick 426 used a 192-sample setting and took 20.438 s inside the render call. The complete job took 485.907 s, including startup, optical scene preparation, two photographs, all lossless motion images, shutdown and encoding. Rendering time is offline workstation throughput. The QNX evidence retains the original guest and simulation clocks. Select the local `build/master-4k/cargo/master.json` to inspect all times, checksums and source filenames.
