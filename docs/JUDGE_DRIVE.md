# Drive the factory

Select **Run two forklifts** to send one loaded truck from Packing D to Shipping F and another from Storage A to Packing D. The expanded map opens with both vehicles in telemetry and the simulation clock at 4×. **Two front cameras** shows both approaches above the map. Select **Full map** or press Escape to close them. When a receiver becomes available, **Place pallet** unloads that truck. **New shift** opens the ordinary desk with empty receiving inventory. [Start both deliveries](https://jeerun.github.io/loadwise-rover/submission/Run-Forklifts.html)

The opening camera shows a separate recorded freight run. Select **Watch full run** to pause or scrub it. The graph follows the displayed shutter and pairs the native target with speed from the host kinematic model. [Inspect the crossing](https://jeerun.github.io/loadwise-rover/?view=motion)

For a quick look at one QNX decision, open **What QNX controls** on the map and choose **When does QNX hold a route?** Select both input ages for the carrier’s Dispatch E to Shipping F trip. The 250 ms reply includes the route. The 251 ms reply holds the carrier at dispatch. Expand the exchange to read the original request and reply. [Open the recorded comparison](https://jeerun.github.io/loadwise-rover/submission/Shift-Review.html?view=route-check)

After sending two orders, download your file using **Save shift log**. In the factory showroom choose **Review a shift** and open that file. The **Awaiting placement** filter picks out vehicle handoffs still pending at export. Check the saved receiver inventory and the QNX route reply for the selected truck. For a current dispatch decision, check the vehicle on the active factory map. [Compare the two completed deliveries](https://jeerun.github.io/loadwise-rover/submission/Shift-Review.html) · [Review pending handoffs](https://jeerun.github.io/loadwise-rover/submission/Shift-Review.html?example=awaiting-placement)

For a first visit, watch Forklift 01 carry a 33 kg pallet from Packing D to Shipping F. Follow the same order from its recorded QNX route approval through arrival, then watch the operator release the pallet into receiving inventory. The player includes English captions. [Watch a delivery](https://jeerun.github.io/loadwise-rover/submission/First-Delivery.html) · [Offline player](../submission/First-Delivery.html)

For a placement job, open **Place cargo**. Pick **Storage shelf** to inspect a rack address or **Receiving table** to send the Shipping F reach truck from a stocked bay to a free stand. **Conveyor B** accepts a 30 kg parts case and shows when the outfeed must be emptied. **Freight shuttle** opens a three-position deck. Load and secure one consignment per position, choose a berth, then dispatch and watch RT1 from the factory map. Inspect the west lift to see the separately recorded P1 loading cycle. [Public placement controls](https://jeerun.github.io/loadwise-rover/submission/Fleet-Orders.html?workcell=floor) · [Public rail deck](https://jeerun.github.io/loadwise-rover/submission/Fleet-Orders.html?workcell=rail)

Open the map and press **Send delivery** to send a 33 kg pallet to Shipping F. For a different job, choose the load and receiving point first. The desk selects a compatible available vehicle. Follow its destination, countdown in simulation seconds and reason for waiting. The five-job shift and individual vehicle controls are also available. [Open the online fleet](https://jeerun.github.io/loadwise-rover/submission/Fleet-Orders.html) · [Open the offline edition](../submission/Fleet-Orders.html)

To receive two deliveries on one screen, send the default pallet to **Shipping F**, choose **New order**, then send another 33 kg pallet to **Packing D**. When both forklifts arrive, **Load handoffs** shows each destination, vehicle and order together. Choose either **Place pallet** button first. Each row stays visible while its vehicle unloads. For a shelf job, choose the 30 kg parts case and a Storage A shelf. Its handoff identifies the level and height.

You can keep choosing the next job while other vehicles unload. The desk publishes a polite screen-reader update when a load is ready, its receiver is blocked or placement completes. Each update identifies the vehicle, order and destination. Keyboard focus stays in the draft until you choose a handoff.

Open **Manual controls & order history → Save shift log** to download the current shift as JSON. You can save while vehicles are moving or after placement. Each order includes the route decision, QNX sequence, run ID and mode. Arrival and placement times use the browser simulation clock. A pending event has a null timestamp. Station inventory shows where the load was placed. [Example downloaded on the public desk](../results/endurance-review/factory-square/usability/online/shift-log.json)

Use **Zoom to section** on the fleet map to frame a department. Choose **A** to inspect the storage racks or **E** to find the outbound lift. Switch between **3D map** and **2D plan** to view the same section. **Whole map** returns to the six-department overview. Changing the view keeps the selected vehicle and its jobs. The roster provides pause and playback speed. **Other views** opens the route planner, freight rail, floor camera and driving practice.

Storage A accepts a parts case at two tested shelf heights, 259 and 679 mm. Outbound E has a separate station that raises a loaded carrier on its tyres. The recorded station reached a 950 mm tray height and refused a 1,200 mm request. The case stayed latched throughout this lift. [Shelf transfer measurements](../results/endurance-v2/shelf/README.md) · [Vehicle lift recording](../submission/Mixed-Floor-3D.html#lift)

For Shipping F, choose **4K rack camera**. Click a printed carton face in the photograph or use **Visible cartons** with the keyboard. **1:1** shows the captured pixels, and **Fit** restores the full view. For example, **F-N1-L3-B3** identifies rack N1, level 3, bay 3. The camera reports its base at 2.711 m. [Open the online rack camera](https://jeerun.github.io/loadwise-rover/submission/Shipping-Rack-Camera.html) · [Offline camera](../submission/Shipping-Rack-Camera.html)

Select **F-N1-L1-B1**, the leftmost carton on the lowest tier of rack N1, to open its measured pick. In this recorded workcell the box moves when it rests on both tines. Watch it settle onto the receiving stand before the fork withdraws. Compare the flat shelf to see why the same QNX binary withholds insertion. The 12 kg test mass applies to this study only. [Open the shelf pick](../submission/Shipping-Pick.html) · [Three physical trial records](../results/endurance-v2/shipping-pick/README.md)

Choose **Inspect lift truck pickup** to inspect the selected bay's measured result. You can select the box face or its visible address on the orange rack beam. **Open in fleet** opens the address on the 3D map. Select an idle, empty vehicle outside Shipping F and use **Request pick** to reserve the carton. Choose **Plan vehicle approach**, review the route and press **Send order**. The browser replays the QNX route admission. The physical rack trials begin with an aligned truck at the selected bay. [Wheeled forklift](../submission/Shipping-Forklift.html)

On a fresh floor, choose **Lift two pallets**. Forklift 01 carries a 33 kg pallet to Storage A and Forklift 02 takes another to Shipping F. Select **Place pallet** separately for each arrival. The operator controls a browser simulation of work orders. The linked twin-lift recording uses two free rigid pallets in a single Gazebo world and a QNX 8.0 guest that independently commands each mast. Its times and heights belong to that recording. [Recorded twin lifts](../submission/Twin-Lifts.html) · [Trace and run IDs](../results/endurance-v2/twin-forklift/README.md)

From the repository root, run `python -m operator_ui.export_factory_square --fleet --check`, `python operator_ui/export_twin_lifts.py --check`, `python -m gazebo_bridge.check_twin_forklift --check`, `node operator_ui/check_fleet_operations.mjs --check` and `node operator_ui/check_twin_lifts.mjs --check`. To acquire fresh UI evidence, pass the project Python executable and a Chrome executable in place of `--check`. The HTML files also open directly from disk.

Open **Ground freight** to follow a 120 kg order through the Outbound–Shipping doorway. Choose **2D plan** to locate the vehicle and its two parked bays. For a new browser assignment, select **Dispatch the fleet**, then **Send order** to send the preselected carrier to Shipping F. **Dispatch five jobs** starts the five-vehicle shift. [Ground delivery](../submission/Ground-Freight.html) · [Fleet map](../submission/Fleet-Dispatch.html) · [Geometry and native records](../results/endurance-v2/ground-freight/README.md)

Choose **See why it brakes** to step through braking, the full stop, restart and delivery. **Play run** follows the 33.8-second Isaac Sim recording at 25 frames per second. Open **Camera angles** for four 3840 × 2160 photographs, including the stopped vehicle and the released pallet in the receiving pocket. The images, speed chart and guest command share the same sample clock. [Camera poses and film frames](../results/endurance-review/factory-square/ground-optics/camera.json)

The four guided events open directly from the page, even before the movie downloads. Each shows a 1920 × 1080 frame extracted from the distributed film. The public player downloads and verifies the movie when playback or a timeline seek first needs it, then seeks within its local copy. This supports static hosts that stream the complete MP4 without byte ranges. [Guided frames and source samples](../results/endurance-review/factory-square/ground-optics/guide/frames.json)

From **Freight rail**, select **How do pallets reach the deck?** In West receiving, play the transfer or choose **Deck level** and **On shuttle** to inspect the source and receiver support at the sampled instants. **3D station** shows the five independently recorded Gazebo links. **Receiver displaced 180 mm** plays the separate QNX refusal. Run `python operator_ui/export_freight_loading.py --check` to verify the offline page against the native records. [Open the loading station](../submission/Freight-Loading.html) · [Reproduce the native and physical trials](../results/endurance-v2/freight-berth/README.md)

Opening the public factory takes the operator straight to the dispatch map. Choose a task and destination, then press **Send delivery**. The **Evidence** menu opens the showroom, films and recorded forklift decisions while the shift stays open. **Send a carrier** opens an aisle-level trip between Dispatch E and Shipping F. Pick a destination and send the vehicle, then watch it travel and dock. Drag the joystick or use WASD to take manual control. **Plan a route** shows the recorded QNX choices for the same 36 × 36 m site. The operator simulation runs in the visitor's browser. [Open the public factory](https://jeerun.github.io/loadwise-rover/) · [Open the local photographic entrance](../submission/Factory-Photographs.html)

The first photograph shows the 30 kg carrier at the registered Shipping F crossing, 10.56 s into its recorded trial. Use the camera strip to inspect the forklift and pallet from two angles, the articulated two-wheel Scout, or the whole court. **Inspect 4K** opens the selected original at one source pixel per display pixel. Drag, swipe or use the arrow keys to pan. **Fit** shows the complete frame, and **Original** opens the JPEG itself.

**Watch the browser drive** opens a short recording of the interactive shipping aisle. The separate 18.76 s Shipping F walkthrough and **Inspect the door and fault trials** lead to the original gate journal and measured clearance. The other vehicle photographs use registered poses from the separate mixed-floor equipment study. [Driving preview](../results/endurance-review/factory-square/driving/gate-drive.mp4) · [Camera and pose registration](../results/endurance-review/factory-square/isaac/camera.json)

| Mode | Where it runs | What the operator can do |
| --- | --- | --- |
| Dispatch the fleet | Visitor's browser | Assign vehicles, loads and destinations. See arrival estimates, place cargo and issue the next job. Workcell recordings show the separate physical lifts. |
| Freight rail | Browser playing recorded native QNX commands and host plant samples | Choose a berth, run a clear or obstructed trip, inspect the wheels, or scrub to the first berth release |
| Send a carrier | Visitor's browser | Send a dock-to-dock trip or override it using the analog stick or keyboard |
| Route planner | Browser reading the released guest journal | Inspect 186 pre-recorded admissions and holds |
| Live presenter dispatch | Owner's workstation and local QNX guest | Submit a new route request and receive a newly computed decision |
| Shipping F | Browser replay of Gazebo and QNX records | Inspect a crossing, actuator jam and obstruction with original timelines |

The original offline pages work from the repository or extracted kit with the existing directory structure. The [presenter instructions](../results/endurance-v2/square-dispatch-live/README.md) describe the separate same-origin loopback service.

On the fleet map, the carrier handles a 30 kg case and the forklift handles a 33 kg loaded pallet. A Scout visit tracks the two-wheel robot to its destination. Its 1 kg part transfer is a separate recorded workcell experiment. The lower and upper carrier shelf choices correspond to measured support heights of 0.259 m and 0.679 m. The public site opens a workcell summary. The private kit contains the underlying trials.

Select **RT1** on the fleet map to open the overhead freight shuttle. Choose **North packing berth → Send freight** for the 36.92 m trip. **At the bend** pauses the recorded run halfway around the turn. **Inspect car** follows the deck. **Whole site** and **2D plan** show the berths. In the separate eastbound straight trial choose **East shipping berth → Obstructed transfer**, then compare the guest's speed command with plant speed as the shuttle decelerates, waits and resumes. Each displayed speed and release flag comes from the selected sample. The 360 kg design load applies to this guided shuttle. [Open the rail workcell](../submission/Factory-Square.html#rail) · [Measured turn](../results/endurance-v2/rail-curve/audit.json) · [Straight and fault trials](../results/endurance-v2/rail-transfer/audit.json)

In **Other views → Drive the aisle**, **Follow rover** keeps the vehicle and the lane ahead in view as you steer. When backing, it shows more ground behind the vehicle. Use the camera menu to choose a view, drag the joystick or drive with WASD, and use Space to brake. **Factory map** returns to the dispatch desk when that desk launched the drive. [Drive online](https://jeerun.github.io/loadwise-rover/submission/Factory-Square.html#drive) · [Drive offline](../submission/Fleet-Orders.html#drive)

Select **Onboard front** to look outward from the scanner housing. Select **Onboard rear** to look behind the tail when backing into the bay. Both virtual cameras are mounted on the moving base link and keep their selected direction when you change gear. The front eye is 152 mm above the base-frame origin and the rear eye is 160 mm above it. The downward tilt of 4.5° and field of view are browser viewing assumptions. [Drive from the front camera](https://jeerun.github.io/loadwise-rover/submission/Factory-Square.html?camera=onboard-front#drive) · [Rear camera](https://jeerun.github.io/loadwise-rover/submission/Factory-Square.html?camera=onboard-rear#drive)

**Drive a carrier** in the showroom opens at the front scanner. Send the carrier to Shipping F or steer with the joystick. At the dock, select Dispatch E and the rear camera to watch the return. Both cameras reconstruct the static aisle from Isaac Sim color and depth captured at surveyed points. The current vehicle pose determines perspective on every frame. Where the captured surfaces give an incomplete view, the original 3D scene supplies the remaining geometry. QNX route authority and browser vehicle motion can be inspected separately in the driver. [Watch the 19-second round trip](https://jeerun.github.io/loadwise-rover/results/endurance-review/factory-square/driver-gallery/onboard-drive.mp4) · [Replay the opening logo](https://jeerun.github.io/loadwise-rover/?intro=replay)

**Floor cameras** follows the trip from the registered Dispatch, Gate and Dock photographs. Isaac depth images let the scene geometry in each exposure obscure parts of the moving rover. **Overhead** shows the placement in the aisle. **Front detail** looks back at the rover from outside. For offline driving, keep the shipped `results` directory next to `submission` so the photographic views can read their local assets. The archived `Factory-Square.html` in the kit reproduces the original driving film.

**At the wheel** in the showroom shows the 30 kg carrier at the recorded Shipping F gate crossing. Open either exterior angle at 3840 × 2160. The two smaller photographs open playable front and rear views. **4K still** opens the actual browser photograph. **Recorded pose in RTX** opens a separate Isaac rendering through the front lens at the Gazebo pose. The browser and physics recordings each have their own pose and command identity. [Open the driving gallery](https://jeerun.github.io/loadwise-rover/showroom.html#driverGalleryTitle)

## Reproduce the Shipping F rack camera

From the repository root, use the project Python to verify the archived 4K shutter and rebuild its offline selector. Keep the `submission` and `results` directories adjacent so the page can open the original JPEG. Open `submission/Shipping-Rack-Camera.html` directly in a browser.

```sh
python -m isaac_bridge.capture_shipping_stock --check
python -m operator_ui.export_rack_camera
python -m operator_ui.export_rack_camera --check
node operator_ui/check_rack_camera.mjs --check
```

To exercise the selector again, run `node operator_ui/check_rack_camera.mjs PYTHON CHROME` with the executable paths for project Python and Chrome. The test follows a selected carton into the fleet and checks that opening it issued no pick or travel order. To capture a fresh photograph, export the factory geometry and printed faces, then run the Isaac Sim camera in a new output directory. [Exact export and GPU capture commands](../results/endurance-review/factory-square/shipping-stock-optics/README.md#reproduce) · [Carton selection browser evidence](../results/endurance-review/factory-square/rack-camera/browser/browser.json)

## Stage the public site

From the repository root, run

```sh
python -m scripts.judge_photo_renditions --check
python -m scripts.judge_drive_assets --check
python -m scripts.stage_judge_site
python -m scripts.stage_judge_site --check
node operator_ui/check_judge_gallery.mjs --driver-gallery --check --stage build/judge-online/dist
python -m http.server --bind 127.0.0.1 --directory build/judge-online/dist 8090
```

Open [the staged site](http://127.0.0.1:8090/). Deploy the **contents** of `build/judge-online/dist` to a static HTTPS host. The root landing also works under a project-directory prefix. The public site has no live QNX endpoint.

The public map opens directly in a browser. Five secondary views reuse bytes from the same factory model and verify the SHA-256 of the assembled application before opening it. Their individual source hashes are in the stage manifest under `shared_page_application_sha256`. The local submission HTML retains its complete model. After editing one of those five views, run `python -m scripts.stage_judge_site --register-shared-pages --out build/new-judge-stage` in a fresh output directory and include the updated streams from `operator_ui/static/shared_pages`. The same command registers the gzip encoding of the delivery desk's extension (`Fleet-Orders-extension.bin`) after `submission/Fleet-Orders.html` changes. The stage never compresses at build time, because zlib, zlib-ng and the zlib builds of different systems encode the same bytes differently; it reuses each committed encoding only when it inflates to exactly the current bytes, so every Python and operating system stages the same files and manifest. For the stability charts, the two optional source archives restore all nine contact and applied-effort records. [Chart reproduction](../results/endurance-v2/shipping-loaded-turn/README.md)

For the existing public deployment, open Site project `appgprj_6b06ec7d75908191aca47baf56f9074b` and update its separate source checkout. Replace only that checkout's `dist/` contents with the verified stage, publish the new revision to the existing project, and check the public URL above on a phone and a desktop.

The inventory is explicit in `scripts/stage_judge_site.py`. The stage contains the photographic entrance, square map with browser driving, and Shipping F replay. It includes the signed native-resolution factory views, their uncropped responsive previews, the gate poster, the walkthrough, redistribution notices and a digest manifest. Each public object fits within 24 MiB. The camera receipt binds the original JPEGs to their render sources and recorded poses. The rendition receipt identifies the smaller 1280 px and 192 px copies used on the landing. [Rendition sources](../results/endurance-review/factory-square/gallery/renditions.json)

The five-camera release uses camera receipt SHA-256 `4884dad1585e352048597b7448f87e616ccc69a02e6670081fb1a713832d9886`. Desktop and phone comparisons preserve both public landing designs at the same viewport. [Desktop comparison](../results/endurance-review/factory-square/gallery/comparison/desktop.jpg) · [Phone comparison](../results/endurance-review/factory-square/gallery/comparison/phone.jpg) · [Chrome image checks](../results/endurance-review/factory-square/gallery/browser/browser.json)

Eight lightweight station pages preserve the map's workcell links. They identify the original run and describe its scope. `scripts/judge_workcells.py` builds these summaries from registered experiment identities. The full offline review kit carries the original historical applications.

The portable stage check verifies the entire public inventory, page hashes, linked asset paths, original image and film receipts, per-object limit and total size. It scans the published pages and decoded embedded survey/dispatch records for private paths, credentials and private network addresses. A release directory containing an unregistered file fails the gate.
