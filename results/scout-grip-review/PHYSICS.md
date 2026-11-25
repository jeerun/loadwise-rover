# Two-wheel grip and lift evidence

The film and frame viewer use the archived [native 2 g trial](../scout-balanced/native/place/2g-2ms/). The host models the two-wheel Scout, hand servos, two fixed tables and a free 27 × 30 × 20 mm specimen. A real QNX 8.0.0 x86_64 process computed the balancing torque applied to both wheels at every 10 ms control step. Gazebo Sim 8 integrated the plant with DART and a 2 ms physics step. The guest and simulator advanced in lockstep. All times below are simulation times.

| Event | Time | Observation |
| --- | ---: | --- |
| Both pads first touched the specimen | 3.564 s | Both collision pairs appeared in the solver |
| Last touch on the original table | 3.610 s | Source height 120 mm |
| Photograph of the lift | 6.000 s | Two pads in contact, no table support, lowest specimen corner 25.620 mm above the table |
| Last recorded pad contact | 33.602 s | Specimen released at the receiving station |
| First receiving-table contact | 33.628 s | Net longitudinal transfer 1.05647 m |

The registered 5.70–6.55 s hold had at least 25.542 mm of clearance. The early lift, passage while holding and physical deposit passed. The complete transfer missed its registered terminal-rest criterion. Peak final-window specimen speed was 0.01962 m/s against an 0.018 m/s limit. The 1 ms native comparison deposited the same 2 g specimen but reached only 0.484 mm minimum clearance within the registered hold window. The 8 g case at 2 ms missed the receiving table. No physical load rating follows from this study. [Original study](../scout-balanced/README.md) · [Measured outcomes and selected frames](physics.json)

## Independent repetition

| Run | Control | Registered lift | Deposit | Complete transfer |
| --- | --- | --- | --- | --- |
| `scout-floor-6ceaef9c535d4bdb` | Original QNX | Passed | Passed | Failed terminal rest |
| `scout-floor-8b8512842ee0f97e` | New host reference | Passed | Passed | Failed terminal rest |
| `scout-floor-2fd61f2a50ab390f` | New QNX | Passed | Passed | Failed terminal rest |

The three independent sessions used identical SDF bytes. The fresh native run recorded 3,850 request/reply pairs, 3,850 applied wheel commands and 964 published frames over 38.5 s. The guest binary was uploaded, read back and SHA-256 verified. The recorded native replies also matched the host C++ build on all 3,850 observations. Physics, command packets, guest message-passing timing and host round-trip timing are available separately. [Fresh native receipt](repeat-native/native.json) · [Native request/reply journal](repeat-native/exchange.jsonl.gz) · [Physical poses](repeat-native/motion/frames.ndjson.gz) · [Fresh host physics](host-repeat/combined.json)

## Reproduce from the repository root

Use the project Gazebo Harmonic Pixi environment for the two physics commands. Set `LOADWISE_GZ_MANIFEST` to its `pixi.toml`, `LOADWISE_QNX_OWNER` to the operator's private target description, and `LOADWISE_QNX_BUNDLE` to the built QNX x86_64 Scout tools directory. Each destination must be new.

```powershell
pixi run --locked --manifest-path $env:LOADWISE_GZ_MANIFEST python gazebo_bridge/scout_balanced_trial.py place --out build/repeat-grip-host --mass-g 2 --step 0.002
pixi run --locked --manifest-path $env:LOADWISE_GZ_MANIFEST python runtime/scout_balanced_qnx.py place --out build/repeat-grip-qnx --mass-g 2 --step 0.002 --owner-config $env:LOADWISE_QNX_OWNER --bundle $env:LOADWISE_QNX_BUNDLE
```

The portable check needs Python 3.12+ and the reference C++ executable. It reads the previously captured evidence without requiring Gazebo, a GPU, a QNX image or credentials.

```sh
python runtime/build_scout.py
python gazebo_bridge/check_scout_grip_review.py
```
