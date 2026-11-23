# Mid-climb suspension

[Download the mid-climb STEP assembly](mid-climb.step) to inspect the same two-axle mechanism moving in the opposite direction. The ascent is a separate rolling experiment. Seven measured link poses locate the eight Gazebo solids at 5.50 s, when the deck crosses x = 2.00051 m. The host controlled the strut references in this run. It docked with a secured 30 kg load. [Original climbing run](../../../results/leveling-climb/active-2ms/mission.json) · [Climb poses](../../../results/leveling-climb/active-2ms/poses.json.gz)

| Midpoint in deck axes | Front travel | Rear travel | Deck pitch |
|---|---:|---:|---:|
| [7% uphill](mid-climb.step) | −23.530 mm | +23.531 mm | −0.04521° |
| [7% downhill](../mid-grade.step) | +23.525 mm | −23.524 mm | +0.04593° |

Positive travel extends the wheel carrier below the deck. The STEP reader checked 16 named solids against their source bounds, centroids, volumes and analytic surfaces. Eight are the deck, cargo, two carriers and four spinning spherical tire geometries. The eight open-guide and slider components illustrate the two simulated prismatic joints. A mechanical implementation still needs load-rated guides, actuators and joints. [Receipt with STEP and source digests](roundtrip.json) · [Assembly dimensions and neutral configuration](../README.md)

![Climbing vehicle and measured strut section with front retraction and rear extension](section.svg)

From the repository root, the same exporter and drawing tool accept the climb selector.

```powershell
.\build\cad-env\Scripts\python.exe cad/leveling/assembly.py --climb
.\.venv\Scripts\python.exe cad/leveling/drawing.py --climb --check
```
