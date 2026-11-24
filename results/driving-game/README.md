# Transfer yard driving practice

Open [Drive-3D.html](../../submission/Drive-3D.html) in a WebGL-capable browser. **Start delivery** lets the practice controller steer through a loading yard with two crossing workers. **Take control**, a driving key or a touch pedal switches immediately to manual control. The file contains the renderer, artwork, vehicle model and simulated pedestrians. It works from disk with networking disabled.

| Control | Operation |
|---|---|
| W / Up | Accelerate |
| S / Down | Brake, then reverse |
| A or D / Left or Right | Steer |
| Space | Apply the service brake |
| C | Cycle chase, cockpit, orbit and detail views |
| Drag the scene | Look around in any view |
| Shift + drag | Slide the exterior camera sideways, or lean inside the cockpit |
| Scroll | Zoom the exterior camera |
| R | Return to the start with automatic delivery waiting |

Pass the first barrier on its left at x = 3 m and the second on its right at x = 7 m. Return to the center line at x = 10 m. Brake inside the marked loading bay centered at x = 11 m. The game registers a delivery after 0.35 s at low speed inside the marked longitudinal, lateral and heading tolerances. The roadside people follow explicit simulated walking schedules. Automatic delivery estimates their motion from visible observations and can steer aside or brake. Manual driving gives the player responsibility for steering and braking. Vehicle–barrier contact stops forward penetration and allows reversing out. Pedestrian contacts remain visible in the run's contact count.

The practice vehicle integrates a finite acceleration, steering-rate, braking and bicycle-turn model at 120 fixed simulation steps per second. Its collision footprint extends from 0.39 m behind the reference point to 0.65 m ahead and spans 0.51 m across. The two carriers use the team's 680 mm axle spacing. Their bounded extension responds to the surface heights of a 7% ascent and descent. This model provides immediate steering, camera and route practice. It approximates tire and suspension response and does not simulate a physical rollover. Native QNX commands and Gazebo rigid-body validation are available in the measured trials. [Paired native ascent and descent](../../submission/Grade-Drive.html) · [Observed rollover and takeover](../../submission/Takeover-Replay.html)

The same perspective camera renders the forklift, its moving wheels and carriers, the two workers, solid gates, shipping containers, parked truck and dispatch buildings. The receiving door opens onto an exterior with bollards, roller shutters, a canopy and silos. The GPU shades the sky from the viewing direction and generates concrete grain, tire wear and damp areas in world coordinates. Light casts static shadows from the buildings and moving silhouettes from people and the vehicle. A small canvas draws lettering, glass and panel graphics for the meshes. [Art provenance](art.json)

## Reproduce

From the repository root:

```sh
python operator_ui/export_driving.py --check
node operator_ui/check_pedestrians.cjs
```

The exporter rebuilds the offline HTML when invoked without `--check`. The browser check starts a temporary Chromium profile, opens the shipped file with HTTP blocked, operates actual keyboard, pointer and touch events, and writes frame captures and a receipt. The following command uses the Chrome installation tested on Windows. Supply an installed Chromium path for another host.

```powershell
node operator_ui/check_driving_game.mjs .venv/Scripts/python.exe "C:/Program Files/Google/Chrome/Application/chrome.exe" submission/Drive-3D.html build/driving-browser-qa
```

The browser also audits texture uploads and image requests. After auto delivery, real pointer input slides the camera across the doorway. An offscreen depth pass draws the actual yard, vehicle and workers, then counts visible pixels from the doorway lintel and individual meshes beyond it. The receipt records their world bounds, projected centroids at both camera positions, and displacement relative to the lintel in a 384-pixel-wide view. The displayed film and screenshots use the normal materials. [Browser observations](browser.json) · [Deterministic pedestrian comparison](pedestrians.json)

Chrome 157 loaded 40,738 static yard triangles with zero image requests. The 1920 × 1080 Detail capture rendered into a 2304 × 1184 WebGL buffer before the first physics step. It shows the sprung graphite body, wheel guards, mast sheaves, chained lift carriage, roof sensor, timber load and straps. During driving, the steered guard follows its carrier, the tire tread turns with the wheel, and the damper spans the two moving attachment points. A 0.86 m sideways camera shift displaced the distant dispatch canopy by 15.19 pixels relative to the lintel in the depth probe.

Automatic delivery finished all four checkpoints in 19.21 simulated seconds with zero contacts and a closest pedestrian clearance of 0.224 m. A separate keyboard-driven delivery finished all four in 26.09 simulated seconds with zero contacts. The deliberate collision reached Gate A at x = 2.15 m, stopped, and reversed away.

[Detail, full HD](inspection-hd.png) · [Chase](chase.png) · [Cockpit](cockpit.png) · [Orbit](orbit.png) · [Dispatch apron](dock-apron.png) · [Manual delivery close-up](manual-close.png) · [Mobile touch controls](mobile.png)
