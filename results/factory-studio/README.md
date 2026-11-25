# Factory studio cameras

[Open the factory desk](../../submission/index.html#floor). Select a department to see its equipment and the recorded vehicle placement. Orbit mode opens the browser mesh from which these cameras were exported.

The photographs use Isaac Sim 6.2 PathTracing at 2560 × 1440. The original industrial layout is an illustration. Its four-wheel rover pose comes from a Gazebo trial with native QNX command approval. The machining inspection view uses the separate three-link, host-controlled Scout experiment. Each picture has a fixed simulation time. The stage timeline was paused for both photography and registration.

| View | Photograph | Placement |
| --- | --- | --- |
| Dispatch survey | [Whole hall](hall.jpg) | Raised, offset case at the governed turn |
| Storage | [Receiving A](storage.jpg) | Recorded arrival at the storage department |
| Production | [Receiving B](outfeed.jpg) | Recorded arrival beside the production outfeed |
| Inspection | [Scout fixture](inspection.jpg) | Corridor camera at the measured Scout pose, translated into the service department |
| Production aisle | [Floor camera](aisle.jpg) | The docked carrier and equipment case at operator height |
| Machining | [Line camera](line.jpg) | The roller line and the interiors of the machine enclosures |

The [six-camera comparison](camera-comparison.jpg) pairs each original 1600 × 900 browser view with its registered studio capture. The [layout](layout.json.gz) retains the exported triangles, instances, materials, viewpoints and source run IDs. The renderer rounds sheet-metal edges within their original outer dimensions. Local work lamps illuminate each spindle and vice. Captured concrete, plywood and workshop radiance supply texture and reflections. The rendered walls, glazing, machines and conveyor occupy their exported positions. The two-wheel components follow the mapped Scout links. Gazebo owns the measured motion and collision model. [Optical assets and licences](../../assets/factory-optics/README.md)

## Verify

```sh
python isaac_bridge/check_factory_studio.py
```

The standard-library check reads the original physical journals, matches the exported link matrices to their timestamped world poses, authenticates photos, layout and source, then reproduces each visible anchor's predicted location and photographed centroid. A separate triangle ray test checks that the Scout's own surface is the first visible geometry along the sightline to its body. It caught an interim roof panel 4.679 m in front of the robot.

The registration pass hides the set and places a coloured sphere at each original department anchor. The [receipt](studio.json) stores the measured sensor patch and source matrices. Visibility in this pass means the anchor is inside the camera frustum. Selectable marks are projected from the registered coordinates.

## Reproduce a rendering

Run these commands at the repository root. Supply the team's installed Python, Chrome and licensed Isaac Sim 6.2 launcher paths. Begin each render with a fresh output directory. The browser export is optional when using the captured layout.

```powershell
node operator_ui/export_factory_optics.mjs $env:LOADWISE_PYTHON $env:LOADWISE_CHROME submission/index.html build/optics/review/hall.json
& "$env:ISAAC_SIM_PATH/python.bat" isaac_bridge/capture_factory_hall.py --layout build/optics/review/hall.json --before build/optics/review/before-hall.png --output build/optics/review/photos
python isaac_bridge/check_factory_studio.py build/optics/review/photos
```

To photograph the exact retained model, pass `--layout results/factory-studio/layout.json.gz` and omit the optional `--before`. Pixel values can depend on the GPU driver and shader library. The optical registration check allows a maximum centroid error of three native sensor pixels.
