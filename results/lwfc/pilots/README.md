# LWFC guest pilots (development runs, not registered evidence)

These folders hold the raw outputs of the LWFC development pilots of 2026-11-28 on the QNX 8.0 guest: a first round with the lwfc/integrated builds and a second round with the lwfc/hardened build. They were made before registration to bring the QNX process set up and to try the fault matrix. `results/lwfc/plan.json` was registered at 2026-12-01T12:02:11Z (`registered_utc`), after these pilots and after the [smoke pilot of 2026-12-01](#smoke-pilot-of-the-registered-build-2026-12-01) (finished 12:01:09Z); they remain pilots, and none of them is a registered result. The registered runs are in `results/lwfc/<run>/` ([registered results](../README.md#registered-results)). *Earlier text of this sentence (before registration):* "`results/lwfc/plan.json` is still a draft (`registered_utc` null), so none of them is a registered result." The study's front page is [`results/lwfc/README.md`](../README.md).

- **Guest.** Every `run.json` records the guest's own identity, `uname`: QNX 8.0.0, machine `x86pc` (also in `dev-2021d3/drill.txt`). The guest is the project's VirtualBox virtual machine; its configuration (VirtualBox 7.2.22, 2 virtual CPUs, 1024 MiB) comes from [`docs/QNX_VM_WINDOWS.md`](../../../docs/QNX_VM_WINDOWS.md). No pilot output records it, and it was not re-checked on 2026-11-28.
- **Origin.** First round: copied byte for byte from `build/lwfc-pilots-2026-11-28/` of the main checkout, which is an identical copy (`diff -r`) of `build/lwfc-dev/` in the lwfc-integrate worktree where `run_shift.py --pilot` and the drill scripts wrote them. Second round: copied byte for byte from `build/lwfc-dev/` of the lwfc-hardened worktree. Nothing was re-encoded or recompressed. The `.gz` files are the files the runner wrote.
- **Digests.** `SHA256SUMS` lists every file here except this README and itself: 211 of the first round, 168 of the second, the 14 of the 2026-12-01 smoke pilot (appended; copied byte for byte from `build/lwfc-dev/` of the release/rc2 worktree) and `round2-final-guest-check.txt` (`sha256sum -c SHA256SUMS` in this folder). `.gitattributes` keeps `results/lwfc/**` byte-exact (`-text`).
- **Privacy scan.** Before each copy, every file, and the decompressed content of every `.gz`, was scanned for IPv4 addresses, SSH host keys and fingerprints, private key material, e-mail addresses and workstation paths. Nothing was found in either round, so **nothing was redacted** in this copy. `dev-f6d124/bringup.txt` already holds one `<ipv4>` placeholder: the redaction made when that drill was recorded (an unredacted `pidin fds` line; see its plan entry). The guest address appears nowhere: runs record `<guest address from the owner configuration>` or `<guest address>` instead.
- **Clocks.** Every `LWFC1 ... <ms>` value in `super.ndjson`, `bringup.txt`, the journals and `slog2info.txt` is guest `CLOCK_MONOTONIC` (milliseconds) or guest wall time (slog2). `ns` in `super.ndjson`, `actions.ndjson` and `frames.ndjson.gz`, and `t` in `plant.ndjson.gz`, are host monotonic time after the shift start. The two are never subtracted from each other. The UTC times in this README (run start and end, other host jobs) are host wall-clock times.

## What each folder is

- A `run_shift.py --pilot` run: `run.json`, `shift.json`, `fault.json` (fault cases), `actions.ndjson`, `plant.ndjson.gz`, `frames.ndjson.gz`, `check.json`, and `controller/` with `qnx-build.json`, `super.ndjson`, `snapshot-*.txt`, `slog2info.txt` and `guest/traffic.journal.gz`.
- A drill: one `bringup.txt` with the deployed digests (first 12 hex digits of the guest round-trip SHA-256), every guest command with its exit code, and the `lwfc_super` output lines prefixed `super|`; or, for the probe drill dev-2021d3, `drill.txt` (full round-trip digest, every command and its output) and the probe source. Drills never went through the checker; their outcomes below are read from these logs.

`check.json` is the checker's verdict at the time of the pilot (the fault matrix then in force), with one exception: the retained `dev-4263ad/check.json` is a re-check that overwrote the first, failing check (see its row). Two of its fields need reading with care:

- `registration.registered: true` means only that `plan.json` bound that shift by digest. It never meant a registered run: the same record holds `plan_registered_utc: null`. The checker now writes this field as `bound_by_plan_digest`; the retained files keep the old name.
- Each run's `shift.json` is the shift file it ran, and its title and status say "Registered shift A" or "Registered before the first guest run". That wording was premature (the plan was a draft all along) and was corrected in `results/lwfc/shift-a.json` and `shift-f.json` after these pilots; nothing else in those files changed. `plan.json` lists the digests these pilots ran under `superseded_draft_sha256`.

To check a pilot again, check a copy, never the folder itself: `check_lwfc.py` writes `check.json` into the folder it checks, and its replay needs a host build of the same core. The build-D runs ran the core of release/rc1 (`68bddd6`); a byte-exact copy of it is kept in [`../replay-cores/68bddd6/`](../replay-cores/README.md), because later builds change `include/lwfc/`. `python runtime/lwfc/build_lwfc.py --replay-core results/lwfc/replay-cores/68bddd6` builds the replay tool against it, and `python -m scripts.recheck_lwfc_pilots --host-build build/lwfc-host-68bddd6 <id> ...` re-checks the build-D runs with it in CI (copies under `build/ci-lwfc/`). Because `plan.json` now binds the corrected shift bytes, the checker fails `registration` on these copies; the script accepts that, and prints it, only when every other check passes, the copy's `shift.json` digest is a listed superseded draft that equals the current shift file apart from title and status, and the retained `check.json` passed for the same digest. The current core (`include/lwfc/*.hpp`) differs from the one the first round ran, so a re-check of a first-round copy reports the replay provenance as a different core; the recorded data stay what the guest produced then.

## Builds

| Build | ELF SHA-256 (`lwfc_super`, `lwfc_traffic`, `lwfc_cell`, `lwfc_gw`, `lwfc_statusd`) | Used by |
| --- | --- | --- |
| A, first cross-build | `579e5db3bdc94a1b93b19185a3b1a6b63f5c01bc0d0d984308777b8988a1feab`, `9053b0839797cb57cb328ef569f5b64e3f4696674ef9480fd4a7a59dfcfeeb82`, `0dd98a45bde42bcc1abf81ed9d7b6b8fc86df0f68b5487d5dccf306f4e3385e6`, `e0d746dcd66bd989c6b8b0cd12caea7ae677d6ad06fb04b5abc5537cb015e849`, `a929e5133c6b5e660908ce42b577312e63aafb6de4bb126652c2226b40c61eb3` | dev-b8c4bd, dev-08da4e |
| B, rebuilt after the decimal-parse fix (4679ab2); only `lwfc_gw` changed | as A, except `lwfc_gw` `2a40939416fa31c23d108fedaf5aebadc0c84974353e76b3991ad36dc243dcc0` | dev-6eeb07, dev-1b3440 |
| C, lwfc/integrated from b4bfbad on | `ad49ab378e73ccab7fec5cd0cd008c682f1f4eab3cc10ecf9fa55f34be8712f9`, `7506ef66187937b49d25bccb5755055e220ed5c55dbf85cfaef7ad7e093ccf8f`, `fe78a789d91859e008338c4747edd17afff92c13779cd7f258d5cf44cd094212`, `a217ec75460b8a07aadb436bf336bc12d775c13f09c106965ab77de237e660ca`, `f17be90986b1b7812873aa57d98403c2f901ce9d1571b75fdcb0a8cb5f6d4899` | dev-0bc9d1, dev-4263ad, dev-288898 and the 11 fault runs |
| X, experimental, not committed | prefixes only (from `bringup.txt`): `c9b10a9100bc…`, `7506ef661879…` (as C), `098910d5fb57…`, `4c7b9b3a929e…`, `aa0e48a304ef…` | dev-f6d124 |
| D, lwfc/hardened (cell travel completion, breach hold, wait-for cycles) | as C, except `lwfc_traffic` `3815fafe91d88252a477e7302cddece8310ef2d3b1a9dc6bf1e7d5bd07ea4c24` and `lwfc_cell` `fd55098af0b22a6d88325e2144f92b27219f74c13bda0815c04a70bda4b9a6f6` | the second round below |
| probe | `strtod_probe_qnx` `ed196a0089b57dfa04347e94e09f0d1f5a9d3aafaf4da3c2069d26e499812511`, built from `dev-2021d3/strtod_probe.cpp` (SHA-256 `f4aa80b5…`); the ELF is not kept | dev-2021d3 |

Full digests come from each run's `controller/qnx-build.json` and `run.json`; for the drills, the prefixes in `bringup.txt` match the builds above.

## Pilots

### First round: builds A, B, C and X, 2026-11-28 (UTC)

"Verdict" is `check.json`; for drills, the outcome is read from `bringup.txt` and was not checker-verified. Fault runs marked "first matrix" ran `faults.json` `717fc4e0812815034a0d33ab6fec57edaf2267c9727fb56f896b04f8516cb9ad`, the matrix before the revision of 341c647; the current draft matrix is `e5b1c129…`. A first-matrix PASS was never checked against the revised matrix.

| Id | Kind, build | What was tried | Outcome |
| --- | --- | --- | --- |
| dev-b8c4bd | drill, A | Bring-up: deploy, `lwfc_super` start, `pidin`, `/dev/lwfc` views, ESTOP, RESUME and ORDER through `/dev/lwfc/control`, a bad ORDER line, `slog2info -b lwfc` | All six processes READY at SCHED_RR 22/20/20/18/15/10 under `lwfc_super` at 30; the bad line gave exit 1; the buffers are listed in slog2info |
| dev-08da4e | run, A | Smoke shift (`tests/lwfc/shift_smoke.json`, 30 s) | **FAIL** `wire_vs_journal`: the guest's `strtod` is not correctly rounded, so VOBS values parsed one ULP off; fixed in 4679ab2 (exact decimal parse). The retained journal holds 215 of its 6020 VOBS values (in 183 of 1505 `I VOBS` records: 100 x, 84 speed, 31 progress) exactly one ULP from the correctly rounded parse of the wire text in `frames.ndjson.gz`; `python results/lwfc/vobs_rounding.py results/lwfc/pilots/dev-08da4e` counts them two independent ways. An earlier figure of 187 had no retained source and does not match the journal |
| dev-41bfe8 | scratch strtod probe ELF | `strtod` against the exact quotient for 0.000..60.000 | **No retained output.** The result (8384 of 60001 inputs differ from the exact quotient on the guest, 0 on the host) was printed to the session only, and the probe ELF's digest was not kept; the indirect evidence is the dev-08da4e journal above |
| dev-6eeb07 | run, B | Smoke shift again | PASS (its journal: 0 of 6020 VOBS values off) |
| dev-1b3440 | drill, B | `kill -9` of `lwfc_cell door_f`, `lwfc_gw` and `lwfc_traffic`; `kill -STOP`/`-CONT` of `lwfc_traffic`; three traffic deaths in 60 s; a hand-started `lwfc_traffic`; `kill -USR1 lwfc_super` | DEATH `status=signal:9` and SPAWN after the back-off for each; DEATH to READY 569 ms (door_f), 542 ms (gw), 524 ms (traffic); clients timed out while traffic was stopped; OUT_OF_SERVICE after the third death and RESET on SIGUSR1. The impostor drill gave no evidence without logging (added in b4bfbad) |
| dev-0bc9d1 | drill, C | Impostor: `lwfc_traffic` latched OUT_OF_SERVICE, then a second `lwfc_traffic` started from the guest shell took the name | Refused by all three cells, `lwfc_gw` and `lwfc_statusd` (EACCES, parent not `lwfc_super`); after the kill and SIGUSR1 the real `lwfc_traffic` came back; first DEATH to READY 584 ms |
| dev-4263ad | run, C | shift-a, full 600 s | The retained `check.json` is PASS, but it is a re-check made at 08:28:41Z with the checker change later committed as f363e6a (08:30:36Z), which stopped the replay provenance from comparing `include/lwfc/qnx/qnx.hpp`, a header the host replay build does not compile; its provenance already lists 10 core files, and `run.json` still names the checker of run time (`81d1a503…`). **The first check, FAIL on replay provenance only, was overwritten** by the re-check and is not retained. The re-check's tampered-copy result (four copies rejected) was printed to the session only |
| dev-288898 | drill, C | Recovery: the dev-4263ad journal (4,691,973 bytes) preloaded, `lwfc_super` started, then `kill -9 lwfc_traffic` | Both incarnations recovered the whole journal (59,112 and 59,257 lines). DEATH to READY 656 ms, SPAWN to READY 92 ms. Journal `fdatasync` max 52,885 µs in the incarnation on the preloaded journal (before the kill), 3,796 µs (1 sync) in the incarnation after it |
| dev-250790 | run, C | Fault door-cell-kill (first matrix) | **FAIL** `expectations`: door_f crossings 0 < 2, a base-shift count the checker had added; CV1 was planned around the door. Matrix revised in 341c647 |
| dev-f416ec | run, C | Fault traffic-stop (first matrix) | PASS under the first matrix |
| dev-75d368 | run, C | Fault traffic-kill (first matrix) | **FAIL** `expectations`: door_f crossings 1 < 2 (base-shift count). Matrix revised in 341c647 |
| dev-00f4f4 | run, C | Fault gw-kill (first matrix) | **FAIL** `fault`: the fleet was not at rest within 1.5 s because `lwfc_gw` was back before the braking vehicle stopped. Matrix revised in 341c647 |
| dev-26c65d | run, C | Fault stale-vobs (first matrix) | PASS under the first matrix |
| dev-0ff092 | run, C | Fault door-obstruction (first matrix) | PASS under the first matrix |
| dev-29f6b8 | run, C | Fault forged, with the second socket's HELLO (first matrix) | PASS under the first matrix |
| dev-8c7c2c | run, C | Fault door-cell-kill (revised matrix) | PASS |
| dev-cd0d24 | run, C | Fault door-cell-kill-gate (new case) | PASS |
| dev-b377bf | run, C | Fault traffic-kill (revised matrix) | PASS |
| dev-d51002 | run, C | Fault gw-kill (revised matrix) | PASS |
| dev-f6d124 | drill, X | Experimental build with close-on-exec on client connections: `kill -9` of `lwfc_gw`, `lwfc_traffic` and `lwfc_cell lift_w`; slog2 and `pidin fds` | Respawns as before; `lwfc_super` still sends one `_IO_DEVCTL` (dcmd 0x318, `DCMD_CHR_ISATTY`) per connection to `lwfc_traffic`, so the change was reverted. The `pidin fds` listing printed the gateway's socket address in a form `guest.redact()` missed (a.b.c.d.port): fixed in 007c9bf, and this log was redacted then |

Retained checker failures of the first round: four (dev-08da4e, dev-250790, dev-75d368, dev-00f4f4). A fifth, the first check of dev-4263ad, was overwritten.

### Second round: build D (lwfc/hardened), 2026-11-28

Deployed into fresh `/tmp/lwfc-dev-<hex>/` folders with the digest round trip (`run.json` controller binaries: local and guest SHA-256 equal), each folder removed afterwards (`actions.ndjson` `guest_cleanup`, exit 0). The guest was checked clean (no `/tmp/lwfc-*`, no `lwfc_` process, no `/dev/lwfc`) before the round (printed to the session only, not retained), before and after the probe in `dev-2021d3/drill.txt`, and after the last pilot in `round2-final-guest-check.txt` (its `date -u` is the guest's own wall clock, which differs from the host's; nothing here compares the two). Every run's `slog2info.txt` was written by the new filter; `actions.ndjson` counts the other processes' lines it dropped.

| Id | Kind, build | What was tried | Outcome |
| --- | --- | --- | --- |
| dev-07494b | run, D | Smoke shift (30 s) | PASS; 1500 replies compared, 0 mismatched; replay MATCH; slog2 45 kept, 0 dropped; its journal: 0 of 6020 VOBS values off |
| dev-bc77ed | run, D | shift-a, full 600 s | PASS; 12/12 orders, 3 door crossings, 2 conveyor pickups, 2 lift deliveries raised; 30000 replies compared, 0 mismatched; replay MATCH (58,954 records); ESTOP: fleet at rest 696 ms after the send. The host was not idle (see [Host load](#host-load)), so its timer figures are not used |
| dev-504ed3 | run, D | shift-a again | PASS; same counts; 30000 compared, 0 mismatched; replay MATCH (58,857 records); ESTOP at rest 696 ms after the send. Timer periods: `lwfc_traffic` 50 ms p95 54.68 ms, max 64.5 ms, 0 overruns; cells 20 ms p95 22.7-23.6 ms, max 31.9-44.8 ms, 12 to 61 overruns in about 30,000 periods; gateway to `lwfc_traffic` MsgSend p50 34 µs, p95 210 µs, max 4.3 ms; journal `fdatasync` max 11.0 ms; journal 58,857 lines, 4,675,654 bytes. These periods are less regular than in dev-4263ad (build C: traffic p95 52.65 ms, max 55.6 ms; cells 1 to 3 overruns), while the per-tick work stayed at p95 0.39 ms (traffic) and 0.06 ms (cells). **The host was not idle during this run**: a 7.7 GB kit build and its two verifications ran throughout (see [Host load](#host-load)), and dev-4263ad also overlapped other host jobs, so the comparison is confounded and the cause of the extra timer latency is not identified |
| dev-d91144 | run, D | Fault door-obstruction | PASS; reopen 82.9 ms after the obstruction (limit 400), close 3082 ms after it cleared (minimum 2900), no CLOSE while obstructed |
| dev-7fb9be | run, D | Fault door-cell-kill | PASS; DEATH to READY 590 ms (guest clock); door CCMD resumed after a 700 ms gap (limit 3000) |
| dev-dbbb17 | run, D | Fault door-cell-kill-gate | PASS; DEATH to READY 505 ms; door CCMD gap 601 ms; 2 crossings completed |
| dev-f19abd | run, D | Fault traffic-kill | PASS; fleet stationary 987 ms after the kill was sent (limit 2500); DEATH to READY 605 ms, 2,543 journal lines recovered; motion again after 1285 ms |
| dev-7100f3 | run, D | Fault traffic-stop | PASS; fleet stationary 688 ms after the stop was sent (limit 1500); motion again 279 ms after SIGCONT |
| dev-40970c | run, D | Fault gw-kill | PASS; leases expired 289.5 ms after the kill (limit 500) with 0 replies before READY; re-paired 608 ms; DEATH to READY 603 ms |
| dev-2fef27 | run, D | Fault stale-vobs | PASS; the silenced vehicle stationary within 400 ms (limit 1000); no other vehicle got STALE_OBS |
| dev-a98d7a | run, D | Fault forged | PASS; 7 forged frames, 0 replies to them, 0 datagrams on the forged socket |
| dev-2021d3 | drill, probe | A strtod probe (ELF `ed196a00…`, built from the retained `strtod_probe.cpp`) repeating dev-41bfe8, with `df -k /tmp`; the host comparison appended. Whether this ELF is byte-identical to the dev-41bfe8 probe cannot be checked: dev-41bfe8 kept no digest | Guest: 8384 of 60001 inputs 0.000..60.000 differ bitwise from the exact quotient N/10^k, which is the correctly rounded value for every input of the sweep (checked on the host with Python's correctly rounded `float()`). The five sweep examples printed and the three named inputs that differ (for example 39.611 parses to 39.611000000000004) are each one ULP apart; the probe does not measure the distance of the other differing inputs. Build host: 0 of 60001. `/tmp` is `/data` with 49,796 KB available of 64,136 KB |

These pilots ran the fixed core, but none of the fault cases exercises the three fixed defects directly (they are host-test regressions: `test_cells`, `test_door_reversal_stream`, `test_breach_into_lease`, `test_restart_cycle`). They show that the hardened build runs the draft shift-a and the whole draft fault matrix on the guest.

### Smoke pilot of the registered build, 2026-12-01

| Id | Kind, build | What was tried | Outcome |
| --- | --- | --- | --- |
| pilot-shift-smoke-20261201t120035z | run, the liveness build that `plan.json` then registered (`registered_build`, `lwfc_traffic` `57f3b89d…`) | The smoke shift (`tests/lwfc/shift_smoke.json`, 30 s): the first guest run of the liveness build, and the first run to record the host's CPU load once a second (`host-load.ndjson`) and the guest's `pidin info` (`controller/pidin-info.txt`: QNX 8.0.0, 2 processors, 1,023 MB) | PASS: 1 order done, 1 door_f crossing; 1,500 replies compared with the journal, 0 mismatched; replay MATCH (3,056 records). Host CPU p50 3.8 %, p95 12.9 %, max 13.1 % |

Before it, the guest's first two cold boots of the day hung at "Starting Networking" (in `io-sock`'s virtio driver, one virtual CPU busy) while an 18-process host campaign kept all 20 host processors busy; the same image booted at once on an idle host. Earlier sessions had resumed the VM from a saved state, so this was the first cold boot since November 23. Keep the host idle while the guest boots.

### All pilots

DEATH to READY of the first death of a process (0.5 s back-off), first round: 524 to 656 ms (dev-1b3440 524, 542, 569; dev-f6d124 545, 568, 583; dev-8c7c2c 582; dev-0bc9d1 584; dev-250790 585; dev-00f4f4 599; dev-cd0d24 601; dev-d51002 601; dev-75d368 605; dev-b377bf 607; dev-288898 656, on the 4.7 MB journal). Second deaths within 60 s (1 s back-off) took 1,065 and 1,095 ms. Second round (build D): 505 (dev-dbbb17), 590 (dev-7fb9be), 603 (dev-40970c) and 605 ms (dev-f19abd).

## Host load

The host (the Windows workstation that ran the plant, the runner and the checker) was not kept idle, and no pilot recorded host load. The jobs below are known to have overlapped the three shift-a runs. Run times are each `run.json` `started_utc` to `finished_utc`. The other jobs' times are the creation and last-write times of their own scratch logs, which are not retained in the repository; the plant's step lateness is retained in each `run.json`.

| Run | Run time (UTC) | Other host jobs that overlapped it | Plant step lateness p95, max (retained) |
| --- | --- | --- | --- |
| dev-4263ad | 08:18:06-08:28:10 | The web-land task's evidence step 9 (portable factory desk, 436 s, 08:16:55-08:24:11) and a kit build attempt that stopped with an error after 210 s (08:24:11-08:27:41) | 0.565 ms, 13.592 ms |
| dev-bc77ed | 10:19:20-10:29:24 | A checker job (`check_lwfc.py --negative` of dev-07494b) during the first minutes; the web-land task's Chrome receipt recorder (10:19:00-10:20:47) and its local CI run of both jobs (10:22:17-10:36:11) | 0.565 ms, 1.058 ms |
| dev-504ed3 | 10:54:47-11:04:51 | The web-land task's kit build (`package_submission.py`, 600 s, 7,687,691,095 bytes) and its two verifications (66 s and 61 s), 10:52:59-11:05:06 | 0.567 ms, 10.428 ms |

So none of the timer figures is a measurement on an idle host, and the second round's extra timer latency cannot be attributed to build D, the guest or the host. A registered run should record host load (or run only after other jobs have stopped) and the guest's `pidin info`.

## Known defects of this evidence

- **slog2 dumps of 7 runs hold other runs' lines.** slogger2 keeps the buffers of processes that have exited, and the runner then kept every `lwfc*` line. Counted by pid (`lwfc_super` plus its SPAWN pids, from `super.ndjson`): dev-08da4e 33 of 71 lines, dev-75d368 53 of 110, dev-00f4f4 99 of 152, dev-0ff092 49 of 94, dev-8c7c2c 49 of 94, dev-cd0d24 100 of 150 and dev-b377bf 129 of 186 belong to other runs; the other seven dumps hold only their own run. The files are kept as recorded. Later runs keep only their own processes (`run_shift.py` `slog2_for_run`; `tests/test_lwfc_slog2.py` checks the filter on these dumps).
- **dev-41bfe8 has no output** (see the table), and its probe ELF digest was not kept.
- **dev-4263ad's first check is not retained**: the re-check overwrote it, and the re-check's tampered-copy result was not saved.
- **Host load was not controlled or recorded** (see [Host load](#host-load)).
- **The `shift.json` copies and `check.json` files say "registered"** in the sense explained above; they are kept as recorded.
- **The guest's VM configuration is not recorded** by any pilot.
- The first-round pilots ran the core before the fixes of lwfc/hardened (cell travel completion, breach hold, wait-for cycles), so they are not evidence for those fixes; neither is the second round, which only shows that build D runs the shifts and the fault matrix.
