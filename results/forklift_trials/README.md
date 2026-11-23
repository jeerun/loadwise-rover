# Free-pallet pickup and carry

A four-wheel rover drives two 0.60 m tines into a pallet, raises its secured 30 kg carton, makes a left turn and brakes at a virtual dock. The 3 kg pallet and carton form one freely moving rigid body. Their load reaches the carriage through collision contact. The complete loaded machine weighs 89 kg. The [scene generator](../../sim/forklift_world.py) defines the finite-force prismatic mast, local collision boxes and counterweight.

## Observed missions

The Gazebo physics server ran on Windows. Four host controls exercised both heights at 2 ms and 1 ms integrator steps. Two further 2 ms trials ran the speed and steering executable on the QNX 8 x86_64 guest. Each native trial issued a speed request and a steering request per 20 ms of simulation time. Gazebo held the simulation during those exchanges. The host controlled the finite lift force, insertion sequence and pickup interlock. All heights below are measured from the floor to the lowest transformed runner corner.

| Carriage travel | Controller and evidence | Physics step | Pickup confirmation | Min. clearance during carry | Dock time from spawn |
|---|---|---|---:|---:|---:|
| 0.14 m | [Host](trial01-low-2ms/mission.json), [QNX](../forklift/qnx-low/native-session/native.json) | 2 ms | 5.84 s | 117.981 mm | 17.36 s |
| 0.14 m | [Host](trial03-low-1ms/mission.json) | 1 ms | 5.84 s | 117.981 mm | 17.36 s |
| 0.45 m | [Host](trial02-high-2ms/mission.json), [QNX](../forklift/qnx-high/native-session/native.json) | 2 ms | 7.90 s | 427.981 mm | 19.52 s |
| 0.45 m | [Host](trial04-high-1ms/mission.json) | 1 ms | 7.90 s | 427.981 mm | 19.52 s |

At the first recorded sample, the nearest pallet edge was 117.7 mm beyond the tine tips. Entry started at 0.50 s. The carriage began its lift phase at 4.34 s. Entry required ten consecutive 20 ms observations within 15 mm of the pickup coordinate and below 0.018 m/s. During the lift, acceptance allowed at most 20 mm of base drift and 0.025 m/s of residual movement. The six loaded trials reached a maximum of 1.46 mm and 0.01223 m/s respectively. The pickup interlock required 15 consecutive observations satisfying height, mast velocity, load position, base speed and clearance criteria before permitting carry. [Trial implementation](../../gazebo_bridge/forklift_trial.py)

Both tines overlapped the full 440 mm deck length and had at least 47.99 mm of clearance from the adjacent runners throughout sampled travel. Finite negative wheel effort was observed on every route. All six loaded missions ended with the base inside the last 0.25 m before the line, cross-track error within 0.25 m, heading within 8° of the docking direction and speed below 0.03 m/s. The longer high-lift mission spent the extra time raising the carriage. The selected speed ceiling was 0.85 m/s for both configurations. These results cover this flat route, material model and commanded speeds. [Independent geometry and timing audit](audit.json)

## Independent controls

* In a [disabled-lift mission](trial05-lift-disabled/mission.json), the robot reached the same pickup point with powered wheels. The highest measured position of the lowest runner corner was 0.04 mm. The robot remained at the station and ended at 10.36 s with `pickup_unconfirmed`.
* In a [static weighing experiment](load-jig/report.json), the servo raised the fork under the pallet and then, in a fresh trial, beside a pallet displaced 0.65 m sideways. In both trials the mast reached 0.14 m using the same servo with carriage tare and measured joint-position feedback. The measurement window covered simulation seconds 9 through 10. Loaded mean lift effort was 382.46 N. Tare was 58.84 N. The 323.62 N difference corresponds to 33.00 kg. The offset pallet stayed on the floor even as the actuated mast reached height. Results passed the same [pre-run tolerances](load-jig/criteria.json) at 1 and 2 ms. This is a quasi-static inference from applied actuator effort in simulation. A physical load cell would provide an independent hardware measurement.
* The [audit](../../gazebo_bridge/check_forklift.py) reads the SDF collision boxes and recorded world poses independently of the trial's clearance calculation. It transforms all eight vertices of every runner at each recorded 20 ms sample, compares the minimum with the trace, checks deck overlap in pallet coordinates and verifies command-receipt binding for native runs. It also modifies a copy of one runner by 25 mm, rebinds the file checksum and confirms that the geometric check rejects the altered scene. Values between the 50 Hz replay samples remain unobserved in that audit.

## Reproduce

From the repository root, the following read-only check uses Python's standard library and runs against committed evidence. Windows execution was verified with the project's venv.

```powershell
.\.venv\Scripts\python.exe gazebo_bridge/check_forklift.py --check
```

The following PowerShell commands use the locked Windows Gazebo installation described in [setup](../../docs/SETUP.md). Choose new output directories. Each run starts its own physics fixture. The `results` records were created using these invocations with distinct evidence paths in place of `build` paths.

```powershell
$pixi = "$env:USERPROFILE\AppData\Local\pixi\bin\pixi.exe"
$manifest = "$env:USERPROFILE\AppData\Local\LoadWise\gazebo-harmonic\pixi.toml"
& $pixi run --locked --manifest-path $manifest python gazebo_bridge/forklift_trial.py --height low --step 0.002 --out build/fork-low-2ms
& $pixi run --locked --manifest-path $manifest python gazebo_bridge/forklift_trial.py --height high --step 0.001 --out build/fork-high-1ms
& $pixi run --locked --manifest-path $manifest python gazebo_bridge/forklift_trial.py --height low --step 0.002 --lift-disabled --out build/fork-disabled
& $pixi run --locked --manifest-path $manifest python gazebo_bridge/forklift_load_jig.py --out build/fork-weighing
```

The first local sandbox attempt could import `gz.sim8` but returned `Permission denied` on fixture creation. The same locked headless environment ran all recorded physics trials with permission to start Gazebo's local transport. Its gz-msgs descriptor warning also appeared during the successful trials. Check the terminal observations and generated evidence for each run. The independent audit requires no transport access. Native replay needs the team's [authorized target setup](../../docs/QNX_VM_WINDOWS.md) and the QNX controller used in the [native trial](../../runtime/forklift_qnx.py).
