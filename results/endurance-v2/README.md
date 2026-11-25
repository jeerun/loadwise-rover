# Factory transfer trials

A line-side engineer needs the 30 kg parts case at a receiving station before a cycle-time budget expires. In the [offline dispatch desk](../../submission/index.html#floor), select the station on the 3D floor, choose a locked transfer height and inspect which motion policies completed that job. Change the budget to compare the recorded options. The same case can travel quickly in one configuration and roll the rover in another.

## Repository entry points

| Task | Entry |
|---|---|
| Inspect the studio without a target, GPU workstation or account | Download the repository and open `submission/index.html` in a modern browser. The page includes recordings, CAD-derived visual geometry and films. The folder's other pages contain secondary studies. |
| Rebuild and check the desk | `python operator_ui/export_endurance.py` and `python operator_ui/export_endurance.py --check` from the repository root. Python standard library. |
| Exercise the browser controls | `node operator_ui/check_endurance.mjs <python-executable> <chromium-executable> submission/index.html build/factory-browser` |
| Reproduce the optical capture | [Isaac source and recorded-pose capture](../endurance-review/README.md) and [capture script](../../isaac_bridge/capture_endurance.py). [Matched clip synchronization](../../scripts/endurance_corner.py). |
| Reproduce mechanical qualification | [Mass, inertia, wheel clearance, finite actuation, USD readback and physics commands](physics/README.md). [Editable OpenCascade STEP assemblies](../../cad/endurance/). |
| Run the QNX target and physical plant | [Licensed setup, native builds and full-route commands](../../docs/ENDURANCE_NATIVE.md). [Process-loss exercise](native/raised_offset-adaptive-loss/native.json). |
| Repeat the passing study | [Registered operating conditions](traffic/plan.json), [two-car physical audit](traffic/comparison.json), [actual QNX decision joins](traffic/native-audit.json). |
| Follow four loaded vehicles in packing | [Fleet replay and floor profile](../../submission/Packing-Fleet.html), [physical world, QNX approvals and per-wheel efforts](portal-fleet/README.md), [UHD photos and fixed-camera film](../endurance-review/packing-map/README.md). |

## Physical model and outcomes

The two bays share an origin and a 0.95 m radius left turn. Receiving A ends at (5.45, 1.95) m along a 6.992 m route. Receiving B ends at (5.45, 4.15) m along a 9.192 m route. Tables, floor furniture and rack scenery in the operator map provide visual context. Stop coordinates and recorded vehicle poses drive the map. Route timing ends at docked arrival. Five separate workcell recordings initialize from measured terminal poses, level and stationary, to study unloading. The 3D dispatch layout assigns the parts store to A, the production conveyor to B and the narrow inspection fixture to C. C's Scout recording retains its own local frame and historical host controller. The surrounding factory layout is an original illustration of those work areas.

| Model property | Historical cargo rover | Factory carrier, `endurance-v2` |
|---|---:|---:|
| Gross loaded mass | 48.00 kg | 61.64 kg |
| Wheelbase / track | 0.680 / 0.440 m | 0.770 / 0.530 m |
| Tire radius | 0.080 m | 0.100 m |
| Per-vehicle drive / brake force limits | 120 / 200 N | 132 / 198 N |
| Floor friction coefficient | 0.90 | 0.86 |
| Low / raised case center above floor | 0.34 / 0.96 m | 0.34 / 0.76 m |
| Right case displacement | 0.13 m | 0.115 m |

The vehicle is a four-steered-wheel factory carrier with a rigidly secured orange case. The graphite battery enclosure, steering carriers, wheel geometry, tray and X-shaped supports share one parametric definition. Only locked deck positions are modeled. Materials, component masses and friction are engineering assumptions. Gazebo Harmonic/DART supplied independent physical outcomes. The previous vehicle keeps its original world and recordings. [New specification](../../sim/endurance-v2.json) · [Old properties](../../sim/profiles.json) · [Derived full inertia and model generation](../../sim/endurance.py)

**Primary 1 ms integrations.** Values are simulated delivery seconds, each from one independent physical trajectory with a native governor. A timeout or rollover ends a trial without a delivery. Faster is meaningful only among qualifying deliveries to the same station.

| Receiving station | 30 kg case placement | Nominal | Fixed conservative | Payload-aware |
|---|---|---:|---:|---:|
| A | Low, centered | 3.64 | 4.72 | 4.26 |
| A | Raised, centered | 3.82 | 4.72 | 4.52 |
| A | Raised, right | Rollover at 2.92 | Timeout at 25.00 | 4.70 |
| B | Low, centered | 4.38 | 5.74 | 5.08 |
| B | Raised, centered | Timeout at 25.00 | 5.70 | 5.46 |
| B | Raised, right | Rollover at 2.92 | 5.72 | 5.72 |

At 0.5 ms the raised-right nominal rover again rolled at 2.92 s with over 0.46 m of measured tire separation. Its payload-aware trial docked at 5.78 s. The raised-centered nominal timeout at B did **not** reproduce at 0.5 ms and that trial docked at 4.92 s. The desk lists finer-step runs and includes them in eligibility. It ranks eligible policies by their slowest observed delivery. Qualification requires every recorded trial for that station/placement/policy to dock, pass the native check, stay within the wheel-gap limit and meet the selected time budget. These timings describe individual trials. [Registered criteria](native-plan.json) · [B recordings](native/) · [A recordings](near/) · [Repeat evidence](validation/)

**Receiving A and B.** At A a finite-force pusher released a free 30 kg case onto either receiving shelf. Native confirmation occurred at 6.56 s for the low setup and 6.52 s for the raised one. At B the native interlock waited for the pusher to retract before enabling outfeed. The simulated belt applies bounded traction on confirmed receiving contact. After the pusher withdrew it transported the case another 0.418 m; native downstream confirmation occurred at 12.28 s. The empty carrier retreated 0.750 m in all three successful trials. The occupied conveyor and shelf with 90 mm height error both inhibited motion. Use **Inspect confirmed receipt** then **Export receiving event** for a replay-bound stock/pickup message. It includes the first native completion sequence, actual free-case XYZ, parent drive identity, source digest and station. The event is an interface for a future rail-mounted handler. [Shelf and conveyor experiments](shelf/README.md) · [Independent physical audit](shelf/review.json) · [Native command-to-actuator audit](shelf/native-audit.json)

**Two-vehicle arbitration.** A separate QNX process takes both measured carrier states, assigns a path through the bay, and returns a motion cap for each rover. Both vehicles carry 30 kg. With the same start, plant and clear bay, the rolling trial finished both deliveries at 11.68 s and the hold-and-release trial at 13.44 s. The measured time saved was 1.76 s. At the closest rolling pass the oriented vehicle envelopes had 0.452 m clearance. The fine-step repeat and swapped priority also delivered both cases. With the bay obstructed, both vehicles stopped before entering and both deliveries remained incomplete. QNX arbitration is synchronous in this particular timing study. The independent expiry experiment below uses asynchronous control. [Trace and operating domain](traffic/)

**Command loss.** The supervisor confirmed termination of the owned QNX producer while the carrier was moving. Host observation-anchored command expiry occurred about 72 ms after the host requested termination. Gazebo kept integrating. Finite host braking stopped the carrier short of delivery. Guest periods, host receipt times and simulated mission times remain separate throughout the records. [Guest exit, packet audit and physical trace](native/raised_offset-adaptive-loss/)

**Limits.** The loaded carrier tests assume a level floor, known rigid load and specified friction. In area C, a width check admits the 208 mm Scout and rejects the 596 mm loaded carrier for the 320 mm passage. The map replays the separate Scout cable/ramp inspection in a labeled local frame. It does not deliver this 30 kg case. The separate Isaac/PhysX backend failed its passive-rest gate. The production RTX optics render recorded Gazebo poses. A physical site trial must establish clearance, traction, load retention, stopping distance and repeatability for its actual equipment. [Scout fixture](../scout-floor-course/) · [PhysX findings](physics/README.md)

## Identities and transfer of ownership

Model SHA-256 `fe43d1e163b4b87b056a713c3f478b55e887b231b5d172e83fa3433357388b63`. The route governor is a QNX x86_64 binary with SHA-256 `aa939897646e6beb4fb1e25445aea73a963d8c691950a7b18b58a6a3140dd43a`. The native traffic arbiter has SHA-256 `631accc03257e15263f492903d4977814a137436d9da858cd7738154ca01c35b`. Each trial records its base Git revision and the source hashes actually used, including work built before the integration commits. [Native deployment](native-build.json) · [Wrong-model refusal](native-model-rejection.json) · [Traffic build](traffic-build.json)

The source of the current model, its separate historical geometry, the physical outcomes and the browser reconstruction all remain inspectable. For owner assignments, environment setup and the review workflow see [Team onboarding](../../docs/TEAM_ONBOARDING.md).
