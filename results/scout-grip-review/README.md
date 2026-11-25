# Two-wheel pickup at station A

[Watch the continuous pickup](grip.mp4) · [Inspect the lifted specimen at native photo size](grip.jpg) · [Open the camera and contact receipt](media.json)

The free 2 g test piece measures 27 × 30 × 20 mm. It begins on a fixed support 120 mm above the floor. At the start of the clip, the two pads are open. They extend and close around the loose piece before the carriages rise. The physical solver last reported a source-support contact at 3.610 s. In the 6.000 s photograph, the left and right pads both report contact and the bottom of the specimen is approximately 25.62 mm above the source table.

The film covers 2.00 through 6.56 simulated seconds. Each of the 115 frames uses a consecutive 25 Hz recorded sample. Gazebo/DART integrated the free rover, jaws, loose specimen and table contacts with a 2 ms timestep. A native QNX 8 process issued wheel torque and recovery-lever references. The host supplied the task schedule and hand servo commands. Isaac Sim photographs the original poses with its timeline paused. The sculpture, finish, lamps and floor coating are optical assets. [Physical source and native session](../scout-balanced/native/place/2g-2ms/)

In this trial the registered lift criterion passed with at least 25.542 mm of measured table clearance. Later in the full trial the receiving table first supported the specimen at 33.628 s. The final hand-withdrawal and rest criterion failed. The 4.60 s film ends during lift at station A. [Full trial outcomes](../scout-balanced/native/place/2g-2ms/summary.json)

## Reproduce

Run the portable check with Python from the repository root. Pass an installed FFmpeg path to check the stream independently and decode all 115 displayed frames. The recorded [optical mechanism](mechanism.json.gz) includes the three drive links, their two-hand handling equipment, the loose test piece and both fixtures. Rig geometry is specified in metres in each measured link's own frame.

```sh
python isaac_bridge/capture_scout_grip.py --verify results/scout-grip-review
```

On the licensed Isaac Sim 6.2 workstation, use a new destination directory:

```powershell
& "$env:ISAAC_SIM_PATH/python.bat" isaac_bridge/capture_scout_grip.py --output build/optics/grip-review --ffmpeg $env:LOADWISE_FFMPEG
Copy-Item results/scout-grip-review/mechanism.json.gz build/optics/grip-review/
python isaac_bridge/capture_scout_grip.py --verify build/optics/grip-review --ffmpeg $env:LOADWISE_FFMPEG
python isaac_bridge/check_scout_film_color.py build/optics/grip-review --ffmpeg $env:LOADWISE_FFMPEG
```

The photograph is a 2560 × 1440 native render at a requested 192 samples per pixel. The motion frames use the same fixed 40 mm camera and 36 mm horizontal aperture, with requested 48 samples per pixel at 1920 × 1080. After recording the final frame, a separate sensor pass measures visible specimen pixels with the real jaws and table still occluding the scene. The color check decodes the entire delivery file and compares the held specimen with its master photograph. The receipt identifies the original frame number, simulation time, all 27 world poses by digest, and each frame's bilateral and source contacts. The full native journal and Gazebo geometry remain available to check the per-link transforms. [Workshop lighting and concrete](../../assets/factory-optics/README.md)
