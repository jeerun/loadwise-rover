# Pickup support force calibration

The factory pickup support reproduced a held-out 5 g reference from Gazebo contact wrenches. The estimator sums vertical point forces for the named source–specimen collision pair, deduplicates by simulation timestamp, and divides the median force by the measured world's gravity of 9.81 m/s². The same estimator is used for the 2, 4 and 8 g delivery study. The 5 g reference fixes the specimen shape and centre of mass and scales its inertia with mass. [Registered checks](plan.json) · [Raw-packet verification](audit.json) · [Payload comparison](../payload-weights/plan.json)

| Physics step | Median vertical support reaction | Force-derived mass | Distinct support timestamps | Tire–floor witness timestamps |
|---|---:|---:|---:|---:|
| 2 ms | 0.04904985 N | 4.999985 g | 249 | 251 |
| 1 ms | 0.04904990 N | 4.999990 g | 499 | 501 |

Each independent run stops at 1.10 simulated seconds, before the hands start reaching. The measurement window is 0.30–0.80 s. All positive source/loose collisions had equal and opposite total vertical force across the pair. The predeclared error tolerance was 0.05 g. The digits show numerical reconstruction in this simulator. Physical scale accuracy has not been measured.

In the unloaded runs the specimen was physically removed from the model. The table remained in place. There were zero source–specimen contacts, and the left tire produced positive ground-reaction packets on 251 and 501 distinct simulation timestamps across the same window. Gazebo publishes its contact messages when contacts exist. The unloaded named interface therefore has no numerical mass or force reading. Those archive fields are null. [Gazebo Contact system implementation](https://github.com/gazebosim/gz-sim/blob/gz-sim8/src/systems/contact/Contact.cc)

## Reproduction

The pure-Python verifier reads the original binary Gazebo contact payloads, checks file hashes, source/target identities and matching force pairs, and binds the tested geometry to the actual fixture. Each run archives the pickup table and specimen poses, its SDF, the estimator result and the raw packet stream.

~~~powershell
.venv/Scripts/python.exe gazebo_bridge/check_scale_calibration.py
~~~

From the [verified Windows Gazebo environment](../../../docs/SETUP.md), run a new measurement into a fresh directory. Both cases and both timesteps were exercised.

~~~powershell
$pixi = Join-Path $env:LOCALAPPDATA 'pixi/bin/pixi.exe'
$manifest = Join-Path $env:LOCALAPPDATA 'LoadWise/gazebo-harmonic/pixi.toml'
& $pixi run --locked --manifest-path $manifest python gazebo_bridge/scout_scale_calibration.py --case reference --step .002 --out build/new-5g-reference
~~~

