# Industrial workcell

[Watch the low-rack delivery](Aisle-Run.mp4) · [Inspect the raised-rack route from above](overview.jpg) · [Inspect the sensor head](detail.jpg)

[![The low-centered vehicle at 1.36 seconds of the recorded trial](aisle.jpg)](aisle.jpg)

The 5.60 s film follows the actual low-centered adaptive trial from departure to docking at 4.96 s. It contains 125 recorded poses at 40 ms intervals followed by 15 held frames. The simulated route completes at its original time. Each frame has its actual source time, camera position and decision in the [gallery receipt](gallery.json). The first frame uses the independent host fallback. The other 139 carry recorded QNX commands. There is no audio.

The aisle and detail cameras look at the same low-centered run at 1.36 s. QNX command 83 accepted 3.15 m/s. Gazebo measured 3.108 m/s. The overhead view shows the raised-offset adaptive run at 3.80 s. The turquoise line reconstructs the measured base trajectory. All wheel-centre heights at the three sample times agree with the nominal 80 mm tire radius above the floor to within 0.00000014 m. This geometric check applies to the sampled flat-floor poses.

## Visual design

The cargo case and deck use the existing full-scale model. The optical model adds a recessed three-port window, sensor barrel, emergency-stop cap, machine plate, case latches and a layered bumper. Each of the four recorded wheel links carries a crowned tire with 76 chevron blocks, sidewall ribs, rim, retainers and axle end. The guard mounts to its recorded steering knuckle. The visual additions have no collision or inertia attributes. Camera and light changes take place only on the inert replay stage.

The warehouse uses project-authored rack sections, slatted pallets, varied cartons, totes, shutters and roof trusses. The epoxy albedo, roughness, normal map and two labels are generated locally from deterministic code. The selected Windows font rasterizes the original artwork. The repository contains no external warehouse photography, proprietary source CAD, font binary, or vendor asset pack. The [lighting study](lighting-study.jpg) preserves the first capture and the corrected one at the same physical sample.

The three stills use 1920 × 1080 NVIDIA path tracing with 64 requested samples on an RTX 5080. The capture selected tone operator 4, identified by the installed Isaac 6.2 renderer as HejlHableAlu. The film used RTX Real-Time in the same workcell. Camera optics use the metre stage's tenths-of-a-unit convention. A 42 mm lens is authored as 0.42 USD units. Depth of field is disabled for readable instrumentation. The overview hides the roof and exterior wall for the cutaway. The clock remains stopped during each render. [Tone operator verification](../../../docs/MASTER_CAPTURE.md)

## Reproduce

Use the [Isaac setup](../../../docs/ISAAC.md) and the [recorded stage commands](../README.md). Generate the additional low-centered stage with the verified base stage and its native evidence. The build directory holds temporary USD data and material textures.

```powershell
./build/isaac-usd/Scripts/python.exe -m isaac_bridge.replay_stage --run results/robot_motion/low_centered_adaptive --stage build/isaac-scenes/low_centered.usda --out build/isaac-scenes/low-film.usdc --report build/low-camera.json
$ff = Join-Path $env:LOCALAPPDATA 'LoadWise/gazebo-harmonic/.pixi/envs/default/Library/bin/ffmpeg.exe'
& "$env:USERPROFILE/isaac62/python.bat" isaac_bridge/industrial_gallery.py --renderer PathTracing --samples 64 --ffmpeg $ff --out build/industrial-gallery-final01
python -m isaac_bridge.check_industrial --stages build/isaac-scenes --textures build/industrial-textures --negative-checks
```

Use empty render destinations. The verified workstation used Isaac Sim 6.2.0, driver 596.49 and FFmpeg 9.1. The published USDC digests correspond to [low](low.json) and [raised-offset](../dock.json) stage receipts. A rebuild under another USD writer can change binary hashes. For that run, pass `--receipts` a directory containing the newly generated `industrial/low.json` and `dock.json`. The default verifier checks the published evidence offline.
