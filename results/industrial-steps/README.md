# Square-edged factory thresholds

The empty 70.164 kg v1 Scout crossed three 10 mm vertical rises and the matching descent. On first contact with a 20 mm riser, the controller saturated at 24 N·m per wheel, the shell contacted the first tread and the mission stopped. The same 120 mm radius tyres, 4.50 m target, position reference, motor limits and mass were used for both cases.

| Measurement | 10 mm risers | 20 mm risers |
| --- | ---: | ---: |
| Peak pitch at 1 ms | 8.927° | 38.357° |
| End position | 4.5067 m | 0.9837 m |
| Every tread touched by both tyres | Yes | No |
| Largest simultaneous tyre gap sampled at 100 Hz | 0.20 mm | 1.11 mm |
| All links airborne for at least 20 ms with 2 mm tyre clearance | No | No |

Each tread spans 0.50 m along travel and 1.16 m across the lane. The three 10 mm rises total 30 mm. The 0.5 ms repeat reached the same final position and all the same tread sections. Peak tilt was 9.051°. In the separate [80 mm ramp study](../industrial-floor-course/README.md) the same empty vehicle traversed the continuous incline. Top height alone does not determine mobility.

The registered [plan](plan.json) defines contact and flight criteria. The [host review](review.json) contains both primary trajectories, both surface profiles with their vertical edges, the measured tyre contacts and the repeat comparison. A passive bounce observable only between the sample instants or below the declared clearance is outside the resolution of the flight check.

The 10 mm trial was also run with the QNX 8.0.0 wheel governor in the loop. All 2,300 received commands matched both applied wheel torques and the portable C++ replay. Both wheels contacted each tread and the machine stopped at 4.5067 m. [Native run and contact timeline](native-10mm/review.json)

```sh
pixi run --locked --manifest-path "$LW_PIXI_MANIFEST" python -m gazebo_bridge.industrial_steps --out build/steps-10 --riser-mm 10 --step .001
python -m gazebo_bridge.industrial_steps --review --check
python -m runtime.build_industrial_scout
python -m gazebo_bridge.industrial_steps_native --out results/industrial-steps/native-10mm --verify
```
