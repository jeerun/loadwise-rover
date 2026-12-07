# LWFC: the Transfer Court factory controlled through QNX 8.0 (registered study)

> **Registered study.** [`plan.json`](plan.json) was registered at **2026-12-01T12:02:11Z** (`registered_utc`), before the first registered run. It binds the two shifts, the fault matrix and the five QNX ELFs under test. Two registered batches ran on the QNX 8.0.0 guest that day. **Batch 2** (12:42–13:16Z) is the headline: **9 of 9 runs PASS** the independent checker. **Batch 1** (12:03–12:37Z) passed **8 of 9**. Its gw-kill run **FAILED** because the runner's 15.625 ms host clock gave the new gateway's first replies the same timestamp as its READY. That verdict stays FAIL as recorded, and it is reported wherever these results are cited. The guest is a VirtualBox virtual machine, the motion is a host kinematic model, and nothing here ran on hardware. Development pilots are listed in their own section and are never registered results.

LoadWise Factory Control (LWFC) runs the whole Transfer Court factory from one supervised QNX process set. The factory survey ([`site.json`](../endurance-v2/square-dispatch/site.json)) has 27 nodes, 32 aisle edges and 6 stations. Five vehicles (carriers CV1 and CV2, forklifts FL1 and FL2, and the scout SC1) and three pieces of equipment run on it: the Shipping F door `door_f` on gate edge `ef_gate`, the West lift `lift_w` at the storage station, and the Production B conveyor `conveyor_b`. QNX grants every motion and handling permission: it assigns orders, routes vehicles, leases aisle zones, sequences the door, lift and conveyor, and stops the fleet on ESTOP. The host only moves a kinematic plant while those leases last.

| What | Runs where | Label used everywhere |
| --- | --- | --- |
| `lwfc_super`, `lwfc_traffic`, three `lwfc_cell`, `lwfc_gw`, `lwfc_statusd` | QNX 8.0.0 guest (VirtualBox virtual machine) | QNX-native execution, guest `CLOCK_MONOTONIC` |
| Vehicles, door, lift and conveyor (`runtime/lwfc/plant.py`) | Windows host, real time | Host kinematic plant: a host model, not physics |
| Runner and independent checker (`run_shift.py`, `check_lwfc.py`) | Windows host | Host-side records; the controller's own verdicts are never used |
| `lwfc_host` | Host only | Host stand-in, for CI and development, never QNX evidence |
| Core and process-logic tests | Host only, simulated time | Host tests, not QNX evidence |

The cell laws are discrete factory-level interlocks. They do not replace or change the Gazebo-validated continuous laws of the door, berth and handoff studies.

## What was registered

The current [plan](plan.json) preserves the registration time, build, matrix decision and all bound digests. Two attribution fields describe the AI assistant by role and retain the recorded owner's authorization. The [public evidence index](public/evidence-index.json) gives separate SHA-256 values for each original file and its published representation. The original registration is available at [the registration commit](https://github.com/jeerun/loadwise-rover/blob/124f2543908fb58a22a5e1eadbd42d7c986eb468/results/lwfc/plan.json). Verify the offline edition with `python -m scripts.lwfc_public_sources --check`. Add `--originals` in a clone containing the indexed revision, or supply `--originals --original-zip PATH` with that revision's source archive.

