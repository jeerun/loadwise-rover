# Court freight rail, north bend

A QNX 8.0.0 guest governed a loaded car through a 90° bend between the west and north berths. On the outbound trip, QNX began braking at 17.14 s. The leading bogie reached the arc at 18.46 s. Both directions stayed at or below 0.593 m/s whenever either bogie was on the curve. [Native audit](audit.json) · [Watch the recorded turn](../../endurance-review/factory-square/rail-film/freight.mp4)

| Trial | Outcome |
| --- | --- |
| West to north | The guest permitted berth release at 40.96 s. |
| North to west | The guest permitted release at 40.98 s. |
| Occupied curve | The car stopped, resumed after the occupied input cleared, and earned release at 43.74 s. |
| Stale observation | The car stayed at rest throughout the trial. |
| Excessive entry speed | The guest latched its overspeed response and the host model applied finite emergency braking. |

The 4.40 m radius and 0.080 m/s² design lateral acceleration set a 0.593 m/s velocity limit after rounding down to the nearest millimetre per second. The guard begins before the first bogie enters and remains active until the last bogie leaves. The host integrates distance and speed at 50 Hz. Rigid-deck poses come from two bogie pivots 3.00 m apart. The deck centre lies up to 0.264 m inside the track centreline. The three captive pallet positions total 360 kg of design load. This is a kinematic commissioning study. [Engineering register](site.json) · [Measured inputs and replies](wire.jsonl.gz) · [Native identity and probes](native.json)

Run the portable audit from the repository root to independently re-integrate all five trajectories and recheck 6,551 guest decisions, including the finite stops, bogie swivels and both terminal releases.

```sh
python -m runtime.check_rail_curve --check --negative
python -m sim.square_rail_curve --check
node operator_ui/check_square_rail_curve.mjs --check
node operator_ui/capture_court_rail.mjs --check
```

The owner can acquire another recording in a fresh output directory with the installed QNX SDP and a local guest configuration.

```sh
python -m runtime.rail_curve --build --qnx
python -m runtime.rail_curve --out build/rail-curve-repeat --owner-config PRIVATE_PATH
```
