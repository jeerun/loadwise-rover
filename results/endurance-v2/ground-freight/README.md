# A floor pallet from Dispatch E to Shipping F

The low-lift AGV carries a 120 kg gross pallet between two painted side pockets. Its 25.139 m route uses four 3 m radius curves to enter and leave the existing factory road. Nothing is installed in the road. The vehicle presents its load request while stopped in the outbound pocket, reserves the shared route, and travels through the Shipping F gate. [Open the ground freight desk](../../../submission/Ground-Freight.html) · [Inspect the route survey](survey.json)

The outbound pocket paint ends 1.17 m from its road. The shipping pocket ends 0.77 m from its road. The registered loaded vehicle has 0.60 m on each side through the open door. Along the route, its conservative minimum clearance to a fixed solid is 0.165 m. The original overhead station's lift deck projected 40 mm into the earlier court road. [Measured pocket and route clearances](survey.json) · [Original lift workcell](../freight-berth/README.md)

QNX 8.0.0 issued **4,609 decisions** in seven independently initialized cases. The host followed those speed commands with finite acceleration and braking at 50 Hz. The load appeared on the forks only after acceptance. It returned to the floor at the first release in the shipping pocket. These are discrete handling states in a kinematic model. The door-open and occupancy switches were controlled inputs. The earlier powered-door experiment has its own physical clock. [Native process records](native.json) · [Complete request and reply journal](wire.jsonl.gz) · [Original trajectories](report.json)

| Commissioning input | Observed outcome |
| --- | --- |
| Clear road and proved-open door | QNX accepted the load at 0.40 s and permitted release at 29.94 s. The final vehicle centre was 11.61 mm from the destination and its speed was zero. |
| Crossing occupied for 3.00 s | The host slowed with the configured 0.75 m/s² service brake. The stopped vehicle's nose stayed 0.685 m short of the gate plane for 1.80 s. Travel resumed when the crossing cleared. Release occurred at 33.34 s. |
| Pickup requested on the road | QNX refused all 81 pickup requests. The AGV remained stopped and the pallet remained in the outbound pocket. |
| Door-open proof withdrawn | The AGV stopped at the same 0.685 m clearance. The cargo stayed on board. |
| Shared route unavailable | The load was accepted in the outbound pocket. All 80 travel requests were refused. |
| Stale or unsecured load | Neither case produced load acceptance or vehicle travel. |

The carrier measures 1.85 × 0.98 m. The pallet’s 1.20 m loaded width determines the lateral clearance. Its underside is 0.12 m above the floor in the transport state. The system models the stopped pocket handoff and speed authority. The lift stroke, friction, stability and loaded braking performance of physical equipment require separate testing. [Vehicle and route register](site.json) · [Independent decision and motion checks](audit.json)

Run these commands from the repository root to verify all raw replies, reconstructed positions, pickup and deposit states, and the crossing stop. The tamper checks exercise a changed pose, an altered occupancy sensor and a fabricated pickup. The portable gates use the archived data and work without a guest or graphics hardware.

```sh
python -m sim.ground_freight --check --negative
python -m runtime.check_ground_freight --check --negative
python -m operator_ui.export_ground_freight --check
node operator_ui/check_ground_freight.mjs --check
```

An owner with the QNX SDP and a configured local guest can acquire a new, separately identified session in an unused directory.

```sh
python -m runtime.ground_freight --build --qnx
python -m runtime.ground_freight --out build/ground-freight-repeat --owner-config PRIVATE_PATH
python -m runtime.check_ground_freight --dir build/ground-freight-repeat --negative
```
