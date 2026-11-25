# Meeting in the receiving aisle

Two carriers share the passing bay. Each carries a centred 30 kg case. QNX 8.0 grants A the main lane and B the passing lane. A synchronous bridge applies each traffic decision to steering and wheel actuation in Gazebo Harmonic/DART. The physics step is 1 ms and the traffic command period is 20 ms.

| View | Source event |
| --- | --- |
| [Factory aisle](hall.jpg) | At 5.44 s, reply 273 grants the rolling pass. The measured vehicle envelopes are 0.452 m apart. A travels at 1.050 m/s and B at 1.033 m/s. |
| [Carrier detail](carriers.jpg) | At 5.70 s, reply 286 keeps both vehicles moving. The envelope clearance has increased to 0.479 m. The foreground carrier's tyres, restraint hardware and identification plate are visible at native resolution. |

Both pictures are 3840 × 2160 recorded replays rendered in Isaac Sim 6.2. Each image uses nine independently recorded world transforms per vehicle. The [receipt](camera.json) joins them to the physical observation, exact native response and image hashes. The original six collision boundaries determine the beam layout. The shelf stock, loading door and receiving conveyor are optical set dressing for this encounter. The [original 25 fps film](../passing-bay/passing-bay.mp4) shows the passage in motion and the [trial report](../../endurance-v2/traffic/rolling-pass/trial.json) includes both dock times.

## Reproduce the two photographs

Set `ISAAC_PYTHON` to the Python launcher in a licensed installation of Isaac Sim 6.2. Run from the repository root. Use an empty output path.

```powershell
& $env:ISAAC_PYTHON isaac_bridge/capture_working_hall.py --output build/optics/working-hall-release
python isaac_bridge/capture_working_hall.py --verify results/endurance-review/working-hall
```

The verifier uses ordinary Python to check the physical pose and native command joins, material maps, source and JPEG hashes, and photograph dimensions. [Warehouse asset provenance](../../../assets/factory-optics/README.md)

## Inspect the encounter offline

Open the [passing aisle in the operator desk](../../../submission/index.html#traffic). Select **Factory aisle** or **Carrier detail** to seek to the photograph's measured positions and QNX permit. **Replay the encounter** follows the two moving vehicles. **Save 4K still** downloads the selected original at 3840 × 2160. The conveyor link opens the separate post-dock experiment at Receiving B.

Check the archived desktop and phone results with `node operator_ui/check_working_hall.mjs --check`. To repeat the browser test, supply a project Python and a local Chrome or Edge executable. The check opens the offline files, decodes the two images and the traffic movie, opens both receiving stations, and seeks to observed strut contact in the self-righting movie. [Browser receipt](browser/receipt.json)

```sh
node operator_ui/check_working_hall.mjs python "/path/to/chrome"
```
