# After docking

The receiving equipment takes a free 30 kg case from a stopped carrier. Choose **Receiving A** to place it in storage or **Receiving B** to feed it to production. The rack, vehicle, pusher and free case each have a measured pose. These station studies start at the recorded arrival location with the vehicle level and at rest. Each station receipt identifies the originating route, run and terminal command. [Physical results and refusals](../endurance-v2/shelf/README.md) · [Native QNX interlock audit](../endurance-v2/shelf/native-audit.json)

| Replay | What to inspect |
|---|---|
| [Raised shelf at A](handoff-shelf/handoff.mp4) · [Photograph](handoff-shelf/handoff.jpg) · [Optical receipt](handoff-shelf/media.json) | Watch the pusher extend, the case cross the 680 mm deck edge and the receiving shelf take its weight. The receiving surface is 679 mm high. At 6.52 s QNX reports completion. The pusher retracts and the empty vehicle backs away. |
| [Production outfeed at B](handoff-conveyor/handoff.mp4) · [Photograph](handoff-conveyor/handoff.jpg) · [Optical receipt](handoff-conveyor/media.json) | On the low deck the pusher hands the case over to the receiving bed. With contact established and the pusher clear, QNX enables propulsion. The case moves another 0.418 m under finite tangential traction. Completion occurs at 12.28 s. |

Gazebo/DART measures the cargo body and contact response independently of the station controller. Each photograph or video frame uses the actual 12 world poses at one simulation timestamp. QNX owns the synchronous station permit. On the host the physics adapter applies a force-limited pusher and, in B, equivalent contact traction. The brushed rollers and telescoping drive sleeves are optical skins. The image of the rollers carries no independent measurement of roller angular velocity. [Contact criteria and operating conditions](../endurance-v2/shelf/plan.json) · [Fixture geometry](../../isaac_bridge/handoff_fixture.py)

Isaac Sim 6.2.0 on the Windows RTX 5080 rendered the scene at native 1920 × 1080. Each path-traced still uses a 128-sample setting. The movies sample every second 50 Hz observation at 25 fps and end after the measured carrier retreat. The fixed camera fits the original vehicle, receiver, cargo, pusher and stationary drive over every selected physical sample. A teammate can check the movies and contact/permit joins with Python 3.11 or newer. The optional FFmpeg path adds a full decode. [Playback checker](../../isaac_bridge/check_station_handoff.py)

The camera at A looks inward from the north aisle. The camera for B looks across the opposite aisle because an overhead rack beam blocked the first lens there. Each final view allows a minimum 7% image margin for the moving body bounds. The shelf film contains 255 frames over 10.20 s and the conveyor film contains 396 frames over 15.84 s. The checked-in [earlier framing source](handoff-shelf/recipe/handoff_camera.py) preserves the exact recipe behind the approved A recording. The current script selects that same angle at A and the clear aisle at B.

```powershell
python isaac_bridge/check_station_handoff.py
python isaac_bridge/check_station_handoff.py --ffmpeg "$env:FFMPEG"
```

From the repository root, use new output directories for a recapture on the licensed workstation.

```powershell
& "$env:ISAAC_SIM_ROOT/python.bat" isaac_bridge/capture_station_handoff.py --source results/endurance-v2/shelf/raised --output build/station-review/shelf --ffmpeg "$env:FFMPEG"
& "$env:ISAAC_SIM_ROOT/python.bat" isaac_bridge/capture_station_handoff.py --source results/endurance-v2/shelf/conveyor --output build/station-review/conveyor --ffmpeg "$env:FFMPEG"
```
