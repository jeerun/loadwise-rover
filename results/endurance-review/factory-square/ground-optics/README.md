# The ground pallet run through Shipping F

The rear power head, fork carriage and load rollers follow the ground-freight desk's editable vehicle. The hardware-cornered bin and timber pallet form the single 120 kg load. The room uses the original square factory geometry and lighting. Before rendering, 201 mesh instances belonging to all nine links of the earlier Endurance carrier were removed from the doorway. Isaac Sim 6.2 recomputed the shadows and reflections for the new machine. [Open the recorded delivery](../../../../submission/Ground-Freight.html) · [Source route and native decisions](../../../endurance-v2/ground-freight/report.json).

| Shutter | Trial time | QNX sequence | Recorded state |
| --- | ---: | ---: | --- |
| [Pickup](pickup.jpg) | 0.40 s | 21 | QNX accepts the secured pallet in the outbound pocket. |
| [Approach](approach.jpg) | 8.80 s | 441 | The loaded vehicle travels down the shared aisle. |
| [Doorway hold](hold.jpg) | 18.80 s | 941 | The vehicle is stationary while the crossing is reported occupied. |
| [Delivery](delivery.jpg) | 33.76 s | 1,689 | The vehicle is in the shipping pocket and the pallet is at floor level. |

The four 3840 × 2160 stills use native path tracing at 192 samples per pixel on a GeForce RTX 5080, driver 596.49. Native RTX real-time path tracing at 1920 × 1080 rendered every second sample in the original 50 Hz trial. The result is a 25 fps film with 845 shutters, from 0.00 through 33.76 s, for a presentation duration of 33.80 s. The entire braking, waiting, restarting and parking interval is present. Per-shutter camera position, aim, focal length, run, command sequence, reason and pallet state are in the receipt. Fork height and load placement come from the registered kinematic episode. These images document the recorded QNX interlock and the floor design. The route does not measure autonomous tine insertion, tyre grip or payload support forces. [Film](passage.mp4) · [Camera, native joins and acquisition master](camera.json) · [Independent stage and MP4 check](optical-stage.json).

## Verify the distributed media

```powershell
python -m isaac_bridge.capture_ground_freight --check
python -m isaac_bridge.check_ground_freight_optical_stage --check
python -m isaac_bridge.ground_freight_guide --check
```

Four 1920 × 1080 WebP frames open immediately at key delivery events. [Braking at 16.72 s](guide/brake.webp) · [Stopped at 17.92 s](guide/stop.webp) · [Permission to restart at 19.72 s](guide/restart.webp) · [Delivered at 33.36 s](guide/delivery.webp). The vehicle is still stationary in the first restart frame while QNX has raised its target speed to 0.90 m/s. The four pictures total 375,006 bytes. The [guide receipt](guide/frames.json) includes the H.264 frame indices, decoded RGB digests, decision sequences, encoder settings and WebP digests.

Run `python -m isaac_bridge.ground_freight_guide --check` for portable verification. Add `--ffmpeg <ffmpeg-executable>` to independently decode and regenerate every frame with the recorded FFmpeg version. To generate a fresh guide, place the signed `camera.json` and `passage.mp4` under a new output directory and run `python -m isaac_bridge.ground_freight_guide --write --out <directory> --ffmpeg <ffmpeg-executable>`.

The full-resolution acquisition encode used FFmpeg 9.1, libx264 CRF 18, 25 fps and 4:2:0 chroma. It was 29,474,480 bytes with SHA-256 `19696495edd5d6175ac8113e42a55ac6ae2cded0076ca5ec2800c9aedf6dbf44`. The distribution encode used the same FFmpeg executable, two-pass libx264 at 4,950,000 bit/s, preset medium and six threads. Its 20,976,909 bytes have SHA-256 `08609fc9481d2e1f257f9d08501e018545ebd9eb441c5b0274aab136aaf2edcb`. The postprocessor decodes the result through the final frame and verifies the MP4 dimensions, sample count and timestamps against the original. The four JPEGs retain their original bytes.

## Reproduce from a Git checkout

Use a full checkout that includes `7884e8ce69277d80778784958ae3f67b29f3e482`, Node, a local Chrome installation, the project Python environment, an installed Isaac Sim 6.2 RTX workstation, and an FFmpeg build with libx264. Set `$py`, `$chrome`, `$isaacPython` and `$ffmpeg` to those executable paths. The commands use fresh ignored output directories.

```powershell
python -c "from pathlib import Path;import subprocess;p=Path('build/ground-repeat');p.mkdir(parents=True,exist_ok=True);(p/'Factory-Source.html').write_bytes(subprocess.check_output(['git','show','7884e8ce69277d80778784958ae3f67b29f3e482:submission/Factory-Square.html']))"
node isaac_bridge/export_square_factory_stage.mjs $py $chrome build/ground-repeat/Factory-Source.html build/ground-repeat/hall.json.gz
node isaac_bridge/export_drive_owners.mjs $py $chrome build/ground-repeat/Factory-Source.html build/ground-repeat/hall.json.gz build/ground-repeat/owners.json
python -m operator_ui.export_ground_freight --studio-preview --out build/ground-repeat/Ground-Studio.html
node isaac_bridge/export_ground_freight_stage.mjs $py $chrome build/ground-repeat/Ground-Studio.html build/ground-repeat/agv.json.gz
python -m isaac_bridge.check_ground_freight_optical_stage --check --stage build/ground-repeat/agv.json.gz
& $isaacPython isaac_bridge/capture_ground_freight.py --scene build/ground-repeat/agv.json.gz --hall build/ground-repeat/hall.json.gz --owners build/ground-repeat/owners.json --out build/ground-repeat/raw --ffmpeg $ffmpeg
python -m isaac_bridge.finish_ground_freight_media --source build/ground-repeat/raw --stage build/ground-repeat/agv.json.gz --ffmpeg $ffmpeg --out build/ground-repeat/release
python -m isaac_bridge.ground_freight_guide --write --out build/ground-repeat/release --ffmpeg $ffmpeg
```

The optical source page in Git has SHA-256 `6334c0d6c1dd553e7b9dd4a4bf027b9fc8ff12892ab137493a0d6c5eac5a5865`. A separate extraction reproduced its 9,663-instance warehouse (`9aeeffd91e26e44e1cb07c6f04f9284b4627cbc36fa61227362a3672c712d8df`) and the nine-link removal index (`6a239221c3bbc65209b4a32711a008c5b0bc3d1f29638483bbebcf41a4f2e66b`) byte for byte. The fresh ground vehicle extraction reproduced the same 340 instances, original material data, per-pixel texture content and 845 sets of movable-node transforms. Their combined digest is `2262054188be0fc63985c66f0661e5b1644e946d6410c19a36f1a29bcb898fa5`. This comparison resolves runtime-generated texture identifiers to their content before hashing. Different render hardware and drivers may produce different image bytes.
