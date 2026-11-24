# Four-wheel onboard elevating deck

The same 52 kg rover carried the same secured 30 kg case through a warehouse turn. The case center sat 130 mm right of the rover centerline in both trials. At the higher setting QNX approved 1.004 m/s at turn entry, compared with 1.371 m/s at the lower setting. Both docked and finished with the deck lowered. [Declared experiment](plan.json) · [Independent audit](audit.json) · [Recorded lift films](../lift-height-review/README.md)

| Measurement | Low deck | High deck |
| --- | ---: | ---: |
| Onboard carriage stroke at departure | 0 mm | 500 mm |
| Deck top above the floor | 0.380 m | 0.880 m |
| Case center above the floor | 0.460 m | 0.960 m |
| Combined COM height in the rover frame | 0.356 m | 0.663 m |
| Drive release, simulation clock | 6.00 s | 6.00 s |
| QNX-approved speed at entry | 1.371 m/s | 1.004 m/s |
| Measured rover speed at entry | 1.402 m/s | 1.011 m/s |
| Dock arrival | 11.26 s | 12.04 s |
| End of recording, including settling at the bottom | 12.76 s | 17.72 s |

The table uses the 2 ms releases. Each turn sample is the first recorded position at or beyond 4.5 m along that vehicle's own route. Dock arrival and completion of the lowering cycle are different events. The measured speed includes the 80 ms drive-command delay and finite forces. Repeat trials at 1 ms reproduced the native turn approvals to the displayed precision and the dock times to the 20 ms sampling interval. These trials compare the same adaptive policy at two load heights. [Low drive](qnx-low/mission.json) · [High drive](qnx-high/mission.json) · [1 ms low](qnx-low-1ms/mission.json) · [1 ms high](qnx-high-1ms/mission.json)

## Physics, QNX and replay

Gazebo advances the chassis and the force-driven deck. A fixed guide, a prismatic joint and a rigid tray-to-case retainer represent the lifting assembly. Both trials have the same lateral COM and total mass. The host changes the vertical carriage reference at up to 120 mm/s, applies a bounded force and uses the observed joint coordinate in the combined COM. The renderer places the scissor arms and pins from the observed stroke. Individual pin forces, hydraulic pressure and structural capacity are outside this model. [Physical source](../../sim/platform_lift.py) · [Experiment source](../../gazebo_bridge/platform_trial.py)

At 50 Hz the host sends the observed state and a requested speed to the QNX 8.0.0 x86-64 governor using `LWROUTE1`. Each tick includes a second `LWSTEER1` exchange. The host applies the speed target four samples later. The finite wheel effort and steering request depend on that target. These four lockstep runs contain 3,048 physical frames and 6,096 matched native request/reply pairs. The portable audit recomputes the COM from the SDF link inertials, checks every observed deck and case pose, joins both exchanges to the physical tick, and verifies the delayed speed application and the dock/lower conditions. Recorded replay carries the native run ID. [Native build and execution proof](../qnx_native/trial04/proof.json) · [High-drive wire journal](qnx-high/native-session/interactions.jsonl.gz) · [Portable verifier](../../gazebo_bridge/check_platform_lift.py)

## Observed wheel-spin transient

The raised 1 ms repeat recorded a contact-point speed proxy of 7.41, 19.19 and 0.31 m/s at 8.38, 8.40 and 8.42 s, during braking before turn entry. The rover traveled at 1.178 m/s at the peak. In the other three runs the proxy stayed below 0.005 m/s throughout loaded travel. The rear-left wheel's measured orientation also changed abruptly. Across the 20 ms interval ending at the peak, a separate calculation from wheel positions and principal quaternion rotation gives 13.13 m/s for that wheel and below 0.002 m/s for the other three. This interval estimate and the instantaneous proxy have different sampling windows. High spin can alias between pose samples.

The declared height, turn and docking repeat criteria passed. The transient limits conclusions about traction and timestep convergence. The recorded data alone cannot distinguish a represented tire event from a contact-solver artifact. A focused follow-up should log per-wheel normal contact forces and angular velocities every 1 ms around 8.3–8.5 s. [1 ms physical trace](qnx-high-1ms/trace.csv) · [Per-wheel observation and independent estimate](audit.json)

## Verify or repeat

From the repository root, the following check runs with standard Python. Its negative cases freeze the moving deck at an incorrect height and apply a native speed target before its 80 ms delay.

```powershell
python -m gazebo_bridge.check_platform_lift --check --negative
```

The four recorded trials ran with the Windows Pixi Gazebo environment and the configured QNX deployment. An authorized target owner can repeat them with the following commands and new output directories. Copy the preregistered plan alongside the new journals for offline verification.

```powershell
$pixi = Join-Path $env:LOCALAPPDATA 'pixi/bin/pixi.exe'
$manifest = Join-Path $env:LOCALAPPDATA 'LoadWise/gazebo-harmonic/pixi.toml'
$owner = Join-Path $env:LOCALAPPDATA 'LoadWise/qnx-vm/rover-8.0.6-v1/operator-local.json'
$study = 'build/platform-lift-repeat'
New-Item -ItemType Directory -Path $study -ErrorAction Stop
Copy-Item results/platform-lift/plan.json $study
foreach ($height in 'low','high') {
    & $pixi run --locked --manifest-path $manifest python gazebo_bridge/platform_trial.py --owner-config $owner --height $height --step 0.002 --out "$study/qnx-$height"
    if ($LASTEXITCODE -ne 0) { throw "2 ms $height drive ended with a failure" }
    & $pixi run --locked --manifest-path $manifest python gazebo_bridge/platform_trial.py --owner-config $owner --height $height --step 0.001 --out "$study/qnx-$height-1ms"
    if ($LASTEXITCODE -ne 0) { throw "1 ms $height drive ended with a failure" }
}
python -m gazebo_bridge.check_platform_lift --root $study --write --negative
```

Each native producer invocation above uses the recorded per-height arguments. The loop is a convenience wrapper. Keep licensed target binaries and the local operator configuration outside Git. The independent fork-pickup and setdown recordings use a separate 89 kg forklift and a freely supported pallet. [Forklift cycle](../lift-cycle/README.md)
