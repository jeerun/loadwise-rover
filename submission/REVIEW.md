# Private reviewer walkthrough

Open **Fleet-Orders.html** and press **Send delivery**. A forklift receives the prepared Shipping F order. Choose a load and receiver to assign another available vehicle, or inspect a recorded pickup from one of the thirty rack addresses. The filmed map is included alongside the current desk for comparison. [Operator desk](Fleet-Orders.html) · [Map shown in the film](Pallet-Fleet.html) · [Judge cut](LoadWise-Rack-Dispatch.mp4) · [Extended equipment tour](LoadWise-Factory-Tour.mp4) · [Short trailer](LoadWise-First-Look.mp4)

For a quick review of the floor alternative, open **Ground freight** and choose **Traffic at the doorway → Doorway**. At the full stop, observe the zero speed and the pallet still on board. Choose **Delivery** for the stopped receiving bay and compare its timestamp with the clear run. The model follows QNX decisions along the measured floor layout. The separate West receiving study shows a free pallet, finite transfer forces and contact with the elevated receiver. [Ground delivery](Ground-Freight.html) · [West lift](Freight-Loading.html)

Start with one material-handling job in the square factory. Select the Endurance carrier, Outbound dispatch and Shipping gate exit. Compare an open gate, a closed gate and a blocked alternate. Inspect the guest response, then select the shipping door replay for the measured crossing. The other equipment links open the individual forklift, Scout, energy and handling studies. [Square factory](Factory-Square.html) · [Width-gauge evidence](../results/endurance-v2/square-layout/README.md)

Open Shipping F and select **Whole factory** to see the connection between Outbound E and Shipping F. Choose **F gate** to follow the loaded carrier from the approach into the shipping bay. At 10.56 s the moving carrier occupies the opening, its case is below the measured door edge and the latch permits passage. Compare with the jammed gate and with an obstruction during closing. [Shipping F in 3D and plan](Shipping-F.html) · [QNX wire and physical measurements](../results/endurance-v2/shipping-door/README.md)

For a one-minute review of QNX control, open the drive-in battery exchange. Follow the incoming 6 kg pack to the backstop, then scrub to 17.78 s and watch it leave with the carrier. Select **Wrong pack ID** and inspect the station reply at 16.68 s. The two trials used the same mechanics. Open the command details to see which guest process controlled the exchange and which approved driving. [Drive-in battery exchange](Mobile-Battery.html) · [Native replies, pack support and measured travel](../results/endurance-v2/mobile-battery/native-audit.json)

Start with the factory dispatch floor for selectable routes, shelf elevations and three native workcells in Outbound E. Inspect the actual robot response to an unreachable lift height, wrong replacement battery or jammed gripper. Record the run ID from the inspector before comparing individual samples. [Factory map](Mixed-Floor-3D.html) · [QNX station fixtures](../results/endurance-v2/battery-exchange/native-fixtures.json)

