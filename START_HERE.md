# Start here

To inspect an order after dispatch, choose **Save shift log** on the factory map. Open **Review a shift** in the factory showroom and select that JSON file. Choose **Awaiting placement** to find loads that were still on their vehicles when the file was saved. Open an order to see the truck and receiving point to check on the map. The file is read on your device. [Open the offline reviewer](submission/Shift-Review.html) · [Try the pending-handoff example](https://jeerun.github.io/loadwise-rover/submission/Shift-Review.html?example=awaiting-placement)

To see an order from start to finish, watch the captioned Packing D delivery. The player links back to the map so you can send the same pallet yourself. [Watch in the offline kit](submission/First-Delivery.html) · [Watch online](https://jeerun.github.io/loadwise-rover/submission/First-Delivery.html)

From the map, **Place cargo** opens the receiving surfaces. Choose a shelf address, a Shipping F transfer stand, the Production B conveyor or a position on the central shuttle. On the shuttle, assign a consignment to a position, check its fit, secure it and repeat for the other two. **Fit and load distribution** explains the static reactions. **Inspect the recorded lift to West P1** shows how a pallet gets up there. [Open the shuttle deck](submission/Fleet-Orders.html?workcell=rail) · [Freight shuttle online](https://jeerun.github.io/loadwise-rover/submission/Fleet-Orders.html?workcell=rail)

Open the factory control room online or from the kit. Choose a task and destination on the factory map and press **Send delivery**. You can assign the next load while the first truck travels. Open **Evidence** for the recorded two-forklift comparison, its 20-second film and the camera gallery. [Open the control room](submission/Fleet-Orders.html) · [Control room online](https://jeerun.github.io/loadwise-rover/) · [Watch the opening film](submission/Paired-Pickup.mp4)

Open the factory map and press **Send delivery**. A forklift takes the prepared 33 kg pallet to Shipping F. Choose **New order** to send a second vehicle. The map schedules the jobs in the browser using route decisions recorded on QNX. [Open the control room](submission/Fleet-Orders.html) · [Dispatch map online](https://jeerun.github.io/loadwise-rover/submission/Fleet-Orders.html) · [See what QNX controls](submission/QNX-Coverage.html) · [QNX evidence online](https://jeerun.github.io/loadwise-rover/submission/QNX-Coverage.html)

To see what happens to a loaded forklift in a corner, open **Lift stability charts**. Select **Wheel loads** and tap the shaded region to compare the force on the inside wheels. Switch to **QNX turn hold** to see when the guest first permitted motion, or **Braking contact** to inspect the rear wheel as the truck stopped. The three charts work offline. [Explore the measurements](submission/Shipping-Turn-Evidence.html)

Choose **Rack map** or click a Shipping F carton on the factory floor. Select a rack, shelf level and bay. Each carton shows its declared net weight. Selecting it also shows the contents, shelf height and total weight on the forks. The sensor cables weigh 3 kg, or 7 kg with the pallet. The gear blanks weigh 12 kg, or 16 kg with the pallet. [Open the sensor cables](submission/Fleet-Orders.html?rack=F-N1-L1-B1) · [Dispatch map online](https://jeerun.github.io/loadwise-rover/submission/Fleet-Orders.html?rack=F-N1-L1-B1) · [Open the gear blanks on the upper shelf](submission/Fleet-Orders.html?rack=F-N2-L3-B5) · [Dispatch map online](https://jeerun.github.io/loadwise-rover/submission/Fleet-Orders.html?rack=F-N2-L3-B5)

All 30 bays start occupied. Use **Pick to stand** to clear a bay. Use **Store on shelf** to put a staged carton into a vacant bay. Its ID and weight follow it to the new address. At the top tier, open **Replay recorded pickup** to inspect the earlier QNX/Gazebo experiment with the 12 kg carton on its 4 kg pallet. [Measured fork height and wheel contact](results/endurance-review/pallet-rack/slots/F-N2-L3-B5/stability.png)

For a first shift, choose **Take a tour** and follow the numbered amber ring. It marks the next control directly on the map desk. Send two floor pallets to different departments, watch their ETAs and unload each at its receiver. The public map schedules the shift in the browser using recorded QNX grants. The separate paired transfer opens on two measured forklifts and shows what happens when one pallet is displaced. [Take the tour](submission/Fleet-Orders.html?tour=1) · [Guided tour online](https://jeerun.github.io/loadwise-rover/submission/Fleet-Orders.html?tour=1) · [Inspect the native QNX trial](submission/Twin-Mobile-Pick.html?case=offset)

To review offline, extract the kit and open `submission/Fleet-Orders.html` in Chrome or Edge. Keep the `submission` and `results` folders side by side. At Shipping F, select a rack address to see the recorded native fork commands and the measured carton movement for that bay. [Offline fleet desk](submission/Fleet-Orders.html) · [Top-tier pickup](submission/Pallet-Rack.html?carton=F-N2-L3-B5&view=carry) · [English judge film](submission/LoadWise-Rack-Dispatch.mp4) · [Judge’s guide](docs/JUDGES.md)

## Original cargo-governor study

The earlier factory desk compares the measured outcomes of carrying a secured 30 kg case. [Open the original study](submission/index.html#floor) · [Watch its film](submission/Factory-Transfer.mp4)

1. Select **Receiving B**, the **680 mm** deck and **offset right**. Compare the nominal rollover at 2.92 s with the payload-aware docking at 5.72 s. [Camera evidence](results/endurance-review/README.md)
2. Open **Traffic** and compare a rolling pass with a stop and release. Both carriers delivered in each trial. The rolling pair arrived 1.76 simulated seconds sooner. [Results](results/endurance-v2/traffic/README.md) · [Watch the passing bay](results/endurance-review/passing-bay/passing-bay.mp4)
3. Follow the guest's commands through to the wheels, or verify the data using Python from the repository root. [Native QNX build and run](docs/ENDURANCE_NATIVE.md) · [Factory study and portable commands](results/endurance-v2/README.md)
4. Follow the case after arrival. **Receiving A** stores it on a shelf. **Receiving B** feeds it to a production line. At B, its measured motion continues under a separate conveyor permit after the pusher retracts. Each handling trial restarts at its recorded arrival and retains the original docking run ID. [Where does the case go?](submission/index.html#shelftransfer) · [Physical records](results/endurance-v2/shelf/README.md)

## Team handoff

1. Clone the private project using the URL and steps in [Team onboarding](docs/TEAM_ONBOARDING.md).
2. For a portable start run `python operator_ui/export_endurance.py --check`. Use the host bootstrap for compiled development. An assigned target owner can also rebuild, boot and run QNX. [Setup](docs/SETUP.md)
3. Review your module in [Current status](docs/STATUS.md) and [Next actions](docs/NEXT_ACTIONS.md). Use your own branch and the [team handoff](TEAM_HANDOFF.txt) for continuing work.
4. Keep project files, pull requests, issues, help text and submission material in English. The owner may request progress updates in Thai in private conversation.

The supplied GuardianLab baseline and historical pack validation remain in the repository. The original pack manifest describes the initial archive. The release source archive contains the current project revision.
