# Shoulder and drive assembly

The [front three-quarter photograph](assembly.jpg) shows how the two arm drives meet the chassis. Follow each wheel cheek up to its shoulder, then through the split deck pivot and onto the tapered arm casting. The dark covers follow their respective moving links. The orange 1 kg case is a separate body held between the fingers.

| Recorded view | Time | Observed support |
| --- | ---: | --- |
| [Carrying between stations](carrying.jpg) | 11.60 s | Both pads touch. The case clears the stand top by 222.20 mm. |
| [Delivered at B](delivered.jpg) | 26.80 s | B supports the case. The pads have opened and the balanced vehicle has withdrawn. |

The two station photographs use the same tripod position. The closer assembly view uses the carrying pose. Each image is a native 3840 × 2160 path-traced exposure of a paused Isaac Sim 6.2 scene on the RTX 5080. The physical source is a **HOST REFERENCE** Gazebo/DART experiment at a 1 ms timestep. The [original station-camera photographs](../optics/README.md) preserve the earlier service housing at the same two times.

The [editable assembly recipe](../../../operator_ui/bake_workcell_scout.py) attaches optical components to measured link frames in metres. The [portable model](mechanism.json.gz) binds the model, world, 675-sample journal and original geometry source. All 13 case pieces, 23 source stand pieces and six pieces on each finger pad retain the original local transforms and vertices. The largest measured separation between the registered parent and child shoulder centres across the full trial was 0.000385 mm.

During capture, all 16 rig transforms, including the two independent stands and the free case, are read back against their physical poses. A separate post-exposure colour pass measures the visible pixels of each arm and the case at 1280 × 720. The [receipt](camera.json) records the source links, exact contact pairs, finish maps, framing, visibility results and output hashes.

From the repository root, these checks run without Isaac Sim. To produce new photographs, set `ISAAC_PYTHON` to the local Isaac Sim 6.2 launcher. Use a new output directory.

```powershell
python operator_ui/bake_workcell_scout.py --check
python isaac_bridge/capture_scout_service_finish.py --verify results/shoulder-transfer/service-finish
& $env:ISAAC_PYTHON isaac_bridge/capture_scout_service_finish.py --output build/optics/new-shoulder-service
```
