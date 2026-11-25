# Empty industrial Scout with powered linear feet

Two finite-force vertical foot actuators propel a 79.844 kg unloaded vehicle in Gazebo Harmonic / DART. The event starts from solver-supported rest on a flat floor. This separate prototype has 185 mm of slider travel, a 1,100 N force ceiling, an 850 W per-foot mechanical power ceiling, and a commanded effort slew limit of 12,500 N/s. The controller requests 750 N per side during push-off. A contact gate and the measured slider travel end the stroke.

| Physical run | Peak minimum clearance of every collider | Longest continuous full-vehicle flight | Balanced landing |
| --- | ---: | ---: | --- |
| Enabled, 1 ms | 122.98 mm | 244 ms | Yes |
| Enabled, 0.5 ms | 123.37 mm | 244 ms | Yes |
| Same-mass disabled feet, 1 ms | 0 mm positive flight | 0 ms | Grounded |

The registered full-flight gate requires all physical colliders above 2 mm and zero ground contact for at least 20 ms. The landing gate uses both drive tires' ground contacts and bounded chassis pitch and speed in the final half-second. The [plan](plan.json) defines the operating conditions and the [review](review.json) records the results. Raw Gazebo contact packets, 500 Hz clearance/force traces and 25 Hz link poses are retained in each run directory. These trials cover a simulated empty level-floor launch. The three original host runs use source revision `3d6397e6f0e92f8857860e3bc7388344123f2ec7`.

```sh
python -m gazebo_bridge.industrial_linear_hop --review --check
# Run in the project's Gazebo Harmonic environment; each output directory must be new.
python -m gazebo_bridge.industrial_linear_hop --out build/hop-active
python -m gazebo_bridge.industrial_linear_hop --out build/hop-fine --step .0005
python -m gazebo_bridge.industrial_linear_hop --out build/hop-disabled --off
```

## Native QNX wheel control

The virtual QNX 8.0.0 x86_64 guest selected the final torque for both physical wheel joints every 10 ms of simulated time. The host issued the finite foot and arm efforts. The compiled wheel controller read the measured lower of the two tire clearances and requested zero once both tires cleared 2 mm. Foot contact can continue during some of those samples. A separate 500 Hz measurement determines when the entire vehicle has left the ground.

The [native run](native/native.json) contains 600 Neutrino message-passing decisions in 6 simulated seconds. Every reply matched both applied motor values and the portable C++ replay. There were 563 nonzero wheel commands and 37 zero-torque coasting commands. The rover reached 122.98 mm minimum whole-vehicle clearance, remained in full flight for 244 ms and restored contact at both wheels. The median host round trip was 1.296 ms in this lockstep virtual setup. The [decision audit](native/review.json) identifies the guest binary, timing distribution and recorded inputs. An initial commissioning attempt completed the physical motion but exited before its wire and guest counters were saved. It was excluded from the native result. [Commissioning record](commissioning-incomplete.json)

As an independent check, the [inertial reconstruction](ballistics.json) uses the poses, individual center-of-mass offsets and masses of all 13 moving links. Across four consecutive interior second differences the active 1 ms run measured vertical acceleration between −9.81001 and −9.80997 m/s². The system's center of mass rose 121.77 mm. The forces and velocities of both feet integrated to 140.44 J of positive mechanical work over the complete cycle.

```sh
# Portable evidence inspection, no GPU, guest, simulator or compiler needed.
python -m runtime.linear_hop_qnx --verify --negative
python -m gazebo_bridge.check_hop_ballistics
# Build with the project host C++ compiler, then with the sourced QNX SDP environment.
python -m runtime.build_linear_hop
python -m runtime.build_linear_hop --qnx
# From the project's Gazebo environment with a registered local QNX guest.
python -m runtime.linear_hop_qnx --owner-config /path/to/operator-local.json --out build/new-qnx-hop
```

## Production geometry floor clearance

`python operator_ui/check_scout_floor_clearance.py --check` verifies the floor gap across all 150 recorded frames of the enabled 1 ms host trial. It uses every vertex of the presentation geometry, the measured transforms of all 13 moving links and the dimensions of every physical collision shape. The check uses a fixed 0.1 mm tolerance and takes all frames in order without random sampling. The largest difference was 0.01594 mm. In the photographed frame at 1.84 s, the lowest visible vertex measured 121.30376 mm above the floor and the lowest collider measured 121.30192 mm. This covers the vertical distance to the floor. Side clearance and self-interference require other measurements. [Geometry and pose hashes](production-clearance.json)
