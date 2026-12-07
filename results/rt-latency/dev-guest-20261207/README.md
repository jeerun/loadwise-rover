# rt_latency on the policy development guest, 2026-12-07

**Demonstration, not registered.** These are measurements of one development virtual machine on one day. They are not registered results, and they do not come from the guest of the registered LWFC runs.

[`bench/rt_latency`](../../../bench/rt_latency/README.md) ran on the QNX 8.0.0 guest `loadwise-lwfc-dev` (the guest of [results/lwfc-dev-guest](../../lwfc-dev-guest/README.md): VirtualBox 7.2.22, 2 virtual CPUs, 1 GiB) with nothing of LWFC running. It measures two things as a `SCHED_FIFO` 40 thread sees them: how late the thread wakes after an absolute `clock_nanosleep` deadline, and the round trip of a 64-byte `MsgSend` to a server thread on its own channel.

## What was run

| Host state | What the host ran | Host CPU load, p50 / mean / max (all 20 logical processors) | Record |
| --- | --- | --- | --- |
| idle | Only this session's tooling and the virtual machine itself | 13.37 % / 13.28 % / 33.64 % (212 samples; two busy virtual CPUs alone are 10 %) | [idle-host.json](idle-host.json) |
| busy | 20 busy-loop processes, one per logical processor | 100 % / 100 % / 100 % (171 samples) | [busy-host.json](busy-host.json) |

Each state ran [`run_matrix.sh`](../../../bench/rt_latency/run_matrix.sh) once: 0, 2 and 4 normal-priority load threads in the guest, at 1 ms and 20 ms periods, 30 s per condition. The host load was sampled once a second with the sampler of the registered runs (`run_shift.HostLoad`). The matrix ran detached on the guest, and the host asked for its last log line every 10 s.

## Results

`python bench/rt_latency/report.py --check results/rt-latency/dev-guest-20261207` prints this table from the records:

| Host | Load threads | Period | Wake latency p50 / p99 / p99.9 / max (ms) | Late by more than a period | `MsgSend` round trip p50 / p99 / p99.9 / max (µs) |
| --- | --- | --- | --- | --- | --- |
| idle | 0 | 1 ms | 0.608 / 37.246 / 49.747 / 56.863 | 2496 of 11376 | 1.4 / 41.0 / 65.2 / 234.3 |
| idle | 0 | 20 ms | 1.878 / 40.637 / 49.307 / 51.208 | 58 of 1426 | 1.4 / 40.7 / 76.2 / 389.7 |
| idle | 2 | 1 ms | 9.132 / 34925.632 / 34925.632 / 34925.632 | 6 of 7 | 1.0 / 1.5 / 10.1 / 238.3 |
| idle | 2 | 20 ms | 8.296 / 5272.222 / 13822.403 / 13822.403 | 10 of 203 | 1.4 / 1.5 / 5.4 / 220.1 |
| idle | 4 | 1 ms | 1.550 / 20.149 / 20.632 / 25748.684 | 914 of 1044 | 1.0 / 1.5 / 10.4 / 315.9 |
| idle | 4 | 20 ms | 8.358 / 27.363 / 32747.704 / 32747.704 | 5 of 104 | 1.4 / 1.5 / 4.4 / 257.5 |
| busy | 0 | 1 ms | 1.717 / 25.354 / 46.919 / 65.352 | 5354 of 5961 | 1.8 / 49.5 / 2018.6 / 20749.1 |
| busy | 0 | 20 ms | 2.473 / 24.117 / 44.715 / 69.078 | 40 of 1457 | 1.8 / 49.7 / 2927.0 / 19265.5 |
| busy | 2 | 1 ms | 10.864 / 36.244 / 34025.780 / 34025.780 | 64 of 68 | 1.8 / 1.8 / 17.8 / 1747.6 |
| busy | 2 | 20 ms | 8.311 / 21789.733 / 21789.733 / 21789.733 | 4 of 35 | 1.8 / 1.9 / 17.7 / 727.2 |
| busy | 4 | 1 ms | 9.795 / 21.641 / 33590.549 / 33590.549 | 129 of 133 | 1.8 / 1.8 / 17.2 / 325.6 |
| busy | 4 | 20 ms | 3.129 / 35.621 / 56.048 / 6996.756 | 60 of 1084 | 1.8 / 1.8 / 17.9 / 791.2 |
| idle (later) | 0 | 1 ms | 1.089 / 42.045 / 49.641 / 52.267 | 4564 of 8282 | 1.5 / 40.1 / 66.7 / 516.3 |
| idle (later) | 0 | 20 ms | 2.411 / 42.910 / 51.376 / 51.498 | 73 of 1406 | 1.5 / 39.9 / 66.1 / 483.7 |

"Late by more than a period" counts wakes more than one period after their deadline, of the wakes recorded. The rows marked (later) are two further runs without load, 20 minutes after a reboot of the guest and right after a clean 600 s LWFC shift on it ([later.ndjson](later.ndjson)).

## What the records show

