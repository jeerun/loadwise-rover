# Inspect the two deck pivots

At 9.48 s, look between the split service lid and each raised arm. The grey fork belongs to the lower riser. The light casting turns on the steel cross pin between its two ears. A bronze sleeve and a dark wiper surround each exposed pin end. The space under the loose orange parts case stays visible from the main camera. The arms start just behind the scanner and access drawers.

The [registered optical asset](mechanism.json.gz) is in metres local to 15 recorded rigid links, including the carrier, both wheels, eight arm and pad links, two risers, case and fixed transfer station. The [QNX trial](native/motion/receipt.json) records a 70.964 kg unloaded balancing machine and a separate 1.000 kg case. Two real, independent rotary joints split the booms at the deck. QNX computes the final drive-wheel torques. The host runs the finite arm, bearing and finger actuators in Gazebo/DART.

The [bearing measurements](bearing-registration.json) reconstruct the pin ends from the parent and child transforms in 450 original frames. The largest mismatch was 0.000385 mm and the measured rotation was 14.052° on each side. The formed covers, gaskets, wipers and service markings are optical parts. The [SDF](native/motion/world.sdf) defines the load-bearing physics shapes. A personnel door and 0.90 m bench in the background give scale. The case rests on a separate 0.60 m source stand at the beginning and end of the trial.

## Reproduction

The pose, joint and visual assembly checks run on a normal Python installation.

```sh
python operator_ui/bake_shoulder_scout.py --check
python operator_ui/check_shoulder_bearings.py --check
```

Use an installed Isaac Sim 6.2 Python launcher and FFmpeg for new photographs and the complete 25 fps film. The following PowerShell commands expect `ISAAC_PYTHON` and `FFMPEG` to contain paths to the local executable and launcher. Each capture takes a new output directory.

```powershell
$trial = 'results/scout-shoulder-v2/native/motion'
$model = 'results/scout-shoulder-v2/mechanism.json.gz'
& $env:ISAAC_PYTHON isaac_bridge/capture_industrial_scout.py --source $trial --mechanism $model --joints --output build/optics/shoulder-joints-take1
& $env:ISAAC_PYTHON isaac_bridge/capture_industrial_scout.py --source $trial --mechanism $model --ffmpeg $env:FFMPEG --output build/optics/shoulder-film-native
python isaac_bridge/capture_industrial_scout.py --joints --verify results/scout-shoulder-v2
python isaac_bridge/capture_industrial_scout.py --ffmpeg $env:FFMPEG --verify results/scout-shoulder-v2
```

The hero and bearing cameras use a native 3840 × 2160 render product with 384 path samples per pixel. The film covers 0.04–18.00 s with 450 measured states, 1920 × 1080 and 32 samples per pixel. Each exposure places the recorded links into a paused Isaac timeline. Source contacts, angles, clearances, poses and run IDs come from the Gazebo trial. Absolute frame numbers in the optical receipts start at 1.

The [main view](grip.jpg), [continuous motion](grip.mp4) and [main capture manifest](media.json) share that source. The [bearing close-up](joints.jpg) has its own [camera and visibility receipt](joints-camera.json). Both camera views expose clean engineering imagery first, then identify each pin end and the loose case from separate diagnostic exposures. The independent movie decoder checks each delivered frame for marker leakage. The [original full-size Scout](../scout-industrial-grip/grip.jpg) uses the same main perspective and the original unsplit shoulder booms.
