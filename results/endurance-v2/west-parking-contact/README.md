# Can loaded PT1 turn into West staging?

The registered QNX parking commands were replayed through finite wheel torques in four fresh Gazebo Sim 8 / DART trials. The free truck moved down the aisle while its power wheels and fork rollers retained their parallel rolling axes. It finished almost exactly 90° away from the required heading in both layouts at both solver steps. Neither layout reached the staging pose. [Pose and contact results](report.json) · [Matched native commands and kinematic reference](../west-apron-study/README.md)

| Floor | Solver step | Terminal position error | Terminal heading error | Final planar speed |
| --- | ---: | ---: | ---: | ---: |
| Original | 1.0 ms | 87.672 mm | 90.000° | 0.00928 m/s |
| Original | 0.5 ms | 87.659 mm | 90.000° | 0.00929 m/s |
| Recess | 1.0 ms | 330.635 mm | 90.000° | 0.00982 m/s |
| Recess | 0.5 ms | 330.627 mm | 90.000° | 0.00984 m/s |

The samples include 0.75 seconds of settling before the parking commands and 0.75 seconds of braking after their end. The registered position and speed tolerances are 25 mm and 0.012 m/s. All four cases missed the position tolerance and halted facing across the intended station entry. A tolerable angular error for pallet placement still needs a separate dock geometry and contact test.

## Model and actuation

The upstream native trace uses a kinematic vehicle reference. This study adds a proposed drive assembly to test whether that reference can be followed. The positions, radii and widths match the two rear power wheels and the two small fork load rollers in the editable PT1 model. Each tire is a freely spinning cylinder on a revolute joint with a parallel axle. Only the two rear wheels are powered. Four shafts, the truck base and the loaded pallet move under solver forces. The experiment assumes fixed caster headings and one isotropic friction coefficient (0.65). The physical steer linkage of a production pallet truck could differ. [Registered footprint and fork geometry](../../../sim/ground_freight.json) · [Visible running gear](../../../operator_ui/static/ground_freight_mesh.js) · [Physical world builder](../../../gazebo_bridge/west_parking_world.py)

| Body | Mass assumption | Geometry |
| --- | ---: | --- |
| Power head | 82 kg | Rear housing inside the registered body envelope |
| Carriage and tines | 7 kg + 2 × 4 kg | 0.80 m tines at the registered transport height |
| Rear wheels and fork rollers | 2 × 2 kg + 2 × 0.48 kg | Rear radius 85 mm, front radius 32.5 mm |
| Restrained freight unit | 23 kg | Separate free rigid body made of the three runners, deck and centrally secured 3 kg carton |

Each archived QNX reply supplies a signed speed and parking leg. The registered arc supplies that leg's curvature. The wheel servo requests different speeds on the two sides, using the ground speed times `(1 - curvature × lateral wheel offset)`. Torque comes from measured shaft speed error with a 0.32 s response parameter. The combined force caps correspond to the original 0.45 m/s² propulsion and 0.75 m/s² braking assumptions at 124.96 kg loaded mass. This is open-loop route replay with local wheel-speed feedback. QNX received no new Gazebo observations during these runs. The result identifies a physical controller/steering gap in this implementation.

The local fixture includes the original static lift in its lower position, the DART contact solver, a level slab up to the registered south apron edge, and the fixed horizontal obstruction envelopes beside the parking strokes. Structural floor capacity and construction of the wall recess are outside the model.

## Measured contact

Positive normal reactions were observed at all four rolling contacts and both fork-to-deck contacts, with no more than 20 ms between witnesses for each pair after release. Across the four runs, mean vertical reaction magnitudes were about 433 N at each rear tire, 180 N at each front roller and 113 N on each tine. Some runs also registered contact between the pallet and carriage. The pallet is a secured compound body free to shift on the forks. This test cannot establish whether a loose carton would stay on a pallet after an impact.

Each run folder contains its generated world, 20 ms poses and torques, original Gazebo contact protobuf messages (first distinct pair set per 20 ms bin) and receipt with source, route and journal hashes. The checker compares the trajectory targets against the native journal, reconstructs the measured envelope clearance, checks paired wrenches, and derives dock error using measured poses after braking. [Original floor, 1 ms](baseline-1ms/trial.json) · [Original floor, 0.5 ms](baseline-0p5ms/trial.json) · [Recess, 1 ms](alternative-1ms/trial.json) · [Recess, 0.5 ms](alternative-0p5ms/trial.json)

## Reproduce

From the repository root, inspect the four archived runs without loading Gazebo.

```powershell
.\.venv\Scripts\python.exe -m gazebo_bridge.west_parking_check --check --negative
```

To collect all four again on the existing workstation, use a fresh output directory. The runtime requires the installed Gazebo Harmonic Pixi environment and local Gazebo Transport.

```powershell
$manifest = Join-Path $env:USERPROFILE 'AppData/Local/LoadWise/gazebo-harmonic/pixi.toml'
$repeatDir = Join-Path 'build' ('west-parking-' + (Get-Date -Format yyyyMMdd-HHmmss))
foreach ($layout in @('baseline', 'alternative')) {
    pixi run --manifest-path $manifest python -m gazebo_bridge.west_parking --layout $layout --step 0.001 --out "$repeatDir/$layout-1ms"
    pixi run --manifest-path $manifest python -m gazebo_bridge.west_parking --layout $layout --step 0.0005 --out "$repeatDir/$layout-0p5ms"
}
.\.venv\Scripts\python.exe -m gazebo_bridge.west_parking_check --base $repeatDir --write
.\.venv\Scripts\python.exe -m gazebo_bridge.west_parking_check --base $repeatDir --check
```
