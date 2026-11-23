# Weighing and carrying three specimens

Each fresh Gazebo/DART session starts with a loose specimen on a horizontal table. The program reads the vertical reaction at each source–specimen contact, sums the forces at the contact points and uses the median settled reaction divided by gravity. All six readings were available at 0.90 simulated seconds, before the hands closed. The measured median reactions were 19.62, 39.24 and 78.48 mN. The rigid specimen's dimensions stay fixed across runs and its inertia scales with its configured mass. The same balance and arm controller runs every mission. [Registered study](plan.json) · [Measurements and outcome per run](audit.json)

| Physics step | Configured mass | Scale reading | Axle correction during lift | RMS chassis pitch | RMS torque per wheel | Final support |
|---|---:|---:|---:|---:|---:|---|
| 1 ms | 2 g | 2.000 g | −2.87 mm | 1.122° | 1.557 mN·m | Receiver |
| 1 ms | 4 g | 4.000 g | +16.75 mm | 0.786° | 1.327 mN·m | Receiver |
| 1 ms | 8 g | 8.000 g | −3.55 mm | 1.122° | 1.575 mN·m | Floor beyond receiver |
| 2 ms | 2 g | 2.000 g | +21.80 mm | 1.251° | 0.897 mN·m | Floor inside passage |
| 2 ms | 4 g | 4.000 g | +31.76 mm | 1.495° | 0.643 mN·m | Receiver |
| 2 ms | 8 g | 8.000 g | +52.25 mm | 2.192° | 0.997 mN·m | Floor beyond receiver |

The axle correction is the change in the midpoint of the measured wheel centers between 4.60 and 5.60 s. Positive x points toward the receiver. During that entire interval the requested axle position and speed were zero. The chassis world quaternion gives pitch independently of the logged control signal. The audit also reports forward and backward encoder travel, net specimen rise during the lift command, and the peak resultant on a single specimen–pad contact pair during closure.

The 4 g specimen crossed the 320 mm passage and rested on the receiver at both timesteps. The 8 g specimen traversed the passage at both timesteps but finished on the floor beyond the receiver. The 2 g specimen reached the receiver only at the finer step. In the coarser 2 g trial the axle drifted into the gate and the sample subsequently ended on the floor. Across the 1 ms runs, doubling mass from 2 g to 4 g reduced measured lift-phase RMS pitch. One run per mass and timestep supports these individual outcomes. The strict base study also checks early lift height, wall clearance, release separation and settling. [Base handling study](../handling/)

Each folder contains a 100 Hz measured control journal, 25 Hz display journal, SDF, contact packets with point wrenches, scale trace, and receipts. The table rounds the scale readings to 0.001 g. Full precision and every accepted force observation are in each run's `scale.json`.

### End effector choice

Keep the two arms with short support lips for the next prototype. Check the specimen’s position over the receiver before opening. At both timesteps the arms held 4 g and 8 g until the 33.600 s open command. The 4 g specimen touched the receiver at 33.626 s. At release, the **nearest edge** of the 8 g specimen was already 16.2–16.3 mm past the receiver. It fell to the floor without touching the receiving surface. The earlier lipped-finger and narrow-shelf combination held 2 g at both steps. A full lifting platform remains an untested alternative. [Grasp trials](../../scout-hands-lipped/README.md)

### Reproduce

The offline check validates hashes, source world and every display pose against its 100 Hz observation. It reads named solver packets for wrist reactions and destination support and reconstructs chassis pitch and axle motion from independently observed links.

```sh
python gazebo_bridge/check_scout_weights.py
```

Run a new physical mission with the locked Windows Gazebo environment. Substitute `2`, `4` or `8` for specimen mass and `.001` or `.002` for the integration step. Choose an unused output folder each time.

```powershell
$px = "$env:LOCALAPPDATA/pixi/bin/pixi.exe"
$mf = "$env:LOCALAPPDATA/LoadWise/gazebo-harmonic/pixi.toml"
& $px run --locked --manifest-path $mf python gazebo_bridge/scout_handling_live.py --case handling --mass-g 4 --step .001 --out build/new-factory-payload
```
