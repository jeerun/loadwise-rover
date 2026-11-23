# Two-wheel balance and inspection dispatch

The 208 mm-wide scout stands on two driven wheels sharing one axle. Its body can translate, pitch, roll and yaw freely in Gazebo. Both motors apply finite torque to physical revolute joints. From the same initial 7° forward lean, the powered scout recovered, travelled forward and reversed to its starting point. The unpowered scout passed 35° at 0.14 s and came to rest on its shell at 90° at both physics timesteps. [Frozen plan](plan.json) · [Independent audit](audit.json)

| Physical measurement | Feedback, 2 ms | Feedback, 1 ms | Motors off, 2 ms | Motors off, 1 ms |
|---|---:|---:|---:|---:|
| Peak pitch magnitude | 7.083° | 7.098° | 90.000° | 90.000° |
| Recovery RMS pitch, 1.00–1.50 s | 0.200° | 0.198° | 89.997° | 90.000° |
| Largest station error, 5.10–5.50 s | 12.76 mm | 12.83 mm | 290.06 mm | 289.65 mm |
| Final RMS pitch, 9.90–10.50 s | 0.077° | 0.077° | 90.000° | 90.000° |
| Peak torque per wheel | 0.00845 N·m | 0.00845 N·m | 0 | 0 |

The feedback runs reached +0.219 m/s outbound and −0.219 m/s on return. The 2 ms trial ended 0.55 mm behind its starting axle position. The unpowered trials remained in the archive for the entire 10.5 s and failed mission acceptance. The fallen baseline provides a physical initial condition for separate self-righting studies. [Powered trace](active-2ms/trace.csv) · [Unpowered trace](off-2ms/trace.csv)

## Combined dispatch

The follow-up used the original carrier, floor and machine bodies from the clear factory passage. The 18 kg base and 30 kg rigid load stood over the scout at release. The scout drove through the 0.32 m-wide machine gap to the 2.50 m inspection station, stopped, then reversed through it and stopped beneath the carrier. Both complete trials met the earlier registered motion, dwell, contact and clearance requirements. [Dispatch plan](dispatch-plan.json) · [2 ms mission](dispatch-2ms/mission.json) · [1 ms complete repeat](dispatch-1ms-repeat/mission.json)

| Dispatch measurement | 2 ms | 1 ms complete repeat |
|---|---:|---:|
| Smallest sampled carrier underside clearance | 22.03 mm | 22.13 mm |
| Smallest sampled side clearance inside the machine passage | 56.00 mm | 56.00 mm |
| Final axle position relative to release | −0.23 mm | −0.23 mm |
| Positive named left-tire/floor solver events in 26 s | 12,997 | 25,994 |
| Named scout-to-carrier or machine solver events in 26 s | 0 | 0 |

The maximum sampled return speed magnitude was 0.484 m/s. The minimum clearance is reconstructed independently from rotating body corners, the two wheel spheres and carrier/world geometry. The audit decodes the separate Gazebo solver contact packets, uses their own simulation timestamps and excludes packets past the 26.0 s observation window. A first 1 ms attempt produced all 2,600 kinematic samples and the mission file. Its process exited before saving the contact packets. That attempt is classified as incomplete. A fresh run with unchanged input and a separate transport partition produced the complete journal. [First 1 ms attempt](dispatch-1ms/mission.json) · [2 ms contact summary](dispatch-2ms/contact-summary.json) · [Complete repeat contact summary](dispatch-1ms-repeat/contact-summary.json)

## Mechanics and controller

World +X is the outbound direction, +Y points left and +Z points up. Positive pitch about +Y leans the COM forward. A 0.32 kg rectangular body measures 76 × 128 × 66 mm and its COM sits 37 mm above the axle. Two 25 g spherical tire collision bodies have 24 mm radius and 160 mm track. Their centres have fixed lateral spacing and each rotates independently about +Y. At upright equilibrium the shell top sits 94 mm above the nominal floor. The chassis has no pitch constraint, caster or stabilizing body actuator. [Generated world](active-2ms/world.sdf)

Let `x` be axle position, `θ` body pitch, `u` the sum of both wheel torques, `m` body mass, `w` mass per wheel, `l` COM height above the axle and `r` wheel radius. Let `I` be body pitch inertia about its COM and `Iw = 0.4 w r²` the inertia of each spherical wheel. Near upright, ideal rolling and small pitch give

```text
[ M   H ] [ ẍ ]   [  u/r        ]
[ H   J ] [ θ̈ ] = [  m g l θ − u ]

M = m + 2w + 2Iw/r²       H = m l       J = I + m l²
```

Positive wheel torque acts with equal and opposite reaction on the body. Pole placement gives the four gains for total wheel torque using desired continuous-time poles −2.6, −3.3, −13 and −17 per second. The state order is axle position error, axle velocity error, world pitch, and world pitch rate. The code solves the fourth-order characteristic polynomial directly. It applies `−K · state`, divides by two and clips each wheel at ±0.022 N·m every 10 ms. The model's tire friction coefficient is 0.80. Gazebo resolves contact forces, wheel rotation and shell impacts against physical solids. The controller receives ideal host observations and encoders are separately logged. The test assumes a flat floor and fixed mass properties. It covers small-angle balance recovery. Recovery from a fully fallen rest requires a separate trial. [Controller source](../../gazebo_bridge/balance_trial.py) · [SDF model builder](../../sim/balancing_scout.py)

## Reproduce

The following audit uses Python's standard library and checks plan, source and artifact SHA-256 values, measured quaternions, wheel and shell geometry, trajectory windows, torque limits and the retained contact journal.

```sh
python gazebo_bridge/check_balance_scout.py
```

For a fresh Gazebo run from the repository root, the tested Windows environment uses the team Pixi manifest and Gazebo Sim 8.10.0 with DART 6.19.5. The scripts keep these trials separate from the QNX-governed rover runs. Supply new output paths. The Gazebo Windows transport prints a descriptor warning on startup. The successful dispatch journals contain decoded physical tire contacts and versioned receipts. [Installed versions](../physics_setup/versions.json)

```powershell
$px = Join-Path $env:LOCALAPPDATA 'pixi/bin/pixi.exe'
$mf = Join-Path $env:LOCALAPPDATA 'LoadWise/gazebo-harmonic/pixi.toml'
$env:GZ_PARTITION = 'loadwise-balance-four'
& $px run --manifest-path $mf python gazebo_bridge/balance_trial.py --step 0.002 --mode active --out build/balance-fresh/active-2ms
& $px run --manifest-path $mf python gazebo_bridge/balance_trial.py --step 0.002 --mode off --out build/balance-fresh/off-2ms
$env:GZ_PARTITION = 'loadwise-balanced-dispatch'
& $px run --manifest-path $mf python gazebo_bridge/balance_dispatch.py --step 0.002 --out build/balance-fresh/dispatch-2ms
```

Repeat with `--step 0.001` and new output directories for the finer timestep. Both scripts were run at both step sizes with these options. All displayed values use Gazebo simulation seconds. There is no hardware or native QNX balance-controller timing measurement in these runs.
