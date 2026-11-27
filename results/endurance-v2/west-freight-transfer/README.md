# PT1 delivery from Shipping F to West

QNX held a 23 kg freight pallet at Shipping F when the restraint input was open. A second QNX process continued running the Production B conveyor. Its simulated case reached the outfeed at 11.78 s while PT1 was still at the pickup point. At 18.00 s the restraint input closed. PT1 kept the original order and carton IDs and reached West at 109.18 s. [Run summary](report.json) · [Guest and builds](native.json)

| Simulated case | PT1 replies | Production B replies | PT1 first loading grant | West arrival |
| --- | ---: | ---: | ---: | ---: |
| Clear | 4,560 | 590 | 0.00 s | 91.18 s |
| Restraint open for 18 seconds | 5,460 | 590 | 18.00 s | 109.18 s |

Both runs used the same 51.15749 m route and started from rest. The packed sensor cables weigh 3.0 kg and the registered freight pallet weighs 20.0 kg. PT1 reached 0.90 m/s. The simulated axle speed was zero at each of the 27 direction changes in the tight West approach. Both deliveries stopped 3.01 mm short along the path. Times use the 20 ms host simulation clock. These are two individual trials. [Clear wire journal](clear.jsonl.gz) · [Fault and recovery wire journal](restraint_hold.jsonl.gz) · [Registered geometry](route.json)

## Why the route goes around Shipping F

F-RT serves the 30 shelf addresses from the existing high-level racks. This order uses `F-STAND-1`, whose support is 0.336 m above the floor. The stand receives a shelf pallet. An operator confirms repacking at the adjacent floor datum onto a freight pallet with the through-pockets PT1 needs. PT1 starts facing east at `(47.75, 3.33)` m. It exits the existing east Shipping F door, follows the east arcade, then takes the lower court to the West lift. The operator reserves the shared floor while PT1 moves. The independent conveyor remains in the northern Production B workcell. [Shelf and stand registration](../shipping-pallet-matrix/plan.json) · [Editable route and repack registration](../../../sim/shipping_west_route.py)

The West staging pose faces north between the original lift and the bank wall. Turning there on the 3 m guide radius requires the 27 stopped direction changes visible in the native journal. The shortest commanded leg is 55 mm. This apron is a throughput constraint. A host sweep at intervals of at most 12.5 mm checked both the PT1 body and the offset freight pallet against 93 fixed envelopes, including the parked F-RT, both stands, rail shoes and West lift. After bounding motion between samples, the minimum certified planar clearance was 104 mm. The loaded PT1 envelope has 1.77 m of headroom beneath the east Shipping lintel. The sweep assumes a continuous floor surrounding the reserved hoist footprint. Measured plant floor support, steering accuracy and load retention remain commissioning tasks. [Clearance report and source hashes](../shipping-west-route/survey.json)

## What ran

The 8.0.0 x86_64 QNX guest ran two concurrent processes per trial. PT1 bound its order and cargo to a compiled SHA-256 register covering the route, signed legs, speed limits, Shipping inventory and pallet. Its receiver used a QNX channel, synchronous messages and a 100 ms IPC timeout. Its commands authorized load, requested a signed axle speed, stopped before each gear change and confirmed arrival. A second owned process ran the existing Production B interlock using the registered B dock arrival and a fresh order. Both processes were present during the `pidin` inspections. The acquisition copied both executable files back from the target and matched SHA-256 before starting them. [Controller](../../../runtime/west_freight.cpp) · [Acquisition](../../../runtime/west_freight.py) · [Original Production B dock](../shelf/conveyor/trial.json)

The PT1 host plant integrates acceleration up to 0.45 m/s² and service braking up to 0.75 m/s² along the fixed route. It assumes tracking of the guide curve, exclusive lane authority, a proved open portal and an operator-confirmed repack. The QNX gear-stop window is 6 mm along the path, within the registered 25 mm docking tolerance. The static geometry survey covers fixed clearances. A physical platform would still need lateral tracking, restraint strength, docking contact and payload stability tests. [Vehicle assumptions](../../../sim/ground_freight.json) · [Route survey](../shipping-west-route/survey.json)

At Production B, a registered 30 kg case begins at the existing dock. The independent interlock grants pusher motion and then belt motion. The fresh host model advances the parcel using those replies with assumed acceleration of 0.36 m/s² and braking of 0.60 m/s². Its contact switch closes at 0.45 m, the retention switch also requires at least 0.675 m travel and speed below 0.032 m/s, the pusher must retract below 0.06 m, and the outfeed switch closes at 1.12 m. The measured outfeed position was 1.120404 m in both runs. The archived Gazebo trial provides separate evidence for contact with the receiver. The two stationary work areas share no lane at the instant of the PT1 restraint fault.

Nine guest probes exercised a stale model, wrong order, repeated sequence, wrong carton, wrong gross mass, expired observation, missing lane authority, closed portal and attempted pickup while moving. The offline auditor also rejects a crossed PT1 order, motion granted during a restraint hold and an early Production B completion. [Auditor](../../../runtime/check_west_freight.py)

## Reproduce

Run the archived verification from the repository root using its Python environment.

```powershell
.\.venv\Scripts\python.exe -m runtime.check_west_freight --negative
```

For a fresh acquisition, activate the owner's QNX SDP 8 environment and start the registered guest. The PT1 build used QNX q++ with GCC 12.2.0 for x86_64. A clean build of the Production B station with the same compiler reproduced its registered ELF SHA-256, `91f1c2d8a3fcc043b806bf1f5bb53ad164919eafbba12852ead36e0b941744d7`. Provide the private owner configuration via a local path and choose a new output directory.

```powershell
.\.venv\Scripts\python.exe -m runtime.factory_handoff --build-qnx
.\.venv\Scripts\python.exe -m runtime.west_freight --build
.\.venv\Scripts\python.exe -m runtime.west_freight --owner-config $ownerConfig --out build/west-freight-repeat
.\.venv\Scripts\python.exe -m runtime.check_west_freight --out build/west-freight-repeat --negative
```
