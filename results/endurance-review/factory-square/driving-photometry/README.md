# Live carrier at the Shipping F gate

Driving starts at the dispatch camera and switches to the gate camera as the carrier enters Shipping F. The gate view uses the native photograph to shade the visible surfaces of the nine moving vehicle links. Steering and wheel rotation update those links on every frame. When a surface turns away from the reference lens, falls outside its foreground mask, or fails the source-depth check, its finish comes from the live physically based renderer and the measured factory lighting. The other two fixed cameras use the same visibility rules. [Camera and calibration](../drive-plates/plates.json)

## What the comparison measures

The test opens the offline release in Chrome and drives to the gate. For two diagnostic exposures it sets the nine live meshes to the exact position and orientation recorded at tick 528 (10.56 s) in `shipping-door-ae91b07ad8b214c5`. Both exposures use the complete 1920 × 1080 gate frame, with the same renderer, local HDR lighting and source camera. Only the photographed surface treatment changes. [Native carrier photograph](../isaac/carrier.jpg) · [Test receipt](check.json)

Chrome downsamples the 3840 × 2160 reference photograph to 1920 × 1080 using high-quality canvas resampling. The original 1920 × 1080 binary mask contains **254,249 foreground pixels** where the vehicle reduced the camera's measured depth by more than 2 mm. The test includes a pixel only when all 25 samples in its centered 5 × 5 neighborhood have a mask value of at least 254. This removes a two-pixel border around silhouettes, wheel gaps and holes. **238,690 interior pixels** remain. Each RGB channel contributes equally to the mean absolute error in 8-bit display values. The browser samples its drawing buffer before JPEG encoding. [Native foreground mask](../drive-plates/gate-car-mask.png)

| Rendering at the registered gate pose | Mean absolute RGB error, 0–255 |
| --- | ---: |
| Live PBR with measured lighting | 44.02 |
| Live PBR with registered photographic color | 5.53 |

These values describe this single pose and viewpoint. For a separate steering check, Chrome restores the driver state, accelerates, steers and brakes under keyboard input. The receipt records the resulting heading in `steering.heading_rad`. Chrome also renders the dispatch view in a 390 × 844 emulated viewport. [Registered frame](registered.jpg) · [Steered frame](steered.jpg) · [Portrait viewport](phone.jpg)

## Reproduce

From the repository root, run `node operator_ui/check_drive_photometry.mjs --check` to verify the stored results, source and image hashes. This independently decodes the PNG and recounts the selected pixels. To acquire fresh color measurements and screenshots, run `node operator_ui/check_drive_photometry.mjs <python-executable> <chromium-executable>`.
