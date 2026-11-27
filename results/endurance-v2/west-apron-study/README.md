# West lift approach

The subsequent Gazebo test replayed these parking commands on a roller-and-wheel model. It missed the target heading by 90° in both tested aisles. Use the timings below for prescribed-path comparison and see the measured chassis response before making a dispatch decision. [Follow-up wheel contact and fork handoff](../west-dock-interface/README.md)

PT1 carries the same carton from the Shipping F repack stand to the West lift staging mark in three individually registered routes. The decision is whether changing the path is enough, or whether to dedicate some Outbound E floor space to turning.

![Three West approach paths viewed at the same scale, with a signed speed trace for each run](comparison.png)

| Layout | Path length | Reversals at rest | Time to West staging | Swept clearance lower bound | Stop error along path |
| --- | ---: | ---: | ---: | ---: | ---: |
| Current route | 51.157 m | 27 | 91.18 s | 104.057 mm | 3.010 mm short |
| Revised route, same aisle | 51.807 m | 24 | 90.94 s | 100.730 mm | 2.478 mm short |
| Recessed wall pocket | 52.236 m | 4 | 85.14 s | 172.820 mm | 2.759 mm short |

The pocket saves 23 reversals and 6.04 simulated seconds despite adding 1.079 m of travel. Changing just the path saves 0.24 s and leaves only 0.730 mm above the study's 100 mm fixed-clearance criterion. Take the pocket forward to a wheel-contact test before adopting it in the factory map. Production B received its separate order at 11.78 s in all three runs.

## What changes on the floor

* **Current route.** The archived aisle and parking sequence are the reference. A fresh clear run provides the comparison clock. [Registered route](../../../sim/shipping_west_route.json) · [Original clearance survey](../shipping-west-route/survey.json)
* **Revised route, same aisle.** The planner builds the parking arcs backwards from the same staging mark, using the opposite initial search direction, 1 mm increments and a 109 mm trial gap. The reference search used 5 mm increments and 112 mm. Both routes must pass the same 100 mm continuous-clearance criterion and approach in reverse at the first shunt. All original obstacle envelopes remain in place. [Path](existing-route.json) · [Clearance survey](existing-survey.json)
* **Recessed wall pocket.** A 4.10 m section of the Outbound E wall steps back beside the West lift. Its two end walls leave a usable pocket 3.78 m wide by 0.73 m deep, adding 2.7594 m² to the turning aisle. The nearest existing rack is 0.47 m behind the new back wall. Testing this path against the original wall rejects it. [Path](route.json) · [Clearance survey and original-wall rejection](survey.json)

## What the comparison measures

One clear transfer per route starts from rest with the same 3 kg carton and 20 kg pallet. Every route ends at the same position and fork heading. All three reserve the aisle, use a 3 m minimum guide radius, admit up to 0.90 m/s in transit and limit the final 4.712389 m of maneuvering to 0.16 m/s. The host applies acceleration up to 0.45 m/s² and service braking up to 0.75 m/s². At a gear change the host must reach zero speed before the next command authorizes movement.

The compiled controller runs on a QNX 8.0.0 x86_64 guest using the SDP GCC 12.2.0 toolchain. Each route is bound to its own model identity. Another native process controls the independent Production B transfer. The clock follows the host's 20 ms kinematic integration step. The plotted speed comes from the host's signed speed samples. Time ends at the stopped West staging acknowledgment. Run group `apron-6e8f5a9c7f1b7c4a` includes separate route, binary and journal hashes. [Trial results](native/report.json) · [Guest and binary receipts](native/native.json)

The route surveys check the registered PT1 chassis and 0.80 × 1.20 m freight footprint against fixed horizontal envelopes, with a bound for movement between samples. The new trials command the 23 kg gross order. The earlier 120 kg lift experiment has a separate run identity. The continuous, load-bearing floor around the lift is a design assumption. Repacking is an external confirmation. Fork-to-lift placement, tyre contact, wall structure, buried services and slab strength need separate evidence. The operator map uses the original layout.

A second implementation measures polygon-edge distances on the registered geometry at intervals of 2 mm or less and bounds motion between samples. It checked the three routes and detected 0.549 m of overlap when the pocket route was tried against the original wall. [Independent geometry check](edge-check.json)

## Reproduce

Run the offline checks at the repository root with its Python environment. Rebuilding the chart uses the workstation's existing Matplotlib installation.

```powershell
.\.venv\Scripts\python.exe -m sim.shipping_west_route --check --negative
.\.venv\Scripts\python.exe -m sim.west_apron_existing --check
.\.venv\Scripts\python.exe -m sim.west_apron_study --check
.\.venv\Scripts\python.exe -m sim.check_west_apron_edges --check
.\.venv\Scripts\python.exe -m runtime.west_apron_comparison --check --negative
& "$env:USERPROFILE/isaac62/python.bat" -m operator_ui.plot_west_apron --check
```

To repeat on the licensed target, activate the installed QNX SDP, point `$ownerConfig` to the existing private pinned target configuration, and choose an unused output directory. The output contains three independent journals and their commissioning receipt. [Acquisition](../../../runtime/west_apron_comparison.py) · [Offline verification](../../../runtime/check_west_apron_comparison.py)

```powershell
.\.venv\Scripts\python.exe -m runtime.west_apron_comparison --owner-config $ownerConfig --out build/west-apron-repeat
.\.venv\Scripts\python.exe -m runtime.west_apron_comparison --out build/west-apron-repeat --check --negative
```
