# LWFC: the Transfer Court factory controlled through QNX 8.0 (draft study)

> **Draft, not yet registered.** [`plan.json`](plan.json) has `registered_utc` null. Every guest run so far is a development pilot, and none of them is a registered result. This page becomes the study's report once the plan is registered and the registered runs have been made; until then, the planned runs below are a plan, not results.

LoadWise Factory Control (LWFC) runs the whole Transfer Court factory from one supervised QNX process set. The factory survey ([`site.json`](../endurance-v2/square-dispatch/site.json)) has 27 nodes, 32 aisle edges and 6 stations. Five vehicles (carriers CV1 and CV2, forklifts FL1 and FL2, and the scout SC1) and three pieces of equipment run on it: the Shipping F door `door_f` on gate edge `ef_gate`, the West lift `lift_w` at the storage station, and the Production B conveyor `conveyor_b`. QNX grants every motion and handling permission: it assigns orders, routes vehicles, leases aisle zones, sequences the door, lift and conveyor, and stops the fleet on ESTOP. The host only moves a kinematic plant while those leases last.

| What | Runs where | Label used everywhere |
| --- | --- | --- |
| `lwfc_super`, `lwfc_traffic`, three `lwfc_cell`, `lwfc_gw`, `lwfc_statusd` | QNX 8.0.0 guest (VirtualBox virtual machine) | QNX-native execution, guest `CLOCK_MONOTONIC` |
| Vehicles, door, lift and conveyor (`runtime/lwfc/plant.py`) | Windows host, real time | Host kinematic plant: a host model, not physics |
| Runner and independent checker (`run_shift.py`, `check_lwfc.py`) | Windows host | Host-side records; the controller's own verdicts are never used |
| `lwfc_host` | Host only | Host stand-in, for CI and development, never QNX evidence |
| Core and process-logic tests | Host only, simulated time | Host tests, not QNX evidence |

The cell laws are discrete factory-level interlocks. They do not replace or change the Gazebo-validated continuous laws of the door, berth and handoff studies.

## How it is built

- **Portable core** ([`include/lwfc/`](../../include/lwfc/)): C++17 headers with no OS calls. They hold the site model generated from the survey, route admission identical to the archived square-dispatch judge, the traffic manager (orders, assignment, zone leases, corridors, interlocks, ESTOP), the three cell laws, the LWFC1 UDP protocol and a write-ahead journal with replay. Every call takes time as an integer millisecond argument on one clock that the caller supplies.
- **QNX process set** ([`runtime/lwfc/`](../../runtime/lwfc/README.md)), cross-compiled with the QNX SDP 8.0 `q++` (gcc 12.2.0):
  - `lwfc_super` (SCHED_RR 30) starts the others with `posix_spawn` at explicit SCHED_RR priorities: `lwfc_traffic` 22, the door and lift cells 20, the conveyor cell 18 and `lwfc_gw` 15. `lwfc_statusd` runs at the base priority 10. `lwfc_super` learns of each death from a `procmgr_event_notify(PROCMGR_EVENT_PROCESS_DEATH)` pulse and respawns with a 0.5, 1 and 2 s back-off. It latches OUT_OF_SERVICE after 3 deaths in 60 s.
  - `lwfc_traffic` and the cells attach names with `name_attach` on channels with `_NTO_CHF_FIXED_PRIORITY`, and tick on `SIGEV_PULSE` timers (50 ms and 20 ms).
  - Requests between the processes use `MsgSend` bounded by `TimerTimeout` (10 ms for the gateway and the cells). `lwfc_traffic` and the cells accept a request only from the pid that `lwfc_super`'s roster names for that role, so an impostor is refused.
  - `lwfc_gw` is the only networked process.
  - `lwfc_statusd` is a resource manager for `/dev/lwfc/fleet`, `cells` and `orders` (read) and `/dev/lwfc/control` (write: ORDER, CLOSE, OPEN, ESTOP, RESUME).
  - The processes lock their abilities with `procmgr_ability`, log to slog2 and keep `ClockCycles` period statistics. `lwfc_traffic` calls `fdatasync()` on its journal.
- **Host side**: the kinematic plant, the shift runner (deploys the ELFs to `/tmp/lwfc-<run>/` and compares their digests after the round trip, drives the shift, injects the faults by process name, fetches the journal, slog2 and `pidin` snapshots) and the checker. The checker recomputes geometry from the survey, checks leases, permits, interlocks, separation, orders and the fault expectations from host-side records, and replays every journal bit for bit through a host build of the same core.

## How it is tested

Without the guest (any role, any host with Python 3.12 and a C++17 compiler):

