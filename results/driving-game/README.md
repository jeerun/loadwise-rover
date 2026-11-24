# Transfer yard driving practice

Open [Drive-3D.html](../../submission/Drive-3D.html) from disk. **Start delivery** drives the loaded carrier through two gates and two automated transfer crossings to its dock. **Take control**, a driving key or a touch pedal gives you steering and braking. The page runs the practice model locally with its renderer, materials and mesh data.

| Control | Action |
| --- | --- |
| W / Up, S / Down | Accelerate, or brake and reverse |
| A / Left, D / Right, Space | Steer and apply the service brake |
| Chase, Cockpit, Orbit, Detail, Traffic, or C | Select a camera. Traffic follows the nearer transfer machine. |
| Drag, Shift + drag, scroll | Look around, move the camera sideways, zoom |
| 2D plan / Compare decisions | Inspect the live clearance forecast or branch at one selected tick |
| R | Reset to a stopped automatic delivery |

The 120 Hz practice vehicle follows a 7% ascent and descent on a 0.68 m wheelbase. Its collision footprint spans 0.51 m and extends from 0.39 m behind the reference to 0.65 m ahead, covering the tines. Steer left at x = 3 m, right at x = 7 m and return to center at x = 10 m. Hold a low speed for 0.35 s in the marked dock at x = 11 m. This finite bicycle model supports immediate driving and steering comparisons. The Gazebo trials demonstrate QNX-governed vehicle motion and separately measure solver contacts. [Native crossing](../crossing/README.md) · [Grade trial](../../submission/Grade-Drive.html) · [Rollover](../../submission/Takeover-Replay.html)

## Cross traffic

At x = 4.90 m the inbound machine T-01 travels across the aisle. At x = 8.85 m T-02 approaches, stops and reverses with its heading fixed. Their 86 mm diameter wheels turn according to signed travel, with a modeled acceleration limit of 2.25 m/s². The actual WebGL mesh radius measures 0.210000003 m against the 0.210 m circular contact bumper. Release depends on the approaching carrier’s route station. Visible observations drive the predictor. A transfer machine continues on its own schedule when the carrier waits.

| Trial | Outcome |
| --- | --- |
| Automatic delivery | Four checkpoints, 19.483 simulated seconds, zero contacts, minimum cart clearance 0.204 m |
| Keyboard delivery | Four checkpoints, 26.458 simulated seconds and zero contacts in the captured browser run |
| Outbound decision fork | Route only made contact 1.808 s after the fork. Predictive assist maintained 0.204 m minimum clearance. |
| Returning decision fork | Route only docked in 5.242 s with 2.68 mm of clearance. Predictive assist maintained 0.780 m through the eight-second horizon. |

The contact metric uses the shortest signed distance from the cart bumper to the player’s rotated footprint. A contact remains recorded even after reversing or reaching the dock. [Machine motion and full-route results](traffic.json) · [Paired branches](forks.md) · [Browser controls, frame and timing receipt](browser.json)

## Graphics and captures

The desktop WebGL2 view renders nine original USD-derived body, steering and wheel links, plus the mechanical mast, cargo case, two machine stations and 4,533 warehouse instances. Directional shadows, filtered environment lighting, physical materials and a metric screen-space contact pass shade the scene. Narrow displays keep directional shading and wheel-contact shadows. WebGL1 uses procedural geometry. The 2D plan remains playable without WebGL. The graphics are interactive browser rasterization. The [Isaac and QNX evidence](../isaac-feasibility/audit.json) identifies the specialized runs.

- [Carrier inspection at 1080p](vehicle-hd.png) · [Previous renderer at tick zero](before-detail.png) · [Current renderer from the same camera](inspection-hd.png) · [Camera and source comparison](comparison.json)
- [Infeed magazine](infeed-zone.png) · [T-01 crossing](transfer-cart-hd.png) · [Roller return station](return-zone.png) · [T-02 crossing](return-bay-hd.png)
- [Front camera](cockpit.png) · [Dispatch doorway](dock-apron.png) · [2D plan](plan.png) · [Mobile driving](mobile.png) · [Asset provenance](art.json)

## Reproduce

```sh
python operator_ui/export_driving.py --check
node operator_ui/check_pedestrians.cjs
node operator_ui/check_decision_forks.cjs --check
```

The first command compares the standalone page with a fresh export; omit `--check` to rebuild. The second retains the existing test command and exercises the new machines. The browser test uses keyboard, pointer and emulated touch input, disables networking, inspects 3D projection and occlusion, and checks each graphics fallback. Supply your installed Chromium binary. Tested on Windows with Chrome 157.

```powershell
node operator_ui/check_driving_game.mjs .venv/Scripts/python.exe "C:/Program Files/Google/Chrome/Application/chrome.exe" submission/Drive-3D.html build/driving-browser-qa
```

For the matched baseline comparison, materialize the earlier committed standalone file and run the camera check. The historical SHA is embedded in the verifier. The shipping 32.5-second film and pedestrian reference receipt remain archived with the code used for that recording. [Earlier film and provenance](capture.md)

```powershell
python -c "from pathlib import Path; import subprocess; p=Path('build/drive-original-before.html'); p.parent.mkdir(exist_ok=True); p.write_bytes(subprocess.check_output(['git','show','1111c89:submission/Drive-3D.html']))"
node operator_ui/check_drive_comparison.mjs .venv/Scripts/python.exe "C:/Program Files/Google/Chrome/Application/chrome.exe" build/drive-original-before.html submission/Drive-3D.html results/driving-game
```
