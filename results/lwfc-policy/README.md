# LWFC security policy floor

**Status: designed and compiled on the host; never pushed to a guest; enforcement not tested.**

Host evidence only. The Windows build host compiled a QNX 8.0 security policy for the LWFC process set with the SDP's `secpolcompile`. No QNX guest was contacted, no policy was pushed anywhere, and nothing in this folder was started or measured on a QNX target. The registered LWFC runs ([plan and runs](../lwfc/README.md)) ran without any security policy and remain the evidence for the control behaviour; this folder changes none of their files. No security policy is enforced on any LoadWise guest.

## What exists

| File | What it is |
|---|---|
| [`runtime/lwfc/policy/lwfc.secpol`](../../runtime/lwfc/policy/lwfc.secpol) | The per-role policy (P2): one type per process role, connect and attach rules for exactly what the code does, the abilities each role uses, and `derive_type` rules for spawning each child into its role type. |
| [`runtime/lwfc/policy/lwfc-single.secpol`](../../runtime/lwfc/policy/lwfc-single.secpol) | The single-type variant (P2) for the unchanged, registered ELFs: `lwfc_super` started with `on -T lwfc_t`, every child inheriting `lwfc_t`. It confines the set as a whole, with no separation between roles. |
| [`runtime/lwfc/policy/default-permissive.secpol`](../../runtime/lwfc/policy/default-permissive.secpol) | The P1 add-on, compiled before either base file: untyped processes (type `default`) may still attach and link any path after a push. Without it (P2) they may attach and link nothing. |
| [`runtime/lwfc/policy/compile_policy.py`](../../runtime/lwfc/policy/compile_policy.py) | Compiles every variant twice with the SDP's `secpolcompile` from LF copies in a temporary folder and writes the receipt; it never overwrites a receipt. `--check` compiles again and compares. |
| [`compile-receipt.json`](compile-receipt.json) | The receipt: the tool, its SDP package version and digests, every command, the LF digests of the sources, both output digests of every variant and the compiler behaviour the text relies on. No compiled policy is kept; only digests are. |
| [`tests/test_lwfc_policy.py`](../../tests/test_lwfc_policy.py) | The check of the policy text against the unchanged sources, in both directions, with negative cases. |

Nothing else was made: no image or `mkqnximage` snippet, no change to any LWFC source, ELF, runner, checker, plan, page or receipt, no guest session, and no compiled policy in the repository.

## How the rules follow from the code

`tests/test_lwfc_policy.py` reads the unchanged sources: the spawn table (`include/lwfc/qnx/supervision.hpp`), the names given to `name_attach()` and to `qnx::Client` (`name_open()`, then `MsgSend()` under `TimerTimeout`), the `/dev/lwfc` paths of `resmgr_attach()`, the channel flags, the scheduling priorities and the `procmgr_ability()` calls. It checks that the clients it finds are exactly the senders the servers' own user-space checks admit (`Authority::may_send` in `include/lwfc/qnx/services.hpp`, and the cells' gateway check), and it builds the table below; the test requires this README to contain the table exactly as its reader produces it.

<!-- ipc-graph:begin -->
| Process (role) | Type in `lwfc.secpol` | Connects to (`qnx::Client`) | Attaches | Abilities the code uses |
|---|---|---|---|---|
| `lwfc_super` | `lwfc_super_t` | `lwfc_traffic` | nothing | `map_fixed`, `mem_lock`, `pgrp`, `prot_exec`, `settypeid`, `spawn` |
| `lwfc_traffic` | `lwfc_traffic_t` | nothing | `/dev/name/local/lwfc_traffic` | `map_fixed`, `mem_lock`, `prot_exec`, `public_channel` |
| `lwfc_cell.door_f` | `lwfc_cell_door_f_t` | `lwfc_traffic` | `/dev/name/local/lwfc_cell_door_f` | `map_fixed`, `mem_lock`, `prot_exec`, `public_channel` |
| `lwfc_cell.lift_w` | `lwfc_cell_lift_w_t` | `lwfc_traffic` | `/dev/name/local/lwfc_cell_lift_w` | `map_fixed`, `mem_lock`, `prot_exec`, `public_channel` |
| `lwfc_cell.conveyor_b` | `lwfc_cell_conveyor_b_t` | `lwfc_traffic` | `/dev/name/local/lwfc_cell_conveyor_b` | `map_fixed`, `mem_lock`, `prot_exec`, `public_channel` |
| `lwfc_gw` | `lwfc_gw_t` | `lwfc_cell.conveyor_b`, `lwfc_cell.door_f`, `lwfc_cell.lift_w`, `lwfc_traffic` | nothing | `map_fixed`, `mem_lock`, `prot_exec` |
| `lwfc_statusd` | `lwfc_statusd_t` | `lwfc_traffic` | `/dev/lwfc/cells`, `/dev/lwfc/control`, `/dev/lwfc/fleet`, `/dev/lwfc/orders` | `map_fixed`, `mem_lock`, `pathspace`, `prot_exec`, `public_channel` |
<!-- ipc-graph:end -->

