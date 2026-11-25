# Two-wheel Scout with articulated deck shoulders

Two 27 mm-radius rotary bearings now sit above the chassis lid. Each side has an internal trunnion, short riser, external deck pivot, elbow, wrist and side clamp. Both drive wheels and all arm joints have finite effort authority. The armature weighs 70.964 kg. The free specimen has an unchanged 135 × 127.5 × 100 mm envelope. Its uniform internal ballast and inertia change together. There is no adhesive grasp, fixed joint to the specimen or wheel fixture. [Physical model](../../sim/scout_shoulder_v2.py) · [Registered test](plan.json)

## Measured full-cycle results

Every trial closes both jaws, lifts, holds from 8–11 s, sets down and opens the jaws at the same original support. The actual result includes set-down and release. All four trials used the same SDF geometry, arm gains, speed schedule, friction and rated motor effort. Gravity compensation uses the known specimen mass. The wheel governor uses the same unloaded plant gains.

| Ballast | Minimum clearance during hold | Peak body pitch | Actual outcome at original station |
|---:|---:|---:|---|
| 1 kg | 223.45 mm | 2.44° | Returned and released |
| 2 kg | 219.15 mm | 5.61° | Returned and released |
| 3 kg | 193.05 mm | 8.45° | Gripped and held, then fell during return |
| 5 kg | 123.13 mm | 17.12° | Gripped and held, exceeded the 12° pitch criterion and fell during return |

Both pads contacted the free box at every 100 Hz hold sample in all four trials. The 1 and 2 kg results also passed at a 0.5 ms integration step. The largest complete delivery in this experiment was **2 kg**. It is specific to these four tested masses, the modeled surfaces, station geometry, schedule and controls. [All matched trials, failures and comparison](payloads.json)

Across the 1 kg hold the smaller excursion of the two additional pivots was 13.79° from its pre-grip attitude. Their bearing rims stayed at least 6.56 mm above the chassis lid throughout the sampled motion. A Coulomb contact model and perfectly rigid links idealize hardware compliance, gearbox backlash and available electric power.

## Control and reproduction

Gazebo Harmonic/DART integrates the physical plant on the Windows host. A 100 Hz lockstep QNX 8.0.0 x86-64 process selects balancing torque for both wheels. The host controls all arm servos, including the new shoulder pivots. For each qualified mass, the native ELF checks the model, free specimen and fixture signature before motion. A deliberate startup request for the other payload gets exit 6 and zero output. Each independent run stores its sampled poses, joint angles and applied efforts, original Gazebo contact packets and receiver-side native evidence. The 1 kg and 2 kg native builds use separately hashed physical registrations. [1 kg session](native/native.json) · [2 kg session](ballast/2kg/native/native.json)

Run the simulation commands in the project Gazebo environment. Run the QNX build after sourcing your installed SDK environment and use a local owner file for your authorized target. New output folders prevent overwriting a recording.

```text
python -m runtime.build_scout_shoulder --mass 1
python -m runtime.build_scout_shoulder --mass 1 --qnx
python -m gazebo_bridge.scout_shoulder_pickup --mass 1 --step .001 --out build/shoulder-1
python -m gazebo_bridge.scout_shoulder_pickup --mass 1 --step .0005 --out build/shoulder-1-fine
python -m runtime.scout_shoulder_qnx --host-gate build/shoulder-1 --owner-config <local-owner-file> --out build/shoulder-1-native
python -m runtime.build_scout_shoulder --mass 2
python -m runtime.build_scout_shoulder --mass 2 --qnx
python -m gazebo_bridge.scout_shoulder_pickup --mass 2 --step .001 --out build/shoulder-2
python -m runtime.scout_shoulder_qnx --host-gate build/shoulder-2 --owner-config <local-owner-file> --out build/shoulder-2-native
python -m gazebo_bridge.compare_shoulder_payloads
```

The first 1 kg commissioning run held the case but allowed the wheel axle to move too far at release. The case center passed the tip of the cantilever and the case fell. This trial retains its original control source, world, poses and contacts. The revised wheel pole selection regulates station position more tightly during lift and release. All formal ballast trials and repeats use those same gains. [Commissioning trace](commissioning/return-overhang/receipt.json)
