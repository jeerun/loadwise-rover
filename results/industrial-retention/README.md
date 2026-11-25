# A loose case through a fall

A guided 32 kg carriage struck the industrial v1 robot with its 1 kg case stowed in a passive steel pocket. The grippers stayed open. Gazebo/DART solved the impact, the machine's fall and the free case's contacts. The host supplied bounded torque to two recovery struts and the drive wheels. The separate pickup and floor studies include native QNX wheel control.

| 1 ms experiment | Impact | Peak body tilt | Regained wheel balance | Case touched floor |
| --- | ---: | ---: | --- | --- |
| Closed pocket, active struts | 0.942 s | 92.20° | From 6.63 s | No |
| Closed pocket, wheel-only recovery | 0.942 s | 94.34° | Still at −90.00° at 15 s | No |
| Aft wall physically removed, active struts | 0.940 s | 44.97° | Full fall gate missed | No |
| Aft-wall contact disabled, original mass and inertia | 0.942 s | 91.73° | From 6.72 s | Yes |

During the successful run the loose case shifted 15.61 mm within the moving carrier. Its lowest corner kept at least 63.78 mm of ground clearance. The largest contact-model penetration beyond the nominal capture envelope was 0.44 mm, within the 3 mm admission threshold. The solver reported positive ground contact on both tyres throughout the assessed final interval. At 0.5 ms the same closed-pocket experiment reached 92.06° and regained sustained wheel balance at 6.64 s.

The case occupies its own unconstrained six-degree-of-freedom model. The catcher includes a floor, side and end plates and two upper straps. The registered test starts with the case stowed. An actual input force moves a guided cart. The machine trips its wheel balance in response to measured motion, settles on its back, and only then deploys the struts. [Review and trial IDs](review.json) · [Pre-run thresholds](plan.json)

The additional contact-only diagnostic preserves vehicle mass, centre of mass and inertia. It removes the aft plate's collision and display surface. The incoming carriage first touched at the same simulation time and with the same approach speed as the closed-pocket measurement. The machine recovered in both runs. In the diagnostic the case left the envelope by 0.512 m and the solver registered case-to-ground contact at 13,363 timesteps. This isolates the role of aft support in the tested collision.

```sh
pixi run --locked --manifest-path "$LW_PIXI_MANIFEST" python -m gazebo_bridge.industrial_retention --out build/retention/closed --policy active --step .001
python -m gazebo_bridge.check_industrial_retention
```

The verifier re-decodes collision packets and tests the eight world-space case corners at each exported pose. During acquisition, each solver step supplied the box orientation and centre used for its minimum body-local and ground margins. This experiment addresses one guided longitudinal impact in simulation. All versions, including the open keeper with a different fall outcome, remain in the report.

## Offline operator replay

Open [Recovery bench](../../submission/Recovery.html) to inspect the impact, scrubbing each measured link pose and case clearance or orbiting the machine. The station camera is an Isaac Sim photograph of a single Gazebo pose. Playing a trial or moving its time slider switches to its physical pose history. Source shapes reveal the original rigid geometry and hide the optical crash-carriage guide. The [threshold view](../../submission/Recovery.html#steps) includes the actual QNX-controlled 10 mm crossing and its separate host comparison. The [push-off view](../../submission/Recovery.html#push) exposes strut torque, shaft power and the measured limit on whole-vehicle flight.

The separate [linear-foot experiment](../../submission/Recovery.html#hop) uses two vertical sliders. The original 1 ms host trial measured 244 ms of qualified flight and 122.98 mm maximum clearance under the lowest collider. The display joins the 25 Hz link poses to the 500 Hz clearance curve and every intervening solver ground contact. It includes the 0.5 ms repeat and the same-mass disabled-launch control. [Physical evidence](../industrial-linear-hop/review.json)

Open the [native wheel trace](../../submission/Recovery.html#hop-qnx) to inspect the independent QNX run. The guest issued 600 commands for both wheels, including 37 zero-torque orders when the tires cleared 2 mm. Some of these samples occurred while the shoes still touched the floor. The host drove and retracted the finite linear actuators. [Native command and contact evidence](../industrial-linear-hop/native/review.json)

The [floor contact photograph](recovery.jpg) and [jump photographs](../industrial-linear-hop/OPTICAL.md) record actual solver poses. The three-dimensional linear-foot review mounts the [production equipment shell](../industrial-linear-hop/production-mechanism.json.gz) to 13 recorded moving links. The chassis carries the guide blocks and motor pods. The plungers and shoe treads travel with their two independent prismatic links. Select **Source shapes** to see the solved geometry. The procedural model uses the original LoadWise meshes and the floor uses the documented [factory surface assets](../../assets/factory-optics/README.md).

The powder-coat, rubber and brushed-metal appearances are original design targets. Eighteen optical material bindings use the same [six metric surface maps](../../assets/factory-optics/rover-finish-v1/materials.json) in the browser model and the grounded studio photographs. The contact evidence derives from the recorded rigid colliders.

```sh
python -m operator_ui.export_recovery --check
python -m operator_ui.bake_linear_scout --check
node operator_ui/check_recovery.mjs <python-executable> <chromium-executable> submission/Recovery.html build/recovery-browser
```
