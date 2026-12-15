# Follow a robot before sending the shift

On [the factory map](https://loadwiserover.com/), select **Try all 5 robots**, then **Forklift 02**. Match the two markers numbered **2**. The path runs from Storage A to Packing D. Choose **Show all** to see how it relates to the four other jobs.

[![Forklift 02 is highlighted in the proposed jobs, the map and the fleet roster. The send button still says Send all 5 orders.](route65.jpg)](https://loadwiserover.com/)

**Send all 5 orders** starts the entire draft. **Cancel draft** removes the routes. For a single delivery, use the main form. [See the map at 320 pixels](route11.jpg) or [the survey before 3D arrives](draft.jpg).

## What the numbers mean

| Order | Vehicle | Receiver | Task | Recorded reply | Planned path |
|---|---|---|---|---:|---:|
| 1 | Forklift 01 | Shipping F | 33 kg | #99 | 33.42 m |
| 2 | Forklift 02 | Packing D | 33 kg | #65 | 17.54 m |
| 3 | Endurance 01 | Conveyor B | 30 kg | #43 | 25.62 m |
| 4 | Endurance 02 | Storage A, lower shelf | 30 kg | #11 | 9.64 m |
| 5 | Service Scout | Outbound E | Visit | #147 | 29.72 m |

The [QNX 8.0 wire journal](../../endurance-v2/square-dispatch/wire.json.gz) contains the five `ADMIT` replies in `square-dispatch-4f26b7cb870805aa`. The distance comes from the recorded route. The browser schedules the four loads and one empty visit, and computes travel and waiting. No guest or physical vehicle received commands in this check.

## Loading and input checks

The [browser test](../../../operator_ui/check_floor_opening.mjs) served manifest `1d63946e6ab39142da963a3fe1e28293b326acfbaf5bf41acc53da0f882a608e` on loopback. We deliberately delayed `factory-environment.min.js` until after the operator had opened the draft and the temporary map had cleared. The five numbered paths had to appear before that file was released. A second visit switched to 2D before the first WebGL draw. [Reproduction commands](../../../docs/TEAM_ONBOARDING.md#check-a-whole-shift).

| Windows browser and CSS viewport | Survey and preset visible | All five paths present | Input |
|---|---:|---:|---|
| [Chrome 1440 × 900](chrome-1440.json) | 1,908 ms | 2,166 ms | Enter and Space |
| [Chrome 320 × 690](chrome-320.json) | 1,951 ms | 2,125 ms | Emulated touch, reduced motion |
| [WebKit 390 × 844](webkit-390.json) | 1,609 ms | 1,877 ms | Emulated touch |

Each row is one deliberately delayed visit, measured from navigation using the test runner's clock. Times include browser scheduling. These visits do not predict network, phone or native QNX timing. The checks cover all five distances, the origin and destination markers, the preview monitor, cancellation, reselecting a row, explicit group confirmation and restoring the 3D view. No network writes were observed.

## Follow the five jobs to completion

The [shift check](../../../operator_ui/check_shift_results.mjs) uses a controlled browser simulation clock in a separate visit. At 14.6 s the operator stops Forklift 01 from its camera and resumes it from the map at 18.8 s. At 32 s the operator unloads orders 2 and 4. At 49 s the display shows two placements totalling 63 kg. After the remaining handoffs, the summary reads **4 of 4 loads, 126 kg, 1 of 1 Scout visits, 61.7 s**. The visit carries no cargo.

[Chrome](results-chromium.json) and [WebKit](results-webkit.json) exported the same [shift log](shift.json) at 77.0 simulated seconds. Check the recorded reply sequence and browser events separately in each order. The stop, resume and unload actions run in the browser.

## Public checks

[GitHub Pages](../../endurance-review/factory-square/online/releases/pages-2026-12-15-route-focus/pages-verification.json) at _09f637215b41_ and [loadwiserover.com](domain.json) served matching content across the 410 entries of manifest _1d63946e6ab3_. In separate fresh Windows visits to the [custom domain](https://loadwiserover.com/), both browsers traced the routes, cancelled, explicitly sent the group and restored the 3D view after selecting the plan. The [stop comparison](https://loadwiserover.com/?compare=stops) checks used a separate two-order draft and 120 paired samples. On the desktop, holding Enter on either preset started zero orders. Tab and Space selected #65 and Escape cancelled the draft. A separate [2D keyboard visit](public-chrome/plan-keyboard.jpg) completed explicit dispatch with WebGL disabled. These visits issued no network writes.

| Browser | Selected route | Commands and distances | Two stops | Paired samples |
|---|---|---|---|---|
| Chrome 1440 × 900 | [Forklift 02](public-chrome/route65.jpg) | [Routes](public-chrome/routes.json) | [Cameras](public-chrome/compare.jpg) | [Checks](public-chrome/stops.json) |
| WebKit 390 × 844, emulated touch | [Forklift 02](public-webkit/route65.jpg) | [Routes](public-webkit/routes.json) | [Cameras](public-webkit/compare.jpg) | [Checks](public-webkit/stops.json) |

Use [the browser setup](../../../docs/TEAM_ONBOARDING.md#check-a-whole-shift) with the matching stage. Supplying the site URL uses the public delivery path without delaying scenery.

~~~sh
node operator_ui/check_floor_opening.mjs chromium build/loadwise-map/site build/public-a 1440x900 https://loadwiserover.com/
node operator_ui/check_floor_opening.mjs webkit build/loadwise-map/site build/public-b 390x844 https://loadwiserover.com/
node operator_ui/check_stop_comparison.mjs chromium https://loadwiserover.com/ build/public-c 1440x900
node operator_ui/check_stop_comparison.mjs webkit https://loadwiserover.com/ build/public-d 390x844
~~~

### Reopen a study without losing the order

A first automated visit read the blank tab before its HTML root existed. The [first-visit check](../../../operator_ui/check_first_visit.mjs) now waits for that root, the freight poster and the graph frame. For a manual check, send the default pallet to Shipping F. Open the freight replay from **Evidence**, then close the tab. Repeat three times on each site. [Chrome](public-chrome/reopen.json) and [WebKit with touch emulation](public-webkit/reopen.json) each kept order #99 across all six openings. The poster opened on frame 380 with the movie still unloaded. On the third opening on each host, Chrome played the video and paused on frame 398.

### First visit on a limited connection

In one [Chrome visit](public-chrome/network.json) with the cache disabled, a 390 × 844 CSS viewport, 2× pixel density, a 10 Mbit/s download limit and 110 ms configured latency, the five-job preset became visible after **12.285 s**. The draft appeared at **15.756 s**. The browser reported 12.10 MB across completed transfers, including 11.80 MB for the shared fleet document. The operator selected #65, saw both markers and cancelled with zero orders. To repeat, apply those limits before opening the domain, tap **Try all 5 robots** as soon as it appears, select **Forklift 02** and cancel. Allow time for this initial load when demonstrating over a slow connection.

In two separate [Chrome visits to Compare stops](public-chrome/clock.json), the camera and timeline clocks matched from the first through the last of 120 samples on each visit and each replay. All these timings include workstation scheduling. They describe the browser on this machine and do not measure QNX response time.

## Time to a usable front view

The [camera start test](../../../operator_ui/check_camera_start.mjs) opened a fresh Chrome process for each of [12 visits](camera-start.json) on a Windows desktop, with the same five orders and Forklift 02 selected from the operator controls. It alternated the two builds on loopback. Each table entry is the median of three visits. Times are in milliseconds. The browser clock ran normally.

| Operator action | Previous elapsed | Current elapsed | Previous longest gap | Current longest gap |
|---|---:|---:|---:|---:|
| Desktop · send the group to first ready tile for Forklift 02 | 6,365 | 4,746 | 2,365.1 | 564.9 |
| Desktop · open that tile to full front view | 684 | 696 | 427.5 | 502.1 |
| Emulated touch · tap Front camera to full front view | 1,745 | 1,109 | 1,549.5 | 458.6 |

Each interval ends at the animation callback that observes the requested vehicle's ready sample. The first row includes the wait for Forklift 02 to move. The gap is the longest interval between animation callbacks within that action, including the initial wait. The desktop switch to full view took 12 ms longer by this measure, and its median longest gap grew by 74.6 ms. The gap ranges overlapped. The test does not measure display latency, general frame rate, physical phones, or the QNX scheduling clock.

The two builds are identified by their full manifest and presentation hashes in the log. The previous release is [7d8234d28d53](../../endurance-review/factory-square/online/releases/pages-2026-12-15-stop-comparison/pages-verification.json). The staged revision also changes the opening plan and dispatch controls. The comparison measures their combined effect.

## Keyboard review and the 2D plan

Press **Enter** on **Try all 5 robots**. Focus moves to the first proposed route. Press **Tab** and **Space** to follow Forklift 02. **Esc** cancels the draft and returns to the preset. To run the group, use **Tab** to reach **Send all 5 orders**, then press **Enter**.

On [the first draft of this release](https://github.com/jeerun/loadwise-rover/tree/aae01cef230cc222858fc13ce06ba4213bfd3261), holding Enter could send all five orders because focus jumped to the confirmation button. The desktop [browser check](chrome-1440.json) now holds Enter on both presets, checks that zero orders started, follows #65 and cancels. In a separate Chrome process with WebGL disabled, the test used only the keyboard from the top of the page. It followed the same route on the [2D plan](plan-keyboard.jpg), cancelled and started a fresh five-order shift with an explicit confirmation. This checks the plan on this desktop with WebGL disabled. The separate camera checks run with WebGL available.

## Inspect Forklift 02 on a narrow screen

Open the front camera and tap **Forklift 02** in **In transit**. The ETA and the heading of the recorded QNX exchange move into view together. You can scroll through the original request and reply while the forklift travels. **Map** returns to the floor.

[![Forklift 02 moving toward Packing D, with a 23.2 s browser ETA and recorded ADMIT #65.](camera-320.png)](portrait.json)

In [four fresh Chrome visits](portrait.json) at 320 × 568, 320 × 640, 390 × 844 and 400 × 732 CSS pixels, the list started 56–72 pixels down. Choosing the forklift returned the instrument to the top. Its name, ETA, plot and recorded reply heading fit between the sticky header and the bottom edge. A second scroll of 28–36 pixels stayed in place across the next full second of simulated motion. These are emulated touch tests on Windows. The readout in the screenshot is a remaining-time estimate from this visit.

During development, the first check at 400 × 732 kept an 85-pixel offset, obscuring the instrument. Resetting the offset exposed another issue at 320 × 640. The Results button wrapped to a second line and the chart extended 9.75 pixels below the panel. The released layout keeps the controls on one line and uses the Results label without its icon on the narrowest phones.

## Check a proposal in landscape

On a short screen choose **Try all 5 robots**, then **Forklift 02**. Two orange markers numbered **2** show its stops next to the proposed orders. The confirmation still sends the group. Use **Cancel draft** and **One delivery** to choose a single load instead.

[![The five orders sit to the left of the map. Forklift 02 is selected and the orange markers identify Storage A and Packing D.](landscape-844.jpg)](rotation.json)

The [touch check](../../../operator_ui/check_mobile_entry.mjs) changed orientation in four fresh visits on Windows. The table reports CSS pixels. Both the Chrome and WebKit runs checked the touch targets at their actual coordinates. The list and the complete map both fit in the review viewport.

| Emulated touch | Map starts on entry | Map in review | Confirm target height |
|---|---:|---:|---:|
| [667 × 375](landscape-667.jpg) | 166 | 326 × 359 | 44 |
| [844 × 390](landscape-844.jpg) | 164 | 457 × 374 | 44 |

In [all four visits](rotation.json), both markers were unobstructed and the selected path matched #65. After cancellation the count stayed at zero and the single delivery retained its destination. Each visit ended with a separate, explicitly confirmed order to Shipping. The tests use emulated touch without a hardware phone.

## Read the last two route decisions

The [fleet camera check](../../../operator_ui/check_fleet_cameras.mjs) sent two forklifts through the operator controls, switched from the cab to the map, and watched the last arrival with **In transit** selected. It compares both displayed requests and replies to the archived [QNX journal](../../endurance-v2/square-dispatch/wire.json.gz).

One trial on the earlier draft `e950d79a2fe3` opened the results dialog instead of the order 2 exchange. A check of the first **Latest orders** update found a visible placeholder, a hidden recap and no visible order buttons. The recap had read the previous update's state. Its two buttons appeared one refresh late and moved the QNX controls.

On `1d63946e6ab3` that first update showed orders 1 and 2, with the placeholder hidden. The operator could immediately inspect both exchanges in the command history, newest first. The standalone archive retains its original empty state and its separate checks. [Reproduce the check](../../../docs/TEAM_ONBOARDING.md#check-a-five-vehicle-shift).
