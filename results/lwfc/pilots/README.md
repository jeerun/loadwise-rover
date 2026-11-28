# LWFC guest pilots (development runs, not registered evidence)

These folders hold the raw outputs of the LWFC development pilots on the QNX 8.0.0 x86_64 VirtualBox guest (2 vCPU, 1 GB) of 2026-11-28. They were made before registration to bring the QNX process set up and to try the fault matrix. `results/lwfc/plan.json` is still a draft (`registered_utc` null), so none of them is a registered result.

- **Origin.** Copied byte for byte from `build/lwfc-pilots-2026-11-28/` of the main checkout, which is an identical copy (`diff -r`) of `build/lwfc-dev/` in the lwfc-integrate worktree where `run_shift.py --pilot` and the drill scripts wrote them. Nothing was re-encoded or recompressed. The `.gz` files are the files the runner wrote.
- **Digests.** `SHA256SUMS` lists all 211 files (`sha256sum -c SHA256SUMS` in this folder). `.gitattributes` keeps `results/lwfc/**` byte-exact (`-text`).
- **Privacy scan.** Before the copy, every file, and the decompressed content of every `.gz`, was scanned for IPv4 addresses, SSH host keys and fingerprints, private key material, e-mail addresses and workstation paths. Nothing was found, so **nothing was redacted** in this copy. `dev-f6d124/bringup.txt` already holds one `<ipv4>` placeholder: the redaction made when that drill was recorded (an unredacted `pidin fds` line; see its plan entry). The guest address appears nowhere: runs record `<guest address from the owner configuration>` or `<guest address>` instead.
- **Clocks.** Every `LWFC1 ... <ms>` value in `super.ndjson`, `bringup.txt`, the journals and `slog2info.txt` is guest `CLOCK_MONOTONIC` (milliseconds) or guest wall time (slog2). `ns` in `super.ndjson`, `actions.ndjson` and `frames.ndjson.gz`, and `t` in `plant.ndjson.gz`, are host monotonic time after the shift start. The two are never subtracted from each other.

## What each folder is

- A `run_shift.py --pilot` run: `run.json`, `shift.json`, `fault.json` (fault cases), `actions.ndjson`, `plant.ndjson.gz`, `frames.ndjson.gz`, `check.json`, and `controller/` with `qnx-build.json`, `super.ndjson`, `snapshot-*.txt`, `slog2info.txt` and `guest/traffic.journal.gz`.
- A drill: one `bringup.txt` with the deployed digests (first 12 hex digits of the guest round-trip SHA-256), every guest command with its exit code, and the `lwfc_super` output lines prefixed `super|`.

`check.json` is the checker's verdict at the time of the pilot (the matrix then in force). To check a pilot again, check a copy (for example `cp -r results/lwfc/pilots/dev-4263ad build/recheck/`), never the folder itself: `check_lwfc.py` writes `check.json` into the folder it checks. The current core (`include/lwfc/*.hpp`) differs from the one these pilots ran, so a re-check of a copy reports the replay provenance as a different core; the recorded data stay what the guest produced then.

## Builds

