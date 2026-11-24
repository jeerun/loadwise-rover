# Vehicle studio browser evidence

The offline WebGL viewer loads 30 recorded Gazebo trials, including the equal-mass cargo comparison, a rollover, lift and suspension experiments, floor obstacles, and two-wheel handling and recovery. Each recording retains its original run and source directory. The native-QNX and host-only trials retain their individual evidence in the linked analysis pages. [All 30 follow views](contact-sheet.jpg) · [Browser and source evidence](browser.json)

The browser check joins the displayed anchor position to the original compressed Gazebo file at the initial sample, a sampled midpoint and the terminal sample. The positional tolerance is 20 micrometres for the Float32 visualization export. The three camera controls must produce distinct viewport images at a fixed frame in every trial. The test also checks playback, pause, seek, family selection, the source-geometry switch, offline loading and mobile layout. Chrome reported WebGL 2 on the desktop RTX 5080 through ANGLE/D3D11.

The photographs below use the same WebGL canvas and controls as an operator.

| Recorded witness | Screenshot |
| --- | --- |
| Warehouse aisle and raised rack | [Aisle](warehouse.jpg) · [Overview](overview.jpg) · [Vehicle detail](vehicle.jpg) |
| Equal-mass raised-offset nominal run at the terminal rollover | [Rollover](rollover.jpg) |
| Forklift and cable seam | [Lift](lift.jpg) · [Raised cable](terrain.jpg) |
| Loaded Scout front fall at 17.44 s, and the 4 g lift | [Desktop fall](scout-fall.jpg) · [Same frame on mobile](scout-fall-mobile.jpg) · [Two-hand lift](scout-hands.jpg) |
| Narrow-screen controls and original RTX photograph | [Mobile](mobile.jpg) · [4 g station photograph on mobile](scout-station-rtx-mobile.jpg) |

Run from the repository root. The first command verifies the committed page, source poses, media and receipt with Node and Python. The second opens a fresh headless Chromium profile and writes new screenshots. These invocations were exercised on Windows.

```powershell
$py = '.venv/Scripts/python.exe'
node operator_ui/check_sim_library.mjs $py --check-saved results/studio
node operator_ui/check_sim_library.mjs $py 'C:/Program Files/Google/Chrome/Application/chrome.exe' build/studio-review
```
