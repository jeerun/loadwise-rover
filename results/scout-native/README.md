# Loaded fall and recovery with QNX issuing the commands

The two-wheel scout picks up the loose **4 g** specimen, carries it into the 320 mm aisle and is tipped backwards at 17.00 s, as in the [host-controlled study](../scout-combined/README.md). Here a native process on the QNX 8.0.0 x86_64 guest issues **every wheel torque and every lever reference**: 2,900 replies per trial, 11,600 in four trials. The unmodified host law ran beside it as a shadow on the same measurements. All 11,600 replies equal the shadow bit for bit, and each reply is the command that reached the joints. [Machine-readable audit](audit.json) · [Registration and amendment](plan.json)

| Policy and physics step | Settled on shell | Wheel catch | Upright hold complete | Specimen |
|---|---:|---:|---:|---|
| Levers, 1 ms | 17.57 s | 18.82 s | 20.91 s | Held by both fingers at the end |
| Levers, 2 ms | 17.55 s | 18.80 s | 20.87 s | First floor contact at 17.716 s |
| Wheels only, 1 ms | 17.57 s | — | — | Held while overturned |
| Wheels only, 2 ms | 17.55 s | — | — | First floor contact at 18.248 s |

Both lever trials recovered. Both wheel-only trials stayed on the floor. The specimen was kept at 1 ms and dropped at 2 ms. That is the pattern of the host-controlled study. The four recordings are in this folder. The [replay page](../../submission/Scout-QNX.html) now shows the later runs with guided hands.

## What QNX owns

| Owner | Work on each 10 ms control tick |
|---|---|
| QNX governor process | Balance torque for both wheels, fall and rest detection, lever hinge reference, wheel-catch decision, upright dwell |
| Gazebo host | Physics, measured poses and rates, the registered travel and hand schedule, six hand servos, the hinge servo at each physics step, the disturbance, contact recording |

The host sends one `LWSCOUT1` line with thirteen measurements and waits. Gazebo does not advance and no torque is applied until the guest has answered with one `LWSCMD1` line. Each double crosses the wire as its IEEE-754 bit pattern, so neither side converts decimals. [Law and wire format](../../include/loadwise/scout_balance.hpp) · [Service](../../runtime/scout_balance.cpp)

On the guest the executable forks. The **intake** owns standard input and output. It passes each validated sample to the **governor** with `MsgSend` on a channel created by `ChannelCreate(_NTO_CHF_FIXED_PRIORITY)` and bounds the wait at 100 ms with `TimerTimeout`. The governor receives with `MsgReceive`, runs the law, answers with `MsgReply` and checks on its intake through a one-second receive timeout and `waitpid`. Both run under `SCHED_RR`, the governor one priority above the intake. If the governor stays silent, the intake prints a zero-torque `LWSFAIL1` line and stops.

## Checks on the guest before every trial

Each trial uploaded the executable to a fresh guest directory, read it back and matched SHA-256 `ec25da61…` against the q++ build. It then ran three fixtures on the guest.

| Fixture | Result in all four trials |
|---|---|
| Synthetic fall through every phase, both policies | 440 replies equal the Python reference bit for bit |
| Malformed streams: wrong order, repeated tick, NaN, wrong length, stray bytes | 21 of 21 rejected with `LWSERR1` |
| Governor stalled for 400 ms on tick 3 | `ETIMEDOUT` after 100 to 109 ms, then a zero-torque line and exit code 3 |

## Is the motion the same as under host control?

A host-controlled repeat of each configuration ran in the same session. The audit reports the first control tick at which any link pose differs.