From the downloaded checkout, open `submission/index.html` locally in Chrome or Edge. The desk should identify the data as recorded simulation. Run this review on a second computer and record its OS, browser, checkout revision and outcome. The links below identify what to check. [Factory desk](index.html#floor) · [Film](Factory-Transfer.mp4) · [English captions](Factory-Transfer.srt)

1. **Dispatch.** Select Receiving A and B on the 3D floor. Choose the raised deck, right-offset case and a realistic delivery-time budget. Compare the station-specific trials. The primary payload-aware run took 4.70 s to A and 5.72 s to B. [Station table and exact qualification rule](../results/endurance-v2/README.md)
2. **Inspect the native decision.** Open the Receiving B raised-offset payload-aware trial. Find command 183 at 2.54 s. Confirm the 3.150 m/s request, 1.544 m/s QNX approval and 1.507 m/s physical speed. Compare the same secured case with nominal control at 2.92 s. [Trace](../results/endurance-v2/native/raised_offset-adaptive/trace.csv) · [Matched views](../results/endurance-review/README.md)
3. **Compare shared-aisle policies.** Open **Traffic**. Find the closest passing event at 5.44 s in the rolling trial. Both vehicles continue through a 0.452 m envelope gap. Under hold-and-release, the yielding carrier spends 1.00 s below 0.06 m/s. Check the blocked-bay result as well. [76-frame film](../results/endurance-review/passing-bay/passing-bay.mp4) · [Original native joins](../results/endurance-v2/traffic/native-audit.json)
4. **Trace a fault.** Under **What if QNX stops?**, verify the target exit, the 72.15 ms interval on the host's monotonic clock, and the incomplete delivery. The asynchronous station trial and synchronous two-car study have different timing contracts. [Native reproduction and clocks](../docs/ENDURANCE_NATIVE.md)
5. **Check portability.** From the checkout root, run `python operator_ui/export_endurance.py --check`, `python isaac_bridge/check_endurance_media.py` and `python isaac_bridge/check_factory_pass.py`. Record command output and any browser or codec issues before the owner approves publication. [Setup](../docs/SETUP.md)

6. **Verify the receiving operation.** Select the raised shelf at A and powered conveyor at B. Each new physical trial is initialized at its original recorded arrival. Both cameras track an independent 30 kg case. Inspect its receiver contacts and the QNX permit, then play the failed alignment and occupied outfeed cases. [Handoff controls](index.html#shelftransfer) · [Five native station records](../results/endurance-v2/shelf/review.json)

7. **Cross the packing doorway.** Open **D · Packing annex** and follow its link to **Four carriers at the packing entrance**. Play the fixed camera, then inspect the cable and ramp samples on the floor plan. Open the full-resolution photo at 6.52 s and compare the three speed readings with the native packet. The 2D plan labels the orange-cased carrier and the three parked vehicles. [Fleet replay](Packing-Fleet.html) · [Run record](../results/endurance-v2/portal-fleet/README.md)

<details>
<summary>Earlier reviewer walkthrough · historical native evidence, rehearsal and Scout</summary>


For a short mechanical walkthrough, choose **Warehouse → Floor monitor → High deck**. At **Turn entry**, compare the value approved by QNX with the one measured in Gazebo. Choose **Floor plan** to see the location, then **Low deck** to compare its own turn. Open **Lift & compare** to inspect the linkage and export the samples. The lift actuator runs on the simulation host and QNX governs driving and turning. [Floor monitor](LoadWise-Rover.html#cargo/floor-monitor) · [Lift detail](LoadWise-Rover.html#cargo/platform) · [Validation limits](../results/platform-lift/README.md)

Open `submission/LoadWise-Rover.html` locally from the extracted private kit or a clone of `feat/raised-rack-cassette`. These checks use recorded target execution and physical observations. A browser and a video player suffice. [Review branch](https://github.com/jeerun/loadwise-rover/tree/feat/raised-rack-cassette) · [Clone and open the demo](../docs/TEAM_ONBOARDING.md)

1. **Read a real motion decision.** Open the local warehouse console and select **Turn**. Use **Command & payload details** to find the run ID, state 189 and command 235 at 3.80 simulated seconds. Confirm that requested speed (3.15 m/s), QNX approval (0.99049 m/s) and Gazebo speed (0.99282 m/s) have distinct sources. Switch to **Overhead** and confirm the instant and IDs stay fixed. [Governor view](LoadWise-Rover.html#cargo/warehouse) · [Camera receipt](../results/rack-cassette/receipt.json) · [Physical trace](../results/robot_motion/raised_offset_adaptive/trace.csv)
2. **Identify the target.** At 0:30–0:40 of the film, watch the shell identify the QNX guest and execute the compiled braking governor. Inspect the target transcript and find the processor architecture. [Judging film](Core-Trials.mp4) · [Guest output](../results/robot_motion/target-screen.json)
3. **Interrupt the producer.** At 1:22–1:40, identify where the IPC timeout occurs and which system brakes during the separate process-loss run. Inspect the command lease, the terminal reason and whether the delivery finished. [Native IPC probe](../results/qnx_native/trial04/proof.json) · [Gazebo mission and host-expiry trace](../results/qnx_curved/raised_offset_adaptive_producer-loss/mission.json)
4. **Make a load decision.** Compare the low, centered and raised, offset racks with the fixed policy. Find the block where adaptive control took 0.08 simulated seconds longer. Export the matched decision. [Compare loads](LoadWise-Rover.html#cargo/loads) · [Three-block results](../results/qnx_curved_replicates/report.md)

For the two-wheel mechanism, open **2-wheel Scout → QNX replay**. Select **Specimen lift** and inspect the 4 g grip at 6.00 s, then choose **Front fall** and confirm the playback jumps to a separate recording at 17.44 s. [Scout replay](LoadWise-Rover.html#scout/qnx) · [Photograph provenance](../results/product-studio/portraits.json)

Record the kit revision, OS, browser and any playback or export failure in the team’s existing review issue. The QNX evidence guide identifies the cargo governor, two-wheel Scout service and GPU proposal experiment separately. [Judge’s guide](../docs/JUDGES.md)

## Earlier field-report rehearsal

**Try the tight factory cell.** Open [Scout-Transfer.html](Scout-Transfer.html) from the extracted folder. Follow the smaller vehicle through the opening and back under the loaded carrier. Select the recovery experiment, scrub through full ground contact, then compare the wheel-only result. Check both available physics steps. Open **Pick & place** to compare the signed wheel motion during the lift with the commanded axle speed, then inspect the receiving table after release. For a native QNX route, open [Simulation Desk](Simulation-Desk.html) and jump to the late turn's contact at 2.964 s.

A teammate can run this on a second computer in about five minutes. Use the current private main submission kit from [Host verification](https://github.com/jeerun/loadwise-rover/actions/workflows/host.yml?query=branch%3Amain). Open the latest successful main run and download **LoadWise-Rover-Submission-Kit** under Artifacts. Extract the downloaded archive and then the kit ZIP inside.

1. Open `submission/LoadWise-Field-Report.mp4` in a local video player with sound. Watch the film once. Write down which computer issued the governed speed targets on the crossing runs and what two things changed for a loaded rover when the approach speed was limited.
2. Open `submission/Crossing-Timing.html` in Chrome or Edge. Inspect the later cart departure, find the first affected body and save the receipt. Note which computer ran that test.
3. Open `submission/Grade-Drive.html`. Scrub to the midpoint of the slope. Read the signed front and rear axle travel on the ascent and the descent. Describe one assumption that limits where the result applies.
4. Open `submission/Drive-3D.html`, start an autonomous delivery and take over once in the cockpit. Describe which machine crossed first and how the rover responded.
5. Add a reply on [team issue 5](https://github.com/jeerun/loadwise-rover/issues/5) with the kit revision from MANIFEST.json, OS/browser, your answers, the crossing receipt and the first detail that was unclear. Report a failed download or playback in the same thread.

A browser and media player are sufficient for this review. The maintainer's automated browser and fresh-clone checks are recorded separately. The human rehearsal is complete when someone submits their own observations from a second computer.

## Inspect the vehicles

Open [Vehicle Studio](Simulation-Library.html) directly or select **Open vehicle studio** in the warehouse. Select a recording, choose **Vehicle detail** and orbit the vehicle or scrub through the run. Switch on **Show source shapes** to inspect the unadorned model. The hands, wheels, fork carriage and suspension use the positions their individual recorded links supplied. Open the analysis link to inspect that study’s controls, criteria and outcomes. The playable browser yard is under **Drive**.

</details>
