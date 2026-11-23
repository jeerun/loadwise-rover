# When a slower approach puts the forklift in the cart's path

The cart started six new trips earlier or later than the original 8.12 s departure. The seventh schedule repeated that reference. The ordinary planner requested 0.85 m/s on the approach. The mapped planner limited it to 0.40 m/s between route stations 0.95 and 4.00 m. Both used the same 45 cm observation range, 80 ms command delay, 120 mm forward reserve and high-lift 30 kg box on a free pallet. The 14 primary drives used the host build of the C++ governor in Gazebo. [Frozen plan](plan.json) · [Measurement records](report.json)

| Cart departure offset | Ordinary approach | Mapped slow zone |
|---:|---|---|
| −5.00 s | Cart passed first | Cart passed first |
| −2.50 s | Cart passed first | Cart passed first |
| −1.00 s | Left tine contacted cart, then docked | Stopped for crossing cart, then docked |
| 0.00 s, reference | Both tines contacted cart, then docked | Stopped for crossing cart, then docked |
| +1.00 s | Right tine contacted cart, timed out | Stopped for crossing cart, then docked |
| +2.50 s | Front-right tire contacted cart, timed out | Right tine contacted cart, timed out |
| +5.00 s | Forklift passed first | Front-right tire contacted cart, timed out |

At +5.00 s, the ordinary forklift cleared the crossing by 12.86 s. The cart entered the aisle at 14.88 s. The mapped forklift reached the crossing later, and the solver recorded the cart against its front-right tire at 14.904 s. The forklift retained the pallet and had not docked when the trial ended at 35.00 s. The forward-gap score is unavailable in this case because the cart arrived from the side after the base passed its center line. The full-body contact sensor still registered the collision. [Ordinary trip](runs/host-2ms/p5000-ordinary/mission.json) · [Mapped trip](runs/host-2ms/p5000-zoned/mission.json) · [Named solver events](runs/host-2ms/p5000-zoned/contacts.json)

At −2.50 s both policies briefly stopped under the sensor hold. The cart had already cleared the loaded vehicle's corridor at 10.32 s, before the stops. At −1.00 s the mapped forklift instead stopped while the cart physically overlapped the approach and remained in observation range. The ordinary trip contacted it and later reached the dock. Counting every completed trip as a success would hide that contact. [Neighbor selection from the primary grid](selection.json)

## How the audit reads the trials

The frozen selection rule chose −2.50 and −1.00 s. Both planner classifications changed across that pair, and one crossed from completion without a collision to solver contact. Repeating those four cells at 1 ms on the host and at 2 ms with the native QNX governor reproduced all four classifications. The guest returned **9,226** individually matched speed and steering replies. At −1.00 s it governed a 25.42 s delivery with the mapped approach and a minimum forward gap of 219.43 mm. The paired ordinary trial contacted the cart at 11.036 s and eventually docked at 22.22 s. The later +5.00 s tire contact is from the primary host grid. [Four repeated comparisons](report.json) · [Native mapped record](runs/qnx-2ms/m1000-zoned/native-session/native.json)

The auditor reconstructs the cart, carriage, tines and pallet in world coordinates from the saved collision boxes and Gazebo quaternions. For passage order it includes the base, fixed mast, both forks, cargo and all four wheel spheres. A cart occupancy interval spans its measured footprint moving through the width of the loaded vehicle's initial straight aisle. The forklift interval spans its measured longitudinal footprint moving across the cart's path. Times are sampled on the 20 ms control clock. An unobserved exit remains open. Named solver contacts carry their own finer simulation timestamps.

The outcome priority is contact, forward reserve violation, then incomplete delivery or cargo loss. A genuine stopped yield requires a loaded, in-range lateral overlap during a measured stop, observed clearance, five clear samples, renewed motion and a completed delivery. A separate displacement check confirms the stopped motion from consecutive recorded positions. The gap applies to the forward loaded assembly during upstream approach and lateral overlap. A side contact can therefore have no applicable forward-gap sample. Sensor packets arriving with simulation timestamps after the final controller sample are retained in the raw journal and excluded from the mission score. Both actual dock and cargo outcomes remain visible for failed trips.

The [auditor](../../gazebo_bridge/check_timing_sweep.py) matches each guest journal to verified native binary evidence, reconstructs every delayed target and independently checks the physical occupancy, rail start, stop and release. It tests crossing-order edge cases, failure precedence and a falsified cart pose. The seven schedules are a finite deterministic experiment on one guided-cart geometry. They do not estimate a fleet collision rate. [Execution and reproduction](EXPERIMENT.md)
