# Production shell inspection

Open the [same-camera photograph](production-apex.jpg) beside the [original factory rig](../apex.jpg). Both expose the same 13 world link poses at 1.84 s. The 79.844 kg empty Scout is in flight, with 121.302 mm between the lowest recorded collision surface and the level slab in this frame. The 1 ms solver reaches its maximum clearance of 122.978 mm at 1.822 s. Gazebo/DART computed the trajectory with host control. The RTX workstation rendered the recorded bodies in a paused Isaac Sim 6.2 stage.

The graphite service nose has recessed stereo optics, a formed equipment cover, an isolated bumper and a replaceable lower skid. The two linear units have separate drive cases, copper-orange service covers, guide wear strips, metal rams and ground soles. The white pickup arms remain parked in their recorded positions. The optical model follows the source link frames independently as each wheel spins and each foot extends or retracts. The [editable generator](../../../operator_ui/bake_linear_scout.py) produces the [same link-local mesh](../production-mechanism.json.gz) consumed by the portable orbit view and the RTX studio.

| View | What to inspect |
| --- | --- |
| [Registered comparison](production-apex.jpg) | The lens, optical axis, exposure, factory dressing, floor staff and subject pose match the [baseline](../apex.jpg). |
| [Factory portrait](hero.jpg) | The vehicle's full silhouette, the two drive units, the open arms and the gap below the wheels. |
| [Drive and slide detail](drive-detail.jpg) | The brow, stereo visor, guide, return shaft, shoe, wheel and pressed underbody. |
| [Launch, flight and landing](jump-sequence.jpg) | Frames 42, 46 and 50 of the original trial at 1.68, 1.84 and 2.00 s. |
| [Normal-speed action](powered-jump.mp4) | 43 consecutive 25 Hz source poses. The first frame is at 1.12 s and the last at 2.80 s. The encoded display duration is 1.72 s. |

The [exposure record](production-camera.json) binds the model, physical poses, camera matrices, original optical receipt, component sources, image bytes and video stream. The comparison checks three fixed background patches against the original photo. The portrait and drive close-up subsequently add an access shutter and a side inspection light. The matched photographs use the original unmodified lighting. All three stills are native 3840 × 2160. The actor keeps its measured geometry and limits in the physics experiment. Contact claims apply to the [original collision model](../active-1ms/world.sdf).

## Repeat the captures

Run from the repository root. Set `ISAAC_PYTHON` to the local Isaac Sim 6.2 launcher and `FFMPEG` to a local FFmpeg executable with ffprobe in the same directory. Choose a new output directory for each trial.

```powershell
python -m operator_ui.bake_linear_scout --check
& $env:ISAAC_PYTHON isaac_bridge/capture_hop_production.py --output build/optics/production-hop-final --ffmpeg $env:FFMPEG
python isaac_bridge/capture_hop_production.py --verify results/industrial-linear-hop/production --ffmpeg $env:FFMPEG
```

The verifier also runs without FFmpeg for photo dimensions, geometry/pose and receipt integrity. Supplying the executable additionally decodes the delivered H.264 film.
