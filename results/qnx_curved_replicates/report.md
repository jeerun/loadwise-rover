# Repeated native QNX route missions

Three ordered blocks use one guest session, the same deployed controller binary and the same wheel-force model. The first block comes from the original matrix. Each policy generates its own physical observations.

| Profile | Fixed dockings | Fixed min / median / max (s) | Adaptive dockings | Adaptive min / median / max (s) | Paired adaptive − fixed min / median / max (s) |
|---|---:|---|---:|---|---|
| low_centered | 3/3 | 6.56 / 6.60 / 6.60 | 3/3 | 4.92 / 4.94 / 4.94 | -1.68 / -1.66 / -1.62 |
| raised_centered | 3/3 | 6.58 / 6.60 / 6.60 | 3/3 | 5.98 / 5.98 / 6.00 | -0.62 / -0.62 / -0.58 |
| raised_offset | 3/3 | 6.54 / 6.62 / 6.66 | 3/3 | 6.56 / 6.60 / 6.62 | -0.06 / -0.06 / 0.08 |

| Block | Profile | Adaptive − fixed (s) | Direction |
|---:|---|---:|---|
| 1 | low_centered | -1.68 | adaptive faster |
| 2 | low_centered | -1.62 | adaptive faster |
| 3 | low_centered | -1.66 | adaptive faster |
| 1 | raised_centered | -0.62 | adaptive faster |
| 2 | raised_centered | -0.58 | adaptive faster |
| 3 | raised_centered | -0.62 | adaptive faster |
| 1 | raised_offset | -0.06 | adaptive faster |
| 2 | raised_offset | -0.06 | adaptive faster |
| 3 | raised_offset | +0.08 | adaptive slower |

## All scheduled outcomes

| Block / order | Profile / policy / scenario | Receipt | Outcome | Terminal sim s | Min margin (m) | Infeasible samples |
|---|---|---|---|---:|---:|---:|
| 1 / 1 | low_centered / nominal / mission | [passed](../qnx_curved/low_centered_nominal_mission/native.json) | docked | 4.18 | -0.034 | 0 |
| 1 / 2 | low_centered / conservative / mission | [passed](../qnx_curved/low_centered_conservative_mission/native.json) | docked | 6.6 | 0.188 | 40 |
| 1 / 3 | low_centered / adaptive / mission | [passed](../qnx_curved/low_centered_adaptive_mission/native.json) | docked | 4.92 | 0.091 | 20 |
| 1 / 4 | raised_centered / nominal / mission | [passed](../qnx_curved/raised_centered_nominal_mission/native.json) | rollover | 2.72 | -0.636 | 0 |
| 1 / 5 | raised_centered / conservative / mission | [passed](../qnx_curved/raised_centered_conservative_mission/native.json) | docked | 6.6 | 0.139 | 42 |
| 1 / 6 | raised_centered / adaptive / mission | [passed](../qnx_curved/raised_centered_adaptive_mission/native.json) | docked | 5.98 | 0.101 | 34 |
| 1 / 7 | raised_offset / nominal / mission | [passed](../qnx_curved/raised_offset_nominal_mission/native.json) | rollover | 2.64 | -0.682 | 0 |
| 1 / 8 | raised_offset / conservative / mission | [passed](../qnx_curved/raised_offset_conservative_mission/native.json) | docked | 6.66 | 0.069 | 48 |
| 1 / 9 | raised_offset / adaptive / mission | [passed](../qnx_curved/raised_offset_adaptive_mission/native.json) | docked | 6.6 | 0.070 | 43 |
| 1 / 10 | raised_offset / adaptive / producer-loss | [passed](../qnx_curved/raised_offset_adaptive_producer-loss/native.json) | host expiry stop | 3.08 | 0.139 | 11 |
| 2 / 1 | raised_centered / adaptive / mission | [passed](b2_01_raised_centered_adaptive/native.json) | docked | 6.0 | 0.101 | 33 |
| 2 / 2 | raised_centered / conservative / mission | [passed](b2_02_raised_centered_conservative/native.json) | docked | 6.58 | 0.139 | 43 |
| 2 / 3 | raised_offset / conservative / mission | [passed](b2_03_raised_offset_conservative/native.json) | docked | 6.62 | 0.063 | 47 |
| 2 / 4 | raised_offset / adaptive / mission | [passed](b2_04_raised_offset_adaptive/native.json) | docked | 6.56 | 0.070 | 44 |
| 2 / 5 | low_centered / adaptive / mission | [passed](b2_05_low_centered_adaptive/native.json) | docked | 4.94 | 0.090 | 20 |
| 2 / 6 | low_centered / conservative / mission | [passed](b2_06_low_centered_conservative/native.json) | docked | 6.56 | 0.189 | 42 |
| 3 / 1 | raised_offset / adaptive / mission | [passed](b3_01_raised_offset_adaptive/native.json) | docked | 6.62 | 0.069 | 44 |
| 3 / 2 | raised_offset / conservative / mission | [passed](b3_02_raised_offset_conservative/native.json) | docked | 6.54 | 0.069 | 46 |
| 3 / 3 | low_centered / conservative / mission | [passed](b3_03_low_centered_conservative/native.json) | docked | 6.6 | 0.188 | 43 |
| 3 / 4 | low_centered / adaptive / mission | [passed](b3_04_low_centered_adaptive/native.json) | docked | 4.94 | 0.091 | 20 |
| 3 / 5 | raised_centered / adaptive / mission | [passed](b3_05_raised_centered_adaptive/native.json) | docked | 5.98 | 0.099 | 36 |
| 3 / 6 | raised_centered / conservative / mission | [passed](b3_06_raised_centered_conservative/native.json) | docked | 6.6 | 0.139 | 41 |

Durations are observed simulation seconds from the end of settling. Only matched dockings with matching evidence contribute a paired time difference. Differences at or below one 20 ms control sample in magnitude are labeled within one sample. Negative margins and infeasibility interventions are risk indicators, recorded alongside physical outcomes. The ranges describe these runs on this VM.
