# LWFC liveness campaign of 1 December 2026 (host build, simulated time)

These are the summaries of `runtime/lwfc/campaign.py` for the liveness work of `lwfc/liveness`. Each stream is a chaos stream of `tests/lwfc/test_lwfc.cpp` run in the in-process test plant on simulated time. They are host development evidence: no QNX guest, no Gazebo and no real time are involved.

- **Sources.** Commit `e0da59e7bcb493b0ab862714ded6a4492ea8b747` of `lwfc/liveness` (LF SHA-256 prefixes: `include/lwfc/traffic.hpp` `8b6b43c117cffe41`, `include/lwfc/cells.hpp` `3b355c39eb5d5b31`, `tests/lwfc/test_lwfc.cpp` `4715eb1d671a243c`, `tests/lwfc/plant_sim.hpp` `d5405f1f71cb9df6`, `runtime/lwfc/campaign.py` `248f9a73c1d7ddeb`).
- **Build.** `python runtime/lwfc/build_lwfc.py --host` with CPython 3.12.10 on Windows, pinned llvm-mingw `g++` (clang 23.1.6), flags `-std=c++17 -O2 -Wall -Wextra -ffp-contract=off -Iinclude -Itests`, `-static`. `test_lwfc.exe` SHA-256 `f9216527a6aca35e8807fff87e5dac19f83be46d62d9a55e19393a861bf40d60`; the same build passed 15,402 of 15,402 suite checks.
- **Commands** (18 parallel jobs each; the per-job commands are in each file):

  ```sh
  python runtime/lwfc/campaign.py --seed0 1000001 --count 16000 --variant -1 --jobs 18 --out build/lwfc-campaign/mixed
  python runtime/lwfc/campaign.py --seed0 2000001 --count 4000 --variant -2 --jobs 18 --out build/lwfc-campaign/breach-left
  python runtime/lwfc/campaign.py --seed0 3000001 --count 3000 --variant 0 --jobs 18 --out build/lwfc-campaign/no-fault
  python runtime/lwfc/campaign.py --seed0 3100001 --count 3000 --variant 1 --jobs 18 --out build/lwfc-campaign/no-fault-conveyor
  ```

- **Files.** `<name>.json` is the `summary.json` the command wrote, copied unchanged: summed counters, maxima with their streams, the bit counts of the fault mix, and every `FAILED` and `DOCUMENTED` line (683 documented lines in `breach-left.json`, none failed anywhere). The job logs were not kept. Times are simulated milliseconds.

| File | Streams | Complete | Documented | Failed | Unsafe | Longest still, completed streams |
| --- | --- | --- | --- | --- | --- | --- |
| `mixed.json` | 16,000 | 16,000 | 0 | 0 | 0 | 43,820 ms |
| `breach-left.json` | 4,000 | 3,317 | 683 | 0 | 0 | 44,820 ms |
| `no-fault.json` | 3,000 | 3,000 | 0 | 0 | 0 | 22,020 ms |
| `no-fault-conveyor.json` | 3,000 | 3,000 | 0 | 0 | 0 | 21,660 ms |

What the variants inject, what "documented" and "still" mean, and how the two longest still times arose: [LWFC README, Liveness](../../../runtime/lwfc/README.md#liveness-progress-watchdog-recovery-mode-and-campaign).
