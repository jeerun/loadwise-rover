# What changed when a cart crossed the aisle?

A counterbalanced rover collected a 30 kg box on a 3 kg free pallet, raised the carriage to 450 mm, then approached a guided cart on the straight before a 90° turn. Three independent runs used the same QNX 8.0.0 x86-64 speed and steering executable. The fork lift, cart, obstacle observation, wheel torques and free-pallet motion run on the Gazebo host. The obstacle observation uses known geometry, a visibility range and the cart's measured lateral position. A real optical sensor would need its own validation.

| Native experiment | First occupied observation | Measured stop | Earliest contact reported by Gazebo | Mission outcome |
|---|---:|---:|---:|---|
| [Clear aisle](qnx-clear/mission.json) | No report | No crossing stop | No cart/rover contact reported | Docked at 19.52 s |
| [Cart visible earlier](qnx-yield/mission.json) | 8.88 s at 1.492 m ahead | 10.94 s | No cart/rover contact reported | Resumed and docked at 23.46 s |
| [Restricted visibility](qnx-late/mission.json) | 10.46 s at 0.150 m ahead | 10.68 s | 10.646 s, right tine against cart body | Crossed the protected boundary and contacted the cart. Trial ended at 11.00 s. |

All times are simulation seconds since release, including pickup. The clear case leaves the cart parked outside the aisle. For the two moving-cart cases the rail trajectory and the loaded rover geometry match. The visibility range is the experimental change.

**What did QNX do?** On the earlier-visible run the host first supplied a shorter stopping distance at 8.88 s. The two runs' QNX decisions first differed above comparison tolerance at 9.70 s. The corresponding speed cap reached the wheel controller at 9.78 s. The first differing measured physical frame occurred at 9.80 s. The first 489 recorded frames agreed for all eight body poses within absolute tolerance 1e-8 and relative tolerance 1e-11. Small floating-point differences exist in the raw request strings. The driver checks each individual run against its own guest replies byte for byte. It verified 5,398 replies across all three native experiments. [Chronology, source matching and evidence checks](audit.json)

The earlier-visible rover stayed below the 0.03 m/s stop threshold for 2.98 s before the fifth fresh clear observation at 13.92 s. It resumed above 0.05 m/s at 14.04 s. The minimum front gap during lateral footprint overlap was 217.4 mm, above the 120 mm reserve. Total mission time increased by 3.94 s. During the late run the first reserve infringement occurred at 10.50 s, before the delayed brake command took effect at 10.54 s. The cart contact came before the measured stop. Both retained the pallet. Its lowest runner stayed at least 428.0 mm above the floor in the earlier-visible run and 426.2 mm in the late run. The cart receives positive solver contact reports on a dedicated Gazebo topic. The [contact acquisition witness](contact-witness) exercised this measurement channel independently.

## Visibility search and replay

The [predeclared grid](search-plan.json) specifies six settings, one failure predicate and two replays. We reduced the visibility restriction by increasing the reveal distance. The failure predicate was a front gap below 120 mm during the first straight-approach lateral overlap. We independently transformed the SDF box corners using the recorded world poses. Raw positive contact messages supply a separate measurement.

| Reveal range | Minimum measured front gap during overlap | Solver contact records | Outcome |
|---:|---:|---:|---|
| 0.15 m | −1.274 mm | 138 | Reserve infringement |
| 0.30 m | −0.989 mm | 194 | Reserve infringement |
| 0.45 m | +0.048 mm | 3 | Reserve infringement |
| 0.60 m | 146.754 mm | 0 | Docked |
| 0.90 m | 217.436 mm | 0 | Docked |
| 1.50 m | 217.436 mm | 0 | Docked |

The reduced failure at 0.45 m repeated after a fresh reset and at a 1 ms physics step. At that setting the 50 Hz recorded poses showed a small positive minimum gap. The solver reported actual contact between the samples. Contact record counts measure the number of reported body-pair events and depend on the simulation step and transport. The grid brackets the outcomes for this box, route, friction, speed and sensing model. These trials do not establish a universal minimum detection range. [Every attempted reduction and both replays](search/search.json)

## Reproduction

Run both checks from the checkout with Python 3. They use the standard library. The first re-derives clearance from SDF corners, checks speed and steering replies against separate QNX SSH journals, tests the 80 ms speed queue, checks hold/release timing and verifies raw solver messages. Two corruption probes change the reported reason and a measured cart pose. Each mutation must be detected. The second reconstructs every tested grid result and the retained case.

```sh
python gazebo_bridge/check_crossing.py --check
python gazebo_bridge/crossing_visibility.py --check
```

The crossing producer evolved from the cart through mapped and timed departures to the warehouse shuttle. To check the source of the retained experiments, run `python -m scripts.check_crossing_sources` from the checkout or extracted source ZIP. It checks the original missions, each recorded source path and its LF-normalized SHA-256, including downstream chicane, terrain and Scout studies. When a recorded producer has changed, the verifier checks the retained file bytes. The index records the Git commit and blob identifier for each compressed source. The historical QNX launch wrappers appear as revision references; the missions recorded per-file digests for the trial and world sources. Native execution evidence remains in the respective target sessions. [Source archive index](sources/index.json)

To execute a new grid, first reproduce the two host endpoint trials with the [crossing experiment](EXPERIMENT.md). Use a fresh directory for intermediate cases and replays. The following Windows invocation was exercised with the team's locked Gazebo environment. The default output directory `results/crossing/search` preserves the archival runs. Set `--out build/new-crossing-grid` to run the four intermediate cases and both replays again with unchanged endpoints.

```powershell
$pixi = Join-Path $env:LOCALAPPDATA 'pixi/bin/pixi.exe'
$manifest = Join-Path $env:LOCALAPPDATA 'LoadWise/gazebo-harmonic/pixi.toml'
& $pixi run --locked --manifest-path $manifest python gazebo_bridge/crossing_visibility.py --run
```
