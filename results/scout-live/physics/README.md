# Live Gazebo pickup

Each session runs a new Gazebo Harmonic / DART fixture with two unconstrained drive wheels and the original fixed tables and loose 2 g specimen. The Windows host samples the pitch and wheel motion and applies the bounded balancing torque, wrist forces, and carriage forces. The physics step is 2 ms and the control period is 10 ms. The display publisher samples 14 actual link poses at 25 Hz. A named session directory contains its own SDF, world-space poses, measured telemetry, and an atomic latest frame.

| Closed hands | Open hands |
| --- | --- |
| Peak specimen clearance above source 25.509 mm | Peak clearance 0.039 mm |
| Final horizontal displacement 153.785 mm | Final horizontal displacement 0 mm |
| 464 physical frames over 18.50 s | 464 physical frames over 18.50 s |
| 18.495 s active wall time from first sample | 18.496 s active wall time from first sample |

Pausing in the first frame at 0.01 s and again at 1.60 s preserved the complete pose vector, sequence and simulation time. Resuming finished the delivery. A third worker stopped at 0.01 s while paused. Active wall time excludes pauses and world initialization. Processing and display rates depend on the host.

The saved active/open qualification streams match the 12 common link poses and 32 common telemetry channels in the original trials at all 464 sampled times. An earlier closed-hand repeat varied by up to 0.0000000188 m in position and 0.00000256 rad/s in encoder velocity. Both closed-hand runs deposited the specimen and the open control left it on the source. The original contact and settling criteria, including the two failed checks in the closed-hand trial, are documented in the [fixed-table study](../../scout-place/README.md). This live publisher supplies poses and telemetry. The original study also recorded named solver contact packets.

[Qualification and pause receipts](audit.json) · [Earlier repeat with measured numerical differences](earlier-both.json)

### Reproduce

The offline verification reads the compressed samples and their checksums without Gazebo. Run in the repository root.

```sh
python gazebo_bridge/check_scout_live.py
```

On the verified Windows Gazebo host, the following command starts a fresh headless session. The output folder must be new. The worker creates its initial pause marker. Removing the marker resumes physics, creating it pauses, and creating a file named `stop` ends the run. A new worker and new folder reset all state.

```powershell
$px = "$env:LOCALAPPDATA/pixi/bin/pixi.exe"
$mf = "$env:LOCALAPPDATA/LoadWise/gazebo-harmonic/pixi.toml"
& $px run --locked --manifest-path $mf python gazebo_bridge/scout_live.py --out build/my-live-scout --case both --start-paused
```

Recreate both policies, two pauses, and a paused stop with the command below. Substitute fresh output names for subsequent runs.

```powershell
.venv/Scripts/python.exe gazebo_bridge/check_scout_live.py --exercise build/new-scout-qualification --evidence build/new-scout-evidence --pixi $px --manifest $mf
```
