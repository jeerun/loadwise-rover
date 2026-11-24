# Vehicle assembly photographs

These full-resolution photographs isolate the vehicle and its carried specimen at a recorded instant. The source warehouse and receiving station are visible in the corresponding atlas frame. The inspection stage uses an original matte floor and four area lights. The camera uses the same physical link transforms as Vehicle Studio. Its 26° vertical field of view, fixed focus, and neutral backdrop make joints and contact faces easy to inspect.

| Assembly | Physical source | Photograph | In its original setting |
| --- | --- | --- | --- |
| Four-wheel forklift and raised pallet | `fork-404d8e551c819d46`, 8.98 s | [3840 × 2160](four-wheel-lift.jpg) | [Warehouse](../vehicle-atlas/08.jpg) |
| Two-wheel Scout, loaded front fall | `scout-floor-2811080941e9605b`, 17.44 s | [3840 × 2160](scout-recovery.jpg) | [Transfer aisle](../vehicle-atlas/23.jpg) |
| Two-wheel Scout gripping a 4 g specimen | `scout-floor-e1fcc29599437f9a`, 6.00 s | [3840 × 2160](scout-grip.jpg) | [Pickup station A](../vehicle-atlas/26.jpg) |

On this RTX 5080, rendering two full 4K viewports allocated 15,336 MiB of GPU memory and stalled before the first readback. The released photos use four overlapping off-axis views. Each tile renders its own rays for its own part of the source camera; a 32-pixel border is discarded after denoising. The tile assembly uses original resolution with no enlargement. At 192 × 108, the mean absolute RGB difference between each assembled photo and the full-frame reference was 2.43 to 3.30 levels out of 255. [Requested sampling, camera geometry, GPU and original-image hashes](portraits.json)

## Recovery in motion

[Four-second film](motion/Scout-Recovery.mp4) · [Source poses, QNX session and frame IDs](motion/motion.json) · [Portable verification](audit.json)

Each of the 100 video frames uses all recorded link poses from a consecutive 25 Hz Gazebo observation spanning 16.00 through 19.96 simulation seconds. An x86-64 QNX 8 guest issued the original recovery commands. Isaac Sim 6.2.0 renders that existing experiment with the timeline paused. The surrounding facility is omitted to expose the mechanism. Use the [original experiment record](../scout-balanced/README.md) to evaluate recovery, the retained specimen and which controller ran.

## Reproduce

From the repository root on the Windows GPU workstation, extract the source frame geometry, use the installed Isaac interpreter, and choose new empty output directories for the two capture commands. The checksum check needs only the released files and standard Python.

```powershell
.venv/Scripts/python.exe operator_ui/export_sim_library.py --geometry-page build/final-studio-geometry.html
node operator_ui/capture_studio_sources.mjs .venv/Scripts/python.exe 'C:/Program Files/Google/Chrome/Application/chrome.exe' build/final-studio-frames build/final-studio-geometry.html
& "$env:USERPROFILE/isaac62/python.bat" isaac_bridge/product_portraits.py --frames build/final-studio-frames --out build/product-photos-repeat --cases 8 23 26 --width 3840 --samples 128
$ff = Join-Path $env:LOCALAPPDATA 'LoadWise/gazebo-harmonic/.pixi/envs/default/Library/bin/ffmpeg.exe'
& "$env:USERPROFILE/isaac62/python.bat" isaac_bridge/product_motion.py --source build/final-studio-frames/23.json --out build/product-motion-repeat --ffmpeg $ff
.venv/Scripts/python.exe -m isaac_bridge.check_product --negative
```
