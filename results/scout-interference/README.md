# The scout governor as a QNX service, and what interference does to it

On the QNX guest the scout's balance governor is a service: two processes that decide, a resource manager that publishes the last decision at `/dev/loadwise/scout`, events in the system log and a timer that releases one control period every 10 ms. A registered series of **21 runs** replayed the 2,900 recorded requests of one [native trial](../scout-native/README.md) on the guest's own clock while something else interfered. All 55,197 replies equal the replies recorded in that trial. [Machine-readable audit](audit.json) · [Registration](plan.json) · [Target facts](target.json)

## The service on the target

| Process | Priority | Work |
|---|---|---|
| Intake, `scout_balance` | 9, round robin | Waits for the timer pulse of each period, validates one request and passes it on with `MsgSend`, bounded at 100 ms by `TimerTimeout` |
| Governor, `scout_balance` | 10, round robin | `MsgReceive`, the control law, `MsgReply`. After the reply it writes its status and logs phase changes |
| Status server, `scout_statusd` | That of its client | Resource manager for `/dev/loadwise/scout`. Runs as user 1000 |

This is what the target printed in the first run with status clients, quoted from its [raw record](runs/block1-clients-below/guest.txt.gz). The device and the thread list were read seven seconds into the run, the log after it. Runs of spaces are shortened in the log lines.

```text
$ ls -l /dev/loadwise/scout
nr--r--r--  1 root root 0 2026-11-23 23:52 /dev/loadwise/scout

$ pidin -p scout_statusd -F "%a %N %U %V"
     pid name                      uid        gid
48328729 scout_statusd            1000       1000

$ cat /dev/loadwise/scout
loadwise scout governor
state          governing
governor       process 48357407, intake 48369692
policy         levers
decisions      696
tick           696
phase          handling
sample time    6.960 s
pitch          -0.0314 rad
wheel torque   -0.000045 N m
lever hinge    +0.000000 rad
anchor         +0.000000 m
published      0.002465 s ago

$ pidin -F "%a %b %N %p %J %B" | grep scout_
48328729   1 scout_statusd        8r RECEIVE        1
48357402   1 scout_probe          8r READY
48357402   2 scout_probe          8r READY
48357402   3 scout_probe          8r READY
48357402   4 scout_probe          8r READY
48357407   1 scout_balance       10r RECEIVE        1
48369692   1 scout_balance        9r RECEIVE        1

$ slog2info -b loadwise_scout
Nov 23 23:52:18.412  loadwise_scout.48357407  events*  0  governor 48357407 ready: intake 48369692, reply timeout 100 ms
Nov 23 23:52:18.414  loadwise_scout.48369692  events*  0  intake 48369692 paces 2901 requests at 10000 us with a high-resolution timer
Nov 23 23:52:18.414  loadwise_scout.48357407  events  0  configured: levers, control period 10.0 ms
Nov 23 23:52:35.459  loadwise_scout.48357407  events  0  tick 1700: handling -> fall
Nov 23 23:52:36.029  loadwise_scout.48357407  events  0  tick 1757: fall -> deploy
Nov 23 23:52:37.279  loadwise_scout.48357407  events  0  tick 1882: deploy -> wheel_catch
Nov 23 23:52:39.369  loadwise_scout.48357407  events  0  tick 2091: wheel_catch -> recovered
Nov 23 23:52:47.471  loadwise_scout.48357407  events  0  governor 48357407 finished after 2900 decisions
```

A program asks with `devctl(fd, DCMD_LOADWISE_SCOUT_STATUS, …)` and receives one binary report. [Status block and report](../../include/loadwise/scout_status.hpp) · [Resource manager](../../runtime/scout_statusd.cpp) · [Governor and intake](../../runtime/scout_balance.cpp)

**The governor never waits for an observer.** It writes its status after it has replied: two stores to a sequence counter and one copy, with no kernel call. The status server maps that block read-only and never sends a message to the governor. A reader that meets a write in progress copies again and can prove with a seal that its copy is whole. The server's thread serves each request at the priority of the client that sent it, and it gives up root once its path is attached.

## What was run