- **Types.** A role's type is its role name with `.` replaced by `_` and `_t` appended; its derive name is the role name without `lwfc_`.
- **Connect rules.** One rule per client and server pair of the table, and no other. A process's connections to its own channel (the timer side channels, `lwfc_statusd`'s `message_connect()`) need no rule, and `lwfc_super`'s own channel is `_NTO_CHF_PRIVATE`. Channels of the untyped system servers (procnto for `/proc` and `/dev/name`, slogger2, io-sock, the file system of the run folder) have type `default`, which any type may connect to.
- **Attach rules.** One per name or path a role registers. They carry no file-type prefix, so each covers `_FTYPE_ANY`, which `lwfc_statusd`'s `resmgr_attach()` uses; `secpolcompile` rejects `name:` and `name+:` (receipt block below). No `allow_link` rule: no LWFC process makes a procmgr link.
- **Abilities**, granted to root only (no `nonroot`): `prot_exec` and `map_fixed` for the dynamic loader of every process (the services' own lockdown keeps exactly these two besides `CHANNEL_CONNECT`); `mem_lock` for `qnx::lock_memory()`; `spawn` and `pgrp` for `lwfc_super`'s `posix_spawn()` with `POSIX_SPAWN_SETPGROUP`; `settypeid`, which `lwfc_super`'s own LOCKDOWN keeps; `public_channel` for every process that creates a public channel; `pathspace` for `lwfc_statusd`'s `resmgr_attach()`. No priority ability, because every SCHED_RR priority of the spawn table and of `lwfc_super` is within the unprivileged range, and no network ability, because `lwfc_gw`'s UDP port is not a privileged port; the test checks both against the code. `lwfc_super_t` gets none of the root abilities that `lwfc_super`'s LOCKDOWN denies.
- **Derive rules**, per-role variant only: `derive_type lwfc_super_t <name> <type>` for every spawn-table entry, and `settypeid` of `lwfc_super_t` names exactly the derived types.
- **The single type.** `lwfc-single.secpol` maps every role to `lwfc_t`: the union of the attaches and the abilities, one `lwfc_t` to `lwfc_t` connect rule, `settypeid` for `lwfc_t` only and no derive rule. The test checks that the per-role rules collapse to it.
- **The P1 add-on** names type `default` only: `allow_attach default /...;` and `allow_link default /...;`.

The negative cases of the test tamper with in-memory copies of the policy text (a missing connect, an extra connect between cells, an attach for `lwfc_gw`, a missing `pathspace`, an extra ability, a wrong derive target, a widened `settypeid` range, a procmgr link, rules for type `default` in a P2 file, `nonroot`, a file-type prefix, an extra type, an unknown statement) and require the check to name each change.

## Compile receipt

<!-- compile-receipt:begin -->
Generated from [compile-receipt.json](compile-receipt.json) by `python runtime/lwfc/policy/compile_policy.py --readme-block`; `tests/test_lwfc_policy.py` requires this block to equal the receipt.

Compiled on the build host at 2026-12-01T19:33:49Z (host UTC) with `secpolcompile` (`host/win64/x86_64/usr/bin/secpolcompile.exe`, 859498 bytes, SHA-256 `a4fd116353bfdbd33afccc752ad3f8c44ce1dc63b8cc609231c46ca70caddba1`) from the QNX SDP 8.0 package `com.qnx.qnx800.host.win.x86_64.secpol` version `0.6.0.06031T202610011839L` (8.0 Build 6031 - October 1, 2026). Its SHA-512 equals the digest in the package's own metadata. Each variant was compiled twice from LF copies of its sources; both outputs were identical every time.

| Variant | Sources, in compile order | Mutable (`-m`) | Bytes | SHA-256 of both outputs |
|---|---|---|---:|---|
| `p2-per-role` | `lwfc.secpol` | no | 1600 | `c16534ffb531fc2daf0e66c722832b64eb49f56c6490fd63670c478bd13221ad` |
| `p1-per-role` | `default-permissive.secpol`, `lwfc.secpol` | no | 1728 | `4330b13c0a5c09c6ccada8b0a7f03ea0b51920669751d046d9fe7b6c9ee3214c` |
| `p2-single` | `lwfc-single.secpol` | no | 640 | `735e3803ce6ed980eb0c2f6db67434384de3dcc538bdee3e312c385cbdba5107` |
| `p1-single` | `default-permissive.secpol`, `lwfc-single.secpol` | no | 768 | `edc94d0297b2e1d3165243c46513c1704338d34b77efb5ad1205df6607a5750b` |
| `p2-per-role-mutable` | `lwfc.secpol` | yes | 1600 | `3b8bcd08d60d1fb308452f8ffed7583334b4ee00e52a20f1fc7674e0845de1e1` |
| `p1-per-role-mutable` | `default-permissive.secpol`, `lwfc.secpol` | yes | 1728 | `6ab829e5782365fe23ecbc478163a4016febf8777480b50738ae9699fd0707c8` |
| `p2-single-mutable` | `lwfc-single.secpol` | yes | 640 | `bd6f96f2f6870e08ce1263425668f2a8d29f68834c2c4b1479adb732a1990ef8` |
| `p1-single-mutable` | `default-permissive.secpol`, `lwfc-single.secpol` | yes | 768 | `93735841e2b1d22176e626213918ae6dcf18efe03b60ca0e4c8bc1ad836838eb` |

| Source | LF bytes | LF SHA-256 |
|---|---:|---|
| `runtime/lwfc/policy/lwfc.secpol` | 5165 | `cad9ff271e917d0dd12b5b81559b5a66265b9c403bb368142831c12a53e931f4` |
| `runtime/lwfc/policy/lwfc-single.secpol` | 2814 | `f4a86986c1772b7decbdc8455cf52979e85f6ee907d27c115acf8c821eb7a0d4` |
| `runtime/lwfc/policy/default-permissive.secpol` | 958 | `04669acff3ad15e3fe72952942c7a3811d670d17f47b17900c02ab67dce3c3fd` |

Recorded compiler behaviour: a `name:` prefix on a `/dev/name/local` path stopped the compile (exit 1: `probe.secpol:2:22: error: unknown prefix 'name:' 1 error, 0 warnings`), and so did `name+:` (exit 1: `probe.secpol:2:22: error: unknown prefix 'name+:' 1 error, 0 warnings`); a CRLF copy of `lwfc.secpol` compiled to the same bytes as the LF copy; compiling the add-on after `lwfc.secpol` instead of before gave a different output (`26f09de75d65cedeb6025cded7122482d46012c8071d31358f042ffc3edaabf7`).
<!-- compile-receipt:end -->

The compiled policies were hashed and deleted; they are not in the repository. On a host with the QNX SDP 8.0 and its licence, `python runtime/lwfc/policy/compile_policy.py --check` compiles every variant twice again and compares the outputs with the receipt. `python -m unittest discover -s tests -p test_lwfc_policy.py -v` runs the test; without the SDP its compile check is skipped, and without this folder (the sparse checkout of CI's core job) its receipt and README checks are skipped.

## Threat model

What the policy is for, once an approved step pushes it: admission to the LWFC IPC surface decided by the kernel before any LWFC code runs.

- **Assets.** The channels behind `/dev/name/local/lwfc_traffic` and `/dev/name/local/lwfc_cell_<cell>` (the roster, vehicle and cell observations, cell reports, operator lines including `ESTOP`, the text views); the `/dev/lwfc` views and the control file; the right to register those names and paths; and the abilities of the LWFC processes.
- **Today, without a policy**, admission happens in user space only. Any local process can open the LWFC names. `lwfc_traffic` refuses a sender that the roster does not register only after receiving its message (`EPERM`, a slog2 line, the `refused=` counter); the cells accept observations only from the gateway that `lwfc_traffic` names; every client accepts only a server that `lwfc_super` spawned; and the mode of `/dev/lwfc/control` is checked by `lwfc_statusd`'s iofunc layer, so any root process can write `ESTOP` to it. A free name can be taken: in pilot drill `dev-0bc9d1` (a pilot, not checker-verified; [record](../lwfc/pilots/dev-0bc9d1/bringup.txt)) a second `lwfc_traffic` started from the root shell took the name while the real one was latched out of service, and the LWFC clients refused it in user space.
- **What the design addresses if it is enforced** (none of it tested):
  - a non-root process without a type: `channel_connect` is a privileged ability, so its connection to a typed LWFC channel would be refused at connect (`EPERM` in the `ConnectAttach()` reference), before `lwfc_traffic` or `lwfc_statusd` receives anything;
  - a process of another type: with no connect rule and no attach rule it can neither reach an LWFC channel nor register an LWFC name or path;
  - a compromised LWFC process, per-role variant only: it stays within its role's rules. `lwfc_gw`, the only networked process, could connect only to `lwfc_traffic` and the cells, attach nothing, and hold neither `spawn` nor `public_channel` nor `pathspace`;
  - under P2 only: an untyped process, root included, can attach no path and make no procmgr link after the push, so an untyped impostor could not take a free LWFC name.
- **Not addressed**: everything in the limits below, above all untyped root, the shared uid inside the set and the network side of `lwfc_gw`.

## Limits

1. **Untyped root is outside the policy.** Every process without a type (the image's own services started before the push, the root console and the SSH shells, and anything they start without `on -T`) keeps root's default abilities, `channel_connect` and `settypeid` included. It can connect to every LWFC channel and start a process in any LWFC type with `on -T`. The runner's operator path (root SSH shells writing `/dev/lwfc/control`, reading the views, `kill`, `pidin`, `slog2info`) is in this group, so it would keep working, and so would anyone with root. Under P1 an untyped root process can also still take a free LWFC name; only the LWFC processes' user-space checks stop it. Whether root keeps `channel_connect` for typed channels after a runtime push was not tested.
2. **The `--secpol=no` image route.** The design assumes an image built with `mkqnximage --secpol=no` and the policy pushed at runtime with `secpolpush`, the pattern of the worked example on the QNX 8.0 `secpolmonitor` page. Such an image has neither `secpolpush` nor `secpol` in its IFS, so a snippet would have to add them. It is not a `--secpol=secure` image, and no service other than LWFC would have a type. No policy was ever generated: the `--secpol=open` image of the scout guest did not finish booting on this VirtualBox host, cause unknown ([attempt](../scout-boot/policy-generation/attempt.json)). Whether a runtime push stalls this guest the same way is unknown.
3. **uid 0.** Every registered run ran the set as root: its `START` line says `user=root`, every `READY` line `uid=0`, and its `run.json` passes no `-U` (for example [super.ndjson](../lwfc/shift-a-20261201t124203z/controller/super.ndjson); the test checks every registered run). The abilities here are granted to root only. Types do not separate what one uid may do to its own processes: any LWFC process could still signal or stop the others (the `signal` ability is checked only across user IDs), write the root-owned `traffic.journal` and read the others' `/proc` files. The `-U` path never ran on a guest, its lockdown domain follows the `-U` argument rather than the effective uid, and running the set non-root under a policy would need code changes; it is out of scope.
4. **The per-role variant needs code that does not exist.** `lwfc_super` would have to spawn each child with `secpol_posix_spawnattr_settypeid()` and the derive name of its role. The registered `lwfc_super` calls `posix_spawn()` without a type, so under `lwfc.secpol` every child would inherit `lwfc_super_t` and could not attach its name or its paths. That change would alter registered ELF digests and digest-bound sources, so it needs a new plan registered before its runs, or a demonstration label. The unchanged ELFs can use `lwfc-single.secpol` only, which confines the set as a whole: any LWFC process may connect to any other, and each holds every LWFC ability, including `lwfc_statusd`'s `pathspace`, which `lwfc_super`'s own LOCKDOWN would otherwise deny it, and `lwfc_super`'s `spawn`.
5. **The abilities were written by hand from the code, not observed.** No `secpolgenerate` or `secpolmonitor` run produced them. Open: whether a typed process keeps the non-privileged default abilities its type does not list (the policy lists every one this reading of the code finds, so it does not rely on them for those); whether a plain `posix_spawn()` needs `settypeid` (the abilities page of the System Security Guide ties `settypeid` to spawning, which is why `lwfc_super` keeps it and why `lwfc-single.secpol` grants it for `lwfc_t`); and whether death notices through `procmgr_event_notify()`, slog2 or the spawn attributes need more. A refused death notice would not stop the set: `lwfc_super` also reaps with `waitpid()` on its own timer.
6. **The processes' own lockdown changes meaning under a policy.** The policy grants no `unlock`, so the `procmgr_ability()` calls of `lwfc_super` (LOCKDOWN) and of the services (`qnx::lock_abilities()`) cannot change what their type grants: such calls fail or, with procnto's `-bl` behaviour, are ignored. Their `LOCKDOWN` and `READY` lines would then report a lockdown that did not change the effective abilities, and the services would keep their setup abilities (`public_channel`, and `pathspace` for `lwfc_statusd`) for their whole life. Untested.
7. **Attach rules without a prefix.** `secpolcompile` rejects `name:` and `name+:` (recorded in the receipt), so the `/dev/name/local` rules carry no prefix, like the documented rule for `/dev/name/local/_tracelog` in the System Security Guide's setup of `secpolgenerate` on a secure system. Whether such a rule admits `name_attach()` at runtime is untested.
8. **P2 may break normal guest use.** After a P2 push no untyped process can attach a path or make a procmgr link, which also stops `secpolmonitor`, `ln -sP` and any late attach by an untyped system service. P1 restores them at the price named in limit 1. Trying a P2 revision needs a reboot (no `ln -sP` to re-point `/proc/boot/secpol.bin`), and an immutable build can only be removed by rebooting.
9. **The network side is unchanged.** `lwfc_gw`'s UDP admission (framing, run id, site hash, one paired plant, sequence) has no cryptographic authentication, and no policy rule covers it.
10. **No enforcement claim.** The compiled policies were never pushed. No connection, attach or ability was refused or granted by a policy, and no performance or latency effect was measured. Secure system, hardened, locked down, certified and tamper-proof do not describe this work, and the statement that no security policy is enforced stays true.

## Next step (needs the owner's approval)

A demonstration spike on a NEW development VM, in a new folder with a new hostname. The `rover-8.0.6-v1` guest, which holds the native and LWFC evidence, is never booted, opened or rebuilt for it.

1. Build the image with `mkqnximage --secpol=no` plus an `ifs_files` snippet that adds `secpol` and `secpolpush`. SDP binaries go into the image only, never into the repository.
2. Checkpoint first, before any code: compile `p1-single-mutable` on the host, copy it to the guest, push it by hand (`ln -sPf <file> /proc/boot/secpol.bin`, `secpolpush`, `secpol -Q`) and use the guest normally (ssh, scp, `pidin`, `slog2info`). If it stalls the way the `--secpol=open` image did, keep the record and stop: this floor is then the result.
3. Run the unchanged registered ELFs under `on -T lwfc_t` through a new wrapper (`run_shift.py` unchanged); record `secpol -Q`, the `pidin` types and abilities, and probes made with stock tools: an untyped non-root process before and after the push, and the registered `lwfc_traffic` started under another type as an impostor. A probe type would go into a separate, new add-on file beside these.
4. Label everything "demonstration run, not registered", keep every failure, and stop at the end of that day if the checkpoint or a smoke shift fails.

A registered study would need its own plan, registered before its first run and after `release/rc2` has landed on main. Per-role types need the `lwfc_super` change of limit 4.

## Sources

The QNX SDP 8.0 help installed with the SDP, read locally: the System Security Guide pages on the security policy language, abilities and using security policies; the Utilities Reference pages for `secpolcompile`, `secpolpush`, `secpol`, `secpolmonitor` and `on`; and the C Library Reference pages for `name_attach()`, `ConnectAttach()` and `posix_spawnattr_settypeid()`. The SDP package metadata of the installation gave the tool's package version and digest. Nothing from the SDP is copied into the repository.
