# Empty industrial Scout with powered linear feet

Two finite-force vertical foot actuators propel a 79.844 kg unloaded vehicle in Gazebo Harmonic / DART. The event starts from solver-supported rest on a flat floor. This separate prototype has 185 mm of slider travel, a 1,100 N force ceiling, an 850 W per-foot mechanical power ceiling, and a commanded effort slew limit of 12,500 N/s. The controller requests 750 N per side during push-off. A contact gate and the measured slider travel end the stroke.

| Physical run | Peak minimum clearance of every collider | Longest continuous full-vehicle flight | Balanced landing |
| --- | ---: | ---: | --- |
| Enabled, 1 ms | 122.98 mm | 244 ms | Yes |
| Enabled, 0.5 ms | 123.37 mm | 244 ms | Yes |
| Same-mass disabled feet, 1 ms | 0 mm positive flight | 0 ms | Grounded |

The registered full-flight gate requires all physical colliders above 2 mm and zero ground contact for at least 20 ms. The landing gate uses both drive tires' ground contacts and bounded chassis pitch and speed in the final half-second. The [plan](plan.json) defines the operating conditions and the [review](review.json) records the results. Raw Gazebo contact packets, 500 Hz clearance/force traces and 25 Hz link poses are retained in each run directory. These trials cover a simulated empty level-floor launch.

```sh
python -m gazebo_bridge.industrial_linear_hop --review --check
# Run in the project's Gazebo Harmonic environment; each output directory must be new.
python -m gazebo_bridge.industrial_linear_hop --out build/hop-active
python -m gazebo_bridge.industrial_linear_hop --out build/hop-fine --step .0005
python -m gazebo_bridge.industrial_linear_hop --out build/hop-disabled --off
```
