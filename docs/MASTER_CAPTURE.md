# Native 4K review masters

The optional UHD capture reopens the project's industrial product scene and moves each optical link to its Gazebo observation. The authenticated QNX run supplies the approved driving commands already applied in that experiment. Capture keeps the physics timeline paused. A 3840 × 2160 Isaac Sim render product creates each lossless RGB PNG directly from the scene. FFmpeg encodes the same pixels for convenient playback.

The default high-deck shot covers the approach to the turn and turn entry. Its independent beauty photograph uses the exact QNX turn sample at 8.54 simulation seconds. The matched photograph shows the same body, camera and sample as the original 1920 × 1080 review-desk poster at 6.00 seconds. An inspection sheet places crops from those two real photographs side by side. The original pixels on the left are doubled with nearest-neighbor replication. The right crops show one source pixel per display pixel. The photographs use separately sampled lighting, so exact colors can differ.

## Reproduce on the GPU workstation

### Open the screening room

The editing workstation keeps the native camera files in `build/master-4k/`. Open `index.html` there, or extract the entire `LoadWise-4K-Review.zip` onto another machine and open its `index.html` in Chrome or Edge. **Compare full missions** pairs the same 30 kg case on the low and raised decks. Select **Lift starts**, **Both depart** or either turn, then scrub one photographic exposure at a time. Each caption identifies its own native tick, QNX approval, measured speed and deck height. The two controls entered their respective turns at different times. Click a feature in a still to inspect that spot at its original pixel scale.

The team's clone opens `submission/UHD-Review/index.html` directly. It includes both complete missions, the premium turn and Scout films, both inspection plates and all trial photographs. Open **3D studio** to orbit a measured recording. **Orbit image → UHD detail** sets the actual WebGL buffer within 3840 × 2160 while keeping the camera aspect. **RTX still** switches to the separately photographed exposure for the selected trial. The ZIP also carries the ungraded motion and stills with links to their display conversions.

```sh
python -m isaac_bridge.stage_scout_masters
python operator_ui/export_master_gallery.py --verify-team
python operator_ui/export_master_gallery.py
python operator_ui/export_master_gallery.py --playback-zip build/LoadWise-4K-Review.zip
```

Keep the lossless motion PNGs, guarded optical tiles and half-float grading masters on the editing drive. The viewing ZIP carries the screenable files, contact sheet and capture receipts. Confirm the final ZIP with `python -m zipfile -t build/LoadWise-4K-Review.zip` after transferring it.

### Photograph the simulation library

