# Original floor-scale pickup

[The baseline photograph](grip.jpg) records the original 70.164 kg floor-standing Scout holding the loose 1.000 kg case at 9.48 s. It is frame 237 from the [QNX-controlled trial](native/motion/receipt.json). The primary [two-deck-pivot version](../scout-shoulder-v2/OPTICAL.md) shows the same task with two extra physical joints. The cameras share the lens, framing, assembly cell and lighting. Each robot occupies the position of its own Gazebo trial.

The [original mesh pack](mechanism.json.gz) follows the native trial's independent wheel, arm, pad and case links. The rubber tires have a 120 mm contact radius, the exposed service stand has a 600 mm top and the personnel door in the optical background is 2.016 m high. The [photographic receipt](photo.json) records run, physical frames, renderer, actual dimensions, material witness, source hashes and time at exposure.

```powershell
python operator_ui/bake_industrial_scout.py --check
& $env:ISAAC_PYTHON isaac_bridge/capture_industrial_scout.py --photo-only --source results/scout-industrial-grip/native/motion --mechanism results/scout-industrial-grip/mechanism.json.gz --output build/optics/industrial-grip-before-native
python isaac_bridge/capture_industrial_scout.py --photo-only --verify results/scout-industrial-grip
```

Use a fresh output directory with the workstation's Isaac Sim 6.2 Python launcher. Reconstructing or checking the geometry and receipts uses standard Python.
