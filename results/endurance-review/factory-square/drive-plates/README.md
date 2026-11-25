# Driving through the shipping aisle

Three fixed, 1920 × 1080 pinhole cameras show the unloaded aisle at X = 39.60, 42.60 and 46.30 metres. At the middle station the camera, lights, enclosure, shelf stock and materials match the original 4K carrier portrait. That portrait shows the surveyed rover under the locked raised shutter at tick 528, 10.56 s. The driver supplies a new vehicle position and steering angle at runtime. The shutter and warehouse in these backgrounds stay at their recorded positions. [Registered 4K portrait](../isaac/carrier.jpg) · [Acquisition and camera data](plates.json)

The source scene contains 9,663 visible mesh instances. Before rendering, a browser survey traced 201 of those instances to the recorded rover's nine rigid links. Positions, normals, triangle indices, material and world transforms matched every removed instance. Isaac recomputed reflections, indirect illumination and floor shadows in the empty scene. In the top band of the middle camera, the mean absolute RGB difference from the resized original measures 1.77/255. Over the former vehicle region it measures 53.02/255. [Empty gate](gate.jpg) · [Start](start.jpg) · [Dock](dock.jpg)

Each lossless depth PNG stores camera-forward distance in millimetres. Red is the high byte, green the low byte, blue zero. A value of 65,535 marks unknown or out of range. All images have the same top-left origin and centre principal point. Across nine aisle floor witnesses, the measured and projected depth differ by at most 2.1 mm. A second gate exposure reinstated all 201 moving components. The resulting mask contains the 254,249 pixels where the original carrier brings measured depth forward by more than 2 mm. [Full-car depth](gate-with-car-depth.png) · [Native mask](gate-car-mask.png)

The lighting probe uses six 256 × 256 native RGBA16F shutters centred in the empty aisle at [42.60, 1.50, 0.48] m. The archive projects those measurements to a 1024 × 512 Radiance RGBE environment in Three.js equirectangular coordinates. Its maximum measured encoded component is 24.5. The largest per-pixel relative RGBE quantization error is 0.78%. [Lighting environment](square-drive.hdr)

From the repository root run the following portable checks, including a separate decode of every pixel of every camera depth and the original carrier mask.

```sh
python -m isaac_bridge.capture_square_drive_plates --check
python -m isaac_bridge.capture_square_factory --check
node isaac_bridge/check_square_drive_registration.mjs --check
```

The original photographic page is available at commit `7884e8ce69277d80778784958ae3f67b29f3e482`. Export its exact bytes and scene to reproduce the clean shutters on an Isaac Sim 6.2 workstation. The current complete production functions match the captured code. The two compressed source snapshots preserve the complete capture-time scripts, including the earlier verification functions. [Optical source snapshots](sources/) · [Current HTML-to-photograph registration](integration.json)

```sh
python -c "from pathlib import Path; import subprocess; p=Path('build/square-drive'); p.mkdir(parents=True,exist_ok=True); (p/'source.html').write_bytes(subprocess.check_output(['git','show','7884e8ce69277d80778784958ae3f67b29f3e482:submission/Factory-Square.html']))"
node isaac_bridge/export_square_factory_stage.mjs <project-python> <chrome> build/square-drive/source.html build/square-drive/model.json.gz
node isaac_bridge/export_drive_owners.mjs <project-python> <chrome> build/square-drive/source.html build/square-drive/model.json.gz build/square-drive/owners.json
<isaac-python> isaac_bridge/capture_square_drive_plates.py --scene build/square-drive/model.json.gz --owners build/square-drive/owners.json --out build/square-drive/repeat
python -m isaac_bridge.capture_square_drive_plates --out build/square-drive/repeat --check
```

To register a new page shell, export its actual browser scene to a separate model. The checker accepts it only if the complete geometry, shading, source images, transforms, equipment registration and measured rover poses match the original. It writes a separate proof naming both HTML digests. The original camera receipts keep their capture-time hashes.

```sh
node isaac_bridge/export_square_factory_stage.mjs <project-python> <chrome> submission/Factory-Square.html build/square-drive/current.json.gz
node isaac_bridge/check_square_drive_registration.mjs --write build/square-drive/current.json.gz
```
