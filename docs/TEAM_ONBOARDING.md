# Join the LoadWise Rover team

For West contact commissioning, reproduce the original parking failure before changing the steering geometry or controller. Mechanics owns the rolling geometry and fork interface, control owns turning authority and payload registration, and simulation owns solver contact evidence. Visual/UI builds the figure from the same traces. Integration should preserve the separate run identities until a continuous vehicle-to-lift trial exists. [Current contact results, chart and reproduction](../results/endurance-v2/west-dock-interface/README.md)

Mechanics owns the proposed recess in `sim/west_apron_study.py` and the existing-floor alternative in `sim/west_apron_existing.py`. The QNX owner runs the registered PT1 binaries against the pinned guest and the simulation owner verifies the journals and independent clearance check. Visual/UI can regenerate the drawing from those records. Integration should keep dispatch on the original layout until vehicle contact, a supported floor and fork handoff have been demonstrated. [Three-route drawing and speed traces](../results/endurance-v2/west-apron-study/comparison.png) · [Reproduction commands and run identities](../results/endurance-v2/west-apron-study/README.md)

Open `submission/Fleet-Orders.html?workcell=receiving` over HTTP, or open the local HTML and choose **Factory orders → Load cartons on RT1**. Keep both adjacent workcell scripts, `factory-rollers.js` and `factory-freight.js`, for offline use. Choose up to three cartons and deck positions. **Restraint test** lets the operator leave one pallet unsecured, run Production B independently and confirm the restraint. The factory map and receiving drawer share the shift clock, goods and vehicle positions.

Mechanics owns PT1 dimensions and the survey in `sim/shipping_west_route.py`. Control owns the registered PT1 guest executable from `runtime/west_freight.cpp` and the separate station controller. Simulation/evidence owns the finite host axes, packet recordings and auditor. UI owns the two receiving scripts, custody overlays and journal viewer. Integration regenerates the exports below, captures camera receipts against the final map SHA and verifies both the local desk and deployed edition. The native acquisition requires the licensed desktop toolchain and guest. [Inputs, acquisition and original measurements](../results/endurance-v2/west-freight-transfer/README.md)

```powershell
python -m operator_ui.export_freight_orders
python -m operator_ui.export_fleet_orders
python -m operator_ui.export_west_transfer --check
python -m sim.shipping_west_route --check --negative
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

The Shipping F **Rack map** operates on the 30 surveyed addresses, plus two staging stands and one local reach truck. Desktop operators can click a carton mesh. In the 2D floor plan a tap selects the bay on the current tier. The rack face supports keyboard selection and touch. **Save shift log** includes rack reservations, carton identities, completion times and ending inventory in `rack_workcell`. The site loads the existing high-detail reach-truck mesh when the workcell opens. Keep the offline kit's `results` and `submission` directories alongside each other. [Open an exact bay](https://loadwise-factory-drive.biggersole5.chatgpt.site/submission/Fleet-Orders.html?rack=F-N2-L3-B5)

The unit and integration gates are `node operator_ui/check_rack_slot_orders.mjs` and `node operator_ui/check_rack_slot_desk.mjs PYTHON CHROME`. The UI owner rebuilds with `python -m operator_ui.export_fleet_orders`. The alternating pick and put-away operations use the browser shift clock and retain ownership of a carton throughout the move. The browser approximates transverse aisle travel with the truck facing the rack. Each address also links to its independent QNX/Gazebo pickup. Those recordings cover straight pickup and set-down on a receiver. [Physical test plan](../results/endurance-v2/shipping-pallet-matrix/plan.json) · [Shift model](../operator_ui/static/rack_slot_orders.js)

For the current two-forklift shift, open `submission/Fleet-Orders.html?tour=1` via the public site or a local HTTP server. From a local file, open `submission/Fleet-Orders.html` and press **Take a tour**. The public root skips the full-screen ident. Direct visits to the standalone map can dismiss its first-visit ident immediately. The operator screen, ETA and order counts follow the browser shift. The paired pickup viewer uses recorded native replies in two separately advanced Gazebo runs. Open it directly from `submission/Twin-Mobile-Pick.html` for offline review. [Trial setup, mass and scope](../results/endurance-v2/twin-mobile-pick/README.md)

The simulation owner maintains `gazebo_bridge/twin_mobile_world.py`, its trial plan and independent audit. The control owner builds `runtime/twin_mobile_pick.cpp` for the registered worlds. The optics owner runs `isaac_bridge.capture_twin_mobile_pick` on the workstation and checks both shutters. The UI owner rebuilds the replay with `python -m operator_ui.export_twin_mobile_pick`. Integration verifies the archived sources with the same exporter’s `--check`, plus `python -m gazebo_bridge.check_twin_mobile_pick --check`, `python -m runtime.replay_twin_mobile` after the host build, and `python -m isaac_bridge.capture_twin_mobile_pick --check`. [Paired trial reproduction](../results/endurance-v2/twin-mobile-pick/README.md)

The current offline practice drive is `submission/Fleet-Orders.html#drive`. The UI owner edits `operator_ui/static/square_pilot.js` and `square_drive_follow.js`, then runs `python -m operator_ui.export_fleet_orders`. The stage builder installs the same driver in the public factory planner and fleet maps. `operator_ui/practice_edition.py` verifies the original driver before replacing it. The filmed HTML, camera plates, route journal and measured geometry retain their original identities. Use `node operator_ui/check_practice_visibility.mjs --check` to verify the former failure and the current local and hosted desktop and portrait receipts. [Practice browser captures](../results/endurance-review/factory-square/practice-visibility/)