| Build | ELF SHA-256 (`lwfc_super`, `lwfc_traffic`, `lwfc_cell`, `lwfc_gw`, `lwfc_statusd`) | Used by |
| --- | --- | --- |
| A, first cross-build | `579e5db3bdc94a1b93b19185a3b1a6b63f5c01bc0d0d984308777b8988a1feab`, `9053b0839797cb57cb328ef569f5b64e3f4696674ef9480fd4a7a59dfcfeeb82`, `0dd98a45bde42bcc1abf81ed9d7b6b8fc86df0f68b5487d5dccf306f4e3385e6`, `e0d746dcd66bd989c6b8b0cd12caea7ae677d6ad06fb04b5abc5537cb015e849`, `a929e5133c6b5e660908ce42b577312e63aafb6de4bb126652c2226b40c61eb3` | dev-b8c4bd, dev-08da4e |
| B, rebuilt after the decimal-parse fix (4679ab2); only `lwfc_gw` changed | as A, except `lwfc_gw` `2a40939416fa31c23d108fedaf5aebadc0c84974353e76b3991ad36dc243dcc0` | dev-6eeb07, dev-1b3440 |
| C, lwfc/integrated from b4bfbad on | `ad49ab378e73ccab7fec5cd0cd008c682f1f4eab3cc10ecf9fa55f34be8712f9`, `7506ef66187937b49d25bccb5755055e220ed5c55dbf85cfaef7ad7e093ccf8f`, `fe78a789d91859e008338c4747edd17afff92c13779cd7f258d5cf44cd094212`, `a217ec75460b8a07aadb436bf336bc12d775c13f09c106965ab77de237e660ca`, `f17be90986b1b7812873aa57d98403c2f901ce9d1571b75fdcb0a8cb5f6d4899` | dev-0bc9d1, dev-4263ad, dev-288898 and the 11 fault runs |
| X, experimental, not committed | prefixes only (from `bringup.txt`): `c9b10a9100bc…`, `7506ef661879…` (as C), `098910d5fb57…`, `4c7b9b3a929e…`, `aa0e48a304ef…` | dev-f6d124 |

Full digests come from each run's `controller/qnx-build.json`; for the drills, the prefixes in `bringup.txt` match the builds above.

## Pilots

All on 2026-11-28 (UTC). "Verdict" is `check.json`; for drills, the outcome is read from `bringup.txt`.

