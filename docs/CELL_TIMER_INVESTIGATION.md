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

## Measured on December 7: the virtual machine's timers (demonstration, not registered)

Step 1 below was run on the policy development guest, which is a second VirtualBox guest on the same host, not the guest of the registered runs. [Records and tables](../results/rt-latency/dev-guest-20261207/README.md)

- **An idle guest on an idle host already wakes late.** With no load in the guest, a `SCHED_FIFO` 40 thread's timer wake-up is 0.6–2.4 ms late at the median, 37–43 ms at p99 and 51–57 ms at most. With every host processor busy the figures are 1.7–2.5 ms, 24–25 ms and 65–69 ms. Host load does not make these outliers.
- **A busy thread in the guest stops the timer.** With normal-priority load threads in the guest, the timer thread woke 7 to 1,084 times in 30–35 s and waited up to 34.9 s. VirtualBox's own log records the guest's virtual time standing still (287 s behind after eight such conditions; 973 s in a first attempt that left the guest unreachable).
- **`MsgSend` is not affected.** Its round trip stays at a median of 1.0–1.8 µs in every condition.
- **VirtualBox does not use VT-x on this host.** Its log says "HM: HMR3Init: Attempting fall back to NEM: VT-x is not available": it runs on the Windows Hypervisor Platform.

This changes the working hypothesis above in one point. The stalls are not a matter of the host being busy: on this host the guest's timer interrupts are late when the guest is idle and absent while a guest CPU is busy, whatever the host does. That gives the three registered runs a mechanism that needs no LWFC cause: all cells lose releases together whenever something keeps a virtual CPU busy. Which activity did so in those runs is still not identified, and the guest of the registered runs was not measured.

Three of the four 30 s LWFC pilots on the development guest that day had 84–103 overruns per cell, the three cells within two of each other; the fourth had 1–15, the two 600 s shifts 0–18 and the 180 s fault case 11–23 ([pilots](../results/lwfc-typed-spawn/README.md), `python runtime/lwfc/timer_overrun_report.py results/lwfc-typed-spawn/runs/*/ results/lwfc-nonroot/*/`). The state comes and goes on this guest as well.

## How to confirm it on the guest

1. **Baseline without LWFC (done on December 7 on the development guest, see above).** Build and run [`bench/rt_latency`](../bench/rt_latency/README.md) with `HOST_STATE=idle` and then `HOST_STATE=busy` (plant, Gazebo or a kit build running on Windows). If timer wake latency stays low with in-guest load but shows ~60 ms outliers under host load, the stall is the VM's.
2. **Kernel trace during a shift.** On the guest, while a shift runs:
   ```sh
   tracelogger -s 60 -w -f /tmp/lwfc-trace.kev    # 60 s, wide mode; check the options with use tracelogger
   ```
   Open the `.kev` in Momentics System Profiler. At a cell overrun, look at every thread's state on the timeline:
   - **all threads READY or idle with no CPU time**: the guest was not running (hypervisor);
   - **a cell thread in SEND, REPLY or MUTEX**: an LWFC cause, and the trace names the server or mutex owner.
3. **Reduce host contention and repeat.** Give the VM dedicated cores (fewer vCPUs than physical cores, nothing else heavy on the host), set the Windows power plan to High performance, and check that Hyper-V/VBS isn't forcing VirtualBox onto its slower backend (`VBoxManage showvminfo <vm>` shows the execution engine). On December 7 the development guest's `VBox.log` showed that it is: VT-x is not available to VirtualBox on this host. Freeing VT-x means turning the Windows hypervisor off, which is the owner's decision. Then rerun the two bad fault cases and run `timer_overrun_report.py` on the new folders.
4. **On hardware (if a Raspberry Pi 4 with QNX 8.0 is available).** The same rt_latency run with no hypervisor gives the reference figures.

Record each step's output under `results/` with the host state, following the repository's evidence rules.
