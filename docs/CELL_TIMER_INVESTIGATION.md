# Cell timer overruns: what the registered runs show, and how to confirm the cause

`results/lwfc/README.md` reports that three registered runs had irregular cell timers "for a reason not identified": batch-1 door-cell-kill, batch-1 door-cell-kill-gate and batch-2 gw-kill. Every cell in them had 403–651 overruns of its 20 ms timer, against 0–96 in the other runs.

## What the recorded figures already say

`python runtime/lwfc/timer_overrun_report.py` tabulates the last STATS/STOP line of every cell and of `lwfc_traffic` in each of the 18 registered runs. It reads recorded figures only; nothing new was run.

| Run | Cell overruns (door/lift/conveyor) | Longest cell work (µs) | `lwfc_traffic` overruns, max interval (µs) |
| --- | --- | --- | --- |
| batch-1 door-cell-kill | 414 / 403 / 410 | 1,547 | 2, 78,625 |
| batch-1 door-cell-kill-gate | 651 / 636 / 645 | 2,599 | 80, 101,292 |
| batch-2 gw-kill | 450 / 431 / 428 | 2,778 | 5, 94,455 |
| the other 15 runs | 0–96 per cell | 1,168–3,923 | 0–5, 57,628–85,447 (traffic-stop excluded) |

Three observations:

1. **All three cells lose releases together.** Within each bad run the three counts differ by at most 5%. That includes `conveyor_b`, which runs at a lower priority (RR 18) than the door and lift (RR 20).
2. **The cells' own code is not the stall.** The longest work of any cell release in these runs is 1.5–2.8 ms, against gaps of about 60 ms. No cell refused a request, and observation counts match the clean runs.
3. **The fault case doesn't predict it.** The same case is clean in the other batch: gw-kill has 1/6/5 overruns in batch 1 and 450/431/428 in batch 2, and door-cell-kill has 414/403/410 in batch 1 and 0/0/2 in batch 2. `lwfc_traffic`'s maximum interval also rises in the bad runs: 78–101 ms, against 58–66 ms in twelve of the other runs and 85 ms in batch-2 door-cell-kill-gate, whose cells had 39–46 overruns (the two traffic-stop runs hold the injected 2 s stop and are left out).

**Working hypothesis:** the whole guest stopped running for tens of milliseconds at a time, most likely because VirtualBox descheduled the guest's virtual CPUs on the Windows host. The kernel then delivered at most one pending timer pulse per timer, so releases were lost. That fits a guest-wide stall better than any per-process cause in LWFC. It is not confirmed. The registered runs recorded host load but not hypervisor scheduling, and the guest was never run alone on an idle host.

*Note:* all three bad runs are fault cases that kill a process, which first suggests the kill path. The clean repeats of the same cases rule that out as the cause.

## How to confirm it on the guest

1. **Baseline without LWFC.** Build and run [`bench/rt_latency`](../bench/rt_latency/README.md) with `HOST_STATE=idle` and then `HOST_STATE=busy` (plant, Gazebo or a kit build running on Windows). If timer wake latency stays low with in-guest load but shows ~60 ms outliers under host load, the stall is the VM's.
2. **Kernel trace during a shift.** On the guest, while a shift runs:
   ```sh
   tracelogger -s 60 -w -f /tmp/lwfc-trace.kev    # 60 s, wide mode; check the options with use tracelogger
   ```
   Open the `.kev` in Momentics System Profiler. At a cell overrun, look at every thread's state on the timeline:
   - **all threads READY or idle with no CPU time**: the guest was not running (hypervisor);
   - **a cell thread in SEND, REPLY or MUTEX**: an LWFC cause, and the trace names the server or mutex owner.
3. **Reduce host contention and repeat.** Give the VM dedicated cores (fewer vCPUs than physical cores, nothing else heavy on the host), set the Windows power plan to High performance, and check that Hyper-V/VBS isn't forcing VirtualBox onto its slower backend (`VBoxManage showvminfo <vm>` shows the execution engine). Then rerun the two bad fault cases and run `timer_overrun_report.py` on the new folders.
4. **On hardware (if a Raspberry Pi 4 with QNX 8.0 is available).** The same rt_latency run with no hypervisor gives the reference figures.

Record each step's output under `results/` with the host state, following the repository's evidence rules.
