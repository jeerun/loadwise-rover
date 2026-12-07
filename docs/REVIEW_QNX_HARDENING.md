# Review notes: branch `feat/judge-ready-qnx-hardening`

Nothing on this branch has run on a QNX guest yet. Every change below says what was checked on the host and what still needs the guest. `main` is untouched.

## Review of December 7: what is on main

The integration session reviewed the branch at `e5e3170` on the owner's workstation: host checks with CPython 3.14.5 and the pinned llvm-mingw `clang++` 23.1.6 as `g++`, cross-builds with the QNX SDP 8.0 `q++`. The two sentences above describe the branch as it was written; this section describes what landed.

- **On main: changes 1, 2, 4 and 6** (three of the five commits, cherry-picked with their author): the README and `EVIDENCE.md`, `bench/rt_latency`, `check_nonroot.py`, `timer_overrun_report.py` and `docs/CELL_TIMER_INVESTIGATION.md`. `EVIDENCE.md` is the earlier README byte for byte. Every figure of the new README was found in `results/lwfc/README.md` (batch 2), its eleven local links and four public pages resolve, and the report reproduces the investigation's table from the 18 registered runs. One link elsewhere pointed into the earlier README (`docs/DEMO.md`, the launch commands) and now points into `EVIDENCE.md`.
- **Still on the branch: changes 3 and 5** (two commits). They edit `include/lwfc/qnx/period.hpp`, `runtime/lwfc/lwfc_gw.cpp`, `runtime/lwfc/lwfc_super.cpp` and `runtime/lwfc/build_lwfc.py`, which are sources of the registered build. Five checks bind the tree's copies of those files to that build, not two. Besides the two tests named under *Expected test result* below, these failed in the review's run of the branch:
  - `python -m operator_ui.export_factory_control --check`: "`runtime/lwfc/lwfc_super.cpp` differs from the build receipt of this registered run: link the registered build's copy, not this tree";
  - `python -m scripts.check_lwfc_film --check`: known limit 2 of `results/lwfc/film/README.md` cites `lwfc_super.cpp` line 159, which the change moves to line 182;
  - `python -m scripts.lwfc_public_sources --check --originals`.

  All five pass on main with changes 1, 2, 4 and 6. Changes 3 and 5 can land once the changed programs have run on a guest and the pages and tests that cite the registered sources link a kept copy of them, so that the tree may move on.
- **Cross-build of changes 3 and 5:** with the SDP's `q++`, `python runtime/lwfc/build_lwfc.py --qnx-target gcc_ntox86_64` compiles and links all five programs without a warning. `-lsecpol` resolves, and `secpol/secpol.h` declares `secpol_posix_spawnattr_settypeid(secpol_file_t*, posix_spawnattr_t*, const char*, uint32_t)` as the call assumes. `lwfc_traffic`, `lwfc_cell` and `lwfc_statusd` come out byte for byte as the registered ELFs; only `lwfc_super` (`e55ad37b…`) and `lwfc_gw` (`897c27c7…`) differ. `bench/rt_latency/rt_latency.cpp` also builds with `q++` without a warning. These are builds, not runs: nothing of the branch had run on a guest at the time of this review.

## Guest runs of December 7 (demonstrations, not registered)

After the review, the integration session ran the branch's work on the policy development guest `loadwise-lwfc-dev`, as the single owner of that guest session. Everything below is a development pilot or a measurement of that guest, not registered evidence, and none of it touched the guest of the registered runs.