Run these commands from the repository root to capture the current driver on the Windows presenter workstation. The first visit uses the standalone file. The second checks the deployed release, including direct front and rear camera links. Integration can use `--check-offline` before deployment. The capture uses Chrome on the workstation GPU and emulates touch in the portrait viewport.

```powershell
node operator_ui/check_practice_visibility.mjs .venv/Scripts/python.exe "C:/Program Files/Google/Chrome/Application/chrome.exe"
node operator_ui/check_practice_visibility.mjs .venv/Scripts/python.exe "C:/Program Files/Google/Chrome/Application/chrome.exe" "https://loadwise-factory-drive.biggersole5.chatgpt.site/submission/Fleet-Orders.html"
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

For the operator desk, the UI owner edits `operator_ui/static/pallet_orders.js` and `pallet_orders.css` and runs `python -m operator_ui.export_fleet_orders`. The edition shares fleet simulation, cargo definitions and native route records with the filmed desk. Integration runs `node operator_ui/check_pallet_quick.mjs --check` and stages the online build with `python -m scripts.stage_judge_site`. [Operator desk](../submission/Fleet-Orders.html)

The handoff list reads the fleet snapshot in `pallet_orders.js`. Each action addresses its own vehicle and order. `operator_ui/static/fleet_shift_log.js` builds the downloadable log from one snapshot. It preserves the guest's route sequence and run ID alongside the browser's event times and receiver inventory. To exercise a change, run `node operator_ui/check_pallet_quick.mjs PYTHON CHROME` with the actual executable paths. This visits the map, dispatches two forklifts, exercises both unloading orders and reads the files downloaded by Chrome. Keep the two-vehicle journey when changing either the quick controls or the exporter.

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

The UHD screening room tools and the judge console are on `main`, the canonical repository's default branch. The repository is private. Review in a separate directory. [Project repository](https://github.com/jeerun/loadwise-rover) · [Screening room and capture guide](MASTER_CAPTURE.md)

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

For a first review use the [five-minute second-computer walkthrough](../submission/REVIEW.md). After accepting the private invitation, a teammate can download the current kit and run it offline. Code contributors clone the repository below and work on their own task branch. [Open role issues](https://github.com/jeerun/loadwise-rover/issues)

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

An online receipt records what a browser read from one deployment of the hosted judge site. `results/endurance-review/factory-square/online/release.json` lists every release the online receipts observed, oldest first, and each check's `--check-public` mode compares every registered receipt with the release that lists it, not with the current pages; the offline and loopback-staged receipts cover the current pages. A recorder refuses to overwrite a registered receipt, so a new deployment's receipts go into `online/releases/<id>/` and `python -m scripts.check_public_release --add-release` appends that release. Before submission, `python -m scripts.check_public_release --require-current` fails unless the newest release serves this checkout. Once the repository is public, `.github/workflows/pages.yml` deploys the staged site to GitHub Pages from main under `/loadwise-rover/`. Before pushing a page change, check the stage with `python -m scripts.stage_judge_site` and `python -m scripts.verify_pages_site --serve-local`, which serves it on loopback under that project path. The stage is byte-identical on every Python and zlib build; after changing the delivery desk or a shared secondary page, refresh its committed gzip encoding with `python -m scripts.stage_judge_site --register-shared-pages --out build/<fresh-folder>` and commit `operator_ui/static/shared_pages`. [Online receipts](../results/endurance-review/factory-square/online/README.md) · [Pages workflow](../.github/workflows/pages.yml)

LoadWise Factory Control (LWFC) is the supervised QNX process set in `runtime/lwfc/` and `include/lwfc/`. In the guest pilots it decided traffic, the Shipping F door, the West lift and the Production B conveyor, while a host kinematic plant moved only under its leases. Every role can work on it without the guest. Run `python runtime/lwfc/gen_model.py --check`, `python runtime/lwfc/build_lwfc.py --host` and `python -m unittest discover -s tests -p "test_lwfc_*.py"`; `core` runs the same commands with Ubuntu `g++`. The host stand-in these tests use is never QNX evidence. To re-check retained guest pilots, build a replay tool against the core they ran and name it: `python runtime/lwfc/build_lwfc.py --replay-core results/lwfc/replay-cores/68bddd6`, then `python -m scripts.recheck_lwfc_pilots --host-build build/lwfc-host-68bddd6 <id> ...`. It copies each folder from `results/lwfc/pilots/` into `build/ci-lwfc/`, because the checker writes `check.json` into the folder it checks, and runs `runtime/lwfc/check_lwfc.py` on the copy. Only the eleven build-D runs replay on that core (release/rc1, kept byte for byte in `results/lwfc/replay-cores/`). They ran the shift files before their wording was corrected to "draft, to be registered", and the script accepts that difference only as `plan.json` lists it, and says so. To re-check the 18 registered runs, build the replay tool of the registered build's core and add `--registered`: `python runtime/lwfc/build_lwfc.py --replay-core results/lwfc/replay-cores/8a62ad5`, then `python -m scripts.recheck_lwfc_pilots --registered --host-build build/lwfc-host-8a62ad5 <run> ... [--negative <run>]`, with the run folder names of `results/lwfc/` (add `--require-all` and name all 18, as the `evidence` job does). It copies each `results/lwfc/<run>` into `build/ci-lwfc-registered/` and accepts a run only when the copy reproduces its retained `check.json`: the same verdict, the same failing checks and every measured value, so batch-1 gw-kill must FAIL again; only `checked_utc` and the replay build's path and digest may differ. A change to `include/lwfc/*.hpp` changes the ELFs and the journals: runs of the new core replay on `build/lwfc-host` from `--host`, and runs of an earlier core need a frozen copy of it in `results/lwfc/replay-cores/` (its README says how to add one). The QNX role is the single guest session owner for every LWFC run. `results/lwfc/plan.json` was registered at 2026-12-01T12:02:11Z (`registered_utc`). `submission/Factory-Control.html` replays one recorded guest run, now the registered run `shift-a-20261201t124203z`. Rebuild it with `python -m operator_ui.export_factory_control`, which takes the run folder from `RUN` or `--run`; for a registered run it refuses to name the tree at the registered build unless every linked program and header equals the run's build receipt. Check it with `node operator_ui/check_factory_control.mjs <python> <chrome>`, and verify the saved receipt with `--check`. The control room, its Evidence menu, the QNX proof and the five-minute judge path link it, and the judge site stages it with every file it links. Any change to the page, its run folder or a linked source therefore also needs a new run of the offline web sweep and the judge path, a new stage and the gallery receipts that observe the stage. `runtime/lwfc/README.md` is such a linked source, and `submission/QNX-Coverage.html` (`python -m operator_ui.export_qnx_coverage`) embeds its digest as well: after changing it, rebuild both pages and re-record their receipts, or the `evidence` job stops at its page checks before it reaches the LWFC re-check steps. [LWFC study](../results/lwfc/README.md) · [LWFC README](../runtime/lwfc/README.md) · [Pilot index](../results/lwfc/pilots/README.md) · [LWFC next actions](NEXT_ACTIONS.md#qnx-factory-control-lwfc)

For another Codex session open the cloned checkout and use [the teammate prompt](../CODEX_TEAMMATE_PROMPT.txt), [status](STATUS.md) and [next actions](NEXT_ACTIONS.md). Copy only compact rights-cleared evidence into Git. Keep SDK images, credentials, license numbers and optional large original assets out of Git. [Asset inventory](ASSETS.md)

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
