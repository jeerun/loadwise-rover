# Join the LoadWise Rover team

## Read two truck orders from the same shift

Download [the two-stop log](../results/web-sweep/shift-motion/shift.json). In [Shift review](https://loadwiserover.com/submission/Shift-Review.html), choose **Open a saved shift log**. Compare the four operator requests on 01 with the single traffic yield on 02. Both routes have recorded QNX admissions. Neither delivery was complete at export.

Run `node operator_ui/check_saved_requests.mjs --check` from the repository root to verify the receipts offline with Node alone. The [two browser checks](../results/web-sweep/shift-motion/) explain how to collect fresh observations in a new folder. The five-order example finishes four deliveries and one Scout visit. Use that example to demonstrate completed work.

After exporting a changed submission page, run the [offline Chrome sweep](../results/web-sweep/README.md#every-page-desktop-and-phone) before pushing. Keep the generated receipt with the HTML. The pull-request check catches a mismatched digest before the full evidence build.

## Compare stops at Packing D

[Open the comparison](https://loadwiserover.com/?compare=stops) or choose **Compare stops** before sending any orders. Select **01** and **02** to change both cameras together. The slider sets when the right-hand driver requests braking. **Try 0.04 s apart** also changes the left-hand time. **Reset** brings back 6.64 s and 14.64 s. A fresh browser shift remains available behind the dialog.

The [stop sweep](../results/web-sweep/stop-comparison/) covers all 201 positions on the slider. The measured path is for 02 over the same 2.92 s window after 01 has stopped. A browser check reads the original QNX wire packets for both route decisions, checks per-camera clocks and confirms a draft survives a comparison. Work from the repository root. Use Python 3, Node.js, Playwright with its WebKit browser and a Chrome executable. Set `CHROME_PATH` if Chrome is outside the Playwright cache.

```sh
python -m operator_ui.export_factory_square --fleet --check
python -m operator_ui.export_fleet_orders --check
node operator_ui/check_forklift_operator_stop.mjs PYTHON
node operator_ui/check_stop_comparison.mjs --model PYTHON build/stop-sweep
python -m scripts.stage_judge_site --out build/stop-site
python -m scripts.stage_judge_site --out build/stop-site --check
node operator_ui/check_shift_tour.mjs PYTHON CHROME build/stop-site build/stop-tour
python -m http.server 8215 --bind 127.0.0.1 --directory build/stop-site
```

Use a second terminal while the loopback server is running. Replace `PYTHON` and `CHROME` above with the executable paths. Run the negative tests only against a loopback stage.

```sh
node operator_ui/check_stop_comparison.mjs chromium http://127.0.0.1:8215/ build/stop-desktop 1440x900 --negative
node operator_ui/check_stop_comparison.mjs chromium http://127.0.0.1:8215/ build/stop-small 320x690
node operator_ui/check_stop_comparison.mjs webkit http://127.0.0.1:8215/ build/stop-touch 390x844
```

Simulation owns `fleet_stop_model.js` and the shared scheduler. Mechanics supplies the existing travel pose and wheel geometry. Controls owns the square dispatch journal. UI owns `fleet_stop_entry.js`, `fleet_stop_scene.js`, `fleet_stop_ui.js`, `fleet_stop_ui.css` and `fleet_shift_tour.js`. Integration checks the attachments in `operator_ui/forklift_drive_edition.py`. Changes to this exercise do not require editing the filmed HTML or acquiring a new native trial.

To update signed inputs, run `python -m operator_ui.paired_optics_build FLAG --build ESBUILD` with esbuild 0.25.12. Use the applicable flags one at a time. `--stop-entry` builds the loader, `--stop-study` the model, renderer and controls, `--stop-style` the layout, and `--workspace` the six-step tour. Register with `python -m scripts.stage_judge_site --register-shared-pages --out build/stop-site`. Follow the [gallery and first visit procedure](#verify-reach-truck-balance) before checking the stage and releasing.

## Verify the Operator Floor cut

Open `LoadWise-Submission-7d8234d2/OPEN-FIRST.html` in the extracted team package. Run `python verify.py` from that folder with Python 3.10 or later. The two silent 21.08 s previews show the browser comparison in landscape and portrait. Open `Timing.html` to explore all 201 inputs offline or use `Stop-distances.csv`. The full film is the unchanged Operator Floor cut from `LoadWise-Entry-eb191661`. The matching [53 English cues](../results/web-sweep/stop-comparison/LoadWise-Rover-4K.srt) end at 02:57.466. The film uses 3840 × 2160, 25 fps, 4,451 frames and stereo English audio. The closing QR goes to [the map](https://loadwiserover.com/). Check playback with captions signed out after the team publishes the video.

| File in YouTube/ | SHA-256 |
| --- | --- |
| LoadWise-Rover-4K.mp4 | `8ec0989eb3b13638a037454434e81a146a74138de74bd1ccc8962ed408b176f7` |
| LoadWise-Rover-4K.srt | `e16b635dd8e826a7d269279d367a9b3c63448e0162b76bf009ca985d123d36b5` |

The film preserves [the operator floor release](../results/endurance-review/factory-square/online/releases/pages-2026-12-15-operator-floor/). The new comparison runs its own two schedules on the same routes. It has a separate browser receipt. Do not use its stills as evidence for the film, QNX failure trials or Gazebo wheel contact.

## Test a shift with your own aisles

Select **Aisle planner** at the top of the [public factory map](https://loadwiserover.com/) or open the [standalone worksheet](https://loadwiserover.com/submission/Aisle-Planner.html). The historical single-file fleet exports retain their recorded UI. The new link belongs to the public drive edition.

1. Try the [receiving shift](https://loadwiserover.com/submission/Aisle-Planner.html#receiving). **Compare closures** ranks each single additional closure by trips newly held and then extra metres on trips that can still run. Existing closures remain in force. **Test closure** updates this plan. **Reopen aisle** reverses that closure.
2. For a site pilot, use **Restore example → Use my aisles**. Enter the measured path length and narrowest clear width in metres for each two-way link. Give a junction the same name in every row. Split a parallel path at its own junction. Up to 48 locations and 96 links fit in one worksheet. Only model routes that permit travel in both directions.
3. Set pickup, destination, loaded width including any overhang, required gap per side and one-way trips. Replace the example settings with values for your own equipment. Use **Import jobs** to replace the list with up to 24 jobs. The trip count is a positive whole number up to 100,000. Make separate rows for returns and changes in loaded width.
4. Give the shift an optional name. **Save plan** writes the data and scenario to local JSON. **Open plan** validates the survey and route engine identifiers and recomputes the outcomes. **Export CSV** includes holds, the minimum side gap, route and single reopening results. **Print** includes separate counts for existing and additional holds. The closure ranking has its own CSV. Protection of downloaded files is the operator's responsibility.
5. **Save offline tool** downloads a standalone HTML application with the example data. The browser does not put the current company plan in that file. Reopen the saved JSON separately. The planner has no API key, storage service or vehicle connection. Its content policy blocks network fetches. Clicking **Factory map** is an explicit navigation to the public demo.

Use UTF-8 comma-separated or tab-separated rows, a decimal point and the following columns. Names are case sensitive. Use 1 to 36 characters, start with a letter or digit and omit commas and spreadsheet formulas.

```csv
from,to,length_m,width_m
Receiving,Junction,12,2.2
Junction,Packing,8,1.8
Receiving,West,14,2.4
West,Packing,18,2.2
```

```csv
from,to,trips,loaded_width_m,gap_m
Receiving,Packing,6,1.26,0.16
Receiving,Junction,4,1.86,0.12
West,Packing,3,2.01,0.12
```

The schematic shows connectivity. Selecting a segment in **Inspect aisles** locates that link even in a large diagram. Crossings only connect at named nodes. A route needs at least the loaded width plus twice the side gap on every link. The jobs are independent shortest paths. Trip counts weight distance and hold counts. A hold has no planned distance. The all-open baseline uses fresh input. Observation age is an entered scenario value, with the example policy holding above 250 ms.

This is a preliminary routing worksheet. It cannot certify a load or a maneuver. Validate turning envelopes, traffic, stopping, lift stability, floor conditions and operating procedures separately before any equipment use.

### Compare the plan with a shift log

Start with [Shift review](https://loadwiserover.com/submission/Aisle-Planner.html#review). This example uses invented counts. The first job has a route via West but one of six trips was held. Select **Inspect job 1 on map** and **Back to log**. **Needs attention** keeps incomplete or inconsistent rows in view. **Next gap** locates missing counts. Three holds and nine completions leave one of 13 trips unreported. The single trip to check is already included in the three holds.

1. For your own log, name the shift before saving the plan. Include the date and shift so identical jobs on consecutive days remain distinct. Open the plan, verify the closure and select **Shift review**. The new log starts empty.
2. Enter final counts per job. Count a trip once. A hold with a planned route or a completion without one needs investigation. A missing count is unknown. The reason comes from the reviewer. No sensor or fleet data is collected.
3. To use a spreadsheet, choose **Blank tally**. Fill only `completed`, `held` and optionally `reason` using the values under **How to count, import and resume**. Keep the other cells intact, including the job IDs. Use UTF-8 CSV, then **Import tally** on the same plan. The tool recalculates differences and missing counts. **Export CSV** and **Print** include all jobs even if the list is filtered.
4. **Save review** downloads both plan and counts. **Open review** restores this JSON. Save before closing the tab or changing shifts. If the plan changes, **Use new plan** starts a blank log. Keep all local exports private. Use **Save offline tool** to take the application to a separate computer and transfer your saved review separately.

The tally's `plan_sha256` identifies the exact planning CSV including its UTF-8 BOM. Its `snapshot_sha256` covers the full canonical plan, including unused aisles. These match `report_sha256` and `plan_sha256` respectively in the saved review JSON. The older 18-column tally lacks the snapshot. It requires confirmation after matching the planning CSV. Check unused aisles manually in that case. The hashes catch mismatched files. They cannot prove what happened on the floor.

### Test a shift with 295 trips

A dispatcher can try a larger case without sharing site data. Download [Warehouse-24.json](../results/endurance-review/factory-square/aisle-capacity/Warehouse-24.json) with GitHub's **Download raw file** button. In the [planner](https://loadwiserover.com/submission/Aisle-Planner.html), choose **Open plan**. The same synthetic inputs are available as [Aisles.csv](../results/endurance-review/factory-square/aisle-capacity/Aisles.csv) and [Jobs.csv](../results/endurance-review/factory-square/aisle-capacity/Jobs.csv). They use quoted UTF-8 names, metres and a decimal point.

1. Check the open shift. Of 295 trips, 244 have a route and 51 are already held.
2. Below the jobs, open **Which closure would disrupt this shift most?** Test the first closure, **Usinage 01 – Usinage 02**. Another 24 trips lose their route. The planned distance falls because the calculation excludes those trips.
3. Leave the first aisle closed. Test **Emballage 01 – Emballage 02**. The second closure holds another eight trips. Twenty trips have a longer route. Export the results or open the original JSON to start again.

The [browser check](../results/endurance-review/factory-square/aisle-capacity/audit.json) uses all 48 locations, 96 aisles and 24 jobs. It checks each candidate closure, one at a time, against the current plan. An independent Python implementation recomputes the shortest paths in integer millimetres and checks the reports, the route taken, the holds, the closure ranking and the totals on screen. Only the sample uses these specific widths. The calculation cannot establish handling capacity or time savings.

### Rebuild and verify the planner

`operator_ui/aisle_planner.py` extracts the C++ route and admission functions from `runtime/square_dispatch.cpp`. `operator_ui/static/aisles/planner.cpp.in` supplies bounded storage and checks the inputs. The browser executes the registered WebAssembly module with zero imports. Building the worksheet checks its digest and C++ source against `build.json`. The surveyed example reads `sim/factory_square.json`. The four QNX comparisons use the [saved presenter receipt](../results/endurance-v2/square-dispatch-live/receipt-a0b26f4.json) and appear only on matching inputs and outputs. The new planner cannot run QNX IPC, actuate a vehicle or change the survey.

From a complete checkout with project Python, Node and the Playwright package available to Node, run the following. Set `PYTHON` if Node should launch a specific project interpreter. The browser checker uses `CHROME_PATH` when set. Install the matching Playwright WebKit browser to run its second pass.

```text
python -B -m operator_ui.aisle_planner --out build/Aisle-Planner.html
node operator_ui/check_aisle_kernel.mjs
node operator_ui/check_aisle_planner.mjs build/Aisle-Planner.html chromium
node operator_ui/check_aisle_planner.mjs build/Aisle-Planner.html webkit
node operator_ui/check_aisle_review.mjs build/Aisle-Planner.html chromium build/review-chromium
node operator_ui/check_aisle_review.mjs build/Aisle-Planner.html webkit build/review-webkit
python -B -m operator_ui.check_aisle_capacity --check
python -B -m operator_ui.check_aisle_capacity --page build/Aisle-Planner.html --out build/shift-check
python -B -m operator_ui.check_square_live --check results/endurance-v2/square-dispatch-live/receipt-a0b26f4.json --negative
```

To change JavaScript, edit the readable sources in `operator_ui/static/aisles/`. Rebuild with `python -B -m operator_ui.paired_optics_build --aisle-plan --build path/to/esbuild` and repeat with `--aisle-desk` using esbuild 0.25.12. Commit the generated bundles and their build records together. An unchanged checkout needs no minifier.

The capacity check with `--check` verifies [the recorded synthetic review](../results/endurance-review/factory-square/aisle-capacity/shift-review) against the generated page. Compare each new browser's `audit.json` with its engine record and compare the CSVs and JSON from both engines byte for byte. For a changed release, keep historical results and record fresh outputs in a new folder. Update the verifier's folder and review any changes in the 295-trip baseline before publishing.

Use a new folder for `--out`. Omitting `--page` generates just the two sample CSVs without any browser dependencies.

A new output directory as the final browser argument saves screenshots and example exports. Chromium also prints the sample PDFs. Use a fresh directory for each run. To verify compiler reproducibility, supply `--zig path/to/zig` to the builder with Zig 0.14.1. Only a deliberate kernel revision uses `--zig path/to/zig --register`. Repeat the checks after any such change. The Node gate audits the 186 recorded square requests and four presenter replies and independently solves generated graphs. These are host checks and do not contact a guest.

Before releasing a worksheet change, build the public stage with `python -m scripts.stage_judge_site` and run `python -m scripts.stage_judge_site --check`. The second command verifies both saved browser manifests before a Pages upload. A change to a standalone page can invalidate both captures even when the photos are identical. If the stage changed, follow [the capture steps](#verify-reach-truck-balance), then repeat the check. The first command remains available to build a fresh candidate for capture.

## Check the rack-to-carrier relay

On Windows, run `git ls-files --eol operator_ui/static/relay-*.min.js` from a clean checkout. Both files should report `i/lf` and `w/lf`. Their recorded hashes include every byte. If an existing clone shows `w/crlf`, check for local edits and use a fresh checkout for release testing. Leave the recorded hashes intact.

Run from the repository root with the normal judge-site environment, Node 22+, Playwright and its browsers. Serve the stage at the origin root so the new map resources load on demand. Use the first terminal for the build and server.

```sh
node operator_ui/check_rack_carrier_relay.mjs python
python -m scripts.stage_judge_site --out build/relay/site
python -m scripts.stage_judge_site --out build/relay/site --check
python -m scripts.verify_pages_site --dist build/relay/site
python -m http.server 8215 --bind 127.0.0.1 --directory build/relay/site
```

Use a second terminal for the operator checks. Set `CHROME_PATH` to a local Chrome executable when needed. Each check writes screenshots, a browser receipt and the exported job log. The smaller run emulates a phone viewport.

```sh
node operator_ui/check_rack_carrier_desk.mjs chromium http://127.0.0.1:8215/ build/relay/computer 1440x900
node operator_ui/check_rack_carrier_desk.mjs webkit http://127.0.0.1:8215/ build/relay/touch 390x844
```

Check the map from a fresh browser session. The two commands below emulate touch at 320 × 640 and 390 × 844. They block writes and verify preview, cancellation, keyboard focus, explicit dispatch and vehicle tracking. Rotate to 667 × 375 or 844 × 390 to see the proposal beside the map. Both markers numbered **2** must be reachable. Cancelling returns to the single delivery with the chosen destination intact. Each JSON report includes hashes for five views. The [earlier captures](../results/web-sweep/reach-balance/entry/) come from a separate loopback stage. Keep new results in a separate directory.

```sh
node operator_ui/check_mobile_entry.mjs chromium http://127.0.0.1:8215/ build/relay/entry-chrome
node operator_ui/check_mobile_entry.mjs webkit http://127.0.0.1:8215/ build/relay/entry-webkit
```

The public edition uses `operator_ui/forklift_drive_edition.py` and `operator_ui/static/fleet_map_shortcuts.css`. Use the registered presentation and scheduler streams under `operator_ui/static/shared_pages/`. Re-register after editing their inputs. The stop controls still use the existing scheduler. Keep the filmed `submission/Fleet-Orders.html` unchanged.

- **Mechanics** owns the registered Shipping F rack, F-RT geometry and PT1 route. `operator_ui/rack_carrier_edition.py` reads the original tine dimensions, steering stops and turn samples. Leave the archived world and filmed HTML intact.
- **Controls** owns the separate [loaded-turn trials](../results/endurance-v2/shipping-loaded-turn/). The QNX panel reads the native-high request, reply and speed from each selected sequence. The direct job is browser kinematics.
- **Simulation** owns `operator_ui/static/rack_carrier_relay.js`, inventory reservations and road sampling. All 30 starting bays share the same custody checks. The empty stand area is cleared for this job. Box and small pallet are assumed secured and centered on the transport pallet. The modeled end margin is only 5 mm on each side. There is no contact, tie-down or tipping test of this stack.
- **UI** owns the matching `rack_carrier_*` views, moving links and labels. The map, chart and close camera consume the same samples. Keep the two views synchronized when paused or when returning to the fleet.
- **Integration** owns the staged transforms and checked transport streams. Regenerate affected streams with `python -m scripts.stage_judge_site --register-shared-pages --out build/relay/registered` when an input changes. Review changes under `operator_ui/static/shared_pages` before committing. Rebuild without registration and check the delivered stage.

## Verify reach truck balance

The [measurement selector](../results/web-sweep/reach-balance/channels/) checks both independent trajectories. The browser reader uses inverse rotations to express the load in its support frame. The test reads the original poses, projects the change on the local axes and checks all 276 graph points per curve. Keep the signed [first paired release](../results/web-sweep/reach-balance/paired/) intact. Current checks also use the `channels/` records. Reproduce the viewport checks below after rebuilding.

After any change to the map, including a phone shortcut or camera attachment, check both galleries against the staged directory **before merging**. The driver edition includes the relay attachment in its identity even when its opening photograph looks the same.

```sh
node operator_ui/check_judge_gallery.mjs --check --stage build/judge-online/dist
node operator_ui/check_judge_gallery.mjs --check --driver-gallery --stage build/judge-online/dist
```

If the change is intentional, compare the staged file list first. Recapture the first visit with `node operator_ui/check_first_visit.mjs PYTHON CHROME http://127.0.0.1:8215/ NEW_FIRST` while serving that stage from the loopback root. Use `node operator_ui/check_judge_gallery.mjs PYTHON CHROME --stage build/judge-online/dist --out NEW_GALLERY` and repeat with `--driver-gallery --out NEW_DRIVER` in place of `--out NEW_GALLERY`. Check the new images and records in `NEW_FIRST`, `NEW_GALLERY` and `NEW_DRIVER` before transferring them to the offline first visit, gallery/browser and driver-gallery/workstation respectively. Run both checks again and run `node operator_ui/check_first_visit.mjs --check`. Review `phone-order.jpg` and `narrow-order.jpg` as well as the map. Verify that opening the form leaves the queue empty and that dispatch follows the assigned vehicle. Commit the captures before [recording a public visit](../results/endurance-review/factory-square/online/README.md#paired-brake-inspection).

In **Rack to carrier**, use the magnifier (**Close-up**) to follow the selected carton from the rack over the rollers to PT1. **Wide view** restores the context. Neither action sends an order or changes the browser clock. On a phone the control uses the magnifier icon. In the fleet camera, a fine pointer, at least 1080 CSS pixels of viewport width and eight reported logical processors enable a higher sampling rate up to 1920 × 1080. A block of 32 active draws averaging over 30 ms returns to the standard pixel budget for the page. Compact previews and touch devices keep their own limits.

The desk and camera files are part of the delivery interface. Edit the readable sources in `operator_ui/static`. The desk handles view selection, the finish adds visible fittings and the fleet lenses handle the on-board views. Rebuild only the changed bundle with `python -m operator_ui.paired_optics_build --relay-desk --build PATH_TO_ESBUILD_0_25_12`, substituting `--relay-finish` or `--fleet-lenses` as appropriate. Commit the matching source, minified output, build record and regenerated shared pages. The signed driving presentation contains the camera changes. The signed relay includes the two station bundles. The stage verifies them before delivery.

Use a loopback URL ending in `/` for `ROOT` below, with Playwright available to Node and `CHROME_PATH` set. Repeat the first three checks with `webkit` and a fresh output directory. For the second and third, set the viewport argument to `390x844` for the phone layout. This checks desktop emulation. A physical phone still needs a separate visit.

```text
node operator_ui/check_lens_ready.mjs chromium ROOT build/lens-ready
node operator_ui/check_cab_motion.mjs chromium ROOT build/cab-motion 1440x900
node operator_ui/check_rack_carrier_desk.mjs chromium ROOT build/relay-cameras 1440x900
node operator_ui/check_fleet_floor_reflection.mjs PYTHON CHROME ROOT --repeat build/held-floor.json
```

The side-by-side brake comparison lives in `operator_ui/static/rack_carrier_{recording,bench,lens}.js` and `rack_carrier_lens.css`. The shared model is in `rack_carrier_balance.js`. The existing 64 KiB limit applies to the complete on-demand script. If you edit the JavaScript, rebuild the registered code with `python -m operator_ui.paired_optics_build --reach-lens --build PATH_TO_ESBUILD_0_25_12`. The source hashes and output are checked on every stage. A CSS or JavaScript change requires refreshing the signed relay attachment as above. A clean checkout needs no compiler for the web stage.

Run these from the project root. The first three commands read existing recordings. The controller replay runs on the host. If the matching host executable is absent, first build with `python -m runtime.shipping_loaded_turn` using a C++17 compiler.

```sh
python -m gazebo_bridge.shipping_matrix_mechanics --check
python -m gazebo_bridge.check_shipping_matrix --check
python -m gazebo_bridge.check_shipping_loaded_turn --check
python -m runtime.check_shipping_loaded_turn
python -m runtime.check_shipping_loaded_turn --replay results/endurance-v2/shipping-loaded-turn/native-low results/endurance-v2/shipping-loaded-turn/native-high
node operator_ui/check_rack_carrier_relay.mjs python
node operator_ui/check_reach_balance.mjs python --check
```

The last test reassembles the [registered estimates](../results/web-sweep/reach-balance/entry/analysis.json), exercises 480 combinations, checks clocks, packets and wheel heights in 6,600 samples and rejects missing or altered files. It also checks the estimates and controls against the [original](../results/web-sweep/reach-balance/analysis.json), paired, channels and axles editions and verifies the archived paired and channels reports. To keep a new report, replace `--check` with a fresh output path. With the stage above served at the origin root, inspect real UI transitions in Chrome and WebKit.

```sh
node operator_ui/check_reach_lens.mjs chromium http://127.0.0.1:8215/ build/relay/balance-desktop 1440x900
node operator_ui/check_reach_lens.mjs chromium http://127.0.0.1:8215/ build/relay/balance-wide 1366x768
node operator_ui/check_reach_lens.mjs webkit http://127.0.0.1:8215/ build/relay/balance-touch 390x844
node operator_ui/check_reach_lens.mjs webkit http://127.0.0.1:8215/ build/relay/balance-small 320x568
node operator_ui/check_reach_lens.mjs webkit http://127.0.0.1:8215/ build/relay/balance-rotated 844x390
python -m scripts.verify_pages_site --dist build/relay/site --serve-local --receipt build/relay/manifest-check.json
node operator_ui/check_reach_delivery.mjs http://127.0.0.1:8215/ build/relay/desktop.json chromium 1440x900 build/relay/manifest-check.json
node operator_ui/check_reach_delivery.mjs http://127.0.0.1:8215/ build/relay/touch.json webkit 390x844 build/relay/manifest-check.json
```

The [new workstation visits](../results/web-sweep/reach-balance/paired/) add eight paired inspections per viewport to the ten single-view checks from the [earlier edition](../results/web-sweep/reach-balance/local/). Each side checks 13 recorded bodies, the chart and camera. The test also checks the empty forks after seating, the operator hold and damaged or late responses on loopback. Phone widths use desktop emulation. Use WebGL, Web Crypto and gzip decompression on HTTPS or loopback. The inspection loads on entry to the relay. The recordings load when selected.

For a hosted delivery check, pass the production URL and the fresh JSON receipt from `scripts.verify_pages_site` for that exact URL. Omitting the last argument checks the original release. Before reproducing the original optical capture, build the source bundle in a separate worktree at `895a71cf04a74cfe2abe9130fb2faf4662129b61` with `python -m operator_ui.rack_carrier_edition --out build/reach/original`. Keep its files together. The paired lens changes the signed browser package, so the new preview cannot stand in for the original capture inputs.

### How to read the margin

The [specification reader](../operator_ui/reach_balance.py) verifies the donor trial, SDF, link masses, pallet, tine face and counterweight first moment. The four wheel centers sit at ±0.340 m forward and ±0.220 m left. The center of mass of the truck includes the carriage at zero stroke and the fixed mast. Add the 6 kg carriage's vertical moment change, the pallet and the carton. Divide the first moments by total mass to get `x` forward and `z` above the floor. Excluding ballast subtracts its mass and its moment once. The housing remains visible.

For level, centered, rigid motion with total mass `M` and forward braking force magnitude `F`, equilibrium requires floor support at `p = x + F z / (M g)`. The front margin is `0.340 m − p`. A nonpositive value leaves no rear support reserve in this approximation. At full pickup and travel strokes of 2.825 m and 0.455 m the 100 kg example has a combined height of 1.074585 m and 0.553185 m respectively. The 200 N slider is a stress case at the model limit. During [actual planned withdrawal](../results/web-sweep/reach-balance/local/delivery.json) the truck starts in reverse at 0.11 m/s² and caps speed at 0.055 m/s. The 11 N estimate leaves 210.2 mm forward at departure and 445.7 mm aft at the stop. The order gate also checks model, force and speed limits.

This screen omits roll, slip, flexibility and cargo shift. The [recorded donor pick](../results/endurance-v2/shipping-pallet-matrix/F-N2-L3-B5/) had all four wheel bits set at 369 of 369 withdrawal samples with 70 ms contact memory. A bit can remain set briefly after separation. The separate pad tests measure clearance from the wheel collision sphere to the floor and inspect actual poses. Their 12 kg result cannot establish ratings for the 30 different browser masses, the stacked handoff or hardware. [Inspect the runs](DEMO.md#can-a-tall-truck-tip)

### Open the offline wheel loads

Open `LoadWise-Wheel-Loads.html` in a recent desktop browser. This optional file is independent of the public map. It contains the existing truck mesh, Three.js license, recorded transforms, control samples and tire reactions for all 30 straight pick trials. Use **Evidence → Show source shapes** to compare the rendered truck with its simple model geometry. A floor, walls, lights, rack details and printed markings are visual context only. The receiver is a stationary stand. [Walkthrough](DEMO.md#what-did-the-tires-actually-carry)

To rebuild from the full checkout, start with unused output paths and Python 3. The export reads original Gazebo contact packets, SDF inertial offsets, traces, poses, actuation and QNX receipts. It needs no GPU or guest. The browser uses WebGL to display the 3D view.

```sh
python -m scripts.check_reach_projection
python -m scripts.check_reach_reactions
python -m scripts.draw_reach_reactions
python -m unittest scripts.test_check_reach_balance_release
python -m operator_ui.export_reach_forces --build --cache build/wheels/a --out build/wheels/LoadWise-Wheel-Loads.html
python -m operator_ui.export_reach_forces --build --cache build/wheels/b --check build/wheels/LoadWise-Wheel-Loads.html
node operator_ui/check_reach_forces.mjs chromium build/wheels/LoadWise-Wheel-Loads.html build/wheels/desktop 1440x900 all
node operator_ui/check_reach_forces.mjs webkit build/wheels/LoadWise-Wheel-Loads.html build/wheels/phone 390x844 all
```

The recorded output was 26,628,973 bytes (SHA-256 `e827521bf813dcb457bb9afa9008b79166fb0fc3d2bf40d31e5a91458b47d576`). Rebuilding twice on this workstation reproduced the exact file. A different gzip implementation can change compressed bytes. The [desktop](../results/web-sweep/reach-balance/forces/desktop/check.json) and [WebKit](../results/web-sweep/reach-balance/forces/phone/check.json) checks each visited every bay, compared the 13 link transforms and reply at 156 selected instants and rejected a corrupted in-memory copy. The chart must return pixel-for-pixel after a one-sample step and reversal. The [320 px](../results/web-sweep/reach-balance/forces/narrow/check.json) and [1,024 px](../results/web-sweep/reach-balance/forces/tablet/check.json) visits used the four-bay `sample` option. All touch visits used desktop emulation.

The [projection](../scripts/check_reach_projection.py) rotates each link's local center of mass into its recorded world pose, mass-weights all 13 centers, then measures the signed distance to each edge between consecutive wheel centers. A positive projection only describes the gravity line. The [force audit](../scripts/check_reach_reactions.py) uses the separate wheel-floor wrenches. It checks equal and opposite force pairs and sums rear left and right only at the same solver nanosecond with both front readings present. The lowest sum can differ from the sum of independent minima.

Use the inclusive first and last control instants of `RETRACT`, `TRAVEL_HEIGHT` and `CARRY` for each address. The archived sensor stream kept the first packet per collider-pair set per 10 ms. It can omit extrema between samples. The reported 53,010 sets exclude the 0.5 ms host repeat. The longer inspector shows lift and set-down as well. Ten tier-one `LIFT` packets (one per bay at 13.063 s) lack rear readings. Gaps have no inferred force. The 70 ms contact flags are a separate signal.

For F-N2-L3-B5, trial `matrix-pick-6b9d0d6f8e5bd174` held a 2.825 m mast target and reached 0.160 m/s in reverse. Its 737 pull-out readings span 29.10–36.46 s. The two rear readings at 29.15 s were each 89.964 N. The mean total vertical reaction over this interval was 980.542 N. For reference, 100 kg at the specified gravity gives 980.665 N, and the last parked second unloaded averaged 823.759 N for the 84 kg truck. The [finer host repeat](../results/endurance-v2/shipping-pallet-matrix/host-fine-F-N2-L3-B5/) is `matrix-pick-6f98f9897d4069b5`. The interactive relay uses a slower 0.055 m/s withdrawal and a separate clock. Do not attach these force values to that motion.

### Compare the six measured stops

The [public map](https://loadwiserover.com/?relay=F-N2-L3-B5&view=compare) compares two host stops and offers a separate native hold. The optional local companion covers six runs. It shows all 13 bodies and same-tick tire forces side by side. **Source shapes** displays each link's archived collisions. The test room and lights give visual context only.

Run from the repository root with a fresh cache and output folders.

```sh
python -m gazebo_bridge.check_shipping_loaded_turn --check
python -m operator_ui.export_reach_stop --build --cache build/brakes/data --out build/brakes/Open-Lift-Review.html
python -m operator_ui.export_reach_stop --cache build/brakes/data --check build/brakes/Open-Lift-Review.html
node operator_ui/check_reach_stop.mjs chromium build/brakes/Open-Lift-Review.html build/brakes/data build/brakes/desktop 1440x900
node operator_ui/check_reach_stop.mjs webkit build/brakes/Open-Lift-Review.html build/brakes/data build/brakes/phone 390x844
python -m scripts.check_reach_stop
python -m unittest scripts.test_check_reach_stop
```

The [saved build](../results/web-sweep/reach-balance/stop/desktop.json) was 6,984,254 bytes. To check a copy of that exact file, add `--copy PATH` to `scripts.check_reach_stop`. A different gzip implementation can change compressed bytes. All six cases are inside the HTML. For the optional links, put the wheel-load viewer and the private short films beside the file. The map link needs internet.

The two vehicles have independent clocks. Each plotted range runs from its own first turn approval through 1.50 s after its own stop request. The raised native run also has 611 preceding control samples in **See the QNX hold**. The [case index](../results/web-sweep/reach-balance/stop/cases.json) preserves all six trial IDs and records each observation 0.28 s after brake request. Gaps use wheel center height minus collision radius and floor level. Only retained wrenches with exactly the same solver nanosecond as a displayed sample appear. A dash denotes missing data. Negative gaps show numerical overlap.

Each [desktop](../results/web-sweep/reach-balance/stop/desktop.json), [phone](../results/web-sweep/reach-balance/stop/phone.json), [narrow](../results/web-sweep/reach-balance/stop/narrow.json) and [tablet](../results/web-sweep/reach-balance/stop/tablet.json) check compares 2,267 source poses and 61 pairs of rendered observations. The WebKit visits used desktop emulation. The browser check also corrupts one compressed payload in memory and expects a refusal. [Walkthrough](DEMO.md#compare-two-stops-together)

### Inspect the support and the handoff

Use the [wheel camera](../results/web-sweep/reach-balance/tire/) for two matched high-resolution views, all four vertical tire readings and the nine-run cargo check. The two trucks share a trial clock in this comparison. The second [delivery viewer](../results/web-sweep/reach-balance/delivery/) uses its own browser order clock, a 2,107-frame kinematic track and an operator release. Keep the full movies and per-frame images outside Git. The linked instructions cover the source exports, Kit cameras, English speech and offline pages.

```powershell
python -m scripts.check_reach_cargo
python -m scripts.draw_reach_cargo
python -m scripts.check_reach_rest
python -m scripts.check_reach_moment
python -m scripts.draw_reach_moment
python -m scripts.check_reach_tire
python -m scripts.check_tire_review
python -m scripts.check_four_wheels
python -m scripts.check_delivery_lighting
python -m scripts.check_delivery_label
python -m scripts.check_delivery_review
python -m unittest scripts.test_check_reach_cargo scripts.test_check_reach_rest scripts.test_check_reach_moment scripts.test_check_reach_tire scripts.test_check_tire_review scripts.test_check_four_wheels
python -m unittest scripts.test_check_delivery_review scripts.test_reach_delivery scripts.test_pallet_fit scripts.test_reach_support
```

The checks read archived poses, solver packets and original camera receipts. The [static check](../results/web-sweep/reach-balance/tire/#a-stationary-check-before-the-turn) compares the moments of the 13 masses with the rear reactions at 279 original calibration times. The contact model and native decision log remain the registered versions. [Handoff source and limitations](../results/web-sweep/reach-balance/delivery/#reproduce)

### Verify the published balance views

Open [Rear tires](https://loadwiserover.com/?relay=F-N2-L3-B5&view=compare&detail=tires) to load a 50,357-byte module on demand. The two force diagrams use the exact pose tick. To reconstruct every label, dot and missing value from the archive, run `python -m scripts.check_reach_wheels` and `python -m unittest scripts.test_check_reach_wheels`. The [wheel receipts](../results/web-sweep/reach-balance/axles/) include rotation, restore and interrupted-download checks. Keep the tab on the host pair when reading these reactions. The QNX tab follows a different run.

In the [QNX view](https://loadwiserover.com/?relay=F-N2-L3-B5&view=qnx), `native_footprint()` in `operator_ui/reach_balance.py` binds the wheel readings and SDF mass offsets to the poses already used by the lens. The [map overlay](../operator_ui/static/rack_carrier_footprint.js) uses truck left and right regardless of the camera. The [recorded checks](../results/web-sweep/reach-balance/footprint/) include an asymmetric stop, missing readings and three measured zeroes. Use `python -m scripts.check_reach_floor` and `python -m unittest scripts.test_check_reach_floor`. Repeat the browser commands in that directory after changing the lens.

Run `python -m scripts.check_reach_balance_release` with the [publication receipts](../results/endurance-review/factory-square/online/README.md#reach-truck-balance) present. It reads the archived poses, native commands, seven browser visits and one running relay without connecting to a controller. It also hashes the photographs referenced by the desktop and touch reports. The [earlier relay](#verify-the-published-handoff) retains its own manifest.

Run `python -m scripts.check_reach_pair_release` and `python -m unittest scripts.test_check_reach_pair_release` for the [first paired release](../results/web-sweep/reach-balance/paired/) and [load displacement update](../results/web-sweep/reach-balance/channels/). Each retains five local and three public comparisons. For each release the normal-clock delivery is verified independently on both public origins.

To capture a fresh visit, substitute the current origin with a trailing slash in the `check_reach_lens.mjs` commands above and use **new** output directories. The published visits omit the local-only corrupt-response check. Use the separate `check_rack_carrier_running.mjs` test below to measure the pause and release at 1×. Photographs are browser captures, including WebKit at 390 × 844.

## Verify the published handoff

[Release observations](../results/endurance-review/factory-square/online/README.md#rack-to-carrier) bind
the map, camera frames and receipt to the recorded publication. Use a checkout that includes the publication receipts. Run the offline checks first. The live browser commands write to fresh output
directories. Set `CHROME_PATH` and install Playwright for the browser checks above.

```sh
python -m scripts.check_public_release --history --require-current
python -m scripts.check_rack_carrier_release
node operator_ui/check_rack_carrier_running.mjs https://loadwiserover.com/ build/relay/running 1
node results/web-sweep/rack-carrier/capture/reorders.cjs https://loadwiserover.com/ build/relay/reorders chromium relay 390
```

The running check opens the same shortcut as the film companion, switches from Auto to 1×,
waits through the handoff, pauses during the trip and compares the entire exported record with the
final state. The 280.695 s on the receipt are active simulated seconds. Operator holds and actual browser
frame intervals are on a different clock. The reorders check uses fixed animation timestamps and
tries every bay. Replace `relay` with `rack` to start in **Find a box**.

### Reproduce the transfer cameras

Use the [frozen capture tools](../results/web-sweep/rack-carrier/capture/) and the
[registered lenses](../results/web-sweep/rack-carrier/optics/) with the application at
`08959294835c`. The optical capture used an unwrapped local preview at the working revision recorded
in each manifest. The published loader is different. All five [repeat exports](../results/web-sweep/rack-carrier/optics/comparison.json)
preserved the recorded inputs, geometry, poses and instances. One 3072 × 320 lane texture differed by
one intensity step in four color components per scene. The scene files have distinct hashes.
The original handoff [shutter](../results/web-sweep/rack-carrier/optics/handoff/F.json) captured this
[4K view](../results/web-sweep/rack-carrier/optics/handoff/F.jpg) at 148.20 s. The headless renderer
took zero physics steps. Retain the original receipts when rerendering.

From the checkout root in PowerShell, set `$env:ISAAC_PYTHON` to the local Isaac Python launcher
and `$env:LW_KIT` to its build string. The capture used Isaac Sim 6.2, an RTX GPU, Pillow and NumPy.
Use empty output paths. The first two exposures warm the renderer.

```powershell
$proof = "results/web-sweep/rack-carrier"
$env:LW_REPO = (Get-Location).Path
python -m operator_ui.rack_carrier_edition --out build/relay/preview
$env:LW_ASSETS = (Resolve-Path build/relay/preview).Path
node "$proof/capture/relay-lens.cjs" build/relay/scenes build/relay/preview
& $env:ISAAC_PYTHON "$proof/capture/relay_photo.py" build/relay/scenes/handoff.json.gz build/relay/new-handoff "$proof/optics/handoff/shots.json"
```

For the optional silent walkthrough, keep the local stage at `build/relay/site` running on port 8215.
In the same shell, set `$env:LW_FF` to FFmpeg with `ffprobe.exe` beside it. The capture uses the desktop
browser controls, auto speed and fixed animation timestamps. The encoder checks the 1,282 original
frame slots and order of custody. Re-register the captions before editing any cut. Keep the
43-second clip separate from the One Map film. Use `python -m scripts.check_rack_carrier_release --clip PATH_TO_ORIGINAL_HANDOFF_MP4` to verify a copy of the original file. A newly encoded clip can differ.

```powershell
$hash = (Get-FileHash build/relay/site/manifest.json).Hash.ToLowerInvariant()
node "$proof/capture/operator-cut.cjs" http://127.0.0.1:8215/ build/relay/take1 $hash
python "$proof/capture/cut.py"
```

## Check a whole shift

Use **Try all 5 robots → Send 5 orders → Expand map** on the staged or hosted map. **Try two forklifts** selects just the first pair. The unmodified offline archive predates the shortcuts.

Before sending, tap a proposed order or press Enter or Space on its row. The two matching pins, path and planned distance come from that route. Select it again or choose **Show all** to restore the group. The highlight leaves the batch intact. **Cancel draft** discards it. For a single delivery use the ordinary form.

For a keyboard check, hold Enter on either preset. Focus should start on the first route with no orders sent. Tab once and press Space to trace Forklift 02. Escape should return to the preset. The desktop Chrome opening test also starts a separate process with WebGL disabled. It navigates from the top of the page through the 2D plan, cancels, reopens the draft and explicitly sends all five orders. See `keyboardPlan` in its report.

The [opening map](../operator_ui/static/fleet_opening_plan.js) draws a temporary floor from the existing survey, rack bounding boxes and map projection. It shares the interactive pins with the 3D floor. A gesture, scenery readiness or a 1.5 s timer requests the normal WebGL draw. A busy main thread can delay that draw. The preview starts no new physics or QNX service.

The launcher loads the signed composer on demand. The presets in `operator_ui/static/fleet_dispatch_composer.js` send task and receiver pairs through the ordinary batch planner. It finds the closest eligible assignments, checks receiver availability and validates the entire group again on confirmation. No API key or external inference is involved. Keep the browser scheduler, the native route corpus and the separate Shift F outage study distinct.

Use esbuild 0.25.12 to rebuild each changed bundle. The opening survey is embedded in the launcher. The camera code prepares the linear glass pass and the display pass separately on the basic light layer. When the operator loader changes, register the shared presentation once and review its diff. Use an empty output directory and the browser setup for the [camera checks](#check-the-five-front-cameras).

```text
python -m operator_ui.paired_optics_build --fleet-dispatch --build ESBUILD
python -m operator_ui.paired_optics_build --dispatch-style --build ESBUILD
python -m operator_ui.paired_optics_build --workspace --build ESBUILD
python -m operator_ui.paired_optics_build --opening-plan --build ESBUILD
python -m operator_ui.paired_optics_build --shortcut-style --build ESBUILD
python -m operator_ui.paired_optics_build --fleet-lenses --build ESBUILD
python -m scripts.stage_judge_site --register-shared-pages --out build/loadwise-map/site
node operator_ui/check_fleet_batch.mjs PYTHON
node operator_ui/check_dispatch_composer.mjs PYTHON CHROME build/loadwise-map/site build/loadwise-map/dispatch
node operator_ui/check_floor_opening.mjs chromium build/loadwise-map/site build/map-desktop 1440x900
node operator_ui/check_floor_opening.mjs chromium build/loadwise-map/site build/map-narrow 320x690
node operator_ui/check_floor_opening.mjs webkit build/loadwise-map/site build/map-touch 390x844
```

The last three checks hold the optional scenery file on loopback during first interaction. They verify the route numbers against the wire journal, cancellation, explicit confirmation while tracing one route, the 2D plan and the return to 3D. Append the released URL ending in `/` to test an ordinary visit with its own manifest. Use a fresh output folder each time. [Recorded checks](../results/web-sweep/route-focus/).

For a [camera start measurement](../results/web-sweep/route-focus/#time-to-a-usable-front-view), serve the build with `python -m http.server 8834 --bind 127.0.0.1 --directory build/loadwise-map/site`. Run `node operator_ui/check_camera_start.mjs http://127.0.0.1:8834/ desk build/camera-desk.json`, then repeat with `touch` and a fresh output filename. Use a second port and an isolated checkout of the baseline for comparisons. Alternate the builds, one visit at a time. Run `node operator_ui/check_lens_ready.mjs chromium http://127.0.0.1:8834/ build/lens-chrome` and repeat with WebKit for driver failures and camera switches.

For the cab scroll regression, run `node operator_ui/check_camera_start.mjs http://127.0.0.1:8834/ touch build/portrait-400.json 400x732`. Repeat with fresh filenames for `320x568`, `320x640` and `390x844`. Each visit opens the front view, scrolls the list and taps Forklift 02. Its name, ETA, plot and recorded reply number must fit under the sticky title. A second scroll must stay put while the simulation advances.

### Review the five orders

The public launcher loads the results script and stylesheet after the first order. The monitor retains the last five orders when the fleet stops. **Results** opens the shift history, where each row links an order to its recorded QNX exchange and browser events. A stop marker identifies the operator's request. Braking takes time. Only `placed_at` credits a load or mass. A travel-only arrival earns one visit. Closing the report returns to the same view. Saving reuses the map's shift log.

Use the Playwright setup and loopback URL from [the camera checks](#check-the-five-front-cameras). The test advances the browser simulation clock, inspects the four handoffs and the Scout, checks all five recorded request/reply pairs and verifies the downloaded log. The loopback-only negative test changes one asset per browser context and checks that a retry preserves the orders.

```text
node operator_ui/check_shift_results.mjs chromium URL build/results-desktop 1440x900 --negative
node operator_ui/check_shift_results.mjs webkit URL build/results-phone 390x844
node operator_ui/check_shift_results.mjs firefox URL build/results-firefox 1280x720
```

For the [December 13 records](../results/endurance-review/factory-square/online/README.md#five-robot-shift-results), use `https://loadwiserover.com/` as URL. Each `review.json` records the origin, manifest, screenshot and saved log digests. The test checks a second dispatch after three idle seconds. Two seconds later the clock must read 2.0 s elapsed. Run `python -m scripts.check_one_map` and `python -m unittest scripts.test_check_one_map` to compare the saved downloads with the route archive, including the exact request and reply bytes for each of the five jobs.

To repeat the [running-clock visit](../results/web-sweep/shift-results/running.json), open a new browser tab, leave the rate at 1× and preview all five jobs. Confirm once, expand the map and open Forklift 01. Stop near the Packing exit. Return to the map and observe both trucks for about three seconds after 01 comes to rest. Resume, visit camera 02, return to the map and confirm each handoff as it becomes available. In **Results**, select the Scout and open **Host request & QNX reply**. Save the shift log. Subtract the earliest `requested_s` from the last placement or completed visit. Using the clock reading alone includes time spent before dispatch. The observed values belong to this session.

For a hosted URL omit `--negative`. Use a fresh output folder. For source changes run `python -m operator_ui.paired_optics_build FLAG --build PATH_TO_ESBUILD_0_25_12` separately for each changed bundle. The flags are `--shift-results` for JavaScript, `--shift-style` for CSS, `--fleet-launcher` for the loader and `--workspace` for the tour. If the workspace changes, refresh the shared presentation with `python -m scripts.stage_judge_site --register-shared-pages`. Repeat the staged browser visits before release.

## Check the five front cameras

After expanding the map, choose a vehicle image. Use the **Map** thumbnail to return. On short screens the onboard lens and monitor share the screen. Narrow previews use the same IDs as the map. The browser reads the survey once from the signed order page. `export_fleet_orders.py` rejects a mismatch with `sim/factory_square.json`.

For the optional browser regression, use the existing Playwright installation or install Playwright 1.62.1 outside the checkout. Set `NODE_PATH` to its node_modules directory, `CHROME_PATH` to the local Chrome executable and `PLAYWRIGHT_BROWSERS_PATH` to the installed browser directory. Serve the verified stage with `python operator_ui/serve_camera_stage.py --stage build/loadwise-map/site`. Substitute its printed loopback URL including the trailing slash.

```sh
node operator_ui/check_shift_view.mjs chromium URL build/check-shift/chromium
node operator_ui/check_shift_view.mjs webkit URL build/check-shift/webkit 390x844 844x390 667x375 320x640 1280x720
node operator_ui/check_shift_view.mjs firefox URL build/check-shift/firefox 1280x720 844x390 1440x900
node operator_ui/check_shift_view.mjs chromium URL build/check-shift/turn-chrome --rotate
node operator_ui/check_shift_view.mjs webkit URL build/check-shift/turn-webkit --rotate
```

The checker compares all five orders with the film rehearsal, checks the 21 controls and samples painted pixels after resize. It switches between plan and orbit, opens every lens at 8 simulation seconds, compares pose and clock with its preview and returns to the same shift. These are desktop browser tests. Repeat the QR scan and rotate a physical phone before a live presentation.

`--rotate` starts at 390 × 844 and rotates to 844 × 390 while the camera is open. It advances the fleet clock at the film’s 25 fps. A tap follows the last unaffected frame. The first braking sample appears at 14.68 s, the hold lasts from 15.84 to 18.76 s and the first resumed sample is at 18.80 s. The check measures both trucks, taps Resume on the map and verifies the five orders survived the resize.

The [Chrome](../results/web-sweep/one-map/mobile/chromium.json), [WebKit](../results/web-sweep/one-map/mobile/webkit.json) and [Firefox](../results/web-sweep/one-map/mobile/firefox.json) reports retain the manifest and screenshot hashes. The checked-in sample pictures use the browser name as a prefix. The mobile layout followed the film shoot. Use `operator_ui/factory_environment_source.mjs` for earlier paired-camera receipts. Three exact recording hashes select [the original environment build](../results/endurance-review/twin-mobile-pick/factory-environment/source-6c4db542/) from `6c4db542`. New captures use the current signed build.

The original environment film and paired entry use the [bundle from 6c4db542](../results/endurance-review/twin-mobile-pick/factory-environment/source-6c4db542/). Only their exact archived receipt digests select it. Record new checks to a separate output directory and keep the old candidate, baseline and movie together.

## Verify Factory Relay

The [current English cut](../results/web-sweep/reach-balance/relay/) is the external upload candidate for this checkout. `Start-Here.html` opens the 1080p movie locally with eight scene links. Use `Judge/LoadWise-Factory-Relay.mp4` and `Judge/LoadWise-Factory-Relay.srt` together. A kit's `upload_master` identifies those files. Its `recommended_film` field identifies the study included for offline playback. Adding a relay record without its inputs makes verification fail.

```powershell
python -m scripts.check_factory_relay_cut
python -m unittest scripts.test_check_factory_relay_cut scripts.test_package_lwfc.FilmSelectionTests
```

To check a private copy set `$review` to the folder containing the player and its `Judge` subfolder. With a complete handoff, run the following from the repository root.

```powershell
python -m scripts.check_factory_relay_cut --media "$review/Judge"
python -m scripts.check_reach_short --media $review
python -m scripts.check_delivery_review --media $review
python -m scripts.check_tire_review --html "$review/Open-Tire-Camera.html"
python -m scripts.check_four_wheels --video "$review/LoadWise-Four-Wheels.mp4"
python -m operator_ui.export_factory_screening $review --check
```

For a clean rebuild with the original private films and speech stems follow the [edit instructions](../results/web-sweep/reach-balance/relay/#reproduce-with-the-team-media). When building or verifying a new kit, add `--upload-dir "$review/Judge"` to `scripts/package_submission.py` to match the external movie and subtitles against the archive. Without that option it verifies the stored record only. The private media stay with the owner.

## Verify the One Map film

One Map is the earlier 2:50.20 source cut. Its [last frame](../results/web-sweep/one-map/TryIt.jpg), [QR artwork](../results/web-sweep/one-map/LoadWise-Rover.svg) and [subtitles](../results/web-sweep/one-map/LoadWise-One-Map.srt) all point to [loadwiserover.com](https://loadwiserover.com/). Factory Relay preserves the ending and the earlier five-robot dispatch. Keep both masters outside Git and check each against its own digest.

Run `python -m scripts.check_one_map --movie PATH_TO_MASTER` with Python 3.11 or later. It verifies the 1080p file hash and compares the saved QR scans, captions, recorded QNX route decisions and five browser jobs. Omitting `--movie` checks only the repository records. The 720p review copy and previous cuts must fail the upload check. In the extracted handoff, `python Verification/verify.py` also checks the camera samples, shift outcomes and file digests. Scan the final 12 seconds again after YouTube transcodes the upload.

Run `python -m unittest scripts.test_check_one_map` to exercise the handoff checks, including a wrong movie, a changed QR destination, an incomplete route replay and a missing camera. The [original capture](../results/web-sweep/one-map/production.json) and the [subsequent mobile release](../results/web-sweep/one-map/mobile/production.json) have distinct manifests. The checker compares the five jobs, route IDs, sample digest, placement events and final state across them. The [scan record](../results/web-sweep/one-map/mobile/scan-through.json) includes the HTTPS responses reached from the final card.

The [recorded domain session](../results/web-sweep/one-map/domain-session.json) used mouse input with a controlled simulation clock. Its `match` entry identifies the 588 comparison samples in the private handoff's `Verification/floor-trace.json`. The rehearsal compared all five vehicles at every sample and followed the four unload confirmations through to the Scout's arrival. It did not record a second sequence of images. Recheck the public route preview on a new release before presenting.

## Publish the judge domain

The [factory map](https://loadwiserover.com/) is a snapshot of the public judge stage. GitHub Actions publishes [Pages](https://jeerun.github.io/loadwise-rover/) independently. Use https://loadwiserover.com/ for the film, QR code and judge link. Keep Pages available for backups and historical cuts. Do not configure a Pages CNAME. Browser sessions and local preferences are specific to each origin.

From a clean checkout of the intended Pages revision, run the following with Python 3.12+, Node 22+ and Wrangler 4. Use an empty staging directory. Stop on any failure, especially a mismatch with the public Pages release. Check that the two custom domains belong to `loadwise-map` in the team's Cloudflare account before deploying.

```sh
node --test dispatch_api/worker.test.mjs map_site/worker.test.mjs
python -m scripts.stage_judge_site --out build/loadwise-map/site
python -m scripts.stage_judge_site --out build/loadwise-map/site --check
python -m scripts.verify_pages_site --dist build/loadwise-map/site
python -m scripts.verify_pages_site https://jeerun.github.io/loadwise-rover/ --dist build/loadwise-map/site --receipt build/loadwise-map/pages.json
wrangler deploy --config map_site/wrangler.jsonc --keep-vars
python -m scripts.verify_pages_site https://loadwiserover.com/ --dist build/loadwise-map/site --receipt build/loadwise-map/production.json
node map_site/check.mjs
```

The Worker serves only the public stage. It redirects HTTP and www to the apex, preserves explicit file paths and streams single MP4 ranges. HTML uses `no-transform` to keep the manifest valid. The last command compares three ranges per movie and checks both browser origins using preflights and empty drafts. It never submits a valid AI request. Run the Worker tests locally before publication. The host CI jobs cover different checks.

The [dispatch Worker](../dispatch_api/README.md) has its own deployment and credentials. Redeploy it only for an API or origin change. Keep its secret off the map Worker. If the public verification fails, use Pages and roll back the affected Worker to its previous verified version. Keep the two deployment IDs separate.

## Reproduce the Shift F stop

Run these commands from the repository root with Python 3.12 or later. Open `build/traffic-stop/Traffic-Stop.html` directly for an offline demonstration. The HTML contains its images, sampled positions, native replies and trace download. The publication step creates the same file under `submission/` in the staged site.

```text
python -m runtime.lwfc.inspect_stop --check
python -m operator_ui.traffic_stop_optics
python -m operator_ui.export_traffic_stop
python -m operator_ui.export_traffic_stop --check
python -m unittest operator_ui.test_traffic_stop
```

Shift F is `shift-f-traffic-kill-20261201t130124z`. The builder checks six files against the [run register](../results/lwfc/registered-runs.sha256). It selects the last reply received by each 100 ms host observation. The QNX VM's supervisor events stay on their own clock. The 398 positions in the F02 path extend beyond the 21-sample stop window. Nineteen distinct poses share a fixed lens. Repeated stationary poses reuse the same photograph.

The [camera record](../results/endurance-review/factory-square/traffic-stop/camera.json) binds each source line and command sequence to its USD transform, shutter hash and WebP. The display asset supplies the vehicle shape. The optical wall glazing, trim, labels and concrete belong to the paused view. Shift F measured only vehicle pose and motion on a kinematic host. The renderer adds no steering, wheel rotation, load dynamics or new QNX measurements.

To regenerate the optical view, replace the three executable names below. Use the project browser export environment, Isaac Sim 6.2 with RTX and a host Python with Pillow. Use fresh output directories to compare images without touching the registered archive.

```text
node isaac_bridge/export_square_factory_stage.mjs PYTHON CHROME submission/Factory-Square.html build/fault-view/scene.json.gz
node isaac_bridge/export_drive_owners.mjs PYTHON CHROME submission/Factory-Square.html build/fault-view/scene.json.gz build/fault-view/owners.json
ISAAC_PYTHON isaac_bridge/capture_traffic_stop.py --scene build/fault-view/scene.json.gz --owners build/fault-view/owners.json --out build/fault-view/optics --lens 1
python -m operator_ui.traffic_stop_optics --encode build/fault-view/optics --archive build/fault-view/web
```

Check vehicle clearance in frame at both ends of the window. GPU output can differ across drivers. Preserve existing run files. The capture and WebP encoding are the only steps that require Isaac or an image encoder.

## Check a five-vehicle shift

On [the map](https://loadwiserover.com/), choose **Try all 5 robots**. Previewing sends no orders. After **Send 5 orders**, the strip under **Fleet activity** accounts for each vehicle once. On a narrow display it sits below the drawing. **En route** counts moving vehicles with no operator stop. A scheduled departure can have an ETA while the truck waits. **Placed** counts completed handoffs, so it stays at four when the empty Scout finishes the fifth order.

Select **Timeline** for the order list and recorded QNX route approvals. In the expanded map, **In transit** switches to **Latest orders** after the last arrival. The ETA rows clear and the panel keeps up to five historical orders. The camera check observes the very first Latest orders update. Both summaries must already be visible before inspecting the exact QNX packets for the two arrived forklifts. Reset clears both. **Review unload** focuses the first enabled handoff and leaves the load on board. Verify the order, then use the separate placement button. Pause freezes the shift clock. Stop brakes the selected vehicle in the browser. Neither sends a command to a machine.

Use the loopback server in [Verify the map launch](#verify-the-map-launch). Put Playwright on the Node module path and set `CHROME_PATH` to the browser executable. The first check uses the page controls, including keyboard and touch. The clock supplies fixed simulation times. The two camera checks sample a turn and a stationary view respectively. Choose fresh output paths.

```text
node operator_ui/check_shift_board.mjs chromium http://127.0.0.1:8834/ build/strip/desktop 1440x900
node operator_ui/check_shift_board.mjs webkit http://127.0.0.1:8834/ build/strip/touch 390x844
node operator_ui/check_cab_motion.mjs chromium http://127.0.0.1:8834/ build/strip/chrome-motion 1440x900
node operator_ui/check_cab_motion.mjs webkit http://127.0.0.1:8834/ build/strip/webkit-motion 390x844
node operator_ui/check_fleet_floor_reflection.mjs PYTHON CHROME http://127.0.0.1:8834/ --repeat build/strip/held.json
node operator_ui/check_fleet_cameras.mjs --check
node operator_ui/check_fleet_cameras.mjs PYTHON CHROME http://127.0.0.1:8834/submission/Fleet-Orders.html?drive=curves
```

The last two commands distinguish the archived stand-alone camera contract from the driving edition. The public edition keeps both route replies, latest first. The check reads each exchange again after arrival and compares it to the original request and reply in the native archive.

The browser scene uses [survey coordinates](../sim/factory_square.json). [Service banks](../operator_ui/static/fleet_service_banks.js) adds cabinet assemblies, conduits and labels beside the portals. It samples the coating in world coordinates so texture stays fixed as the camera moves. [Yard edge](../operator_ui/static/fleet_yard_edge.js) places vent panels along the shipping wall and an industrial backdrop beyond the playable area for the perspective cameras. These are visual parts. Routing, collision geometry, payloads and native decisions are unchanged.

For edits to these sources or `fleet_shift_board.js` and `fleet_shift_board.css`, use esbuild 0.25.12. Each build command writes its minified asset and source digests. The stage checks the two integrity attributes and the combined 18 KiB limit.

```text
python -m operator_ui.paired_optics_build --shift-board --build ESBUILD
python -m operator_ui.paired_optics_build --board-style --build ESBUILD
python -m operator_ui.paired_optics_build --shift-board --check
python -m operator_ui.paired_optics_build --board-style --check
```

When the loader changes, regenerate its shared presentation with `python -m scripts.stage_judge_site --register-shared-pages` and inspect the diff before refreshing browser captures. Keep the original route recordings intact.

## Verify the map launch

Run these from the repository root. Replace `PYTHON` and `CHROME` with the executable paths on the review machine.

```text
python -m scripts.stage_judge_site
python -m scripts.stage_judge_site --check
node operator_ui/check_judge_gallery.mjs --check --stage build/judge-online/dist
node operator_ui/check_judge_gallery.mjs --check --driver-gallery --stage build/judge-online/dist
python -m scripts.verify_pages_site --serve-local --receipt build/launch-pages.json
python -m unittest scripts.test_judge_fleet_orders
node operator_ui/check_map_launch.mjs PYTHON CHROME build/judge-online/dist build/launch-check
node operator_ui/check_shift_tour.mjs PYTHON CHROME build/judge-online/dist build/tour-check
node operator_ui/check_traffic_stop.mjs PYTHON CHROME build/judge-online/dist build/traffic-browser.json
```

After Pages finishes publishing, use the public root as the last argument to repeat the Shift F visit against the hosted bytes. Keep the output under `build/` for a recheck. The [first public visit](../results/web-sweep/traffic-stop/public.json) belongs to its own [release](../results/endurance-review/factory-square/online/README.md#december-12-shift-f-release).

```text
node operator_ui/check_traffic_stop.mjs PYTHON CHROME build/judge-online/dist build/traffic-public.json https://jeerun.github.io/loadwise-rover/
python -m unittest operator_ui.test_traffic_stop.ShiftFDeployment
```

The recorder keeps a forklift order open, checks both study links, compares every displayed camera frame with the host sample and QNX wire reply, and checks the order again on return. The unit test joins the stored visit to the served manifest and page digest without contacting the site.

Check both galleries before merging. A loader change can preserve the final application hash while changing the manifest of the files the browser downloads. If the manifest changed intentionally, run each gallery command again with `PYTHON CHROME` in place of `--check` to capture fresh desktop and phone visits. Inspect the screenshots and run both checks again. Commit the two receipts with their observed manifests. After publication, [record all five public visits](../results/endurance-review/factory-square/online/README.md) and use `python -m scripts.check_public_release --history --require-current` to check the release against the checkout.

If the landing page or either map application changed, the kit also needs a new **loopback first visit**. Serve the freshly staged directory from the repository root with `PYTHON -m http.server 8834 --bind 127.0.0.1 --directory build/judge-online/dist`. In a second terminal at the same root, run the following commands.

```text
node operator_ui/check_first_visit.mjs PYTHON CHROME http://127.0.0.1:8834/
node operator_ui/check_first_visit.mjs --check
node operator_ui/check_judge_gallery.mjs --check --driver-gallery --stage build/judge-online/dist
```

Inspect the new desktop and touch captures in `results/endurance-review/twin-mobile-pick/first-visit/offline/`. Stop the local server with Ctrl+C. The driver gallery check compares both application hashes with that visit before the full kit build.

The launch check pauses the map stream, captures the progress indicator and verifies the final application against the manifest. It also flips one byte in each input separately. The tour check waits for each numbered highlight to cover the intended control before proceeding. Phone widths use touch emulation.

The [timing record](../results/web-sweep/map-launch/timing.json) measures navigation through the first animation frame with an enabled dispatch button and the inspection API available. Alternate the previous and current loaders over the same locally served files, disabling the HTTP cache and opening a fresh 1440 × 900 context for each load. Keep the map, attachments and final application hashes identical. Performance depends on the browser and machine.

The launcher fetches the attachments alongside the map. It temporarily separates the unchanged embedded archive while applying text edits and restores it for each application hash and the final document. Preserve the dated template for historical exports. The shared viewer in `scripts/judge_shared_pages.py` serves six secondary studies. The turn study restores entirely from its own compressed bytes. Staging caps the new traffic stop at the number of bytes saved after accounting for the turn wrapper. Rebuild changed transport files with `python -m scripts.stage_judge_site --register-shared-pages` after rebuilding signed bundles and checking the underlying applications.

## Reproduce the two-truck comparison

Open **Off-center pallet** on the [map](https://jeerun.github.io/loadwise-rover/) or use [the direct link](https://jeerun.github.io/loadwise-rover/?pickup=offset). The original offline [study](../submission/Twin-Mobile-Pick.html?case=offset) includes the Isaac still, measured plan, graph and packet journal. The staged map adds the 3D replay on demand. Choose **3D replay → Truck B** and toggle the two cases. The same sample index selects a different trial. Select **Isaac still** to return to its recorded shutter.

From the repository root run these checks, substituting the local Python and Chrome executable paths for `PYTHON` and `CHROME`.

```text
python -m gazebo_bridge.check_twin_mobile_pick --check
python -m operator_ui.export_twin_mobile_pick --check
python -m isaac_bridge.capture_twin_mobile_pick --check
python -m scripts.stage_judge_site
node operator_ui/check_pickup_shortcut.mjs PYTHON CHROME build/judge-online/dist build/pickup-check
```

The last command uses a local server. Append the public root URL to check a matching deployment. It compares 120,000 link transforms with both archives and checks actual browser samples, same-time switching, packet text, graph navigation, fallback on corrupted pose data and return to the original shift.

`operator_ui/pickup_motion.py` reads the two archived SDFs, poses and camera receipts. It packs XYZ and XYZW at a scale of 4000 into signed 16-bit planes, delta codes each plane and gzips the result. Quaternions are normalized on display. The mesh finish and contact shadows are visual. All link poses, including independent pallets, come from Gazebo. QNX commands come from the trial journal. [Original recordings and limits](../results/endurance-v2/twin-mobile-pick/README.md)

After visual edits run `python -m operator_ui.paired_optics_build --pickup-scene --build ESBUILD` with esbuild 0.25.12. For map integration use `--workspace` and `--workspace-style` in separate calls. Then run `python -m scripts.stage_judge_site --register-shared-pages` in a clean staging directory and repeat the checks above. The shared Shipping Forklift and Factory Square members use libdeflate-gzip level 12 with gzip OS byte 255. Normal staging reuses their committed encodings and verifies the exact decompressed bytes.

## Check the dispatch map

Use **Expand map** to see vehicle cameras, the arrival estimate and recorded QNX replies. The map arrows follow the admitted route segments. The colored rings follow the actual browser positions through turns. Choose Forklift 01 and press **Stop**. Its ring turns amber. Watch the other vehicle continue, then press **Resume**.

Run `python -m scripts.stage_judge_site`, then `node operator_ui/check_survey_desk.mjs PYTHON CHROME` from the repository root. Replace the last two arguments with the executable paths. The check writes map and camera captures and timed poses to `build/survey-desk`. To check the public deployment, append `build/judge-online/dist build/survey-live https://jeerun.github.io/loadwise-rover/`.

The 3D desk and floor finishes are optical only. Rebuild edits to `fleet_factory_finish.js` and `fleet_dock_surfaces.js` with esbuild 0.25.12 before staging. Run `python -m operator_ui.paired_optics_build --factory-equipment --build ESBUILD` and repeat with `--dock-surfaces`. If a changed asset alters the embedded loader integrity, regenerate its transport with `python -m scripts.stage_judge_site --register-shared-pages`, review the generated diff, then stage again normally.

## Draft a group of orders

On the public map, **AI dispatch** drafts several orders from one English sentence. Try “Send a 33 kg pallet to Shipping F and another to Packing D.” Select **Preview on map** to see the assignments, then confirm the group or edit your request. The intent classifier runs locally. The scheduler matches available vehicles to the factory catalogue and recorded QNX admissions, and checks them again on confirmation. A presenter using the live QNX bridge can issue individual orders through the standard form.

**Local AI** runs in the visitor's browser as soon as the dispatch tools have loaded. For a first visit, select **Two pallets** and preview the routes. On a phone, **See map pins** takes you to the vehicles and **Review 2 orders** brings you back to confirmation.

For a judge preview, open **AI dispatch → AI settings → Team API**. Enter “Send FL1 to Shipping F and FL2 to Packing D” and select **Preview on map**. The team covers the model call until March 12, 2027 at 08:22:09 UTC. Review both destinations and choose **Confirm 2 orders** to send them to the scheduler. Confirmation uses the existing draft.

**My API key** displays the receiving Cloudflare Worker and a masked field. The visitor's project pays for each preview. Switching modes, closing the settings or submitting a preview clears the field. After the team window closes, **Local AI** and **My API key** remain available. [Service setup and checks](../dispatch_api/README.md)

The numbered pins pair each vehicle with its receiver. The preview draws that route's recorded waypoints. Editing or cancelling clears the group. An occupied receiver, an incompatible load or a vehicle that becomes busy can prevent confirmation.

Run `node operator_ui/check_dispatch_language.mjs` for English requests and `node operator_ui/check_fleet_batch.mjs PYTHON` for scheduler and inventory checks. After changing the composer JavaScript, rebuild it with `python -m operator_ui.paired_optics_build --fleet-dispatch --build ESBUILD` using esbuild 0.25.12. Stage the site with `python -m scripts.stage_judge_site`, then run `node operator_ui/check_dispatch_composer.mjs PYTHON CHROME build/judge-online/dist build/dispatch-check` from the repository root to exercise the public entrance with desktop and touch input.

On the map, each moving vehicle keeps its corner camera in the same place while other vehicles start or finish their trips. Select a tile to follow that vehicle with its ETA and recorded QNX reply. On a phone, expand the map to see the tiles. [Matched mouse and touch captures](../results/endurance-review/factory-square/camera-targets/)

In a vehicle camera, select **ETA & QNX → Track → In transit**. Send one loaded pallet to Shipping and a second to Packing. Try stopping Forklift 01 as it leaves. An operator hold and a wait for route clearance have distinct labels. Select a row for its recorded route admission. Resume the manually stopped vehicle to let the browser scheduler continue when the path clears.

Run `node operator_ui/check_dispatch_glance.mjs --check results/endurance-review/factory-square/dispatch-glance/monitor` and `node operator_ui/check_cab_strip.mjs --check results/endurance-review/factory-square/dispatch-glance/camera` to verify the paired browser captures. For a new capture, pass the Python executable, Chrome executable, absolute staged site directory, `candidate`, a fresh output directory, the absolute `operator_ui` directory and the absolute `operator_ui/serve_camera_stage.py` path to each checker. The operator stylesheet, floor stylesheet and opening mark use the existing pinned esbuild. Rebuild a changed source using `python -m operator_ui.paired_optics_build --operator-style --build PATH_TO_ESBUILD` (use `--map-style` or `--header-ident` for the other two). Register the updated presentation with `python -m scripts.stage_judge_site --register-shared-pages` and verify using `--check`.

The public map introduces the LoadWise mark on the first visit in a tab. Dispatch is available during the reveal. The reduced-motion preference shows the finished mark immediately. **Evidence → Replay opening** opens the longer entrance in its own tab.

Moving vehicles leave two short tracks on the overhead map. Select a vehicle camera and press **Track vehicle** to watch the same trip from outside. The switch keeps the order, simulation clock, stop control and telemetry in view. Select it again to return to the cab.

To rebuild the camera lighting and observer switch, use `python -m operator_ui.paired_optics_build --fleet-lenses --build PATH_TO_ESBUILD`. The mirror code is in the `--drive` bundle. After editing a registered attachment, run `python -m scripts.stage_judge_site --register-shared-pages`. Serve the staged directory and run `node operator_ui/check_fleet_header_ident.mjs PYTHON CHROME LOOPBACK_URL`, `check_fleet_map_motion.mjs` and `check_fleet_tracking_view.mjs` with the same arguments.

For the live lenses, build the judge site with `python -m scripts.stage_judge_site --out build/judge-online/dist`, serve the directory over HTTP, and open `submission/Fleet-Orders.html?drive=curves`. On a phone, select a vehicle and tap **Front camera** on the map. The button names the vehicle it will open. Tap the **Map** thumbnail to return to the same shift. To compare moving vehicles, choose **Expand map** first and open a preview. The vehicle position, camera and local forklift brake use the same browser shift clock. Route authorizations come from the recorded QNX trials.

### Check the map with two moving forklifts

The enhanced map places the cable marker, destinations and vehicles around the camera tiles and brake control. The rail label takes the next free position. Leader lines keep displaced labels tied to their original map coordinates.

Use esbuild 0.25.12 for both bundles. Refresh the two gallery records and the first visit using the procedure above when the signed inputs change.

```text
python -m operator_ui.paired_optics_build --workspace --build PATH_TO_ESBUILD
python -m operator_ui.paired_optics_build --operator-style --build PATH_TO_ESBUILD
python -m scripts.stage_judge_site --register-shared-pages
python -m scripts.stage_judge_site --check
```

Serve the stage at the loopback address above, then run the touch recorder in a fresh folder.

```text
node operator_ui/check_touch_lenses.mjs PYTHON CHROME http://127.0.0.1:8834/ build/touch-map
node operator_ui/check_touch_lenses.mjs --check build/touch-map
```

The recorder opens all five cameras. It checks which element receives a tap at each control's center, tests for overlapping rectangles and detects floating trip labels that could hide a neighbouring station. With forklifts 01 and 02 driving to Shipping F and Packing D, it resizes to 320 × 640, 390 × 844 and 844 × 390. It taps Stop and Resume for 02, verifies that 01 keeps moving and checks both order IDs. Chrome emulates touch input. The recorder uses the browser simulation without a guest or an AI API.

After editing the touch shortcut or the Packing floor camera JavaScript, rebuild their shared file with `python -m operator_ui.paired_optics_build --map-cameras --build PATH_TO_ESBUILD` using esbuild 0.25.12. Verify the bundle with `--map-cameras --check`. To repeat both phone entry paths in Chrome touch emulation, run `node operator_ui/check_touch_lenses.mjs PYTHON CHROME LOOPBACK_URL OUTPUT_FOLDER` against a staged site. `node operator_ui/check_touch_lenses.mjs --check` verifies the saved camera checks.

The optional **Evidence → Recorded front cameras · twin pickup** entry opens the two Isaac films from the registered pickup trial. Its playback clock controls that recording.

Run `python -m isaac_bridge.capture_twin_front --check` to verify both media hashes, camera transforms and recorded command joins without a GPU. Add `--ffmpeg PATH_TO_FFMPEG` for a full decode with FFprobe beside FFmpeg. To regenerate, use the Isaac Sim Python launcher with `-m isaac_bridge.capture_twin_front --ffmpeg PATH_TO_FFMPEG --out build/new-front-capture` and a fresh output directory. The source is the archived aligned pickup trial. [Camera generator](../isaac_bridge/capture_twin_front.py) · [Shutter receipt](../results/endurance-review/twin-mobile-pick/rtx-front/camera.json)

For interactive forklift stops, run `node operator_ui/check_forklift_operator_stop.mjs PYTHON`. With the judge site served, repeat the browser test using `node operator_ui/check_operator_stop.mjs PYTHON CHROME SITE_ROOT`. The model test exercises intersecting routes. The browser test commands each truck from a different view and compares the map pose, wheel rotation and onboard lens while the other truck moves.

To compare the expanded front cameras, serve two local stages of the public desk, one built from `5da74b9453ab4050f5263a296c622f327c56b2e0` and one built from your candidate. In each checkout, run `python -m scripts.stage_judge_site --out build/focus-lens/dist` and serve that directory under `/loadwise-rover/`. From the candidate checkout, run the following commands on the same workstation and browser. Let each capture finish before starting another graphics workload.

```text
node operator_ui/check_focus_lens.mjs PYTHON CHROME BASELINE_ROOT_URL baseline
node operator_ui/check_focus_lens.mjs PYTHON CHROME CANDIDATE_ROOT_URL candidate
node operator_ui/check_focus_lens.mjs --check
```

The public drive edition attaches the camera change to the fleet desk during staging. The factory loader fits the two trucks, pallet labels and room finishes before installing the final lighting. The signed offline application is the comparison source. [Editable camera optics](../operator_ui/static/fleet_focus_lens.js) · [Factory finish attachment](../operator_ui/static/fleet_dispatch_finish.js) · [Matched browser captures](../results/endurance-review/twin-mobile-pick/focus-lens/)

The north Packing D floor camera opens from the **Cable & ramp** pin in the public dispatch map. The pin and plan footprints use the annex survey translated by the packing bank in `sim/factory_square.json`. The viewer loads the existing Packing-Fleet recording on first use and resolves each camera frame to its physical sample. Edit `operator_ui/static/packing_floor_pin.js` for the map and `packing_floor_camera.js` for playback. Stage the site, serve it under the project path, then run `node operator_ui/check_packing_floor_pins.mjs PYTHON CHROME STAGED_ROOT_URL`. Use `--check` to verify the stored receipt and screenshots. [Packing camera check](../results/endurance-review/packing-map/map-camera/)

The public entrance, dispatch tools and two-camera console use a common graphite palette. Edit `operator_ui/static/entry_motion.css` for the opening and `operator_ui/static/fleet_operator_finish.css` for the map and camera desk. The Packing D road study includes its own CSS for file playback. Its reflections come from the registered Shipping F environment probe and its road surface uses the existing concrete scan. Regenerate the reduced textures with `python -m operator_ui.court_materials --bake` only when their optical inputs change. [Texture sources](../assets/factory-optics/README.md)

For the Packing D road crossing, open `submission/Mixed-Traffic.html` directly, or enter through Packing D on the driving map. The browser page includes Three.js and the factory survey. Edit the kinematics in `operator_ui/static/mixed_traffic_model.js`, vehicle and camera geometry in `mixed_traffic_scene.js`, and interaction in `mixed_traffic.js`. Run `python -m operator_ui.export_mixed_traffic` and `node operator_ui/check_mixed_traffic_model.mjs --json`. To reproduce the browser receipt, stage the public site, serve it over HTTP and run `node operator_ui/check_mixed_traffic_browser.mjs PYTHON CHROME STAGED_ROOT`. The script also opens the exported file with network access blocked and switches the camera using emulated touch. [Chrome receipt and captures](../results/endurance-review/factory-square/mixed-traffic/)

The interactive map and vehicle cameras share the Shipping docks, Packing entrance, Outbound cabinets and six receiving berths. Station positions and portal dimensions come from `sim/factory_square.json`. Edit `fleet_factory_architecture.js` for dock equipment, `fleet_floor_atlas.js` for floor finishes and signs, and `fleet_environment.js` for the site setting and whole-map framing. All three live in `operator_ui/static/`. Distant buildings provide visual context outside the dispatch area.

Build the scenery with `python -m operator_ui.paired_optics_build --environment --build PATH_TO_ESBUILD` (esbuild 0.25.12). Stage the Pages directory and serve it under `/loadwise-rover/`. Use `node operator_ui/check_factory_environment.mjs PYTHON CHROME LOOPBACK_URL candidate` to capture the operator map and both lenses. Use `node operator_ui/capture_paired_optics.mjs PYTHON CHROME FFMPEG LOOPBACK_URL --environment` to record the map in motion. Verify the captures with `node operator_ui/check_factory_environment.mjs --check` and `node operator_ui/check_factory_environment_film.mjs --check`. The pre-scenery reference is commit `f41c5c19`. [Source geometry](../sim/factory_square.json) · [Browser comparison](../results/endurance-review/twin-mobile-pick/factory-environment/)

The paired shift adds a tracking camera and industrial finishes to the live Three.js scene. The observer uses the bank boundaries, portal openings and fixed equipment in `sim/factory_square.json` to position its lens. The host builds this optical layout when staging Pages. The underlying signed map and archived physical recordings keep their original geometry. [Tracking camera](../operator_ui/static/paired_tracking.js) · [Yard fittings](../operator_ui/static/paired_scene.js) · [Surface finishes](../operator_ui/static/paired_materials.js)

After editing the camera, fittings or materials, run `python -m operator_ui.paired_optics_build --build PATH_TO_ESBUILD` with esbuild 0.25.12. Commit the edited sources, generated bundle and JSON receipt together. Ordinary staging verifies the registered product with Python alone. [Bundle registration](../operator_ui/static/paired-optics-build.json)

For the current forklift edition, build the motion and floor-reflection bundle with `python -m operator_ui.paired_optics_build --drive --build PATH_TO_ESBUILD`. Run `node operator_ui/check_forklift_turn_model.mjs PYTHON` for wheel steering, clearance, braking and reservations. Stage and serve the site, then run `node operator_ui/check_forklift_turns.mjs PYTHON CHROME LOOPBACK_URL` for synchronized browser trajectories, followed by `node operator_ui/capture_paired_optics.mjs PYTHON CHROME FFMPEG LOOPBACK_URL --turns` with ffprobe alongside ffmpeg. Verify the resulting trace and movie with `node operator_ui/check_forklift_turns.mjs --check`. The earlier camera-only comparison remains under `paired-optics/`. [Drive edition](../operator_ui/forklift_drive_edition.py) · [Moving floor reflections](../operator_ui/static/fleet_bay_light.js) · [Trajectory and film verification](../operator_ui/check_forklift_turns.mjs)

To reproduce the public simulation entrance, run `python -m operator_ui.entry_motion --check`, then `python -m scripts.stage_judge_site --out build/judge-online/dist`. Serve that directory over local HTTP. Open `submission/Run-Forklifts.html` for the interactive pair or `index.html?view=motion` for the synchronized freight replay. The two-truck launcher operates the signed fleet desk through its ordinary form in a same-origin frame. The entry encoder reads the registered Isaac master and ground-freight journal. It can rebuild into an empty directory with `python -m operator_ui.entry_motion --encode PATH_TO_FFMPEG --out build/entry-encode`. [Encoder and frame mapping](../operator_ui/entry_motion.py) · [Interactive launcher](../operator_ui/static/paired_dispatch.js)

The **When does QNX hold a route?** link on the QNX overview opens the shift viewer’s recorded route comparison. Rebuild the pages with `python -m operator_ui.export_qnx_coverage` and `python -m operator_ui.export_shift_review`. Verify the archived survey, native packets and paths using `python -m gazebo_bridge.check_square_dispatch --check --negative`. The two input ages select separate archived replies. [Native acquisition and audit](../results/endurance-v2/square-dispatch/README.md) · [Offline comparison](../submission/Shift-Review.html?view=route-check)

To reproduce the pending-handoff example, run `node operator_ui/check_map_handoffs.mjs PYTHON CHROME --capture-pending FRESH_OUTPUT_DIRECTORY`. The test selects vehicles through the delivery desk, reads both placement controls and downloads the actual shift JSON. Use a new output directory to keep captures separate. The registered example and its capture receipt live in `results/endurance-review/factory-square/usability/pending-handoffs/`. The shift reviewer checks the order histories, recorded route packets and inventory before embedding the example. Imported shift logs provide the order history and stock snapshot; the registered example additionally carries the observed placement-button states. [Review the saved example](../submission/Shift-Review.html?example=awaiting-placement)

**Reproduce a shift review.** The two-truck example uses the exported JSON in `results/endurance-review/factory-square/usability/`; the film example uses the log alongside its MP4 in `first-delivery/` under the same factory. The exporter verifies the example files against their independent receipts and assembles a portable page. Run `python -m operator_ui.export_shift_review --check` and `node operator_ui/check_shift_review.mjs --check`. After editing the review page, regenerate with `python -m operator_ui.export_shift_review` and repeat the keyboard and touch test with `node operator_ui/check_shift_review.mjs PYTHON CHROME STAGED_DIST`. Uploaded logs are inspected on the operator’s device. [Open the offline review](../submission/Shift-Review.html)

Choose **Five robots · Stop and resume** in Shift review or open the [five-order file](../results/web-sweep/route-focus/shift.json) via **Open a saved shift log**. Compare Forklift 01 with 02. Browser operator requests and traffic yields appear at their simulation times. The time between a stop and resume request includes braking. The separate route row links each example to its archived QNX decision. Imported logs report their own values.

The exporter compares the five-robot download with the Chromium and WebKit receipts, checks the original orders against the QNX journal and omits unused load links in the embedded copy. The browser check compares all four parsed examples with their original files. It also checks request markers, repeated stops, invalid sources, trip boundaries and earlier logs. The screenshots in `results/endurance-review/factory-square/usability/shift-review/*-motion.jpg` show a local import.

**Reproduce the first-delivery walkthrough.** The public showroom and the offline factory gallery open `submission/First-Delivery.html`. The film and its original shift log live together in `results/endurance-review/factory-square/first-delivery/`. Run `python -m operator_ui.check_first_delivery_film --check` and `python -m operator_ui.export_first_delivery --check` to verify the existing edition. To record a separate comparison, check out the application revision named in `receipt.json` in a separate directory and use the recorder from this release with that directory as the working directory. Pass absolute paths to the recorder, Python, Chrome, FFmpeg and a fresh output folder. The command is `node PATH_TO_CAPTURE_FIRST_DELIVERY_MJS PYTHON CHROME FFMPEG OUTPUT_DIR`. The fixed application hash identifies the filmed operator desk. The browser supplies delivery motion and placement. QNX supplied the archived route decision.

The desktop **Vehicle cameras** button opens a lens mounted on the selected vehicle. Click the map miniature to return to the same orbit. To inspect a pickup, zoom in at Packing D and orbit until both fork tips clear the overhead beams in the picture. The browser takes each frame from the current vehicle pose. The QNX panel on the public site shows recorded route admissions.

The operator edition installs its lighting in `operator_ui/static/fleet_workshop_lighting.js`. Its main map and onboard lenses share a scene in factory metres with +Z up. The camera dock schedules the single expanded lens at up to 60 Hz. The covered map redraws for its miniature at most five times per second while the simulation continues to update the rigs. Open `submission/Fleet-Orders.html` locally after running `python -m operator_ui.export_fleet_orders`. For new public releases, putting `libdeflate-gzip` on PATH during `--register-shared-pages` enables level-12 gzip compression. Normal builds verify and reuse the stored bytes.

For West contact commissioning, reproduce the original parking failure before changing the steering geometry or controller. Mechanics owns the rolling geometry and fork interface, control owns turning authority and payload registration, and simulation owns solver contact evidence. Visual/UI builds the figure from the same traces. Integration should preserve the separate run identities until a continuous vehicle-to-lift trial exists. [Current contact results, chart and reproduction](../results/endurance-v2/west-dock-interface/README.md)

Mechanics owns the proposed recess in `sim/west_apron_study.py` and the existing-floor alternative in `sim/west_apron_existing.py`. The QNX owner runs the registered PT1 binaries against the pinned guest and the simulation owner verifies the journals and independent clearance check. Visual/UI can regenerate the drawing from those records. Integration should keep dispatch on the original layout until vehicle contact, a supported floor and fork handoff have been demonstrated. [Three-route drawing and speed traces](../results/endurance-v2/west-apron-study/comparison.png) · [Reproduction commands and run identities](../results/endurance-v2/west-apron-study/README.md)

Open `submission/Fleet-Orders.html?workcell=receiving` over HTTP, or open the local HTML and choose **Factory orders → Load cartons on RT1**. Keep both adjacent workcell scripts, `factory-rollers.js` and `factory-freight.js`, for offline use. Choose up to three cartons and deck positions. **Restraint test** lets the operator leave one pallet unsecured, run Production B independently and confirm the restraint. The factory map and receiving drawer share the shift clock, goods and vehicle positions.

Mechanics owns PT1 dimensions and the survey in `sim/shipping_west_route.py`. Control owns the registered PT1 guest executable from `runtime/west_freight.cpp` and the separate station controller. Simulation/evidence owns the finite host axes, packet recordings and auditor. UI owns the two receiving scripts, custody overlays and journal viewer. Integration regenerates the exports below, captures camera receipts against the final map SHA and verifies both the local desk and deployed edition. The native acquisition requires the licensed desktop toolchain and guest. [Inputs, acquisition and original measurements](../results/endurance-v2/west-freight-transfer/README.md)

```powershell
python -m operator_ui.export_freight_orders
python -m operator_ui.export_fleet_orders
python -m operator_ui.export_west_transfer --check
python -m sim.shipping_west_route --check --negative
python -m sim.check_west_route_export --negative   # the same check on any platform (CI on Ubuntu); floats within 1e-9
python -m runtime.check_west_freight --negative
node operator_ui/check_freight_transfer_sequence.mjs
node operator_ui/check_freight_traffic.mjs .venv/Scripts/python.exe "C:/Program Files/Google/Chrome/Application/chrome.exe"
python -m operator_ui.export_roller_commands --check
python -m runtime.check_rail_loading_zones
node operator_ui/check_rail_loading_sequence.mjs
node operator_ui/check_factory_freight_orders.mjs .venv/Scripts/python.exe "C:/Program Files/Google/Chrome/Application/chrome.exe"
```

The **Factory orders** panel uses the existing fleet clock. The shelf catalog joins the surveyed supports to their stock and the Shipping F workcell. The conveyor consumes a placed fleet receipt once its own queue accepts it. The rail panel reads the commissioning record already held by the map. Each 120 kg virtual consignment may occupy one captive position and the displayed map follows that manifest. The export includes the consignments, their positions, restraints, static checks, conveyor receipts and saved shelf requests. [Integration](../operator_ui/static/factory_controls.js) · [Shelf definitions](../operator_ui/factory_shelf_catalog.py) · [Conveyor evidence adapter](../operator_ui/factory_conveyor_control.py) · [Rail stowage and interlocks](../operator_ui/static/factory_rail_control.js)

Run `python -m operator_ui.export_factory_square --fleet --check`, `python -m operator_ui.export_fleet_orders` and `python -m operator_ui.export_fleet_orders --check` from the project root. Run `node operator_ui/check_factory_workcells.mjs PYTHON CHROME` for the integrated placement test and `node operator_ui/check_factory_rail_control.mjs PYTHON CHROME` for manifest and travel interlocks. Supply full paths to the project Python and Chromium executables. The four surface photographs use original project frames. Run `python -m operator_ui.workcell_photos --check` to verify them or omit `--check` to rebuild with FFmpeg.

The optional pickup film uses two registered frames of the same 7.20 s instant and a trace of pallet travel. Generate it with `python -m scripts.paired_pickup_film` using Pillow and FFmpeg, then run `python -m scripts.paired_pickup_film --check`. The offline comparison is `submission/Twin-Mobile-Pick.html?case=offset` when served locally. The public entrance routes directly to the fleet map. The separate showroom and its optional film are assembled by `python -m scripts.stage_judge_site`. [Source footage and run identities](../results/endurance-review/twin-mobile-pick/film.json)

The Shipping F shift inventory is keyed by permanent carton ID. Edit the contents and packed net mass in `sim/shipping_f_cartons.json`. Each record represents one carton at shift start and stays with that carton across bays, stands and the forks. The bare pallet weighs 4 kg in the archived physical setup. The browser estimates loaded ascent using an assumed 25 W mechanical power budget, the 6 kg forks and the gross load. These times belong to the browser shift. The archived QNX pickups all used a 12 kg carton. [Carton register](../sim/shipping_f_cartons.json) · [Recorded loaded-turn measurements and limits](../results/endurance-v2/shipping-loaded-turn/README.md)

The Shipping F **Rack map** operates on the 30 surveyed addresses, plus two staging stands and one local reach truck. Desktop operators can click a carton mesh. In the 2D floor plan a tap selects the bay on the current tier. The rack face supports keyboard selection and touch. **Save shift log** includes rack reservations, carton identities, completion times and ending inventory in `rack_workcell`. The site loads the existing high-detail reach-truck mesh when the workcell opens. Keep the offline kit's `results` and `submission` directories alongside each other. [Open an exact bay](https://jeerun.github.io/loadwise-rover/submission/Fleet-Orders.html?rack=F-N2-L3-B5)

The unit and integration gates are `node operator_ui/check_rack_slot_orders.mjs` and `node operator_ui/check_rack_slot_desk.mjs PYTHON CHROME`. The UI owner rebuilds with `python -m operator_ui.export_fleet_orders`. The alternating pick and put-away operations use the browser shift clock and retain ownership of a carton throughout the move. The browser approximates transverse aisle travel with the truck facing the rack. Each address also links to its independent QNX/Gazebo pickup. Those recordings cover straight pickup and set-down on a receiver. [Physical test plan](../results/endurance-v2/shipping-pallet-matrix/plan.json) · [Shift model](../operator_ui/static/rack_slot_orders.js)

Open the [guided public control room](https://jeerun.github.io/loadwise-rover/?tour=1), or choose **Take a tour** on the factory map. Next and Back move the highlight between the box finder, dispatch, front cameras, ETA and QNX monitor, forklift brake and recorded QNX evidence. **Show control** moves keyboard focus to the highlighted control. Dispatch and braking require an explicit operator action. Opening the QNX proof from a running shift keeps its orders available when returning to the map. A direct bookmark into the proof opens a fresh map when there is no existing shift to restore.

The standalone `submission/Fleet-Orders.html` keeps its earlier two-forklift walkthrough. On the public site the Evidence menu links to the freight replay at `?view=motion`. The optional timed preview is at `?intro=replay`. The operator screen and ETAs follow the browser shift. The paired pickup viewer at `submission/Twin-Mobile-Pick.html` uses recorded native replies in two independently advanced Gazebo runs. [Trial setup, mass and scope](../results/endurance-v2/twin-forklift/README.md)

After staging the site, exercise the tour with `node operator_ui/check_shift_tour.mjs PYTHON CHROME build/judge-online/dist`. Exercise a running order across a proof visit with `node operator_ui/check_fleet_proof_return.mjs PYTHON CHROME build/judge-online/dist`. Both commands take the workstation's Python and Chrome executable paths.

The simulation owner maintains `gazebo_bridge/twin_mobile_world.py`, its trial plan and independent audit. The control owner builds `runtime/twin_mobile_pick.cpp` for the registered worlds. The optics owner runs `isaac_bridge.capture_twin_mobile_pick` on the workstation and checks both shutters. The UI owner rebuilds the replay with `python -m operator_ui.export_twin_mobile_pick`. Integration verifies the archived sources with the same exporter’s `--check`, plus `python -m gazebo_bridge.check_twin_mobile_pick --check`, `python -m runtime.replay_twin_mobile` after the host build, and `python -m isaac_bridge.capture_twin_mobile_pick --check`. [Paired trial reproduction](../results/endurance-v2/twin-mobile-pick/README.md)

The current offline practice drive is `submission/Fleet-Orders.html#drive`. The UI owner edits `operator_ui/static/square_pilot.js` and `square_drive_follow.js`, then runs `python -m operator_ui.export_fleet_orders`. The stage builder installs the same driver in the public factory planner and fleet maps. `operator_ui/practice_edition.py` verifies the original driver before replacing it. The filmed HTML, camera plates, route journal and measured geometry retain their original identities. Use `node operator_ui/check_practice_visibility.mjs --check` to verify the former failure and the current local and hosted desktop and portrait receipts. [Practice browser captures](../results/endurance-review/factory-square/practice-visibility/)

Run these commands from the repository root to capture the current driver on the Windows presenter workstation. The first visit uses the standalone file. The second checks the deployed release, including direct front and rear camera links. Integration can use `--check-offline` before deployment. The capture uses Chrome on the workstation GPU and emulates touch in the portrait viewport. For an online recording, give the deployment a new release folder; replace `<release-id>` with the release being checked. [Register online receipts](../results/endurance-review/factory-square/online/README.md)

```powershell
node operator_ui/check_practice_visibility.mjs .venv/Scripts/python.exe "C:/Program Files/Google/Chrome/Application/chrome.exe"
node operator_ui/check_practice_visibility.mjs .venv/Scripts/python.exe "C:/Program Files/Google/Chrome/Application/chrome.exe" "https://jeerun.github.io/loadwise-rover/submission/Fleet-Orders.html" "results/endurance-review/factory-square/online/releases/<release-id>/practice-visibility"
```

The **At the wheel** spread uses three full-resolution Isaac photographs at Shipping F tick 528 and two browser camera captures from a stopped E–F practice trip. The landing requests small previews and opens each original on demand. Run the following from the checkout on the presenter workstation. The first command uses the registered square optical scene and the Isaac installation. The remaining commands use Chrome, the project Python and the existing FFmpeg installation. The portable verification reads the selected camera records and the delivered JPEGs. [Source and photo hashes](../results/endurance-review/factory-square/driver-gallery/photographs.json)

```powershell
& "$env:USERPROFILE/isaac62/python.bat" -m isaac_bridge.capture_driver_gallery
node operator_ui/capture_driver_gallery.mjs .venv/Scripts/python.exe "C:/Program Files/Google/Chrome/Application/chrome.exe" build/driver-gallery/playable --gate
.venv/Scripts/python.exe -m scripts.driver_photographs
```

On a fresh checkout, the square scene can be regenerated from the original factory page at commit `7884e8ce69277d80778784958ae3f67b29f3e482`. The following Windows commands reproduce the 12,967,653-byte scene with SHA-256 `9aeeffd91e26e44e1cb07c6f04f9284b4627cbc36fa61227362a3672c712d8df`.

```powershell
New-Item -ItemType Directory -Force build/driver-gallery/optical-source | Out-Null
git show --output=build/driver-gallery/optical-source/Factory-Square.html 7884e8ce69277d80778784958ae3f67b29f3e482:submission/Factory-Square.html
node isaac_bridge/export_square_factory_stage.mjs .venv/Scripts/python.exe "C:/Program Files/Google/Chrome/Application/chrome.exe" build/driver-gallery/optical-source/Factory-Square.html build/driver-gallery/optical-source/rebuilt.json.gz
& "$env:USERPROFILE/isaac62/python.bat" -m isaac_bridge.capture_driver_gallery --scene build/driver-gallery/optical-source/rebuilt.json.gz
```

Before sending a delivery, select **Pickup** or **Receiver** below the destination field to inspect that section of the factory. The mint circle marks the departure station, and the orange square marks the destination. **Fit map** returns to the whole factory. **Send delivery** submits the order.

On desktop, select a moving vehicle’s camera preview to follow it. In the strip below the image, select another vehicle or use the **Map** thumbnail to return to the same part of the factory. The images and ETA traces follow the browser shift clock. [Watch the December 3 camera walkthrough from PR 64](../results/endurance-review/factory-square/usability/cameras/desktop-fleet-cameras.mp4)

Use the selector in **ETA & QNX** to follow the map selection or the front camera, pin one vehicle by name, or show **All moving**. Each moving vehicle has its own arrival estimate, recent trace and route decision. Selecting a telemetry source leaves dispatch assignments intact. **Expand map** opens the larger chart and the **QNX wire log**. Each exchange identifies the order and vehicle and displays the host request and QNX response as recorded. On the public site those packets come from the registered guest run. A new line appears when there is another route exchange.

For the operator desk, the UI owner edits `operator_ui/static/pallet_orders.js` and `pallet_orders.css` and runs `python -m operator_ui.export_fleet_orders`. The edition shares fleet simulation, cargo definitions and native route records with the filmed desk. Integration runs `node operator_ui/check_pallet_quick.mjs --check` and stages the online build with `python -m scripts.stage_judge_site`. [Operator desk](../submission/Fleet-Orders.html)

When a loaded vehicle reaches its receiver, look for **handoffs** beside the ETA display. In the expanded map or a front camera, each row names the vehicle, order and receiver. Press its placement button when the receiver is ready. An occupied receiver keeps its own button disabled. You can place another ready order first. The count remains visible when telemetry is collapsed. QNX evidence describes route admission. The browser records arrival, the operator's placement request and completion as separate events.

The handoff list reads the fleet snapshot in `pallet_orders.js`. Each action addresses its own vehicle and order. `operator_ui/static/fleet_shift_log.js` builds the downloadable log from one snapshot. It preserves the guest's route sequence and run ID alongside the browser's event times and receiver inventory. Run `node operator_ui/check_pallet_quick.mjs PYTHON CHROME` with the actual executable paths to dispatch two forklifts, exercise both unloading orders and read the files Chrome downloaded. Run `node operator_ui/check_map_workspace.mjs PYTHON CHROME` to check the tour, keyboard focus and expanded map with an order in progress. Pass a staged loopback URL as the third argument to exercise the public loader. For the signed offline screenshots, supply the offline HTML as the third argument and results/endurance-review/factory-square/usability/telemetry as the fourth. Run the workspace check with --check to verify the saved images and source route. Use the same Python and Chrome paths with node operator_ui/check_map_navigation.mjs to check zoom anchoring and drag versus tap.

Tap a vehicle on the map to follow its current order. The ETA trace shows the last 12 simulation seconds. At the receiver, the panel shows when the vehicle arrived and whether the load is still aboard, being placed or already delivered. A Scout visit finishes on arrival. [Desktop capture](../results/endurance-review/factory-square/usability/telemetry/desktop.jpg) · [Phone viewport](../results/endurance-review/factory-square/usability/telemetry/phone.jpg)

Expand **QNX · This vehicle** for its route admission or hold. Choose **Whole fleet** to inspect recent decisions from other vehicles. On an admitted route, the inspector shows the minimum modeled side clearance and, when recorded, the required margin on each side. QNX decision time and host round-trip time are measurements from the individual request. **Native exchange** opens the original host request and QNX reply. On the public and offline maps, the page verifies its embedded journal against its SHA-256 and matches the run, sequence, route and decision. A connected local presenter uses the request and reply from that live order. **Save shift log** retains the decision evidence beside the browser's delivery events. Run `node operator_ui/check_fleet_route_exchange.mjs` to verify the recorded exchanges. [Desktop order inspection](../results/endurance-review/factory-square/usability/telemetry/desktop-orders.jpg) · [Phone order inspection](../results/endurance-review/factory-square/usability/telemetry/phone-orders.jpg)

Drag with one finger or the left mouse button to move the floor. Pinch or scroll over a bay to zoom there. The zoom buttons operate from the center. On a focused map, use the arrow keys to pan, plus or minus to zoom and Home to fit the factory. Shift-drag rotates the 3D view.

The map's **ETA & QNX** panel plots the selected vehicle's scheduled time to the bay over the last 12 simulation seconds. An unscheduled vehicle has no ETA. **QNX routes** reads the fleet-wide dispatch journal, including the vehicle, decision, sequence and source run. GitHub Pages uses recorded replies. With the existing presenter bridge running locally, open `http://127.0.0.1:8765/Fleet-Orders.html` for the same panel with native replies. [Presenter bridge setup](../results/endurance-v2/square-dispatch-live/README.md)

The online edition downloads the existing factory scene and the new controls separately. `scripts/judge_fleet_orders.py` builds the loader. Its manifest records both the download hash and the hash of the assembled offline page. After publishing, use `node operator_ui/check_pallet_quick.mjs --check-public` to verify the archived public browser run. [Browser checks and screenshots](../results/endurance-review/factory-square/usability/)

The judge landing and delivery map share their palette in `operator_ui/static/fleet_brand.css` and their first-visit logo in `operator_ui/static/loadwise_ident.html`. The opening uses a side elevation of the cargo carrier and its scissor lift. It yields to input and honors reduced motion. Use **Replay logo animation** in the gallery footer to revisit it.

The moving front and rear cameras share a surveyed set of optical samples. The rendering owner uses the original square stage reconstruction above and runs the first command below on the Isaac workstation. The UI owner edits `operator_ui/static/square_onboard_optics.js` for runtime projection and visibility. Integration rebuilds the operator HTML after changing the optical registration or either driver script. Keep `results/endurance-review/factory-square/onboard-optics/` beside the submission tree for local-file driving. The hosted driver requests the photographs and depths directly. The recorded physics pages retain their original geometry and images.

```powershell
& "$env:USERPROFILE/isaac62/python.bat" -m isaac_bridge.capture_onboard_optics
.venv/Scripts/python.exe -m isaac_bridge.capture_onboard_optics --check
.venv/Scripts/python.exe -m operator_ui.export_fleet_orders
node operator_ui/check_onboard_motion.mjs .venv/Scripts/python.exe "C:/Program Files/Google/Chrome/Application/chrome.exe" submission/Fleet-Orders.html build/onboard-release/motion --gallery-clip
.venv/Scripts/python.exe -m scripts.driver_photographs --check
```

The driving browser check interrupts the nearest camera and floor image requests, restores them while the vehicle is stationary, and verifies that both return without a reload. It also denies WebGL context creation, opens the drive shortcut, reads the recorded film metadata and dispatches two forklifts on the 2D plan. To audit camera geometry separately, run `isaac_bridge.capture_onboard_optics --check --parallax` as a Python module in the Isaac environment, which includes NumPy. The ordinary registration check uses the project Python.

For the Shipping F turn, mechanics owns the donor-to-pad geometry in `gazebo_bridge/shipping_loaded_turn_world.py`. Control owns the world-registered guest in `runtime/shipping_loaded_turn.cpp`. Simulation owns acquisition and the independent wheel-wrench and free-load audit. Visual/UI owns the force and mast chart. Integration owns the case records and the replay commands. Start with the [registered inputs and reproduction steps](../results/endurance-v2/shipping-loaded-turn/README.md).

Open the [Shipping F turn evidence desk](../submission/Shipping-Turn-Evidence.html) to compare inside wheel loads, inspect the recorded QNX lowering command and scrub the rear tire's braking gap. The source drawer pairs the three November 27 host-direct physics repetitions with their archived runs. To reproduce the desk, follow the commands for `operator_ui.shipping_turn_evidence`, `operator_ui.export_shipping_turn_evidence` and `operator_ui/check_shipping_turn_evidence.mjs`. [Run IDs, physical results and reproduction commands](../results/endurance-v2/shipping-loaded-turn/README.md#fresh-gazebo-repetitions-on-november-27)

For the complete stock installation, mechanics owns the versioned matrix plan, SDF and assembled inertia. Control owns the SDF-bound native executable and its finite command law. Simulation owns separately initialized Gazebo acquisitions and independent contact checks. Visual/UI owns link-local truck meshes, registered shutters and the shelf inspector. Integration owns the fleet-map entry, release hashes, Chrome tests and film assembly. The five areas share the recorded slot, run ID and world digest. [Mechanics and runs](../results/endurance-v2/shipping-pallet-matrix/) · [Camera source](../isaac_bridge/capture_pallet_rack.py) · [Film recipe](../scripts/capture_dispatch_edit.py)

For a new shipping address, mechanics owns the original rack survey in `sim/shipping_f.json` and versions the local workcell and any fixture relocation in `gazebo_bridge/shipping_pallet_world.py`. Control owns the world-bound native model and command law in `runtime/shipping_pallet.py` and `.cpp`. Simulation owns the registered acceptance criteria, Gazebo acquisition, independent contact audit and finer-step comparison. Visual/UI owns the registered camera, shelf-label selection and measured pocket diagram. Integration owns the offline viewer, media checks, browser receipts and publication manifest. Add a new trial directory when the shelf, route or pallet changes. [B4 run and commands](../results/endurance-v2/shipping-pallet-pick/README.md) · [B1/B5 run and commands](../results/endurance-v2/shipping-mobile-pick/README.md)

For Shipping F carton retrieval, mechanics owns the open-slot fixtures, free carton and two-axis geometry in `gazebo_bridge/shipping_pick_world.py` and `results/endurance-v2/shipping-pick/plan.json`. Control owns `runtime/shipping_pick.cpp` and the world-bound builds. Simulation owns acquisition and the independent contact audit under `gazebo_bridge/*shipping_pick*`. The visual team uses the native trial poses for the optical capture and replay. Integration verifies the archive and browser selection before updating the public study. After building the current host controller, `python -m runtime.replay_shipping_pick` compares its responses with both archived native traces. [Detailed reproduction](../results/endurance-v2/shipping-pick/README.md)

For a change to a QNX responsibility or its evidence, update `operator_ui/qnx_coverage.py` with the guest decision, the host's role and the recorded outcome. Rebuild the offline index with `python -m operator_ui.export_qnx_coverage` and verify it with `python -m operator_ui.export_qnx_coverage --check`. Keep experiments with separate world clocks identifiable. [QNX coverage](../submission/QNX-Coverage.html)

To change the dispatch screen, edit `operator_ui/static/fleet_entry.html` and `fleet_entry.css`. Vehicle selection, the map readout and order transitions share the scheduler in `square_fleet_dispatch.js`. Rebuild with `python -m operator_ui.export_factory_square --fleet`, then run `node operator_ui/check_fleet_operations.mjs PYTHON CHROME` with local executable paths. The check opens the page, dispatches jobs through the real controls and saves desktop and touch-emulated screenshots. [Browser evidence](../results/endurance-review/factory-square/fleet-operations/)

For concurrent lifting, mechanics owns the registered two-bay layout and payloads in `gazebo_bridge/twin_forklift_world.py`. Control/QNX owns `runtime/twin_forklift.cpp` and the world-bound binary. Simulation/evidence owns the shared-clock acquisition and independent contact audit in `gazebo_bridge/*twin_forklift*`. Visual/UI owns the fleet scheduler and the synchronized two-bay chart under `operator_ui/`. Integration owns the two editions, browser receipts and public package. Rebuild the active offline map with `python -m operator_ui.export_factory_square --fleet`; the historical floor keeps its original dispatcher for its recorded studies. [Shift controls](JUDGE_DRIVE.md) · [Physical run instructions](../results/endurance-v2/twin-forklift/README.md)

For the E–F freight camera, Visual/UI edits the shared vehicle, fork and pallet meshes in `operator_ui/static/ground_freight_mesh.js`. Simulation/evidence pairs the resulting transforms with native samples in `isaac_bridge/export_ground_freight_stage.mjs`. Rebuild the four photographs and the moving camera with `isaac_bridge/capture_ground_freight.py` after an appearance change. Integration verifies the decoded browser frame and QNX command on the local and published desks using `operator_ui/check_ground_camera.mjs`. [Optical build and evidence](../results/endurance-review/factory-square/ground-optics/)

For E–F ground freight, mechanics owns the pallet orientation, pockets and swept footprint in `sim/ground_freight.*`. Control/QNX owns the native admission, speed command and release in `runtime/ground_freight.cpp`. Simulation/evidence owns the finite route model and native-wire audit in `runtime/ground_freight.py` and `runtime/check_ground_freight.py`. Visual/UI owns the two projections under `operator_ui/static/ground_freight*`. Integration regenerates and checks `submission/Ground-Freight.html`, validates its browser receipts and publishes the same signed stage. A changed physical layout requires a new run identity. [Reproduction and evidence](../results/endurance-v2/ground-freight/README.md)

For Fleet dispatch, mechanics owns vehicle envelopes and receiving heights. The evidence owner checks the source worlds and contact receipts used by `operator_ui/square_fleet_cargo.py`. Control owns the native route request and guest reply. The browser team owns job selection, traffic reservations and the automatic or joystick-driven E–F practice trip. Integration checks the multi-unit shift with a fresh guest session on the presenter and with the recorded route journal on the public site. [Operator workflow](JUDGE_DRIVE.md) · [Route and presenter evidence](../results/endurance-review/factory-square/browser/live.json)

For driving-camera changes, visual/UI owns the RTX camera and depth captures in `isaac_bridge/capture_square_drive_plates.py` and the dynamic mesh rendering in `operator_ui/static/square_drive_camera.js`. Simulation/evidence verifies the mapping between the recorded vehicle links and each removed mesh. Integration checks the real-input crossing and the public, anonymous release. Run the camera registration and commissioning checks before issuing a new build. [Driving workflow](JUDGE_DRIVE.md)

For the judge build, model/mechanics maintains the carrier geometry in `sim/endurance-v2.json`. The control reviewer maintains `runtime/square_dispatch.cpp` and the presenter-only native session. Simulation/evidence maintains the immutable floor survey and gate poses. Visual/UI owns the shared square scene and browser driving controls. Integration owns the public file list, tests the public link without signing in and checks that every route or photograph opens from it. [Local judging entry](../submission/Factory-Photographs.html) · [Browser input verification](../operator_ui/check_square_pilot.mjs)

For the square factory, mechanics owns the metric survey, equipment envelopes, doorways and static clearance world. Control owns the route service compiled for the QNX guest. Simulation owns the two Gazebo gauge trials and re-derives every route. Visual owns the two layouts, selectable equipment and registered RTX captures. Integration owns the map ID, portable checks and package entry. Changing a doorway or lane requires a new survey ID and fresh guest records. [Layout and handoff](../results/endurance-v2/square-layout/README.md)

For Shipping F, the mechanics reviewer owns `sim/shipping_f.json` and the door model. The QNX reviewer owns `runtime/shipping_door.cpp` and the model registration in its build. The simulation reviewer traces the contact packets, finite wheel efforts and the failed approach. The visual reviewer binds the web and RTX views to the recorded links. The integration reviewer checks that the two clocks, source hashes and packaged map point to the same runs. [Engineering trials and reproduction](../results/endurance-v2/shipping-door/README.md)

For the mobile battery demonstration, inspect the exact moment the replacement contacts both the tray and backstop. Next select the wrong-ID trial and compare the physically seated pack with the QNX refusal. Reproduce the mechanics with `python -m gazebo_bridge.check_mobile_battery --check --negative` and the two native controllers with `python -m runtime.check_mobile_battery_qnx --check --negative`. [Drive-in battery exchange](../results/endurance-v2/mobile-battery/README.md)

Open **Factory dispatch → Three factory vehicles** to inspect the shared apron. **Measured plan** lets you select the truck, carrier or Scout and follow its original recorded study. **Plan a destination** opens the full factory map. A proposed destination and a measured vehicle trajectory have separate evidentiary status. [Factory photographs and replay](../submission/Mixed-Floor.html) · [3D destination planner](../submission/Mixed-Floor-3D.html)

For a change to this desk, check the archived physical record with `python -m gazebo_bridge.mixed_floor_check --check --negative`. The outfeed and shipping arrivals have their own raw pose files and native replies. Check those runs and the retained failed shipping attempt with `python -m gazebo_bridge.outbound_dispatch_check --check --negative`. [Outbound dispatch results](../results/endurance-v2/outbound-dispatch/report.json)

Rebuild the two pages with `python operator_ui/export_mixed_floor.py` and `python operator_ui/export_mixed_orbit.py`. Run either exporter with `--check` to compare with its shipped HTML. Use `node operator_ui/check_mixed_floor.mjs --check` and `node operator_ui/check_mixed_orbit.mjs --check` to verify the saved browser receipts before release.

Open the [factory control room](../submission/index.html#control-room) and the [industrial pickup](../submission/Industrial-Scout.html). Mechanics owns the versioned Scout geometry and passive coupling assumptions in `sim/`. Control owns `runtime/scout_shoulder_qnx.py` and the registered QNX binary. Simulation owns the matched mass, crossing and recovery archives. Visual/UI owns the registered bearing meshes, cameras and offline operator pages. Integration owns the model hashes through export, archive and CI. The floor and recovery modules specify their own fixture and mass. [Model and tested commands](../results/scout-shoulder-v2/PHYSICS.md) · [Terrain reproduction](../results/industrial-floor-course/README.md)

For a Scout appearance change, edit the link-local parts in `operator_ui/bake_linear_scout.py` or the three metric surface finishes in `operator_ui/bake_scout_finishes.py`. Use the same archived mechanism and surface maps in the Isaac and offline Three.js views. Run both generators with `--check`, then run `python operator_ui/check_scout_floor_clearance.py --check` to compare the lowest visible vertex and collider through the complete jump. The camera record includes physical pose and image hashes. [Vehicle and drive inspection](../submission/Recovery.html#finishReview) · [Capture commands](../results/industrial-linear-hop/OPTICAL.md)

## Inspect the two-station Scout

Mechanics owns the four-body registration in `sim/shoulder_transfer.py`. Control owns the compiled native registration and message loop in `runtime/build_shoulder_transfer.py` and `runtime/shoulder_transfer.cpp`. Simulation owns the Gazebo observations, fault injectors and applied-force verification. Visual/UI owns the shared link-local finish, its registered camera and the distinction between host photographs and native traces. Integration owns the transfer schema, offline exports and source hashes. Start with the 7.50 s open-clamp interlock and identify the physical observation that stopped travel. [Records and reproduction](../results/shoulder-transfer/QNX.md)

## Review the balancing pickup

Open the standalone two-wheel pickup desk and switch between the movie and recorded 3D joints. The mechanics owner maintains the rotary SDF and link inertias. Control owns the QNX wheel governor and native session adapter. Simulation owns measured poses, contacts and fixed-step repeats. Visuals owns the link-local shells and camera. Integration owns the two offline exports and the source-hash checks. The run ID in the camera receipt must follow the physical recording through all five areas. [Two-wheel pickup](../submission/Scout-Grip.html) · [Exact commands and evidence](../results/scout-pivot-grip/README.md)

## First factory transfer

Use `operator_ui/factory_annex.json` to edit department D. Its dimensions feed the interactive floor, furniture, doorway and raised-deck geometry. Regenerate the desk with `python operator_ui/export_endurance.py` and run `python -m unittest discover -s tests -p test_packing_layout.py`. For the four-carrier run, reproduce the physical gate with `python -m gazebo_bridge.check_packing_passage --check --negative`. It uses the registered poses and native commands. Simulation owns the physical receiving frame at B and the still-pending pickup that will connect its belt to D. [Shared-world experiment](../results/endurance-v2/portal-fleet/README.md) · [Packing validation sequence](NEXT_ACTIONS.md#packing-annex-and-downstream-pickup)

Open the checked-out `submission/index.html`, choose **Dispatch**, rotate the 3D receiving floor, and select **A** on the map. Set the high deck and the 115 mm right-hand mount. Inspect what happened to all three controllers. Export the decision and check that it contains the destination hash, corresponding native run ID, delivery budget and physical outcome. These steps run offline. [Measured operating domain and reproduction](../results/endurance-v2/README.md)

| Review owner | Files and acceptance evidence |
|---|---|
| Model and mechanics | `sim/endurance-v2.json`, `sim/endurance.py`, `cad/endurance_step.py`. Recalculate full inertia, verify steering clearance and re-import STEP after a geometry change. |
| QNX and control | `runtime/governord.cpp`, `route_net/endurance_law.hpp`, `runtime/factory_traffic.cpp`. Keep command IDs, model agreement, periodic IPC and host expiry covered. Rebuild and deploy through the licensed target owner. |
| Simulation and evidence | `gazebo_bridge/endurance_campaign.py`, `factory_station_campaign.py`, `endurance_traffic.py`. Register criteria first. Save independent runs including incomplete runs, their worlds, poses and packets. |
| Visuals and interface | `isaac_bridge/endurance_vehicle.py`, `operator_ui/static/endurance*`, `factory_map.js`. The packing film uses `isaac_bridge/film_portal_fleet.py` to replay 36 recorded link transforms per exposure. Inspect the cable crossing at 3.20 s at full resolution, then verify the same sample on the offline floor plan. [Camera workflow](../results/endurance-review/packing-map/README.md) |
| Integration and reproduction | `operator_ui/endurance_records.py`, `export_endurance.py`, `scripts/package_submission.py`. Own schema changes, review the model/ELF/receipt joins, re-export, fresh-clone test and review the film. |

Start small branches from `main`. A model version or wire field change needs control, simulation and integration review together. Use a new output directory for a native run. Preserve published model/trajectory pairs.

## Historical warehouse walkthrough

For a first UI change, open **Warehouse → Floor monitor** and replay **Turn entry** at each deck height. The native trial folders supply command and pose samples, `operator_ui/lift_records.py` joins these to five camera receipts, and `operator_ui/static/floor_monitor.js` displays the selected run. After exporting the site, use `node operator_ui/check_floor_monitor.mjs <python> <browser> submission/LoadWise-Rover.html results/rover-site` to exercise the camera, floor plan, orbit, follow view and playback. [Source records](../results/platform-lift/README.md) · [Reviewer walkthrough](../submission/REVIEW.md)

The UHD screening room tools and the judge console are on `main`, the canonical repository's default branch. The repository is public since December 2 (*earlier text:* "The repository is private."). Review in a separate directory. [Project repository](https://github.com/jeerun/loadwise-rover) · [Screening room and capture guide](MASTER_CAPTURE.md)

```sh
git clone --depth 1 --branch main https://github.com/jeerun/loadwise-rover.git loadwise-review
cd loadwise-review
python scripts/host.py preflight
python scripts/host.py test
python sim/validate_rollover_case.py --verify results/rollover_validation
python gazebo_bridge/docking_diagnostics.py --check
python runtime/check_route_observer.py results/qnx-route-observer/trials
python runtime/check_scout_interference.py --inspect block1-governor-stall
python -m isaac_bridge.check_editorial_camera
python -m isaac_bridge.check_rack_cassette --negative
python operator_ui/export_rover_hub.py --check
```

On Windows, `scripts\bootstrap.ps1` sets up the checkout-local Python environment and executes the preflight and host tests. Run the remaining Python commands using `.\.venv\Scripts\python.exe`. Open `submission/LoadWise-Rover.html` locally. Start with **Warehouse → Turn** and open **Command & payload details** to find the native sample. **Overhead** keeps the same rack and time. For a policy comparison, select **Compare loads**, choose a profile, click **Inspect turn**, then **Export decision**. To review the other vehicle, choose **2-wheel Scout → Specimen lift** or **Front fall**. [Judging candidate](https://github.com/jeerun/loadwise-rover/tree/main) · [Desktop opening](../results/rover-site/desktop-warehouse-turn.jpg) · [Phone opening](../results/rover-site/mobile-warehouse-turn.jpg) · [Per-user compiler setup](SETUP.md) · [Flat-route outcomes](../results/native-recheck-20261124/route01/report.md)

**Earlier November 24 clone check.** A fresh private HTTPS clone at `bf27174e2053f0dacbdb313d807a63d7935b81d7` started without a build directory or virtual environment. On the Windows workstation, Python 3.14.5 and the host bootstrap built the native-host executables. The finite loop passed 4/4 checks. The offline route verifier linked 280 ordinary and 71 producer-loss samples to native commands. All six attribution tests passed, and the Scout verifier checked 21 registered runs. The film check verified 166 seconds and 17 cuts. Chrome 157 opened the regenerated HTML directly from the fresh clone. A separate Edge 158 run verified the same HTML bytes on the same machine. Each browser exercised two viewport sizes, 38 screenshots and zero HTTP requests from the page. A different physical workstation or phone is still needed for the team rehearsal. [Chrome receipt for that build](https://github.com/jeerun/loadwise-rover/blob/0c75caf37252a43aa8eb1e79612915a678dbc9d3/results/rover-site/browser.json) · [Edge receipt for that build](https://github.com/jeerun/loadwise-rover/blob/0c75caf37252a43aa8eb1e79612915a678dbc9d3/results/rover-site/edge-browser.json)

The complete two-hand factory candidate is part of `main`. To run or review it from an existing clone, bring `main` up to date.

```sh
git switch main
git pull --ff-only origin main
```

A clean private HTTPS clone at `ae149cea78d2d59e62644f5fc4bdbb94defb6eeb` verified the sealed factory HTML, both factory and hands browser evidence, the calibration, four handling cells and six weighed payload cells. Six checks passed under CPython 3.12.10 with the source tree still clean. This repeat used a separate folder on the same Windows workstation.

A second clean clone from the private remote at `18b8e91665f45e375192ed746f30d43f2e309f8f` reproduced all eight combined trials’ contact audits from their archived data, checked the source-bound browser film, regenerated the factory HTML in memory and verified the existing native demonstration receipts on the same workstation.

A second guest, `loadwise-scout`, holds the image that starts the scout status service at boot. Build it only with `runtime/scout_image.py` in its own folder. Running `mkqnximage` in the folder of the guest that holds the native evidence stops that guest and can overwrite its disk. [Boot record and commands](../results/scout-boot/README.md)

The scout's fall trials with guided hands run from `runtime/scout_arm_series.py`. Its `host` series needs the Gazebo environment and its `qnx` series also the owner's target file. Each run is a fresh process, a finished run is skipped, and raw recordings go to `build/scout-arm/raw`, outside the repository. The kept runs record the digests of `gazebo_bridge/scout_arm_model.py` and of the trial code, so change those only together with a new registration. [Report and commands](../results/scout-arm/README.md)

The whole transfer and the falls of the balanced scout run from `runtime/scout_balanced_series.py` in the same way, with raw recordings in `build/scout-balanced/raw`. Its model, `gazebo_bridge/scout_balanced_model.py`, adds two balance weights to the model of the fall study and builds on it, so a change to either model source invalidates the kept runs of the later study. [Report and commands](../results/scout-balanced/README.md)

The quickest review is the [single page](../submission/LoadWise-Rover.html). It opens on the four-wheel cargo rover, with the scout and the QNX results on their own tabs. After a change to `operator_ui/static/rover_hub*`, to one of the four embedded pages or to a cited receipt, rebuild it, rerun the desktop and phone browser check and commit the new receipt with the page. Host CI rejects a page whose receipt describes other bytes. [Commands and scope](../results/rover-site/README.md)

For the combined scout with the earlier hands, open the [factory replay](../submission/Scout-Factory.html) locally, select **Loaded scout · fall & recovery**, then use **Watch balance** or **Watch fall**. The small side view uses a ground ruler to show the wheel correction. Both policies and both solver steps are included in the same file. The [trial report](../results/scout-combined/README.md) documents fresh physics runs.

For the transfer with the earlier hands, open the [recorded factory](../submission/Scout-Factory.html), select **Pick, carry & place** and compare the 2 g and 8 g specimens. The same course with guided hands on QNX commands is on the scout tab of the single page. Use **Hands** to follow the physical wrists. Switch to **Trolley · evade** and **Trolley · hold course** to inspect wheel-only crossing. To run new worlds, follow [Windows Gazebo setup](SETUP.md#live-two-wheel-scout-on-windows). The separate **Live two-wheel pickup** bench uses nearby fixed stands. [Factory controls and footage](../results/scout-live/README.md)

To review the compact factory scout, open `submission/Scout-Transfer.html` from your clone. Follow the inspection trip out and back through the same gap. Watch a full fall with the recovery levers enabled, then with wheels alone. Each replay draws from an archived host Gazebo run. Open `submission/Simulation-Desk.html` for the four-wheel native QNX steering comparison. [Two-wheel measurements](../results/balance-scout/README.md) · [Self-righting tests](../results/scout-righting/README.md)

A fresh Windows checkout of the compact scout candidate rebuilt the host tools and independently checked the recordings and offline browser. The same workstation supplied the installed compiler and browser. The separate human review remains open. [Cold clone receipt](../results/onboarding/compact-scout/receipt.json) · [Checks and scope](../results/onboarding/compact-scout/README.md)

For a first review use the [five-minute second-computer walkthrough](../submission/REVIEW.md). A teammate can download the current kit and run it offline. Code contributors clone the repository below and work on their own task branch. [Open role issues](https://github.com/jeerun/loadwise-rover/issues)

To try a delivery decision from a fresh clone, open `submission/Rack-Decision.html`. To inspect loading, open `submission/Forklift-Replay.html`, select high lift and jump to pickup. These English, offline pages read the included recordings. [Pickup geometry, runs and reproduction](FORKLIFT.md)

A second checkout from the private remote rebuilt the host controller, reproduced both standalone pages byte-for-byte and docked the high-lift rover via a new QNX session at 19.52 s. It used the original workstation's authorized guest and simulator installation. [Fresh-clone commands and target receipt](../results/onboarding/forklift-candidate/README.md)

To show the interactive judging experiment, open the extracted `submission/Takeover-Replay.html` in a browser. Three native trajectories and a physical sensitivity check travel with the handoff.

For the judging candidate, start with the [English handoff](../submission/HANDOFF.md), [field report](../submission/LoadWise-Field-Report.mp4) and [CAD](../cad/README.md). Use English for GitHub issues, reviews, documentation and user-facing project content.

The canonical repository is [jeerun/loadwise-rover](https://github.com/jeerun/loadwise-rover). It is private and its default branch is `main`. The owner grants access using confirmed GitHub handles. Each teammate uses their own clone and their own authorized QNX account if target access is needed.

For the GPU steering trial and English demo footage, open **QNX results** from the downloaded HTML. The steering trace and the 1080p replay are embedded. For packet-level reproduction use [the CUDA/QNX trial](../results/gpu-proposal/README.md) and [film verification](../results/replay-cameras/motion/README.md).

## First working session

On a Windows x86-64 development machine, choose an ordinary local folder outside Drive, OneDrive and iCloud. Authenticate to GitHub with the account granted access. Run these commands in PowerShell.

```powershell
git clone https://github.com/jeerun/loadwise-rover.git
cd loadwise-rover
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/bootstrap.ps1
.\.venv\Scripts\python.exe scripts/host.py preflight
.\.venv\Scripts\python.exe runtime/build.py
.\.venv\Scripts\python.exe operator_ui/server.py
```

Open the loopback URL printed by the console. Choose a payload, inspect its COM and select a recorded mission under **Gazebo / network governor**. Compare fixed and adaptive, select a sample, then export the evidence ZIP. For new Gazebo trials, install the locked physics dependencies from [Setup](SETUP.md). In Fault lab replay a retained case. Use Reset view to return to the starting selection. Ctrl+C stops the console. New trials use fresh output directories and preserve earlier evidence. [Operator walkthrough](OPERATOR.md)

## Verified judging checkout

A fresh private HTTPS clone at `73393e71d2a5a6eaccb5bf88d67e1ddce3c13acd` exercised the published 3D candidate on November 23, 2026. Windows bootstrap created its own environment and ran the host checks. The clone rebuilt the host runtime, verified 7,083 recorded pose frames, the STEP files and the film, and opened all three missions in Chrome. Camera, scrubbing, the upright dock, the rollover and a mobile viewport passed. The checkout stayed clean. The installed host compiler and Chrome were available to the new clone. The saved visual inspection required no target login. [Corresponding Linux pull-request run](https://github.com/jeerun/loadwise-rover/actions/runs/45170818075)

The [history-free packager](../scripts/package_submission.py) also created and independently verified a 42,407,546-byte ZIP from that exact feature revision. Regenerate the kit from the desired release commit to record its own SHA-256. [Kit instructions](../submission/HANDOFF.md)

## Resume a private team-kit download

The public factory map opens directly in a browser. For a full offline checkout and media, integration can distribute an existing verified submission ZIP on a team file share or team HTTPS server. Run the distributor with a trusted local Python 3 installation. The example splits the v26 kit into 256 MiB parts. The default is 1 GiB. Keep `kit.json` beside its `parts` directory for each release. [Distributor](../scripts/kit_download.py)

```powershell
python scripts/kit_download.py pack build/rack26/LoadWise-Rover-Submission-Kit-v26.zip build/turn27/kit-distribution/v26 --version v26 --part-mib 256
python scripts/kit_download.py fetch build/turn27/kit-distribution/v26/kit.json build/received-v26
```

For a hosted release, replace the manifest path with the team's private HTTPS link and run the same `fetch` command after a disconnect. For a separately verified manifest, add `--manifest-sha256` followed by the digest printed by `pack`. The receiver checks each complete part, the assembled ZIP and its embedded source revision before making the final file available. Reserve approximately twice the ZIP size for cached parts and assembly, plus space for extraction if needed. Once verified, the ZIP can be unpacked normally. Keeping the `.loadwise-parts` directory allows matching parts to be reused across releases.

The v26 drill transferred the real 7,663,673,586-byte ZIP over loopback. After an interrupted second part and a corrupt replacement, the client reused the first part, downloaded 28 others and reproduced SHA-256 `0732e5a1090e5a5e35618c88f512ac4fc96cf1dc65408c4a08660f3b96bd183f`. Results cover local transfer. A separate unit test checks the arithmetic for a 100 GiB manifest. [Fault injection and reproducible drill](../scripts/test_kit_download.py)

## Pick up a task

For the integrated project, run `.\.venv\Scripts\python.exe scripts/check_demo.py` from the checkout to verify the recorded QNX sessions and experiment files locally. The console's **Supervisor** tab shows real guest output. The authorized target owner can set up the opt-in native launch button to run a new QNX-controlled route. The other four roles can work with the saved native evidence immediately. [Target setup](QNX_VM_WINDOWS.md) · [Run from the dashboard](OPERATOR.md#launch-a-native-mission-from-the-dashboard)

Private main at `7887f18` was cloned into an empty Windows directory. The clone created its local Python environments, built ten QNX executables from source and deployed them to a new guest directory. Its QNX-controlled raised/centered Gazebo mission docked in 5.98 simulated seconds. The guest passed the 15 fault checks, and the clone finished with clean Git status. This test reused the workstation's licensed SDP, VirtualBox guest, compilers, Chrome and locked Pixi installation. A newly provisioned workstation needs the setup steps above. [Native clone verification and commands](../results/onboarding/native-candidate/README.md) · [Earlier host onboarding and browser export](../results/onboarding/README.md)

| Role and issue | Owned module | First acceptance check |
|---|---|---|
| [Mechanics #23](https://github.com/jeerun/loadwise-rover/issues/23) | sim geometry, profile definitions, material/contact fixtures | Reproduce the contact-threshold brackets on an independent installation and inspect retained failures. |
| [QNX #22](https://github.com/jeerun/loadwise-rover/issues/22) | runtime, target session, native evidence | Independently reproduce the native proof and after-receive hang fixture from a new authorized SDP installation. |
| [Control #3](https://github.com/jeerun/loadwise-rover/issues/3) | include/guardianlab, src and route_net/law.hpp | Compare infeasibility flags with the retained offset-case trace under the frozen criteria. |
| [Simulation #4](https://github.com/jeerun/loadwise-rover/issues/4) | sim and gazebo_bridge | Re-run the 2 ms and 1 ms route, then direct the LW2 bridge to the verified guest. |
| [Integration / experiments #5](https://github.com/jeerun/loadwise-rover/issues/5) | bench, operator_ui, evidence/reporting and shared protocol coordination | Replay the reduced rollover and export a matched policy set with original traces and a source fingerprint. |

The QNX role controls the single shared VM session and its native evidence directory. Coordinate protocol or build changes before implementation. Start a named task branch from current main. Submit one focused PR with the tested commands, output, known failures and source revision. Another teammate reviews changes that affect a shared contract. [Contribution workflow](../CONTRIBUTING.md)

Host verification runs two jobs. `core` runs on every pull request, on pushes to main and release tags, on manual dispatch and on the nightly run. A task branch that is pushed without a pull request gets no run, so open a pull request to have it checked. `core` builds and tests the C++ code and checks the archived QNX guest evidence offline from a sparse checkout. `evidence` repeats every recorded-evidence, export and browser-receipt check on main, release tags, manual dispatch, the nightly run and pull requests from `release/` branches, where it checks out the branch head. Main, tags, dispatch and those release pull requests also assemble and verify the submission kit. To get the full `evidence` run on the exact commit main will be fast-forwarded to, land it through a pull request from a `release/` branch. **Run workflow** appears in the Actions tab only once `host.yml`, with its `workflow_dispatch` trigger, is on main. Avoid `[skip ci]` on anything headed for main. Before pushing, run `python -m scripts.check_repo_hygiene --changed-since $(git merge-base origin/main HEAD)` in PowerShell or bash. It rejects new or changed files over 25 MiB, links to any branch other than main (link main, a commit SHA or a v-numbered tag instead), and JSON receipts under `results/` that name a workstation path. Recorders store pages and files relative to the checkout. [Workflow](../.github/workflows/host.yml) · [Size baseline](../scripts/size_baseline.json)

An online receipt records what a browser read from one deployment of the hosted judge site. `results/endurance-review/factory-square/online/release.json` lists every release the online receipts observed, oldest first, and each check's `--check-public` mode compares every registered receipt with the release that lists it, not with the current pages; the offline and loopback-staged receipts cover the current pages. A recorder refuses to overwrite a registered receipt, so a new deployment's receipts go into `online/releases/<id>/` and `python -m scripts.check_public_release --add-release` appends that release. Before submission, `python -m scripts.check_public_release --require-current` fails unless the newest release serves this checkout. Find the most recently verified deployment in the last entry of `release.json`. If you change a registered page or anything the stage serves, its recorded manifest becomes stale: after the deployment, record a new release with the steps in the online README (the earlier releases stay). The receipts of the earlier releases must still verify afterwards. They depend on a few files of the checkout: the loader template, the fleet map base and its driver sources, `sim/shipping_f_cartons.json` and five pages that the coverage page links. The online README lists them, as tested, and says what to do before changing one. Since December 8 the checks also compare each release's manifest entries with the manifest it served and each receipt with what its release published, so record the gallery receipts of a commit before you deploy it: `--add-release` needs their copy of the deployed manifest. It also needs all five online receipts of the new release: every release registers one receipt for each of the five online checks, and `python -m scripts.check_public_release` fails while a folder under `online/releases/` has no release in the record. After `--add-release`, name the new release in `RECORDED` in `scripts/check_public_release.py`: the check also fails until the checker names every release of the record, so that a release cannot be removed unnoticed. Once the repository is public, `.github/workflows/pages.yml` deploys the staged site to GitHub Pages from main under `/loadwise-rover/`. Before pushing a page change, check the stage with `python -m scripts.stage_judge_site` and `python -m scripts.verify_pages_site --serve-local`, which serves it on loopback under that project path. The stage is byte-identical on every Python and zlib build; after changing the delivery desk or a shared secondary page, refresh its committed gzip encoding with `python -m scripts.stage_judge_site --register-shared-pages --out build/<fresh-folder>` and commit `operator_ui/static/shared_pages`. [Online receipts](../results/endurance-review/factory-square/online/README.md) · [Pages workflow](../.github/workflows/pages.yml)

LoadWise Factory Control (LWFC) is the supervised QNX process set in `runtime/lwfc/` and `include/lwfc/`. In the guest pilots and the 18 registered runs it decided traffic, the Shipping F door, the West lift and the Production B conveyor, while a host kinematic plant moved only under its leases. Every role can work on it without the guest. Run `python runtime/lwfc/gen_model.py --check`, `python runtime/lwfc/build_lwfc.py --host` and `python -m unittest discover -s tests -p "test_lwfc_*.py"`; `core` runs the same commands with Ubuntu `g++`. The host stand-in these tests use is never QNX evidence. To re-check retained guest pilots, build a replay tool against the core they ran and name it: `python runtime/lwfc/build_lwfc.py --replay-core results/lwfc/replay-cores/68bddd6`, then `python -m scripts.recheck_lwfc_pilots --host-build build/lwfc-host-68bddd6 <id> ...`. It copies each folder from `results/lwfc/pilots/` into `build/ci-lwfc/`, because the checker writes `check.json` into the folder it checks, and runs `runtime/lwfc/check_lwfc.py` on the copy. Only the eleven build-D runs replay on that core (release/rc1, kept byte for byte in `results/lwfc/replay-cores/`). They ran the shift files before their wording was corrected to "draft, to be registered", and the script accepts that difference only as `plan.json` lists it, and says so. To re-check the 18 registered runs, check that their folders are intact with `(cd results/lwfc && sha256sum --check registered-runs.sha256)`, build the replay tool of the registered build's core and add `--registered`: `python runtime/lwfc/build_lwfc.py --replay-core results/lwfc/replay-cores/8a62ad5`, then `python -m scripts.recheck_lwfc_pilots --registered --host-build build/lwfc-host-8a62ad5 <run> ... [--negative <run>]`, with the run folder names of `results/lwfc/` (add `--require-all` and name all 18, as the `evidence` job does). It copies each `results/lwfc/<run>` into `build/ci-lwfc-registered/` and accepts a run only when the copy reproduces its retained `check.json`: the same verdict, the same failing checks and every measured value, so batch-1 gw-kill must FAIL again; only `checked_utc` and the replay build's path and digest may differ. A change to `include/lwfc/*.hpp` changes the ELFs and the journals: runs of the new core replay on `build/lwfc-host` from `--host`, and runs of an earlier core need a frozen copy of it in `results/lwfc/replay-cores/` (its README says how to add one). The QNX role is the single guest session owner for every LWFC run. `results/lwfc/plan.json` was registered at 2026-12-01T12:02:11Z (`registered_utc`). `submission/Factory-Control.html` replays one recorded guest run, now the registered run `shift-a-20261201t124203z`. Rebuild it with `python -m operator_ui.export_factory_control`, which takes the run folder from `RUN` or `--run`; it states for each group of linked sources only what it compared, and refuses a registered run's page whose programs and headers differ from the run's build receipt, whose host scripts differ from `run.json`, or whose `plan.json` lacks the registration that the run's `check.json` confirms. Check it with `node operator_ui/check_factory_control.mjs <python> <chrome>`, and verify the saved receipt with `--check`. The control room, its Evidence menu, the QNX proof and the five-minute judge path link it, and the judge site stages it with every file it links. Any change to the page, its run folder or a linked source therefore also needs a new run of the offline web sweep and the judge path, a new stage and the gallery receipts that observe the stage. `runtime/lwfc/README.md` is such a linked source, and `submission/QNX-Coverage.html` (`python -m operator_ui.export_qnx_coverage`) embeds its digest as well: after changing it, rebuild both pages and re-record their receipts, or the `evidence` job stops at its page checks before it reaches the LWFC re-check steps. [LWFC study](../results/lwfc/README.md) · [LWFC README](../runtime/lwfc/README.md) · [Pilot index](../results/lwfc/pilots/README.md) · [LWFC next actions](NEXT_ACTIONS.md#qnx-factory-control-lwfc)

**To change an LWFC program after the registration, use the overlay.** The headers of `include/lwfc/`, the five `runtime/lwfc/lwfc_*.cpp`, and `build_lwfc.py`, `contract.py` and `gen_model.py` beside them are the 25 sources of the registered build, and the host tests in `tests/lwfc/` are built against them. The plan, the 18 runs' build receipts, the Factory Control page and the film record bind the 25 files byte for byte, and checks such as `tests/test_lwfc_policy.py` fail when one of them changes. Put a change into `runtime/lwfc/next/overlay/` under the same path: copy the registered file there if the overlay does not hold it yet, edit the copy, and after a review update its two digests in `REVIEWED` of `tests/test_lwfc_next.py`. `python runtime/lwfc/next/build_next.py --host` builds and tests the overlaid tree, as `core` does; `--qnx-target gcc_ntox86_64` cross-builds it inside the SDP environment. A guest run of the next build is a development pilot on the development guest, made by the single guest-session owner, and never registered evidence. Six files are overlaid so far: the gateway's `LATENCY` line, `lwfc_super`'s typed spawn, and the fix that lets the services run off root. [The next build](../runtime/lwfc/next/README.md) · [its pilots of December 7](../results/lwfc-next/README.md)

LWFC's QNX security policy work is checked offline too, and none of it is registered evidence. The policy floor: `python -m unittest discover -s tests -p test_lwfc_policy.py -v`; with the QNX SDP 8.0 and its licence, `python runtime/lwfc/policy/compile_policy.py --check` compiles every variant twice and compares it with the receipt, and never writes over a receipt. The policy development guest session: `(cd results/lwfc-dev-guest && sha256sum --check SHA256SUMS)`, `python runtime/lwfc/image/check_dev_guest.py --check` and `--negative`; with the SDP installed, `--check` also compiles the policies of the seven pushes again and compares them with the records, and `--require-compile` makes a missing SDP or source text fail instead of being skipped. The shifts under the policy: `(cd results/lwfc-policy-shift && sha256sum --check SHA256SUMS)`, `python runtime/lwfc/check_policy_shifts.py --check` and `--negative`, and, after building the frozen core's replay tool with `python runtime/lwfc/build_lwfc.py --replay-core results/lwfc/replay-cores/8a62ad5`, `python runtime/lwfc/check_policy_shifts.py --recheck --negative --host-build build/lwfc-host-8a62ad5`, which re-checks copies of the three runs and requires each recorded `check.json` reproduced. The G2 demonstration recorder and its page: `python -m unittest discover -s tests -p test_lwfc_demo_terminal.py -v` (set `LWFC_CHROME` and put Node.js 22 or later on `PATH` to include the browser check). The tools that log in to a guest (`runtime/lwfc/lwfc_image.py`, `runtime/lwfc/demo_terminal.py` and `runtime/lwfc/policy_shift.py`) are for the single guest-session owner only. `lwfc_image.py` and `policy_shift.py` refuse the folders and host names of both guests that hold evidence (`rover-8.0.6-v1`/`loadwise-rover` and `scout-service-v1`/`loadwise-scout`); `demo_terminal.py` accepts only an owner configuration inside `lwfc-policy-dev-v1`, refuses one in a folder named `rover-8.0.6-v1` or `loadwise-rover`, and never reads a host name. The LWFC film: `python -m scripts.check_lwfc_film --check --negative`, and with ffmpeg, `python -m scripts.capture_lwfc_edit --check --ffmpeg <ffmpeg>`. [Policy floor](../results/lwfc-policy/README.md) · [Development guest](../runtime/lwfc/image/README.md) · [Shifts under the policy](../results/lwfc-policy-shift/README.md) · [Film](../results/lwfc/film/README.md) *Earlier text of two sentences of this paragraph (pushed at `ed6c9d0`, corrected after an independent review):* "with the SDP, add `--require-compile` to compile the seven pushed policies again."; "The tools that log in to a guest (`runtime/lwfc/lwfc_image.py`, `runtime/lwfc/demo_terminal.py` and `runtime/lwfc/policy_shift.py`) are for the single guest-session owner only; they refuse the folders and host names of the guests that hold evidence."

To resume a task, open the cloned checkout and use [the team handoff](../TEAM_HANDOFF.txt), [status](STATUS.md) and [next actions](NEXT_ACTIONS.md). Copy only compact rights-cleared evidence into Git. Keep SDK images, credentials, license numbers and optional large original assets out of Git. [Asset inventory](ASSETS.md)

## Review the two updated fixtures

Open `submission/Simulation-Library.html` from the clone. Choose **Scout handling → Pick and place · 4 g** and press **RTX still** for the station at 6.00 s. **Return to 3D** restores orbit and playback. Choose **Suspension → Active platforms** and inspect the deck-to-axle guides at 4.02 s. Select **Show source shapes** to see the original plant geometry. A teammate without Isaac or QNX can do this offline. For cross traffic, open `submission/Shuttle-Crossing.html` and select the physical-contact event in the late trial. [Source and geometry checks](../results/vehicle-atlas/README.md) · [Private review runbook](../submission/REVIEW.md)

## Freight rail handoff

Model/mechanics owns the two berths, load register and gantry clearances in `sim/square_rail.json`. Control/QNX owns `runtime/rail_transfer.cpp`. Simulation/evidence owns the finite plant and actual guest acquisition in `runtime/rail_transfer.py`. Visual/UI owns the editable trolley geometry and replay controls in `operator_ui/static/square_rail_mesh.js` and `square_rail_desk.js`. Integration owns `operator_ui/square_rail_records.py`, which checks the native run, track and command journal before exporting the map. Update the survey first when moving a support, then repeat the geometry audit and native commissioning against the new track hash. [Shared factory](../submission/Factory-Square.html#rail) · [Measured cases](../results/endurance-v2/rail-transfer/audit.json)

The north packing extension reuses the straight platform. Its separate registry is `sim/square_rail_curve.json`. Its controller is `runtime/rail_curve.cpp`. From the repository root, run the following portable checks to verify the recorded guest replies, both swivelling bogies and the fixture clearances.

```text
python -m sim.square_rail_curve --check
node operator_ui/check_square_rail_curve.mjs --check
python -m runtime.check_rail_transfer --check --negative
python -m runtime.check_rail_curve --check --negative
python -m operator_ui.export_factory_square --check
```

For new curve measurements, activate the registered QNX SDP environment and start the project guest. Build the controller with `python -m runtime.rail_curve --build --qnx`. Run `python -m runtime.rail_curve --out build/new-rail-curve --owner-config <private-config-path>` with a new output directory. The trace binds the compiled executable and both the curve and parent vehicle registrations. [Original native receipt](../results/endurance-v2/rail-curve/native.json)