| Configuration | QNX-controlled | Same-session host repeat | Archived host run | Link poses |
|---|---|---|---|---|
| Levers, 1 ms | Upright 20.91 s, held | Upright 20.91 s, held | Upright 20.91 s, held | QNX and host repeat identical on all 2,900 ticks. Both differ from the archive from tick 1, by at most 1.2 × 10⁻⁸ in any pose component |
| Levers, 2 ms | Upright 20.87 s, floor 17.716 s | Upright 20.87 s, floor 17.826 s | Upright 20.81 s, floor 19.248 s | QNX identical to the archive through tick 356, then a 4.7 × 10⁻¹³ m difference. The host repeat differs from tick 2 |
| Wheels, 1 ms | Down, held | Down, held | Down, held | QNX and host repeat identical on all 2,900 ticks |
| Wheels, 2 ms | Down, floor 18.248 s | Down, floor 17.826 s | Down, floor 18.248 s | QNX identical to the archive on all 2,900 ticks. The host repeat differs from tick 2 |

In three of the four configurations the QNX-controlled run matches a host-controlled run in every recorded link pose for the whole 29 s. Host-controlled runs also differ from each other at the last bit, from as early as the first or second tick. The fall then amplifies that difference at 2 ms, where the time of the specimen's first floor contact ranged from 17.716 s to 19.248 s across three runs. These recordings do not attribute any difference to the controller's location. One run per cell cannot establish a grip or recovery rate.

## Timing, by clock

| Clock | Measurement | Range over the four trials |
|---|---|---|
| Host monotonic, across SSH | Request to reply, median | 1.07 to 1.15 ms |
| Host monotonic, across SSH | Request to reply, maximum | 2.46 to 2.91 ms |
| Guest `ClockCycles` | `MsgSend` to reply, mean | 38.9 to 42.1 µs |
| Guest `ClockCycles` | `MsgSend` to reply, minimum and maximum | 3.4 µs and 0.45 ms |

The transport is lockstep. Simulated time waits for the guest, so these runs make no real-time claim. They show which machine computed each command and what the exchange cost on this virtual machine.

## Read or reproduce

The first two commands need only Python 3.12 or newer and a C++17 compiler. They build the same source for the host, replay all 11,600 recorded requests through it and require every reply to equal the guest's. They also rebuild each request from the recorded measurements, compare each reply with the Python reference and apply the pose and contact audit of the host-controlled study.

```powershell
.venv/Scripts/python.exe runtime/build_scout.py
.venv/Scripts/python.exe runtime/check_scout_qnx.py --check
```

A new native trial needs the QNX SDP, the owner's running guest and the Gazebo environment. Use PowerShell so that Windows OpenSSH is the client.

```bat
call "%USERPROFILE%\qnx800\qnxsdp-env.bat"
.venv\Scripts\python.exe runtime\build_scout.py --qnx-target gcc_ntox86_64
```

```powershell
& "$env:LOCALAPPDATA/pixi/bin/pixi.exe" run --locked --manifest-path "$env:LOCALAPPDATA/LoadWise/gazebo-harmonic/pixi.toml" python runtime/scout_qnx.py --owner-config ACTUAL_OWNER_CONFIG --mode lever --step .001 --out build/scout-native-new-01
```

Each trial folder holds `native.json`, the request and reply journal `exchange.jsonl.gz` and a `motion` folder with the SDF, link geometry, raw solver packets, 100 Hz control records and 25 Hz frames. The four host repeats keep their control journal, named-contact summary, receipts and the audit computed when they ended. Their raw solver packets were not kept. [Exact producer sources](sources/) are archived for later edits.

## Scope

These runs used Windows x64, Gazebo Sim 8 / DART, QNX SDP q++ / GCC 12.2.0 and one VirtualBox guest. Registration preceded the first trial at 19:28 UTC on November 23, 2026. The host repeats and the first-difference comparison were added after the first native trial and before the other three. No trial was discarded. The [single page](../../submission/LoadWise-Rover.html) opens its scout tab on these four recordings. The archived host-controlled runs are that tab's second view. Hardware, a real-time transport for the scout and a second machine remain untested. The same governor later gained a status device, a system log and a timer-released period. [Service and interference series](../scout-interference/README.md)
