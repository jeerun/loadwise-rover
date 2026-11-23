# Gazebo rigid-payload challenge

Each trial starts from rest in a fresh world. Rollover requires measured body roll or pitch of at least 60° after settling.

| Trial | Phase | Profile | Target m/s | Rollover | First crossing, s | Peak absolute roll, ° |
| --- | --- | --- | ---: | --- | ---: | ---: |
| trial_00 | grid | low_centered | 1.2000 | False | — | 0.00 |
| trial_01 | grid | low_centered | 2.0000 | False | — | 0.00 |
| trial_02 | grid | low_centered | 2.8000 | False | — | 0.00 |
| trial_03 | grid | raised_offset | 1.2000 | False | — | 0.00 |
| trial_04 | grid | raised_offset | 2.0000 | True | 2.78 | 92.95 |
| trial_05 | grid | raised_offset | 2.8000 | True | 2.56 | 93.22 |
| trial_06 | reduce | raised_offset | 0.8000 | False | — | 0.00 |
| trial_07 | reduce | raised_offset | 1.4000 | False | — | 0.00 |
| trial_08 | reduce | raised_offset | 1.7000 | False | — | 0.00 |
| trial_09 | reduce | raised_offset | 1.8500 | True | 3.08 | 92.80 |
| trial_10 | reduce | raised_offset | 1.7750 | True | 3.54 | 92.99 |
| trial_11 | reduce | raised_offset | 1.7375 | False | — | 0.00 |

The retained local reduction requests 1.7750 m/s on the original 1.6 m turn. The grid and six-trial budget do not establish a global threshold.

These command-response stress trials exercise the finite-effort plant directly. The route policy comparison has independent results.
