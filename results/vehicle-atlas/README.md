# Vehicle atlas

Each plate photographs one measured Gazebo pose in the offline vehicle studio. The tractor, rack, pallet, arms, package and recovery levers follow the links present in that particular recording. The warehouse, materials, body fairings and inspection lighting are presentation geometry. The render ran with the physics timeline paused. [Shot index and source hashes](atlas.json) · [Contact sheet](contact-sheet.jpg)

| Trial group | Selected plates |
| --- | --- |
| Equal-mass cargo, governor takeover and chicane | [Low cargo](00.jpg) · [Raised offset](01.jpg) · [Recorded rollover](02.jpg) · [Late steering](06.jpg) |
| Fork carriage, crossings and blind corner | [Low lift](07.jpg) · [High lift](08.jpg) · [Yield to crossing cart](09.jpg) · [Limited approach](12.jpg) |
| Floor and suspension | [Raised floor joint](15.jpg) · [Ramp](16.jpg) · [Active platforms](17.jpg) · [Locked platforms](18.jpg) |
| Two-wheel prototypes | [Floor course](22.jpg) · [Front fall at 17.44 s](23.jpg) · [Back fall](24.jpg) · [4 g lift at 6.00 s](26.jpg) · [Combined trial](28.jpg) |

The trace for each shot identifies its original run, simulation time, Gazebo source bytes and observed anchor pose. Three equal-mass cargo shots join the native LW2 route proof through the atlas verifier. Other families keep their controller evidence in their individual experiment directories. The floor-joint and ramp recordings use the host controller. A plate documents one sampled pose. Use the experiment's time series to judge contact, wheel clearance, stability or completion. The load and platform motion in different trial families came from different physical models.

The joint and ramp plates use the closest retained presentation samples to the wheel-gap maxima in the independent terrain audit. The underlying maxima occurred at 12.04 s and 12.28 s. The presentation frames are 12.02 s and 12.26 s, respectively. [Terrain audit](../terrain-study/audit.json)

The Scout transfer station has a bolted pedestal and a perforated bracket outside the jaw corridor. The steel insert preserves the full original top face at both stations. The source measures 26 × 11 mm and the receiver 85 × 42 mm. A conservative bounding-box check compared the added pedestal geometry with the other recorded links. Across seven trials and 5,870 archived poses, the six pedestal trials produced 240,456 comparisons and at least 23.91 mm of separating-axis clearance. The seventh trial has a moving shelf with the original footprint. This check describes sampled presentation geometry. [Before and after at 6.00 s](station-before-after.jpg) · [Geometry audit](station-clearance.json) · [Photographic provenance](station-review.json)

The suspension rig photograph shows the deck, slider barrels, rods and axle bearing seats above two separately supported road tables. Its comparison uses the same 4.02 s sample from case 17. The earlier picture uses the follow camera and the current picture uses the detail camera. [Suspension rig before and after](leveling-before-after.jpg) · [Photographic provenance](leveling-review.json)

## Check and reproduce

The portable check reads the 30 JPEG bitstreams, verifies dimensions and hashes, and looks up each pose in the original Gazebo archive. It runs without a GPU or Isaac Sim.

```powershell
& .venv/Scripts/python.exe -m isaac_bridge.check_atlas --negative
& .venv/Scripts/python.exe -m isaac_bridge.check_station --saved results/vehicle-atlas
```

The workstation capture requires a local Chromium executable and a working Isaac Sim 6.2.0 installation. Choose an unused render destination. In each command, the file paths refer to the repository root. The kit interpreter lives in the installed Isaac Sim folder.

```powershell
$chrome = 'C:/Program Files/Google/Chrome/Application/chrome.exe'
& .venv/Scripts/python.exe -m operator_ui.export_sim_library --geometry-page build/final-studio-geometry.html
node operator_ui/capture_studio_sources.mjs .venv/Scripts/python.exe $chrome build/final-studio-frames build/final-studio-geometry.html
& "$env:USERPROFILE/isaac62/python.bat" isaac_bridge/studio_atlas.py --frames build/final-studio-frames --out build/final-vehicle-plates --samples 64
& .venv/Scripts/python.exe -m isaac_bridge.check_station --frames build/final-studio-frames --output build/final-studio-clearance.json
& .venv/Scripts/python.exe -m isaac_bridge.check_atlas --atlas build/final-vehicle-plates --evaluated build/final-studio-frames --negative
```

The capture records the SHA-256 digest of the page used to extract the meshes and optics. A release page can later acquire links to those photographs. Comparing a regenerated scene with `--evaluated` checks the evaluated scene geometry, original textures, transforms and optics without requiring the same outer HTML bytes. Content-addressed texture copies and intermediate USD meshes remain outside Git. Each 1920 × 1080 JPEG was captured with the Isaac RTX PathTracing renderer, a 64-sample target and its denoiser. GPU frame generation and browser playback are separate operations.

The published atlas uses the geometry-only page with SHA-256 `ec616245ec8282c8c6e6404e287d828300100f5cf4e7d4f9b2d40cc6da08af62`. [Independent audit](audit.json)
