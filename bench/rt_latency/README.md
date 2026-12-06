# rt_latency: QNX timer and message-passing latency, separate from the simulator

The registered LWFC study records timer overruns on the QNX guest (cell 20 ms timers: p95 up to 44.70 ms, 5,018 overruns in 609,373 releases) and attributes them to the VirtualBox host, which also runs the plant. Its limits section says the guest "was never run alone on an idle host" and that per-message guest latency "was not measured". This benchmark fills that gap. It measures only QNX's timer wake-up and `MsgSend` round trip, with nothing else of LWFC running.

## What it measures

| Figure | How |
| --- | --- |
| `timer.wake_latency` | A `SCHED_FIFO` thread sleeps to absolute deadlines (`clock_nanosleep`, `TIMER_ABSTIME`) and records how late it woke. `overruns` counts wakes more than one period late. |
| `ipc.msgsend_round_trip` | `MsgSend` of a 64-byte message to a server thread on its own channel and back, the same mechanism `lwfc_gw` uses to reach `lwfc_traffic` and the cells. QNX only. |
| `load_threads` | Normal-priority busy threads running at the same time. If QNX's priority scheduling works, the real-time thread's figures barely change. |
| `clock_period_ns` | The QNX clock tick. Timer wake latency can't be finer than this. |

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

Each run covers 0, 2 and 4 load threads at 1 ms and 20 ms periods (6 conditions × 30 s by default).

## How to read the result

- **Guest load has little effect, but host load has a large one:** this means QNX's scheduling holds, and the overruns in the registered runs come from the VM sharing the host CPU. That's the expected result, and it's the claim the judge-facing material should make.
- **Guest load has a large effect:** this means the benchmark priority or the VM's CPU allocation needs checking (`pidin info`, VirtualBox CPU count) before any claim is made.
- On real hardware (for example a Raspberry Pi 4 running QNX 8.0), the same binary built for `gcc_ntoaarch64le` gives the target figures with no hypervisor involved.

Record the result under `results/rt-latency/` with the uname, `pidin info` output and the host state, and keep any surprising run.
