# Rolling suspension CAD

Download one assembly and open it in a STEP-capable CAD application. Hide the cargo and deck to see each axle carrier, the stationary three-sided guides and the sliders that travel with the carriers. Coordinates are millimetres in a deck-centered frame with x forward, y left and z up.

| Assembly | Placement | Envelope x × y × z |
|---|---|---:|
| [Nominal STEP](nominal.step) | Neutral geometry from the moving rover's SDF | 840 × 600 × 460 mm |
| [Mid-grade STEP](mid-grade.step) | Free-rolling rover on the 7% descent, recorded at 5.48 s | 840 × 600 × 483.53 mm |
| [Mid-climb STEP](climb/mid-climb.step) | Free-rolling rover on the 7% ascent, recorded at 5.50 s | 840 × 600 × 483.53 mm |
| [Exploded STEP](exploded.step) | Neutral geometry with drawing offsets applied to separate the components | 840 × 880 × 750 mm |

![Exploded rolling suspension and a section through each axle guide at mid-grade](section.svg)

Compare both slopes in the [climb detail and signed travel table](climb/README.md).

## What moves

Eight solids follow the moving Gazebo model. The deck measures 820 × 500 × 80 mm and carries a rigidly attached 380 × 250 × 160 mm box. The 44 × 490 × 44 mm axle carriers are 680 mm apart. Four independently spinning, spherical tire contacts of radius 80 mm run on a 440 mm track. The axle-to-deck neutral separation is 180 mm. The model permits ±35 mm of front and rear strut travel, with a finite force limit of 500 N per axle. [Archived world](../../results/leveling-drive/active-2ms/world.sdf) · [Mechanism parameters](../../results/leveling-study/plan.json)

The remaining eight solids have names starting with `illustrative_`. Each axle gets one open guide, made of three fixed bars, and an 80 mm slider attached to the carrier. They show how to read the modeled prismatic degree of freedom. Their cross sections, materials, joints, fastening, bearings, seals and allowable stresses have no production validation. The simulation applies joint force directly. The CAD adds no force, mass or collision geometry to Gazebo.

The snapshot closest to the physical midpoint of the ramp has deck x = 1.99857 m and pitch = +0.04593°. Front travel is +23.525 mm and rear travel is −23.524 mm. Positive travel places the axle farther below the deck. Positions come from seven recorded link poses transformed into deck axes and cross-checked against separate trace columns. Cargo has the same local pose as its parent link. Tire rotation leaves the spherical geometry invariant. The host Gazebo drive completed its descent and reached its timeout outside the declared dock tolerance. [Rolling mission](../../results/leveling-drive/active-2ms/mission.json) · [Motion trace](../../results/leveling-drive/active-2ms/trace.csv) · [Raw poses](../../results/leveling-drive/active-2ms/poses.json.gz)

The team subsequently changed the approach controller. The follow-up active 2 ms run docked at 13.30 s. This CAD keeps the original snapshot and its source hashes so the geometry can be reviewed across that change. [Follow-up mission](../../results/leveling-drive-approach/active-2ms/mission.json)

The exploded view lifts the cargo 150 mm, moves both carrier/slider groups and all tires down 140 mm, and moves each tire outboard 140 mm. It is a drawing configuration. The other two files preserve nominal or measured relative positions.

## Geometry check

The Open CASCADE XDE STEP reader independently reimported each of the 48 occurrences, checked millimetre units, assembly and occurrence names, valid solids, box/sphere face types, centroid, six bounds and analytic volume. Acceptance limits are 0.0001 mm on position and 1e−8 relative on volume. A second export reproduced all 48 geometry records. A deliberate 1 mm error in the expected front axle position failed the check. The receipt identifies the source mission, input byte digests, per-file SHA-256 and per-solid measurements. [Round-trip receipt](roundtrip.json)

On the verified Windows CAD environment, from the repository root:

```powershell
.\build\cad-env\Scripts\python.exe cad/leveling/assembly.py
.\.venv\Scripts\python.exe cad/leveling/drawing.py --check
```

To write a second set, make an unused directory and run the exporter there. The Open CASCADE STEP header contains the export timestamp, so independently generated files can have different byte digests. Validate them using geometry reimport.

```powershell
.\build\cad-env\Scripts\python.exe cad/leveling/assembly.py --dir build/leveling-cad-review --export --report build/leveling-cad-review/roundtrip.json
```

The exporter reuses the existing STEP writer and verifier with `cadquery-ocp-novtk==8.0.1.1.0`. The drawing generator reads the imported solids and sample metadata from the receipt. [CAD setup](../README.md#reproduce-the-cad-check) · [Portable drawing generator](drawing.py) · [STEP exporter](assembly.py)
