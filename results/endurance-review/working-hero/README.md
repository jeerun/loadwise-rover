# Cargo carrier at the turn

This [3840 × 2160 photograph](hero.jpg) shows the four-wheel carrier with a raised, right-offset 30 kg case at 2.540 s. Native QNX command 183 approved 1.544172 m/s. Gazebo recorded 1.507052 m/s at physical step 2540. The new camera looks into the duplex sensor recess and across the two independent impact pads. The scissor supports, load tray, case and wheel assemblies are visible in the same exposure. [Front detail at one image pixel per source pixel](nose-detail.png)

The optical service module fits the existing design envelope and follows the original body and four steering knuckles. The [same physical frame in the earlier factory study](../hero.jpg) and the [native trace](../../endurance-v2/native/raised_offset-adaptive/trace.csv) remain available. Isaac Sim 6.2 replayed all nine recorded world transforms on a paused timeline. The factory stock and lights supply the setting. The [capture receipt](camera.json) records the original QNX datagram, frame and model hashes, transforms, camera, GPU, renderer and crop rectangle.

Reproduce from the repository root with your installed Isaac Sim 6.2 launcher and a fresh output folder. The receipt checker also runs with ordinary Python.

```powershell
& $env:ISAAC_PYTHON isaac_bridge/capture_carrier_nose.py --output build/optics/new-carrier-portrait
python isaac_bridge/capture_carrier_nose.py --verify results/endurance-review/working-hero
```
