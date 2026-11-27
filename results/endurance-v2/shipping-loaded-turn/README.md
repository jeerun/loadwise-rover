# Shipping F loaded turn

Can the reach truck carry the same carton around a left turn at travel height and shelf height? Does a native QNX turn request allow the loaded vehicle to lower its forks before entering the corner?

The [registered experiment](plan.json) starts the truck on a level, open pad with the load already on its forks. The 84 kg truck, 4 kg pallet and 12 kg carton come from the [Shipping F shelf installation](../shipping-pallet-matrix/README.md). The initial fork-relative placement comes from sample 1743 of [the top-tier pickup](../shipping-pallet-matrix/F-N2-L3-B5/trial.json). The chassis, pallet and carton interact through the physics solver. The earlier run remains the evidence for retrieving stock from the rack.

Two host comparison runs retain their starting fork heights during the same turn request. A second pair sends observations to the native QNX controller. All four cases request 0.65 m/s and a left turn with a 1.5 m radius from rest after settling. These are experimental open-aisle setpoints. The original shelf-retrieval controller limits straight travel to 0.22 m/s.

Inside means the left front and left rear tires. The static calibration compares the sum of all four vertical tire reactions with the loaded weight. The matched comparison uses the measured 15°–60° heading interval, so time spent lowering the mast cannot dilute the cornering measurement. Wheel contact, individual wheel reaction, body tilt and motion of the free load describe different aspects of stability.

## Same corner with two fork heights

| Independent host run | Fork starting stroke | Measured speed through 15°–60° | Inside tire pair, mean | Outside tire pair, mean | Final heading change |
| --- | ---: | ---: | ---: | ---: | ---: |
| Low | 0.455 m | 0.644 m/s | 455.13 N | 525.54 N | 91.20° |
| High | 2.8317 m | 0.644 m/s | 421.02 N | 559.65 N | 87.67° |

The inside pair carried 34.11 N less with the raised forks. Both loads completed the turn upright and both trucks stopped. A separate 0.5 ms physics repeat at each height reproduced the pair means within 0.002 N of the 1 ms cases.

After the stop request at 5.50 s in the raised 1 ms run, the rear-left tire's geometric floor gap exceeded 2 mm at 5.78 and 5.80 s. The peak was 2.31 mm. The raised 0.5 ms repeat peaked at 2.10 mm and again produced two such observations. Both intervals fell below the registered 100 ms sustained-lift criterion. The largest measured body roll across the two raised runs was 0.22°. The tighter turn, sloping floor and offset-load cases require their own measurements.

## When QNX granted the turn

Both native runs received the same request at 1.50 s. The low-start truck received a turn grant immediately. The high-start truck first received a command to lower the mast while holding zero speed and curvature. Its first grant came at 13.72 s, with a measured fork stroke of 0.454897 m. The maximum measured horizontal speed during the hold was below 0.000008 m/s. After admission, the inside tires carried a mean of 455.13 N through the matched corner. Both native runs stopped upright.

QNX 8.0.0 on an x86-64 guest issued the setpoints. The host applied finite wheel torque, steering torque and mast force. Gazebo Sim 8 with DART measured the resulting motion and contact forces. The registered experiment covers this one centered load, left turn and floor surface. Times are simulation times. The 12.22 s delay measures the physical wait for the lift on this model.

![Inside tire reactions during the two host turns, with fork travel and speed during the separate high-start QNX run](loaded-turn.png)

The [independent report](report.json) resolves six sets of commands and measurements. The [high-start guest identity](native-high/native.json) records the ELF digest, OS and compiler. The [high-start command journal](native-high/wire.json.gz) preserves the observations and guest replies. A separate [host replay](commissioning/native-replay.json) reproduced both journals, including all 3,300 native decisions.

## Fresh Gazebo repetitions on November 27

The V27 evidence desk pairs three fresh host-direct Gazebo/DART acquisitions with their archived counterparts. Each pair shares its SDF digest, physics timestep, plan, acquisition code, initial load placement and runtime mass readback. The six earlier runs, including both native QNX runs, are preserved at revision `5d44ceee79bd942653c076b90ec9577b3d5da3ed`. [Interactive wheel-load and QNX graphs](../../../submission/Shipping-Turn-Evidence.html) · [Repetition report](recheck-20261127/report.json)

| Independent host run | New acquisition | Archived acquisition | Inside pair, 15°–60° | Peak rear-left gap | Maximum body roll |
| --- | --- | --- | ---: | ---: | ---: |
| Travel height, 1 ms | [loaded-turn-e438edd2087a93de](recheck-20261127/direct-low/trial.json) | [loaded-turn-f6c610f51eb282d2](direct-low/trial.json) | 455.12629 N | 0.031217 mm | 0.01030° |
| Shelf height, 1 ms | [loaded-turn-51583a557cfc714c](recheck-20261127/direct-high/trial.json) | [loaded-turn-83de9dc5f08ab020](direct-high/trial.json) | 421.01788 N | 2.306002 mm | 0.21767° |
| Shelf height, 0.5 ms | [loaded-turn-5fb6f760c9eb11b3](recheck-20261127/direct-high-fine/trial.json) | [loaded-turn-4b0dee5d92a878bf](direct-high-fine/trial.json) | 421.01766 N | 2.102940 mm | 0.21910° |

All three trucks stopped upright. Each raised case exceeded the 2 mm rear-left gap at two pose observations spanning 20 ms, below the registered 100 ms threshold. The observer measures clearance from the centre of the spherical tire collision shape to the floor, less its radius. Both 1 ms repeats reproduced their archived inside-pair mean and peak rear-left gap exactly. For the 0.5 ms pair, fresh minus archived was −0.000084 N and +0.000007 mm respectively. These comparisons cover a centered 16 kg load on a level floor.

