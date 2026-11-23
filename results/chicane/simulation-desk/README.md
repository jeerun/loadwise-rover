# Simulation desk

Open [Simulation-Desk.html](../../../submission/Simulation-Desk.html) and press **Play**. The green rover steers early. The rust-colored rover waits. Both carry a rigid, centered 30 kg payload at the raised position and face the same two barriers. The trajectories come from separate Gazebo Sim 8 / DART runs using the native QNX x86-64 controller. The view starts paused where the steering requests first differ.

| Gazebo time | Observed event |
| --- | --- |
| 1.220 s | Both measured poses still match. The early run requests +0.580 m⁻¹ curvature. Its applied turn is approximately zero. |
| 1.300 s | The early run applies the previous +0.580 m⁻¹ controller reply after the 80 ms command delay. |
| 2.820 s | The late run releases its turn request. |
| 2.964 s | Gazebo reports contact between Barrier A and the late rover's front-right tire. The displayed pose comes from 2.960 s. |
| 4.840 s | The late run terminates stalled. The viewer holds this final observation as the early run continues. |
| 7.914 s | The early run crosses the second gate. |
| 12.760 s | The early run meets the stop-and-dwell criterion at the dock. |

The map projects the Gazebo poses of the base and four individual wheel links. Body and cargo outlines use the convex hull of each oriented box's eight projected corners. The four circles use the actual spherical tire collision geometry. A white mark follows each projected wheel-link axis. Circle appearance alone cannot establish wheel unloading. The 2 ms solver can report a collision between 20 ms pose samples. Use **Tire contact** to see the raw contact time and **Run evidence and export** for the corresponding recorded commands. [Native early run](../qnx-early-2ms/mission.json) · [Native late run](../qnx-late-2ms/mission.json) · [Experiment and execution commands](../README.md)

**Follow rovers** magnifies the course, and **Detail ±0.4 s** resolves the delay between the governor reply and actuator input. Both runs share one simulation clock. Each has its own vehicle state, command stream and terminal condition. The downloadable CSV contains 880 measured samples. This viewer also accepts separately audited host-generated recordings when launched from the local simulator service. The source label identifies which executable supplied the commands.

## Reproduce the offline review

The following commands ran on Windows x64 with Python 3.14.5, Node 24.22.3 and Chrome 157.0.8103.80. The exporter checks contact messages, world geometry, traces, delayed commands and native transaction records before packaging. The browser check runs with networking disabled, compares displayed poses and commands with the source archives, tests terminal playback and downloads the CSV.

```powershell
.venv/Scripts/python.exe operator_ui/export_sim_desk.py --check
node operator_ui/check_sim_desk.mjs .venv/Scripts/python.exe "C:/Program Files/Google/Chrome/Application/chrome.exe" submission/Simulation-Desk.html build/sim-desk-review
```

[Desktop](desktop.png) · [Phone](mobile.png) · [Browser receipt and checksums](browser.json)

## Generate a fresh comparison

Start the local operator console with the project route governor and the locked Gazebo runtime installed. Open **Compare factory routes** and run the local pair. Each turn timing starts in its own Gazebo world and calls the host C++ governor. The new replay and both raw traces can be downloaded together. Opening the HTML directly from disk enables recorded playback. [Verified loopback launch](local-launch.json) · [Host pair and commands](../../operator/20261123T155100Z_09af6570/operator.json)
