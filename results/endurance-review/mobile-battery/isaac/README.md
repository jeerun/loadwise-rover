# Mobile battery insertion

The orange replacement and graphite outgoing pack are two free, 6 kg simulated bodies. The camera opens at 14.96 s during the model-bound QNX station's INSERT command. The separate drive governor approved zero speed at this sample. The independent physical audit traces the later release and drive-away. [Open the recorded comparison](../../../../submission/Mobile-Battery.html) · [Physical and native evidence](../../../endurance-v2/mobile-battery/native-audit.json)

Isaac Sim 6.2 rendered the production frame on an RTX 5080 using 256 requested path-tracing samples per pixel. The paused stage uses the measured poses of all ten carrier links, both dock links and both individual packs. Optical geometry shares the same editable tray, pack, original vehicle optics and outbound hall as the interactive review. The camera receipt binds the selected physical sample, appearance sources, material textures, projection and image. [Open the 3840 × 2160 photograph](insert.jpg) · [Camera and source registration](camera.json)

Run the portable check from the repository root.

```sh
python -m isaac_bridge.capture_mobile_battery --check
```

To reproduce the frame, first rebuild the measured mobile review. Open its frozen offline scene through the local Chromium capture helper, then run the photographer in the installed Isaac Sim Python environment.

```sh
python -m operator_ui.export_mobile_battery
node isaac_bridge/export_mobile_stage.mjs <project-python> <chrome> build/mobile-isaac-rtx/model.json.gz
<isaac-python> isaac_bridge/capture_mobile_battery.py --scene build/mobile-isaac-rtx/model.json.gz --out build/mobile-isaac-repeat
python -m isaac_bridge.capture_mobile_battery --check --out build/mobile-isaac-repeat
```