The physical observer reconstructs wheel wrenches, free-body poses and applied efforts from each trial's archived files. The chart keeps the raw solver timestamps and the separate 50 Hz controller timeline. A missing tire reaction stays empty. The first high-start QNX turn grant can be inspected at sequence 686, trace line 687, in the original native run `loaded-turn-a2db6f00b5d64ac9`. [Physical observer](../../../gazebo_bridge/check_shipping_loaded_turn.py) · [High-start trace](native-high/trace.csv)

## Commissioning

The first guest build refused the first motion request at sample 75. The exact wire spelling of the curvature limit was read just above the compiled bound. The [four input comparisons](commissioning/initial-native-refusal.json) preserve that refusal. A host rehearsal with the same first controller switched between granting the turn and braking while the lift was settling at 13.42–13.68 s. Its [original trace](commissioning/initial-host-control-trace.csv) matches the trace digest in the [original trial receipt](commissioning/initial-host-trial.json). The initial producer source is commit `bf94cbc`.

The final guest canonicalizes boundary requests within four representable double steps and caps output at the registered limit. It requires ten consecutive 50 Hz observations within the travel-height and mast-rate tolerances before it grants a turn. An observation outside either tolerance immediately withdraws the grant. Separate [native probes](commissioning/native-policy-checks.json) and [host probes](commissioning/host-policy-checks.json) exercise interrupted settling, stale or malformed input, world mismatch and loss of a previously granted condition. These probes inject observations into the controller; the physical runs evolve independently.

## Reproduce

From the repository root, use the project Python to audit the archived solver and command records. Building the host controller also requires a C++17 compiler. If the Windows shell uses a different local application data directory from the toolchain installation, supply the installed LLVM-MinGW `clang++.exe` with `--compiler`. The replay reads the observations actually sent to the guest.

```sh
python -m gazebo_bridge.check_shipping_loaded_turn --check
python -m runtime.shipping_loaded_turn
python -m runtime.check_shipping_loaded_turn
python -m runtime.check_shipping_loaded_turn --replay results/endurance-v2/shipping-loaded-turn/native-low results/endurance-v2/shipping-loaded-turn/native-high
```

For fresh physics, use the team's Gazebo Sim 8 Python environment. For a native run, also initialize the licensed QNX SDP, make the registered guest available, and point the runner at the owner's private target configuration. Use a new output directory for every run. Repeat with `--height low` for the travel-height condition and `--step 0.0005` for the finer direct study.

```sh
python -m gazebo_bridge.shipping_loaded_turn --height high --out build/turn-direct-high-new
python -m runtime.shipping_loaded_turn --qnx
python -m gazebo_bridge.shipping_loaded_turn --height high --owner-config <owner-file> --out build/turn-native-high-new
```

Regenerate the figure with the team's Matplotlib environment. The first two folders supply the retained-height comparisons. The third supplies the QNX lowering and turn-grant timeline.

```sh
python -m operator_ui.plot_shipping_loaded_turn results/endurance-v2/shipping-loaded-turn/direct-low results/endurance-v2/shipping-loaded-turn/direct-high results/endurance-v2/shipping-loaded-turn/native-high build/turn-comparison.png
```

To acquire a new version of the three host-direct repetitions on Windows, run the following in PowerShell from the repository root. The timestamp gives the new trials their own output directory. The observer runs with the project Python and compares its reconstruction to the newly written report.

```powershell
$manifest = Join-Path $env:USERPROFILE 'AppData/Local/LoadWise/gazebo-harmonic/pixi.toml'
$repeatDir = Join-Path 'build' ('shipping-turn-repeat-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
pixi run --manifest-path $manifest python -m gazebo_bridge.shipping_loaded_turn --height low --step 0.001 --out "$repeatDir/direct-low"
pixi run --manifest-path $manifest python -m gazebo_bridge.shipping_loaded_turn --height high --step 0.001 --out "$repeatDir/direct-high"
pixi run --manifest-path $manifest python -m gazebo_bridge.shipping_loaded_turn --height high --step 0.0005 --out "$repeatDir/direct-high-fine"
.venv/Scripts/python.exe -m gazebo_bridge.check_shipping_loaded_turn "$repeatDir/direct-low" "$repeatDir/direct-high" "$repeatDir/direct-high-fine" --report "$repeatDir/report.json"
.venv/Scripts/python.exe -m gazebo_bridge.check_shipping_loaded_turn "$repeatDir/direct-low" "$repeatDir/direct-high" "$repeatDir/direct-high-fine" --report "$repeatDir/report.json" --check
```

Rebuild the portable desk from the six archived runs and the three registered November 27 repeats. The interactive page embeds its chart data. The source drawer opens the individual trials, poses, contact recordings and command journals from the repository. Run the first browser command to capture new desktop and touch-emulated views, then the second to verify the captured interactions and screenshots.

```powershell
.venv/Scripts/python.exe -m operator_ui.shipping_turn_evidence --out build/shipping-turn-evidence.json
.venv/Scripts/python.exe -m operator_ui.shipping_turn_evidence --check --out build/shipping-turn-evidence.json
.venv/Scripts/python.exe -m unittest operator_ui.test_shipping_turn_evidence
.venv/Scripts/python.exe -m operator_ui.export_shipping_turn_evidence
.venv/Scripts/python.exe -m operator_ui.export_shipping_turn_evidence --check
node operator_ui/check_shipping_turn_evidence.mjs .venv/Scripts/python.exe 'C:/Program Files/Google/Chrome/Application/chrome.exe'
node operator_ui/check_shipping_turn_evidence.mjs --check
```
