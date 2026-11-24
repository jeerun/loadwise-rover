# Scout handling geometry

The 4 g transfer at 6.04 s shows the right-hand mast, moving carriage, two gripper pads and their lower ledges. All three views use run `scout-floor-e1fcc29599437f9a`, visual sample 150. The front view shows the closed grip. The side view exposes the forearm and the one-sided lift support. The rear view shows the mast entering the body and the two folding recovery levers. [Front](grip-front.jpg) · [Side](grip-side.jpg) · [Rear](grip-rear.jpg) · [Camera poses and image digests](angles.json)

A cast housing encloses the recorded mast. Outboard cheeks add thickness to the gripping mechanism while keeping the opening at each specimen contact face. Two return webs connect each lower ledge to its jaw. Each recorded lever carries its own flipper cover, pivot and rounded toe. The wheel radius, joint motion, rigid-body properties and contact geometry come from the original experiment. These cosmetic skins extend beyond several original collision boxes.

## Clearance review

In the first design the loose specimen in the wheel-only backward fall reached 3.871 mm into a crossmember cover at 17.32 s. The revised cover carries its extra thickness behind the specimen-facing edge. The final audit applied seven sets of original Gazebo link poses to the display geometry, including all three specimen weights and both fall directions. Over 5,870 archived instants, the largest additional floor penetration was **0.000973 mm** at a lever toe and the largest additional sampled vertex penetration into the specimen, shelf or support fixtures was **0.000452 mm**. [Per-run results, source digests and maximum depths](clearance.json)

The check uses each display vertex rounded to one micrometre, reference box corners and 36 × 20 reference sphere samples. It compares penetration depth against each source visual at the same recorded instant. Continuous-time, edge/face-only and internal mechanism intersections require separate checks. These measurements describe the viewer geometry; the original Gazebo records supply the physical outcomes.

## Reproduce

The following commands were exercised on the Windows workstation. The clearance check uses Node, vendored Three.js and a Python environment with NumPy. The final command also requires local Chrome or another compatible Chromium build. Set the executable paths to the local equivalents. Images can change with the browser or graphics driver.

```powershell
.\.venv\Scripts\python.exe operator_ui/export_sim_library.py --geometry-page build/scout-rig-review/page.html
.\build\isaac-usd\Scripts\python.exe results/scout-visuals/rig/check.py build/scout-rig-review/page.html --out build/scout-rig-review/clearance.json
node results/scout-visuals/rig/capture.mjs .venv/Scripts/python.exe "C:/Program Files/Google/Chrome/Application/chrome.exe" build/scout-rig-review/page.html build/scout-rig-review/recapture
```
