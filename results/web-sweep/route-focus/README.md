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

The [browser test](../../../operator_ui/check_floor_opening.mjs) served manifest `a2975b860f16fc2fea4c5d0c9e4de7fc91ef700edf8b02ed5276dfa48b4bb99e` on loopback. We deliberately delayed `factory-environment.min.js` until after the operator had opened the draft and the temporary map had cleared. The five numbered paths had to appear before that file was released. A second visit switched to 2D before the first WebGL draw. [Reproduction commands](../../../docs/TEAM_ONBOARDING.md#check-a-whole-shift).

| Windows browser and CSS viewport | Survey and preset visible | All five paths present | Input |
|---|---:|---:|---|
| [Chrome 1440 × 900](chrome-1440.json) | 3,075 ms | 3,386 ms | Enter and Space |
| [Chrome 320 × 690](chrome-320.json) | 2,142 ms | 2,347 ms | Emulated touch, reduced motion |
| [WebKit 390 × 844](webkit-390.json) | 1,823 ms | 2,056 ms | Emulated touch |

Each row is one deliberately delayed visit, measured from navigation using the test runner's clock. Times include browser scheduling. These visits do not predict network, phone or native QNX timing. The checks cover all five distances, the origin and destination markers, the preview monitor, cancellation, reselecting a row, explicit group confirmation and restoring the 3D view. No network writes were observed.

## Follow the five jobs to completion

The [shift check](../../../operator_ui/check_shift_results.mjs) uses a controlled browser simulation clock in a separate visit. At 14.6 s the operator stops Forklift 01 from its camera and resumes it from the map at 18.8 s. At 32 s the operator unloads orders 2 and 4. At 49 s the display shows two placements totalling 63 kg. After the remaining handoffs, the summary reads **4 of 4 loads, 126 kg, 1 of 1 Scout visits, 61.7 s**. The visit carries no cargo.

[Chrome](results-chromium.json) and [WebKit](results-webkit.json) exported the same [shift log](shift.json) at 77.0 simulated seconds. Check the recorded reply sequence and browser events separately in each order. The stop, resume and unload actions run in the browser.

## Time to a usable front view

The [camera start test](../../../operator_ui/check_camera_start.mjs) opened a fresh Chrome process for each of [12 visits](camera-start.json) on a Windows desktop, with the same five orders and Forklift 02 selected from the operator controls. It alternated the two builds on loopback. Each table entry is the median of three visits. Times are in milliseconds. The browser clock ran normally.

| Operator action | Previous elapsed | Current elapsed | Previous longest gap | Current longest gap |
|---|---:|---:|---:|---:|
| Desktop · send the group to first ready tile for Forklift 02 | 6,340 | 4,693 | 2,331.5 | 561.3 |
| Desktop · open that tile to full front view | 672 | 679 | 353.2 | 510.8 |
| Emulated touch · tap Front camera to full front view | 1,853 | 1,080 | 1,652.6 | 453.1 |

Each interval ends at the animation callback that observes the requested vehicle's ready sample. The first row includes the wait for Forklift 02 to move. The gap is the longest interval between animation callbacks within that action, including the initial wait. The desktop switch to full view took 7 ms longer by this measure, and its median longest gap grew by 157.6 ms. Individual desktop visits overlapped. The test does not measure display latency, general frame rate, physical phones, or the QNX scheduling clock.

The two builds are identified by their full manifest and presentation hashes in the log. The previous release is [7d8234d28d53](../../endurance-review/factory-square/online/releases/pages-2026-12-15-stop-comparison/pages-verification.json). The staged revision also changes the opening plan and dispatch controls. The comparison measures their combined effect.

## Keyboard review and the 2D plan

Press **Enter** on **Try all 5 robots**. Focus moves to the first proposed route. Press **Tab** and **Space** to follow Forklift 02. **Esc** cancels the draft and returns to the preset. To run the group, use **Tab** to reach **Send all 5 orders**, then press **Enter**.

On [the first draft of this release](https://github.com/jeerun/loadwise-rover/tree/aae01cef230cc222858fc13ce06ba4213bfd3261), holding Enter could send all five orders because focus jumped to the confirmation button. The desktop [browser check](chrome-1440.json) now holds Enter on both presets, checks that zero orders started, follows #65 and cancels. In a separate Chrome process with WebGL disabled, the test used only the keyboard from the top of the page. It followed the same route on the [2D plan](plan-keyboard.jpg), cancelled and started a fresh five-order shift with an explicit confirmation. This checks the plan on this desktop with WebGL disabled. The separate camera checks run with WebGL available.

## Inspect Forklift 02 on a narrow screen

Open the front camera and tap **Forklift 02** in **In transit**. The ETA and the heading of the recorded QNX exchange move into view together. You can scroll through the original request and reply while the forklift travels. **Map** returns to the floor.

[![Forklift 02 moving toward Packing D, with a 23.2 s browser ETA and recorded ADMIT #65.](camera-320.png)](portrait.json)

In [four fresh Chrome visits](portrait.json) at 320 × 568, 320 × 640, 390 × 844 and 400 × 732 CSS pixels, the list started 56–72 pixels down. Choosing the forklift returned the instrument to the top. Its name, ETA, plot and recorded reply heading fit between the sticky header and the bottom edge. A second scroll of 28–36 pixels stayed in place across the next full second of simulated motion. These are emulated touch tests on Windows. The readout in the screenshot is a remaining-time estimate from this visit.

During development, the first check at 400 × 732 kept an 85-pixel offset, obscuring the instrument. Resetting the offset exposed another issue at 320 × 640. The Results button wrapped to a second line and the chart extended 9.75 pixels below the panel. The released layout keeps the controls on one line and uses the Results label without its icon on the narrowest phones.

## Read the last two route decisions

The [fleet camera check](../../../operator_ui/check_fleet_cameras.mjs) sent two forklifts through the operator controls, switched from the cab to the map, and watched the last arrival with **In transit** selected. It compares both displayed requests and replies to the archived [QNX journal](../../endurance-v2/square-dispatch/wire.json.gz).

One trial on the earlier draft `e950d79a2fe3` opened the results dialog instead of the order 2 exchange. A check of the first **Latest orders** update found a visible placeholder, a hidden recap and no visible order buttons. The recap had read the previous update's state. Its two buttons appeared one refresh late and moved the QNX controls.

On `a2975b860f16` that first update showed orders 1 and 2, with the placeholder hidden. The operator could immediately inspect both exchanges in the command history, newest first. The standalone archive retains its original empty state and its separate checks. [Reproduce the check](../../../docs/TEAM_ONBOARDING.md#check-a-five-vehicle-shift).
