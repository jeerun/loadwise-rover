# Two measured floor contacts

[Cable entry, 6.44 s](cable-detail.jpg) and [raised deck, 10.80 s](crossing.jpg) show the original 1 ms **HOST REFERENCE** trial `industrial-floor-c0bc483be0eaedcf`. Both 3840 × 2160 photographs came from native-resolution Isaac Sim 6.2 path tracing on the workstation RTX 5080. Each camera places the unloaded Scout's eleven moving link frames at their Gazebo world transforms. The upper faces and exposed cable ends come from the recorded SDF. Both wheels touched the named surface at each recorded exposure.

The cabinet, cable continuation beyond the measured lane, tread texture, plate understructure, fasteners and surrounding warehouse are optical assets. The trial measures contact with a fixed protected cable and rigid plates. The separate [native floor report](native/review.json) identifies the QNX-controlled run. The photographs above use the host trial in [1ms](1ms).

From the project root, with the local Isaac Python launcher in `$env:ISAAC_PYTHON`, use fresh output directories.

```powershell
& $env:ISAAC_PYTHON isaac_bridge/capture_industrial_course.py --output build/optics/industrial-crest-clear
& $env:ISAAC_PYTHON isaac_bridge/capture_industrial_course.py --cable --output build/optics/industrial-cable-clear
python isaac_bridge/capture_industrial_course.py --verify results/industrial-floor-course
python isaac_bridge/capture_industrial_course.py --verify results/industrial-floor-course --cable
```

The [wide camera receipt](camera.json) and [contact camera receipt](cable-camera.json) identify source frame, physical patch, world and pose hashes, full-resolution photo, timed exposure, code and licensed lighting assets. The floor-crossing model uses the geometry shared with the industrial pickup. The measured course has neither a load nor a pickup stand.
