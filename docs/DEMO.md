# Demonstrate a factory transfer

## Open with the whole factory

Use [loadwiserover.com](https://loadwiserover.com/) for **Operator Floor**. The English 4K film is `YouTube/LoadWise-Rover-4K.mp4` (2:58.04) in the team handoff. Open **OPEN-FIRST.html** to review it. [Check the matching captions and file identity](TEAM_ONBOARDING.md#verify-the-operator-floor-cut).

At 00:29, try [Compare stops](https://loadwiserover.com/?compare=stops) in the current map. Ask which second pallet will move. Let both views run and change the right brake time. The browser uses independent copies of the two forklift jobs. The film was recorded before this comparison control was added. The earlier [Factory Relay edit](TEAM_ONBOARDING.md#verify-factory-relay) has its own captions and checks.

The private **Control Room** cut uses the same 2:58.04 timebase. The opening follows the five vehicles. The studio handoff pairs a local Isaac render with its browser source for inspection. The owner can review the cut and its English captions in the studio handoff. The [earlier Factory Relay cut](TEAM_ONBOARDING.md#verify-factory-relay) remains available with the archived evidence. The route planner is a separate hands-on exercise after the film.

| Film | What to try |
| --- | --- |
| 0:00 | Choose **Try all 5 robots**. Match each numbered route to its destination. Select **Send 5 orders → Expand map**. |
| 0:26 | Open Forklift 01. Wait for the turn towards Shipping F, press **Stop** and return to the map. Follow Forklift 02 towards Packing. Resume 01. |
| 0:38 | Confirm the four unloads as the trucks arrive. Check that the Scout visits Outbound empty. |
| 1:15 | [Start at the top bay](https://loadwiserover.com/?relay=F-N2-L3-B5). The 3.14 m guides stay fixed. The forks move. |
| 1:18 | [Compare the brakes](https://loadwiserover.com/?relay=F-N2-L3-B5&view=compare). At 5.78 s the rear left gap reaches 2.306 mm on the raised truck. Both host trials stop upright. |
| 1:23 | [Read the separate native run](https://loadwiserover.com/?relay=F-N2-L3-B5&view=qnx). Choose **Side view** and open **Center of mass**. At #75 the rear wheels still carry 319 N together. Tap **First grant** at #686. The center is now 523 mm lower. |
| 1:29 | Watch the rack pallet come to rest on the carrier's larger pallet. Release PT1 after the forks and truck clear the pad. |
| 2:16 | Open [Traffic stop](https://loadwiserover.com/submission/Traffic-Stop.html). Here a QNX process exits. Follow the last grant through expiry to host braking in the separate recorded experiment. |
| 2:46 | Scan the QR or enter **loadwiserover.com** to run a new browser shift. |

### Follow the load from the map

Look for **4 picking up · 1 waiting** as the shift starts. Open **Forklift 02** and follow the [approach to Packing D](../results/web-sweep/operator-floor/packing-14s.jpg). The signs and cabinets along the transfer court help locate the vehicle after a turn. Switch to the map to find the same truck.

On arrival, [Review unload](../results/web-sweep/operator-floor/review-unload.jpg) takes you to a waiting order. Check its destination before placing the load. **Timeline** lets you match each order to its recorded QNX decision. When the last vehicle arrives, the ETA rows empty and **Latest orders** keeps the route decisions available for inspection. The browser moves the vehicles. The separate **Traffic stop** study shows controller loss.

### Give the operator a maintenance decision

Open **Aisle planner** in the map header. On a narrow screen the link reads **Planner**. It opens in a separate tab. The map still owns its jobs. The planner has no connection to a vehicle.

Ask which of two receiving aisles to close for maintenance. Select [Try a 13-trip shift](https://loadwiserover.com/submission/Aisle-Planner.html#receiving), then **Compare closures**. The example has three jobs. Three trips already lack clearance. Closing either route through Junction adds 72 m for the six Packing trips. Closing Receiving to Junction also holds four other trips. If both closures are acceptable maintenance options, the Junction to Packing closure keeps more trips routable in this model.

Choose **Test closure** on the first row. Six trips take the West route, 32 m each instead of 20 m. The extra 72 m compares those same six trips. Subtracting 168 m from 192 m would mix trips that can run with trips that cannot. Click **West → Packing** in the job list to see why a 2.01 m load with 0.12 m clearance on each side still needs 0.05 m more space.

**Restore example** returns to the surveyed factory. **QNX match #2** compares a single route with a registered target response. Change the loaded width by 1 mm and inspect the new local result. Custom layouts always compute locally. The optional planner was added after the competition film.

### Find the trip worth investigating

Open the [practice log](https://loadwiserover.com/submission/Aisle-Planner.html#review). Nine trips finished, three were held and one is missing from the log. **Trips to check** counts one of the holds. Click **Inspect job 1 on map**. There was room via West. The practice log says Traffic. A supervisor would check the queue before widening that aisle. Use **Back to log → Next gap** to find the other question. Did the last trip on job 3 finish? Leave the count blank until someone can verify it.

### After the QR scan

On the hosted map, send the five orders. Open **Results** from **ETA & QNX** during the run to see which loads are still waiting for unload. Return to the same camera or map and confirm the handoffs. Open **Results** again. The two 33 kg pallets and two 30 kg cases add up to 126 kg only once all four placements finish. The Scout completes a separate visit. Select a row and expand **Host request & QNX reply** to inspect the archived exchange. **Save shift log** keeps the individual orders and browser event times.

## Handoff from a high bay

Start on a clear floor. Choose **Rack to carrier** on the map or [start at the top right of N2](https://loadwiserover.com/?relay=F-N2-L3-B5). This is a separate job from the five opening orders. The edited film shortens the transfer.

1. Choose **N2**, row **L3**, bay **5**. The 12 kg gear blanks are 2.706 m up. Select **Start relay**. F-RT backs straight out and lowers the load before turning. Look for the mast trace and the empty shelf.
2. Watch the small pallet settle onto PT1's larger one. F-RT releases the weight, withdraws both forks and clears the lane. PT1 waits for the operator. The two pallets bring the carrier's load to 36 kg.
3. Press **Send PT1 to West**. Switch between **Whole map** and **Follow box**. F-RT stays in Shipping F. PT1 travels about 51 m, sets the stack on the receiving pad and backs out.
4. **Save delivery record** before **Confirm receipt**. West can now accept another stack. Pick a different bay to see PT1 come back empty. The session resets on reload.

[Handoff on the map](../results/web-sweep/rack-carrier/desktop/handoff.jpg) · [Ready to release on a narrow screen](../results/web-sweep/rack-carrier/phone/release.jpg) · [4K render at the same handoff](../results/web-sweep/rack-carrier/optics/handoff/F.jpg) · [Check the active times](../results/web-sweep/rack-carrier/desktop/receipt.json)

The local **Open-Delivery.html** viewer follows [the full journey](../results/web-sweep/reach-balance/delivery/) in 1080p or 4K. Inspect **On PT1**, **Forks clear** and **Release PT1** in order. **Check balance** shows how the truck unloads. **Check fit** shows the 5 mm end allowance. The illustrated offset and angle change only the fit calculation.

### Can a tall truck tip?

Try [Pallet shift](https://loadwiserover.com/?relay=F-N2-L3-B5&view=compare&metric=pallet). At 5.56 s the lower truck has the larger displacement on the forks. Switch to **Rear-left gap** at the same instant, then select **Peak gap**. At 5.78 s the raised truck has the larger clearance. **Carton shift** measures the box on its pallet. **Body roll** displays the magnitude of the truck's side tilt. Each peak refers only to the displayed 1.50–7.00 s window. [Check the numbers](../results/web-sweep/reach-balance/channels/)

[Open both recorded stops on the map](https://loadwiserover.com/?relay=F-N2-L3-B5&view=compare) or use **Rack to carrier → Balance → Compare two recorded stops**. Select **Rear tires**, then press **▶ 0.1×**. The teal curve traces the collision profile. The vertical marker spans the gap down to the floor. The equal-scale close-ups follow the measured wheel positions. In the raised run the gap reaches 2.306 mm at 5.78 s. The lowered run reads 0.000 mm at that same instant. Its own 0.031 mm peak occurred earlier at 5.54 s. Both stopped upright.

The [wheel diagrams](https://loadwiserover.com/?relay=F-N2-L3-B5&view=compare&detail=tires) show the vertical forces at the exact cursor time in newtons. At 5.78 s both rear-left readings are absent even though the tires are at different heights. A dash means no reading. [Inspect the original measurements](../results/web-sweep/reach-balance/axles/)

**Jump to brake request** moves both to 5.50 s. Each arrow-key step on the slider advances or rewinds 20 ms. On a phone the slow-play button stays above the vehicle. **Whole trucks** restores both vehicles. **QNX** opens the separate native trial at its first request. The direct comparison itself uses two host-controlled runs. [Measurements and controls](../results/web-sweep/reach-balance/paired/)

For the 59.33 s English walkthrough use **Watch film** in the offline paired viewer or open `LoadWise-Could-It-Tip.mp4`. Its [frames, caption sources and decoded QR](../results/web-sweep/reach-balance/film/) cover the fixed rails, rear ballast, a momentary wheel gap and the recorded QNX hold. The film leads back to the [interactive brake test](https://loadwiserover.com/?relay=F-N2-L3-B5&view=brake). Use the direct link when only the web is available.

For a quick visual reference, inspect the actual [balance controls](../results/web-sweep/reach-balance/desktop/balance.jpg), [rear wheel clearance](../results/web-sweep/reach-balance/desktop/raised.jpg) and [permission to turn](../results/web-sweep/reach-balance/desktop/hold.jpg). The [touch layout](../results/web-sweep/reach-balance/phone/raised.jpg) was captured in WebKit at phone width.

Select **Balance** before starting a delivery or during pickup. The job freezes at its current position. **As paused** shows what the forks hold at that instant. Once the box is on PT1 the forks can still be inside the pallet without carrying its weight. **Return to relay** respects a manual pause.

1. [Try the upper bay](https://loadwiserover.com/?relay=F-N2-L3-B5&view=balance). Compare **Pickup** and **Travel** with zero braking. The loaded center of gravity moves down by 521 mm. Its distance behind the front axle stays the same.
2. At **Pickup**, switch off **Rear ballast**. The estimated center passes the front axle. Restore the ballast and select **Try 200 N**. With the same hypothetical forward stop the estimated support point is 3.1 mm behind the axle high and 109.4 mm behind it low. The slow reverse at the rack uses much less force.
3. [Watch the stop](https://loadwiserover.com/?relay=F-N2-L3-B5&view=brake). Try **Watch the stop · ¼ speed**. The chart, close-up and wheel table use the same sample. Toggle **Raised** and **Lowered** without moving the time slider. **Peak gap** jumps to each run's own maximum. A brief loss of contact did not topple the truck.
4. [Open QNX](https://loadwiserover.com/?relay=F-N2-L3-B5&view=qnx). At 1.50 s the controller withheld travel with the carriage raised. Select **First grant**. At 13.72 s it allowed 0.65 m/s. Measured speed was still near zero when permission arrived.

All three turns were separate tests on an open pad with the same 12 kg carton. Choosing a different carton changes the estimate only. The browser handoff and the recorded tests have independent clocks. [Sources and limits](TEAM_ONBOARDING.md#verify-reach-truck-balance)

### Read every wheel at the same instant

Open **Open-Tire-Camera.html** in the private review folder or [inspect the tire and forces](../results/web-sweep/reach-balance/tire/). Under **All four wheels**, switch from **Right rear peak** (5.62 s) to **Left rear peak** (5.78 s). Dot area represents vertical force. A dashed ring identifies a missing reading. The main view uses two separate host-controlled turns. At the raised peak, the measured gap and the lowest rendered point differ by about 0.028 mm.

### Compare two stops together

The optional desktop file `Open-Lift-Review.html` opens on a [side-by-side view](../results/web-sweep/reach-balance/stop/compare.jpg) of two independent trials. Both have an 84 kg truck, including its 48 kg ballast, a 12 kg carton and a 4 kg pallet. The two 3.14 m mast rails stay in place. The carriage, small pallet and carton change height.

1. Choose **Wheel view → Play stop**. The thin circle identifies the selected tire. The section underneath uses the collision sphere and the measured wheel center, with the same scale on both axes. The visible tread, lighting and shadows are decoration.
2. Click **Peak gap** with rear left selected. At 5.78 s, the [high run](../results/web-sweep/reach-balance/stop/wheel.jpg) still had 0.34 m/s measured speed after a stop request at 5.50 s. The rear-left tire cleared the pad by 2.306 mm. Front right was the only wheel with a retained force at that instant. A blank reading is not zero. Check the other tires by selecting their rows, or open **All tires** on a narrow screen.
3. Try **Host · 0.5 ms**. The peak was 2.103 mm. Both raised runs exceeded the 2 mm reference at only two consecutive 20 ms samples. Neither met the 100 ms criterion for sustained lift. Both stopped upright.
4. Choose **QNX · 1 ms → See the QNX hold**. Review [the first grant](../results/web-sweep/reach-balance/stop/admit.jpg). QNX withheld motion for 12.22 s in the raised-start trial. Both turned with low forks. On [the shared slider](../results/web-sweep/reach-balance/stop/qnx.jpg) the same brake offset corresponds to different trial times. The labels show both.

The paired tests used a level pad. Do not infer a permitted height on a slope or a hardware load rating. [Reproduce this replay](TEAM_ONBOARDING.md#compare-the-six-measured-stops)

### What did the tires actually carry?

[Compare the three tiers](../results/web-sweep/reach-balance/rear-reaction.svg) before moving to the open-pad turn. During straight pull-out the observed minimum rear force was about 247 N at the bottom tier and 179–180 N at the top. Each of these 30 recorded picks used the **same** 12 kg carton and 4 kg pallet. The map's variable inventory belongs to the browser estimate.

For questions about an individual wheel, open the [optional offline inspection](TEAM_ONBOARDING.md#open-the-offline-wheel-loads). In **Choose bay**, try N2, tier 3, bay 5. Select **Pull-out minimum → Wheels**. The minimum occurred at 29.15 s. The chart marks it in orange. The truck and **Original command** show the preceding control sample at 29.14 s. Step forward once to see 29.16 s. **Play pick** on a freshly opened bay starts with the tines inside the pallet.

[High lift](../results/web-sweep/reach-balance/forces/desktop/pickup.jpg) · [Wheel camera and original reply](../results/web-sweep/reach-balance/forces/desktop/minimum.jpg) · [All 30 bays](../results/web-sweep/reach-balance/forces/phone/bays.jpg)

The reach truck hands the pallet to a fixed stand in these recordings. Use the [map relay](#handoff-from-a-high-bay) for the separate interactive PT1 handoff.

## Five-minute presenter script

Present from the factory control room, `submission/Fleet-Orders.html`, opened from disk in Chrome or Edge. Use only the controls below. They are the same controls the [judge's guide](JUDGES.md#five-minute-path) names, and `node operator_ui/check_judge_path.mjs` presses them on a desktop and a phone. Say "recorded" for every QNX decision on screen. The page replays the decisions; it does not contact a guest.

| Time | Do | Say |
| --- | --- | --- |
| 0:00–0:30 | Point at the strip: **LoadWise · factory control on QNX 8.0**, then the three labels. Open **What runs where** and close it. | LoadWise is a factory controller for QNX 8.0. Each route here is a recorded reply from a native QNX route-admission process: 186 requests, 114 admitted, 72 held. Motion runs in the browser. The physics comes from recorded Gazebo or host-model trials. |
| 0:30–1:30 | With **Pallet · 33 kg** and **Shipping F** selected, press **Send delivery**. Read the vehicle in the message. Set the clock to **12×**. | The fleet picks a free forklift that has an admitted route to Shipping F. The browser schedules the trip on the recorded route. |
| 1:30–2:30 | Press **Pickup records**, choose **Rack N2 / Shelf 3 / Bay 5**, press **Replay pallet pickup**, then **Return to map**. | A rack pick has its own recorded trial: the QNX guest commanded the truck every 20 ms of simulation time and Gazebo measured the load. All 30 rack addresses passed, with 129,000 guest replies. The shift kept running. |
| 2:30–3:30 | Open **Factory orders** to show the workcells, close it, then **Evidence → Compare two forklift pickups**. | When one pallet is displaced, QNX holds that truck and lets the other carry. That is a recorded fault case, not an animation. |
| 3:30–5:00 | Press **See the QNX proof**. Open an area, then **Evidence and scope** on **Factory route admission**. Return with **Factory control room**. | Every claim on this page names its QNX action, its observed result and the records with their digests. |

Close with the limits: one VirtualBox guest, simulation only, no hardware and no timing guarantee.

## Further demonstrations

Open the map and send the prepared 33 kg pallet to Shipping F with **Send delivery**. Follow the assigned vehicle. For a custom job, choose **Parts case · 30 kg** and a receiving shelf. To inspect the warehouse machinery, press **Pickup records** and choose a carton by rack, shelf and bay. **Replay pallet pickup** opens the workcell on its own recorded clock. Return to the map to continue the shift. [Factory control room](../submission/Fleet-Orders.html) · [Recorded stock workcell](../submission/Pallet-Rack.html)

The earlier Rack Dispatch film shows actual operator input followed by separately identified physical experiments. The extended edition provides a longer look at the freight route, rail bend, conveyors and two-wheel recovery. Both carry English narration, selectable captions and chapter markers. [Rack Dispatch](../submission/LoadWise-Rack-Dispatch.mp4) · [Extended tour](../submission/LoadWise-Factory-Tour.mp4) · [24.8-second trailer](../submission/LoadWise-First-Look.mp4)

For the third-tier lift, read the height, signed speed and wheel contact against the same clock. The highlighted interval is the loaded retreat from the shelf. The vertical line marks the displayed photograph's exposure. Rebuild the plot with the workstation's Isaac Python using `-m operator_ui.plot_pallet_stability`. [High-bay stability trace](../results/endurance-review/pallet-rack/slots/F-N2-L3-B5/stability.png)

To recapture the screen on Windows, run `node operator_ui/capture_dispatch_film.mjs PYTHON CHROME FFMPEG` from the repository root with the three local executable paths. Run it again with `build/dispatch-film-screen stock`, then `build/dispatch-film-screen workcell` appended. Each take records real Chromium input. After rendering the per-address shutters and the upper-tier film, build the two edits using the Isaac Python installation for Pillow and NumPy. The recipe below leaves the original load-comparison film in its own file.

```powershell
$kit = Join-Path $env:USERPROFILE "isaac62/python.bat"
$ffmpeg = (Get-Command ffmpeg).Source
.venv/Scripts/python.exe -m scripts.capture_dispatch_edit --prepare --ffmpeg $ffmpeg
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File operator_ui/narrate.ps1 -Capture build/dispatch-edit
foreach ($edition in "jury","tour") {
    & $kit -m scripts.capture_dispatch_edit --edition $edition --ffmpeg $ffmpeg
    .venv/Scripts/python.exe -m scripts.capture_dispatch_edit --check --edition $edition --ffmpeg $ffmpeg
}
```

The 2:50 LWFC film follows three registered QNX runs (shift-a, then the traffic-kill and forged runs of shift-f) and has its own producers. It shows recorded guest output only and does not contact a guest. [LoadWise Factory Control](../submission/LoadWise-Factory-Control.mp4) · [Film record](../results/lwfc/film/README.md)

To check it, run `python -m scripts.capture_lwfc_edit --check --ffmpeg $ffmpeg`, then `python -m scripts.check_lwfc_film --check --negative` for what that check does not cover: the film-source page, the film record's digest lists and the marker of the documents whose film claims are bound by their text. Every producer refuses existing outputs, so a remake needs new output names and a new take folder. Never use `operator_ui/capture_dispatch_film.mjs` or `scripts/capture_dispatch_edit.py` for this film: they rewrite the Rack-Dispatch takes and films. Never run `operator_ui/export_factory_control.py` without `--check`: it rewrites `submission/Factory-Control.html`. The recipe used for it:

```powershell
node operator_ui/capture_lwfc_film.mjs <python> <chrome> $ffmpeg results/lwfc/film/takes.json results/lwfc/film/screen
.venv/Scripts/python.exe -m scripts.capture_lwfc_edit --prepare --work build/lwfc-edit
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File operator_ui/narrate.ps1 -Capture build/lwfc-edit
& $kit -m scripts.capture_lwfc_edit --work build/lwfc-edit --ffmpeg $ffmpeg
.venv/Scripts/python.exe -m scripts.capture_lwfc_edit --check --ffmpeg $ffmpeg
```

Open the ground delivery and press **See why it brakes**. At 16.72 s QNX requests zero while the vehicle still travels at 0.90 m/s. The same button advances to the stopped vehicle at 17.92 s, renewed motion permission at 19.72 s and the delivered pallet. **2D plan** locates that moment on the factory floor. **Inspect the QNX decision** reveals the original guest reply. For an interactive order, return to the factory control room and press **Send delivery**. [Ground delivery](../submission/Ground-Freight.html) · [Factory control room](../submission/Fleet-Orders.html)

Start in **Transfer Court**. Show the 36 × 36 m plan, select the carrier at Outbound and request Shipping. Compare the direct route with the same job when the door is closed. Then inspect the separate Shipping F replay at the physical gate. Use the archived event time for each workcell. [Square site](../submission/Factory-Square.html) · [Guest requests and route decisions](../results/endurance-v2/square-dispatch/report.json)

The expanded map opens at Shipping F. Select the gate for a close view, stop at 10.56 s and inspect the `CROSS` reply. The door is locked up and the loaded carrier is almost exactly on the boundary between E and F. Switch to the jammed recording to see how far the nose stops from the shutter. In the obstruction recording, scrub to 12.22 s and play through the upward reversal. [Recorded map](../submission/Shipping-F.html) · [Measurements and logs](../results/endurance-v2/shipping-door/README.md)

To demonstrate automatic battery service, select **Mobile battery exchange** in the project README or select the Endurance carrier on the three-machine review page. Compare the station permit and road-governor speed limit while the replacement pack travels with the robot. The outgoing pack remains at the E dock. Open the wrong-ID recording to see the carrier wait through the end of the trial. [Self-contained mobile replay](../submission/Mobile-Battery.html) · [Source recordings](../results/endurance-v2/mobile-battery/)

The **28.68 s factory walkthrough** follows the packing forklift, arm, vehicle lift, battery fixture and route selector across six independent recordings. It contains 717 frames at 25 fps. Camera footage comes from the offline operator interface and includes the recorded simulation clock. [Watch the 1080p walkthrough](../results/endurance-review/mixed-floor/tour/dispatch.mp4) · [Frame and run register](../results/endurance-review/mixed-floor/tour/receipt.json)

For a short operator walkthrough, open the local dispatch floor. Choose a machine and destination, compare the main aisle with the south aisle where available and export the assignment. Then open **Outbound workcells → Battery exchange**. Play the matched cassette and switch to **Wrong pack ID**. At 10.86 simulated seconds inspect the QNX action, mechanical travel and two separate run IDs. **Vehicle lift** shows a comparable native refusal for an unreachable shelf and **Transfer arm** shows a jammed jaw. [Offline map](../submission/Mixed-Floor-3D.html) · [Native exchange fixtures](../results/endurance-v2/battery-exchange/native-fixtures.json)

Open `submission/index.html` locally. The scene, the simulated clock, the trial ID and the native command belong to the same recorded job. The desk can run on a second machine without a licensed simulator or a connected guest. [Recorded desk](../submission/index.html#floor) · [Competition film](../submission/Factory-Transfer.mp4) · [English captions](../submission/Factory-Transfer.srt)

The English cut runs **2:40** at 25 fps, with 4,000 frames and 32 caption cues. To present only the station handling, start at **1:50** for the storage shelf and **2:05** for the production outfeed. [All film chapters and sources](../results/endurance-film/README.md)

| Demonstration beat | Operator action and physical evidence |
|---|---|
| Deliver to the line or to storage | In **Where does the case go?**, choose Receiving A or B. Watch the separate station controller permit the pusher, wait for receiver contact and, at B, enable outfeed traction. The empty carrier withdraws from the deposited case. The recordings begin at a level, stationary initialization from their linked arrivals. [Post-dock station evidence](../results/endurance-v2/shelf/README.md) |
| Dispatch a parts case | In **Dispatch**, select Receiving A, then B. Change the locked deck height, case position and time budget. Read the completion, timeout and rollover outcomes before choosing a policy. [Two-station campaign](../results/endurance-v2/README.md) |
| Compare the turn | Choose Receiving B, raised/right and payload-aware. Inspect the 2.54 s turn sample, then compare nominal and payload-aware on the common 0.96–2.92 s film interval. The fixed camera makes the wheels leaving the floor visible. [Films and exact command joins](../results/endurance-review/README.md) |
| Show a shared aisle | Open **Traffic**. Play the rolling encounter, compare hold-and-release, then inspect the blocked bay. At 5.44 s the rolling carriers are 0.452 m apart measured between their footprint envelopes. [Passing-bay shot](../results/endurance-review/passing-bay/passing-bay.mp4) · [Both trials](../results/endurance-v2/traffic/comparison.json) |
| Inspect the Scout's limits | Open **Impact & recovery**. Compare the contained case with the contact-removed trial, then open **Steps** to inspect the physical 10 and 20 mm risers. The 10 mm native replay exposes the QNX wheel commands. [Measured recovery and terrain](../submission/Recovery.html) |
| Measure a vertical hop | Open **Vertical hop & landing**. Watch the empty prototype push with both linear feet, scrub to the measured apex, and inspect wheel contact after touchdown. The same-mass disabled run provides the control. [Ground contact and clearance](../submission/Recovery.html#hop) |
| Inspect the industrial pickup | Select **Deck hinges** in the pickup viewer. At the same recorded instant, switch to 3D and inspect both above-deck pivots. The load table includes every tested ballast. [4K photograph and joint playback](../submission/Industrial-Scout.html) |
| Identify the control owner | Show **Inside the governor**, then **What if QNX stops?** In the process-loss trial the guest exited and the simulation kept moving. The host lease expired and wheel braking brought the rover to rest. [Native records](ENDURANCE_NATIVE.md) |

For fresh captures, use the two recording-specific commands and FFmpeg checks in the optical guides. Each camera can be traced to its physical samples, controller decisions, render settings and media hashes. The illustrated failure and matched policy clips use a stationary common camera. [Single-car capture](../results/endurance-review/README.md) · [Two-car capture](../results/endurance-review/passing-bay/README.md) · [Film source receipt](../results/endurance-film/receipt.json)

<details>
<summary>Archived demo scripts and assets · earlier carrier, moving lift deck, forklift and Scout</summary>


For the moving deck, select **4-wheel Cargo Rover → Warehouse → Lift & compare**. **Onboard platform** puts the high and low recordings on one simulation clock. At 6.00 s the raised deck is ready to travel. Inspect the two turn entries at 8.36 s low and 8.54 s high. Continue through 12.54–17.72 s in the high run to see the real tray lower to its starting height. The close camera resolves the moving linkage. In **Forklift station**, the separate forklift lowers a free pallet onto the floor. This last scene uses the host reference actuator. These recordings can be shown independently of the existing 166-second film. [Open Lift & compare](../submission/LoadWise-Rover.html#cargo/platform) · [Deck photograph](../results/lift-height-review/platform.jpg) · [Linkage close-up](../results/lift-height-review/platform-linkage.jpg) · [Film sources](../results/lift-height-review/README.md)

Open the downloaded `submission/LoadWise-Rover.html` in Chrome or Edge. **Warehouse → Turn** frames the raised-offset chassis and its 30 kg cargo at 3.80 simulation seconds. Read the large **QNX approved** speed of 0.990 m/s beside the 3.150 m/s request and 0.993 m/s measured in Gazebo. Expand **Command & payload details** for state 189 and command 235. Switch to **Overhead** to show the same moment on the route. **Guest terminal** identifies the binary and guest. **Controller loss** opens a separate experiment. [Opening view](../submission/LoadWise-Rover.html#cargo/warehouse) · [Turn camera and native sample](../results/rack-cassette/README.md) · [Target transcript](../submission/LoadWise-Rover.html#qnx-results/guest-terminal) · [Fault evidence](../submission/LoadWise-Rover.html#qnx-results/controller-loss)

**Earlier four-wheel study, 2 min 46 s.** The four-wheel cut follows measured cargo motion, the native target, three independent pairs per rack, genuine producer loss, and GuardianLab's reduction and replay. The gallery pairs each chapter with its run or source footage. [Film](../submission/Core-Trials.mp4) · [English captions](../submission/Core-Trials.srt) · [Narration and capture provenance](../results/core-film/README.md)

In **Controller loss**, inspect run `curve-d847885d775d4eed`. The vehicle was already slowing when the target supervisor requested termination at 2.747 m/s. The host took over 74.8 host milliseconds later and the vehicle reached 0.00249 m/s at 3.12 simulation seconds. Read the two plots on their own time axes. The thread CPU traces include a separate receiver hold before the first route traffic. [Raw thread samples and Gazebo speed](../results/qnx-route-observer/README.md)

For the RTX planner, open **QNX results → Inspect GPU steering and QNX approval**. The inspector opens on QNX command #87. Read which CUDA observation generated the turn, what speed and curvature QNX approved, and how much torque went to each wheel. Scrub forward to see the early stop on this archived run. The matching source packet is distinct from the later actuator tick.

For a twelve-second close-up, open **QNX results**, choose **Watch the loaded turn and inspect its QNX command**, then play the offline video. At 2.64 simulated seconds, read the requests, approvals and measured speeds under the two stills. The QNX/Gazebo trajectories were rendered afterward in Isaac Sim. [Video](../results/replay-cameras/motion/QNX-Turn.mp4) · [Frame-by-frame receipt](../results/replay-cameras/motion/receipt.json)

For the flat-route experiment, open **4-wheel Cargo Rover → Compare loads**. Select **Low, centered**, inspect the turn, then select **Raised, offset** and switch the paired run. At a 6.00 s delivery budget the low adaptive rack finishes within budget in all three recorded blocks. The offset rack misses it with both policies. Use **Export decision** for the selected samples, source IDs, nominal outcome and budget. These are recorded native QNX decisions and Gazebo observations. [Offline console](../submission/LoadWise-Rover.html#cargo/loads) · [Native rerun and process-loss trial](../results/native-recheck-20261124/route01/report.md)

**Start on one page.** In **Drive**, press **Start delivery**. Switch to **QNX replay** and press **Watch tire strike** to see the late rover’s rear wheels lift after it contacts Barrier A. Under **QNX results**, inspect the target transcript, native checks, source references and four loaded-fall trials. Then open **2-wheel Scout → QNX replay**. **Specimen lift** takes you to the 4 g grip at 6.00 s. **Front fall** takes you to the loaded fall at 17.44 s in another run. Use **Watch balance** and **Watch fall** to follow the motion. Under **Pick, carry & place**, compare the 4 g transfer with the 8 g specimen that drops beyond the support. The QNX governor issued wheel torque and lever references in lockstep with the host, which ran the hand and hinge servos and Gazebo physics. **Floor courses** holds four host-controlled drives without hands. [Offline Scout](../submission/LoadWise-Rover.html#scout/qnx) · [Photographs and recorded poses](../results/product-studio/README.md) · [Page contents and browser check](../results/rover-site/README.md)

**Show the service on the target.** In a shell on the QNX guest, start the status server and a paced replay, then read the governor like a file: `cat /dev/loadwise/scout`. Run `slog2info -b loadwise_scout` to see the fall, the lever deployment and the recovery arrive in the system log with target time stamps. Kill `scout_statusd` while the replay runs and read the replies: none changes. [Commands and the registered series](../results/scout-interference/README.md)

For the earlier hands under host control, open [Scout Factory](../submission/Scout-Factory.html) and select **Loaded scout · fall & recovery**. Press **Watch balance** to see the axle move against the floor ruler in the side-view inset. Press **Watch fall** to begin just before the 17 s disturbance. Orbit the same robot to see its gripping wrists and separate folding levers. Compare **Wheel + lever control** with **Wheels only**. Repeat at 2 ms to see a successful robot recovery followed to the end with the specimen on the floor. This screen replays Gazebo poses and contact evidence. [Reproduce the physical runs](../results/scout-combined/README.md)

Start in **Pick, carry & place** with a 2 g specimen and the **Hands** camera. At 0.9 s read the pickup scale. Watch both wrists lift, carry the orange specimen through the machine gap and release at support B. Repeat with 8 g to inspect its final position and measured wheel torques. The 1 ms records show different final support outcomes. [Measured trials](../results/scout-live/payload-weights/audit.json)

For a live wheel-only factory drive, choose **Drive the two-wheel factory course** in the local console. Select **Trolley · evade** and dispatch. Stay in **Chase** until the scout clears the machine opening, then switch to **Onboard** as the trolley crosses. Pause and use **Orbit** to see the lateral separation. Repeat with **Trolley · hold course** to show the physical contact at about 8.38 s. To demonstrate the mission on a computer without Gazebo, open the recorded factory HTML or play the captured crossing. [Launch instructions](../results/scout-live/README.md) · [Interactive recording](../submission/Scout-Factory.html) · [Crossing film](../results/scout-live/factory-view/Factory-Crossing.mp4)

For a live two-wheel pickup, open **Live two-wheel pickup** in the local console. Show the orange specimen getting clear of its first table, pause and orbit the two fingertips, then resume until the second table supports the specimen. Repeat with **Keep hands open**. Both trials start from the same fixture. [Pickup screen recording](../results/scout-live/browser/Scout-Live.mp4)

**Interactive factory demonstration.** Open the [compact scout replay](../submission/Scout-Transfer.html) and follow its inspection and return through a 320 mm opening. Show how far the body tilts, then compare front or back fall recovery against wheel-only control. Open **Pick & place** to see the 2 g specimen lift, transfer and release on fixed supports. Read the measured wheel rates while the commanded travel speed still reads zero. Use the [native factory desk](../submission/Simulation-Desk.html) to show the QNX decision and the actual wheel contact in the late run. For hands-on practice, open the [driving yard](../submission/Drive-3D.html), start a delivery and compare decisions as the first picker approaches.

Start the [playable Transfer Yard](../submission/Drive-3D.html) in Chrome or Edge. Orbit around the loaded truck, start the automated delivery and switch to Cockpit as the first transfer vehicle crosses. Watch the second vehicle change direction. Press **Take control** for the same yard, use WASD to drive, and hold Space to brake. Switch to [Chicane Challenge](../submission/Chicane-Challenge.html) to compare the measured wheel contact under native QNX steering. The browser's cross-traffic observation and vehicle model run locally.

Open [Uphill and downhill](../submission/Grade-Drive.html) and compare the axle signs at the same road station. The film uses both original pose histories. For the downhill detail, start [Downhill Drive](../submission/Downhill-Drive.html) and match the vehicles near the center of the slope. Check front and rear stroke, then jump to the dock. Switch to the original approach to inspect the retained overshoot. The [mid-grade STEP assembly](../cad/leveling/mid-grade.step) uses an actual host-run pose.

**Earlier field report (2 min 45 s).** At 2:18 the small scout lifts a sample onto the second bench. Its visible telemetry and acceptance result use the original 2 ms run. Play [LoadWise-Field-Report.mp4](../submission/LoadWise-Field-Report.mp4). Open [Crossing Timing](../submission/Crossing-Timing.html) to see the later cart reverse the outcome, or scrub the [suspension bench](../submission/Suspension-Lab.html) to inspect the front axle extending beneath the load. Both recordings identify their controller and clock. The [review sheet](../submission/REVIEW.md) is for a teammate on a second computer.

**Earlier blind-corner cut.** Play the [84-second blind-corner field test](../submission/Blind-Corner-Field-Test.mp4), or open [Blind Corner Challenge](../submission/Blind-Corner.html) offline. Choose a policy before revealing both native trips. At 11.036 s both tines of the unrestricted rover contact the cart. At 11.36 s the limited rover is stationary by the experiment threshold. Move forward to 14.04 s to see the rearmed vehicle move again. Switch to **Route** and follow it to the dock. The clear-aisle pair measures the 3.80 s throughput cost. [Replay and sensitivity evidence](../results/blind-corner/README.md)

Open [Aisle Crossing](../submission/Aisle-Crossing.html) for an 89 kg loaded-forklift mission. Select **Yield → Stopped** and compare the pallet and cart gap with **Late reveal → Physical contact**. The contact event has its own solver timestamp between two of the 50 Hz pose samples. The shorter [crossing film](../submission/Aisle-Crossing.mp4) can be played offline alongside the 173-second submission candidate.

For the operator decision, open [Rack Decision](../submission/Rack-Decision.html). Select raised/centered and change the budget from 6.00 to 5.99 s. Open block 2 to inspect the drive that missed the tighter budget. Then switch to raised/offset, block 3 and compare finish times. For the loading demonstration open [Pallet pickup](../submission/Forklift-Replay.html), select high lift, pause as the tines clear the deck and jump to the turn. [Pickup measurements](FORKLIFT.md)

Open [Takeover-Replay.html](../submission/Takeover-Replay.html) locally, select a prediction, then reveal the drives. Scrub from a common simulation clock. Click **2.06 s** to switch the right vehicle to the intervening measured trial. The left and right starting conditions match through the first controller switch. Each vehicle holds its own last physics sample when its trial ends.

The earlier 2:53 English film opens with the same question, then shows the live QNX terminal, the standard networked delivery and a comparison across three racks. The gap between the early docking and late rollover is 40 ms of *switch timing*. The intermediate result changes when we halve the physics step. [Film](../submission/LoadWise-Rover.mp4) · [Inputs and sensitivity](../submission/ENTRY.md#try-the-decision-yourself) · [Media receipt](../submission/LoadWise-Rover.json)


## Shot list for the three-minute film

The table below is an earlier rehearsal plan for a two-vehicle cut. The archived four-wheel film runs 166 seconds. Its 17 shot records identify the actual source footage and captions. The QNX shell appears at 0:30, the blocked IPC experiment at 1:22, and the independent host brake at 1:30. [Four-wheel film and capture record](../results/core-film/README.md) · [Reviewer guide](../submission/REVIEW.md)

| Time | On screen | Say | Source |
|---|---|---|---|
| 0:00–0:15 | The same 30 kg box low and raised. The ungoverned rover rolls over, the governed one docks | A robot is tuned for the load it was tested with. Raise the load and the same turn tips it | [QNX results](../submission/LoadWise-Rover.html#qnx-results), table **QNX in the loop with Gazebo** |
| 0:15–0:40 | Single page: **Drive**, then **QNX replay** and **Watch tire strike** with the side view | LoadWise bounds speed, steering and braking for the declared load. These two runs were steered by 1,760 replies from QNX | [Single page](../submission/LoadWise-Rover.html) |
| 0:40–1:15 | A shell on the `loadwise-scout` guest right after boot: `ls -l /dev/loadwise/scout`, `cat`, start the governor, `cat` again, `pidin`, `slog2info` | It is a QNX service. The status device exists four seconds after boot. The governor gives up root and locks its abilities | [Boot record](../results/scout-boot/README.md) |
| 1:15–1:45 | **2-wheel Scout** tab: **Watch fall** backward, then **Pick, carry & place** with 4 g at the receiving support, then 8 g | The hands ride on a lift column. Pushed over, the scout stands up with the specimen still in its hands. It carries 4 g to the support and sets it down. It drops 8 g beyond the support, and the page says so. QNX issued every wheel torque and lever reference, each equal to the host law | [Whole transfer](../results/scout-balanced/README.md) · [Guided hands](../results/scout-arm/README.md) |
| 1:45–2:15 | Terminal: kill `scout_statusd` during a replay, then the stalled governor and its `LWSFAIL1` line. Then the rover's governor killed in motion | Losing the observer changes nothing. A silent governor ends in zero torque after 101 ms. A killed rover governor ends in a host brake after 77 ms | [Service series](../results/scout-interference/README.md) · [QNX results](../submission/LoadWise-Rover.html#qnx-results) |
| 2:15–2:40 | **QNX results**: tiles, the series table, the failed expectation | Every number comes from a record in the repository. The plan was registered before the runs, and the expectation that failed is shown | [Single page](../submission/LoadWise-Rover.html#qnx-results) |
| 2:40–2:55 | The limits paragraph of the service card | This is a virtual machine. It cannot show a real-time bound, and it could not boot the policy-generation image. Hardware is next | [Limits](../results/scout-interference/README.md#what-the-virtual-machine-adds) |
| 2:55–3:00 | Repository address, MIT license, QNX 8.0 | | |

The terminal shots are live recordings of real commands. Do not retype output and do not speed up a replay without saying so on screen.

## Run the demonstration

1. Clone the repository, run the host bootstrap, build the native host services, then install the optional pinned simulation environment using the Windows instructions. Review free disk space before the simulation install. Run the operator console and open its printed loopback address. [Launch commands](../EVIDENCE.md#start-on-windows-x64) · [Setup](SETUP.md)
2. Select **Missions → Gazebo / network governor → Low / centered → Turn and stop**. Choose the QNX 8.0.0 record from `qnx_curved` in the evidence library. Inspect the 30 kg cargo and 48 kg total mass. Switch to **Route** and scrub the recorded wheel-driven body positions. [Low/centered native run](../results/qnx_curved/low_centered_adaptive_mission/mission.json)
3. Open the corresponding `qnx_curved` record for **Raised / centered**. Select **Nominal ablation** to inspect its physical rollover. Compare its companion adaptive and conservative dockings. In the repeated-block comparison, inspect **Raised / offset** and the sign reversal. [First-block matrix](../results/qnx_curved/report.md) · [All nine paired differences](../results/qnx_curved_replicates/payload-tradeoff.png)
4. Select the QNX **Producer loss** record. Inspect sequence, speed, host expiry and finite braking at each sample. In **Supervisor**, select a planner termination or rearm event in the native one-dimensional fault sequence. The separate **Run three host policies** button launches local loopback producers for a Windows or Linux host comparison. [Native termination](../results/qnx_curved/raised_offset_adaptive_producer-loss/native.json) · [Wire protocol and physical response](NETWORK_MISSION.md)
5. Open **Fault lab**. With seed 7 and two additional samples, run the search and inspect the collision-reduction attempts. **Replay reduced case** executes each policy from the saved schedule. Then open **Gazebo rollover trials** to inspect the separate physical search: six grid trials, six speed reductions and an independent replay. The operator exports the scene or case, metrics and traces from the selected record. [Collision-replay acceptance](../results/console_acceptance/browser.json) · [Rollover-replay acceptance](../results/console_acceptance/rollover-browser.json)
6. Open **Supervisor → Inspect native target sessions → qnx_native/trial04**. Inspect Hello QNX and the after-receive timeout. Select its 1-D docking run, compare final clearance with the matching Windows source build, then open a QNX LW2 curved route to inspect speed, steering, policy outcome and packet sequence. The target owner can launch a fresh mission with **Run on QNX guest**. Other teammates can inspect the same saved native evidence from a normal checkout. [Native screen captures](../results/console_acceptance/native/browser.json) · [Browser-launched QNX mission](../results/console_acceptance/native/launch.json)
7. Select **Reset view** for the next operator. Each new execution writes a fresh directory. Previously saved failures remain selectable. Stop the console with Ctrl+C.

## Earlier trace-led rehearsal (2:41)

| Time in candidate | Real screen and point to explain |
|---|---|
| 0:00–0:20 | Ask whether the same rover can deliver the same 30 kg after the rack changes. Inspect the three geometries at equal scale, including the combined centers of mass. |
| 0:20–0:37 | Show the QNX guest, then follow the actual low/centered QNX-controlled turn in the Windows Gazebo plant. |
| 0:37–0:56 | At 2.72 s the raised/centered nominal ablation rolls over. Its adaptive and fixed companion missions dock at 5.98 s and 6.60 s. |
| 0:56–1:18 | Read all nine paired deltas. Median adaptive savings were 1.66 s on the low load and 0.62 s on the raised, centered load. Point out the offset block where adaptive was 0.08 s slower. |
| 1:18–1:36 | Inspect the 20–48 INFEASIBLE samples retained in each of the 18 completed missions, then the native 101 ms after-receive timeout. |
| 1:36–1:55 | Compare the source-matched QNX and Windows straight-line docks. The separate moving QNX producer-loss run shows host expiry and finite braking. |
| 1:55–2:23 | Inspect the GuardianLab search, delayed-command collision and attempted reductions on the host. |
| 2:23–2:41 | Execute the reduced scenario and export the native curved-route records with their shared guest proof. |

Every load comparison in this cut comes from the same deployed QNX route governor and passed suite. The geometry and all nine paired differences are crops of the checked-in scientific figure. Three full blocks produced 18 governed dockings. The sample-level infeasibility flags, geometric support estimates and observed physical outcomes remain separately recorded. [Source figure](../results/qnx_curved_replicates/payload-tradeoff.png) · [Repeated native runs](../results/qnx_curved_replicates/report.md) · [Target-owner procedure](QNX_RUNTIME.md)

## Release preparation

| Item | Current evidence or remaining action |
|---|---|
| Project description and category | Draft targets Robotics & Medical. Review the measured claims with the complete machine-readable runs. [Description](JUDGES.md) |
| Reproducible source and license | Public repository since December 2, on the owner's instruction, with the project MIT license and third-party dependency records. *Earlier text:* "Private repository, project MIT license and third-party dependency records. Owner reviews the release commit and grants public-visibility instruction." [Attribution](ASSETS.md) |
| Native QNX evidence | QNX 8.0.0 x86_64 guest, GCC 12.2.0 cross-build, guest binary verification, IPC timeout and physically correlated LW1/LW2 loops. [Guest proof](../results/qnx_native/trial04/proof.json) · [Native curved campaign](../results/qnx_curved/report.md) |
| Video | [Factory Relay master](../results/web-sweep/reach-balance/relay/verified.json) and [English captions](../results/web-sweep/reach-balance/relay/LoadWise-Factory-Relay.srt). Check the upload on a second device and scan the last 12 seconds after transcoding. Only the owner approves public release. |
| Schedule | The [official deadline](https://qnx.devpost.com/rules) is December 15, 2026 at 19:00 UTC (14:00 EST, 12:00 MST), or December 16 at 02:00 in Thailand. |

The organizer requests a public repository with a detectable open-source license, complete build/run instructions, the target and toolchain details, a description, evidence of QNX use and a public YouTube demonstration under three minutes. A team representative submits on behalf of the team. The project owner controls the public repository, upload and final submission. [Event submission requirements](https://qnx.devpost.com/) · [Official rules](https://qnx.devpost.com/rules)

## Mechanical close-ups

At 6.00 s the Scout holds the specimen over transfer station A. Keep the same frame and move around the working face to distinguish the guided jaws, steel bearing surface, cantilever and remote pedestal. At 4.02 s the four-wheel bench shows the two physical tables and the four visible corner guides. Each axle is one mechanical channel. For separate machine traffic, open the shuttle replay and jump to the brake or contact markers. The early and late cases each have their own measured trajectory and QNX replies. [Matched station photographs](../results/vehicle-atlas/station-before-after.jpg) · [Bench photographs](../results/vehicle-atlas/leveling-before-after.jpg) · [Shuttle replay](../submission/Shuttle-Crossing.html)

</details>