Each run starts the status server, applies one condition and runs `scout_balance --period-us 10000`. The intake reads all input before the first period. Every release then has its own absolute time on `CLOCK_MONOTONIC`. For each tick the guest records how late the intake woke, how long `MsgSend` took to return with the reply and when the command line was ready. The series ran three blocks of seven conditions from 23:51 UTC on November 23, 2026 to 00:02 UTC on November 24. The plan was registered at 23:50 UTC and committed first.

| Condition | What interferes |
|---|---|
| quiet | Nothing. High-resolution timer: a tolerance of 1 µs set with `TIMER_TOLERANCE` before the timer is armed |
| tick-timer | Nothing. Ordinary timer, which expires on the 1 ms tick |
| clients-below | Four threads at priority 8 request the status with `devctl()` as fast as they can |
| clients-equal | The same four clients at priority 9, the priority of the intake |
| observer-loss | Clients at priority 8. The status server receives `SIGKILL` ten seconds in and is started again five seconds later |
| governor-stall | The governor sleeps 400 ms on tick 1000, longer than the intake's 100 ms timeout |
| spin-below | Two threads at priority 8 spin in user code for five seconds |

## Results

Figures are the median of the three runs unless a list gives all three. A command overruns when it is not ready before the next release.

| Condition | Replies equal to the recording | Wake-up after release | `MsgSend` to reply, median and 99th | Command ready, median and 99th | Longest | Overruns in the three runs |
|---|---|---:|---:|---:|---:|---|
| quiet | 2,900 × 3 | 0.49 ms | 27 and 199 µs | 0.55 and 12.88 ms | 53.1 ms | 41, 38, 47 |
| tick-timer | 2,900 × 3 | 0.52 ms | 35 and 169 µs | 0.58 and 8.97 ms | 50.6 ms | 31, 21, 21 |
| clients-below | 2,900 × 3 | 0.30 ms | 23 and 100 µs | 0.34 and 0.73 ms | 1.6 ms | 0, 0, 0 |
| clients-equal | 2,900 × 3 | 0.31 ms | 18 and 126 µs | 0.35 and 0.72 ms | 5.4 ms | 0, 0, 0 |
| observer-loss | 2,900 × 3 | 0.29 ms | 10 and 112 µs | 0.33 and 2.78 ms | 45.4 ms | 12, 11, 14 |
| governor-stall | 999 × 3, then the fail-safe | 0.50 ms | 28 and 184 µs | 0.55 and 10.62 ms | 47.0 ms | 3, 12, 13 |
| spin-below | 2,900 × 3 | 0.70 ms | 23 and 197 µs | 0.75 ms and 4.70 s | 4.99 s | 515, 520, 523 |

**Decisions.** Every reply in every run equals the recorded reply for the same request, as text with doubles as bit patterns. Status publishing, logging, pacing, 59 million status reads, a killed status server and five seconds without interrupts changed none of them.

**Status clients.** The clients issued 20,485,319 reads at priority 8 and 20,880,561 at priority 9. No copy was torn. In 38 reads the server found the governor inside a write on all 64 attempts and said so. No command overran. The longest command took 1.58 ms with clients below the intake and 5.40 ms with clients at its priority. At the snapshot the server's thread ran at priority 8 and 9, the priority of its clients.

**Losing the status server.** Killing it removed `/dev/loadwise/scout`. The clients counted 25,729 refused opens and 12 failed requests, four per run, one for each client that was waiting for a reply. Five seconds later a new server attached the path and the clients read whole copies again. No decision changed. Between 11 and 14 commands per run overran, all of them while the device was absent. In those five seconds the clients sleep between attempts and the guest idles, as it does in the quiet runs.

**A silent governor.** On tick 1000 the governor did not answer. The intake's `MsgSend` returned `ETIMEDOUT` after 101, 103 and 103 ms. It printed `LWSFAIL1 1000 ETIMEDOUT 101 0000000000000000` in the first run, wrote `governor 49233947 silent for 101 ms at tick 1000: zero wheel torque issued` to the system log and exited with status 3. The 999 earlier replies equal the recording.

**Timer.** The high-resolution timer woke the intake a median 0.487, 0.493 and 0.516 ms after the release. The ordinary timer took 0.518, 0.523 and 0.563 ms. The gap is 30 to 50 µs. A pilot had shown 0.48 against 1.38 ms. That larger gap did not repeat.

