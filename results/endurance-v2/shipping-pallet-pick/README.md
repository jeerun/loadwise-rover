# Pick a carton from the intact orange rack

Bay **F-N1-L1-B4** contains a 680 × 790 × 590 mm carton. The three original continuous boards, six orange beams, four uprights and fourteen neighbouring cartons remain at their surveyed locations. The wheeled lift truck approaches along the aisle and inserts both tines into a removable timber pallet under the selected carton. It backs out with the load, lowers it onto two receiving rails, then drives clear. The [forklift desk](../../../submission/Shipping-Forklift.html) opens the B4 recording and a measured cross-section through the shelf. [Physical model](../../../gazebo_bridge/shipping_pallet_world.py) · [Predeclared acceptance](acceptance.json)

**Installation.** The rack board top is 336 mm above the floor. The loose pallet has three 90 mm runners and a 20 mm top deck. A 25 mm tine fits its pocket. Adding the pallet puts the carton underside at 448 mm before settling, 107 mm higher than its bare survey position. The original bare carton has a 5 mm survey gap above the board. The stock keeps its original X/Y address in both tests. To clear the truck approach, this version moves the existing manifest table 2.02 m south, from (46.30, 4.62) to (46.30, 2.60) m. The B1/B5 slotted-rack recordings use the preceding layout. [Dimensions and assumptions](plan.json) · [Factory survey](../../../sim/shipping_f.json)

**Native control.** The QNX 8.0 x86-64 guest receives the registered world digest, shelf address, clearance, poses, wheel support, fork contacts, carton-on-pallet contact and receiving support every 20 ms of simulation. It returns bounded wheel-drive and mast forces. The host applies drive as four equal wheel torques and applies the approved vertical effort at the mast. The empty fork and loaded fork have different damping. Once support contact is established, a stationary stack can retain its previously confirmed seating while it stays within the measured spatial tolerance. Lift, carry and release require actual contact transitions. Raw contact flags preserve what Gazebo emitted. [Native program](../../../runtime/shipping_pallet.cpp) · [Binary and guest identity](native/native.json)

**Recorded pickup.** In the native run the truck started lifting at 14.56 s, started carrying the pallet at 15.84 s, lowered it at 25.16 s and withdrew at 26.54 s. It reached its parked state at 33.50 s. The 12 kg carton and separate 4 kg pallet moved about 1.886 m. The recording continues to 44 s with the two rails supporting the pallet and the carton supported by its deck. The native bare-carton condition held all 2,200 decisions on the original board with zero drive torque. The palleted run measured 29.0 mm minimum clearance to the timber board and 62.5 mm to the orange beam. The truck withdrew 0.701 m after release. The study assumes a prealigned truck, dry rigid-body contact and known masses. The program does not model carton crushing, pallet strength or the factory-wide approach route. [Raw native observations](native/trace.csv) · [Independent measurements and finer-step repeat](report.json)

**Weight and rest contacts.** The Gazebo mass readback gives 12 kg for the carton and 4 kg for the pallet. In every solver step the bridge applies exactly −117.6798 N and −39.2266 N respectively, vertically through their measured centres of mass. The corresponding free links disable built-in gravity. Other bodies use Gazebo's world gravity. This mathematically equivalent form keeps a resting stack active for contact measurement in DART 6.19.5. In a contact-free 100 ms calibration, the carton, pallet and a third body using built-in gravity each measured −0.980665 m/s vertical velocity. Horizontal force on the free bodies comes only from solver contact. [Calibration and measured velocities](free-drop/receipt.json) · [Native gravity application](native/gravity.json) · [DART's resting-island implementation](https://github.com/dartsim/dart/blob/v6.19.5/dart/simulation/World.cpp)

**Commissioning.** The first two host runs held at the donor when the resting pallet stopped producing board contacts after 0.52 s. The third reached the receiver before the mast settled, then held. The fourth parked after qualified stationary support and a damping correction, but direct receiver-contact observations still ceased during the terminal window. Its endpoint did not pass the originally registered contact requirement. The subsequent explicitly weighted simulation acquired the complete terminal contact evidence. The four earlier runs retain their original SDF, poses, contact messages, replies, efforts and source digests. [Commissioning records](commissioning/)

## Reproduce

Run from the repository root. A standard Python installation can independently audit the retained physics and QNX evidence. A C++17 host compiler lets you compare each captured QNX reply with the rebuilt control logic. The installed QNX SDP and private guest connection are needed to acquire fresh native results. Use Gazebo Harmonic's Python for acquisition and calibration.

```sh
python -m gazebo_bridge.check_shipping_pallet_pick --check
python -m runtime.shipping_pallet
python -m runtime.replay_shipping_mobile --pallet
python -m runtime.shipping_pallet --qnx
python -m gazebo_bridge.pallet_weight --out build/repeat-b4/free-drop
python -m gazebo_bridge.shipping_pallet_pick --case pallet --step .001 --owner-config /path/to/private-operator.json --out build/repeat-b4/native
python -m gazebo_bridge.shipping_pallet_pick --case bare --step .001 --owner-config /path/to/private-operator.json --out build/repeat-b4/native-bare
python -m gazebo_bridge.shipping_pallet_pick --case pallet --step .0005 --out build/repeat-b4/host-fine
python -m gazebo_bridge.check_shipping_pallet_pick --case native --folder build/repeat-b4/native
```

The native recording contains the ordered poses of the truck base, mast, fork, four steering carriers, four wheels, selected carton and separate pallet. The optical replay uses these measured transforms with the solver timeline paused. To verify its registration and regenerate the HTML use the following commands.

```sh
python -m isaac_bridge.capture_mobile_shipping --trial results/endurance-v2/shipping-pallet-pick/native --out results/endurance-review/shipping-pallet-pick/native --check
python -m operator_ui.export_mobile_shipping --check
```