```sh
python runtime/lwfc/gen_model.py --check                      # the generated site model matches the survey
python runtime/lwfc/build_lwfc.py --host                      # core and process-logic tests, the host stand-in, build/lwfc-host/build.json
python -m unittest discover -s tests -p "test_lwfc_*.py"      # protocol contract, slog2 filter, a stand-in shift checked end to end
(cd results/lwfc/pilots && sha256sum --check SHA256SUMS)      # the retained guest outputs are intact
python runtime/lwfc/build_lwfc.py --replay-core results/lwfc/replay-cores/68bddd6   # replay tool for the core the build-D pilots ran
python -m scripts.recheck_lwfc_pilots --host-build build/lwfc-host-68bddd6 dev-504ed3 --negative dev-504ed3   # re-check a copy; tampered copies must fail
python results/lwfc/vobs_rounding.py results/lwfc/pilots/dev-08da4e      # the guest strtod rounding count, from the retained files
```

The host tests replay all 186 archived square-dispatch replies bit for bit. They run random order streams and fault scenarios against the invariants on simulated time. The local CI run of `release/rc1` at 919b752 (the same LWFC sources as 68bddd6) passed 6,342 of 6,342 core checks and 203 of 203 process-logic checks; later results are in [status](../../docs/STATUS.md). CI runs the same commands. The `core` job runs on every pull request. The `evidence` job re-checks copies of the eleven build-D pilots and recounts the dev-08da4e figure; it runs on main, tags, dispatch, the nightly run and the `release/` landing pull request.

On the guest, `run_shift.py --owner-config <operator-local.json>` makes a run. The single guest session owner runs it, never CI. [`runtime/lwfc/README.md`](../../runtime/lwfc/README.md) gives the process table, the wire protocol, every rule and record type, and the guest bring-up steps.

## Pilots so far (2026-11-28, development runs)

32 pilots ran on the guest in two rounds. 31 kept raw output, byte for byte under [`pilots/`](pilots/), 380 files listed in [`pilots/SHA256SUMS`](pilots/SHA256SUMS). The full index, with builds, figures, host load and known defects, is [`pilots/README.md`](pilots/README.md). Each pilot is also listed in [`plan.json`](plan.json) under `pilots`.

**First round: lwfc/integrated builds A, B, C and X.** It brought the process set up and found three problems.

| Pilots | What ran | How it ended |
| --- | --- | --- |
| [dev-b8c4bd](pilots/dev-b8c4bd/), [dev-1b3440](pilots/dev-1b3440/), [dev-0bc9d1](pilots/dev-0bc9d1/), [dev-288898](pilots/dev-288898/), [dev-f6d124](pilots/dev-f6d124/) | Bring-up and process drills: kills, SIGSTOP, OUT_OF_SERVICE and reset, an impostor `lwfc_traffic`, journal recovery | Recorded in `bringup.txt`, not checker-verified. Respawn DEATH to READY 524 to 656 ms on the guest clock; the impostor was refused by every client |
| [dev-08da4e](pilots/dev-08da4e/) | Smoke shift | **FAIL**: the guest's `strtod` is not correctly rounded (215 of 6020 VOBS values one ULP off); fixed with an exact decimal parser |
| dev-41bfe8 | strtod probe | No output retained; repeated as dev-2021d3 |
| [dev-6eeb07](pilots/dev-6eeb07/) | Smoke shift after the fix | PASS |
| [dev-4263ad](pilots/dev-4263ad/) | shift-a, 600 s | The first check failed on replay provenance and was overwritten; the retained re-check, made with the fixed checker, is PASS |
| [dev-250790](pilots/dev-250790/), [dev-75d368](pilots/dev-75d368/), [dev-00f4f4](pilots/dev-00f4f4/) | Three fault cases of the first matrix | **FAIL**: two on a door crossing count the checker had copied from the base shift, one on a rest time that assumed the gateway stays down; the matrix was revised (reasons in [`faults.json`](faults.json) `revisions`) |
| [dev-f416ec](pilots/dev-f416ec/), [dev-26c65d](pilots/dev-26c65d/), [dev-0ff092](pilots/dev-0ff092/), [dev-29f6b8](pilots/dev-29f6b8/) | Four fault cases of the first matrix | PASS under the first matrix only |
| [dev-8c7c2c](pilots/dev-8c7c2c/), [dev-cd0d24](pilots/dev-cd0d24/), [dev-b377bf](pilots/dev-b377bf/), [dev-d51002](pilots/dev-d51002/) | Revised and new fault cases | PASS |

**Second round: build D, from `lwfc/hardened`.** It has the fixes for door and lift travel completion, a breach into a granted lease, and a wait-for cycle after a restart.

