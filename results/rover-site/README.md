# Single-page site

Open [LoadWise-Rover.html](../../submission/LoadWise-Rover.html) in Chrome or Edge. The file is self-contained and works offline. It opens on the **4-wheel Cargo Rover**. **Drive** is the playable 3D yard. **QNX replay** shows the two Gazebo chicane runs whose speed and steering replies came from the native QNX x86-64 executable. The **2-wheel Scout** tab holds the recorded factory runs with **Watch balance**, **Watch fall** and the 2D side-view inset. **QNX results** lists what ran on QNX OS 8.0 and names the record behind each figure.

| View | Address | Source |
| --- | --- | --- |
| Cargo Rover · Drive | `#cargo/drive` | [Drive-3D.html](../../submission/Drive-3D.html), a browser practice model |
| Cargo Rover · QNX replay | `#cargo/qnx` | [Simulation-Desk.html](../../submission/Simulation-Desk.html), two native QNX / Gazebo trials |
| Scout | `#scout` | [Scout-Factory.html](../../submission/Scout-Factory.html), host-controlled Gazebo trials |
| QNX results | `#qnx-results` | Twenty-four repository records read by the exporter |

The three demonstrations are embedded byte for byte. Their own browser receipts and digests stay valid. The page starts each one in its own frame the first time it is opened, pauses it when another view is selected and restores it unchanged on return. Links between the standalone pages switch views inside this page.

## Side view of the four-wheel rover

The QNX replay gains a ground-fixed side view under the plan. It decodes the same embedded recordings and projects world X and Z of the recorded collision shapes. **Watch tire strike** replays 2.84–3.60 s of the late run at quarter speed. **Watch clean pass** replays 3.14–4.34 s of the early run at half speed. Both return the playback rate afterwards.

| Late run, Gazebo time | Deck pitch | Rear wheels above floor | Front wheels above floor |
| --- | ---: | ---: | ---: |
| 2.92 s, before contact | 0.00° | 0.0 mm | 0.0 mm |
| 3.16 s, peak after the 2.964 s tire contact | +5.59° nose down | 66.2 mm | 0.0 mm |
| 3.60 s | −0.01° | 0.2 mm | 0.3 mm |

At 4.34 s the early run reads within 0.001° of level and within 0.01 mm of the floor on both axles. The thin dashed line between deck and cargo marks one rigid link. It is not a recorded shape. [Late run poses](../chicane/qnx-late-2ms/poses.json.gz) · [Early run poses](../chicane/qnx-early-2ms/poses.json.gz)

## QNX results on the page

The exporter reads the native proof, the preflight, the guest terminal capture, the three-policy mission comparison, both chicane receipts, the producer-loss run, the whole-guest pause, the native scout audit with its four receipts and the three governor sources. It refuses to build when a receipt fails its own status, when a digest does not match the native proof or when a listed QNX call is absent from the code. Call counts ignore comments. Each reference names the first call site, for example `runtime/governord.cpp:147` for `MsgSend`.

The scout tab replays host-controlled recordings and says so. The QNX results tab adds the [four trials](../scout-native/README.md) in which the guest issued all 11,600 wheel and lever commands of the scout, with the row-by-row comparison against host control.

## Reproduce the check

These commands ran on Windows x64 with Python 3.14.5, Node 24.14.0 and Chrome 157.0.8103.80. The browser check opens the local file with networking blocked. On 1280 × 900 and 390 × 844 viewports it presses the real controls to switch vehicles and views in both directions. It confirms that the cargo rover opens first, that leaving a view pauses it and returning restores its state, that the side view equals the archived wheel and base poses, that the scout keeps both watch controls and its inset inside the 3D view, and that the results text matches the receipts. It also walks browser history, opens direct links, drives with the keyboard and checks the phone touch pedals.

```powershell
.venv/Scripts/python.exe operator_ui/export_rover_hub.py
node operator_ui/check_rover_hub.mjs .venv/Scripts/python.exe "C:/Program Files/Google/Chrome/Application/chrome.exe" submission/LoadWise-Rover.html results/rover-site
.venv/Scripts/python.exe operator_ui/export_rover_hub.py --check
```

The last command also runs in host CI. It rebuilds the page in memory, compares it with the committed file and requires this folder's receipt to describe the same bytes.

Desktop: [Drive](desktop-drive.jpg) · [QNX replay](desktop-replay.jpg) · [Scout](desktop-scout.jpg) · [QNX results](desktop-results.jpg) · [Source references](desktop-results-code.jpg) · [Scout on QNX](desktop-results-scout.jpg)
Phone: [Drive](mobile-drive.jpg) · [QNX replay](mobile-replay.jpg) · [Scout](mobile-scout.jpg) · [QNX results](mobile-results.jpg) · [Source references](mobile-results-code.jpg) · [Scout on QNX](mobile-results-scout.jpg)
[Browser receipt and checksums](browser.json)

## Limits

One Chrome version on one Windows workstation ran this check. Safari, Firefox and a physical phone are untested. The page is about 8 MB because it carries the recordings. The local operator console does not serve this page.
