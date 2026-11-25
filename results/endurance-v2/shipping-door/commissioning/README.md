# Retained commissioning runs

| Folder | Controller | Physical result | Reason for retention |
|---|---|---|---|
| `approach-overshoot` | Host C++ | The chassis stopped at X = 41.390 m, 40 mm past the waiting point. The door remained closed. | The initial controller could decelerate, but could not reverse its final approach correction. |
| `late-after-close` | QNX 8 | The carrier crossed and the door closed. At 31.88 s host braking and door hold took authority for the final seven physical samples. | The guest parser lost the final exchanges. |
| `subnormal-repeat` | QNX 8 | The independent repeat lost the same reply at tick 1594, again after reclosure. | Matching failure with the same mechanical input isolated the parser defect. |

Both QNX transcripts contain the finite latch value `1.364509167020559e-308` m. The original C++ stream reader treated the underflow indication during conversion as a failed extraction, even though the value was finite. The fixed intake accepts finite decimal subnormal values and validates their physical ranges. Every production run exercises the recorded value against the installed executable before starting its physics journal. It also tests a duplicate tick, stale simulation time, inverted body bounds, invalid world digest, NaN, infinity and a malformed numeric token.

The first fallback measured 100.56 ms on the Windows host's monotonic clock for its unanswered sample. It kept the simulated robot stopped and applied finite commands to hold the last measured door and latch positions. These two captures characterize loss after the vehicle cleared and the shutter closed. [First native command journal](late-after-close/wire.json.gz) · [Second command journal](subnormal-repeat/wire.json.gz)
