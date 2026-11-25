# Transfer Court layout and clearance

Transfer Court brings six departments into a 36 × 36 m footprint. A 6.20 m cross-court and two side aisles connect the northern receiving and packing areas to the southern outbound and shipping areas. Select a vehicle, pickup and destination. The square planning display lets an engineer compare route availability under a closed gate or aisle. Each machine also links to its own recorded workcell. [Open the interactive plan](../../../submission/Factory-Square.html) · [Native decisions and reproduction](../square-dispatch/README.md)

## Coordinates and equipment

All positions are in metres, +X east and +Y north. The north bank places the earlier A–D study coordinates at (+31.20, +21.10) m from their original frame, without changing scale or orientation. The south bank keeps the existing E/F world frame. The carrier at the gate uses position and orientation sample 528 from the original Shipping F trial. The fleet directory identifies the eight registered equipment locations. Each workcell retains its own experiment and clock. [Canonical layout](../../../sim/factory_square.json) · [Equipment register](../../../sim/square_equipment.json) · [Original dynamic gate record](../shipping-door/nominal/trial.json)

The SDFormat file includes the slab, shared walls, door lintels, court equipment and the stationary equipment envelopes. Eleven portals and 32 axis-aligned lane segments share a 27-node graph. The geometry checker compares each declared straight-lane half-width against distances to registered solids. It checks both segment endpoints and rejects a sealed portal, a blocked lane and a rectangular footprint. Parked machinery uses conservative boxes in this check. The fleet planner has a separate native QNX register and tests margins at each admitted edge. [Static SDFormat world](layout.sdf) · [Audit by lane](survey.json)

## Scout service entrance

Two 4 kg guided rigid gauges advanced toward the same 1.10 m aperture under up to 22 N. The tests used the 1 ms Gazebo Harmonic/DART solver on the Windows workstation. Each ran for 6.00 simulated seconds. A gauge exercises the entrance width under contact. Vehicle steering, balance, mixed traffic and cargo motion require their own trial. [Acceptance limits fixed before acquisition](../../../gazebo_bridge/square_gauge_criteria.json)

| Gauge width | Measured travel | Final observation |
| --- | ---: | --- |
| 0.70 m | 1.950 m | The rear cleared the portal plane by 0.700 m over the final half-second. No positive contact events appeared. [Trace](narrow/trace.csv) |
| 1.20 m | 0.890 m | The front stopped 0.060 m before the portal centre plane against both jambs. First contact was at 0.983 s. Positive contact was present at 5,019 distinct simulator timestamps. [Trace](wide/trace.csv) · [Original contact packets](wide/contact-packets.json.gz) |

A separate fresh acquisition for each width gave the same trace and packet hashes as the commissioning run. Gazebo printed a descriptor-loader warning on Windows. The checker independently decodes the raw contact protobuf, verifies the names of both imported jambs, and checks the settled pose under continuing positive effort. [Narrow run identity](narrow/trial.json) · [Wide run identity](wide/trial.json)

## Reproduce

From a clone use Python 3.12+ to check the saved records without Gazebo, QNX or a GPU.

```sh
python -m sim.square_layout --check --negative
python -m gazebo_bridge.square_gauge --check
python -m gazebo_bridge.check_square_dispatch --check --negative
python -m operator_ui.export_factory_square --check
node operator_ui/check_factory_square.mjs --check
python -m isaac_bridge.capture_square_factory --check
```

In the project's locked Gazebo environment, acquire into new directories.

```sh
python -m gazebo_bridge.square_gauge --case narrow --out build/square-repeat-narrow
python -m gazebo_bridge.square_gauge --case wide --out build/square-repeat-wide
```

Open the downloaded HTML in Chromium. Choose a department pin or an item in the equipment directory, orbit by dragging and use **Whole site** to refit the view. **2D plan** preserves the metre scale. Choose **Survey and planning evidence** to download the native request/reply journal. [Browser acceptance](../../endurance-review/factory-square/browser/browser.json) · [GPU images](../../endurance-review/factory-square/isaac/README.md)
