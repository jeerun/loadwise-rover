# LWFC liveness campaigns of 1 December 2026 (host build, simulated time)

These are the summaries of `runtime/lwfc/campaign.py` for the liveness work of `lwfc/liveness`. Each stream is a chaos stream of `tests/lwfc/test_lwfc.cpp` run in the in-process test plant on simulated time. They are host development evidence: no QNX guest, no Gazebo and no real time are involved. Two campaigns ran with the same seeds and commands: the current one, on the build with the fixes of the review of `lwfc/liveness`, and the first one, on the build before that review. Both sets are kept.

Commands (18 parallel jobs each; the per-job commands are in each file):

```sh
python runtime/lwfc/campaign.py --seed0 1000001 --count 16000 --variant -1 --jobs 18 --out build/lwfc-campaign/mixed
python runtime/lwfc/campaign.py --seed0 2000001 --count 4000 --variant -2 --jobs 18 --out build/lwfc-campaign/breach-left
python runtime/lwfc/campaign.py --seed0 3000001 --count 3000 --variant 0 --jobs 18 --out build/lwfc-campaign/no-fault
python runtime/lwfc/campaign.py --seed0 3100001 --count 3000 --variant 1 --jobs 18 --out build/lwfc-campaign/no-fault-conveyor
```

Each `<name>.json` is the `summary.json` the command wrote, copied unchanged: summed counters, maxima with their streams, the bit counts of the fault mix, and every `FAILED` and `DOCUMENTED` line. The job logs were not kept. Times are simulated milliseconds. Build for both: `python runtime/lwfc/build_lwfc.py --host` with CPython 3.12.10 on Windows, pinned llvm-mingw `g++` (clang 23.1.6), flags `-std=c++17 -O2 -Wall -Wextra -ffp-contract=off -Iinclude -Itests`, `-static`.

## Current: after the review of lwfc/liveness (`after-review/`)

- **Sources.** The `lwfc/liveness` tree committed right after `f514b0d` (the commit that adds these files), with LF SHA-256 prefixes `include/lwfc/traffic.hpp` `aeba046fcd7c0d1f`, `include/lwfc/cells.hpp` `3b355c39eb5d5b31`, `tests/lwfc/test_lwfc.cpp` `ace10eae3dfa1383`, `tests/lwfc/plant_sim.hpp` `4cbc0d3505584a8a`, `runtime/lwfc/campaign.py` `248f9a73c1d7ddeb`. `test_lwfc.exe` SHA-256 `34c0fecfa4ecdb5217efe8207b28e1d6765fd3bc4ef9b490d6349857574a2254`; the same build passed 18,322 of 18,322 suite checks.

| File | Streams | Complete | Documented | Failed | Unsafe | Longest still, completed streams | Longest without a completion | Recovery mode |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `after-review/mixed.json` | 16,000 | 16,000 | 0 | 0 | 0 | 43,820 ms | 268,480 ms | 28 streams |
| `after-review/breach-left.json` | 4,000 | 3,319 | 681 | 0 | 0 | 242,120 ms | (documented streams stall) | 690 streams |
| `after-review/no-fault.json` | 3,000 | 3,000 | 0 | 0 | 0 | 22,020 ms | 231,080 ms | none |
| `after-review/no-fault-conveyor.json` | 3,000 | 3,000 | 0 | 0 | 0 | 21,660 ms | 239,980 ms | none |

The minimum disc gap was 0.020 m. The longest still time of a completed stream grew from 44.8 s to 242.1 s in `breach-left` (stream 2001147, variant 2244), and that is the breach fix working: SC1 was breached into FL1's lease at 29.2 s and, after RESUME, again in an occupancy conflict; a traffic restart at 547.1 s no longer forgets that breach, so the stream waited for the operator's next RESUME instead of being released by the restart.

Two defects of the first attempt at these fixes were found by this campaign and fixed before the build above was kept; neither run's summaries were kept, because their binaries are not the one described here. With the stopping span counting acceleration for every vehicle, 3 `breach-left` streams failed (2000356, 2000988, 2001462): a vehicle stopped under STOP got a span two zones beyond where it stood, and a re-sync next to it became an occupancy conflict that stalled the stream. The span now counts acceleration only while the plant may still hold a GO lease. With the restart-surviving breach, the rule that classifies an uncleared conflict as documented still treated a traffic restart as the end of a breach; its boundary is now the last RESUME only.

## First: before the review of lwfc/liveness (the four files at the top of this folder)

- **Sources.** Commit `e0da59e7bcb493b0ab862714ded6a4492ea8b747` of `lwfc/liveness` (LF SHA-256 prefixes: `include/lwfc/traffic.hpp` `8b6b43c117cffe41`, `include/lwfc/cells.hpp` `3b355c39eb5d5b31`, `tests/lwfc/test_lwfc.cpp` `4715eb1d671a243c`, `tests/lwfc/plant_sim.hpp` `d5405f1f71cb9df6`, `runtime/lwfc/campaign.py` `248f9a73c1d7ddeb`). `test_lwfc.exe` SHA-256 `f9216527a6aca35e8807fff87e5dac19f83be46d62d9a55e19393a861bf40d60`; the same build passed 15,402 of 15,402 suite checks. Its output folders were `build/lwfc-campaign/<name>`.

| File | Streams | Complete | Documented | Failed | Unsafe | Longest still, completed streams |
| --- | --- | --- | --- | --- | --- | --- |
| `mixed.json` | 16,000 | 16,000 | 0 | 0 | 0 | 43,820 ms |
| `breach-left.json` | 4,000 | 3,317 | 683 | 0 | 0 | 44,820 ms |
| `no-fault.json` | 3,000 | 3,000 | 0 | 0 | 0 | 22,020 ms |
| `no-fault-conveyor.json` | 3,000 | 3,000 | 0 | 0 | 0 | 21,660 ms |

That build had the six defects its review then found (a restart forgot a breach, recovery held the fleet behind a jammed door, a 150 ms stopping span, a reservation for a faulted lift, an order book of 256 orders per run, RESUME recorded as progress); this campaign did not expose them. Its checks cannot see a breach that a restarted manager has forgotten (such streams simply complete), its cell faults last 1 to 4 s and end with a RESUME, its streams have at most 16 orders, it does not check recovery exit reasons, and it does not combine a door jam with recovery mode or two lost observations with an intrusion just beyond the old span. The suite's new regressions do.

What the variants inject, what "documented" and "still" mean: [LWFC README, Liveness](../../../runtime/lwfc/README.md#liveness-progress-watchdog-recovery-mode-and-campaign).
