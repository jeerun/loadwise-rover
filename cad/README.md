# Rover CAD assemblies

The [low fork carriage](step/forklift_low.step) and [high fork carriage](step/forklift_high.step) are two further editable 16-solid assemblies. They show a loaded counterbalanced rover, two tines, three pallet runners, a deck and a secured box in their nominal transport alignment. The STEP reader verified each occurrence's placement, faces and volume against the dimensions used in the experimental world. [Fork mechanics and reproduction](../docs/FORKLIFT.md) · [CAD round-trip receipt](../results/forklift/cad.json)

Download a STEP file and open it in a STEP-capable CAD viewer or editor. Each file contains one named assembly, with editable analytic boundary-representation solids for the deck, the four spherical wheel contacts, and the cargo when loaded. The STEP AP214 product tree preserves component names, placement and display colors.

| STEP assembly | Total mass in simulator | Payload center (x, y, z), mm | Overall size (x × y × z), mm |
|---|---:|---|---|
| [Empty calibration rover](step/empty.step) | 18 kg | — | 840 × 600 × 260 |
| [Low, centered](step/low_centered.step) | 48 kg | (0, 0, 340) | 840 × 600 × 420 |
| [Raised, centered](step/raised_centered.step) | 48 kg | (0, 0, 960) | 840 × 600 × 1040 |
| [Raised, right-offset](step/raised_offset.step) | 48 kg | (0, −130, 960) | 840 × 600 × 1040 |

The floor origin is under the geometric center of the rover. Positive X points forward, positive Y left and positive Z up. The deck measures 640 × 400 × 140 mm. The 30 kg rigid payload measures 380 × 250 × 160 mm. Wheel centers lie at x = ±340 mm, y = ±220 mm and z = 80 mm. The radius is 80 mm. The Gazebo model represents the raised mounting connection as rigid and massless, so there is a visible gap below raised cargo. This assembly represents the simulated test fixture. Manufacturing a rack or inferring mass from uniform CAD material would require additional design data. [Canonical parameters](../sim/profiles.json) · [Mechanical assumptions and validated tests](../docs/MECHANICS.md)

## Find the running robot

Gazebo applies wheel and steering forces to the geometry in the generated SDF. The native QNX service owns the final motion command. The raised-offset native run includes the exact world, measured motion and correlated controller commands. [Recorded world](../results/qnx_curved/raised_offset_adaptive_mission/world.sdf) · [Measured motion](../results/qnx_curved/raised_offset_adaptive_mission/trace.csv) · [Gazebo launch and replay](../docs/NETWORK_MISSION.md) · [Operator console](../docs/OPERATOR.md)

## Reproduce the CAD check

The exporter reads collision primitives and poses from the simulator's SDF producer. It converts metres to millimetres and uses the rover model frame. The 5 mm initial drop in the Gazebo world sets the starting state for simulation. We used Open CASCADE XDE via the pinned CadQuery Python bindings on Windows x86-64 with Python 3.14. The commands below run from the repository root after the standard host bootstrap. CAD dependencies stay in their own environment.

```powershell
.\.venv\Scripts\python.exe -m venv build/cad-env
.\build\cad-env\Scripts\python.exe -m pip install --index-url https://pypi.org/simple --only-binary=:all: cadquery-ocp-novtk==8.0.1.1.0
.\build\cad-env\Scripts\python.exe cad/rover_step.py
```

To generate a second set, supply an unused output directory and receipt filename.

```powershell
$cadRun = Join-Path 'build' ('cad-export-' + [Guid]::NewGuid().ToString('N'))
.\build\cad-env\Scripts\python.exe cad/rover_step.py --export --dir $cadRun --report "$cadRun/verified.json"
```

The fresh STEP reader checked units, assembly structure, occurrence names, solid validity, exact planar or spherical face type, bounding boxes, geometric centroids and analytic volumes for all 23 occurrences. All 138 bounding-box coordinates agreed with the SDF-derived dimensions at the reported precision. All three loaded assemblies also matched their archived native experiment world and its recorded hashes. A deliberately mismatched low-payload reference correctly rejected the raised-offset cargo. The receipt records measured geometry and separately lists the simulator's declared mass and mass-weighted center. STEP export stamps reflect export time. [Round-trip measurements](../results/cad_step/roundtrip.json) · [Exporter and verifier](rover_step.py) · [Gazebo geometry source](../sim/gazebo_world.py) · [Open CASCADE XDE](https://dev.opencascade.org/doc/overview/html/occt_user_guides__xde.html) · [Pinned CAD bindings](https://pypi.org/project/cadquery-ocp-novtk/8.0.1.1.0/)