Generate the geometry-only page and its evaluated frame directory using the two commands in the [vehicle atlas reproduction guide](../results/vehicle-atlas/README.md). The 30 native UHD photographs preserve each recorded pose and original camera. The two inspection plates use a separate full-view exposure plus four overlapping optical regions. Each region uses its own aperture offset at a fixed focal length. The final image retains 7,680 × 4,320 source pixels after trimming the overlaps. [OpenUSD camera aperture and offsets](https://openusd.org/release/api/class_usd_geom_camera.html)

```powershell
$kit = Join-Path $env:ISAAC_ROOT 'python.bat'
python -m isaac_bridge.capture_trial_masters --plan
& $kit isaac_bridge/capture_trial_masters.py
& $kit isaac_bridge/inspection_plates.py cargo
& $kit isaac_bridge/inspection_plates.py scout
python operator_ui/export_master_gallery.py
```

The original stockroom geometry uses a shared rack layout. The UHD finish rounds selected rack, carton, tote and plank edges and adds kraft paper, pallet grain and printed aisle/bay labels. A CPU geometry check rebuilds every scene and compares the recorded vehicle's vertices, topology, transform and camera before and after dressing the warehouse. The CPU validation ran with OpenUSD 26.11, NumPy 2.3.4 and Pillow 12.3.0. [Finish generator](../isaac_bridge/stockroom_finish.py) · [Source geometry check](../isaac_bridge/capture_trial_masters.py)

### Photograph the two-wheel recovery

The camera follows 93 measured samples from the transfer into the front fall. The native event log records lever deployment at 17.44 s, wheel catch at 18.68 s and upright recovery at 20.36 s. The workstation rendered each frame in path-tracing mode at its recorded pose. The original four-second scene and the separate native-session record identify the physical outcome. [Recovery experiment](../results/scout-balanced/native/fall/front/lever-1ms/native.json)

```powershell
python -m isaac_bridge.capture_scout_master --plan
$kit = Join-Path $env:ISAAC_ROOT 'python.bat'
$encoder = Join-Path $env:LOCALAPPDATA 'LoadWise/gazebo-harmonic/.pixi/envs/default/Library/bin/ffmpeg.exe'
& $kit isaac_bridge/capture_scout_master.py --ffmpeg $encoder --samples 48
```

### Capture the four-wheel missions

Use Windows x86-64, the team's licensed Isaac Sim 6.2.0 installation, the existing project C++/Python environment and FFmpeg with H.264 encoding plus `ffprobe` alongside it. The RTX 5080 captures one job at a time. These commands assume the repository root and the same per-user Gazebo environment as the operator guide. Set `$env:ISAAC_ROOT` to your installed runtime directory.

```powershell
python -m isaac_bridge.prepare_lift_assets
$kit = Join-Path $env:ISAAC_ROOT 'python.bat'
$encoder = Join-Path $env:LOCALAPPDATA 'LoadWise/gazebo-harmonic/.pixi/envs/default/Library/bin/ffmpeg.exe'
& $kit isaac_bridge/capture_review_master.py --workspace build/master-4k --name cargo --profile high --shot turn --camera follow --fps 25 --samples 48 --ffmpeg $encoder
& $kit isaac_bridge/capture_review_master.py --workspace build/master-4k --name cargo-high-full --profile high --shot full --camera follow --fps 25 --movie-renderer rtx --rtx-subframes 4 --hdr all --ffmpeg $encoder
& $kit isaac_bridge/capture_review_master.py --workspace build/master-4k --name cargo-low-full --profile low --shot full --camera follow --fps 25 --movie-renderer rtx --rtx-subframes 4 --hdr all --direct-reference --ffmpeg $encoder
```

Each job requires an unused output name. The shared output tree is limited to **500,000,000,000 bytes (500 decimal GB)** with at least **200,000,000,000 bytes free**. Before launch, the capture reserves worst-case space for the selected PNG and OpenEXR counts, photographs, stage and encoded file. It checks available space again while writing, bounds the encode and verifies the decoded frame count. Isaac and driver caches already installed outside the master workspace have their own storage lifetimes. A `.capture.lock` under the workspace identifies its active writer. On interruption, check that the named process has ended and preserve the incomplete take before attempting a new one.

The full high and low experiments last 17.72 and 12.76 simulation seconds respectively. A 25 fps film uses every other 50 Hz observation, starting at 0.04 s. The 50 fps option uses every native control observation and starts at 0.02 s. The native trial recorded the complete physics mission at 2 ms steps; rendering rate only selects which recorded poses to photograph. The `follow` camera holds a fixed pose relative to the chassis heading, making high/low comparisons practical. The `linkage` and `aisle` options are alternate edit angles. Only camera presets listed in the measured record below have been inspected.

The short hero uses path tracing throughout. The complete-mission preset selects the `RealTimePathTracing` mode exposed by the installed Isaac Sim 6.2 `SimulationApp` and combines native-resolution motion with offline path-traced stills. The installed Isaac 6.2.0 renderer maps anti-aliasing setting 4 to DLAA, which smooths the native raster. Both modes derive every movie frame from its own measured state. To render either complete sequence with offline path tracing, use `--movie-renderer path --samples 48` and an unused package name. A path-traced full-length mission is a separate capture recipe.

The short turn preserves the existing wheel guard geometry for the matched-camera resolution comparison. In the full missions, the cosmetic wheel guards retain the original radii and receive rounded 0.7 mm lips and smoother normals. Those lower comparison crops show both the revised surface and the UHD raster. Each full receipt includes the four-wheel geometry witness. The Gazebo collision bodies and recorded poses come from the original missions. [Wheel guard construction](../isaac_bridge/uhd_wheel_arch.py)

The per-take `master.json` contains source and native receipt digests, original state ticks, per-image hashes, decoded video metadata, timing, device-wide sampled GPU memory and utilization. `frames/` holds the original 8-bit color sequence. `--hdr all` also requests the separate `HdrColor` RGBA16F render buffer for each frame. The capture writes its three color channels as ZIP-compressed RGB HALF OpenEXR. The receipt records the source tick, numeric range and hash for each file. The first and last motion frames and both hero photographs require an exact full-image comparison against their native floating-point buffers. This format preserves original samples for grading. The project has not calibrated the scene color primaries or luminance against a physical target. `--hdr stills` limits the EXR files to the two photographs. The focused turn pilot used `--hdr off`. The scissor links and sliding damper illustrate the measured tray travel. No individual hinge strength or hydraulic pressure is inferred from the footage. [Physical records and 1080p fallback](../results/lift-height-review/README.md) · [Native high run](../results/platform-lift/qnx-high/native-session/native.json) · [Native low run](../results/platform-lift/qnx-low/native-session/native.json)

## Prepare the display copies

The dual-buffer render writes the original RGB8 values and the original half-precision floating-point color in parallel. In this installation, the RGB8 output from the dual-buffer render closely tracks the clipped floating-point signal. Showing it directly on a monitor darkens the vehicle in the shaded loading bay. The optional capture therefore keeps the EXRs for grading and produces a separate default viewing film and two photographs in `display/`. The original 4K files stay available for inspection.

The installed Isaac Sim 6.2.0 extension `omni.rtx.settings.core` 0.7.2 enumerates selector 4 as `HejlHableAlu` in `omni/rtx/settings/core/widgets/post_widgets.py`. The display processor applies the Hejl and Burgess-Dawson filmic curve once to each native RGB HALF sample. Neutral exposure, the same lookup table and the same video range apply to every workstation film in the pair. The lookup preserves highlight detail above 1.0. The H.264 output records the display primaries, transfer and YCbCr matrix in its sequence header. [Published operator and original attribution, consulted November 24, 2026](https://filmicworlds.com/blog/filmic-tonemapping-operators/)

```powershell
& $kit isaac_bridge/grade_review_master.py build/master-4k/cargo-high-full --ffmpeg $encoder
& $kit isaac_bridge/grade_review_master.py build/master-4k/cargo-low-full --ffmpeg $encoder
```

The CPU converter validates each EXR digest against its measured tick and writes one 4K display frame for each source sample. The viewing receipt `display/review.json` lists source EXR and pre-encode pixel hashes, codec properties and common-camera reference comparisons. Each full film derives from its own physical experiment. The native QNX command and body dynamics remain in the original run records.

## Measured workstation results

The Windows capture on November 24, 2026 used Isaac Sim 6.2.0, a GeForce RTX 5080 reporting 16,303 MiB, and driver 596.49. An initial configuration also allocated a second 4K Kit viewport. It reached about 15,200 MiB of device usage before the operator interrupted the pilot. The final configuration disables updates to the headless widget and gives the dedicated render product the full 3840 × 2160 raster. The first attempted full take verified two HDR portraits and ended during the switch to motion rendering. Its partial output and log remain under `build/master-4k/pilot-high-mode-switch` and `pilot-high-mode-switch.log` on the workstation.

| Take | Frames / source interval | Motion image sequence | Device peak | Measured render wall time per frame, median / 95th percentile |
|---|---|---|---|---|
| High-deck turn | 61 frames, 7.80–10.20 s at 25 fps | PathTracing, 48-sample setting, 415,955,088 PNG bytes | 9,771 MiB | 5.218 / 5.266 s |
| Complete high deck | 443 frames, 0.04–17.72 s at 25 fps | RealTimePathTracing, four subframes, 2,667,492,873 PNG bytes and 9,129,587,697 RGB HALF EXR bytes | 13,604 MiB | 0.344 / 0.407 s |

The turn movie decodes to 61 full-resolution frames in 2.44 playback seconds. Its H.264 copy occupies 12,637,209 bytes. The beauty image at source tick 426 used a 192-sample setting and took 20.438 s inside the render call. The complete job took 485.907 s, including startup, optical scene preparation, two photographs, all lossless motion images, shutdown and encoding. Rendering time is offline workstation throughput. The QNX evidence retains the original guest and simulation clocks. Select the local `build/master-4k/cargo/master.json` to inspect all times, checksums and source filenames.

The high-deck job took 1,219.11 s through the first complete decoded film. Saving each native dual-buffer frame, including compression and hashing, took a median of 2.375 s. The ungraded H.264 archive occupies 46,947,971 bytes. The three checked channels reached 16.4375 in the floating-point footage, well above the conventional display white of 1.0. [Native high-deck mission](../results/platform-lift/qnx-high/mission.json)

The resulting high-deck display film occupies 49,940,305 bytes and took a further 193.94 s to prepare on the CPU. We applied the transfer to every native floating-point pixel before comparing common 960 × 540 area averages. Relative to the independent 4K photograph at 6.00 s, mean absolute channel error decreased from 65.11 to 1.59 levels on an 8-bit scale. At 8.54 s it decreased from 63.04 to 1.57. The historical 1080p poster uses a different exposure. Its corresponding high-deck result was 32.25 levels before display conversion and 33.99 afterward. The original and display photographs retain both comparisons for review.
