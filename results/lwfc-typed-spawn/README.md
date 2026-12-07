# LWFC with per-role security types and a gateway latency line: guest demonstrations, 2026-12-07

**Demonstration, not registered.** Six development pilots on the policy development guest `loadwise-lwfc-dev` (QNX 8.0.0, the guest of [results/lwfc-dev-guest](../lwfc-dev-guest/README.md)). They do not come from the guest of the registered runs, and the programs they ran are not the registered build.

**The sources are not on main.** The pilots ran a build of branch `feat/judge-ready-qnx-hardening` at `e5e31701aa0a44bb9cf256cbe48b9bc5ae316556`, which changes four sources of the registered build. [`sources/`](sources/) holds those four files as built; the other 21 sources are those of the registered build ([review notes](../../docs/REVIEW_QNX_HARDENING.md)). Since later that day the same four files are on main, byte for byte, as part of an overlay beside the registered sources ([runtime/lwfc/next](../../runtime/lwfc/next/README.md)).

## What the branch adds, and what ran

1. **`lwfc_gw` measures its own handling time.** For each answered request it records the time from `recvfrom()` to the last `sendto()` of the reply on `ClockCycles()`, and prints the figures on a `LATENCY` line after every `STATS` and `STOP` line.
2. **`lwfc_super` can spawn each child into its own security type.** With `LWFC_TYPED_SPAWN=1` it calls `secpol_posix_spawnattr_settypeid()` with a derive name per role, and does not start a child whose type cannot be set. [`policy/lwfc-roles.secpol`](policy/lwfc-roles.secpol) is the reviewed per-role floor `runtime/lwfc/policy/lwfc.secpol` plus io-sock's ability `network/jailroot` for `lwfc_gw_t` alone.

| Run | Shift | Policy | Check | Orders done | Journal lines replayed | Processes in their role type |
| --- | --- | --- | --- | --- | --- | --- |
| [latency-smoke-20261207t161956z](runs/latency-smoke-20261207t161956z/) | smoke, 30 s | no policy, typed spawn off | PASS | 1 of 1 | 3,026, MATCH, 1 incarnation | – |
| [latency-shift-a-20261207t162047z](runs/latency-shift-a-20261207t162047z/) | shift-a, 600 s | no policy, typed spawn off | PASS | 12 of 12 | 59,565, MATCH, 1 incarnation | – |
| [roles-smoke-20261207t163740z](runs/roles-smoke-20261207t163740z/) | smoke, 30 s | per-role policy, typed spawn | PASS | 1 of 1 | 3,048, MATCH, 1 incarnation | 4 of 7 (16-character type column, see below) |
| [roles-smoke-20261207t163916z](runs/roles-smoke-20261207t163916z/) | smoke, 30 s | per-role policy, typed spawn | PASS | 1 of 1 | 3,029, MATCH, 1 incarnation | 7 of 7 |
| [roles-shift-a-20261207t164005z](runs/roles-shift-a-20261207t164005z/) | shift-a, 600 s | per-role policy, typed spawn | PASS | 12 of 12 | 59,315, MATCH, 1 incarnation | 7 of 7 |
| [roles-shift-f-traffic-kill-20261207t165012z](runs/roles-shift-f-traffic-kill-20261207t165012z/) | shift-f with traffic-kill, 180 s | per-role policy, typed spawn | PASS | 4 of 4 | 17,758, MATCH, 2 incarnations | 7 of 7 |

Every run is a `run_shift.py` pilot (`purpose` "guest development pilot (not registered evidence)") with its own `check.json` from `check_lwfc.py`. The four runs under the policy also hold `policy.json`.

## Per-role types under a pushed policy

