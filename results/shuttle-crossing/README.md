# A loaded rover meets a transfer shuttle

Open the [offline replay](../../submission/Shuttle-Crossing.html) to compare the two approaches or select **Physical contact** in the late trial. The replay reads observed Gazebo link poses, QNX commands and independent contact messages from each trial. Its three camera presets, seek controls and JSON export work offline. [Browser check and event timestamps](browser.json) · [Frame captured at the early stop](preview.png)

**Warehouse 3D** uses the studio's original meshes and materials, with all eight observed links updated from the selected 50 Hz physics sample. Drag to orbit or scroll to zoom. **Diagram** uses the same sample for a simpler geometry view. The warehouse geometry and cosmetic details are a recorded visualization.

[Stop in the engineering diagram](diagram.jpg) · [First 50 Hz visual sample after late contact](late-contact.jpg)

The new crossing machine is a 48 kg rail-guided pallet-transfer shuttle with two fixed belt-deck visuals. The rail rather than wheel friction supports and guides the rigid body. Its original SDF has 54 visual parts inside a single 580 × 820 × 500 mm collision box. The box represents a conservative equipment envelope. A crossing event indicates contact with that envelope. The fork vehicle carries a 30 kg rigid load on a free 3 kg pallet. Each trial starts with physical insertion and lift.

| Native QNX + Gazebo run, 2 ms physics | Visible at | Detection | First reduced speed reply | Brake applied | First solver contact | Minimum projected gap | Dock |
|---|---:|---:|---:|---:|---:|---:|---:|
| [Yield](qnx-yield-2ms/mission.json) | 1.50 m | 8.94 s | 9.66 s | 9.74 s | No report | 217.35 mm | 23.52 s |
| [Late](qnx-late-2ms/mission.json) | 0.15 m | 10.42 s | 10.42 s | 10.50 s | 10.598 s | 0 mm | Incomplete |

At 1.50 m the rover stopped at 10.88 s and resumed at 14.04 s. At 0.15 m the fork crossed the 120 mm reserve at 10.46 s. Gazebo reported the right tine against the shuttle before measured speed reached the stop criterion at 10.64 s. The monitor received 202 packets in that trial. Both runs retained the load. The host supplies ideal range-limited pose observations. The verified guest ELF computes speed and steering in synchronous lockstep. The 2,352 and 1,096 native replies are correlated to 1,176 and 548 control ticks, respectively. These trials use simulated time. The lockstep configuration does not exercise guest-loss expiry. [Early native receipt](qnx-yield-2ms/native-session/native.json) · [Late native receipt](qnx-late-2ms/native-session/native.json)

The 1 ms host repeat kept both pass/fail classifications. The early minimum gap changed by 0.152 mm. The late solver contact moved from 10.598 s to 10.596 s. A four-trial host command returned nonzero after it wrote the final late 1 ms artifacts. The exact exit cause was not established. A separate repeat exited 0 and returned the same contact time, 105 messages and terminal classification. Both sets are retained. Gazebo also emitted its pre-existing protobuf descriptor warning. The underlying reported contact messages decoded successfully. [Frozen plan and tolerance](plan.json) · [Seven-trial audit](audit.json) · [Independent rerun](host-late-1ms-repeat/mission.json)

## Reproduction

From the repository root, these portable commands verify the records and the shipped offline file.

```shell
python -m gazebo_bridge.check_shuttle --check
python operator_ui/export_shuttle.py --check
```

These Windows commands use the documented Gazebo Harmonic Pixi environment. Choose a new output directory for every execution. The example uses the existing host controller and the privately configured target owner file. The relay verifies the guest identity and the deployed executable against the retained proof before starting its process. Replace `yield` with `late` and supply a different output path for the late approach. The live runs used these arguments with output under this results directory. [Simulation setup](../../docs/SETUP.md)

```powershell
$manifest = Join-Path $env:LOCALAPPDATA 'LoadWise/gazebo-harmonic/pixi.toml'
$targetConfig = Join-Path $env:LOCALAPPDATA 'LoadWise/qnx-vm/rover-8.0.6-v1/operator-local.json'
pixi run --locked --manifest-path $manifest python gazebo_bridge/crossing_trial.py --actor shuttle --scenario yield --step 0.002 --binary build/route_governor.exe --out build/shuttle-host-review
pixi run --locked --manifest-path $manifest python runtime/crossing_qnx.py --owner-config $targetConfig --actor shuttle --scenario yield --step 0.002 --out build/shuttle-native-review
```

Each primary record includes dirty-checkout status, recorded source digests, generated world, native or host binary digest, 50 Hz poses and trace, compressed command journal and original contact packets. The original 22 kg cart world and historical Aisle Crossing replay both matched their existing bytes in this session.
