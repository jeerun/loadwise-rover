# Packing doorway at a 0.5 ms physics step

The [registered plan](plan.json) changes one value from the [1 ms trial](../portal-fleet/plan.json). Four independent bodies carry identical 30 kg cases. One drives through the doorway. Three remain parked. The route, wheel limits, DART world geometry, 20 ms control period, QNX governor binary and 100 ms host-monotonic command lease remain identical. The [comparison tolerances](criteria.json) were fixed before acquiring the first half-step record. They cover final position, duration, horizontal separation, deck height, wheel gap, cable crown rise and ramp pitch.

## First acquisition

The half-step run `portal-5bf6dabdef87162f` **failed the mission**. The first 103 sampled native commands reached the actuator, following two startup samples. At 2.08 s the last sampled lease had 19.9981 ms remaining. The next control sample arrived 61.086 ms later on the host clock. By 2.10 s the host had latched its stop and the carrier was still moving at 0.823 m/s. A further 996 fresh, positive QNX targets arrived in the same generation. The host continued its finite braking law. The nose reached the portal at 2.14 s and the rear stayed in the production hall. At the 22.00 s timeout the base was at x = 12.184 m against the 17.25 m goal.

That interval lasted 31.545 host seconds from first to last sampled application. The plant continued stepping throughout. The root cause of the host timing excursion was not instrumented. The cable and ramp remained ahead of the vehicle, so this acquisition supplies no comparative terrain measurements. The run includes all 1,101 original samples and the final native process exit. [Physical and fallback audit](attempt-01/report.json) · [Applied forces and timing](attempt-01/trace.csv) · [Original guest wire](attempt-01/wire.json.gz)

One identical retry was authorized after the first timeout, using a separate native session and a workstation window reserved for this trial. Both attempts count. No lease, control law, goal or tolerance changes are permitted between attempts.

## Second acquisition

Run `portal-efb6104efd1b4bc8` passed the route and every registered comparison against the 1 ms observation. The host applied 437 native decisions across 439 sampled states, with 426 distinct native command IDs. The 8.76 simulated seconds spanned 12.9565 host seconds between the first and last sampled applications. The rear cleared the doorway at 3.42 s. The carrier stopped with all four wheels on the raised section. All three standby carriers received zero drive torque. [Raw trial](trial.json) · [Independent route audit](report.json) · [All comparison values and limits](comparison.json)

| Measurement | 1 ms | 0.5 ms, second acquisition | Absolute difference |
|---|---:|---:|---:|
| Travel time | 8.74 s | 8.76 s | 0.02 s |
| Final x | 17.09476 m | 17.08963 m | 5.13 mm |
| Closest moving-to-parked footprint clearance | 1.419391 m | 1.419391 m | <0.001 mm |
| Minimum jamb clearance | 0.629696 m | 0.629696 m | <0.001 mm |
| Deck height gain | 60.000 mm | 60.000 mm | <0.001 mm |
| Highest geometric tire gap | 2.840 mm | 2.839 mm | <0.001 mm |
| Largest absolute chassis pitch on rising ramp | 2.8644° | 2.8624° | 0.0020° |

These two traversals compare the full asynchronous systems at two solver steps. Native reply scheduling also varied between acquisitions. The first acquisition demonstrates why this prototype's timing limits matter even with an unchanged physical plan.

## Reproduce

Use the existing authenticated QNX target and Gazebo Harmonic environment. Choose an unused output directory.

```powershell
pixi run --locked --manifest-path $env:LW_PIXI_MANIFEST python -m gazebo_bridge.packing_passage --plan results/endurance-v2/portal-fleet-fine/plan.json --out build/packing-half-step-new --owner-config $env:LW_OWNER_CONFIG --deployment results/endurance-v2/native-build.json
```

Inspect the retained timeout and the archived 1 ms run with ordinary Python. The timeout checker reconstructs the host brake and the guest targets it masked. Its result distinguishes a verified observation from a failed delivery.

```console
python -m gazebo_bridge.check_packing_passage --dir results/endurance-v2/portal-fleet-fine/attempt-01 --expect-host-stop --check --negative
python -m gazebo_bridge.check_packing_passage --check --negative
python -m gazebo_bridge.check_packing_passage --dir results/endurance-v2/portal-fleet-fine --compare-step --check --negative
```