- **The policy.** `default-permissive.secpol`, `lwfc-roles.secpol` and the development guest's `sshd-privsep.secpol`, compiled on the host with `secpolcompile -m`, twice to the same 1,920 bytes (SHA-256 `645adfce3c2a89e5…`, policy id `0x6640a49b`). `lwfc_image.py push` copied it to the guest and pushed it; no policy was in force before ([push record](push/push-p1-roles-sshd3-mutable-20261207t163658z.json)).
- **Seven processes, seven types.** In the snapshot of each run, taken after every READY line and before the plant paired, `lwfc_super` is of type `lwfc_super_t` and each of its six children of its own role type: `lwfc_traffic_t`, `lwfc_cell_door_f_t`, `lwfc_cell_lift_w_t`, `lwfc_cell_conveyor_b_t`, `lwfc_gw_t` and `lwfc_statusd_t`. `lwfc_super`'s START line reports `typed_spawn=1`, and each SPAWN line names the derive name it used.
- **The set does its job under them.** The smoke shift, the 600 s shift-a (12 of 12 orders) and the traffic-kill case all pass the checker, and every journal replays without a mismatch.
- **A respawned process gets its type again.** In the traffic-kill run `lwfc_super` spawned `lwfc_traffic` a second time with `derive=traffic` (attempt 2), and the journal has two incarnations. The type snapshot was taken before the kill, so the respawned process is not in it.
- **Only the gateway's type reaches the network stack.** With the policy in force, `ifconfig lo0` was run once under each role type ([transcript](probes/socket-probes.jsonl)):

| Command | Output |
| --- | --- |
| `ifconfig lo0` | untyped_root exit=0 |
| `on -T lwfc_gw_t ifconfig lo0` | lwfc_gw_t exit=0 |
| `on -T lwfc_traffic_t ifconfig lo0` | lwfc_traffic_t exit=1 ifconfig: interface lo0 does not exist |
| `on -T lwfc_cell_door_f_t ifconfig lo0` | lwfc_cell_door_f_t exit=1 ifconfig: interface lo0 does not exist |
| `on -T lwfc_cell_lift_w_t ifconfig lo0` | lwfc_cell_lift_w_t exit=1 ifconfig: interface lo0 does not exist |
| `on -T lwfc_cell_conveyor_b_t ifconfig lo0` | lwfc_cell_conveyor_b_t exit=1 ifconfig: interface lo0 does not exist |
| `on -T lwfc_statusd_t ifconfig lo0` | lwfc_statusd_t exit=1 ifconfig: interface lo0 does not exist |
| `on -T lwfc_super_t ifconfig lo0` | lwfc_super_t exit=1 ifconfig: interface lo0 does not exist |

The policy grants io-sock's ability `network/jailroot` to `lwfc_gw_t` only. Under each of the six other types `ifconfig` finds no `lo0`; untyped root and `lwfc_gw_t` do. On December 2 the gateway could not open its UDP socket in a type without that ability ([development guest records](../lwfc-dev-guest/README.md)).

## Gateway handling time on the guest

The last `LATENCY` line of each run, cumulative since the gateway's READY line, in µs:

| Run | VOBS answered | VOBS → VCMD p50 / p95 / p99 / max | COBS answered | COBS → CCMD p50 / p95 / p99 / max |
| --- | --- | --- | --- | --- |
| latency-smoke-20261207t161956z | 1,505 | 156 / 584 / 966 / 2,498 | 903 | 84 / 298 / 442 / 747 |
| latency-shift-a-20261207t162047z | 30,005 | 134 / 456 / 726 / 5,508 | 18,003 | 82 / 290 / 458 / 2,248 |
| roles-smoke-20261207t163740z | 1,505 | 124 / 482 / 926 / 2,192 | 903 | 66 / 276 / 418 / 695 |
| roles-smoke-20261207t163916z | 1,505 | 142 / 546 / 864 / 2,147 | 903 | 80 / 330 / 578 / 983 |
| roles-shift-a-20261207t164005z | 30,005 | 118 / 390 / 640 / 2,659 | 18,003 | 80 / 248 / 400 / 1,827 |
| roles-shift-f-traffic-kill-20261207t165012z | 8,975 | 124 / 530 / 1,048 / 3,980 | 5,403 | 60 / 288 / 518 / 1,190 |

