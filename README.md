# LoadWise Rover

[Open the factory control room](https://jeerun.github.io/loadwise-rover/). The home link opens the dispatch map. To watch the 120 kg freight crossing, select **Evidence → Freight crossing · recorded replay**.

**See what the dispatched vehicle sees.** Send a delivery and select its camera tile in the upper-right corner of the map. The lens follows the vehicle as it turns. Switch between the five vehicles along the bottom, or select the map thumbnail to return to the same shift. On a phone, select **Expand map** to show the cameras. [Open the interactive map](https://jeerun.github.io/loadwise-rover/submission/Fleet-Orders.html?drive=curves)

On the dispatch map, select a moving forklift and press **Stop** in its map or front-camera controls. Both views follow the truck as it brakes. Press **Resume** when you want it to continue. The operator controls act on browser motion for the dispatched order.

**A delivery van is approaching Packing D.** Watch from the road or the carrier's front camera as it yields to the van. Try the same approach with an empty road or a missing crossing signal. [Open the interactive crossing](https://jeerun.github.io/loadwise-rover/submission/Mixed-Traffic.html)

Select **Cable & ramp** in the north aisle of Packing D on the factory map. The floor camera opens over the map. Choose **Cable cover** or **Service ramp**, then **Play** to see a carrier cross with a 30 kg load. The speed approved by QNX and the measured speed follow the displayed frame. [Open the factory map](https://jeerun.github.io/loadwise-rover/submission/Fleet-Orders.html?drive=curves) · [Full terrain replay](https://jeerun.github.io/loadwise-rover/submission/Packing-Fleet.html#cable)

**Dispatch from one factory map.** Pick a receiving berth, zoom to its workcell or follow a moving forklift through Packing and Shipping. The department markings, machine service areas and loading docks are visible from the map and the vehicle cameras. [Open the factory](https://jeerun.github.io/loadwise-rover/submission/Fleet-Orders.html?drive=curves) · [Watch the factory run](results/endurance-review/twin-mobile-pick/factory-environment/LoadWise-factory-floor.mp4)

**Run two forklifts.** Follow a loaded truck around the corner with both arrival estimates in view. Select **Forklift 02** to follow the second load, **Expand camera** for a closer look, or **Two front cameras** to compare their approaches. Choose which pallet to unload first. Each truck moves in the browser using its own recorded QNX route admission. [Start both deliveries](https://jeerun.github.io/loadwise-rover/submission/Run-Forklifts.html)

In the exterior view, watch the front and rear wheels steer as the truck slows and arcs around the loading bay. The apron reflects the moving load. The film follows a complete corner at normal simulation speed. [Watch the browser run](results/endurance-review/twin-mobile-pick/curved-travel/LoadWise-factory-run.mp4) · [Inspect its trajectory](results/endurance-review/twin-mobile-pick/curved-travel/turns.json)

**Watch a 120 kg carrier brake.** At a shipping crossing, the native command drops to zero while the carrier still rolls. Pause or scrub the recorded Isaac camera to compare the command, host speed and native request/reply at the frame on screen. [Open the crossing camera](https://jeerun.github.io/loadwise-rover/?view=motion)

**Send a delivery from one factory map.** The pickup, receiver and available vehicle appear together before you send. Press **Send delivery** to dispatch the prepared pallet to Shipping F. **Find on map** locates its forklift. Drag the floor to pan. Scroll or pinch at a shelf to zoom. **Find a box** searches the inventory. **ETA & QNX** shows the arrival estimate for the selected vehicle and the latest fleet route decision. Choose a second load and receiver to watch two jobs on the same map. Vehicle motion runs in the browser using recorded QNX route decisions. Each rack pickup opens a separate recording of the native commands and measured motion. [Open the factory control room](https://jeerun.github.io/loadwise-rover/) · [Offline control room](submission/Fleet-Orders.html) · [Inspect a top-tier pickup](submission/Pallet-Rack.html?carton=F-N2-L3-B5&view=carry) · [Rack replay online](https://jeerun.github.io/loadwise-rover/submission/Pallet-Rack.html?carton=F-N2-L3-B5&view=carry)

**First delivery.** Follow one 33 kg pallet from Packing D to Shipping F. The captioned walkthrough shows the route decision, the view from the moving forklift, and the operator placing the load at its receiver. [Watch the delivery](https://jeerun.github.io/loadwise-rover/submission/First-Delivery.html) · [Try the same order](https://jeerun.github.io/loadwise-rover/submission/Fleet-Orders.html)

**Would QNX release the carrier?** For the same trip from Dispatch E to Shipping F, compare the guest’s route reply at the 250 ms input-age limit with its reply at 251 ms. The plan shows the waypoints returned in the selected reply. [Compare the two recorded decisions](https://jeerun.github.io/loadwise-rover/submission/Shift-Review.html?view=route-check)

**Review a shift.** Compare when each forklift arrived and when its pallet entered receiving inventory. Choose **Awaiting placement** to find a truck that still held its load when the operator saved the log. Each order shows its receiving point and the recorded QNX decision for its route. You can open your own **Save shift log** file in the same view. [Compare two completed deliveries](https://jeerun.github.io/loadwise-rover/submission/Shift-Review.html) · [Inspect pending handoffs](https://jeerun.github.io/loadwise-rover/submission/Shift-Review.html?example=awaiting-placement)

For an offline review, extract the kit and open `submission/Fleet-Orders.html` in Chrome or Edge. Keep the `results` folder beside `submission` so the onboard cameras and workcell recordings can load. [Offline fleet desk](submission/Fleet-Orders.html) · [English judge film](submission/LoadWise-Rack-Dispatch.mp4) · [Extended equipment tour](submission/LoadWise-Factory-Tour.mp4) · [LWFC film: three registered QNX 8.0 runs, 2:50](submission/LoadWise-Factory-Control.mp4)

*Earlier text of the LWFC film link above (December 1, before the independent review of the film):* "[LWFC judge film: one registered QNX 8.0 shift, 2:50](submission/LoadWise-Factory-Control.mp4)"

**A QNX security policy around the factory's process set.** On a separate development guest, a QNX 8.0 security policy (the policy floor's single-type policy with three development add-ons, pushed with `secpolpush`) was in force while all seven LWFC processes ran as one security type (`on -T lwfc_t`), and the full 10-minute shift completed 12 of 12 orders with the checker passing. A probe of a type the policy gives no connect rule was refused reading the fleet table, and a probe with that rule was answered. This is a demonstration, not a registered run. [Shifts under the policy](results/lwfc-policy-shift/README.md) · [Recorded terminal session](results/lwfc/demo/pages/demo-terminal-policy-20261202t002253z.html) · [Policy and its limits](results/lwfc-policy/README.md)

*Earlier text of the first sentence above (pushed at `ed6c9d0`, corrected after an independent review):* "On a separate development guest, a QNX 8.0 security policy pushed with `secpolpush` confined all seven LWFC processes to one security type (`on -T lwfc_t`), and the full 10-minute shift still completed 12 of 12 orders with the checker passing."

**Can the truck pick from the orange rack?** At bay B4 a loose 4 kg timber pallet gives the forks access under a 12 kg carton. The native QNX controller drove the truck in, lifted both bodies from the intact shelf and set them down 1.886 m away. With the same carton directly on the board, the guest withheld insertion. The B4 installation moves the adjacent packing bench 2.02 m south to clear the approach. [See bay B4](submission/Shipping-Forklift.html?carton=F-N1-L1-B4) · [Forklift desk online](https://jeerun.github.io/loadwise-rover/submission/Shipping-Forklift.html?carton=F-N1-L1-B4) · [Native results and layout](results/endurance-v2/shipping-pallet-pick/README.md)

**Choose a carton for the lift truck.** At Shipping F, a four-wheel forklift drives into a stock rack, lifts a free 12 kg carton and reverses to a receiving stand. On the two slotted shelves, B1 and B5, the truck transported the carton 1.886 m in independent simulations. Select an address to see its film, the native QNX wheel and mast commands, and the measured contacts as the truck withdraws its forks. [Offline desk](submission/Shipping-Forklift.html) · [Open the forklift desk online](https://jeerun.github.io/loadwise-rover/submission/Shipping-Forklift.html) · [Trial records](results/endurance-v2/shipping-mobile-pick/README.md)

The rack photograph registers 30 carton addresses. Select a box, tap its visible address strip on the orange beam, or use the list. **Open in fleet** carries that address into the dispatch planner. The forklift desk identifies the addresses with a measured pickup, a recorded refusal or inventory information only. A fixed fork station at B1 is available as a separate experiment. [Rack photograph](submission/Shipping-Rack-Camera.html) · [Rack camera online](https://jeerun.github.io/loadwise-rover/submission/Shipping-Rack-Camera.html) · [Fixed fork station](submission/Shipping-Pick.html) · [Outbound E vehicle lift](submission/Mixed-Floor-3D.html#lift)

[**What QNX controls**](submission/QNX-Coverage.html) collects the native decisions across the factory, vehicles and operating-system studies. Each entry identifies the decision the guest made, what the host did, and where to inspect the observed result. [Offline edition](submission/QNX-Coverage.html) · [QNX evidence online](https://jeerun.github.io/loadwise-rover/submission/QNX-Coverage.html)

## Build and run on QNX 8.0

The native programs are C++17 sources built with the QNX SDP 8.0 `q++` driver for the `gcc_ntox86_64` target and run on a QNX OS 8.0.0 x86_64 guest. The repository contains no SDP files, QNX libraries or built executables. Build output goes to the Git-ignored `build/` folder.

**1. Cross-build.** On Windows with an entitled QNX SDP 8.0 in `%USERPROFILE%\qnx800` and the project environment from `scripts\bootstrap.ps1`, run these commands in `cmd.exe` from the repository root:

```bat
call "%USERPROFILE%\qnx800\qnxsdp-env.bat"
q++ -Vgcc_ntox86_64 --version
.venv\Scripts\python.exe runtime/build.py --qnx-target gcc_ntox86_64
.venv\Scripts\python.exe runtime/build_scout.py --qnx-target gcc_ntox86_64
```

`runtime/build.py` writes the LW1 `governord` and LW2 `route_governord` services, the route and protocol checks, and the IPC timeout and receiver-supervision fixtures to `build/gcc_ntox86_64/`. `runtime/build_scout.py` adds the Scout governor, the status resource manager behind `/dev/loadwise/scout` and its probe. It records source and binary SHA-256 digests in `scout-build.json`. On November 27, 2026 these commands completed on the project workstation. `q++` reported GCC 12.2.0, and the outputs were x86-64 ELF executables with the `/usr/lib/ldqnx-64.so.2` interpreter. The factory workcells have their own registered builds and deployments. [Native build and IPC](docs/ENDURANCE_NATIVE.md)

**2. Deploy to a guest.** This step needs the target owner's licensed guest. It is summarized here from the runbooks and was not repeated for this section. Build a VirtualBox image with `mkqnximage --type=vbox --arch=x86_64 ... --build` and pin its SSH host key. Then run `runtime/target_proof.py` with `--bundle build/gcc_ntox86_64`. The runner checks that `uname` reports QNX 8.x on x86_64, copies the executables to a new `/tmp/run-lw-*` directory and compares their SHA-256 digests. It then runs the native checks, the reply-blocked timeout fixture and, with `--dock` and `--faults`, the 1-D docking and fault trials. The recorded guest reported QNX 8.0.0, x86pc, x86_64 on VirtualBox 7.2.22. [Windows VirtualBox target](docs/QNX_VM_WINDOWS.md) · [Native proof runner](docs/TARGET_PROOF.md) · [Guest session runbook](docs/QNX_RUNTIME.md)

**3. Verify without a guest.** These commands need Python 3.11 or newer and a host C++17 compiler. They check the archived guest receipts, journals and recorded decisions offline, some against host builds of the same sources. They do not contact a QNX target. On Windows, `python scripts/host.py test` replaces `make test`. The `core` job of [Host verification](.github/workflows/host.yml) runs these checks and the other offline QNX verifiers on every pull request.

```text
make test
python runtime/build.py
python -m unittest discover -s runtime -p test_target_proof.py -v
python results/native-recheck-20261124/verify.py
python runtime/check_route_observer.py results/qnx-route-observer/trials
python runtime/check_scout_interference.py --check
python -m runtime.check_factory_traffic --negative --check
python -m gazebo_bridge.check_square_dispatch --check --negative
python -m runtime.west_dock_intake --check --negative
python runtime/lwfc/gen_model.py --check
python runtime/lwfc/build_lwfc.py --host
```

**QNX factory control (registered study).** LoadWise Factory Control (LWFC) runs the whole Transfer Court factory from one supervised QNX process set. `lwfc_super` spawns and respawns `lwfc_traffic`, three equipment cells, the UDP gateway and the `/dev/lwfc` resource manager. In the 18 registered runs of December 1 on the QNX 8.0 guest, a VirtualBox virtual machine, it decided traffic and the Shipping F door, West lift and Production B conveyor, while a host kinematic plant moved only under its leases. `results/lwfc/plan.json` was registered at 2026-12-01T12:02:11Z, before those runs. Registered batch 2 passed 9 of 9; batch 1 passed 8 of 9, its gw-kill run failing the 500 ms lease-expiry limit on a host-clock tie. The last two commands above build the core and run its host tests; they are not QNX evidence. [Registered study](results/lwfc/README.md) · [Replay of the registered shift](submission/Factory-Control.html#incident)

*Earlier text of this paragraph (before registration on December 1):* "**QNX factory control (draft study).** LoadWise Factory Control (LWFC) runs the whole Transfer Court factory from one supervised QNX process set. `lwfc_super` spawns and respawns `lwfc_traffic`, three equipment cells, the UDP gateway and the `/dev/lwfc` resource manager. In the development pilots on the QNX 8.0 guest, it decided traffic and the Shipping F door, West lift and Production B conveyor, while a host kinematic plant moved only under its leases. The plan is not yet registered, so no registered run exists. The last two commands above build the core and run its host tests; they are not QNX evidence."

## Explore the factory

**Why lower the forks before turning?** In two independent runs, the same modeled truck carried a 12 kg carton on a 4 kg pallet and requested the same turn at 1.50 s. The QNX guest granted the low-fork run immediately. In the high-fork run, it commanded zero speed while the mast lowered and granted the turn at 13.72 s. The truck finished upright in both runs on the level pad. [Native decisions and Gazebo measurements](results/endurance-v2/shipping-loaded-turn/README.md#when-qnx-granted-the-turn) · [Wheel loads and command timeline](results/endurance-v2/shipping-loaded-turn/loaded-turn.png)

**Run a factory shift.** Choose **Dispatch five jobs**, then select a robot on the map. An amber ring marks it. The strip below the map shows where it is going, how many simulation seconds remain or which vehicle it is waiting for. On arrival, use that same strip to place the load or choose the next destination. **Lift two pallets** starts two forklift orders. A separate Gazebo recording shows the native QNX 8.0 controller raising two independent 33 kg pallets and holding one bay when its load is displaced. [Operate the fleet](submission/Fleet-Dispatch.html) · [Dispatch planner online](https://jeerun.github.io/loadwise-rover/submission/Fleet-Dispatch.html) · [Inspect the measured lifts](submission/Twin-Lifts.html) · [Freight lifts online](https://jeerun.github.io/loadwise-rover/submission/Twin-Lifts.html)

**Automated material handling in one factory.** Choose a load and destination. The fleet covers transport, shelf handling and narrow-aisle service. Each workcell identifies its own controller and measured outcome. Start with one delivery from Outbound E to Shipping F. A low-lift AGV moves a 120 kg pallet between two marked side bays, travelling through the existing doorway. Compare the open aisle with an occupied doorway to see when QNX stops the vehicle and when it authorizes delivery. [Open the floor delivery](submission/Ground-Freight.html) · [Ground freight online](https://jeerun.github.io/loadwise-rover/submission/Ground-Freight.html) · [Route and native evidence](results/endurance-v2/ground-freight/README.md)

[![The low-lift vehicle carrying its crated pallet past the outbound shelves in the recorded doorway trial](results/endurance-review/factory-square/ground-optics/approach.jpg)](submission/Ground-Freight.html) [Ground freight online](https://jeerun.github.io/loadwise-rover/submission/Ground-Freight.html)

Press **See why it brakes**. At **16.72 s**, QNX commands zero while the 120 kg load is still moving at **0.90 m/s**. Press the same button again to see the vehicle stationary and then permitted to restart. **Play run** follows the original command journal through the handoff. **2D plan** locates the vehicle at the displayed time. The four UHD photographs and 1080p passage use the same vehicle geometry as **3D floor**. [Camera records and reproduction](results/endurance-review/factory-square/ground-optics/) · [Local desk](submission/Ground-Freight.html)

**How does freight reach the elevated rail?** At West receiving a floor-flush lift raises a 120 kg loaded pallet to a 2.88 m deck. A separate pusher slides the pallet into the first position while the receiver stays parked. Scrub the Gazebo recording, switch to the 3D station or displace the receiver to inspect the QNX hold. The proposed powered pallet truck supplies the ground inlet. [Inspect West receiving](submission/Freight-Loading.html) · [Freight loading online](https://jeerun.github.io/loadwise-rover/submission/Freight-Loading.html) · [Native decisions and physical trials](results/endurance-v2/freight-berth/README.md)

[**Open the dispatch map**](submission/Fleet-Dispatch.html) · [Dispatch planner online](https://jeerun.github.io/loadwise-rover/submission/Fleet-Dispatch.html)

At the West lift, does changing the aisle help more than changing the route? In matched QNX trials with a 23 kg order, the original route needed 27 reversals. A route adjustment cut that to 24. A 2.76 m² turning pocket cut it to 4 and saved 6.04 simulated seconds. [Compare the three approaches](results/endurance-v2/west-apron-study/README.md)

In the follow-up wheel-contact test, the loaded truck finished facing across the required approach. A guided fixture starting already aligned placed the same order on all three pallet runners. Open the traces to see where the truck test ends, when the deck takes the load, and why the commissioned lift holds this order. [West docking and fork withdrawal](results/endurance-v2/west-dock-interface/README.md)

The two cargo carriers, two forklifts and service Scout can take separate assignments. To create one, select a vehicle and choose **Edit order** beneath the map. Choose the receiving point and load. A storage order also takes a shelf level. **Send order** confirms the assignment. [Local map](submission/Fleet-Dispatch.html) · [Operator guide](docs/JUDGE_DRIVE.md)

[![Five vehicles on the factory dispatch map. CV2 has a 30 kg case bound for the upper shelf at Receiving A and is waiting for FL1.](results/endurance-review/factory-square/fleet/desktop.jpg)](submission/Factory-Square.html#fleet) [Factory floor online](https://jeerun.github.io/loadwise-rover/submission/Factory-Square.html#fleet)

For a first order, select **CV2 · Endurance 02**, choose **Parts case · 30 kg**, tap **A · Parts storage** and select **Upper shelf · 679 mm**. Press **Send order**. The manifest shows the assigned vehicle and receiving height. **Recorded handling** opens the separate shelf transfer experiment. [See the same orders on the 2D plan](results/endurance-review/factory-square/fleet/desktop-plan.jpg)

**Move three pallets around the corner.** The suspended freight shuttle serves North packing through a 90° bend in the east arcade. Choose **Freight rail → North packing berth → Send freight**. At **At the bend**, inspect the two bogies steering under one rigid 4.40 m deck. QNX began slowing the 360 kg design load before the leading bogie entered the curve. The measured speed stayed at or below 0.593 m/s while either bogie was on the bend. Release at North packing was first permitted at 40.96 s. [See the turn](submission/Factory-Square.html#rail-bend) · [Factory floor online](https://jeerun.github.io/loadwise-rover/submission/Factory-Square.html#rail-bend) · [Native curve run and samples](results/endurance-v2/rail-curve/audit.json)

The separate 19.65 m straight commissioning route serves East shipping. In that test QNX first permitted release at 17.36 s in either direction, and at 20.94 s after an obstruction cleared. Both studies used a host longitudinal model with finite acceleration and braking. The three 120 kg pallet masses are design inputs. Structural capacity and physical pallet exchange at these berths require separate tests. [Straight-rail trials](results/endurance-v2/rail-transfer/audit.json)

The default driving view follows the delivery through three fixed factory cameras. At the shutter, brake to see the case latches, lift pivots and front sensors under the same lighting as the reference photograph. Steering, wheel rotation and vehicle position follow the visitor's controls. [Play the drive](submission/Factory-Square.html#drive) · [Factory floor online](https://jeerun.github.io/loadwise-rover/submission/Factory-Square.html#drive) · [Watch a keyboard-driven crossing](results/endurance-review/factory-square/driving/gate-drive.mp4)

**Follow one 30 kg carrier.** In the shipping aisle select Shipping F, then **Send carrier**. It drives through the shutter and brakes at the receiving bay. Select Dispatch E to send it back. Drag the joystick or use WASD to take over. The brake pedal and Space stop the vehicle. Public dispatch uses recorded QNX route decisions and browser-local motion. The presenter workstation can request a fresh route from its QNX guest. [Open the judge experience from the checkout](submission/Factory-Photographs.html) · [Inspect the dispatch and takeover check](results/endurance-review/factory-square/driving/practice.json)

**Which factory moves can a robot take over?** LoadWise lets a line engineer choose a load and a receiving station, check which vehicle and aisle can serve the job, and inspect what happens at a door, conveyor or shelf. The prototype runs dispatch and motion decisions on QNX 8.0 and tests the resulting machinery in simulation.

**Choose a route on the 36 × 36 m factory floor.** The six departments face a transfer court with an east and a west access aisle. Switch between the 3D view and the 2D plan, select a machine and choose its pickup and destination. Closing the shipping gate changes the Endurance carrier's E-to-F route from 6.70 m to 47.40 m in the recorded QNX planner. Blocking the east access as well holds it at origin. Select equipment to open its original physical trial. [Open the square factory offline](submission/Factory-Square.html) · [Native route decisions](results/endurance-v2/square-dispatch/README.md) · [Survey and door-width tests](results/endurance-v2/square-layout/README.md)

[![Loaded Endurance carrier crossing the shipping gate, with stocked racks and the drain under the threshold](results/endurance-review/factory-square/isaac/carrier.jpg)](submission/Fleet-Orders.html) [Control room online](https://jeerun.github.io/loadwise-rover/)

The hero camera shows the registered 30 kg case crossing Shipping F at 10.56 simulated seconds. Isaac Sim rendered the nine recorded carrier link poses. The gallery also includes the articulated Scout, the loaded forklift and the complete factory. [4K factory overview](results/endurance-review/factory-square/isaac/square.jpg) · [Five cameras and matched comparison](results/endurance-review/factory-square/isaac/README.md)

The floor locates a pallet forklift, two-wheel Scout, two cargo carriers, pick arm, lift table, roller infeed and dispatch truck. The square layout records how the workcells fit together. Open a workcell replay to inspect its measured motion on its own clock. [2D plan](results/endurance-review/factory-square/browser/plan.jpg) · [Close view of the transfer court](results/endurance-review/factory-square/isaac/court.jpg)

**Open the factory map and follow a loaded carrier through Shipping F.** The east shipping bay adds 178.80 m² to the existing site. Choose a floor plan or orbit the 911.88 m² factory, then inspect the transfer door between Outbound E and Shipping F. The trial starts with a 30 kg case secured to the carrier at the E approach. Watch the door, mechanical lock and vehicle on one Gazebo clock and inspect the command sent by QNX at that instant. [Open Shipping F locally](submission/Shipping-F.html) · [Run the workcell or verify its recordings](results/endurance-v2/shipping-door/README.md)

![The loaded carrier entering the surveyed Shipping F gate with the shutter raised and the upper lock engaged](results/endurance-review/shipping-door/isaac/passage.jpg)

At 10.56 simulated seconds QNX approved 0.660 m/s and Gazebo measured 0.659 m/s. The photograph uses those recorded body and door positions. Select **Mechanical jam** to see the same controller hold the carrier 0.621 m short of the obstructed gate. [Watch all three door recordings](results/endurance-review/shipping-door/tour/dispatch.mp4) · [Inspect the surveyed floor plan](results/endurance-review/shipping-door/browser/plan.jpg) · [RTX camera and command](results/endurance-review/shipping-door/isaac/camera.json)

**Can the rover leave with its replacement battery?** Drive the four-wheel service carrier into the E dock, follow the old and new 6 kg packs, and inspect the station and driving decisions made on QNX 8.0.0. In the recorded simulation the carrier drove another 1.058 m with the accepted pack. With the wrong ID it stayed at the dock. The experiment uses a dedicated side-loading carrier and the same factory coordinates as the dispatch floor. [Open the mobile battery replay](submission/Mobile-Battery.html) · [Native replies and contact evidence](results/endurance-v2/mobile-battery/native-audit.json)

Choose a factory vehicle, its destination and its route. The offline dispatch desk combines a 733 m² survey with separate, inspectable QNX 8.0 and Gazebo experiments. Select the pallet forklift for pallet handling, the four-wheel carrier for a 30 kg case, or the balancing Scout for the narrow service lane. Each recorded workcell includes its own timeline and measurements. [Open the 3D and 2D dispatch floor](submission/Mixed-Floor-3D.html) · [Forklift, carrier and Scout photographs](submission/Mixed-Floor.html) · [Run an exported assignment](results/endurance-v2/dispatch-sheet/README.md)

![Isaac RTX photograph of the registered packing workcell with the forklift, cargo carrier and Scout](results/endurance-review/mixed-floor/floor.jpg)

[Watch the 29-second factory walkthrough](results/endurance-review/mixed-floor/tour/dispatch.mp4) · [Inspect the six source recordings](results/endurance-review/mixed-floor/tour/receipt.json)

**Watch a decision change the machine.** At the battery service dock, a simulated 6 kg replacement pack reaches the same physical backstop in two trials. The QNX process authorizes the correct pack for release at 10.86 s. A mismatched ID holds the other trial at the identification check. The fixed station models guides, cassettes, latch and contact. Its electrical acknowledgements are simulation inputs. [Battery station replay](submission/Mixed-Floor-3D.html#battery) · [Physical trial](results/endurance-v2/battery-exchange/report.json) · [Guest messages and watchdog](results/endurance-v2/battery-exchange/native-audit.json)

[Open the recorded factory control room](submission/index.html#control-room) to switch between the 3D hall and a 2D floor survey, select a receiving station, scrub the speed trace and inspect a native QNX command. Download the linked HTML files into one folder to use the offline workstation. [QNX-controlled Scout transfer](submission/Industrial-Scout.html#native-transfer) · [Cable and service ramp](submission/Floor-Course.html) · [Watch the Scout fall and self-right](submission/Recovery.html#self-right) · [Recorded vertical hop](submission/Recovery.html#hop) · [Inspect the Scout body and drive](submission/Recovery.html#finishReview)

**Which load position and motion policy will get a 30 kg parts case to its receiving station on time?** LoadWise lets a factory engineer choose a station on a 3D floor plan, set the deck height and compare recorded deliveries on a level factory floor. A native QNX 8.0 governor decides the carrier's allowable motion. GuardianLab connects that decision to the wheel actuation and the physical outcome.

[![A carrier with an orange 30 kg case reaches the packing deck while three loaded carriers wait beside the roller line](results/endurance-review/packing-map/studio/fleet.jpg)](submission/Packing-Fleet.html)

**Follow the orange case through the east door.** At 3.20 s the front wheels reach the protected cable. At 4.50 s they reach the ramp. Open the film or step through the 2D record to inspect the QNX speed approval and the torque applied at each wheel. The teal cases mark the three carriers parked in the same trial. [Offline film and telemetry](submission/Packing-Fleet.html) · [4K factory views](results/endurance-review/packing-map/README.md) · [Close-up of a raised load in the turn](results/endurance-review/working-hero/README.md)

**Compare the original onboard lift.** Open the offline carrier workcell in Chrome or Edge and select **Watch shelf placement** or **Watch conveyor handoff**. In **Control room**, choose **A · Parts store** or **B · Production line**. Open **Workcell**, lock the case on the 260 or 680 mm deck and set a delivery-time budget. The job sheet shows which recorded trials qualify. [Carrier workcell](submission/index.html#floor) · [Original 2:40 lift film](submission/Factory-Transfer.mp4) · [Captions](submission/Factory-Transfer.srt) · [Judge’s guide](docs/JUDGES.md)

**The Scout can place a part on another stand.** In the native transfer, two QNX 8.0 processes exchanged 2,700 state and command messages. The approved wheel torque, grip and lift targets moved a free 1 kg case onto stand B. Gazebo observed first receiver contact at 17.790 s. [Native command and contact evidence](results/shoulder-transfer/QNX.md)

In a separate host-controlled Gazebo trial, the 70.964 kg balancing Scout carried a free 1 kg case between two independent stands. The case moved 0.720 m and remained on the receiver after both hands opened and the robot withdrew. At half the physics step it moved 0.723 m. With the hands open throughout, it stayed on the pickup stand. The same page also contains the separate pickup experiment with native QNX wheel control. [Recorded stand-to-stand transfer](submission/Industrial-Scout.html#transfer) · [Three trials and reproduction](results/shoulder-transfer/README.md) · [Native pickup and load limits](results/scout-shoulder-v2/PHYSICS.md)

| Inspect | What happened in the simulator |
|---|---|
| [Four carriers at the packing entrance](submission/Packing-Fleet.html) | See one loaded carrier drive through the east doorway, cross the cable cover and climb onto the packing deck. Three loaded carriers wait alongside in the same world. The pass took 8.74 simulated seconds through the final settled sample. Each carrier carried 30 kg. [Physical record and guest identity](results/endurance-v2/portal-fleet/README.md) |
| [Send the case to storage or the production line](submission/index.html#shelftransfer) | At Receiving A, a pusher moved the free case onto the raised shelf. At B, native command 443 started the conveyor at 8.84 s, after the pusher cleared. The belt carried the case another 0.418 m. An occupied receiver held both drives at zero. Each post-dock trial starts level and at rest from a recorded arrival. [Inspect the first conveyor permit](submission/index.html#conveyor) · [Five physical handoffs](results/endurance-v2/shelf/README.md) |
| [The same load, two policies](submission/index.html#decision) | At Receiving B the nominal policy rolled the raised, right-offset carrier at 2.92 s. The payload-aware governor docked it in 5.72 s. At 2.54 s the route requested 3.150 m/s, QNX command 183 approved 1.544 m/s and Gazebo measured 1.507 m/s. [Paired films and camera sources](results/endurance-review/README.md) |
| [Two deliveries, one passing bay](submission/index.html#traffic) | Inspect both 30 kg loads on one clock. The map, measured speeds and native lane and speed permits follow the selected command. Both carriers arrived by 11.68 s with the rolling pass or 13.44 s with a reserved stop. Select **Occupied bay** to inspect braking after the first zero-speed permit. [Watch the pass](results/endurance-review/passing-bay/passing-bay.mp4) · [Five native traffic trials](results/endurance-v2/traffic/README.md) |
| [Loss of motion authority](submission/index.html#fault) | A genuine QNX producer exit occurred while the carrier was moving. The independent host command lease expired 72.15 ms after the stop request. Gazebo continued integrating while finite braking stopped the vehicle short of delivery. [Target receipt and physical trace](results/endurance-v2/native/raised_offset-adaptive-loss/) |

QNX OS 8.0.0 x86-64 ran the C++ controller in a virtual guest. Gazebo Harmonic/DART on the Windows host integrated the plant. Isaac Sim 6.2 on an RTX 5080 rendered recorded poses. The three 61.64 kg configurations have equal mass, different centers of mass and mechanically locked trays. Current evidence covers simulated factory transfers with a known rigid payload. [Measured results and limitations](results/endurance-v2/README.md) · [Native build and IPC](docs/ENDURANCE_NATIVE.md) · [Physics checks](results/endurance-v2/physics/README.md)

**Where the vehicles work.** A four-wheel carrier can deliver to the storage shelf at A or to the production conveyor at B. The two-wheel Scout covers the service aisle at C. Select **D · Packing annex** to explore the east extension. It increases the mapped floor from 286.08 to 464.88 m². **Connecting doorway** shows how the two rooms meet. The four-carrier trial uses the doorway's factory coordinates. **Shared traffic aisle** opens the separate passing-bay experiment with two moving carriers in their own local frame. [Factory control room](submission/index.html#control-room) · [Packing annex](submission/index.html#packing) · [Track both moving carriers](submission/index.html#traffic)

### Reproduce the review

From the repository root, run these checks with Python 3.11 or newer. They use the committed records and the standard library. For a new licensed target run, follow the native build and deployment instructions. [New teammate quickstart](START_HERE.md) · [Setup and roles](docs/TEAM_ONBOARDING.md) · [Sources and asset licenses](docs/ASSETS.md) · [Project license](LICENSE)

```text
python operator_ui/export_endurance.py --check
python -m runtime.check_factory_traffic --negative --check
python isaac_bridge/check_endurance_media.py
python isaac_bridge/check_factory_pass.py
python -m gazebo_bridge.check_shoulder_transfer --raw
```

<details>
<summary>Historical studies · earlier cargo chassis, two-wheel Scout, driving practice and original GuardianLab campaigns</summary>


A warehouse engineer moves the same 30 kg box from a low central mount to a higher, offset rack. How quickly can the rover still deliver it? LoadWise runs the mission with a **QNX 8.0 motion governor**. GuardianLab records the request, the command QNX approved and the motion the physics engine measured, so the engineer can compare racks and replay a failure.

The workstation's optional screening room plays native 4K camera originals and keeps the lossless frames for editing. The offline console below carries its own 1080p films. [4K capture guide](docs/MASTER_CAPTURE.md)

[![Raised-offset rover in the Turn camera beside its recorded QNX decision](results/rover-site/desktop-warehouse-turn.jpg)](submission/LoadWise-Rover.html#cargo/warehouse)

**Inspect a native decision.** Download or clone the repository and open `submission/LoadWise-Rover.html` locally in Chrome or Edge. The **Turn** camera shows the raised-offset rack at 3.80 simulation seconds. The rover requests **3.150 m/s**, QNX approves **0.990 m/s**, and Gazebo measures **0.993 m/s**. Expand **Command & payload details** to follow state **189** into command **235**. **Guest terminal** opens the target transcript. **Controller loss** shows a separate run in which the host took over braking. [Phone view](results/rover-site/mobile-warehouse-turn.jpg) · [Camera and sample provenance](results/rack-cassette/README.md) · [Watch the 2:46 judging film](submission/Core-Trials.mp4) · [Judge’s guide](docs/JUDGES.md)

**Raise the same load.** In **Warehouse → Floor monitor**, select **High deck** and **Turn entry**. The camera follows the measured poses of the 52 kg vehicle. At 8.54 simulated seconds QNX approves 1.004 m/s and Gazebo measures 1.011 m/s. Select **Low deck** to see the same 30 kg case on the same route, with 1.371 m/s approved at its own turn entry. **Floor plan** follows the selected run from dispatch to dock. **Lift & compare** shows the platform mechanism and exports the underlying samples. [Floor monitor](submission/LoadWise-Rover.html#cargo/floor-monitor) · [Phone](results/rover-site/mobile-floor-monitor.jpg) · [Lift comparison](submission/LoadWise-Rover.html#cargo/platform) · [Physical records, including the 1 ms wheel transient](results/platform-lift/README.md)

**Choose a rack.** Across three matched blocks on the same route, both the fixed conservative policy and the adaptive policy docked in all nine runs apiece. The median paired time saving was **1.66 simulated seconds** for the low rack and **0.62 seconds** for the raised, centered rack. For the raised, offset rack, adaptation was **0.08 seconds slower in one block**. Each vehicle ran its own trajectory. [Compare payloads](submission/LoadWise-Rover.html#cargo/loads) · [All nine paired results](results/qnx_curved_replicates/report.md)

**Inspect the platform.** A 20 ms QNX timer releases the four-wheel governor independently of its network receiver. The two processes exchange native messages. The host applies the approved motion through finite wheel effort and brakes if the command lease expires. A separate two-wheel experiment exposes read-only status through a QNX resource manager. [Governor and native timeout proof](results/native-recheck-20261124/README.md) · [Controller-loss replay](submission/LoadWise-Rover.html#qnx-results/controller-loss) · [Scout status device](submission/LoadWise-Rover.html#qnx-results/scout-service)

To see what runs inside the guest, follow the two four-wheel threads across a receiver suspension and an actual producer termination. In the completed trial the suspended receiver's CPU counter stayed flat while the governor's advanced. In the termination trial the host took over braking and the delivery remained incomplete. The English codelab lets a teammate investigate a related fault on the Scout from its original device reads and QNX system logs. [Thread and motion records](results/qnx-route-observer/README.md) · [QNX status-device lab](docs/QNX_STATUS_LAB.md)

## Inspect the vehicles

**Two mechanisms to inspect.** In Vehicle Studio, open **Scout handling → Pick and place · 4 g** to see the guided jaws above station A. The color-coded base, cantilever and small steel support explain where the specimen rests. In **Suspension → Active platforms**, scrub through the descent to see the plated test tables and telescoping front and rear axle guides. The two front rods share one physical axle command, as do the two rear rods. [Scout and station at 6.00 s](results/vehicle-atlas/26.jpg) · [Axle guides and floor pit](results/vehicle-atlas/17.jpg) · [Offline studio](submission/Simulation-Library.html) · [Before and after the station redesign](results/vehicle-atlas/station-before-after.jpg) · [Before and after the axle redesign](results/vehicle-atlas/leveling-before-after.jpg)

**Machine crossing.** Two industrial transfer vehicles cross the playable yard. A separate Gazebo trial records a 48 kg rail-guided shuttle meeting a QNX-governed forklift. Early visibility left 217.35 mm of projected clearance and the forklift docked at 23.52 s. Late visibility produced right-tine contact at 10.598 s. [Drive the yard](submission/Drive-3D.html) · [Compare the physical trials](submission/Shuttle-Crossing.html)

**Two-wheel Scout.** Open **2-wheel Scout → QNX replay**. Choose **Specimen lift** to inspect the guided jaws holding 4 g at 6.00 s, or **Front fall** to seek a different run at 17.44 s. Each photograph opens its own recorded experiment and camera. The accompanying four-second recovery clip follows the QNX-controlled Gazebo recording under inspection lighting. [Scout replay](submission/LoadWise-Rover.html#scout/qnx) · [4K grip](results/product-studio/scout-grip.jpg) · [4K front fall](results/product-studio/scout-recovery.jpg) · [Recovery clip](results/product-studio/motion/Scout-Recovery.mp4) · [Loaded forklift](results/product-studio/four-wheel-lift.jpg) · [Camera provenance](results/product-studio/README.md)

**Inspect the vehicles.** The offline Vehicle Studio lets you orbit the four-wheel rover, forklift, leveling axles and balancing scout across 30 archived physical trials. Use **Vehicle detail**, move the time slider and toggle **Show source shapes** to compare the rendered panels with the original experiment geometry. [Vehicle Studio](submission/Simulation-Library.html) · [Full-resolution chassis camera](results/replay-cameras/industrial/detail.jpg) · [Aisle film](results/replay-cameras/industrial/Aisle-Run.mp4)

The raised rack places the 30 kg case 0.96 m above the floor at its center, 0.13 m right of the rover centerline. Its visual mounting frame has two formed side plates, feet on the deck and a cradle under the case. Switch from **Turn** to **Overhead** to inspect the assembly at the same physical instant. **Aisle** and **Chassis** show the separate low-rack sample. **View at 100%** opens each photograph at its recorded resolution. [Turn camera receipt](results/rack-cassette/receipt.json) · [Industrial camera records](results/replay-cameras/industrial/gallery.json) · [Separate nine-trial native recheck](results/native-recheck-20261124/route01/report.md)

**A matched turn.** [View the split-screen frame](results/replay-cameras/motion/matched-turn.jpg)

At 2.64 s both runs requested 3.15 m/s. With the offset rack, the adaptive QNX governor approved 0.99 m/s and the rover docked. The nominal ablation approved 3.15 m/s and the body rolled. Each image uses its own recorded trajectory and LW2 command #164. [Play the matched turn in 1080p](results/replay-cameras/motion/QNX-Turn.mp4) · [Inspect the commands and images](submission/LoadWise-Rover.html#qnx-results) · [Camera and source records](results/replay-cameras/render.md)

**GPU steering, native QNX approval.** On the RTX 5080, a CUDA kernel scored 65 possible steering arcs for each proposal. In a short Isaac Sim bend with the raised, offset rack, native QNX command #87 reduced a 1.55 m/s request to 0.80 m/s and limited curvature from 1.406 to 1.203 m⁻¹. PhysX measured 0.799 m/s at that sample. The CPU independently checked all 245 GPU choices. The run stopped early when a proposal exceeded its 60 ms age limit. A paced repeat reached the scheduled brake with the same limit. [Repeat](results/gpu-proposal/paced-audit.json) The operator can scrub the recorded trial under **QNX results → Inspect GPU steering and QNX approval**. [Recorded proposals, native packets and measurements](results/gpu-proposal/README.md)

**Isaac Sim feasibility.** A separate RTX workstation trial ran the same QNX binary against an Isaac Sim 6.2.0 PhysX articulation. The 48 kg rover traveled 0.885 m in the straight-line trial. Killing the native process during motion triggered a finite host brake at both tested timesteps. Gazebo remains the source for the full three-profile mission results. [Installation and measured scope](docs/ISAAC.md) · [Native packet-to-actuation audit](results/isaac-feasibility/audit.json)

[Watch the 2:46 English judging film](submission/Core-Trials.mp4) · [English captions](submission/Core-Trials.srt) · [Earlier field report](submission/LoadWise-Field-Report.mp4) · [Second-computer walkthrough](submission/REVIEW.md) · [Judge entry](submission/ENTRY.md)

**One page, two vehicles.** Open [LoadWise Rover](submission/LoadWise-Rover.html) in Chrome or Edge. The **4-wheel Cargo Rover** opens first. **Drive** is the hands-on 3D yard. **QNX replay** shows the two Gazebo chicane runs steered by native QNX commands, with a ground-fixed side view of pitch and wheel lift. The **2-wheel Scout** tab opens on recordings of the scout with guided hands, each commanded by QNX: eight falls, backward and forward, with **Watch balance**, **Watch fall** and the 2D inset, and three whole transfers, pick, carry and place. Its **Floor courses** view holds four host-controlled drives of the scout without its hands. **QNX results** lists what ran on QNX OS 8.0 and names the record behind each figure. The file works offline on a desktop or a phone. [What the page contains and how it was checked](results/rover-site/README.md)

**The whole transfer, on QNX commands.** The fall study ended before the scout reaches the receiving support. A pilot of the whole transfer showed the scout turning slowly: its lift column stands on one side and it has no heading control. Two steel weights of 2.29 g inside the shell now balance the column. In 44 registered runs on that scout, 14 of them with QNX issuing every wheel torque and lever reference, it carried the specimen through the doorway in all 24 transfers and placed the 2 g and 4 g specimens on the receiving support in all 16. With 8 g it let go beyond the support in all 8 and the specimen fell to the floor, because the balance law does not know the load. The falls ended as they did before the weights, and all 46,300 QNX replies equal the host law. [Model, runs and limits](results/scout-balanced/README.md)

[![The scout carrying a 4 g specimen in its guided hands, with QNX issuing every wheel torque](results/scout-balanced/view/carry.jpg)](results/scout-balanced/README.md)

**Hands that are attached, falls both ways.** The scout's hands used to hang from three slide joints with nothing between hand and body. Each slide now has a guide that collides: one lift column, a cross-arm, rail tails and pad rods. The loaded scout was then pushed over backward and forward in 44 registered runs, 8 of them with QNX issuing every wheel torque and lever reference. With its levers it stood up in all 22 runs, with wheels only in none. The specimen stayed in the hands in all 44, also at a 0.5 ms solver step, and all 23,200 QNX replies equal the host law. The report also says what three dropped pilot designs showed about the earlier model. [Model, runs and limits](results/scout-arm/README.md)

**QNX decides for the scout too.** The loaded fall below was first repeated four times, with the earlier hands, with a native QNX 8.0.0 process issuing every wheel torque and lever reference, 11,600 commands in all. Each equals the host law bit for bit. Both lever trials recovered. At the 1 ms step the QNX-controlled run and a host-controlled repeat are identical in every recorded link pose. The executable uses Neutrino message passing between an intake and a governor process, with a bounded timeout that ends in a zero-torque line. [Trials, comparison and limits](results/scout-native/README.md)

**A service on the target.** On QNX the scout governor is read like a file: `cat /dev/loadwise/scout` returns its last decision from a resource manager, and `slog2info` shows the fall and the recovery in the system log. In 21 registered runs with status clients, a killed status server and a stalled governor, every one of 55,197 replies equals its recording. The same report states what the virtual machine could not show. [Service and interference series](results/scout-interference/README.md)

**It starts with the image.** A second QNX guest built from two `mkqnximage` snippet files has the status device 4.5 seconds after boot. The governor from that image gives up root and locks its abilities before it answers a request. An image with an enforced security policy was attempted and did not boot on this virtual machine. [Boot record and policy attempt](results/scout-boot/README.md)

**A loaded fall in the machine aisle.** The two-wheel scout weighs and picks up a loose 4 g specimen. At 17 s it tips backwards while carrying it. Use **Watch balance** for the floor-referenced 2D inset, then **Watch fall** to see both grippers and the two folding levers on the same vehicle. Both wheels-plus-levers runs recovered. The 1 ms trial kept the specimen, and the 2 ms trial dropped it. Compare either with its wheel-only control in the factory viewer. These trials used the earlier hands under host control. [Open the 3D replay](submission/Scout-Factory.html) · [Play the loaded-fall clip](results/scout-combined/view/Loaded-Fall.mp4) · [Reproduce the trials](results/scout-combined/README.md)

**Pick, carry and place on two wheels.** An orange specimen rests on a scale in the factory scene. Choose 2, 4 or 8 g with the same specimen dimensions. Watch the scout reach with both wrists, lift, drive between two machines and release at the receiver. The 1 ms trials placed the 2 and 4 g specimens on the receiver. The 8 g specimen missed final support at both tested steps. The 2 g case also dropped at 2 ms. These trials used the earlier hands under host control. [Interactive recorded factory](submission/Scout-Factory.html) · [Weighed runs and wheel responses](results/scout-live/payload-weights/audit.json)

[![Two side grippers carrying the weighed specimen through the factory aisle](results/scout-live/payload-view/live/carry.png)](results/scout-live/payload-view/live/Weigh-and-Carry.mp4)

For **live** Gazebo, open **Drive the two-wheel factory course** in the mission console. **Hands** follows both moving wrists with the pickup scale, wheel torques and pitch alongside the view. Four **Wheel-only chassis** courses cover inspection, cable and ramp, and two responses to a crossing trolley. The separate pickup bench uses two nearby fixed stands. [Live launch and controls](results/scout-live/README.md) · [Crossing footage](results/scout-live/factory-view/Factory-Crossing.mp4)

**Inspect a tight factory aisle.** The loaded carrier is 600 mm wide. A 208 mm scout balances on its two wheels, passes through a 320 mm opening, reaches an inspection station 2.50 m away and returns. In a separate experiment it falls flat, pushes against the floor with two folding levers and regains unsupported balance. Both experiments ran in Gazebo at two physics timesteps. [Download the offline scout replay](https://github.com/jeerun/loadwise-rover/raw/refs/heads/main/submission/Scout-Transfer.html) · [Measurements and conditions](results/balance-scout/README.md) · [Recovery controls](results/scout-righting/README.md)

Two small arms close around a free 2 g specimen while the scout balances. Flat fingertips lost it in one trial. Adding a supporting lip and narrowing the pedestal kept it clear of the lowered shelf at both tested physics steps. [Two-hand test](results/scout-hands-lipped/audit.json)

**Watch the wheels during a lift.** In the [pick-and-place experiment](submission/Scout-Transfer.html#pick-place), the scout deposits a loose 2 g specimen on a second fixed table. During the 1 s lift, the controller requests zero travel. The measured axle nevertheless moves forward and backward to balance the load. In the original 2 ms run it advances 21.8 mm overall. The open-hand control advances 1.0 mm. Both original active runs physically deposited the specimen, and each missed part of the registered acceptance test. [Measurements and failed cases](results/scout-place/README.md)

**Compare native QNX routes.** Open the [factory simulation desk](submission/Simulation-Desk.html) to see the same four-wheel rover turn early or late. Jump to 2.964 s to inspect the late rover's tire contact. Run the operator console locally to generate your own pair of host Gazebo runs. [Recorded local launch](results/chicane/simulation-desk/local-launch.json)

[![Drive view of the loaded rover in Transfer Yard](results/driving-game/chase.png)](https://github.com/jeerun/loadwise-rover/raw/refs/heads/main/submission/Drive-3D.html)

## Drive the yard

[Open the playable 3D yard](submission/Drive-3D.html) and open it in Chrome or Edge. Start an autonomous delivery through slalom gates with crossing industrial vehicles, then take the controls with WASD or the on-screen pedals. Use **Cockpit**, **Chase** or **Orbit** and drag to look around. The doorway opens onto a modeled dispatch apron with real camera parallax. The yard runs a local, finite-motion browser model. [See the dock from the driver station](results/driving-game/dock-apron.png). The [QNX chicane experiment](submission/Chicane-Challenge.html) replays the native vehicle physics with its original decisions and contact evidence. [Watch the archived 32.5-second pedestrian practice run](submission/Drive-Practice.mp4) · [Control tests and camera views](results/driving-game/README.md)

## Open the experiments

Download a replay with GitHub's **Download raw file** and open the HTML in Chrome or Edge. Each page contains its recorded samples and works offline.

| Experiment | What to inspect |
|---|---|
| [Emergency slalom](submission/Chicane-Challenge.html) | Predict whether early or late steering clears two staggered solids. The early native drive docked at 12.76 s. Late steering produced a right-front tire contact at 2.964 s. |
| [Crossing timing](submission/Crossing-Timing.html) | Seven cart departures, two approach speeds and 22 runs. In one early crossing the QNX-governed rover yielded and docked. When the cart left five seconds late, the slower rover was still in its path and sustained a wheel contact in Gazebo on the host. |
| [Rack decision](submission/Rack-Decision.html) | Compare three placements of the same 30 kg box against a six-second deadline. Open the paired native QNX results and export a load-specific decision. |
| [Uphill and downhill](submission/Grade-Drive.html) | One QNX executable commands both axles on opposite 7% grades. At mid-grade the front retracts about 23.5 mm going up and extends about 23.5 mm going down. All four native drives docked at 13.30 s. [Measured assemblies](cad/leveling/) |
| [Rolling downhill](submission/Downhill-Drive.html) | The front axle extends and the rear retracts as four torque-driven wheels descend a fixed 7% grade under a rigid 30 kg load. The QNX guest issued 665 paired axle references in each of two docked runs. Match vehicles by location to compare deck pitch. Open the [STEP assemblies](cad/leveling/) for the same measured mechanism. |
| [Downhill suspension bench](submission/Suspension-Lab.html) | Watch the front axle extend and the rear retract under a rigid load. Fixed and active axles see matched support heights on a host Gazebo test rig. Inspect deck pitch and actual axle travel. |
| [Floor trials](submission/Floor-Trials.html) | A moving forklift crossed a 12 mm floor joint and climbed a 7% ramp carrying a free pallet. At the coarser timestep it missed the ramp dock by 15 mm beyond tolerance. |
| [Pallet pickup](submission/Forklift-Replay.html) | Follow the free pallet onto the forks and around a turn. The [CAD assemblies](cad/step) and [physical measurements](docs/FORKLIFT.md) cover the chassis, carriage and load. |
| [Control takeover](submission/Takeover-Replay.html) | Inspect when a one-tick change in the handover converted a dock to a stop-line crossing, then a rollover. The middle result is sensitive to the physics step. |

The [four-corner witness deck](hardware/witness-deck/README.md) is a separate proposed tabletop instrument. Its Uno firmware builds and its host importer has been exercised with synthetic force data. A physical deck and independent calibration are still needed.

## Start on Windows x64

Use an account with access to the private repository and a local directory outside cloud-sync folders. The command below checks out `main`, the repository's default branch, which carries the judging candidate. The bootstrap builds and runs the C++17 host checks and creates a project-local Python environment. [Detailed setup](docs/SETUP.md) · [Team onboarding](docs/TEAM_ONBOARDING.md)

```powershell
git clone --depth 1 --branch main https://github.com/jeerun/loadwise-rover.git
cd loadwise-rover
.\scripts\bootstrap.ps1
.\.venv\Scripts\python.exe runtime/build.py
```

For the portable demonstration, generate a new nine-case braking campaign and launch the local console. The CLI prints a unique output directory. Open the printed console address, select **Fault lab**, then choose that directory in the evidence library. Review the policy table, reduction attempts and replay. Record inspection and the finite planar mission work with the host tools above.

```powershell
.\.venv\Scripts\python.exe bench/run_campaign.py --seed 7 --cases 2
.\.venv\Scripts\python.exe operator_ui/server.py
```

For new wheel-torque simulations, stop the console with Ctrl+C, install the pinned physics environment, then relaunch. Under **Missions**, select **Gazebo / network governor**, a profile and **Turn and stop**. **Run three policies** starts fresh Gazebo/producer processes. Switch to **Producer loss** for a real termination and independent actuator expiry. **Download evidence .zip** preserves the run. **Reset view** returns to the default selections. [Operator guide](docs/OPERATOR.md) · [Demonstration sequence](docs/DEMO.md)

```powershell
.\sim\bootstrap_physics.ps1
.\.venv\Scripts\python.exe operator_ui/server.py
```

To inspect the QNX demonstration directly from a clone, run the first command below and open **Supervisor → Inspect native target sessions** in the console. To drive the guest yourself, the target owner starts the second command with the private configuration for their running guest, then selects **Run on QNX guest**. [Private configuration](docs/OPERATOR.md#launch-a-native-mission-from-the-dashboard) · [Real browser-launched mission](results/console_acceptance/native/launch.json) · [English demo and evidence](docs/DEMO.md)

```powershell
.\.venv\Scripts\python.exe scripts/check_demo.py
.\.venv\Scripts\python.exe operator_ui/server.py --native-config $ownerConfig
```

![Mission console, selected rack, combined mass center and measured speed](results/field-console/desktop.png)

## What changed with the load

An independent clone of private main rebuilt all ten QNX executables, passed 4/4 docking and 15/15 fault checks on the guest, launched the browser and repeated the raised/centered adaptive mission in 5.98 simulated seconds. The checkout remained clean. The machine supplied its installed SDP and simulation tools. [Clean-clone results and commands](results/onboarding/native-candidate/README.md)

The loaded rover weighs 48 kg, including its 30 kg payload. Four wheel supports span 0.68 × 0.44 m. Each policy starts a fresh Gazebo simulation of the same flat straight, quarter turn and dock, with a 2 ms physics step. The table shows the first complete comparison with **QNX issuing the final command**. Times are simulated seconds after settling. Rollover means observed absolute roll or pitch reached 60°. [Source runs and packet audits](results/qnx_curved/report.md) · [Declared mechanical parameters](sim/profiles.json)

| 30 kg cargo | Fixed conservative | Adaptive | Nominal ablation |
|---|---:|---:|---|
| Low, centered | Docked in 6.60 s | Docked in 4.92 s | Docked in 4.18 s |
| Raised, centered | Docked in 6.60 s | Docked in 5.98 s | Rollover at 2.72 s |
| Raised, offset to the right | Docked in 6.66 s | Docked in 6.60 s | Rollover at 2.64 s |

Across three paired blocks, both governed policies docked on all 18 attempts. The median paired time saved by adaptation was **1.66 s low and 0.62 s raised/centered**. For the offset load it was 0.06 s faster twice and 0.08 s slower once. Every governed mission retained 20–48 command samples flagged infeasible. The smallest measured analytic margin across these 18 trials was 0.063 m. [All 22 outcomes, ranges and paired differences](results/qnx_curved_replicates/report.md)

When the QNX governor process was terminated mid-route, the host applied its own brake after the command lease expired. The rover stopped upright at 3.08 simulated seconds and the delivery remained incomplete. The host-only experiments separately include an earlier terminal-line crossing, a precision fix and reruns. [QNX loss trial](results/qnx_curved/raised_offset_adaptive_producer-loss/mission.json) · [Host-only network runs](results/gazebo_network/report.md) · [Independent 1 ms / 2 ms Gazebo tests](results/gazebo_route/report.md)

## How the command reaches a wheel

1. The simulation host advances Gazebo, measures body pose and velocity, and sends the declared profile, observations and nominal motion over the versioned LW2 UDP protocol.
2. A QNX receiver passes validated inputs over synchronous kernel IPC. The separate C++ governor wakes on a 20 ms monotonic timer pulse and owns final speed, signed curvature and acceleration. Each run identifies both guest processes and the deployed executable.
3. The host applies bounded steering and wheel torques. At every physics step it checks the command lease. An expired producer causes host-attributed finite braking. State sequence, command sequence and simulation tick correlate observations with decisions.
4. GuardianLab and the local console consume actual run records. Host monotonic, simulation and producer monotonic times stay separate. [Architecture](docs/ARCHITECTURE.md) · [LW2 wire and control contract](docs/ROUTE_NETWORK.md) · [Native proof instructions](docs/QNX_RUNTIME.md)

The native QNX and independent physics gates passed for these three declared rigid loads on this flat route. The original solver sensitivity failures and the two native test-harness discrepancies are retained. Reproduce the private host-only VM from the Windows runbook. Simulation and VM timings describe this installation. [Windows QNX setup](docs/QNX_VM_WINDOWS.md) · [QNX gate](docs/QNX_INTEGRATION_GATE.md) · [Physics gate](docs/PHYSICS_GATE.md) · [Judges’ brief](docs/JUDGES.md)

## Join the five-person team

| Role | First useful task | Start here |
|---|---|---|
| Mechanics | Review combined inertia, actual support contacts and sensitivity to contact compliance | [Mechanics and thresholds](docs/MECHANICS.md) |
| QNX | Own the guest session, Hello QNX, governor cases, after-receive hang test and target evidence | [QNX runtime](docs/QNX_RUNTIME.md) |
| Control | Review coupled turn/brake limits and infeasible samples on matched loads | [Control and route-network contract](docs/ROUTE_NETWORK.md) |
| Simulation | Repeat a wheel-torque mission at the smaller step and inspect contact gap, slip, roll and stopping | [Simulation fixtures](sim/README.md) |
| Integration / experiments | Reproduce a reduced failure, inspect packet timing, and export a correlated run | [GuardianLab rollover experiment](results/rollover_search/report.md) |

Use a personal clone and one branch and pull request per task. The integration owner reviews shared protocol and build changes. Continuing teammates can use the supplied teammate prompt with the current status and assigned issue. [Team handoff](TEAM_HANDOFF.txt) · [Contribution workflow](CONTRIBUTING.md) · [Next actions](docs/NEXT_ACTIONS.md)

The original GuardianLab C++17 braking governor, its thirteen-input/five-output contract and historical campaign remain available. Development is private. Public release, video publication and competition submission require owner instruction. [Starter ABI](docs/STARTER_CONTRACT.md) · [MIT license](LICENSE) · [Asset provenance](docs/ASSETS.md) · [Official sources](docs/SOURCES.md)

</details>
