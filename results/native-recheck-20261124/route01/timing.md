# Native route timing

Each interval starts at the first active trace row after settling and ends at the last row. The host requests at most 1.00 simulated second per wall second, sleeping before each 2 ms physics step. The control sample period is 20 simulated ms. All percentiles below use nearest rank.

| Trial | Sim / host span (s) | Achieved sim/host | Host intervals n | Host gaps >20 / >40 ms | Host gap p50 / p95 / p99 (ms) | Positive targets n | Source-age upper bound p50 / p95 / p99 (ms) | Guest pairs n | Guest period p50 / p95 / p99 (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| [low_centered_nominal_mission](low_centered_nominal_mission/native.json) | 4.16 / 5.163 | 0.806 | 208 | 208 / 0 | 24.9 / 25.2 / 25.4 | 196 | 26.0 / 50.3 / 51.3 | 256 | 20.0 / 26.0 / 34.0 |
| [low_centered_conservative_mission](low_centered_conservative_mission/native.json) | 6.62 / 8.221 | 0.805 | 331 | 331 / 0 | 25.0 / 25.3 / 25.4 | 287 | 26.0 / 26.3 / 48.2 | 410 | 20.0 / 24.0 / 27.0 |
| [low_centered_adaptive_mission](low_centered_adaptive_mission/native.json) | 4.94 / 6.120 | 0.807 | 247 | 247 / 0 | 24.9 / 25.2 / 25.3 | 223 | 26.0 / 50.8 / 51.2 | 300 | 21.0 / 28.0 / 38.0 |
| [raised_centered_nominal_mission](raised_centered_nominal_mission/native.json) | 2.70 / 3.354 | 0.805 | 135 | 135 / 0 | 24.9 / 25.3 / 25.5 | 133 | 26.0 / 26.5 / 50.9 | 167 | 20.0 / 24.0 / 28.0 |
| [raised_centered_conservative_mission](raised_centered_conservative_mission/native.json) | 6.56 / 8.143 | 0.806 | 328 | 328 / 0 | 24.9 / 25.2 / 25.3 | 282 | 26.0 / 26.3 / 50.8 | 406 | 20.0 / 24.0 / 28.0 |
| [raised_centered_adaptive_mission](raised_centered_adaptive_mission/native.json) | 5.94 / 7.371 | 0.806 | 297 | 297 / 0 | 24.9 / 25.3 / 25.4 | 260 | 26.0 / 26.5 / 49.7 | 368 | 20.0 / 24.0 / 27.0 |
| [raised_offset_nominal_mission](raised_offset_nominal_mission/native.json) | 2.64 / 3.279 | 0.805 | 132 | 132 / 0 | 24.9 / 25.3 / 25.4 | 130 | 26.1 / 50.6 / 50.9 | 162 | 21.0 / 27.0 / 30.0 |
| [raised_offset_conservative_mission](raised_offset_conservative_mission/native.json) | 6.62 / 8.228 | 0.805 | 331 | 331 / 0 | 24.9 / 25.3 / 25.5 | 284 | 26.0 / 26.4 / 26.6 | 411 | 20.0 / 25.0 / 27.0 |
| [raised_offset_adaptive_mission](raised_offset_adaptive_mission/native.json) | 6.60 / 8.184 | 0.806 | 330 | 330 / 0 | 24.9 / 25.3 / 25.4 | 279 | 26.0 / 50.8 / 51.2 | 404 | 21.0 / 27.0 / 32.0 |
| [raised_offset_adaptive_producer-loss](raised_offset_adaptive_producer-loss/native.json) | 3.12 / 3.870 | 0.806 | 156 | 156 / 0 | 24.9 / 25.2 / 25.3 | 72 | 25.9 / 50.7 / 51.2 | 98 | 21.0 / 26.0 / 31.0 |

Host gap counts describe the time between recorded active control samples with consecutive simulation ticks. The trace has one host timestamp for each group of ten physics steps. Individual 2 ms step overruns, skipped wall-clock deadline counts and GPU rendering times cannot be recovered from this capture.

For every positive applied speed target, the trace command ID identifies the received LW2 command and the originating state sequence/tick. The host stamps observation and send on its own monotonic clock. It writes the ceiling of observation-to-send age to the state packet, and sets the actuator deadline to host send time plus 100 ms. The reported source-age upper bound sums that ceiling and the consumed lease at the recorded actuator evaluation. The bound differs from the host observation-to-evaluation interval by less than 1 ms up to floating-point precision. It excludes startup, zero-speed commands and physical actuator response after the sample. It measures the controller's observed state age in this simulation.

Guest periods use the QNX elapsed-ms field on received commands with consecutive sequence IDs; packet transit and host polling do not enter that subtraction. These are virtual-guest observations. The achieved rate uses the duration of two same-run spans, each measured within its own domain. The bridge never synchronizes absolute host, simulation and QNX timestamps in this calculation.

The retained waveforms also show the lease expiring under actual producer loss. [Host fault trace](raised_offset_adaptive_producer-loss/trace.csv) · [Native fault and timing receipt](raised_offset_adaptive_producer-loss/native.json)