| Id | Kind, build | What was tried | Outcome |
| --- | --- | --- | --- |
| dev-b8c4bd | drill, A | Bring-up: deploy, `lwfc_super` start, `pidin`, `/dev/lwfc` views, ESTOP, RESUME and ORDER through `/dev/lwfc/control`, a bad ORDER line, `slog2info -b lwfc` | All six processes READY at SCHED_RR 22/20/20/18/15/10 under `lwfc_super` at 30; the bad line gave exit 1; the buffers are listed in slog2info |
| dev-08da4e | run, A | Smoke shift (`tests/lwfc/shift_smoke.json`, 30 s) | **FAIL** `wire_vs_journal`: the guest's `strtod` is not correctly rounded, so VOBS values parsed one ULP off; fixed in 4679ab2 (exact decimal parse). The journal holds 187 of 6020 VOBS values one ULP off (review of lwfc/integrated) |
| dev-41bfe8 | scratch strtod probe ELF | `strtod` against the exact quotient for 0.000..60.000 | **No retained output.** The result (8384 of 60001 inputs one ULP off on the guest, 0 on the host) was printed to the session only; the indirect evidence is the dev-08da4e journal above |
| dev-6eeb07 | run, B | Smoke shift again | PASS |
| dev-1b3440 | drill, B | `kill -9` of `lwfc_cell door_f`, `lwfc_gw` and `lwfc_traffic`; `kill -STOP`/`-CONT` of `lwfc_traffic`; three traffic deaths in 60 s; a hand-started `lwfc_traffic`; `kill -USR1 lwfc_super` | DEATH `status=signal:9` and SPAWN after the back-off for each; DEATH to READY 569 ms (door_f), 542 ms (gw), 524 ms (traffic); clients timed out while traffic was stopped; OUT_OF_SERVICE after the third death and RESET on SIGUSR1. The impostor drill gave no evidence without logging (added in b4bfbad) |
| dev-0bc9d1 | drill, C | Impostor: `lwfc_traffic` latched OUT_OF_SERVICE, then a second `lwfc_traffic` started from the guest shell took the name | Refused by all three cells, `lwfc_gw` and `lwfc_statusd` (EACCES, parent not `lwfc_super`); after the kill and SIGUSR1 the real `lwfc_traffic` came back; first DEATH to READY 584 ms |
| dev-4263ad | run, C | shift-a, full 600 s | PASS (the first check failed only on replay provenance, which compared `include/lwfc/qnx/qnx.hpp`; fixed in f363e6a, and the same data then passed, including the four tampered copies rejected) |
| dev-288898 | drill, C | Recovery: the dev-4263ad journal (4,691,973 bytes) preloaded, `lwfc_super` started, then `kill -9 lwfc_traffic` | Both incarnations recovered the whole journal (59,112 and 59,257 lines). DEATH to READY 656 ms, SPAWN to READY 92 ms. Journal `fdatasync` max 52,885 µs in the incarnation on the preloaded journal (before the kill), 3,796 µs (1 sync) in the incarnation after it |
| dev-250790 | run, C | Fault door-cell-kill (first matrix) | **FAIL** `expectations`: door_f crossings 0 < 2, a base-shift count the checker had added; CV1 was planned around the door. Matrix revised in 341c647 |
| dev-f416ec | run, C | Fault traffic-stop | PASS |
| dev-75d368 | run, C | Fault traffic-kill (first matrix) | **FAIL** `expectations`: door_f crossings 1 < 2 (base-shift count). Matrix revised in 341c647 |
| dev-00f4f4 | run, C | Fault gw-kill (first matrix) | **FAIL** `fault`: the fleet was not at rest within 1.5 s because `lwfc_gw` was back before the braking vehicle stopped. Matrix revised in 341c647 |
| dev-26c65d | run, C | Fault stale-vobs | PASS |
| dev-0ff092 | run, C | Fault door-obstruction | PASS |
| dev-29f6b8 | run, C | Fault forged (with the second socket's HELLO) | PASS |
| dev-8c7c2c | run, C | Fault door-cell-kill (revised matrix) | PASS |
| dev-cd0d24 | run, C | Fault door-cell-kill-gate (new case) | PASS |
| dev-b377bf | run, C | Fault traffic-kill (revised matrix) | PASS |
| dev-d51002 | run, C | Fault gw-kill (revised matrix) | PASS |
| dev-f6d124 | drill, X | Experimental build with close-on-exec on client connections: `kill -9` of `lwfc_gw`, `lwfc_traffic` and `lwfc_cell lift_w`; slog2 and `pidin fds` | Respawns as before; `lwfc_super` still sends one `_IO_DEVCTL` (dcmd 0x318, `DCMD_CHR_ISATTY`) per connection to `lwfc_traffic`, so the change was reverted. The `pidin fds` listing printed the gateway's socket address in a form `guest.redact()` missed (a.b.c.d.port): fixed in 007c9bf, and this log was redacted then |

DEATH to READY of the first death of a process (0.5 s back-off), all pilots: 524 to 656 ms (dev-1b3440 524, 542, 569; dev-f6d124 545, 568, 583; dev-8c7c2c 582; dev-0bc9d1 584; dev-250790 585; dev-00f4f4 599; dev-cd0d24 601; dev-d51002 601; dev-75d368 605; dev-b377bf 607; dev-288898 656, on the 4.7 MB journal). Second deaths within 60 s (1 s back-off) took 1,065 and 1,095 ms.

## Known defects of this evidence

- **slog2 dumps of 7 runs hold other runs' lines.** slogger2 keeps the buffers of processes that have exited, and the runner then kept every `lwfc*` line. Counted by pid (`lwfc_super` plus its SPAWN pids, from `super.ndjson`): dev-08da4e 33 of 71 lines, dev-75d368 53 of 110, dev-00f4f4 99 of 152, dev-0ff092 49 of 94, dev-8c7c2c 49 of 94, dev-cd0d24 100 of 150 and dev-b377bf 129 of 186 belong to other runs; the other seven dumps hold only their own run. The files are kept as recorded. Later runs keep only their own processes (`run_shift.py` `slog2_for_run`; `tests/test_lwfc_slog2.py` checks the filter on these dumps).
- **dev-41bfe8 has no output** (see the table).
- These pilots ran the core before the fixes of lwfc/hardened (door travel completion, breach hold, wait-for cycles), so they are not evidence for those fixes.