| Pilots | What ran | How it ended |
| --- | --- | --- |
| [dev-07494b](pilots/dev-07494b/) | Smoke shift | PASS |
| [dev-bc77ed](pilots/dev-bc77ed/), [dev-504ed3](pilots/dev-504ed3/) | shift-a, 600 s, twice | PASS: 12 of 12 orders; 30,000 replies compared with the journal, 0 mismatched; replay MATCH; fleet at rest 696 ms after the ESTOP was sent |
| [dev-7fb9be](pilots/dev-7fb9be/), [dev-dbbb17](pilots/dev-dbbb17/), [dev-7100f3](pilots/dev-7100f3/), [dev-f19abd](pilots/dev-f19abd/), [dev-40970c](pilots/dev-40970c/), [dev-2fef27](pilots/dev-2fef27/), [dev-d91144](pilots/dev-d91144/), [dev-a98d7a](pilots/dev-a98d7a/) | All eight draft fault cases | PASS |
| [dev-2021d3](pilots/dev-2021d3/) | strtod probe and `df -k /tmp` | 8384 of 60001 inputs differ from the correctly rounded value on the guest, 0 on the build host |

None of these is a registered result. The build-D pilots show that the hardened build runs the draft shift-a and the whole draft fault matrix on the guest. They do not exercise its three fixes, which are host-test regressions only. The host was never kept idle, so the timer figures of the pilots, including the second round's extra jitter, cannot be attributed to the controller or the guest ([host load](pilots/README.md#host-load)).

## What the registered runs will measure

The orchestrator registers the plan by setting `registered_utc`. Then the single guest session owner makes the runs in [`plan.json`](plan.json) `runs`, without `--pilot`, and their outputs go to `results/lwfc/<run>/`. The checker fails any run whose shift or fault file differs from the bytes `plan.json` binds, and any run that is shorter than its shift.