- **When.** `registered_utc` is 2026-12-01T12:02:11Z. The smoke pilot of the build ran from 12:00:35 to 12:01:09Z, before registration ([below](#smoke-pilot-of-the-registered-build-2026-12-01)). The first registered run started at 12:03:05Z.
- **The files.** `registered_sha256` binds [`shift-a.json`](shift-a.json) (`5962d3c9…`), [`shift-f.json`](shift-f.json) (`82743377…`) and [`faults.json`](faults.json) (`e5b1c129…`). `shift-a.json`'s title and the `status` fields of both shift files still read "draft, to be registered", and those `status` fields still say `registered_utc` is null: their bytes are bound by digest and were frozen as they were. (`plan.json` `status` says this of both titles, but `shift-f.json`'s title does not contain the phrase.)
- **The build.** `registered_build` is `release/rc2` at `8a62ad5`, the liveness build with the fixes of its review, merged from `lwfc/liveness` `309903a`. It was built with `python runtime/lwfc/build_lwfc.py --qnx-target gcc_ntox86_64` inside the QNX SDP 8.0 environment (q++ / gcc 12.2.0, no warnings; two builds of the same sources gave identical ELFs; build receipt `1ad01f45…`). The ELF SHA-256 values are `lwfc_super` `2f550787…`, `lwfc_traffic` `57f3b89d…`, `lwfc_cell` `f5438faa…`, `lwfc_gw` `41a4bd6b…` and `lwfc_statusd` `3f35cff1…`.
- **The fault matrix.** Revision `341c647` was accepted by the AI integration assistant, acting on the owner's instruction of 2026-12-01 to proceed (`fault_matrix_revision`, `accepted_utc` 12:02:11Z). Its reasons are in `faults.json` `revisions`: the door-cell-kill text, the new door-cell-kill-gate case, the gw-kill lease-expiry measure, and fault runs no longer held to the base shift's crossing and pickup counts. The pilot failures that led to them stay recorded (dev-250790, dev-75d368, dev-00f4f4).
- **The runs and the pass rule.** shift-a (600 s) and the eight fault cases on shift-f (180 s each), made by the single guest session owner without `--pilot`. A run passes when `check_lwfc.py` reports PASS: every check in `check.json` ok and the runner status completed. The checker fails a registered run whose shift or fault file differs from the bound digests, that is shorter than its shift, that started before `registered_utc`, or that ran other ELFs.
- **Checked again from the run files for this report.** All 18 registered runs started after `registered_utc`. In each, the five ELF digests, local and after the guest round trip, equal `registered_build`, and the shift and fault digests equal the plan. Every `files_sha256` entry of `run.json` matches its file, and the SHA-256 of the fetched journal equals the one in `run.json`. The `evidence` CI job is now set up to check all of this again on copies of the 18 runs, where the checker's re-check must reproduce each recorded `check.json`; so far that step has run locally, not on GitHub ([how and the result](#how-it-is-tested)).

## Registered results

Two batches ran the same registered ELFs, shifts and fault matrix on the same guest. The runner differed only by commit `20e7fbd` (the host-clock record and check): `run_shift.py` LF SHA-256 `ba2dfae6…` in batch 1 and `5143e8be…` in batch 2 (`run.json` `sources_sha256_lf`). The checker was the same (`check_lwfc.py` `efb11df2…`). The host replay tool was a different build in each batch (`lwfc_host.exe` `9f899412…` in batch 1, `f64e3430…` in batch 2, `check.json` `replay.executable_sha256`), and its provenance check passed in all 18 runs.

**Over all 18 registered runs** (sums of the `check.json` files):

- 88 of 88 orders done.
- 0 violations of the lease, permit, deceleration, interlock (door_f, lift_w, conveyor_b) and separation checks.
- 203,665 wire replies compared with the guest journal, 0 mismatched.
- 402,383 journal lines replayed bit for bit by the host build of the core, 0 mismatches.
- The plant re-simulation matched 326,540 frames and 329,416 log records with no difference.
- No plant step was more than 20 ms late.

The minimum disc gap was 0.2742 m in shift-a (CV2 and FL2 at 222.4 s) and 0.0211 m in shift-f (CV1 and CV2), against a bound of −0.10 m. Batch 1 and batch 2 each completed 44 of 44 orders.

### Batch 2: 9 of 9 PASS (12:42–13:16Z, the headline)

The runner ran on CPython 3.14.5 with `QueryPerformanceCounter()`, resolution 1e-07 s, recorded in every `run.json` `host_clock`. The first 20,000 frame records of each run hold 20,000 distinct times. Measured values are on the host monotonic clock, with the registered limit in brackets. The respawn column is on the guest clock, and the two clocks are never subtracted from each other.

| Run | Case | Verdict | Orders | Measured on the host clock (limit) | Guest DEATH → READY | Journal lines, replay |
| --- | --- | --- | --- | --- | --- | --- |
| [shift-a-20261201t124203z](shift-a-20261201t124203z/) | shift-a, 600 s | PASS | 12 of 12, 5 vehicles | ESTOP: fleet at rest within 699.092 ms of sending the line (1,500); 16 of 16 operator lines accepted; 0 closure violations; door_f 3 crossings, conveyor_b 2 pickups and 1 drop, lift_w 2 deliveries and 2 raises | – | 59,025, MATCH |
| [shift-f-door-cell-kill-20261201t125210z](shift-f-door-cell-kill-20261201t125210z/) | door-cell-kill | PASS | 4 of 4 | door_f commands resumed, longest gap 700.358 ms (3,000) | 586 ms | 17,742, MATCH |
| [shift-f-door-cell-kill-gate-20261201t125515z](shift-f-door-cell-kill-gate-20261201t125515z/) | door-cell-kill-gate | PASS | 4 of 4 | door_f commands resumed, longest gap 701.466 ms (3,000); 2 door crossings (at least 1) | 601 ms | 17,752, MATCH |
| [shift-f-traffic-stop-20261201t125819z](shift-f-traffic-stop-20261201t125819z/) | traffic-stop | PASS | 4 of 4 | fleet at rest within 686.109 ms of the SIGSTOP (1,500); motion again 280.339 ms after SIGCONT (10,000) | – | 17,644, MATCH |
| [shift-f-traffic-kill-20261201t130124z](shift-f-traffic-kill-20261201t130124z/) | traffic-kill | PASS | 4 of 4 | fleet at rest within 1,088.008 ms of sending the kill (2,500); motion again 1,385.918 ms after the kill was acknowledged, 1,388.008 ms after it was sent (15,000); 2 journal incarnations (at least 2), 2,539 lines recovered | 585 ms | 17,724, MATCH for both incarnations |
| [shift-f-gw-kill-20261201t130428z](shift-f-gw-kill-20261201t130428z/) | gw-kill | PASS | 4 of 4 | every vehicle lease expired 291.584 ms after the kill was sent (the three cell leases by 291.773 ms), with 0 replies before the new READY (500); re-paired 610.725 ms after the send (5,000); motion again 888.696 ms after the kill was acknowledged, 890.099 ms after it was sent (15,000) | 584 ms | 17,699, MATCH |
| [shift-f-stale-vobs-20261201t130733z](shift-f-stale-vobs-20261201t130733z/) | stale-vobs | PASS | 4 of 4 | FL1 at rest within 400 ms of the start of its silence (1,000); 0 stale commands to other vehicles (0) | – | 17,814, MATCH |
| [shift-f-door-obstruction-20261201t131038z](shift-f-door-obstruction-20261201t131038z/) | door-obstruction | PASS | 4 of 4 | door_f OPEN command 82.117 ms after the obstruction (400), 0 CLOSE commands while obstructed; next CLOSE command 3,082.185 ms after it cleared (at least 2,900) | – | 17,830, MATCH |
| [shift-f-forged-20261201t131342z](shift-f-forged-20261201t131342z/) | forged | PASS | 4 of 4 | 7 forged frames: 0 replies (0), 0 second replies to a replayed sequence number, 0 datagrams on the forged socket | – | 17,843, MATCH |

Batch 2 totals: 101,830 wire replies compared, 0 mismatched; 201,073 journal lines replayed, 0 mismatches; 163,270 plant frames and 164,711 log records re-simulated without a difference. Fault runs are not held to the base shift's crossing and pickup counts (revision `341c647`), so their counts are reported, not judged, except that door-cell-kill-gate must cross the door at least once (2 crossings in each batch). door_f crossed 0 to 2 times, conveyor_b had 1 pickup, and lift_w had no deliveries.

### Batch 1: 8 of 9 PASS, gw-kill FAIL (12:03–12:37Z)

The runner ran on CPython 3.12.10. That version is stated in the message of commit `ab3e4a3`; no batch-1 file records it, and batch-1 `run.json` files have no `host_clock`. On Windows that version's `time.monotonic` is GetTickCount64, which advances in 15.625 ms steps. The frame logs show the steps: every frame time is a whole millisecond. The first 20,000 frame records of each run hold only 1,431 to 1,507 distinct times (shift-a: 1,483). Every gap between distinct times lies within 1 ms of a multiple of 15.625 ms. Every host figure of this batch is therefore only as fine as that tick.

| Run | Case | Verdict | Orders | Measured on the host clock, tick-quantized (limit) | Guest DEATH → READY | Journal lines, replay |
| --- | --- | --- | --- | --- | --- | --- |
| [shift-a-20261201t120305z](shift-a-20261201t120305z/) | shift-a, 600 s | PASS | 12 of 12, 5 vehicles | ESTOP: fleet at rest within 700.0 ms of sending the line (1,500); 16 of 16 operator lines accepted; 0 closure violations; the same handling counts as batch 2 | – | 59,237, MATCH |
| [shift-f-door-cell-kill-20261201t121312z](shift-f-door-cell-kill-20261201t121312z/) | door-cell-kill | PASS | 4 of 4 | door_f commands resumed, longest gap 594.0 ms (3,000) | 505 ms | 17,669, MATCH |
| [shift-f-door-cell-kill-gate-20261201t121616z](shift-f-door-cell-kill-gate-20261201t121616z/) | door-cell-kill-gate | PASS | 4 of 4 | longest gap 688.0 ms (3,000); 2 door crossings (at least 1) | 594 ms | 17,675, MATCH |
| [shift-f-traffic-stop-20261201t121921z](shift-f-traffic-stop-20261201t121921z/) | traffic-stop | PASS | 4 of 4 | fleet at rest within 694.0 ms (1,500); motion again 278.0 ms after SIGCONT (10,000) | – | 17,748, MATCH |
| [shift-f-traffic-kill-20261201t122225z](shift-f-traffic-kill-20261201t122225z/) | traffic-kill | PASS | 4 of 4 | fleet at rest within 1,084.0 ms (2,500); motion again 1,384.0 ms after the kill, which was sent and acknowledged in the same tick (15,000); 2 journal incarnations, 2,542 lines recovered | 593 ms | 17,779, MATCH for both incarnations |
| [shift-f-gw-kill-20261201t122530z](shift-f-gw-kill-20261201t122530z/) | gw-kill | **FAIL** | 4 of 4 | **`leases_expire_within_ms` 894.0 ms (500)**, with 5 replies counted between the kill and READY (see below); re-paired 594.0 ms after the kill (5,000); motion again 785.0 ms after it, sent and acknowledged in the same tick (15,000) | 582 ms | 17,865, MATCH |
| [shift-f-stale-vobs-20261201t122835z](shift-f-stale-vobs-20261201t122835z/) | stale-vobs | PASS | 4 of 4 | FL1 at rest within 400 ms (1,000); 0 stale commands to other vehicles | – | 17,795, MATCH |
| [shift-f-door-obstruction-20261201t123139z](shift-f-door-obstruction-20261201t123139z/) | door-obstruction | PASS | 4 of 4 | door_f OPEN command 80.0 ms after the obstruction (400), 0 CLOSE commands while obstructed; next CLOSE command 3,173.0 ms after it cleared (at least 2,900) | – | 17,801, MATCH |
| [shift-f-forged-20261201t123444z](shift-f-forged-20261201t123444z/) | forged | PASS | 4 of 4 | 7 forged frames: 0 replies, 0 second replies, 0 datagrams on the forged socket | – | 17,741, MATCH |

Batch 1 totals: 101,835 wire replies compared, 0 mismatched; 201,310 journal lines replayed, 0 mismatches; 163,270 plant frames and 164,705 log records re-simulated without a difference. The failed checks of gw-kill in its `check.json` are `checks.fault` and `checks.fault.expect.leases_expire_within_ms`.

#### Why batch-1 gw-kill failed: a tie of host clock ticks

All times here are on the host monotonic clock. They come from `frames.ndjson.gz`, `actions.ndjson` and `plant.ndjson.gz` of [shift-f-gw-kill-20261201t122530z](shift-f-gw-kill-20261201t122530z/).

1. The kill was sent at 25,015 ms after the shift start. The last replies before it arrived 15 ms earlier, in one tick: the last CCMD of each of the three cells and the last VCMD of every vehicle, each valid for 300 ms.
2. No reply arrived until the new `lwfc_gw` answered READY at +594 ms. The plant had sent HELLO after 600 ms without a reply (`plant.ndjson`, `silent_ms` 600.0), and in this batch the HELLO and READY fall in the same tick.
3. Five VCMD replies carry READY's tick timestamp. In the file's arrival order, all five came after READY.
4. The checker takes, for each vehicle, the last VCMD received at or before READY's timestamp. It therefore counted the five ties as replies before READY, extended every lease to +894 ms and failed the 500 ms limit.
5. By arrival order, every host lease ran out 285 ms after the kill. The plant log agrees: `lease_ms` is 0.0 at its t = 25,300 ms sample, and CV2, the only vehicle moving at the kill (1.15 m/s), is BRAKED at the next 100 ms sample (0.95 m/s).

The 285 ms is a recomputation resolved only to the 15–16 ms tick, not a verdict. **The verdict stays FAIL as recorded** (commit `ab3e4a3`). Since commit `20e7fbd` the runner records `run.json` `host_clock` (implementation, resolution, Python version). It refuses a guest run on a clock coarser than 1 ms unless `--allow-coarse-clock` is given for development. In batch 2 no reply shares READY's timestamp: the HELLO and READY were 0.414 ms apart, and both rules give 291.584 ms. In both batches the guest respawn of `lwfc_gw` (DEATH to READY 582 and 584 ms) is measured on the guest clock and is not compared with these host times.

### Why there are two batches

The repeat was decided after batch 1, because of its coarse host clock, and before any batch-2 result existed. That is recorded in the message of commit `ab3e4a3` ("the batch is repeated with a high-resolution clock"), dated 12:38:19Z by git: after batch 1's last run ended (12:37:47Z, `run.json` `finished_utc`) and before batch 2's first run started (12:42:03Z, `started_utc`). Commit `89d5fc9` (13:17:19Z, after batch 2 ended at 13:16:46Z) restates it. Commit times are git metadata; the run files cannot show when the decision was made. Batch 2 is the headline because its host clock resolves the measured latencies; batch 1 is kept as recorded, with its FAIL and its cause. Neither batch replaces the other: both are registered runs of the same plan.

## What each fault case demonstrated on QNX

Each statement is measured by the host checker from host-side records, or read from the guest's own output where marked. Counters that the controller reports about itself are labelled as such; the checker does not trust them.

- **Process supervision** (door-cell-kill, door-cell-kill-gate, traffic-kill, gw-kill). A `kill -9` of a cell, of `lwfc_traffic` or of `lwfc_gw` was answered by `lwfc_super`. It learns of each death from a `procmgr_event_notify(PROCMGR_EVENT_PROCESS_DEATH)` pulse and respawns after a 0.5 s back-off. On the guest clock (`controller/super.ndjson`), DEATH to SPAWN took 503–597 ms and DEATH to READY 505–601 ms across the eight kills; in batch 2 these were 577–597 ms and 584–601 ms. When the door cell was killed with a vehicle on the gate edge, the crossing still completed: 2 door_f crossings, with 0 door interlock violations, in both batches.
- **Journal recovery** (traffic-kill). The respawned `lwfc_traffic` recovered its write-ahead journal: 2,542 and 2,539 lines recovered, two BOOT records, two incarnations. Both incarnations replayed bit for bit on the host (17,779 and 17,724 lines compared, 0 mismatches). The fleet was at rest within 1,084.0 ms (batch 1) and 1,088.008 ms (batch 2) of sending the kill. Motion started again 1,384.0 ms after the kill (batch 1, sent and acknowledged in one tick) and 1,385.918 ms after its acknowledgement (batch 2; 1,388.008 ms after it was sent).
- **Lease expiry** (traffic-stop, gw-kill). With `lwfc_traffic` stopped for 2 s, the gateway's `MsgSend` to it timed out. In both batches its STOP line counts 20 timeouts and 82 frames skipped while it backed off; these are controller-reported counters. The plant's 300 ms leases ran out, and the fleet was at rest within 694.0 ms (batch 1) and 686.109 ms (batch 2). With `lwfc_gw` killed, no reply reached the host, and in batch 2 every vehicle lease expired 291.584 ms after the kill (the three cell leases by 291.773 ms; the checker's measure covers the vehicles' commands). `lwfc_traffic` and the cells kept running, so the gw-kill journals have one incarnation. The cells' STATE lines show each cell in FAULT (reason STALE_OBS, command HOLD) while the gateway was gone, and back in its sensed state after re-pairing.
- **Interlocks** (door-cell-kill-gate, door-obstruction, and every run). An obstruction while the door was closing made door_f command OPEN within 80.0 ms (batch 1) and 82.117 ms (batch 2), with 0 CLOSE commands while obstructed. The next CLOSE command came only 3,173.0 ms and 3,082.185 ms after the obstruction cleared. In all 18 runs the door_f, lift_w and conveyor_b interlock checks found 0 violations.
- **Forged senders** (forged). The plant sent 7 forged frames: a replayed sequence number, a VCMD in the wrong direction, an unknown run id, a field out of range, bad framing, and, from a second UDP socket, a HELLO followed by a VOBS. None got a reply, and no datagram reached the forged socket. The gateway's own drop counters (controller-reported) list one each of FOREIGN_SENDER, FRAMING, RANGE, SEQUENCE, UNKNOWN_RUN, UNPAIRED and WRONG_DIRECTION in both batches.
- **Stale observations** (stale-vobs). The host stopped reporting FL1 for 1 s. FL1 was at rest within 400 ms of the start of the silence in both batches. No other vehicle was held as stale (0 stale commands to the others).

Every fault run completed 4 of 4 orders in both batches, the failed batch-1 gw-kill run included.

## ESTOP, timers and message passing, by clock

The three clocks are kept apart throughout, and no figure subtracts times from different clocks.

### Host monotonic clock (Windows runner)

Batch 2 used `QueryPerformanceCounter()` (100 ns), recorded in `run.json` `host_clock`. Batch 1 used GetTickCount64 (15.625 ms steps): its runner was CPython 3.12.10, whose Windows `time.monotonic` is GetTickCount64. That version is stated in the message of commit `ab3e4a3`; no batch-1 file records it or the clock. The 2026-12-01 smoke pilot's frame times are quantized the same way (356 distinct among 4,869, all whole milliseconds, every gap within 0.875 ms of a multiple of 15.625 ms), but its clock and Python version are not recorded.

- **ESTOP** (shift-a). The ESTOP line was written into `/dev/lwfc/control` from a guest shell at 131 s. In batch 2 the fleet was at rest within 699.092 ms of the runner sending the line, and within 694.551 ms of its acknowledgement. Batch 1 measured 700.0 ms by both measures. The limit is 1,500 ms. In each batch the ESTOP check found 0 violations over the 245 replies between the ESTOP and the RESUME.
- **Resolution of the at-rest and motion-again figures.** The ESTOP, fleet-stationary and stale-vobs figures are the first 100 ms plant sample at which every listed vehicle is at rest (`check_lwfc.py` `fleet_still_from`), minus the send or injection time. They are upper bounds with 100 ms resolution. The motion-again figures are likewise the first 100 ms plant sample with a vehicle moving under a GO received after the anchor (`motion_from`), minus that anchor: the continue (`continued_ns`) in traffic-stop, and the kill's acknowledgement, not its sending, in traffic-kill and gw-kill. They too are upper bounds with 100 ms resolution, although they are printed to the microsecond.
- **Plant step lateness** (20 ms steps). Batch 2: p50 0.328–0.34 ms, p95 0.557–0.572 ms, max 0.798–1.133 ms. Batch 1: p50 0–1 ms, p95 11–12 ms, max 16 ms, quantized to the tick. No step was more than 20 ms late in any of the 18 runs.
- **Host round trip.** This is the time from sending an observation, cell observation or operator frame to receiving the reply. It includes the VirtualBox network path and the guest's processing, so it is not a guest-only latency. Batch 2: p50 1.205–1.51 ms, p95 2.628–3.583 ms, max 4.848–17.905 ms (the 17.905 ms is in traffic-stop). Batch 1: p50 0 ms, p95 15–16 ms, max 16 ms, quantized to the tick.

### Guest `CLOCK_MONOTONIC` (QNX 8.0.0)

These figures come from the LWFC1 lines and the `ClockCycles()` period statistics in `controller/super.ndjson`; `controller/slog2info.txt` holds no STATS lines in any run. The statistics are cumulative per process. A percentile is the upper edge of a fixed histogram bin, capped at the exact maximum: 10 µs for timer intervals up to 4 periods, and 2 µs for work time and for `MsgSend` round trips up to 50 ms. Longer samples fall in an overflow bin ([`include/lwfc/qnx/period.hpp`](../../include/lwfc/qnx/period.hpp)). An overrun is an interval longer than 1.5 periods.

| Figure | All 18 runs | Batch 2 | Batch 1 |
| --- | --- | --- | --- |
| Respawn DEATH → SPAWN / → READY | 503–597 / 505–601 ms | 577–597 / 584–601 ms | 503–591 / 505–594 ms |
| `lwfc_traffic` 50 ms timer, p95 | 51.15–64.58 ms | 51.42–56.30 ms | 51.15–64.58 ms |
| `lwfc_traffic` max, traffic-stop excluded | 56.61–101.29 ms | 56.85–94.46 ms | 56.61–101.29 ms |
| `lwfc_traffic` overruns / releases | 94 / 81,626 | 11 / 40,814 | 83 / 40,812 (80 in door-cell-kill-gate) |
| Cells' 20 ms timers, p95 | 21.05–44.70 ms | 21.08–34.43 ms | 21.05–44.70 ms |
| Cells' max | 26.77–72.68 ms | 26.77–71.63 ms | 28.55–72.68 ms |
| Cell overruns / releases | 5,018 / 609,373 | 1,484 / 305,668 | 3,534 / 303,705 |
| `MsgSend` gateway → `lwfc_traffic`, p50 / p95 / max | 28–40 µs / 162–258 µs / 0.85–4.98 ms | 28–38 µs / 172–252 µs / 0.85–4.78 ms | 28–40 µs / 162–258 µs / 1.38–4.98 ms |
| `MsgSend` gateway → cells, p50 / p95 / max | 6 µs / 50–60 µs / 0.32–2.85 ms | 6 µs / 50–60 µs / 0.52–2.85 ms | 6 µs / 50–60 µs / 0.32–1.19 ms |
| Cell reports → `lwfc_traffic`, p95 / max | 104–346 µs / 0.91–6.51 ms | 112–330 µs / 1.12–4.85 ms | 104–346 µs / 0.91–6.51 ms |
| `lwfc_statusd` → `lwfc_traffic`, max | 2.72–7.68 ms | 3.55–5.64 ms | 2.72–7.68 ms |
| Journal `fdatasync`, max; failures | 3.73–9.26 ms; 0 | 3.73–8.22 ms; 0 | 3.85–9.26 ms; 0 |
| `lwfc_traffic` work per release, max | 3.83–7.94 ms | 3.83–6.25 ms | 3.92–7.94 ms |

In the two traffic-stop runs, `lwfc_traffic`'s period maximum is 2,020.257 ms (batch 1) and 2,022.229 ms (batch 2). These contain the injected 2 s SIGSTOP and are not timer jitter. The journals hold 59,025–59,237 lines (4.53–4.57 MB) in shift-a and 17,644–17,865 lines (1.378–1.401 MB) in shift-f.

**Three runs had irregular cell timers, and the cause is not identified.** In batch-1 door-cell-kill, batch-1 door-cell-kill-gate and batch-2 gw-kill, every cell process that ran to the end of the run had 403–651 overruns, p95 29.6–38.5 ms and max 62.4–72.7 ms. Each of them counted about 281–690 fewer timer releases than guest-clock periods elapsed between its READY and its last line. In those runs `lwfc_traffic` stayed within 1.4 periods of its elapsed count, though in batch-1 door-cell-kill-gate it had 80 overruns and a 101.3 ms maximum. In every other run each cell had 0–96 overruns. Batch-2 door-cell-kill-gate was in between: its lift, conveyor and first door cell were about 40 releases short, with 32–46 overruns. Host load does not separate these runs from the others. Batch-1 door-cell-kill had the highest p50 and p95 host load of the 18 runs (4.83 % and 15.24 %), while batch-2 gw-kill had the lowest maximum (15.17 %). Host load is recorded but not controlled, and it is not a measure of how the hypervisor scheduled the guest's virtual CPUs.

The string `REPLY_LATE` appears in no run's `controller/super.ndjson`, where each cell prints its state changes with their reason, so no cell latched that fault. The largest `untimely_readings=` count of any cell was 3 in 16 runs and 4 in two (batch-1 shift-a and batch-1 forged). These two figures were counted from `super.ndjson` for this report.

### Simulated time

None: the plant runs in real time on the host clock.

## Host load and the guest's `pidin info`

- **Host load.** Every run since the 2026-12-01 smoke pilot records the host's total Windows CPU load once a second (`host-load.ndjson`, `run.json` `host_load`). Over the 18 registered runs: p50 3.08–4.83 %, p95 8.97–15.24 %, max 15.17–25.12 %. In batch 2: p50 3.79–4.31 %, p95 8.97–13.97 %, max 15.17–25.12 %. In batch 1: p50 3.08–4.83 %, p95 10.44–15.24 %, max 15.91–24.86 %. The load was recorded, not controlled. It describes the host, not the guest alone.
- **Guest.** `controller/pidin-info.txt` of every run reads QNX 8.0.0 (Release), CPU X86_64, 2 processors and 1,023 MB total memory, of which 839–842 MB were free. The VirtualBox settings themselves are not recorded by any run.
- **Privileges.** Every service's READY line reports `uid=0` and `abilities=root_locked`. The services ran as root and, as [`runtime/lwfc/README.md`](../../runtime/lwfc/README.md) describes, denied and locked every root ability except PROT_EXEC, MAP_FIXED and CHANNEL_CONNECT. The `-U uid:gid` path has not been run on the guest.

## Registered expectations

These are the expectations the registered files bind. The results above are judged against them.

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
| gw-kill | `kill -9` of `lwfc_gw` | every host lease expires within 500 ms with no reply (`check_lwfc.py` computes this over the vehicles' commands); re-paired within 5,000 ms; motion again within 15,000 ms |
| stale-vobs | the host stops reporting FL1 for 1 s | FL1 stationary within 1,000 ms; no other vehicle held as stale |
| door-obstruction | an obstruction while the door closes | the door reopens within 400 ms and closes no sooner than 2,900 ms after the obstruction clears, measured as door_f commands: the first OPEN after the obstruction starts, the next CLOSE after it ends |
| forged | forged frames from a second socket | 0 replies to them |

Each run keeps the runner receipt, the shift and fault copies, the plant and frame logs, the guest journal, slog2, `pidin` and `/dev/lwfc` snapshots, `lwfc_super` output with period statistics, the deployment digests and `check.json`. Since the smoke pilot of 2026-12-01 each run also keeps the host load (`host-load.ndjson`) and the guest's `pidin info` (`controller/pidin-info.txt`). Since commit `20e7fbd` each run also records the runner's host clock (`run.json` `host_clock`). Guest `CLOCK_MONOTONIC`, host monotonic time and simulated time are kept apart and never subtracted from one another.

The orchestrator registered the plan by setting `registered_utc` (2026-12-01T12:02:11Z). The single guest session owner then made the runs in [`plan.json`](plan.json) `runs`, without `--pilot`, and their outputs are in `results/lwfc/<run>/`. The checker fails any run whose shift or fault file differs from the bytes `plan.json` binds, and any run that is shorter than its shift.

## How it is built

- **Portable core** ([`include/lwfc/`](../../include/lwfc/)): C++17 headers with no OS calls. They hold the site model generated from the survey, route admission identical to the archived square-dispatch judge, the traffic manager (orders, assignment, zone leases, corridors, interlocks, ESTOP), the three cell laws, the LWFC1 UDP protocol and a write-ahead journal with replay. Every call takes time as an integer millisecond argument on one clock that the caller supplies.
- **QNX process set** ([`runtime/lwfc/`](../../runtime/lwfc/README.md)), cross-compiled with the QNX SDP 8.0 `q++` (gcc 12.2.0). The registered runs used the liveness build of `release/rc2` `8a62ad5`; its ELF digests are listed [above](#what-was-registered) and in each run's `controller/qnx-build.json`.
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
(cd results/lwfc && sha256sum --check registered-runs.sha256)   # the 18 registered run folders are intact
python runtime/lwfc/build_lwfc.py --replay-core results/lwfc/replay-cores/8a62ad5   # replay tool for the core the registered runs ran
python -m scripts.recheck_lwfc_pilots --registered --host-build build/lwfc-host-8a62ad5 shift-a-20261201t124203z --negative shift-a-20261201t124203z   # a copy must reproduce its check.json
```

The host tests replay all 186 archived square-dispatch replies bit for bit. They run random order streams and fault scenarios against the invariants on simulated time. The local CI run of `release/rc1` at 919b752 (the same LWFC sources as 68bddd6) passed 6,342 of 6,342 core checks and 203 of 203 process-logic checks; later results are in [status](../../docs/STATUS.md). CI runs the same commands. The `core` job runs on every pull request. The `evidence` job re-checks copies of the eleven build-D pilots and of the 18 registered runs, and recounts the dev-08da4e figure; it runs on main, tags, dispatch, the nightly run and the `release/` landing pull request.

**Host results for the registered build's core (host, simulated time, never QNX evidence).** The liveness build passed 18,322 of 18,322 core checks and 203 of 203 process-logic checks on the Windows host with CPython 3.12.10 ([status](../../docs/STATUS.md)). Its liveness campaign of 1 December ran 26,000 chaos streams with 0 failed and 0 unsafe streams. 681 of the 4,000 streams with an uncleared breach ended documented, in a recorded occupancy conflict that includes the intruder ([campaign](campaign/README.md), `after-review/`). The LF SHA-256 prefixes that the campaign README gives for `include/lwfc/traffic.hpp` (`aeba046f…`) and `cells.hpp` (`3b355c39…`) equal those in `controller/qnx-build.json` of all 18 registered runs. On GitHub's Ubuntu runner (`g++` 13.3.0, libstdc++, pull request 55, 2026-12-01) the same suite passed 18,321 of 18,321 core checks and 203 of 203 process-logic checks: its breach, intrusion, restart and chaos samples are drawn with `std::shuffle`, whose algorithm each C++ library chooses, so the two builds test other samples (both with 0 violations). Built against the `release/rc1` core, the 18,322-check suite fails 61 checks ([LWFC README](../../runtime/lwfc/README.md#tests-testslwfctest_lwfccpp)).

On the guest, `run_shift.py --owner-config <operator-local.json>` makes a run. The single guest session owner runs it, never CI. [`runtime/lwfc/README.md`](../../runtime/lwfc/README.md) gives the process table, the wire protocol, every rule and record type, and the guest bring-up steps.

**Re-checking the registered runs.** `check_lwfc.py` writes `check.json` into the folder it checks, so the recorded runs are only read: `python -m scripts.recheck_lwfc_pilots --registered` copies each `results/lwfc/<run>` to `build/ci-lwfc-registered/<run>`, checks the copy and fails if any retained file changes. The replay tool is built against [`replay-cores/8a62ad5`](replay-cores/README.md), a byte-exact copy of the portable core of `registered_build` (`release/rc2` `8a62ad5`), so the replay provenance holds as it did for the recorded checks: the copy's LF digests equal the core digests in every registered run's `run.json` and `controller/qnx-build.json`. On 2026-12-01 `include/lwfc/` at `7ff61cd` still had the same blobs; the copy keeps the runs checkable after the core changes. A registered run is accepted only when the re-check reproduces its retained `check.json`:

- the same verdict, so a registered run that newly passes or newly fails is rejected;
- the same failing checks (every path whose `ok` is false);
- every other field equal, measured values included, except three that differ between two checks of the same files: `checked_utc` (when the checker ran), `checks.replay.executable` (where the replay build is; the recorded checks used `build/lwfc-host` from `--host`) and `checks.replay.executable_sha256` (the bytes of that build: they depend on the compiler, its flags and the platform, and a Windows build changes them on every link, because the linker writes the link time into the executable, so a recorded digest cannot be reproduced). The digest must equal the one the replay build's own `build.json` records, and every provenance field must stay equal;
- registration: a "registered guest run" that started after `registered_utc`, with the bound shift and fault digests, its full duration and the five registered ELF digests, local and after the guest round trip. Its `controller/qnx-build.json` must be the registered build receipt (`1ad01f45…`) with the replay build's core digests, and its files must match `run.json` `files_sha256` and the fetched journal digest.

`--require-all` fails unless every registered run folder is named, and `--negative` tampers with copies, including the checker's registration cases (a controller build the plan does not bind, a run started before the registration). The `evidence` job re-checks all 18 runs this way, with the negatives on one shift-a and one fault run of each batch; the step's comment in `.github/workflows/host.yml` states the rule.

The step first checks [`registered-runs.sha256`](registered-runs.sha256), which lists the 310 files of the 18 folders. It covers `run.json` itself, which no other digest does: the re-check reads `started_utc` from it only as "later than `registered_utc`", so without the list a later edit that kept it after the registration would pass. The list was written on 2026-12-01 after the review of the re-check, from the folders as committed in `ab3e4a3` (batch 1) and `89d5fc9` (batch 2). It shows a later change in this tree; those commits, not the list, record when the files were added.

**Result, run locally on 2026-12-01** ([transcript](replay-cores/8a62ad5/recheck-local-2026-12-01.txt): the `evidence` step as written, on the Windows host, with `clang++` 23.1.6 of the pinned llvm-mingw toolchain instead of `g++`, CPython 3.12.10, 15:17:25–15:18:35Z). All 18 re-checks reproduced their recorded `check.json`. Batch-1 gw-kill is FAIL as recorded, on exactly `checks.fault` and `checks.fault.expect.leases_expire_within_ms` (894.0 ms against 500, with 5 replies counted before READY), and the other 17 are PASS as recorded. In every run exactly the three fields above differed: `checks.replay.executable` was `build/lwfc-host/lwfc_host.exe` as recorded and `build/lwfc-host-8a62ad5/lwfc_host.exe` now, and `executable_sha256` was `9f899412…` (batch 1) or `f64e3430…` (batch 2) as recorded and `f686d77b…` in the transcript run, the digest of the replay tool that run built (a rebuild on Windows gives another). The provenance fields stayed as recorded: 10 core files, none differing. The four negative runs (shift-a and traffic-kill of batch 1, shift-a and gw-kill of batch 2) gave 24 tampered copies, and each failed the check that covers it. No retained file changed. This is host validation. On GitHub's Ubuntu runner the step then passed with the replay tool built by `g++` 13.3.0: 18 reproduced as recorded, batch-1 gw-kill FAIL included, 24 tampered copies rejected, 18 retained folders unchanged (run 46715213324, a diagnostic copy of the `evidence` job on `e21ee9c` that continued past two unrelated Linux-only failures, see [status](../../docs/STATUS.md)). The `evidence` job checks `submission/Factory-Control.html` and `submission/QNX-Coverage.html` in an earlier step, and both embed the digest of `runtime/lwfc/README.md`, which the re-check branch corrected; both pages and the receipts bound to them were rebuilt by their recorders when the branch was merged into `release/rc2` ([next actions](../../docs/NEXT_ACTIONS.md#qnx-factory-control-lwfc), LWFC item 3).

## Pilots (development runs, never registered results)

### 2026-11-28: 32 pilots in two rounds

32 pilots ran on the guest in two rounds. 31 kept raw output, byte for byte under [`pilots/`](pilots/), 380 files listed in [`pilots/SHA256SUMS`](pilots/SHA256SUMS). With the 14 files of the 2026-12-01 smoke pilot, `SHA256SUMS` now lists 394. The full index, with builds, figures, host load and known defects, is [`pilots/README.md`](pilots/README.md). Each pilot is also listed in [`plan.json`](plan.json) under `pilots`.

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

The 25 retained pilots of 2026-11-28 that kept frame logs are not tick-quantized. In each, the number of distinct frame times equals the number of records examined: 20,000, or 4,870 for the 30 s smoke shift.

### Smoke pilot of the registered build, 2026-12-01

[pilot-shift-smoke-20261201t120035z](pilots/pilot-shift-smoke-20261201t120035z/) ran the smoke shift (`tests/lwfc/shift_smoke.json`, 30 s) from 12:00:35 to 12:01:09Z, before registration. It used the ELFs that `plan.json` then registered.

- **Checker: PASS.** 1 of 1 order done and 1 door_f crossing. 1,500 replies compared with the journal, 0 mismatched; replay MATCH (3,056 lines). ESTOP: fleet at rest within 500.0 ms of sending the line.
- **New records.** It was the first run to record host load (p50 3.8 %, p95 12.93 %, max 13.06 %, 29 samples) and the guest's `pidin info` (QNX 8.0.0, 2 processors, 1,023 MB).
- **Host clock.** Its host times are tick-quantized like batch 1: all 4,869 frame times are whole milliseconds, and only 356 are distinct. It ran the batch-1 runner (`run_shift.py` `ba2dfae6…`), and its Python version is not recorded.
- **A correction to commit `ab3e4a3`.** Its message says "the pilots ran on 3.14 with QueryPerformanceCounter". For the 2026-11-28 pilots the frame logs agree, since they show no tick quantization. For this pilot they do not.

Before this pilot, the guest's first two cold boots of the day hung at "Starting Networking" while a host campaign kept every host processor busy; the same image booted at once on an idle host ([pilot index](pilots/README.md#smoke-pilot-of-the-registered-build-2026-12-01)).

## Limits of a VirtualBox guest

- **Timing is not hard real time.** The guest is a QNX 8.0.0 virtual machine with 2 virtual CPUs and 1024 MiB under VirtualBox 7.2.22 on a Windows workstation ([setup](../../docs/QNX_VM_WINDOWS.md); the pilots did not record this configuration). The hypervisor runs the virtual CPUs as host threads, so the guest's timer pulses and SCHED_RR priorities order work only inside the guest. Host load, including the plant and checker on the same machine, can delay any guest period. The pilots saw this: up to 61 cell timer overruns in about 30,000 periods and a traffic period maximum of 64.5 ms, on a host that was not idle. Period statistics measure this guest on this host, not a QNX target. The registered runs record `pidin info` (2 processors, 1,023 MB total), but not the VirtualBox settings. They also record host load (p50 3.08–4.83 %), which was not controlled. Three of them still had irregular cell timers (403–651 overruns per cell) for a reason not identified ([guest clock figures](#guest-clock_monotonic-qnx-800)).
- **The network is virtual.** The plant and `lwfc_gw` talk UDP over a VirtualBox host-only adapter. A lost or late reply lets the host lease (`valid_ms`) run out, and the vehicle brakes. The measured latencies say nothing about a factory network. The host round trip includes this path.
- **There is no hardware.** No sensor, actuator, safety relay or fieldbus is connected. The door, lift and conveyor are kinematic host models, and the vehicles follow their polylines without physics.
- **One machine, one session.** One guest runs one shift at a time. Results show that the QNX process set controls this simulated factory under the recorded faults. They do not show hardware safety, certification or performance on a deployed target. The registered results cover one site (Transfer Court), two shifts, eight fault cases and 18 runs on one guest on one day.
- **The host clock limits what batch 1 resolves.** Every batch-1 and smoke-pilot host figure is quantized to 15–16 ms ticks. The batch-1 gw-kill FAIL is a tie of those ticks ([above](#why-batch-1-gw-kill-failed-a-tie-of-host-clock-ticks)).
- **What the records do not cover.**
  - At-rest figures, motion-again figures and lease observations from the plant log have 100 ms resolution.
  - The statistics of a killed process end at its last 10 s STATS line: the last 5,260–5,309 ms of a killed `lwfc_traffic` or `lwfc_gw` and the last 281–299 ms of the killed door cell in door-cell-kill-gate are missing. The door cell killed in door-cell-kill (after 4,704 and 4,715 ms of uptime) printed no STATS line.
  - In the registered runs `lwfc_statusd` served 21 reads and 16 writes in each shift-a run and 12 reads and 4 writes in each shift-f run (the smoke pilot: 6 and 5), so its figures rest on few samples.
  - The per-message guest latency from VOBS receipt to VCMD send was not measured.
  - The guest was never run alone on an idle host.
- **Root with locked abilities.** The services ran as root with their root abilities locked (`abilities=root_locked`); the `-U` path has not been run on the guest.
- **After registration (development pilots on another guest, 2026-12-07; not registered).** Three of the gaps above were looked at on the policy development guest, not on the guest of these runs. A build of a branch measured the gateway's handling time from VOBS receipt to the last VCMD send: a median of 118–156 µs and a p99 of 640–1,048 µs in six pilots ([records](../lwfc-typed-spawn/README.md)). A benchmark apart from LWFC ran on that guest with the host idle and busy: its timer wake-ups are late by tens of milliseconds even without load and stop while a guest CPU is busy ([records](../rt-latency/dev-guest-20261207/README.md)). The first run with `-U` failed, because the services refuse each other once they have dropped root ([records](../lwfc-nonroot/README.md)). Later that day a build with one more ability kept ran off root, ran with one security type per process, and had the policy's channel rules tested by a probe ([records](../lwfc-next/README.md)); its sources are an overlay beside the sources of this study ([runtime/lwfc/next](../../runtime/lwfc/next/README.md)). The statements above stay as they are for the registered runs.

## Corrections pending in runtime/lwfc/README.md

**Applied on 2026-12-01.** [`runtime/lwfc/README.md`](../../runtime/lwfc/README.md) now carries every correction in the table below, each checked again against `plan.json` and the run folders. The passages it replaced are kept verbatim in its section [Earlier text (corrected on 2026-12-01)](../../runtime/lwfc/README.md#earlier-text-corrected-on-2026-12-01). The three host-test rows (the Status row "Request logic …", the shift list and the `test_lwfc_qnx.cpp` paragraph) were applied as the note under the table requires: that README now calls the tests' scenario the 12-order shift-a scenario, built in code, and neither "registered" nor "a draft". [`pilots/README.md`](pilots/README.md) line 3 now says that `plan.json` was registered at 2026-12-01T12:02:11Z, after those pilots. The table stays as the record of what was corrected, and the heading keeps its name so that links to it still work.

*Earlier text of this section's opening (before the corrections were applied):* "The LWFC design README belongs to the LWFC owner and is being revised separately. Until it is updated, this page and [`pilots/README.md`](pilots/README.md) take precedence over the statements below, except `pilots/README.md` line 3, which predates registration and still calls `plan.json` a draft. Before registration they said more than the retained outputs showed. Since registration, some of them say less than the registered runs show, and some have become accurate."

| Where in `runtime/lwfc/README.md` | It says | What the retained outputs support |
| --- | --- | --- |
| Status table, row "QNX processes `lwfc_super`, …" | "bring-up, process drills, the smoke shift, shift-a and every fault case passed the checker there, and the lwfc/hardened build passed the smoke shift, shift-a (twice) and all eight fault cases again" | Run on the QNX 8.0.0 guest as development pilots only. Bring-up and the process drills ran and are recorded in `bringup.txt` and `drill.txt`; they never went through the checker. In the first round the checker failed four retained runs: the smoke shift dev-08da4e (guest `strtod` rounding) and dev-250790, dev-75d368 and dev-00f4f4 (first fault matrix). It also failed dev-4263ad's first check (replay provenance), which was overwritten by a passing re-check. Four first-matrix passes were never checked against the revised matrix; the revised cases passed. The lwfc/hardened build passed the smoke shift, shift-a twice and all eight draft fault cases. No registered guest run exists yet. (This last sentence held until registration; since 2026-12-01, replace it as the next row says.) |
| Status table, same row ("no registered guest run exists yet" since 2026-11-28; the liveness sentence added 2026-12-01) | "no registered guest run exists yet"; the liveness build "has not been run on the guest" | Superseded by registration. The liveness build (`plan.json` `registered_build`) ran the smoke pilot pilot-shift-smoke-20261201t120035z and the 18 registered runs of 2026-12-01: batch 1 8 of 9 checker PASS, with gw-kill FAIL on a host-clock tie; batch 2 9 of 9 PASS |
| Status table, row "Host kinematic plant, shift runner, independent checker" (since 2026-11-28; superseded by registration on 2026-12-01) | "against the QNX guest as pilots" | Against the QNX guest as pilots and in the 18 registered runs |
| Status table, row "Shifts and fault matrix" (since 2026-11-28; superseded by registration on 2026-12-01) | "Draft, not registered (`registered_utc` null)" | Registered at 2026-12-01T12:02:11Z (`plan.json` `registered_utc`), with fault-matrix revision `341c647` accepted by the AI integration assistant on the owner's instruction. `shift-a.json`'s title and the `status` fields of both shift files still say "draft, to be registered" (the `status` fields also say `registered_utc` null) because their bytes were frozen by digest |
| Status table, row "Request logic of the QNX processes …" | "including the registered shift through the split logic" | "including shift-a (a draft, to be registered) through the split logic" |
| What was built, shift list | "A registered 12-order shift with all five vehicles and all three cells" | "The 12-order shift-a (draft, to be registered) with all five vehicles and all three cells". Accurate since registration on 2026-12-01: shift-a is now the registered shift |
| `test_lwfc_qnx.cpp` paragraph | "the registered 12-order shift through `tests/lwfc/split_core.hpp`" | "the 12-order shift-a through `tests/lwfc/split_core.hpp`" |
| Guest pilots, first line | "the QNX 8.0.0 VirtualBox guest (2 vCPU, 1 GB)" | "the QNX 8.0.0 guest (`uname`: QNX 8.0.0 x86pc); its VirtualBox configuration (2 virtual CPUs, 1024 MiB) is from `docs/QNX_VM_WINDOWS.md` and was not recorded by the pilots". The runs of 2026-12-01 record `pidin info`: 2 processors, 1,023 MB total memory |
| Guest pilots, "Found on the guest and fixed" | "8384 of the 60001 inputs 0.000..60.000 parse one ULP off on the guest … with the same probe ELF bytes" | "8384 of the 60001 inputs differ bitwise from the correctly rounded value on the guest (the printed examples are one ULP apart; the others were not measured), 0 on the build host; dev-2021d3 repeats the unretained dev-41bfe8 probe, whose ELF digest was not kept" |
| Guest pilots, second round | "Timer periods in dev-504ed3, with nothing else running on the host" | "Timer periods in dev-504ed3, while a kit build and its verification ran on the host throughout (host load not recorded; the comparison with dev-4263ad, which also overlapped other host jobs, is confounded)" |
| Guest pilots, second round, last sentence | "they show that the build runs the registered shift and the draft fault matrix on the guest" | "they show that the build runs the draft shift-a and the draft fault matrix on the guest" |
| Runner, `--owner-config` paragraph (QNX guest mode; since 2026-11-28) | "no registered guest run exists yet" | Superseded by registration: the smoke pilot pilot-shift-smoke-20261201t120035z ran with `--pilot` (`run.json` `purpose` "guest development pilot (not registered evidence)"), and the 18 registered runs of 2026-12-01 ran without it (`purpose` "registered guest run") |
| Checker table, row `closure`, `estop`, … | "The registered shift and fault-case limits" | "The limits of the shift and fault case that `plan.json` binds". Accurate since registration on 2026-12-01 |

The host tests' labels "the registered 12-order shift" (`tests/lwfc/test_lwfc.cpp`) and `registered_shift()` (`tests/lwfc/test_lwfc_qnx.cpp`) mean the same draft shift-a. Registration does not make those labels accurate, because the tests build their scenario in code with their own operator times (for example `registered_shift()`) and do not read the registered `shift-a.json`.

## Film

[`submission/LoadWise-Factory-Control.mp4`](../../submission/LoadWise-Factory-Control.mp4) (2:50, English narration and captions) follows registered batch-2 runs `shift-a-20261201t124203z`, `shift-f-traffic-kill-20261201t130124z` and `shift-f-forged-20261201t131342z`. It uses their recorded guest output and the committed replay pages; nothing ran on the guest for it. The batch-1 gw-kill FAIL is spoken and shown beside the passes. Its takes, figure table, reference frames and the film-source page of the traffic-kill run are in [`film/`](film/README.md), and `python -m scripts.capture_lwfc_edit --check --ffmpeg <ffmpeg>` re-reads every figure it shows or speaks from these folders. The browser check of that film-source page failed on its own duplicate expectation of `fault.json` for a fault run; the FAIL is kept, and a one-line scratch fix of the check passed ([film record](film/README.md)). The film record also lists the film's known limits, among them two narrated lines that do not hold for `lwfc_statusd`: it serves any local process its file modes allow, at that client's priority ([known limits](film/README.md#known-limits-kept-in-the-film)). `python -m scripts.check_lwfc_film --check` adds what the edit's check leaves out: the film-source page, the film record's digest lists and the marker of the documents whose film claims are bound by their text.

## Files here

| File | What it is |
| --- | --- |
| [`plan.json`](plan.json) | Registered plan (`registered_utc` 2026-12-01T12:02:11Z): digests of the shift and fault files, `registered_build` (the five QNX ELFs), the fault-matrix revision decision, runs, evidence per run, the cell mapping, every pilot with its outcome, and what is not claimed |
| [`shift-a.json`](shift-a.json), [`shift-f.json`](shift-f.json) | Registered shifts. Their bytes are bound by digest; `shift-a.json`'s title and both `status` fields still read "draft, to be registered". The pilots of 2026-11-28 ran earlier bytes that differed only in title and status (`plan.json` `superseded_draft_sha256`) |
| [`faults.json`](faults.json) | Registered fault matrix, revision `341c647` (revised once after the first pilots, with reasons) |
| `shift-a-20261201t*z/`, `shift-f-<case>-20261201t*z/` | The 18 registered runs, as the runner wrote them: `run.json`, `check.json`, the shift and fault copies, `frames.ndjson.gz`, `plant.ndjson.gz`, `actions.ndjson`, `host-load.ndjson` and `controller/` (`super.ndjson`, `slog2info.txt`, `snapshot-*.txt`, `pidin-info.txt`, `qnx-build.json`, `guest/traffic.journal.gz`) |
| [`registered-runs.sha256`](registered-runs.sha256) | SHA-256 of the 310 files of the 18 registered run folders (`sha256sum --check` in this folder), written after the runs from their commits `ab3e4a3` and `89d5fc9` |
| [`pilots/`](pilots/README.md) | Raw guest pilot outputs, their index and `SHA256SUMS` |
| [`campaign/`](campaign/README.md) | Liveness campaign summaries (host build, simulated time, not QNX evidence) |
| [`replay-cores/`](replay-cores/README.md) | The frozen core copies that replay earlier journals: `68bddd6` for the build-D pilots, `8a62ad5` for the 18 registered runs, with the transcript of the registered re-check run locally |
| [`web/`](web/README.md) | The browser check receipt of `submission/Factory-Control.html` |
| [`vobs_rounding.py`](vobs_rounding.py) | Recounts the one-ULP VOBS values of a retained run from its journal and wire |

## Earlier text (draft edition, superseded at registration on 2026-12-01)

These passages led this page before registration. They are kept verbatim and no longer describe the study.

- Title: "LWFC: the Transfer Court factory controlled through QNX 8.0 (draft study)"
- Opening note: "**Draft, not yet registered.** [`plan.json`](plan.json) has `registered_utc` null. Every guest run so far is a development pilot, and none of them is a registered result. This page becomes the study's report once the plan is registered and the registered runs have been made; until then, the planned runs below are a plan, not results."
- Section heading "What the registered runs will measure", which opened: "The orchestrator registers the plan by setting `registered_utc`. Then the single guest session owner makes the runs in [`plan.json`](plan.json) `runs`, without `--pilot`, and their outputs go to `results/lwfc/<run>/`. The checker fails any run whose shift or fault file differs from the bytes `plan.json` binds, and any run that is shorter than its shift."
- The same section ended: "Before the registered runs, record host load and `pidin info` (CPU count and memory). Neither is recorded by the runner today, and no pilot recorded them."
- Section heading "Pilots so far (2026-11-28, development runs)".
- The corrections section said: "Until it is updated, this page and [`pilots/README.md`](pilots/README.md) take precedence over the statements below, which say more than the retained outputs show."
- Files table, `plan.json`: "Draft plan: digests of the shift and fault files, runs, evidence per run, the cell mapping, every pilot with its outcome, and what is not claimed".
- Files table, shift files: "Draft shifts, to be registered. The pilots ran earlier bytes that differed only in title and status (`plan.json` `superseded_draft_sha256`)".
- Files table, `faults.json`: "Draft fault matrix (revised once after the first pilots, with reasons)".

## Earlier text (superseded by the CI re-check of the registered runs, 2026-12-01)

These passages described testing before `scripts/recheck_lwfc_pilots.py --registered`, the frozen core `replay-cores/8a62ad5` and the `evidence` step that re-checks the 18 registered runs. They are kept verbatim and no longer describe the study.

- How it is tested, CI paragraph: "The `evidence` job re-checks copies of the eleven build-D pilots and recounts the dev-08da4e figure; it runs on main, tags, dispatch, the nightly run and the `release/` landing pull request. CI does not re-check the registered runs."
- How it is tested, last paragraph: "To re-check a registered run, check a copy: `check_lwfc.py` writes `check.json` into the folder it checks, and the recorded `check.json` must stay as it is. Build the host replay tool with `python runtime/lwfc/build_lwfc.py --host`, copy `results/lwfc/<run>` to `build/lwfc-recheck/<run>`, then run `python runtime/lwfc/check_lwfc.py build/lwfc-recheck/<run> --negative`. This was not done for this report; its figures come from the recorded files."
- Files table, `replay-cores/`: "The frozen core copy that replays the build-D pilots' journals".

## Earlier text (corrected after the review of the registered re-check, 2026-12-01)

These passages of [How it is tested](#how-it-is-tested) were corrected before the re-check branch was merged. They are kept verbatim.

- The rule, on `checks.replay.executable_sha256`: "(the bytes of that build, which compiler and platform change; the two batches' recorded checks already name two)". Two builds of the replay tool by the same command with the same compiler also differ, in the link time that the linker writes into the executable, so the two recorded digests do not show a compiler or platform change. The [transcript](replay-cores/8a62ad5/recheck-local-2026-12-01.txt), made before this correction, prints the script's reason for that field in its earlier wording.
- The result: "`executable_sha256` was `9f899412…` (batch 1) or `f64e3430…` (batch 2) as recorded and `a227d6eb…` now". No file in the repository has `a227d6eb…`; the transcript gives `f686d77b…` for every run.

## Earlier text (updated at the integration merge, 2026-12-01)

This passage of [How it is tested](#how-it-is-tested) was true on the re-check branch and changed when that branch and the web branch were merged into `release/rc2` and the two pages were rebuilt. It is kept verbatim.

- The result, last sentences: "Its first GitHub run also needs `submission/Factory-Control.html`, `submission/QNX-Coverage.html` and the receipts bound to them rebuilt after the correction of `runtime/lwfc/README.md`, whose digest they embed: the `evidence` job checks those pages in an earlier step and stops there while they are stale ([next actions](../../docs/NEXT_ACTIONS.md#qnx-factory-control-lwfc), LWFC item 3)."
