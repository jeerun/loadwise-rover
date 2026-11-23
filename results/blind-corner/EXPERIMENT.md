# Repairing a restricted-visibility crossing

A 0.45 m observation range had already produced a 120 mm stopping-reserve violation in the original search. The repair uses a mapped low-speed zone: it limits the planner's nominal request to 0.40 m/s on route stations from 0.95 m inclusive to 4.00 m exclusive during loaded travel. The normal request is 0.85 m/s along this segment. The map depends on current route station alone, with no advance warning from the cart. The occupancy observation, controller executable, high lift, free 33 kg pallet and cart movement schedule stay the same. The single candidate and acceptance rules were set before the eight new runs. [Experiment plan](plan.json) · [Prior search](../crossing/search/search.json)

## Native drives and independent simulator checks

| Environment, 0.45 m detection range | Moving cart, ordinary speed | Moving cart, mapped zone | Parked cart, ordinary speed | Parked cart, mapped zone |
|---|---|---|---:|---:|
| QNX 8.0.0 drive, Gazebo 2 ms | Reserve crossed at 10.58 s; solver contact at 11.036 s | Stopped at 11.36 s, resumed at 14.04 s, docked at 26.42 s | Docked at 19.52 s | Docked at 23.32 s |
| Host C++ drive, Gazebo 1 ms | Reserve crossed at 10.58 s; solver contact at 11.035 s | Stopped at 11.36 s, resumed at 14.04 s, docked at 26.42 s | Docked at 19.52 s | Docked at 23.32 s |

In the ordinary native trial, the cart was disclosed at **0.850 m/s**. The solver reported contact between the cart body and the right tine. Contact occurred between two 20 ms pose samples. Record the solver timestamp as the contact time. The run ended after the reserve violation and contributes no successful delivery time. [Ordinary mission](qnx-blind-ordinary/mission.json) · [Solver messages](qnx-blind-ordinary/contacts.json)

With the zone, the native speed request first changed at 9.44 s, **before** the cart became visible at 10.50 s. Measured speed at detection was 0.4004 m/s. The cart entered the approach band and physically overlapped the loaded aisle in Y. The rover stopped, held the box on its tines and remained separated. The minimum projected distance between cart and loaded assembly was **219.279 mm**; no positive solver contact was observed. The obstacle hold released on the fifth clear observation at 13.92 s. The nominal request returned to **0.85 m/s** at 19.78 s downstream. The movement schedule still produced a real stopped-yield encounter. [Zoned trace](qnx-blind-zoned/trace.csv) · [QNX session](qnx-blind-zoned/native-session/native.json)

On the parked aisle the zone cost **3.80 simulation seconds** per completed delivery. Both versions docked, and neither had a crossing-induced hold. The zone released at 16.68 s in the parked trial. Its physical clearance and stop line constraints are the same as on the moving aisle. [Ordinary reference](qnx-clear-ordinary/mission.json) · [Parked zone trial](qnx-clear-zoned/mission.json)

The four native trips contain 8,034 speed and steering replies, including replies from the ordinary failure. The QNX speed governor receives the capped nominal request and the observed stopping distance, and QNX also returns steering. The host owns the mapped nominal policy and occupancy/clear gate. The host applies finite wheel forces with the original 80 ms speed-command delay. This is a simulated single crossing with known map geometry, ideal sampled observation range, one cart schedule and controller-in-the-loop execution. The lower-step runs used freshly simulated host trajectories and the same C++ law. [Underlying sensor, cart mechanics and time domains](../crossing/EXPERIMENT.md)

## Repeat

Use unused output directories from a Windows source checkout with the team's [physics environment](../../docs/SETUP.md). These commands were exercised on the authorized target workstation. Other QNX users supply their own owner configuration.

```powershell
$pixi = Join-Path $env:LOCALAPPDATA 'pixi/bin/pixi.exe'
$manifest = Join-Path $env:LOCALAPPDATA 'LoadWise/gazebo-harmonic/pixi.toml'
$owner = Join-Path $env:LOCALAPPDATA 'LoadWise/qnx-vm/rover-8.0.6-v1/operator-local.json'
& $pixi run --locked --manifest-path $manifest python runtime/crossing_qnx.py --owner-config $owner --scenario late --blind-corner zoned --out build/qnx-blind-zone-repeat
& $pixi run --locked --manifest-path $manifest python gazebo_bridge/crossing_trial.py --scenario late --blind-corner ordinary --step .001 --out build/host-blind-ordinary-repeat
```

Use `--scenario clear` for the parked counterfactual and `--blind-corner ordinary` for the original planner. Both blind-corner strategies load the same fixed range from this experiment's plan. Omitting `--blind-corner` runs the earlier crossing protocol. Its original experiment source is retained in commit `e757fa9`.
