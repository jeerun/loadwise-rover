# Through the packing entrance

[![An orange-cased carrier on the packing deck, with three loaded carriers in the foreground](studio/fleet.jpg)](../../../submission/Packing-Fleet.html)

Open the [offline replay](../../../submission/Packing-Fleet.html). The orange case identifies the carrier crossing from production into packing. Three carriers with teal cases occupy the staging row. In the photograph, QNX command 259 approves 0.850 m/s. At the same 6.52 s sample, Gazebo measures 0.834 m/s. Each wheel and steering carrier uses its own recorded transform. [Original UHD photograph](studio/fleet.jpg) · [Camera, sample and native reply](studio/fleet-camera.json) · [Continuous film](studio/Passage.mp4) · [Frame records](studio/passage-camera.json)

| What to inspect | Where to look |
|---|---|
| How the two halls connect | [Whole factory](studio/whole.jpg), [view through the doorway](studio/doorway.jpg) and [packing equipment](studio/packing.jpg). These architectural photographs use a paused, unoccupied stage. The two shells share a 2.00 m wide opening. |
| Which vehicle moves | The fixed film camera faces the doorway from inside packing. The floor plan follows all four measured chassis positions, including the approach on the other side of the wall. The marker and three speed readings share one simulation time. |
| What is on the floor | At 3.20 s the leading axle reaches the cable cover. At 4.50 s it reaches the 5% approach ramp. The cross-section gives the local floor height and the telemetry gives the vehicle response. An exposed section of power lead sits outside the drive lane. |
| How to find the workcell again | Open [the factory desk](../../../submission/index.html#packing), select **D · Packing annex**, then **Connecting doorway**. Select **Plan** to inspect the adjoining floor and labeled work areas. |
| Where the cargo can be unloaded | [Receiving A and B](../../endurance-v2/shelf/README.md) have separate physical handoff records. The packing passage ends with its 30 kg case secured on the vehicle. |

## Reproduce

The [experiment record](../../endurance-v2/portal-fleet/README.md) contains the native build, world, immutable layout, start command and raw observations. From the repository root, verify the published physics and desk with Python and Node.js. The archived browser checks cover desktop and phone-sized Chrome viewports.

```text
python -m gazebo_bridge.check_packing_passage --check --negative
python operator_ui/export_endurance.py --check
node operator_ui/check_factory_expansion.mjs --check
python operator_ui/export_packing_fleet.py --check --require-media
```

For a fresh capture, set `ISAAC_ROOT` to the Isaac Sim 6.2 workstation installation and `FFMPEG` to the full path to FFmpeg, with ffprobe beside it. Write to a new review directory first. The renderer reads the measured poses with the timeline paused.

```powershell
& "$env:ISAAC_ROOT/python.bat" isaac_bridge/capture_packing_studio.py --output build/packing-shots
& "$env:ISAAC_ROOT/python.bat" isaac_bridge/capture_portal_fleet.py --output build/packing-shots
& "$env:ISAAC_ROOT/python.bat" isaac_bridge/film_portal_fleet.py build/packing-motion --ffmpeg $env:FFMPEG
python isaac_bridge/capture_packing_studio.py --check --output build/packing-shots
python isaac_bridge/capture_portal_fleet.py --check --output build/packing-shots
python isaac_bridge/film_portal_fleet.py build/packing-motion --check --ffmpeg $env:FFMPEG
```

The workstation recorded each 3840 × 2160 photograph at 256 path-tracing samples per pixel. The source receipts include optical settings, render times and geometry hashes. The offline film uses 1920 × 1080. The physical evidence comes from Gazebo Harmonic/DART and the QNX 8.0 x86-64 guest. [Architectural camera receipt](studio/camera.json) · [Rendering source](../../../isaac_bridge/capture_portal_fleet.py) · [Asset attribution](../../../docs/ASSETS.md)

The earlier cutaway looked open from above but its solid wall blocked the doorway at vehicle height. The recorded before/after rays cross the same seam in two directions. Adjacent wall hits serve as a positive control. [Earlier view](before/whole.jpg) · [Earlier ray hits](before/portal-probe.json) · [Current doorway](desktop-portal.jpg) · [Current desktop and phone-width tests](browser.json)

## Capture and trial limits

The renderer used 150 device-wide GPU samples during the motion capture. Median GPU utilization was 100%, with a sampled peak of 8,093 MiB allocated across the device. After the first shutter, the following 218 frames and encoding took 157.72 wall seconds. Playback is 25 fps. All 219 decoded frames were compared to optical readbacks and 7,884 link transforms were checked. [Six observed moments](studio/contact-sheet.jpg) · [GPU samples](studio/render-performance.json) · [Optical registration](studio/optical-registration.json)

The photographed trial uses the 1 ms physics step. In two further 0.5 ms trials, one delivery stopped early on host command expiry and one reached the goal. The successful repeat finished 5.13 mm from the original final position. These individual outcomes bound the interpretation of the film. [Finer-step runs, failed attempt and comparison](../../endurance-v2/portal-fleet-fine/)
