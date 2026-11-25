# Industrial Scout floor test

The unloaded 70.164 kg, two-wheel manipulator traversed a 14 mm covered cable, an 80 mm raised deck and a 1.20 m descent, then stopped on level ground. Both wheels are powered cylinders with 120 mm radius and 90 mm width. The raised plates span 1.16 m. The two open grippers hold their neutral angles with finite joint effort.

The initial primary and finer-step trials used host balance feedback. The 1 kg pickup at its fixture is a separate experiment. The profile in [plan.json](plan.json) lists every top-face junction in world metres, the motion reference and the acceptance thresholds set before execution.

A third 1 ms run used the native QNX 8.0.0 x86_64 wheel governor. It received 2,300 moving-reference samples and returned the finite torque physically applied to both wheels. A separate exact-scene host commissioning run preceded it. Both wheels touched every named surface and the vehicle reached the terminal target. The full request/reply journal and [native review](native/review.json) identify this take as `industrial-floor-1f6fad3da5d114bb`. The median lockstep host round trip was 1.136 ms across 2,300 samples. The timestep remains simulated time.

The firmware binds the entire articulated Scout model to digest `f72a530348b40539d84131d4decfc538e4a13af4c80b3057286072e10b319276`. The registered native and commissioning SDF share SHA-256 `8ac79a922bca76ac43cb3a05d61954124d57c87d36cbcd9d158f8ded64642824`. External sensors on the floor and plates measure contact without changing the robot XML. Both SDFs include every collider and contact probe. The original host study's source is preserved at Git commit `553a867`.

| Gazebo Sim 8.10.0 / DART 6.19.5 | 1 ms | 0.5 ms |
| --- | ---: | ---: |
| Final axle position, 4.50 m target | 4.506669 m | 4.506669 m |
| Maximum absolute body pitch | 7.5922° | 7.5985° |
| Minimum axle height over central crest | 0.199999 m | 0.200000 m |
| Maximum absolute speed over final 0.6 s | 0.001391 m/s | 0.001391 m/s |
| Peak applied torque, per wheel | 7.3363 N·m | 7.3410 N·m |
| Both tyres observed on all seven surface sections | Yes | Yes |

[review.json](review.json) joins the primary axle trace and per-wheel contact names at 25 Hz. Each frame includes all positive contact names in the preceding 40 ms. Both runs retain 575 poses, 2,300 controller observations, joint efforts, exact SDF and original Gazebo contact packets. The floor underneath the raised plates is continuous. Shell and finger contact probes reported no strikes. The route has a straight centreline and an unobstructed 1.16 m wide raised deck. Sidewall avoidance and loaded terrain travel require separate experiments.

Run the two measurements in separate empty output directories using the locked project Gazebo environment. With the repository at the working directory:

```sh
pixi run --locked --manifest-path "$LW_PIXI_MANIFEST" python -m gazebo_bridge.industrial_floor_course --out build/course-repeat/1ms --step .001
pixi run --locked --manifest-path "$LW_PIXI_MANIFEST" python -m gazebo_bridge.industrial_floor_course --out build/course-repeat/0p5ms --step .0005
python -m gazebo_bridge.industrial_floor_course --review build/course-repeat
```

From a portable checkout, the following command re-decodes both archives of gz-msgs packets, joins measured wheel positions to recorded trajectories and reproduces the saved verdicts. This check uses Python's standard library.

```sh
python -m gazebo_bridge.industrial_floor_course --review results/industrial-floor-course --check
```

Build the model-bound reference binary first to verify the native archive. A fresh measured native run requires the team's verified QNX VM, a matching QNX build and the owner's local target configuration.

```sh
python -m runtime.build_industrial_scout
python -m gazebo_bridge.industrial_floor_native --verify --out results/industrial-floor-course/native --host-gate results/industrial-floor-course/commission
pixi run --locked --manifest-path "$LW_PIXI_MANIFEST" python -m gazebo_bridge.industrial_floor_native --commission --out build/course-native/commission
pixi run --locked --manifest-path "$LW_PIXI_MANIFEST" python -m gazebo_bridge.industrial_floor_native --out build/course-native/native --host-gate build/course-native/commission --owner-config "$LW_OWNER_CONFIG" --write-review
```
