# A trolley crosses the scout's return-to-base mission

After leaving a 320 mm machine passage, the two-wheel scout must visit a station at x = 2.50 m and reverse beneath its carrier. A 0.6 kg trolley moves across its approach. Both policies drive the trolley with the same finite-force guide. Their measured trolley positions agree at every recorded time before first impact, at each timestep. Each rover generates its observations from its own Gazebo / DART trajectory.

| Host policy and step | First solver contact | Min. indicated cart clearance at 100 Hz | Max. station error | Final docking error | Required maneuver |
| --- | --- | ---: | ---: | ---: | --- |
| Measured bypass, 2 ms | None | +20.06 mm | 17.23 mm | 0.23 mm | Pass |
| Measured bypass, 1 ms | None | +19.99 mm | 17.18 mm | 0.23 mm | Pass |
| Straight, 2 ms | 8.382 s | −14.21 mm | 0.90 mm | 0.23 mm | Fail |
| Straight, 1 ms | 8.381 s | −14.03 mm | 0.92 mm | 0.23 mm | Fail |

The 100 Hz host controller estimates overlap from observed scout and trolley positions and velocities. The first video-rate observation of the conflict occurs at 6.32 s. The scout builds differential wheel torque to follow a lateral offset. Once its axle is past the trolley's x-coordinate and the measured lateral separation reaches 160 mm, it steers back toward the station while moving forward. The 2 ms run reached a measured peak yaw rate of 199.97°/s. The 25 Hz change in the actual shell's orientation independently gives 198.11°/s.

The original 2 ms bypass stayed clear but missed the station window by reaching a maximum radial error of 170.60 mm against a 60 mm tolerance. Its first controller, recorded poses and contact packets are preserved in [original](original/). A single spatial return-path revision reduced that error to 17.23 mm with the same gate. The straight control still docked after impact. The 1,134 and 2,262 contact records in its two runs describe repeated solver readings of the encounter. Each bypass also has thousands of positive tire/floor readings throughout the physical run. The numerical clearance uses conservative bounding boxes. The contact outcome comes from independent named solver packets.

[Frozen criteria](../crossing-plan.json) · [Revision recorded before evaluation](revision.json) · [Full six-run audit](audit.json)

### Replay or inspect

The interactive factory floor and its offline review use the archived 25 Hz world poses. Each case directory contains lossless `frames.ndjson.gz`, original compressed Gazebo contact messages, the worker receipt and a contact summary. The revised receipts record canonical source and plan hashes. The earlier prototype worker did not capture the crossing-controller hash during its run. The matching original source was preserved when the revision began.

The portable command below independently decodes all six contact journals, checks sample times and source hashes, calculates docking and station errors from observed wheels, and checks rotation using actual shell orientation.

```sh
python gazebo_bridge/check_scout_crossing.py
```

For fresh physical runs on the configured Windows host, use an unused output folder. Change `--case` to `straight` for the same crossing with the bypass disabled, or the timestep to `.001` for the smaller-step repeat. A terminal return to the dock is reported even when an earlier collision makes the overall run fail.

```powershell
$px = "$env:LOCALAPPDATA/pixi/bin/pixi.exe"
$mf = "$env:LOCALAPPDATA/LoadWise/gazebo-harmonic/pixi.toml"
& $px run --locked --manifest-path $mf python gazebo_bridge/scout_cross_live.py --case crossing --step .002 --out build/new-factory-crossing
```
