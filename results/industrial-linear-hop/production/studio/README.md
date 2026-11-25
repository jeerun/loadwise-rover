# Scout on the factory floor

The [vehicle portrait](hero.jpg) and [drive close-up](drive-detail.jpg) show the empty 79.844 kg Scout after its powered vertical-jump trial. At 6.00 s, the Gazebo contact journal records two floor contact points for each tyre. Both telescopic feet have retracted. The two views use the same link positions to show the relationship between each fixed guide, its sliding foot and the neighbouring drive wheel.

Gazebo/DART ran the physical trial with host control. Isaac Sim 6.2 path traced the recorded transforms at native 3840 × 2160. The [capture receipt](studio-camera.json) records the actual camera matrices, measured floor contacts, image and source hashes, lighting, render wall times and GPU. The factory benches and lamps provide scale and reflections.

The optical model uses the [shared production shell](../../production-mechanism.json.gz). The [material recipe](../../../../assets/factory-optics/rover-finish-v1/materials.json) gives the powder coat and brushed metal a 96 mm texture repeat and the moulded rubber an 80 mm repeat. The guide grain follows the slide axis. The tyre crown and machined wheel face have circumferential texture coordinates. The floor uses the [photographed concrete and shop-light probe](../../../../assets/factory-optics/README.md).

For the motion and the controlled comparison with the original shell, open the [airborne evidence](../README.md).

## Reproduce

Run these commands from the repository root. Use a fresh output directory and point `ISAAC_PYTHON` to your installed Isaac Sim 6.2 Python launcher.

```powershell
python -m operator_ui.bake_scout_finishes --check
& $env:ISAAC_PYTHON isaac_bridge/capture_grounded_scout.py --output build/optics/grounded-studio-delivery
python isaac_bridge/capture_grounded_scout.py --verify results/industrial-linear-hop/production/studio
```

The final command checks the source contact packets, pose, registered surfaces, canonical camera settings, image dimensions and file hashes using ordinary Python.
