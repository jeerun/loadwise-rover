# The load in the turn

![Raised-offset cargo at the measured turn, photographed from wheel height](turn.jpg)

At 3.80 simulated seconds the rover carried a 30 kg case high and off centre, bringing the total loaded mass to 48 kg. QNX received state 189 and returned command 235 with the reason TURN. Requested speed was 3.15 m/s, approved speed 0.990493 m/s and measured speed 0.992825 m/s. The steering decision also recorded STEER_REQUEST_INFEASIBLE. Both cameras show the same instant in run `curve-679b334662d8ded6`. [Packet and motion records](../robot_motion/raised_offset_adaptive/) · [Second camera](low.jpg) · [Overhead camera](../replay-cameras/industrial/overview.jpg)

The Windows GPU workstation rendered these 1920 × 1080 stills with Isaac Sim 6.2.0 PathTracing on an RTX 5080. The render requested 128 samples, used fixed focus and held the recorded Gazebo link transforms in a paused stage. The source experiment ran its governor inside QNX. Render lighting, surface finishes and original warehouse scenery are visual assets. The separate camera source leaves the original replay stage and gallery receipts intact. [Capture and lens settings](receipt.json) · [Source stage](../replay-cameras/dock.json) · [Workcell and materials](../replay-cameras/industrial/README.md)

The first camera pass cropped part of the front tire. The selected 34 mm lens leaves the case, mast, wheels and floor contact in frame. The conservative envelope around the four physical wheels and the eight cargo corners fits from 0.153 to 0.957 of frame height in the opening view. This bounds the measured geometry in this camera. Contact forces and stability belong to the physical trial. The two-wheel gripping photograph used alongside this view has its own run and source receipt. [Scout workpiece at 6.00 s](../product-studio/scout-grip.jpg) · [Scout portrait provenance](../product-studio/portraits.json)

The following inspection command passed with the project Python interpreter on Windows, using only Python's standard library.

```sh
python -m isaac_bridge.check_editorial_camera
```

For a fresh rendering, generate the raised-offset replay stage using the original stage runbook, then run the following command with the workstation's licensed Isaac installation. The capture checks the stage, raw source files and native decisions before opening Isaac. Choose an empty destination. GPU driver or renderer differences can change the JPEG bytes. [Stage generation](../replay-cameras/README.md) · [Capture source](../../isaac_bridge/editorial_camera.py)

```powershell
& "$env:USERPROFILE/isaac62/python.bat" isaac_bridge/editorial_camera.py --views turn low --out build/editorial-turn-repeat
python -m isaac_bridge.check_editorial_camera build/editorial-turn-repeat
```
