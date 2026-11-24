# Measured lift films

The high and low **onboard deck** films follow the four-wheel AMR through setup, a turn, a stop and a return to its home height. Vehicle, deck and retained case total 52 kg in both runs. Raising the 30 kg case and deck by 0.50 m moves the combined center of mass from 0.356 to 0.663 m above the support plane. At turn entry, native QNX approved 1.371 m/s for the low deck and 1.004 m/s for the raised deck. Gazebo measured 1.402 and 1.011 m/s respectively. Inspect [the raised AMR](platform.jpg) and [the moving linkage](platform-linkage.jpg).

| Film | Physics record | What moves |
|---|---|---|
| [Raised deck](platform.mp4) | [High onboard trial](../platform-lift/qnx-high/mission.json) | The loaded deck extends 0.50 m, travels and lowers after docking. |
| [Low deck](platform-low.mp4) | [Low onboard trial](../platform-lift/qnx-low/mission.json) | The same vehicle carries its load with the deck at home height. |
| [Low fork pickup](low.mp4) | [Low fork trial](../forklift/qnx-low/mission.json) | The separate forklift picks up a free pallet and docks holding it. |
| [High fork pickup](high.mp4) | [High fork trial](../forklift/qnx-high/mission.json) | The same forklift picks up and travels with a higher lift target. |
| [Stationary fork cycle](fork-cycle.mp4) | [Host reference](../lift-cycle/2ms/mission.json) | The free pallet rises, holds at two heights, lowers and rests on the floor. |

Gazebo supplies the recorded mechanical motion. Native QNX approves drive and steering in the four travelling trials. The host runs the finite vertical actuator. The stationary fork cycle runs on the host. Isaac Sim 6.2.0 renders measured world positions and orientations on the RTX 5080. The movies play those observations at their simulation rate. No dynamics run in the rendering stage.

The onboard chassis, tire and cargo surfaces reuse the team's industrial product model. The tray and retained case each follow their own recorded link. Two optical scissor banks close to the measured deck height with constant-length rockers and moving shoes. The diagonal damper, screw, pins, material finishes and carriage sleeves illustrate the mechanism. Their stresses, contact forces and individual joints were not evaluated in these trials.

## Inspect or reproduce

The [media manifest](media.json) identifies each source run, original artifact hashes, native receipt, rendering sources, camera, photograph time, encoder output hash and film interval. Sample 0 lands at 0.04 s of simulation. Each following frame advances two source ticks, or 0.04 s. The 1920 × 1080 stills use path tracing and the films use real-time ray tracing on the same USD scene.

The following capture ran on the Windows lead workstation from the repository root. Set `$env:ISAAC_ROOT` to the installed Isaac Sim 6.2.0 directory. The first command restores five versioned original textures and the evaluated forklift mesh into the build cache. It runs with standard Python on a portable machine. Each input is checked against its existing gallery or Vehicle Studio shot receipt.

```powershell
python -m isaac_bridge.prepare_lift_assets
$encoder = Join-Path $env:LOCALAPPDATA 'LoadWise/gazebo-harmonic/.pixi/envs/default/Library/bin/ffmpeg.exe'
& "$env:ISAAC_ROOT/python.bat" isaac_bridge/lift_height_film.py --cases platform platform-low fork-cycle low high --out build/lift-film-release --ffmpeg $encoder
```

The [compressed forklift skin](fork-skin-07.json.gz) is the team's original mesh, material and transform snapshot produced by [the Vehicle Studio source exporter](../../operator_ui/capture_studio_sources.mjs). Its decompressed SHA-256 matches [Vehicle Atlas shot 07](../vehicle-atlas/atlas.json). Warehouse textures come from the team's packaged Studio artwork. No reference photographs, external logos, audio or vendor scene assets are part of these films.
