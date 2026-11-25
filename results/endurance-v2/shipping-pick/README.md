# Shipping F low-shelf pick

A guided fork station retrieved one free carton from slot **F-N1-L1-B1** and placed it on a receiving stand **1.32 m south of the shelf**. The selected carton and its initial dimensions and pose match the [registered 4K rack photograph](../../endurance-review/factory-square/shipping-stock-optics/). The trial adds two slots under the carton for a pair of 25 mm tines, a powered reach rail, a vertical slide and a separate slotted receiver. This is a versioned station at one address. The other 29 inventory locations keep their original optical model.

| Condition | Controller | Physics step | Final result | Net horizontal travel |
| --- | --- | ---: | --- | ---: |
| Slotted source and receiver | QNX 8.0.0 x86-64 | 1 ms | Carton supported on receiver, fork withdrawn | 1.319926 m |
| Original flat shelf surface at this address | Same QNX executable | 1 ms | Insertion held on all 2,600 samples | 0 m |
| Slotted source and receiver | Windows host build of the controller | 0.5 ms | Carton supported on receiver, fork withdrawn | 1.319926 m |

In the positive native trial, both tines first touched the carton at 7.370 simulated seconds. Its underside reached 0.413755 m above floor, **72.755 mm above its surveyed starting height** (0.341 m) and **73.755 mm above the physical shelf surface** (0.340 m). Both tines and the receiver registered contact at the 13.529 s handoff. The controller reached `PLACED` at 16.67 s after withdrawing. At the end of the 26 s recording, the carton centre was 0.074 mm from the receiver centre in plan, with at least 100.6 mm of separation from the fork. Changing to the finer host solver changed the peak measured lift by 0.019 mm. These are single-trial simulation results. [Independent physical audit](report.json)

The workcell assumes a rigid, uniformly loaded **12 kg** carton measuring 680 × 790 × 490 mm, and a dry contact coefficient of 0.8. Gazebo reported 12 kg for the carton, 18 kg for the reach carriage and 7 kg for the fork assembly. The carton has its own dynamic model, gravity and box collision. During transfer its load path changes from shelf to tines to receiver through solver contacts. The experiment covers the station stroke and the receiving stand. It does not establish carton crush strength, payload capacity, wheeled travel, upper-rack reach or a whole-factory production rate. [Geometry and control assumptions](plan.json) · [Criteria set before acquisition](acceptance.json)

## Native command path

The host observes joint positions/rates, carton pose and contacts in Gazebo Sim 8 / DART. Each 10 ms control period it sends the registered world digest, carton address, fork-channel clearance and measurements to the native program. QNX checks the model and stock identity, selects the transfer phase, and returns both bounded joint forces. The host applies those forces to the reach and mast joints on every solver step. Limits are 145 N horizontal and 400 N vertical. Measured native peaks in the successful trial were 92.5 N and 236.5 N. The flat shelf gave only 5 mm of declared insertion space, and its run produced no tine or receiver contact. The same QNX ELF controlled both worlds. The physics clock advances synchronously with the workstation bridge. [Registered binary and guest proof](native/native.json) · [Raw QNX exchanges](native/wire.json.gz) · [Applied forces](native/actuation.json.gz)

The first host commissioning attempt held at sample 29 even though a donor contact had just arrived. A binary floating-point comparison placed the solver timestamp a fraction past the nominal observation time. Comparing the two timestamps on the solver's integer nanosecond clock fixed the lost indication. The excerpt includes the original solver message, the two decisions around the event and hashes of the full failed run. [Commissioning excerpt](commissioning-clock.json)

## Reproduce

Run from the repository root. Standard Python can cross-check the retained Gazebo data, QNX packets, declared geometry, positive and negative outcomes, and altered-evidence tests.

```sh
python -m gazebo_bridge.check_shipping_pick --check
```

To acquire new runs, build the host executable with a C++17 compiler and the native executable in the QNX SDP 8 environment. Set `--compiler` on Windows if the installed host compiler is outside PATH. Use the locked Gazebo Harmonic Python environment for the three acquisition commands below. Pass the path to your existing private owner configuration to native trials and use new output directories. The repository carries the measured evidence and controller source. Local SDKs and SSH credentials stay on the workstation.

```sh
python -m runtime.shipping_pick
python -m runtime.shipping_pick --qnx
python -m runtime.replay_shipping_pick
python -m gazebo_bridge.shipping_pick --case adapter --step .001 --owner-config /path/to/private-operator.json --out build/shipping-repeat/native
python -m gazebo_bridge.shipping_pick --case flat --step .001 --owner-config /path/to/private-operator.json --out build/shipping-repeat/native-flat
python -m gazebo_bridge.shipping_pick --case adapter --step .0005 --out build/shipping-repeat/host-fine
python -m gazebo_bridge.check_shipping_pick --root build/shipping-repeat --write
python -m gazebo_bridge.check_shipping_pick --root build/shipping-repeat --check
```

Each run preserves the instantiated SDF, solver contact messages, world poses, wire transcript, per-step applied efforts and source hashes. The [workcell generator](../../../gazebo_bridge/shipping_pick_world.py) owns metre coordinates and collision bodies. The [acquisition](../../../gazebo_bridge/shipping_pick.py) owns sensing and the application of effort. The [native controller](../../../runtime/shipping_pick.cpp) owns authorization and motion phases. The [auditor](../../../gazebo_bridge/check_shipping_pick.py) independently derives support and displacement from the recorded carton and joint motions.

## Optical replay

Open the [recorded workcell](../../../submission/Shipping-Pick.html) with the `submission` and `results` directories adjacent. The film follows the successful native trial at 20 frames per second. The side view uses the recorded links in each selected case. Selecting the flat shelf opens its own refused trial. The player shows the native reply, both applied actuator forces and the contact observations at the displayed instant.

For a fresh render, generate the [hall and rack inputs](../../endurance-review/factory-square/shipping-stock-optics/README.md#reproduce) and pass those two paths to the Isaac Sim Python launcher. Use an empty output directory and an FFmpeg executable with a sibling ffprobe executable. The capture reads the positive trial directly and never advances the physics timeline.

```sh
ISAAC_PYTHON -m isaac_bridge.capture_shipping_pick --hall build/shipping-stock-replay/hall.json.gz --stock build/shipping-stock-replay/stock.json.gz --trial results/endurance-v2/shipping-pick/native --ffmpeg /path/to/ffmpeg --out build/shipping-pick-replay
python -m isaac_bridge.capture_shipping_pick --check --out build/shipping-pick-replay
```

Verify the packaged capture, regenerate the page and check its local browser evidence from the repository root.

```sh
python -m isaac_bridge.capture_shipping_pick --check
python -m isaac_bridge.check_shipping_pick_film --check
python -m operator_ui.export_shipping_pick
python -m operator_ui.export_shipping_pick --check
node operator_ui/check_shipping_pick.mjs --check
```

The film check compares projected and decoded carton-label positions at three recorded instants. To repeat the decode, pass `--ffmpeg /path/to/ffmpeg` to `isaac_bridge.check_shipping_pick_film`.
