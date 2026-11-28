# Single-page site

**Floor monitor** opens on the selected trial's 1080p warehouse camera. **Floor plan**, **Orbit** and **Follow** share its simulation clock. Click **Turn entry** to see native approval and measured ground speed with the rover's position. Both 30 kg load runs release at 6.00 s. Replay samples are 20 ms apart and the film uses the nearest available 25 fps frame. The independent floor receipt binds the page, desktop and phone images to the same native sample. [Desktop](desktop-floor-monitor.jpg) · [Phone](mobile-floor-monitor.jpg) · [Phone floor plan](mobile-floor-plan.jpg) · [Browser receipt](floor-browser.json) · [Lift trial audit](../platform-lift/README.md)

Open the downloaded console locally in Chrome or Edge. It opens on **Warehouse**, with **Turn**, **Overhead**, **Aisle** and **Chassis** cameras. The panel shows the selected payload, recorded path and native command. **Drive** opens the playable 3D yard. **QNX replay** shows two Gazebo chicane runs steered by the native QNX x86-64 executable. **QNX results** links each measurement to its original record. [Offline console](../../submission/LoadWise-Rover.html)

On **2-wheel Scout → QNX replay**, choose **Specimen lift** to seek the 4 g transfer to 6.00 s with the hands camera. Choose **Front fall** for the mechanism camera at 17.44 s in the separate recovery run. The QNX guest supplied the wheel torque and lever references for the recorded trials. Use **Watch balance**, **Watch fall** and the 2D inset to inspect eight falls. The transfer course contains three full transfers with specimens of 2, 4 and 8 g. **Floor courses** contains four host-controlled drives without hands. [Scout replay](../../submission/LoadWise-Rover.html#scout/qnx) · [Photographs and physical sources](../product-studio/README.md)

The **Turn** camera fills the opening with the raised-offset rack at 3.80 simulation seconds. The adjacent panel separates the planner’s 3.150 m/s request, QNX approval of 0.990 m/s and Gazebo’s 0.993 m/s observation. Expand **Command & payload details** for the curvatures, source state 189 and QNX reply 235. **Overhead** shares that instant. **Aisle** and **Chassis** show their own low-rack recording. **Guest terminal** opens the captured target session, while **Controller loss** opens separate process-loss and guest-freeze records. [Desktop opening](desktop-warehouse-turn.jpg) · [Phone opening](mobile-warehouse-turn.jpg) · [Verified camera and command](../rack-cassette/receipt.json) · [Native target receipt](../robot_motion/raised_offset_adaptive/native.json)

On **Controller loss**, the November 24 run shows the change of command authority while the rover was already braking for the turn. The host measured 74.8 ms between its SIGTERM request and expiry. Expand **Inspect the native decision and thread samples** to follow state 73 into command 93, or enlarge the chart to examine the receiver hold that preceded motion. The older process-termination and whole-guest pause experiments each retain their own run IDs. [Desktop](desktop-controller-loss.jpg) · [Phone](mobile-controller-loss.jpg) · [Native receipt](../qnx-route-observer/trials/producer-loss/receipt.json)

| View | Address | Source |
| --- | --- | --- |
| Cargo Rover · Warehouse | `#cargo/warehouse` | [Turn lens](../rack-cassette/receipt.json) and [industrial cameras](../replay-cameras/industrial/gallery.json), linked to two native QNX runs |
| Cargo Rover · Drive | `#cargo/drive` | [Drive-3D.html](../../submission/Drive-3D.html), a browser practice model |
| Cargo Rover · Compare loads | `#cargo/loads` | [Rack-Decision.html](../../submission/Rack-Decision.html), nine paired deliveries with native QNX commands and three nominal controls |
| Cargo Rover · QNX replay | `#cargo/qnx` | [Simulation-Desk.html](../../submission/Simulation-Desk.html), two native QNX / Gazebo trials |
| Scout · QNX replay | `#scout/qnx` or `#scout` | [Physical recordings](../../submission/Scout-QNX.html) and [portrait-to-pose sources](../product-studio/portraits.json) for the grasp and recovery entry points |
| Scout · Floor courses | `#scout/floor` | [Scout-Floor.html](../../submission/Scout-Floor.html), four host-controlled Gazebo drives without hands |
| QNX results | `#qnx-results` | Per-source hashes below each experiment, including the CUDA steering trial |
| Recorded controller loss | `#qnx-results/controller-loss` | [Verified thread and command observations](../qnx-route-observer/audit.json) |

The five demonstrations are embedded byte for byte. The browser receipts and digests of Drive-3D and Simulation-Desk stay valid. Scout-QNX and Scout-Floor are built for this page, and this folder's check is their browser evidence. [Scout-Factory.html](../../submission/Scout-Factory.html), the page with the earlier hands, is no longer embedded. It stays in the submission folder with its own receipt, and the results tab links to it. The page starts each one in its own frame the first time it is opened, pauses it when another view is selected and restores it unchanged on return. Links between the standalone pages switch views inside this page.

## Side view of the four-wheel rover

The QNX replay gains a ground-fixed side view under the plan. It decodes the same embedded recordings and projects world X and Z of the recorded collision shapes. **Watch tire strike** replays 2.84–3.60 s of the late run at quarter speed. **Watch clean pass** replays 3.14–4.34 s of the early run at half speed. Both return the playback rate afterwards.

| Late run, Gazebo time | Deck pitch | Rear wheels above floor | Front wheels above floor |
| --- | ---: | ---: | ---: |
| 2.92 s, before contact | 0.00° | 0.0 mm | 0.0 mm |
| 3.16 s, peak after the 2.964 s tire contact | +5.59° nose down | 66.2 mm | 0.0 mm |
| 3.60 s | −0.01° | 0.2 mm | 0.3 mm |

At 4.34 s the early run reads within 0.001° of level and within 0.01 mm of the floor on both axles. The thin dashed line between deck and cargo marks one rigid link. It is not a recorded shape. [Late run poses](../chicane/qnx-late-2ms/poses.json.gz) · [Early run poses](../chicane/qnx-early-2ms/poses.json.gz)

## QNX results on the page

The exporter reads the native proof, the preflight, the guest terminal capture, the three-policy mission comparison, both chicane receipts, the producer-loss run, the whole-guest pause, the native scout audit with its four receipts, the audit and plan of the [guided-hands study](../scout-arm/README.md) with its eight receipts, the audit and plan of the [balanced-scout study](../scout-balanced/README.md) with its fourteen receipts, the audit and registration of the [scout service series](../scout-interference/README.md) with two of its raw guest records, the [boot audit](../scout-boot/README.md) with its raw record, the five sources built for the guest and the status header. It refuses to build when a receipt fails its own status, when a digest does not match the native proof or when a listed QNX call is absent from the code. Call counts ignore comments. Each reference names the first call site, for example `runtime/governord.cpp:147` for `MsgSend`.

## The scout on QNX commands

`operator_ui/export_scout_native.py` builds [Scout-QNX.html](../../submission/Scout-QNX.html) from the factory viewer's sources and the recordings of the [balanced-scout study](../scout-balanced/README.md): its eight native falls and its three native transfers at the 1 ms step. It refuses a trial whose receipt is incomplete, whose session differs from the audit or whose replies do not all equal the host law. A **Fall** selector carries the fall direction and the response, and the specimen selector chooses the transfer. A line under the watch controls states who issued the commands.

The viewer code is the factory viewer's with three changes, which the exporter applies and names:

- The recording the page opens on.
- The end result of a transfer is printed under the hand readings. The shared viewer prints an end result for a fall only.
- A camera rule. With the hands at a fixture the camera pivots between the pads, beside the fixture's support. The shared camera guard then found every sight line blocked and put the camera a few millimetres from its pivot, inside the scout: around 3.3 s at the pickup and between 32.7 and 35.5 s at the receiving support. This page then keeps the requested bearing and looks past that one fixture. Every other solid still shortens the view.

`operator_ui/export_scout_courses.py` builds [Scout-Floor.html](../../submission/Scout-Floor.html) from the same sources and the four hand-less drives exactly as the sealed factory page carries them: the factory survey, the cable and ramp, and two trolley crossings. It checks each against the recording index and refuses a recording that shows hands.

The recordings of the [guided-hands fall study](../scout-arm/README.md) and of the [first native trials](../scout-native/README.md) are no longer on the page. They stay in their folders.

The check reads the recording on screen back from the page. In the 1 ms backward lever run all 27 link poses equal the native trial's frame at 0.01, 16.96, 17.48, 18.80, 20.92 and 29.00 s, and the session is the one in the trial's receipt. The recorded world on the page contains the column, the cross-arm, a rail tail, a pad rod and both balance weights. The other seven falls are selected in turn and compared at their last frame. Each of the three transfers is selected and compared with its trial's frames at 3.40, 19.40, 32.00, 33.88, 34.88 and 38.50 s. Its receiver or floor contact marker must carry the time in the audit, its end result must be on screen, and at 3.40, 33.88 and 34.88 s the camera must be more than 0.2 m from its pivot. **Floor courses** plays each of the four drives and checks its session against the recording index. The QNX results tab has a card for the balanced-scout study, whose nine transfer rows, twelve fall rows and 14 expectations the check compares with the audit and the plan. It keeps the cards of the guided-hands study and of the first trials.

## Reproduce the check

These commands ran on Windows x64 with Python 3.14.5, Node 24.14.0 and Chrome 157.0.8103.80. The browser check opens the local file with networking blocked. On 1280 × 900 and 390 × 844 viewports it presses the real controls to switch vehicles and views in both directions. It confirms that the cargo rover opens first, that leaving a view pauses it and returning restores its state, that the side view equals the archived wheel and base poses, that the scout's fall course keeps the watch controls and the inset inside the 3D view, and that the results text matches the receipts. It also walks browser history, opens direct links, drives with the keyboard and checks the phone touch pedals.

```powershell
.venv/Scripts/python.exe operator_ui/export_scout_native.py
.venv/Scripts/python.exe operator_ui/export_scout_courses.py
.venv/Scripts/python.exe operator_ui/export_rover_hub.py
node operator_ui/check_rover_hub.mjs .venv/Scripts/python.exe "C:/Program Files/Google/Chrome/Application/chrome.exe" submission/LoadWise-Rover.html results/rover-site
.venv/Scripts/python.exe operator_ui/export_scout_native.py --check
.venv/Scripts/python.exe operator_ui/export_scout_courses.py --check
.venv/Scripts/python.exe operator_ui/export_rover_hub.py --check
```

The last three commands also run in host CI. Each rebuilds its page in memory and compares it with the committed file. The third also requires this folder's receipt to describe the same bytes.

The card **The scout governor as a QNX service** quotes the target's own output from those raw records and lists the seven conditions of the series from the audit. The check compares every row with the audit and every quoted line with the raw record.

Desktop: [Drive](desktop-drive.jpg) · [QNX replay](desktop-replay.jpg) · [Scout fall on QNX commands](desktop-scoutqnx.jpg) · [Scout transfer on QNX commands](desktop-scoutqnx-transfer.jpg) · [Scout floor courses](desktop-scout.jpg) · [QNX results](desktop-results.jpg) · [Source references](desktop-results-code.jpg) · [Balanced scout](desktop-results-balanced.jpg) · [Guided hands](desktop-results-arm.jpg) · [Scout trial table](desktop-results-scout.jpg) · [Scout service](desktop-results-service.jpg) · [Service series](desktop-results-service-table.jpg)
Phone: [Drive](mobile-drive.jpg) · [QNX replay](mobile-replay.jpg) · [Scout fall on QNX commands](mobile-scoutqnx.jpg) · [Scout transfer on QNX commands](mobile-scoutqnx-transfer.jpg) · [Scout floor courses](mobile-scout.jpg) · [QNX results](mobile-results.jpg) · [Source references](mobile-results-code.jpg) · [Balanced scout](mobile-results-balanced.jpg) · [Guided hands](mobile-results-arm.jpg) · [Scout trial table](mobile-results-scout.jpg) · [Scout service](mobile-results-service.jpg) · [Service series](mobile-results-service-table.jpg)
[Browser receipt and checksums](browser.json)

## Limits

The review-desk build was exercised offline in Chrome 157 and Edge 158 on the Windows workstation. Each browser captured 42 views across desktop and phone-size layouts. Both also checked the complete wheel/case framing and room for the Scout player at widths of 320, 768 and 1024 pixels. Clicking each Scout portrait recovered the recorded link poses at observations 151 and 437. [Chrome receipt](browser.json) · [Edge receipt](edge-browser.json) · [Desktop Scout](desktop-scout-studio.jpg) · [Phone Scout](mobile-scout-studio.jpg)

The browser evidence comes from the Windows workstation. A phone-sized browser viewport covers layout and touch input there. Verification on a physical phone, Safari and Firefox remains open. The browser receipt records the exact HTML size. The page embeds the warehouse photographs and native samples. Open the HTML directly from disk inside a clone or the submission kit, so that `submission/` and `results/` stay side by side.

## Films linked from their evidence folders

Until November 27 the page carried its seven recorded films as base64 text. That made `LoadWise-Rover.html` 99,618,078 bytes, 5.2 MB under GitHub's 100 MiB file limit. The page now plays each film from the folder that holds its receipt, and is 29,296,614 bytes:

| Film | Played from | Bound by |
| --- | --- | --- |
| Onboard platform, high and low | `results/lift-height-review/platform.mp4`, `platform-low.mp4` | [media.json](../lift-height-review/media.json) |
| Forklift missions, low and high | `results/lift-height-review/low.mp4`, `high.mp4` | [media.json](../lift-height-review/media.json) |
| Forklift station | `results/lift-height-review/fork-cycle.mp4` | [media.json](../lift-height-review/media.json) |
| Low-rack aisle run | `results/replay-cameras/industrial/Aisle-Run.mp4` | [gallery.json](../replay-cameras/industrial/gallery.json) |
| Recorded QNX turn | `results/replay-cameras/motion/QNX-Turn.mp4` | [receipt.json](../replay-cameras/motion/receipt.json) |

The exporter still reads every film and refuses to build when a digest differs from its receipt. Posters stay embedded, so each camera shows a frame before its film loads. `export_rover_hub.py` also refuses to write a page larger than 40 MiB. The browser check waits until each film is decoded at 1920 × 1080, resolves the file URL the browser played and compares that file's SHA-256 with the receipt. Chrome 158.0.8127.38 and Edge 158.0.4370.45 ran the check on November 27 on the Windows workstation. Each captured 50 views on the 1280 × 900 and 390 × 844 viewports. Only the Chrome screenshots are stored here, and [edge-browser.json](edge-browser.json) records the Edge screenshot digests. The floor-monitor receipt was regenerated in Chrome for the same page bytes. The loopback server in `operator_ui/server.py` still serves this page with `media-src data:`, so it plays the films only when the page is opened from disk.

**Warehouse and Vehicle Studio.** The landing page embeds the 140-frame aisle movie and four photographs with an original-size viewing control. The ivory instrument panel groups the requested and measured speeds below the larger, orange QNX approval. The reason and command ID identify the intervention even without color. On a phone these readings follow the photograph and camera controls. **Open vehicle studio** opens a sibling HTML file. Keep the two HTML files together when copying the console. [Vehicle Studio](../../submission/Simulation-Library.html) · [Turn photograph and camera](../rack-cassette/README.md) · [Industrial camera sources](../replay-cameras/industrial/README.md) · [Studio browser check](../studio/browser.json)
