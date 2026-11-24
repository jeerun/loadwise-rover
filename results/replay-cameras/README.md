# Four-wheel recorded cameras

The raised-offset nominal and adaptive runs carry the same 30 kg box. These USD stages replay the world transforms captured by Gazebo when the native QNX governor issued commands. The camera export disables body dynamics and joints. It adds a visual loading bay to the recorded scene. Its rendered motion comes exclusively from those earlier trials.

| Run | Reconstructed poses | Terminal observation | Evidence |
| --- | --- | --- | --- |
| Adaptive | 329 samples × 9 links | Docked at 6.56 simulated seconds | [Reconstruction](dock.json) · [Native run](../robot_motion/raised_offset_adaptive/native.json) |
| Nominal | 133 samples × 9 links | Rolled at 2.64 simulated seconds | [Reconstruction](roll.json) · [Native run](../robot_motion/raised_offset_nominal/native.json) |

The generator verifies the receipt and recorded world/mission/pose digests, checks link inertias and collisions against the current canonical SDF, then reopens the USD and checks every exported world transform. The highest translation error was zero at these samples. The highest angular error was below 0.000001 radians. Sampling retains every tenth 2 ms physics frame plus the terminal observation. Intermediate display frames interpolate. Overview, Turn and Stop use the same fixed cameras across both policies. Follow and Inspection use the same world-axis offset from the observed rover position.

From the repository root, create the OpenUSD authoring environment and raised-offset stage using the [Isaac setup](../../docs/ISAAC.md). The following commands ran on Windows. Use a new output path for a repeat.

```powershell
.\build\isaac-usd\Scripts\python.exe -m isaac_bridge.replay_stage --run results/robot_motion/raised_offset_adaptive --stage build/isaac-scenes/raised_offset.usda --out build/isaac-scenes/dock-film.usdc --report build/dock-camera.json
.\build\isaac-usd\Scripts\python.exe -m isaac_bridge.replay_stage --run results/robot_motion/raised_offset_nominal --stage build/isaac-scenes/raised_offset.usda --out build/isaac-scenes/roll-film.usdc --report build/roll-camera.json
```
