# Gazebo load-change experiment

Each row is a separate finite-torque simulation. Time is measured from the end of settling. Failed runs show their termination time. Gap is the maximum wheel-to-floor separation sampled at 50 Hz. The analytical margin uses acceleration estimated from successive body-velocity observations.

| Step (ms) | Load | Policy | Outcome | Time (s) | Peak gap (mm) | Min. analytical margin (m) | Peak roll (°) | Evidence |
|---:|---|---|---|---:|---:|---:|---:|---|
| 1 | low_centered | adaptive | completed | 4.60 | -0.000 | 0.091 | 0.000 | [run](low_centered__adaptive__1000/mission.json) |
| 1 | low_centered | conservative | completed | 6.04 | -0.000 | 0.191 | 0.000 | [run](low_centered__conservative__1000/mission.json) |
| 1 | low_centered | nominal | completed | 4.12 | 0.003 | -0.018 | 0.001 | [run](low_centered__nominal__1000/mission.json) |
| 1 | raised_centered | adaptive | completed | 5.50 | -0.000 | 0.090 | 0.000 | [run](raised_centered__adaptive__1000/mission.json) |
| 1 | raised_centered | conservative | completed | 6.04 | -0.000 | 0.138 | 0.000 | [run](raised_centered__conservative__1000/mission.json) |
| 1 | raised_centered | nominal | rollover | 2.72 | 390.205 | -0.407 | 62.478 | [run](raised_centered__nominal__1000/mission.json) |
| 1 | raised_offset | adaptive | completed | 6.06 | -0.000 | 0.069 | 0.000 | [run](raised_offset__adaptive__1000/mission.json) |
| 1 | raised_offset | conservative | completed | 6.06 | -0.000 | 0.069 | 0.000 | [run](raised_offset__conservative__1000/mission.json) |
| 1 | raised_offset | nominal | rollover | 2.66 | 390.086 | -0.387 | 62.391 | [run](raised_offset__nominal__1000/mission.json) |
| 2 | low_centered | adaptive | completed | 4.60 | -0.000 | 0.092 | 0.000 | [run](low_centered__adaptive__2000/mission.json) |
| 2 | low_centered | conservative | completed | 6.06 | -0.000 | 0.191 | 0.000 | [run](low_centered__conservative__2000/mission.json) |
| 2 | low_centered | nominal | completed | 4.12 | 0.013 | -0.035 | 0.004 | [run](low_centered__nominal__2000/mission.json) |
| 2 | raised_centered | adaptive | completed | 5.50 | -0.000 | 0.090 | 0.000 | [run](raised_centered__adaptive__2000/mission.json) |
| 2 | raised_centered | conservative | completed | 6.06 | -0.000 | 0.138 | 0.000 | [run](raised_centered__conservative__2000/mission.json) |
| 2 | raised_centered | nominal | rollover | 2.72 | 390.814 | -0.405 | 62.649 | [run](raised_centered__nominal__2000/mission.json) |
| 2 | raised_offset | adaptive | completed | 6.06 | -0.000 | 0.069 | 0.000 | [run](raised_offset__adaptive__2000/mission.json) |
| 2 | raised_offset | conservative | completed | 6.06 | -0.000 | 0.069 | 0.000 | [run](raised_offset__conservative__2000/mission.json) |
| 2 | raised_offset | nominal | rollover | 2.66 | 390.849 | -0.371 | 62.588 | [run](raised_offset__nominal__2000/mission.json) |