**shift-a** ([`shift-a.json`](shift-a.json), 600 s, host time after the plant's shift start):

- 12 orders across all five vehicles, all done.
- At least 3 door_f crossings, 2 conveyor_b pickups, 2 lift_w deliveries and 2 lift raises.
- All 16 operator lines accepted, written into `/dev/lwfc/control` from a guest shell.
- An aisle closure at 81 s: no vehicle enters it later than 500 ms after the CLOSE is accepted.
- An ESTOP at 131 s, then RESUME: the fleet is stationary within 1,500 ms.
- The invariants: no lease overlap, no advance without a valid GO, the door, lift and conveyor interlocks, and disc separation (the gap stays at or above −0.10 m).
- Every journal record reproduced bit for bit by the host build of the core.

**Eight fault cases** ([`faults.json`](faults.json) on [`shift-f.json`](shift-f.json), 180 s each, 4 orders, the same invariants and replay):

| Case | Fault | Measured |
| --- | --- | --- |
| door-cell-kill | `kill -9` of `lwfc_cell door_f` during a crossing request | door commands resume within 3,000 ms |
| door-cell-kill-gate | the same with a vehicle on the gate edge | door commands resume within 3,000 ms; the crossing completes |
| traffic-stop | SIGSTOP of `lwfc_traffic` for 2 s | fleet stationary within 1,500 ms; motion again within 10,000 ms |
| traffic-kill | `kill -9` of `lwfc_traffic` | fleet stationary within 2,500 ms; journal recovery by a second incarnation; motion again within 15,000 ms |
| gw-kill | `kill -9` of `lwfc_gw` | every host lease expires within 500 ms with no reply; re-paired within 5,000 ms; motion again within 15,000 ms |
| stale-vobs | the host stops reporting FL1 for 1 s | FL1 stationary within 1,000 ms; no other vehicle held as stale |
| door-obstruction | an obstruction while the door closes | the door reopens within 400 ms and closes no sooner than 2,900 ms after the obstruction clears |
| forged | forged frames from a second socket | 0 replies to them |

Each run keeps the runner receipt, the shift and fault copies, the plant and frame logs, the guest journal, slog2, `pidin` and `/dev/lwfc` snapshots, `lwfc_super` output with period statistics, the deployment digests and `check.json`. Guest `CLOCK_MONOTONIC`, host monotonic time and simulated time are kept apart and never subtracted from one another.

Before the registered runs, record host load and `pidin info` (CPU count and memory). Neither is recorded by the runner today, and no pilot recorded them.

## Limits of a VirtualBox guest

- **Timing is not hard real time.** The guest is a QNX 8.0.0 virtual machine with 2 virtual CPUs and 1024 MiB under VirtualBox 7.2.22 on a Windows workstation ([setup](../../docs/QNX_VM_WINDOWS.md); the pilots did not record this configuration). The hypervisor runs the virtual CPUs as host threads, so the guest's timer pulses and SCHED_RR priorities order work only inside the guest. Host load, including the plant and checker on the same machine, can delay any guest period. The pilots saw this: up to 61 cell timer overruns in about 30,000 periods and a traffic period maximum of 64.5 ms, on a host that was not idle. Period statistics measure this guest on this host, not a QNX target.
- **The network is virtual.** The plant and `lwfc_gw` talk UDP over a VirtualBox host-only adapter. A lost or late reply lets the host lease (`valid_ms`) run out, and the vehicle brakes. The measured latencies say nothing about a factory network.
- **There is no hardware.** No sensor, actuator, safety relay or fieldbus is connected. The door, lift and conveyor are kinematic host models, and the vehicles follow their polylines without physics.
- **One machine, one session.** One guest runs one shift at a time. Results show that the QNX process set controls this simulated factory under the recorded faults. They do not show hardware safety, certification or performance on a deployed target.

## Corrections pending in runtime/lwfc/README.md

The LWFC design README belongs to the LWFC owner and is being revised separately. Until it is updated, this page and [`pilots/README.md`](pilots/README.md) take precedence over the statements below, which say more than the retained outputs show.

| Where in `runtime/lwfc/README.md` | It says | What the retained outputs support |
| --- | --- | --- |
| Status table, row "QNX processes `lwfc_super`, …" | "bring-up, process drills, the smoke shift, shift-a and every fault case passed the checker there, and the lwfc/hardened build passed the smoke shift, shift-a (twice) and all eight fault cases again" | Run on the QNX 8.0.0 guest as development pilots only. Bring-up and the process drills ran and are recorded in `bringup.txt` and `drill.txt`; they never went through the checker. In the first round the checker failed four retained runs: the smoke shift dev-08da4e (guest `strtod` rounding) and dev-250790, dev-75d368 and dev-00f4f4 (first fault matrix). It also failed dev-4263ad's first check (replay provenance), which was overwritten by a passing re-check. Four first-matrix passes were never checked against the revised matrix; the revised cases passed. The lwfc/hardened build passed the smoke shift, shift-a twice and all eight draft fault cases. No registered guest run exists yet |
| Status table, row "Request logic of the QNX processes …" | "including the registered shift through the split logic" | "including shift-a (a draft, to be registered) through the split logic" |
| What was built, shift list | "A registered 12-order shift with all five vehicles and all three cells" | "The 12-order shift-a (draft, to be registered) with all five vehicles and all three cells" |
| `test_lwfc_qnx.cpp` paragraph | "the registered 12-order shift through `tests/lwfc/split_core.hpp`" | "the 12-order shift-a through `tests/lwfc/split_core.hpp`" |
| Guest pilots, first line | "the QNX 8.0.0 VirtualBox guest (2 vCPU, 1 GB)" | "the QNX 8.0.0 guest (`uname`: QNX 8.0.0 x86pc); its VirtualBox configuration (2 virtual CPUs, 1024 MiB) is from `docs/QNX_VM_WINDOWS.md` and was not recorded by the pilots" |
| Guest pilots, "Found on the guest and fixed" | "8384 of the 60001 inputs 0.000..60.000 parse one ULP off on the guest … with the same probe ELF bytes" | "8384 of the 60001 inputs differ bitwise from the correctly rounded value on the guest (the printed examples are one ULP apart; the others were not measured), 0 on the build host; dev-2021d3 repeats the unretained dev-41bfe8 probe, whose ELF digest was not kept" |
| Guest pilots, second round | "Timer periods in dev-504ed3, with nothing else running on the host" | "Timer periods in dev-504ed3, while a kit build and its verification ran on the host throughout (host load not recorded; the comparison with dev-4263ad, which also overlapped other host jobs, is confounded)" |
| Guest pilots, second round, last sentence | "they show that the build runs the registered shift and the draft fault matrix on the guest" | "they show that the build runs the draft shift-a and the draft fault matrix on the guest" |
| Checker table, row `closure`, `estop`, … | "The registered shift and fault-case limits" | "The limits of the shift and fault case that `plan.json` binds" |

The host tests' labels "the registered 12-order shift" (`tests/lwfc/test_lwfc.cpp`) and `registered_shift()` (`tests/lwfc/test_lwfc_qnx.cpp`) mean the same draft shift-a.

## Files here

| File | What it is |
| --- | --- |
| [`plan.json`](plan.json) | Draft plan: digests of the shift and fault files, runs, evidence per run, the cell mapping, every pilot with its outcome, and what is not claimed |
| [`shift-a.json`](shift-a.json), [`shift-f.json`](shift-f.json) | Draft shifts, to be registered. The pilots ran earlier bytes that differed only in title and status (`plan.json` `superseded_draft_sha256`) |
| [`faults.json`](faults.json) | Draft fault matrix (revised once after the first pilots, with reasons) |
| [`pilots/`](pilots/README.md) | Raw guest pilot outputs, their index and `SHA256SUMS` |
| [`vobs_rounding.py`](vobs_rounding.py) | Recounts the one-ULP VOBS values of a retained run from its journal and wire |
