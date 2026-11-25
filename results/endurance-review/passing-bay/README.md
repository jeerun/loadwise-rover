# Passing-bay replay

Two loaded carriers approach from opposite ends of one industrial aisle. The guest's traffic arbiter grants carrier A the main lane and carrier B the passing bay. The measured encounter and both vehicles' wheel orientations are visible in the [3.04-second film](passing-bay.mp4).

At simulation time **5.44 s**, native QNX reply **273** selected `ROLLING_PASS`. Carrier A travelled at **1.050 m/s** and carrier B at **1.033 m/s**. The nearest distance between their conservative planar envelopes was **0.452 m**. Each carries a centred 30 kg case. Orange and teal identify the vehicles in the [encounter photograph](passing-bay.jpg).

Gazebo advanced the two vehicles using 1 ms physics steps. The physical host waited for a QNX traffic decision every 20 ms, then applied steering and wheel effort locally. Isaac Sim 6.2 replayed 18 recorded world transforms per frame with its physics timeline paused. The optical safety rails occupy the six boundary volumes authored in the recorded SDF. The film uses one stationary camera and every second observation from 3.96 through 6.96 s. The photograph uses 128-sample path tracing. The 1920×1080 H.264 movie uses native DLAA at 25 fps.

Run from the repository root with an installed Isaac Python launcher and local FFmpeg/ffprobe pair.

```powershell
& "$env:ISAAC_SIM_ROOT/python.bat" isaac_bridge/capture_factory_pass.py --source results/endurance-v2/traffic/rolling-pass --output build/passing-bay-recapture --ffmpeg "$env:FFMPEG"
python isaac_bridge/check_factory_pass.py --folder build/passing-bay-recapture --ffmpeg "$env:FFMPEG"
```

The portable checker joins all 76 movie frames and the photograph to native decision packets, each vehicle's observed position and the recorded clearance. Its optional FFmpeg check decodes the full movie. [Optical receipt](media.json) · [Physical trial](../../endurance-v2/traffic/rolling-pass/trial.json) · [Guest receipt](../../endurance-v2/traffic/rolling-pass/receipt.json).
