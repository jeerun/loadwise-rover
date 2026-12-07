# The next LWFC build on the guest: off root, one type per process, and the channel rules, 2026-12-07

**Demonstration, not registered.** Ten development pilots on the policy development guest `loadwise-lwfc-dev` (QNX 8.0.0, the guest of [results/lwfc-dev-guest](../lwfc-dev-guest/README.md)), nine in one boot (`BootTime: Dec 07 21:32:58 UTC 2026` in each run's `controller/pidin-info.txt`) and the last after a restart of the guest (`BootTime: Dec 07 22:10:46 UTC 2026`). They do not come from the guest of the registered runs, and the programs they ran are not the registered build. Nothing here changes a registered result.

**The sources are on main, beside the registered ones.** The pilots ran the next build: the registered sources with the six files of [`runtime/lwfc/next/overlay/`](../../runtime/lwfc/next/overlay/) laid over them ([how and why](../../runtime/lwfc/next/README.md)). The registered sources themselves are unchanged.

## What the next build adds

1. **The services work off root.** With `-U`, the registered build's services dropped root and then refused each other ([the failed pilot](../lwfc-nonroot/README.md)). The next build's `drop_root()` keeps one more ability, `PROCMGR_AID_XPROCESS_QUERY`, for the user it drops to.
2. **`lwfc_super` can spawn each child into its own security type** (`LWFC_TYPED_SPAWN=1`), from branch `feat/judge-ready-qnx-hardening`.
3. **`lwfc_gw` prints a `LATENCY` line** with its own handling time of answered requests, from the same branch.

Points 2 and 3 first ran as a build of the branch ([results/lwfc-typed-spawn](../lwfc-typed-spawn/README.md)). Here they run together with point 1, built from main.

| Run | Shift | Services run as | Policy | Check | Orders done | Journal lines replayed | Processes in their role type |
| --- | --- | --- | --- | --- | --- | --- | --- |
| [next-smoke-20261207t213308z](runs/next-smoke-20261207t213308z/) | smoke, 30 s | root | none, typed spawn off | PASS | 1 of 1 | 3,050, MATCH, 1 incarnation | – |
| [next-nonroot-smoke-20261207t213342z](runs/next-nonroot-smoke-20261207t213342z/) | smoke, 30 s | user 100 | none, typed spawn off | PASS | 1 of 1 | 3,070, MATCH, 1 incarnation | – |
| [next-nonroot-shift-a-20261207t213426z](runs/next-nonroot-shift-a-20261207t213426z/) | shift-a, 600 s | user 100 | none, typed spawn off | PASS | 12 of 12 | 59,220, MATCH, 1 incarnation | – |
| [next-nonroot-traffic-kill-20261207t214433z](runs/next-nonroot-traffic-kill-20261207t214433z/) | shift-f with traffic-kill, 180 s | user 100 | none, typed spawn off | PASS | 4 of 4 | 17,652, MATCH, 2 incarnations | – |
| [next-roles-smoke-20261207t214808z](runs/next-roles-smoke-20261207t214808z/) | smoke, 30 s | root | per-role policy, typed spawn | PASS | 1 of 1 | 3,035, MATCH, 1 incarnation | 7 of 7 |
| [next-roles-traffic-kill-20261207t214843z](runs/next-roles-traffic-kill-20261207t214843z/) | shift-f with traffic-kill, 180 s | root | per-role policy, typed spawn | PASS | 4 of 4 | 17,691, MATCH, 2 incarnations | 7 of 7 |
| [next-roles-probe-20261207t215647z](runs/next-roles-probe-20261207t215647z/) | smoke, 30 s | root | per-role policy, typed spawn | PASS | 1 of 1 | 3,045, MATCH, 1 incarnation | 7 of 7 |
| [next-roles-probe-20261207t215801z](runs/next-roles-probe-20261207t215801z/) | smoke, 30 s | root | per-role policy, typed spawn | PASS | 1 of 1 | 3,067, MATCH, 1 incarnation | 7 of 7 |
| [next-roles-shift-a-20261207t215930z](runs/next-roles-shift-a-20261207t215930z/) | shift-a, 600 s | root | per-role policy, typed spawn | PASS | 12 of 12 | 59,352, MATCH, 1 incarnation | 7 of 7 |
| [next-nonroot-users-20261207t221058z](runs/next-nonroot-users-20261207t221058z/) | smoke, 30 s | user 100 | none, typed spawn off | PASS | 1 of 1 | 3,043, MATCH, 1 incarnation | – |

Every run is a `run_shift.py` pilot (`purpose` "guest development pilot (not registered evidence)") with its own `check.json` from `check_lwfc.py`. The runs under the policy also hold `policy.json`.

## Off root

- **Every service reports user 100.** In the 4 runs started with `-U 100`, `lwfc_super`'s START line says `user=100`, and every READY line of `lwfc_traffic`, the three cells, `lwfc_gw` and `lwfc_statusd` says `abilities=dropped_to_user,uid=100`. `lwfc_super` itself stays root: it needs its spawn abilities to start and respawn the set.
- **Seen from outside.** While `next-nonroot-users-20261207t221058z` ran, `pidin users` on the guest listed `lwfc_super` with user, effective user, group and effective group 0, and each of its six children with 100 for all four ([transcript](probes/users.jsonl), pids as in the run's READY lines).
- **No client refused a server.** No run has an `OWNER_LOST` line with errno 13, and every `STATS` and `STOP` line that counts untrusted servers says `untrusted=0`. The failed pilot of the registered build had 70 refusals in its system log and failed six checks.
- **The set did its job.** The 600 s shift-a finished 12 of 12 orders, and its gateway received 48,009 frames, sent 51,313 and dropped 0. Every journal replays without a mismatch.
- **A respawned service drops root again.** In the traffic-kill run the second `lwfc_traffic` also reports `uid=100`, the journal has two incarnations, and the check passes. The gateway's one `OWNER_LOST` there has errno 9: the killed server, which the fault intends. Its 30 dropped frames are 5 OWNER_REFUSED, 25 OWNER_UNAVAILABLE, all from the time without `lwfc_traffic`.
- **`check_nonroot.py --user 100` passes each of these runs**, and still rejects the failed pilot and a registered root run.

| Run | READY lines as user 100 | Gateway frames received | sent | dropped | `OWNER_LOST` |
| --- | --- | --- | --- | --- | --- |
| next-nonroot-smoke-20261207t213342z | 6 | 2,416 | 2,462 | 7 | none |
| next-nonroot-shift-a-20261207t213426z | 6 | 48,009 | 51,313 | 0 | none |
| next-nonroot-traffic-kill-20261207t214433z | 7 | 14,409 | 15,099 | 30 | errno 9 |
| next-nonroot-users-20261207t221058z | 6 | 2,416 | 2,462 | 7 | none |

The smoke shift sends seven forged frames that the gateway must drop. Its 7 drops are one each of `FOREIGN_SENDER`, `FRAMING`, `RANGE`, `SEQUENCE`, `UNKNOWN_RUN`, `UNPAIRED`, `WRONG_DIRECTION`.

No policy was in force for these runs. `secpol -Q` read `policy id:0` after the first three and before the push below, in the same boot ([push record](push/push-p1-roles-sshd3-mutable-20261207t214759z.json)), and again during the fourth, after the restart ([transcript](probes/users.jsonl)).

## One type per process

- **The policy.** The compiled policy of [results/lwfc-typed-spawn](../lwfc-typed-spawn/README.md) (`p1-roles-sshd3-mutable.bin`, 1,920 bytes, SHA-256 `645adfce3c2a89e5…`, policy id `0x6640a49b`) was pushed again in the first boot, after the first four runs. [`lwfc-roles.secpol`](../../runtime/lwfc/next/policy/lwfc-roles.secpol) on main has a newer status comment and the same rules: compiled on the host on 2026-12-07 with the same two other texts, it gave the same 1,920 bytes.
- **Seven processes, seven types.** In the snapshot of each of the 5 runs under the policy, `lwfc_super` is of type `lwfc_super_t` and each of its six children of its own role type. `lwfc_super`'s START line reports `typed_spawn=1`, and each SPAWN line names its derive name.
- **The set does its job under them.** The smoke shift, the 600 s shift-a (12 of 12 orders) and the traffic-kill case pass the checker, and every journal replays without a mismatch.
- **A respawned process is spawned by its derive name again.** In the traffic-kill run `lwfc_super` spawned `lwfc_traffic` a second time with `derive=traffic` (attempt 2). The type snapshot was taken before the kill, so the respawned process is not in it.

## The channel rules, tested by breaking them

The earlier records said that no connection rule had been tested by breaking it. This probe does that. [`nameprobe`](probes/nameprobe.cpp) calls `name_open()` on each of the four LWFC server names and closes the connection again. It sends no request. While `next-roles-probe-20261207t215801z` ran, it was started once under each role type with `on -T`, and once from the root shell without a type ([script](probes/np.sh), [transcript](probes/channel-probes.jsonl)):

| Type of the probe | `lwfc_traffic` | `lwfc_cell_door_f` | `lwfc_cell_lift_w` | `lwfc_cell_conveyor_b` |
| --- | --- | --- | --- | --- |
| `lwfc_gw_t` | connected | connected | connected | connected |
| `lwfc_statusd_t` | connected | **refused**, `EPERM` | **refused**, `EPERM` | **refused**, `EPERM` |
| `lwfc_cell_door_f_t` | connected | **refused**, `EPERM` | **refused**, `EPERM` | **refused**, `EPERM` |
| `lwfc_cell_lift_w_t` | connected | **refused**, `EPERM` | **refused**, `EPERM` | **refused**, `EPERM` |
| `lwfc_cell_conveyor_b_t` | connected | **refused**, `EPERM` | **refused**, `EPERM` | **refused**, `EPERM` |
| `lwfc_traffic_t` | **refused**, `EPERM` | **refused**, `EPERM` | **refused**, `EPERM` | **refused**, `EPERM` |
| `lwfc_super_t` | connected | **refused**, `EPERM` | **refused**, `EPERM` | **refused**, `EPERM` |
| none (the root shell, type `-`) | connected | connected | connected | connected |

- **The kernel allowed exactly what the policy allows.** `lwfc-roles.secpol` has 9 `channel connect` pairs: the gateway to all four servers, and `lwfc_super`, `lwfc_statusd` and each cell to `lwfc_traffic`. Those 9 probes connected. The other 19 were refused with `EPERM`.
- **A type has no access to its own kind.** A second process of type `lwfc_traffic_t` could not connect to `lwfc_traffic`, and a process of a cell's type could not connect to that cell: the policy has no rule for it, and the servers never connect to themselves by name.
- **The probed processes are those of the run.** The transcript's `pidin` listing shows the seven processes with their types, and their pids are those of the run's READY lines. The run passed its check with the probe running beside it.
- **Without a server the answer is another one.** The first attempt, during `next-roles-probe-20261207t215647z`, started the probe only after the set had stopped, through a mistake in the session's waiting loop. Every one of its 32 probes got `ENOENT` ([transcript](probes/channel-probes-after-stop.jsonl)). It is kept as the control: `EPERM` above is the policy's answer, not that of a missing name.

## Gateway handling time on the guest

The last `LATENCY` line of each run, cumulative since the gateway's READY line, in µs:

| Run | VOBS answered | VOBS → VCMD p50 / p95 / p99 / max | COBS answered | COBS → CCMD p50 / p95 / p99 / max |
| --- | --- | --- | --- | --- |
| next-smoke-20261207t213308z | 1,505 | 118 / 370 / 716 / 3,519 | 903 | 82 / 266 / 490 / 686 |
| next-nonroot-smoke-20261207t213342z | 1,505 | 118 / 400 / 644 / 1,239 | 903 | 84 / 290 / 472 / 860 |
| next-nonroot-shift-a-20261207t213426z | 30,005 | 130 / 414 / 650 / 3,212 | 18,003 | 82 / 268 / 424 / 1,317 |
| next-nonroot-traffic-kill-20261207t214433z | 8,975 | 156 / 556 / 904 / 4,799 | 5,403 | 84 / 286 / 464 / 1,120 |
| next-roles-smoke-20261207t214808z | 1,505 | 148 / 558 / 854 / 4,191 | 903 | 84 / 324 / 536 / 703 |
| next-roles-traffic-kill-20261207t214843z | 8,975 | 162 / 546 / 894 / 2,659 | 5,403 | 86 / 292 / 492 / 1,057 |
| next-roles-probe-20261207t215647z | 1,505 | 108 / 352 / 484 / 922 | 903 | 54 / 188 / 334 / 562 |
| next-roles-probe-20261207t215801z | 1,505 | 110 / 316 / 486 / 796 | 903 | 56 / 202 / 334 / 883 |
| next-roles-shift-a-20261207t215930z | 30,005 | 118 / 398 / 640 / 5,896 | 18,003 | 82 / 260 / 396 / 1,084 |
| next-nonroot-users-20261207t221058z | 1,505 | 116 / 456 / 744 / 1,755 | 903 | 60 / 246 / 428 / 832 |

Only answered requests are counted. The percentiles are upper edges of 2 µs bins. These are figures of a VirtualBox guest whose timers are irregular ([results/rt-latency](../rt-latency/dev-guest-20261207/README.md)); they say nothing about the guest of the registered runs.

## The build

`python runtime/lwfc/next/build_next.py --qnx-target gcc_ntox86_64` with the QNX SDP 8.0 `q++`, without a warning. Every run carries the build receipt as `controller/qnx-build.json`. Its source digests are those of the overlay for 5 files (`include/lwfc/qnx/period.hpp`, `include/lwfc/qnx/qnx.hpp`, `runtime/lwfc/build_lwfc.py`, `runtime/lwfc/lwfc_gw.cpp`, `runtime/lwfc/lwfc_super.cpp`) and those of the registered build for the other 20. The sixth overlay file, `tests/lwfc/test_lwfc_qnx.cpp`, is a host test and not part of the QNX build.

| Program | ELF SHA-256 | Against the earlier builds |
| --- | --- | --- |
| `lwfc_super` | `e55ad37bf2a5b6894d35913da03dec54083fd1bf6b1dbedf8faa3f7b9c12ce64` | equal to the build of the branch |
| `lwfc_traffic` | `5618e559c7f5164d129ddf46d8cad1d475357e1b7ecdb47bd47bb0398ee436e9` | differs from both earlier builds |
| `lwfc_cell` | `826112b224998501c0d9bf746524999eb29fa0dfb39fc983d3c2ab0f153837bb` | differs from both earlier builds |
| `lwfc_gw` | `c6b329de43cc445612761d5e14c11c59a4673321455d28d7d8dfc0e18902a344` | differs from both earlier builds |
| `lwfc_statusd` | `b0eb0a9b6872dc4effedecb78586122649a6693e242b16b3fe69cbcba96c03f3` | differs from both earlier builds |

None of the five is a registered ELF: `qnx.hpp` is part of every program. `lwfc_super` never calls `drop_root()`, and its ELF is byte for byte the one built from the branch.

## What these records do not show

- **Off root and typed spawn were not combined.** The off-root runs had no policy, and the runs under the policy ran as root. `lwfc-roles.secpol` grants its abilities to root only.
- **The probe opens a connection and sends nothing.** It shows the kernel's connect rule. It does not exercise the servers' own check of who may send which request.
- **A process without a type is not confined.** The root shell connected to all four servers. The policy restricts the LWFC types; the rest of this guest runs under `default-permissive.secpol`.
- **One probe run.** Each of the 32 probes ran once, in one run, on one day.
- **`policy.json` describes the start command incompletely.** As in results/lwfc-typed-spawn: `start_command.sent` is what was sent, with `export LWFC_TYPED_SPAWN=1`; the sentence in `start_command.change` is `policy_shift.py`'s own and does not mention the export. `all_of_type` is false, because `policy_shift.py` expects one type for all seven; `all_of_role_type` is the runner's check ([`roles_shift.py`](../../runtime/lwfc/next/roles_shift.py)).
- **One guest, one day, development pilots.** No run here is from the guest of the registered runs, and none was repeated on another day.

## Files

| Path | Content |
| --- | --- |
| `runs/<run>/` | Each run folder as `run_shift.py` wrote it, with `policy.json` for the runs under the policy |
| `push/` | The push record of `lwfc_image.py push` |
| `probes/nameprobe.cpp`, `probes/np.sh` | The probe's source as built with `q++`, and the script that ran it |
| `probes/channel-probes.jsonl` | The probe's output during the run, with the host's UTC time |
| `probes/channel-probes-after-stop.jsonl` | The first attempt, after the set had stopped |
| `probes/users.sh`, `probes/users.jsonl` | The outside listing of users during an off-root run |
| `SHA256SUMS` | SHA-256 of every file here |

`python -m scripts.check_qnx_demonstrations --negative` checks this folder: every sum, the tables above against the records, each run against its build receipt and the overlay, the probe table against the policy's rules, and tampered copies that must each be rejected.
