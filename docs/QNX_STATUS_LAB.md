# Read a balancing rover through a QNX device

Can a monitoring panel disappear for five seconds while a two-wheel rover's governor keeps answering? What happens when the governor itself goes silent? In this lab you will use two independent records from the same QNX guest to tell those failures apart: the observer's last snapshot and the intake's command stream.

## 1. Read one healthy run

From the repository root, use Python 3.12 or later. These commands work offline against the original QNX 8.0.0 x86_64 transcripts. On Windows PowerShell, use the project interpreter to avoid the Windows Store Python alias.

```powershell
.\.venv\Scripts\python.exe runtime/check_scout_interference.py --check
.\.venv\Scripts\python.exe runtime/check_scout_interference.py --inspect block1-clients-below
.\.venv\Scripts\python.exe runtime/check_scout_interference.py --inspect block1-observer-loss
.\.venv\Scripts\python.exe runtime/check_scout_interference.py --inspect block1-governor-stall
```

On Ubuntu the same reader uses only the Python standard library.

```sh
python3 runtime/check_scout_interference.py --check
python3 runtime/check_scout_interference.py --inspect block1-clients-below
python3 runtime/check_scout_interference.py --inspect block1-observer-loss
python3 runtime/check_scout_interference.py --inspect block1-governor-stall
```

`--check` recomputes all 21 runs. Each `--inspect` verifies the experiment label, the registered plan and the replay input. It checks the two captured file digests, rebuilds the tick table from the guest transcript and compares the emitted replies against the reference. It prints the original device, load and log sections plus a reply count. [Study design and raw records](../results/scout-interference/README.md)

Find `during` in the healthy run. The binary reader saw `tick=695`, `state=1` and `governor_running=1`. The following `cat` saw tick 696, pitch −0.0314 rad and wheel torque −0.000045 N·m. The two reads happened one control cycle apart. Under `after`, the device still serves tick 2900, but `governor_running=0`. That final value belongs in a stopped-state display. [Healthy transcript](../results/scout-interference/runs/block1-clients-below/guest.txt.gz)

## 2. Diagnose two different failures

For each fault, find who stopped, how many replies reached the intake, and whether an actuator stop was measured.

| Block 1 observation | Observer loss | Governor stall |
|---|---|---|
| Fault injected | Status server killed at 23:53:41 guest time and restarted at 23:53:46 | Governor held tick 1000 for 400 ms after receiving the request |
| Evidence from readers | 8,536 failed opens and 4 failed reads | Last status shows 1,000 decisions and +0.000047 N·m |
| Evidence from the intake | 2,900 of 2,900 normal replies matched, exit 0 | 999 normal replies matched, then `LWSFAIL1 1000 ETIMEDOUT 101 0000000000000000`, exit 3 |

Killing the observer interrupted diagnostics. The governor kept answering, although 12 commands missed their next 10 ms release in this run. Stalling the governor triggered the intake's 100 ms timeout. The final 16 zeroes encode the replacement wheel-torque request. The governor later published its computed decision for tick 1000 after the intake had already timed out. Counting device snapshots as applied commands would give the wrong answer. [Observer-loss transcript](../results/scout-interference/runs/block1-observer-loss/guest.txt.gz) · [Governor-stall transcript](../results/scout-interference/runs/block1-governor-stall/guest.txt.gz)

These trials replay recorded inputs on a timer. To see an actuator actually brake, inspect the separate four-wheel producer-loss run. Gazebo physics kept advancing, the host command lease expired 77.23 ms after the stop request to the QNX producer, and finite wheel effort stopped the rover before it completed the route. [Cargo mission and trace reference](../results/qnx_curved/raised_offset_adaptive_producer-loss/mission.json)

## 3. Inspect the native interface

The scout governor handles control messages with `MsgReceive` and `MsgReply` and publishes its latest decision in shared memory. The separate `scout_statusd` resource manager maps that memory read-only and attaches `/dev/loadwise/scout` with mode 0444. The registered study started it with `-U 1000:1000` and captured its effective identity with `pidin`. Attaching a pathname requires the appropriate QNX path-space ability. [Governor](../runtime/scout_balance.cpp) · [Resource manager](../runtime/scout_statusd.cpp) · [QNX 8 resmgr_attach reference, consulted November 24, 2026](https://qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/r/resmgr_attach.html)

`read()` returns text. A native program opens the same path read-only and calls `devctl(DCMD_LOADWISE_SCOUT_STATUS)` for a target-local `StatusReport`. The service checks the `LWS1` marker and structure size. State 0 means no valid publication, 1 means a consistent snapshot, and 2 means the reader exhausted its 64 attempts during a write. Inspect `state` before interpreting any fields. `sample_time_s` is the recorded simulation time. `age_ns` is elapsed time since publication measured on the guest. Neither is an actuator lease. [Binary schema](../include/loadwise/scout_status.hpp) · [Native reader](../runtime/scout_probe.cpp)

## 4. Repeat on an owner-operated target

On the dedicated scout boot image, the status service starts at boot. From a guest shell the owner can run these read-only commands. In the recorded first session the text read returned `no governor has published on this target`, the probe returned `state=0 governor_running=0`, and the log identified the image's observer as UID 730. While a replay runs, repeat the first two reads and watch the tick advance. [Boot transcript and image-specific permissions](../results/scout-boot/README.md)

```sh
cat /dev/loadwise/scout
scout_probe status
slog2info -b loadwise_status
```

To reproduce a fault in a dedicated study session, the QNX owner can run the following in the guest directory containing the compiled binaries, `session.txt` and the study script. Each invocation creates transient files in that directory and prints the run to standard output. Use a separate copy of the directory for each run and an idle study guest with the device path available. Capture the output from the owner session to retain the evidence.

```sh
sh ./scout_interference.sh observer-loss
sh ./scout_interference.sh governor-stall
```

The script starts its own observer, takes samples, applies the selected fault, records the intake exit code under `exit`, and stops its observer. PIDs and timings vary. Look for `killed` and `restarted` in the first transcript and `LWSFAIL1` in the second. The commands above produced the archived study. This lab's desktop checks reread those captures. [Target build and setup](../results/scout-interference/README.md#run-the-service-by-hand) · [Guest script](../runtime/scout_interference.sh)