The registered study lists as a limit that "the per-message guest latency from VOBS receipt to VCMD send was not measured". These are such measurements, on another guest and with another build of two programs. Only answered requests are counted. The percentiles are upper edges of 2 µs bins, as for the `MsgSend` figures.

## The build

`python runtime/lwfc/build_lwfc.py --qnx-target gcc_ntox86_64` on the branch, with the QNX SDP 8.0 `q++`, without a warning. Every run carries the build receipt as `controller/qnx-build.json`.

| Program | ELF SHA-256 | Against the registered build |
| --- | --- | --- |
| `lwfc_super` | `e55ad37bf2a5b6894d35913da03dec54083fd1bf6b1dbedf8faa3f7b9c12ce64` | changed (typed spawn, links `-lsecpol`) |
| `lwfc_gw` | `897c27c7458974dda4fd77d82befef01d7f4f5f94be762db565902fd9269a5d9` | changed (`LATENCY`) |
| `lwfc_traffic` | `57f3b89df83678ae64e67b6a22c487095ea69c428a4166604bfe4976766af97f` | the registered ELF |
| `lwfc_cell` | `f5438faadb50090a2a5383dc42f44dfb45d75d7a0fd85ac5d36f035ca52788b9` | the registered ELF |
| `lwfc_statusd` | `3f35cff1eaf3370d815fb7e8ebcb83d4199c088d556baa3d6bbd2e2c58befef0` | the registered ELF |

## What these records do not show

- **No rule was tested by breaking it, except the socket.** The runs show that the set works under the per-role policy, and the probe shows that six types get no interface. No process tried a connection or a path that the policy does not allow. Later the same day a probe did that for the channel rules, under the same policy ([results/lwfc-next](../lwfc-next/README.md#the-channel-rules-tested-by-breaking-them)).
- **`policy.json` describes the start command incompletely.** The runs were started by [`tools/roles_shift.py`](tools/roles_shift.py), a subclass of `runtime/lwfc/policy_shift.py`. `start_command.sent` is what was sent, with `export LWFC_TYPED_SPAWN=1`; the sentence in `start_command.change` is `policy_shift.py`'s own and does not mention the export. `all_of_type` is false in every run, because `policy_shift.py` expects one type for all seven; `all_of_role_type` is the runner's own check.
- **The first run's snapshot cut the type names.** `pidin -f a_n` prints 16 characters of a type, so `roles-smoke-20261207t163740z` recorded `lwfc_cell_door_f`, `lwfc_cell_lift_w` and `lwfc_cell_convey` and counted 4 of 7. Its `policy.json` keeps that problem. From the second run on the snapshot asks for a 32-character column.
- **Root only.** The services ran as root with locked abilities. The `-U` path fails on this guest for another reason ([results/lwfc-nonroot](../lwfc-nonroot/README.md)). That is the registered build; the next build runs off root, though not together with typed spawn ([results/lwfc-next](../lwfc-next/README.md#off-root)).
- **One guest, one day, development pilots.** The timing figures are those of a VirtualBox guest whose timers are irregular ([results/rt-latency](../rt-latency/dev-guest-20261207/README.md)). Nothing here changes a registered result.

## Files

| Path | Content |
| --- | --- |
| `runs/<run>/` | Each run folder as `run_shift.py` wrote it, with `policy.json` for the runs under the policy |
| `policy/` | `lwfc-roles.secpol` as pushed and the compiled policy |
| `push/` | The push record of `lwfc_image.py push` |
| `probes/socket-probes.jsonl` | The probe commands and their output, with the host's UTC time |
| `sources/` | The four changed sources, byte for byte (LF) as the build receipt records them |
| `tools/roles_shift.py` | The runner |
| `SHA256SUMS` | SHA-256 of every file here |