## What the registered expectations say

| Expectation | Outcome |
|---|---|
| H1. Each reply equals the recorded reply, and every condition except the stall answers all 2,900 | Held in 21 of 21 runs |
| H2. The high-resolution timer wakes earlier at the median in all three blocks | Held, by 30 to 50 µs |
| H3. With clients below or at the intake's priority no command overruns, message passing stays below 1 ms at the 99th percentile and no copy is torn | Held in 6 of 6 runs |
| H4. The same with the status server killed and restarted | **Failed** for the overruns: 12, 11 and 14 commands overran while the device was absent. Message passing and the status copies met it |
| H5. The stall ends in `ETIMEDOUT` after 100 to 125 ms, zero wheel torque and exit status 3 | Held in 3 of 3 runs |
| H6. On this virtual machine the releases wait for the spin to end | Held: 499 of the 500 or 501 releases during each spin overran |

## What the virtual machine adds

The target is a VirtualBox guest. Its log shows that VirtualBox could not use VT-x and fell back to the Windows Hypervisor Platform. Two effects of that are in every number above.

**An idle guest wakes late.** In the quiet runs 38 to 47 of 2,900 commands overran and the longest took 53 ms. With clients keeping both processors busy none overran. The message-passing time, which no timer interrupt enters, stayed between 10 and 35 µs at the median in every condition.

**A spinning virtual processor received no interrupt.** With two priority 8 threads spinning in user code the intake at priority 9 was not released for 4.98 to 4.99 s. The kernel's clock threads have priority 254, so the clock interrupt did not arrive. In the pilots the same happened with one spinning thread for a new SSH command, and a priority 10 shell could not finish `sleep 1`. This row measures the virtual machine. It says nothing about how QNX schedules a busy processor, and a target whose processors keep receiving interrupts is needed for that. [Pilot records](pilot/)

## Run the service by hand

Build the three executables with the QNX SDP, write the replay input and copy the four files to an x86_64 target that runs QNX 8.0.

```bat
call "%USERPROFILE%\qnx800\qnxsdp-env.bat"
.venv\Scripts\python.exe runtime\build_scout.py --qnx-target gcc_ntox86_64
.venv\Scripts\python.exe runtime\check_scout_interference.py --session build\gcc_ntox86_64\session.txt
```

```sh
./scout_statusd -U 1000:1000 &
./scout_balance --period-us 10000 --high-resolution < session.txt > replay.txt &
cat /dev/loadwise/scout
./scout_probe status
slog2info -b loadwise_scout
slay scout_statusd
```

The replay continues after the last command, and `replay.txt` still holds 2,900 `LWSCMD1` lines.

## Read or reproduce

The first command needs only Python 3.12 or newer. It reparses the 21 raw guest records, recomputes every run summary and the audit and compares them with the stored files. Host CI runs it.

```powershell
.venv/Scripts/python.exe runtime/check_scout_interference.py --check
```

A new series needs the QNX SDP and the owner's running guest. It refuses to overwrite a stored run.

```powershell
.venv/Scripts/python.exe runtime/scout_interference.py --owner-config ACTUAL_OWNER_CONFIG --pilot clients-below
```

Each run folder holds `guest.txt.gz`, the unedited output of [the guest script](../../runtime/scout_interference.sh), `ticks.csv.gz` with the three times of every tick, and `run.json`.

## Scope

One virtual machine on one Windows workstation ran the series. The replay releases recorded requests and the physics does not respond to their timing, so no closed-loop or real-time bound is claimed. One recording was replayed: levers at the 1 ms physics step. Three runs per condition cannot establish a rate. Sixteen pilot replays and seven diagnostic runs shaped the apparatus before registration and are listed in the plan. Six pilot records are kept. No run of the series was discarded.

After a stall the status block counts the decision that the governor computed and could not deliver: it reads 1,000 where 999 commands left. The device is read-only. Starting the service while both processors spin was not studied. In a pilot it waited for the spin to end. Hardware and a second machine remain untested.

The series ran with the executables whose digests are in the audit. The sources later gained `-U`, `-p` and `poke` for the [boot image](../scout-boot/README.md). With those changes the guest fixtures passed again and the governor from the image answered the same 2,900 requests with the recorded replies.
