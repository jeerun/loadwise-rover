# rt_latency: QNX timer and message-passing latency, separate from the simulator

The registered LWFC study records timer overruns on the QNX guest (cell 20 ms timers: p95 up to 44.70 ms, 5,018 overruns in 609,373 releases) and attributes them to the VirtualBox host, which also runs the plant. Its limits section says the guest "was never run alone on an idle host" and that per-message guest latency "was not measured". This benchmark fills that gap. It measures only QNX's timer wake-up and `MsgSend` round trip, with nothing else of LWFC running.

## What it measures

| Figure | How |
| --- | --- |
| `timer.wake_latency` | A `SCHED_FIFO` thread sleeps to absolute deadlines (`clock_nanosleep`, `TIMER_ABSTIME`) and records how late it woke. `overruns` counts wakes more than one period late. |
| `ipc.msgsend_round_trip` | `MsgSend` of a 64-byte message to a server thread on its own channel and back, the same mechanism `lwfc_gw` uses to reach `lwfc_traffic` and the cells. QNX only. |
| `load_threads` | Normal-priority busy threads running at the same time. If QNX's priority scheduling works, the real-time thread's figures barely change. |
| `clock_period_ns` | The QNX clock tick. Timer wake latency can't be finer than this. |
| `elapsed_s`, `samples` | `--seconds` bounds the wall time of each part. A wake that is late skips the deadlines it missed, so late wakes mean fewer samples, not a longer run. |
| `load_expired` | Load threads that stopped by themselves, 5 s after `--seconds`, because the part had not ended. More than 0 means the measuring thread did not get to end the part in time. |

## Run it

```bat
:: Windows, in the QNX SDP environment (see docs/ENDURANCE_NATIVE.md)
call "%USERPROFILE%\qnx800\qnxsdp-env.bat"
q++ -Vgcc_ntox86_64 -std=gnu++17 -O2 -Wall -Wextra -o build\gcc_ntox86_64\rt_latency bench\rt_latency\rt_latency.cpp
```

Copy `rt_latency` and `run_matrix.sh` to the guest (for example `/tmp/rt`), then run the matrix twice as root:

```sh
HOST_STATE=idle sh run_matrix.sh    # Windows host idle: close Gazebo, Isaac and the plant
mv rt_latency-results.ndjson idle.ndjson
HOST_STATE=busy sh run_matrix.sh    # while a shift or the simulator is running on the host
mv rt_latency-results.ndjson busy.ndjson
```

Each run covers 0, 2 and 4 load threads at 1 ms and 20 ms periods (6 conditions × 30 s by default). On a VirtualBox guest, start the script detached (`nohup sh run_matrix.sh > matrix.log 2>&1 &`) and fetch the files afterwards: the guest may not answer SSH while its load threads run (see the first result below).

`python bench/rt_latency/report.py idle.ndjson busy.ndjson` prints the result as a table; `--check <folder>` also checks that both matrices are complete.

## How to read the result

- **Guest load has little effect, but host load has a large one:** this means QNX's scheduling holds, and the overruns in the registered runs come from the VM sharing the host CPU. That's the expected result, and it's the claim the judge-facing material should make.
- **Guest load has a large effect:** this means the benchmark priority or the VM's CPU allocation needs checking (`pidin info`, VirtualBox CPU count) before any claim is made.
- On real hardware (for example a Raspberry Pi 4 running QNX 8.0), the same binary built for `gcc_ntoaarch64le` gives the target figures with no hypervisor involved.

Record the result under `results/rt-latency/` with the uname, `pidin info` output and the host state, and keep any surprising run.

## First result: the policy development guest, 2026-12-07 (demonstration, not registered)

[results/rt-latency/dev-guest-20261207](../../results/rt-latency/dev-guest-20261207/README.md) holds both matrices. Neither expected outcome above describes it:

- **Host load has little effect on the timer.** Without guest load the wake latency p99 is 37–43 ms on an idle host and 24–25 ms on a fully busy one; the maxima are 51–57 ms and 65–69 ms. The outliers are there in both.
- **Guest load stops the timer.** With load threads the timer thread waited up to 34.9 s, and VirtualBox logged the guest's virtual time standing still. This is the virtual machine, not QNX's scheduler: the same thread's `MsgSend` round trip kept a median of 1.0–1.8 µs.
- **The first attempt left the guest unreachable** until it was powered off. The benchmark then got its wall-time bound and the load threads' own time limit.

So no claim about QNX's timer scheduling can rest on this guest. VirtualBox runs it through the Windows Hypervisor Platform, because VT-x is not available to it on this host. The figures a target would give still need hardware or a hypervisor that delivers timer interrupts to a busy CPU.
