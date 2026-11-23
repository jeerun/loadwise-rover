# The two hands ride through the factory with the scout

The 100 Hz wheel-balance and hand controller runs on the same free two-wheel chassis for the entire mission. Two powered slides lift the carriages, two extend the forearms and two close the lipped pads on a free 2 g specimen. The original 320 mm doorway now lies between the pickup support at x=0.079 m and the receiving support at x=1.125 m. The four-wheel carrier is parked 1.40 m to the side so its deck clears the workstations. [Registered geometry and criteria](plan.json) · [Machine-readable results](audit.json)

| Physical outcome | Closed hands, 1 ms | Closed hands, 2 ms | Open hands, both steps |
|---|---:|---:|---:|
| Minimum rise in the early proof window (14 mm required) | 1.17 mm | 25.01 mm | ≈0 mm |
| Crossed both door faces while held | Yes | Reached entry only | Item stayed on source |
| Net forward specimen displacement | 1.055 m | 0.735 m | ≈0 m |
| Receiver-only support in final window | 100% | 0% | 0% |
| Meets every registered criterion | No | No | No |

At 1 ms the specimen crossed the entry at 13.91 s and the exit at 21.99 s with bilateral named pad contacts throughout the measurement window. The nearest moving solid retained 55.5 mm lateral clearance. After release the item had direct support from the receiving surface, with 57.0 mm conservative pad withdrawal and a peak final specimen speed of 9.81 mm/s. This run missed the early lift threshold before its later rise and transfer.

The body-frame link poses show both carriages rising 102.4 mm above neutral and both forearms extending 34.5 mm. The inside motion of the left and right pads reached 17.9 and 19.2 mm respectively. These independent pose measurements agree with the physical slider encoders within 0.001 mm on the 1 ms run.

At 2 ms the early lift passed. The scout made positive contact with a wall, the specimen stopped short of the exit and touched the floor at 33.826 s after release. Both open-hand controls drove the chassis and left the item on the source. These results show timestep sensitivity of this coupled gripper, contact solver and balance controller. All four sessions are available for inspection.

## Reproduction

The audit decodes the original solver messages, checks direction, reads each wheel and specimen pose, reconstructs the rigid envelopes and tests both support surfaces. Each session has 3,850 control samples at 100 Hz and its corresponding 25 Hz live stream. The compressed streams retain their signed original bytes. The archived original handling worker has an LF-normalized SHA-256 in each run's receipt.

~~~powershell
.venv/Scripts/python.exe gazebo_bridge/check_factory_handling.py
~~~

To start a new physical capture with the [verified Windows host](../../../docs/SETUP.md), choose a new output path. The original four runs used the two grip modes at 0.001 and 0.002 s. The current worker also reports pickup-support force. Repeated contact dynamics can vary.

~~~powershell
$pixi = Join-Path $env:LOCALAPPDATA 'pixi/bin/pixi.exe'
$manifest = Join-Path $env:LOCALAPPDATA 'LoadWise/gazebo-harmonic/pixi.toml'
& $pixi run --locked --manifest-path $manifest python gazebo_bridge/scout_handling_live.py --case handling --step .001 --out build/new-factory-handling
~~~

