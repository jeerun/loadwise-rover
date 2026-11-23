# Getting up from a full fall

The self-balancing scout was allowed to fall freely onto its front or back face and settle there. In all four active Gazebo trials, two folding levers pressed against the floor, rotated the body back toward upright and retracted. The wheel controller caught the body, and the scout stood on its two tires without ground support from either lever. The four paired wheel-only controls remained on the shell. [Frozen plan](plan.json) · [Raw-contact and pose audit](audit.json)

| Observed event, in Gazebo seconds | Front, 2 ms | Back, 2 ms | Front, 1 ms | Back, 1 ms |
|---|---:|---:|---:|---:|
| Settled fallen state certified | 1.20 | 1.20 | 1.20 | 1.20 |
| Wheel catch commanded | 2.60 | 2.60 | 2.60 | 2.60 |
| First completed half-second upright hold | 4.92 | 4.92 | 4.91 | 4.91 |
| Time from fallen-state certification to completed hold | 3.72 | 3.72 | 3.71 | 3.71 |
| Positive floor-contact samples per pad during recovery | 512 | 512 | 1,024 | 1,024 |
| Positive floor-contact samples per tire in the final 0.50 s | 251 | 251 | 501 | 501 |

The world and all sampled pre-release pitch and axle positions match between each active trial and its direction/timestep-matched control. Both configurations carry two 7 g levers. Each starts with zero wheel effort and a zero-angle fold command. The gate requires at least a 75° lean, a shell within 0.6 mm of the floor, and a measured pitch rate within 0.17 rad/s for 0.20 s. The controller waits at least 1.20 s before attempting recovery. The control cases activate the same bounded wheel regulator from the settled fall while commanding both levers to stay folded. They end at approximately +90° or −90°, with shell contact and no tire-floor contact throughout the final half-second. [Front active](active-front-2ms/mission.json) · [Front wheel-only](off-front-2ms/mission.json) · [Back active](active-back-2ms/mission.json) · [Back wheel-only](off-back-2ms/mission.json)

Each physical recovery lever rotates about a body-mounted transverse hinge, has a 64 mm pivot-to-pad distance, and carries a 4 mm-radius spherical tip. Hinge servo efforts are capped at ±0.12 N·m. The active trials reached 0.0851 N·m at 2 ms and 0.0856 N·m at 1 ms. A signed 16° catch threshold transfers the task to the wheel regulator while the levers fold back. No force or torque is assigned directly to the chassis. The two additional levers are dedicated to recovery in this experiment. [Model geometry](../../sim/scout_righting.py) · [Trial controller](../../gazebo_bridge/righting_trial.py)

The independent audit reads quaternions, reconstructs shell and pad clearances, derives lever angles from their orientations, checks both wheel heights and re-decodes the original floor-contact protobuf packets. Upright acceptance requires a ±3° pitch, speed at or below 0.04 m/s, both levers within 0.06 rad of folded, and 0.50 continuous seconds of clear shell/pads and near-floor tires. Both tires had named solver contacts on every physics tick during the first qualifying hold and the final 8.50–9.00 s window in all active runs. Neither pad, beam nor shell touched the floor in either hold. The lowest final pad clearance measured about 103 mm. Packets timestamped beyond the registered 9.00 s horizon are excluded. [Front contact summary](active-front-2ms/contacts.json) · [Back contact summary](active-back-1ms/contacts.json)

Run the read-only audit from the repository root with standard Python:

```sh
python gazebo_bridge/check_scout_righting.py
```

To re-run a physical case in the verified Windows Gazebo environment, use a new output directory:

```powershell
$px = Join-Path $env:LOCALAPPDATA 'pixi/bin/pixi.exe'
$mf = Join-Path $env:LOCALAPPDATA 'LoadWise/gazebo-harmonic/pixi.toml'
& $px run --manifest-path $mf python gazebo_bridge/righting_trial.py --mode active --direction front --step 0.002 --out build/righting-repeat/front-2ms
```

The recorded matrix used `--direction front|back`, `--mode active|off` and `--step 0.002|0.001`. This experiment uses Gazebo Harmonic/DART with host-side commands and ideal simulated pose feedback on a flat rigid floor. It evaluates two broad-face falls in an unobstructed area. A physical prototype, other floor conditions, lateral falls and recovery under the carrier require separate tests.
