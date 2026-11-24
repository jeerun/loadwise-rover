# Single-page site

Open [LoadWise-Rover.html](../../submission/LoadWise-Rover.html) in Chrome or Edge. The file is self-contained and works offline. It opens on the **4-wheel Cargo Rover**. **Drive** is the playable 3D yard. **QNX replay** shows the two Gazebo chicane runs whose speed and steering replies came from the native QNX x86-64 executable. The **2-wheel Scout** tab opens on its own **QNX replay**: eight falls of the scout with guided hands, backward and forward, in which the QNX guest issued every wheel torque and lever reference, with **Watch balance**, **Watch fall** and the 2D side-view inset. **Factory courses** holds the recorded scout runs under host control, with the earlier hands and the same controls. **QNX results** lists what ran on QNX OS 8.0 and names the record behind each figure.

| View | Address | Source |
| --- | --- | --- |
| Cargo Rover · Drive | `#cargo/drive` | [Drive-3D.html](../../submission/Drive-3D.html), a browser practice model |
| Cargo Rover · QNX replay | `#cargo/qnx` | [Simulation-Desk.html](../../submission/Simulation-Desk.html), two native QNX / Gazebo trials |
| Scout · QNX replay | `#scout/qnx` or `#scout` | [Scout-QNX.html](../../submission/Scout-QNX.html), eight native QNX / Gazebo trials with guided hands |
| Scout · Factory courses | `#scout/factory` | [Scout-Factory.html](../../submission/Scout-Factory.html), host-controlled Gazebo trials |
| QNX results | `#qnx-results` | Forty-three repository records read by the exporter |

The four demonstrations are embedded byte for byte. The browser receipts and digests of Drive-3D, Simulation-Desk and Scout-Factory stay valid. Scout-QNX is new and this folder's check is its browser evidence. The page starts each one in its own frame the first time it is opened, pauses it when another view is selected and restores it unchanged on return. Links between the standalone pages switch views inside this page.

## Side view of the four-wheel rover

The QNX replay gains a ground-fixed side view under the plan. It decodes the same embedded recordings and projects world X and Z of the recorded collision shapes. **Watch tire strike** replays 2.84–3.60 s of the late run at quarter speed. **Watch clean pass** replays 3.14–4.34 s of the early run at half speed. Both return the playback rate afterwards.

| Late run, Gazebo time | Deck pitch | Rear wheels above floor | Front wheels above floor |
| --- | ---: | ---: | ---: |
| 2.92 s, before contact | 0.00° | 0.0 mm | 0.0 mm |
| 3.16 s, peak after the 2.964 s tire contact | +5.59° nose down | 66.2 mm | 0.0 mm |
| 3.60 s | −0.01° | 0.2 mm | 0.3 mm |

At 4.34 s the early run reads within 0.001° of level and within 0.01 mm of the floor on both axles. The thin dashed line between deck and cargo marks one rigid link. It is not a recorded shape. [Late run poses](../chicane/qnx-late-2ms/poses.json.gz) · [Early run poses](../chicane/qnx-early-2ms/poses.json.gz)

## QNX results on the page

The exporter reads the native proof, the preflight, the guest terminal capture, the three-policy mission comparison, both chicane receipts, the producer-loss run, the whole-guest pause, the native scout audit with its four receipts, the audit and plan of the [guided-hands study](../scout-arm/README.md) with its eight receipts, the audit and registration of the [scout service series](../scout-interference/README.md) with two of its raw guest records, the [boot audit](../scout-boot/README.md) with its raw record, the five sources built for the guest and the status header. It refuses to build when a receipt fails its own status, when a digest does not match the native proof or when a listed QNX call is absent from the code. Call counts ignore comments. Each reference names the first call site, for example `runtime/governord.cpp:147` for `MsgSend`.

## The scout on QNX commands

`operator_ui/export_scout_native.py` builds [Scout-QNX.html](../../submission/Scout-QNX.html) from the factory viewer's sources and the recordings of the eight native trials of the [guided-hands study](../scout-arm/README.md). It refuses a trial whose receipt is incomplete, whose session differs from the audit or whose 2,900 replies do not all equal the host law. The viewer code is unchanged apart from the name of the recording the page opens on. A **Fall** selector carries the fall direction and the response. The page holds one course, so its course selector is hidden, and a line under the watch controls states who issued the commands. The four recordings of the [first native trials](../scout-native/README.md), with the earlier hands, are no longer on the page. They stay in their folder.

The check reads the recording on screen back from the page. In the 1 ms backward lever run all 25 link poses equal the native trial's frame at 0.01, 16.96, 17.48, 18.80, 20.92 and 29.00 s, and the session is the one in the trial's receipt. The recorded world on the page contains the column, the cross-arm, a rail tail and a pad rod. The other seven recordings are selected in turn and compared at their last frame. **Factory courses** shows the archived host-controlled session with the earlier hands and says so. The QNX results tab has a card for the guided-hands study, whose twelve rows and nine expectations the check compares with the audit and the plan, and keeps the card of the first trials.

## Reproduce the check

These commands ran on Windows x64 with Python 3.14.5, Node 24.14.0 and Chrome 157.0.8103.80. The browser check opens the local file with networking blocked. On 1280 × 900 and 390 × 844 viewports it presses the real controls to switch vehicles and views in both directions. It confirms that the cargo rover opens first, that leaving a view pauses it and returning restores its state, that the side view equals the archived wheel and base poses, that both scout views keep the watch controls and the inset inside the 3D view, and that the results text matches the receipts. It also walks browser history, opens direct links, drives with the keyboard and checks the phone touch pedals.

```powershell
.venv/Scripts/python.exe operator_ui/export_scout_native.py
.venv/Scripts/python.exe operator_ui/export_rover_hub.py
node operator_ui/check_rover_hub.mjs .venv/Scripts/python.exe "C:/Program Files/Google/Chrome/Application/chrome.exe" submission/LoadWise-Rover.html results/rover-site
.venv/Scripts/python.exe operator_ui/export_scout_native.py --check
.venv/Scripts/python.exe operator_ui/export_rover_hub.py --check
```

The last two commands also run in host CI. Each rebuilds its page in memory and compares it with the committed file. The second also requires this folder's receipt to describe the same bytes.

The card **The scout governor as a QNX service** quotes the target's own output from those raw records and lists the seven conditions of the series from the audit. The check compares every row with the audit and every quoted line with the raw record.

Desktop: [Drive](desktop-drive.jpg) · [QNX replay](desktop-replay.jpg) · [Scout on QNX commands](desktop-scoutqnx.jpg) · [Scout factory courses](desktop-scout.jpg) · [QNX results](desktop-results.jpg) · [Source references](desktop-results-code.jpg) · [Guided hands](desktop-results-arm.jpg) · [Scout trial table](desktop-results-scout.jpg) · [Scout service](desktop-results-service.jpg) · [Service series](desktop-results-service-table.jpg)
Phone: [Drive](mobile-drive.jpg) · [QNX replay](mobile-replay.jpg) · [Scout on QNX commands](mobile-scoutqnx.jpg) · [Scout factory courses](mobile-scout.jpg) · [QNX results](mobile-results.jpg) · [Source references](mobile-results-code.jpg) · [Guided hands](mobile-results-arm.jpg) · [Scout trial table](mobile-results-scout.jpg) · [Scout service](mobile-results-service.jpg) · [Service series](mobile-results-service-table.jpg)
[Browser receipt and checksums](browser.json)

## Limits

One Chrome version on one Windows workstation ran this check. Safari, Firefox and a physical phone are untested. The page is about 14.9 MB because it carries the recordings. The local operator console does not serve this page.