1. **Without any load, the guest's timer wake-ups are late by tens of milliseconds about once in a hundred.** On an idle host the wake latency is 0.6–2.4 ms at the median, 37–43 ms at p99 and 51–57 ms at most, in all four runs without load. With every host processor busy it is 1.7–2.5 ms, 24–25 ms and 65–69 ms. Host load is therefore not what makes these outliers: they are there on an idle host.
2. **One busy thread at normal priority in the guest stops the timer wake-ups of the `SCHED_FIFO` 40 thread.** With 2 or 4 load threads the timer thread woke 7 to 1,084 times in 30–35 s (11,376 and 1,426 without load on the idle host), and its longest wait was 7.0–34.9 s. In all eight load conditions every load thread ran until its own time limit (`load_expired` equals the number of load threads), which is 5 s after the 30 s of the condition: the timer part had not ended by then. Of the host's SSH probes, one every 10 s, 10 got no answer on the idle host and 11 on the busy one; the four load conditions take about 140 s of each matrix.
3. **VirtualBox recorded the lost time.** Its log for this boot has four lines "TM: Giving up catch-up attempt" with a lag of 70–75 s each, 287 s in all, against 8 load conditions of 35 s ([vbox-log.txt](vbox-log.txt)). The guest's virtual clock, which drives its timer interrupts, stood still while a virtual CPU was busy.
4. **Message passing is not affected.** The `MsgSend` round trip has a median of 1.0–1.8 µs in all conditions. Under guest load its p99 is at most 1.9 µs. Without guest load the p99 is 40–50 µs, and with the host busy the tail grows to 2.0–2.9 ms at p99.9 and 19–21 ms at most.
5. **The virtual machine does not run on VT-x.** The same log says "HM: HMR3Init: Attempting fall back to NEM: VT-x is not available": VirtualBox uses the Windows Hypervisor Platform on this host.

## What this means, and what it does not show

These are properties of this virtual machine, not of QNX. On a target that delivers timer interrupts to a busy CPU, a `SCHED_FIFO` 40 thread preempts a normal-priority thread when its timer expires. Here the timer interrupt does not arrive while the guest's CPU is busy, and it arrives late now and then even when the guest is idle. `MsgSend`, which needs no timer, keeps its microsecond round trip.

This is the signature that [docs/CELL_TIMER_INVESTIGATION.md](../../../docs/CELL_TIMER_INVESTIGATION.md) found in three registered runs: all three cells lose timer releases together while their own work stays short. The measurements here show a mechanism on this host that produces it without any LWFC cause. They do not show which activity kept a virtual CPU busy in those three runs, and the guest of the registered runs was not measured or inspected: its VirtualBox log was not read.

## The first attempt (kept)

The benchmark as it was first written counted wakes instead of time, and its load threads ran until the timer part ended. On the first attempt the two conditions without load finished:

| Host | Load threads | Period | Wake latency p50 / p99 / p99.9 / max (ms) | Late by more than a period | `MsgSend` round trip p50 / p99 / p99.9 / max (µs) |
| --- | --- | --- | --- | --- | --- |
| idle (idle-partial) | 0 | 1 ms | 1.074 / 38.080 / 49.461 / 56.633 | 16465 of 30000 | 1.5 / 41.6 / 84.6 / 413.7 |
| idle (idle-partial) | 0 | 20 ms | 1.866 / 37.496 / 49.196 / 51.356 | 66 of 1500 | 1.5 / 40.6 / 71.8 / 601.9 |

With 2 load threads the guest then stopped answering. The SSH session was lost after 898 s, and VirtualBox logged a lag of 700 s and then 273 s more (973 s, the first boot in [vbox-log.txt](vbox-log.txt)). The guest was powered off. The benchmark now bounds each part by `--seconds` of wall time, and its load threads stop by themselves 5 s later; `CLOCK_MONOTONIC` kept advancing in the guest, so they can. [build.json](build.json) names both binaries.

## Limits

- One development guest on one Windows host on one day; 30 s per condition; one run of the matrix per host state.
- The load threads have the priority of the SSH shell that started the benchmark; the tool does not record it.
- "Idle" is this workstation with no simulator, plant or build running. The recorded host load includes the virtual machine.
- The cause inside VirtualBox was not investigated beyond its log. No run was made on hardware, on another hypervisor or with VT-x available.

## Files

| File | Content |
| --- | --- |
| `idle.ndjson`, `busy.ndjson` | One JSON object per condition, as the benchmark printed it |
| `later.ndjson`, `later-pidin.txt` | Two more runs without load, later on the day, and the guest's `pidin info` |
| `*-matrix.log`, `*-uname.txt`, `*-pidin.txt` | The script's output, `uname -a` and `pidin info` of the guest |
| `*-host.json` | Host state, times, probes without an answer and the host load series |
| `vbox-log.txt` | The lines of the two VirtualBox logs that name the version, the processors, the execution engine and the lost virtual time |
| `first-attempt/idle-partial.ndjson` | The two conditions the first attempt completed |
| `build.json` | Compiler, command, source and ELF digests of both binaries |
| `SHA256SUMS` | SHA-256 of every file here |
