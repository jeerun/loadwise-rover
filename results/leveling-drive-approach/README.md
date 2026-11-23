# A slower terminal approach for the rolling descent

In the original rolling experiment both suspension policies overshot the dock. This follow-up changed one common speed request and repeated both mechanisms at both physics steps. Every run used the same byte-for-byte SDF as its original counterpart. Solver settings, 30 kg cargo, torque and strut limits, speed controller, grade and dock criteria were held fixed. [Frozen intervention](plan.json) · [Original misses](../leveling-drive/README.md) · [All follow-up measurements](audit.json)

| Policy and solver step | First lower-plateau speed reduction, distance to center | Dock time | Distance before center at acceptance | Measured speed at acceptance |
|---|---:|---:|---:|---:|
| Locked, 2 ms | 793.35 mm | 13.30 s | 21.25 mm | 22.51 mm/s |
| Active, 2 ms | 792.09 mm | 13.30 s | 21.18 mm | 22.44 mm/s |
| Locked, 1 ms | 793.80 mm | 13.30 s | 21.21 mm | 22.49 mm/s |
| Active, 1 ms | 791.97 mm | 13.30 s | 21.11 mm | 22.39 mm/s |

The first controller reduced its cruise request roughly 241–243 mm before the goal, and all four vehicles came to rest outside the ±65 mm band. The follow-up uses the positive remaining distance divided by four velocity-loop time constants, capped at cruise speed. With the existing 0.40 s time constant, this starts reducing speed roughly 0.80 m before the goal. The value comes from the critically damped solution to a local, idealized first-order speed loop. The measurements above came from the independent rigid-body simulation and wheel contacts.

All four follow-up runs sustained the declared dock position, heading and ≤30 mm/s speed conditions for 15 consecutive 50 Hz samples. The recorded simulation ends at that acceptance instant, while still creeping forward at about 22 mm/s. The dataset does not measure a subsequent stationary hold. The first and second experiments have identical grade RMS values at each physics step. The active struts reduced tilt before the terminal braking change took effect. No further approach tuning entered this campaign.

The [mobile reproduction commands](../leveling-drive/README.md#reproduce-the-mobile-runs) run both policies, both physics steps and both approaches. Each follow-up mission holds the actual driver SHA-256. The exact intermediate driver was archived before the external-reference hook was introduced. [Archived execution-time source](recorded-driver.py.gz) · [Active run](active-2ms/mission.json) · [Locked run](locked-2ms/mission.json)