| # | Change | What ran | Result |
| --- | --- | --- | --- |
| 2 | `bench/rt_latency` | The matrix with the host idle and with every host processor busy | On the first attempt the guest stopped answering when the load threads started, and had to be powered off. The benchmark now bounds each part by `--seconds` and its load threads stop by themselves. Result: this guest's timer wake-ups are 37–43 ms late at p99 with no load at all, and stop while a guest CPU is busy; `MsgSend` keeps a median of 1.0–1.8 µs. VirtualBox runs the guest without VT-x. [Records](../results/rt-latency/dev-guest-20261207/README.md) |
| 3 | `LATENCY` line of `lwfc_gw` | A smoke shift and a 600 s shift-a with the branch build, and four more runs under the per-role policy | All six pass `check_lwfc.py`, which ignores the new line. VOBS → VCMD on the guest: median 118–156 µs, p99 640–1,048 µs, maximum 2.1–5.5 ms over 1,505–30,005 answered requests per run. [Records](../results/lwfc-typed-spawn/README.md#gateway-handling-time-on-the-guest) |
| 4 | Non-root run and `check_nonroot.py` | One smoke shift with the registered ELFs and `-U 100` | **Failed.** Every service dropped root, and then no client could read its server's parent from `/proc/<pid>/ctl`, so each refused the other (errno 13) and the plant got no decision. `check_nonroot.py` passed that run; it now also requires that no client refused a server and that `check.json` says PASS. `-U 100:100` is refused by `run_shift.py` (no `:` in `--super-args`); `-U 100` works. [Records](../results/lwfc-nonroot/README.md) |
| 5 | Typed spawn and `lwfc-roles.secpol` | The policy compiled with `secpolcompile` (for the first time) and pushed; two smoke shifts, a 600 s shift-a and the traffic-kill case with `LWFC_TYPED_SPAWN=1` under `on -T lwfc_super_t` | All four pass. Each of the seven processes is of its own role type, `lwfc_traffic` was respawned into its type after the kill, and `ifconfig lo0` finds an interface under `lwfc_gw_t` only. `pidin -f a_n` cuts type names at 16 characters, which made the first snapshot count 4 of 7. [Records](../results/lwfc-typed-spawn/README.md) |
| 6 | Timer analysis | The `rt_latency` runs above | The working hypothesis changes in one point: host load is not the driver; the guest's timer delivery is. [Investigation](CELL_TIMER_INVESTIGATION.md#measured-on-december-7-the-virtual-machines-timers-demonstration-not-registered) |

What is still open:

- **Changes 3 and 5 are still not on main.** They work on a guest, and the five checks that bind the tree to the registered build still fail with them. Landing them needs a kept copy of the registered build's sources that the Factory Control page, the policy test and the film record link in place of the tree.
- **A fix for `-U`** changes `include/lwfc/qnx/qnx.hpp`, a source of the registered build, and waits for the same step. A probe on the guest shows the cause: the `/proc/<pid>/` entries of a process that dropped root have no permission bit set, so another process of the same user gets `EPERM` from `open()` ([probe](../results/lwfc-nonroot/README.md#the-cause-from-a-probe)).
- **Not done:** a kernel trace during a shift (`tracelogger`), a run with VT-x available to VirtualBox, a run on hardware, and a test that breaks a channel or path rule of the per-role policy on purpose.

## The next build (December 7, later the same day): changes 3 and 5 and a fix for `-U` on main

The first two open points above were closed another way than the first one proposes. A kept copy of the registered sources would have meant binding the Factory Control page, the policy test and the film record to that copy shortly before the freeze. The reverse touches no registered binding: the registered sources stay in the tree, and the changed files live beside them as an overlay.

- **`runtime/lwfc/next/`** holds six overlaid files: changes 3 and 5 byte for byte as built from the branch, and `include/lwfc/qnx/qnx.hpp` with the fix for `-U`. Beside them are `build_next.py`, the runner `roles_shift.py` and `policy/lwfc-roles.secpol` ([README](../runtime/lwfc/next/README.md)). `tests/test_lwfc_next.py` pins the registered and the overlaid version of each file and reads the policy floor against the overlaid sources. All five binding checks pass, because no registered file changed.
- **The fix for `-U`:** `drop_root()` keeps `PROCMGR_AID_XPROCESS_QUERY` allowed for the user it drops to. It is the first of the three ways the probe's notes name.
- **Ten pilots of the next build on the development guest** ([records](../results/lwfc-next/README.md)), all passing `check_lwfc.py`:

| What | Runs | Result |
| --- | --- | --- |
| Off root | Four with `-U 100`: two smoke shifts, a 600 s shift-a, the traffic-kill case | Every service reports user 100 and no client refuses a server. Shift-a finishes 12 of 12 orders. The respawned `lwfc_traffic` drops root again. `pidin users` lists `lwfc_super` as root and its six children as user 100. `check_nonroot.py --user 100` passes all four |
| One type per process | Five under policy `0x6640a49b`: three smoke shifts, a 600 s shift-a, the traffic-kill case | Seven processes in seven role types in every snapshot; shift-a finishes 12 of 12 orders |
| Channel rules, broken on purpose | A probe that opens and closes a connection, once under each of the seven types and once without a type, during a run | It connected to exactly the 9 servers the policy's rules name. The kernel refused the other 19 connections with `EPERM`. Without a type it connected to all four servers |
| Root, no policy | One smoke shift | Passes: the next build still does what the registered one does |

- **Still open:** off root and typed spawn together (`lwfc-roles.secpol` grants its abilities to root only); a test that breaks an attach rule; a kernel trace; a run with VT-x or on hardware; and registering the next build, which is the integration owner's and the evidence guest owner's step.

## Changes

| # | Change | Files | Checked on the host |
| --- | --- | --- | --- |
| 1 | Judge-first README; the old README is now `EVIDENCE.md` (same folder, so its links still work) | `README.md`, `EVIDENCE.md` | Every figure in the new README is taken from `results/lwfc/README.md` batch 2 |
| 2 | `bench/rt_latency`: QNX timer wake-up and `MsgSend` round-trip benchmark, with in-guest load and an idle/busy host matrix | `bench/rt_latency/*` | Timer part built and run on Linux; the QNX IPC part was compiled only against stub headers |
| 3 | `lwfc_gw` measures its own handling time per answered request (VOBS → VCMD, COBS → CCMD; p50/p95/p99/max) and prints it on a new `LATENCY` line after every STATS/STOP. The STATS line is unchanged, because it is close to `say()`'s 512-byte limit | `runtime/lwfc/lwfc_gw.cpp`, `include/lwfc/qnx/period.hpp`, `tests/lwfc/test_lwfc_qnx.cpp` | `test_lwfc_qnx`: 206/206 pass, including a new `LatencyStats` check. `lwfc_gw.cpp` passes a `-Wall -Wextra` syntax check against QNX stub headers |
| 4 | Non-root run: the code already supported `-U`; added `check_nonroot.py` to prove a run kept every service off root | `runtime/lwfc/check_nonroot.py` | `--negative` rejects the registered root run, and a synthetic non-root log passes |
| 5 | Per-process security types: with `LWFC_TYPED_SPAWN=1`, `lwfc_super` spawns each child into its own role type via `secpol_posix_spawnattr_settypeid()` and fails closed if that call fails. New `lwfc-roles.secpol` = the reviewed `lwfc.secpol` plus io-sock's `network/jailroot` granted to `lwfc_gw_t` only (the dev guest showed the gateway needs it). It is an environment variable, not an option, so the command-line contract (`contract.py`, hash-bound by the recorded runs) is unchanged | `runtime/lwfc/lwfc_super.cpp`, `runtime/lwfc/build_lwfc.py` (`-lsecpol`), `runtime/lwfc/policy/lwfc-roles.secpol`, `tests/test_lwfc_roles_policy.py`, `tests/test_lwfc_policy.py` (inventory entry) | `lwfc_super.cpp` passes the stub syntax check. `test_lwfc_roles_policy` passes 6/6. `test_lwfc_contract` and `test_lwfc_policy_shifts` pass |
| 6 | Cell timer overruns: a report script and an analysis. All three cells lose ticks together while their work stays under 3 ms, and the same fault case is clean on repeat, which points to a guest-wide stall, not LWFC code. Not yet confirmed | `runtime/lwfc/timer_overrun_report.py`, `docs/CELL_TIMER_INVESTIGATION.md` | Report reproduces the 3 bad runs from `results/lwfc` |

## Expected test result on this branch

`tests/test_lwfc_policy.py` fails exactly two checks, `test_the_sources_are_those_of_the_registered_build` and `test_changes_leave_the_registered_build`. That gate is deliberate: `period.hpp`, `lwfc_gw.cpp` and `lwfc_super.cpp` no longer match the registered build receipt. Every rule and inventory check passes, and the one new sensitive call (`secpol_posix_spawnattr_settypeid`) is reviewed in its inventory. The gate clears once there is a new QNX build receipt for these sources. Without these changes all 31 of its tests pass.

## To do on the QNX guest (QNX runtime owner)

1. Cross-build: `python runtime/lwfc/build_lwfc.py --qnx-target gcc_ntox86_64` (now links `-lsecpol` for `lwfc_super`). Also build `bench/rt_latency` (see its README).
2. Run one shift-a pilot and check that `lwfc_gw` prints `LATENCY` lines; note the p99 figure.
3. Non-root: `run_shift.py --pilot ... --super-args "--run-id {run} --bin-dir {dir} --run-dir {dir} --port {port} -U 100:100"`, then `python runtime/lwfc/check_nonroot.py <run> --user 100:100`.
4. Typed spawn: on the policy dev guest, compile `default-permissive.secpol` and then `lwfc-roles.secpol`, push them with `secpolpush`, and start with `LWFC_TYPED_SPAWN=1 on -T lwfc_super_t lwfc_super ...`. Check each pid's type, and that a cell can't open a socket while the gateway can.
5. Timer stalls: follow `docs/CELL_TIMER_INVESTIGATION.md` (rt_latency idle/busy, then a tracelogger capture during a shift).
6. Record a new build receipt and rebind `test_lwfc_policy.py` to the reviewed sources.
