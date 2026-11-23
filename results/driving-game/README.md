# Transfer yard driving practice

Open [Drive-3D.html](../../submission/Drive-3D.html) in a WebGL-capable browser. **Start delivery** lets the practice controller steer through a loading yard with two crossing workers. **Take control**, a driving key or a touch pedal switches immediately to manual control. The file contains the renderer, artwork, vehicle model and simulated pedestrians. It works from disk with networking disabled.

| Control | Operation |
|---|---|
| W / Up | Accelerate |
| S / Down | Brake, then reverse |
| A or D / Left or Right | Steer |
| Space | Apply the service brake |
| C | Cycle chase, cockpit and orbit views |
| Drag the scene | Look around in any view |
| Scroll | Zoom the exterior camera |
| R | Return to the start with automatic delivery waiting |

Pass the first barrier on its left at x = 3 m and the second on its right at x = 7 m. Return to the center line at x = 10 m. Brake inside the marked loading bay centered at x = 11 m. The game registers a delivery after 0.35 s at low speed inside the marked longitudinal, lateral and heading tolerances. The roadside people follow explicit simulated walking schedules. Automatic delivery estimates their motion from visible observations and can steer aside or brake. Manual driving gives the player responsibility for steering and braking. Vehicle–barrier contact stops forward penetration and allows reversing out. Pedestrian contacts remain visible in the run's contact count.

The practice vehicle integrates a finite acceleration, steering-rate, braking and bicycle-turn model at 120 fixed simulation steps per second. Its collision footprint extends from 0.39 m behind the reference point to 0.65 m ahead and spans 0.51 m across. The two carriers use the team's 680 mm axle spacing. Their bounded extension responds to the surface heights of a 7% ascent and descent. This model provides immediate steering, camera and route practice. It approximates tire and suspension response and does not simulate a physical rollover. Native QNX commands and Gazebo rigid-body validation are available in the measured trials. [Paired native ascent and descent](../../submission/Grade-Drive.html) · [Observed rollover and takeover](../../submission/Takeover-Replay.html)

The site is rendered as a perspective 3D scene with a depth buffer, an original yellow lift vehicle, rotating wheels, a driver dashboard, articulated workers, physical-scale gate boxes, fixed road geometry, shipping containers, a parked truck and yard hardware. A static shadow map and projected moving silhouettes anchor the objects to the floor. The photographic concrete tile and distant doorway plate are embedded assets. [Art provenance](art.json)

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

The archived receipt binds its interactive mission outcomes and camera captures to the exact HTML SHA-256. [Browser observations](browser.json) · [Deterministic pedestrian comparison](pedestrians.json) · [Chase](chase.png) · [Cockpit](cockpit.png) · [Orbit](orbit.png) · [Mobile](mobile.png)
