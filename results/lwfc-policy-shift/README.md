# LWFC policy shifts: three development pilots under a QNX security policy

Label: **demonstration, development pilot under a security policy, not registered**. These are the records of a session on `loadwise-lwfc-dev`, the separate QNX 8.0 policy development guest of [results/lwfc-dev-guest](../lwfc-dev-guest/README.md), recorded on 2026-12-02 (host UTC). The integration orchestrator was the guest-session owner and ran every command: it pushed one security policy, then ran three shifts of [run_shift.py](../../runtime/lwfc/run_shift.py), unchanged, through [policy_shift.py](../../runtime/lwfc/policy_shift.py) ([how it works](../../runtime/lwfc/POLICY_SHIFT.md)), which starts `lwfc_super` under the security type `lwfc_t`. This folder holds the records as it staged them, byte for byte. Nothing here is registered evidence, and no figure here is compared with those of the 18 registered runs of results/lwfc ([study](../lwfc/README.md)), which ran on the evidence guest `rover-8.0.6-v1` (`loadwise-rover`) without a policy and remain the evidence for control behaviour; that guest was not used in this session, and no file of those runs changed. Two of the pilots ran the shift and fault files that those runs ran, and all three deployed the QNX build that results/lwfc/plan.json registered for those runs (below).

[check_policy_shifts.py](../../runtime/lwfc/check_policy_shifts.py) checks every file and every figure below against the records (see [Check](#check)).

## The guest and the push

The guest identified itself as `QNX 8.0.0 x86pc loadwise-lwfc-dev` in the identity step of the push record (`uname -s`, `-r`, `-m` and `-n`), and every run's `run.json` records the same system, release and machine. The push record names the same preparation (`prepared_sha256` `a42c235e344f7887c652ee62a95ec70b8bc4accdb548ad2d06a8d463fff7eda0`) and build receipt (`build_receipt_sha256` `7a1d5a5a461270a968dd6089b72cdadefcc5d5bef76766deb817fe8f6cc680c0`) as all 7 push records of results/lwfc-dev-guest, with `autostart` false: the image that [lwfc_image.py](../../runtime/lwfc/lwfc_image.py) builds only with `mkqnximage --secpol=no`, which carries no policy of its own.

The guest was booted, then `lwfc_image.py push` pushed the policy at runtime ([push record](push/push-p1-single-sshd3-probes-gw-mutable-20261202t061322z.json)): `secpol -Q` read `policy id:0` before the push and `policy id:2e60b298` after it. The file was `p1-single-sshd3-probes-gw-mutable.bin`, 1216 bytes, SHA-256 `854a258918b973fcb2bd3e20502025f01100fcad01d423400018bb8649a2757d`, policy id `0x2e60b298`, mutable; the copy read back from the guest was equal. It is the file of pushes 6 and 7 of results/lwfc-dev-guest, compiled with `secpolcompile -m` from `default-permissive.secpol` and `lwfc-single.secpol`, then the add-ons `sshd-privsep.secpol`, `lwfc-probes.secpol` and `lwfc-gw-socket.secpol`, in that order. The session's [manifest](../lwfc-dev-guest/manifest.json) records the texts with their LF SHA-256, and the checker compares each with this checkout. No compiled policy is in the repository, only its digest.

## The pilots

The shifts then ran in turn, each with `python -B -m runtime.lwfc.policy_shift --owner-config <the dev guest's operator-local.json> --shift <shift file> [--fault <case>] --expect-policy-id 2e60b298`, from a checkout of release/rc3; `manifest.json` gives each run's arguments. policy_shift.py refuses to start a shift unless `secpol -Q` reports that id, and it records the query before and after each shift in `policy.json`. It runs run_shift.py's own entry with `--pilot`, so run_shift.py wrote each run folder into `build/lwfc-dev/<run>/` as a development pilot, and it changes lwfc_super's start command: run_shift.py starts `lwfc_super` with `exec ./lwfc_super <args>`, and policy_shift.py sent `exec on -T lwfc_t ./lwfc_super <args>` instead (`start_command` in `policy.json`, with the guest's address replaced by a placeholder). Every other file of a run folder is run_shift.py's own record, which does not know of the type.

The runner ran on CPython 3.14.5 with the host monotonic clock `QueryPerformanceCounter()` (resolution 1e-07 s), as every `run.json` `host_clock` records it. It deployed the registered QNX build: each run's `controller/qnx-build.json` is the build receipt that results/lwfc/plan.json `registered_build` names (SHA-256 `1ad01f4581c0f8de10bef7eea518ad7dbbffaf05d57aca55014ddda409cc2206`), and run.json records the 5 ELFs with the plan's digests, before deployment and after their round trip through the guest. These are the ELFs of release/rc2 8a62ad5, as `registered_build` `source` gives it.

### The runs

| Run (`runs/<run>/`) | Shift file | Fault case | Plant steps of 20 ms | `secpol -Q` before and after the shift | lwfc_super pid (marker and `START`) | Rows of type `lwfc_t` in the type snapshot |
|---|---|---|---:|---|---:|---|
| `pilot-shift-smoke-20261202t061334z` | `tests/lwfc/shift_smoke.json` | none | 1501 | `0x2e60b298`, `0x2e60b298` | 1392669 | 7 of 7 |
| `pilot-shift-a-20261202t061416z` | `results/lwfc/shift-a.json` | none | 30001 | `0x2e60b298`, `0x2e60b298` | 2285597 | 7 of 7 |
| `pilot-shift-f-traffic-kill-20261202t062446z` | `results/lwfc/shift-f.json` | `traffic-kill` | 9001 | `0x2e60b298`, `0x2e60b298` | 3424285 | 7 of 7 |

- **Policy** (`policy.json` `policy`): the expected id was the pushed id, and `uname -n && secpol -Q` printed `loadwise-lwfc-dev` and that id before and after every shift.
- **Pid** (`policy.json` `pids`): the pid that the guest shell printed (`LWFC_SUPER_PID`) before it ran `exec on -T`, and the pid of `lwfc_super`'s own `START` line. They are equal in every run, so `on -T` ran `lwfc_super` in place, and both lines are the first such lines of `controller/super.ndjson`.
- **Type snapshot** (`policy.json` `types`): `pidin -f a_n | grep lwfc_`, taken in each run after `lwfc_super`'s `START` line and the `READY` line of each of its six children, and before the plant paired. Its rows are those of `lwfc_super` and of the first process that `lwfc_super` spawned for each role, and no other, read from pidin's own lines. The record's `when` keeps policy_shift.py's wording, `after lwfc_super and its 6 children printed READY, after GuestController.prepare() and before the plant paired`; `lwfc_super` itself prints a `START` line, and no `controller/super.ndjson` of the three runs holds a `READY` line of `lwfc_super`.
- **Plant steps** (`run.json` `plant`): each run ran its shift's full duration.

The shift and fault files, with the digests that run_shift.py recorded:

| File | Raw SHA-256, as run.json records it | Bound by results/lwfc/plan.json |
|---|---|---|
| `tests/lwfc/shift_smoke.json` | `690865fcb9d83448d7433b714b0a1fb393104f4db69f8525a8207f3eaf1051aa` | no |
| `results/lwfc/shift-a.json` | `5962d3c9675a4b8dc9ac005c07fc9b2f22ede2b192e02d3eb0f8f9ba9de499ba` | yes |
| `results/lwfc/shift-f.json` | `82743377e1d346421869de900fae5fa1466d39f649637728f044ce6c75313767` | yes |
| `results/lwfc/faults.json` (case `traffic-kill`) | `e5b1c129cb8a8e290ab3a974cb4257a5ce11fd5c6723d6965f68935af4fffc55` | yes |

The checker compares each digest with the run folder's copy (`shift.json`, and `fault.json` against the case as run_shift.py reads it), with this checkout's file and, where the plan binds the file, with `registered_sha256`. The smoke shift is a test fixture that the plan does not bind.

### What the checker found

[check_lwfc.py](../../runtime/lwfc/check_lwfc.py) wrote each `check.json` when its run ended; it judges the control behaviour from the host's records and the traffic journal, and replays the journal through a host build of the core. `--recheck` reproduces each `check.json` with the replay build of the registered build's core ([Check](#check)).

| Run | Verdict | Orders done | Lease, permit, interlock and separation violations | Minimum disc gap | Replies compared with the journal | Journal lines replayed | Journal incarnations | Plant re-simulation |
|---|---|---:|---|---:|---|---|---:|---|
| `pilot-shift-smoke-20261202t061334z` | PASS | 1 of 1 | 0, 0, 0, 0 | 2.9542 m | 1500, 0 mismatched | 3037, 0 mismatches, `MATCH` | 1 | no difference |
| `pilot-shift-a-20261202t061416z` | PASS | 12 of 12 | 0, 0, 0, 0 | 0.2742 m | 30000, 0 mismatched | 58861, 0 mismatches, `MATCH` | 1 | no difference |
| `pilot-shift-f-traffic-kill-20261202t062446z` | PASS | 4 of 4 | 0, 0, 0, 0 | 0.2742 m | 8965, 0 mismatched | 17847, 0 mismatches, `MATCH` | 2 | no difference |

The cell counts of `check.json` `counts`:

| Run | `door_f_crossings` | `conveyor_b_pickups` | `lift_w_deliveries` | `lift_w_raised` |
|---|---:|---:|---:|---:|
| `pilot-shift-smoke-20261202t061334z` | 1 | 0 | 0 | 0 |
| `pilot-shift-a-20261202t061416z` | 3 | 2 | 2 | 2 |
| `pilot-shift-f-traffic-kill-20261202t062446z` | 1 | 1 | 0 | 0 |

- `pilot-shift-smoke-20261202t061334z`: the 16 checks of its `check.json`, all ok: `registration`, `mapping`, `leases`, `permits`, `interlocks`, `separation`, `orders`, `operator_ops_accepted`, `closure`, `estop`, `forged`, `expectations`, `journal`, `wire_vs_journal`, `replay` and `plant_replay`.
- `pilot-shift-a-20261202t061416z`: the 15 checks of its `check.json`, all ok: `registration`, `mapping`, `leases`, `permits`, `interlocks`, `separation`, `orders`, `operator_ops_accepted`, `closure`, `estop`, `expectations`, `journal`, `wire_vs_journal`, `replay` and `plant_replay`.
- `pilot-shift-f-traffic-kill-20261202t062446z`: the 14 checks of its `check.json`, all ok: `registration`, `mapping`, `leases`, `permits`, `interlocks`, `separation`, `orders`, `operator_ops_accepted`, `expectations`, `fault`, `journal`, `wire_vs_journal`, `replay` and `plant_replay`. lwfc_super's stdout (`controller/super.ndjson`) shows the fault: `DEATH` of `lwfc_traffic` pid 3436574 with `status=signal:9`, then `SPAWN` of pid 3559454 with `attempt=2` and its `READY` with `incarnation=2`. The journal holds both incarnations, and both replay. The `fault` check also measures times; they are not quoted here.

## What this folder does not show

- **Not registered, and no timing claim.** These are development pilots on a development guest. Their timing records (the plant's step lateness, host round trips, host load, the fault's times, the processes' periods) describe a virtual machine and its host and support no claim, and no figure here is compared with the registered runs.
- **What the policy changed.** check_lwfc.py checks control behaviour; it does not look at the policy. Only `policy.json` shows the policy: its id before and after each shift, the start command and a type snapshot. The runs do not show a refusal by the policy: no `controller/slog2info.txt` holds a `check_ability` line, and no `controller/super.ndjson` an `ERROR` line. Nor do they show that the set would behave otherwise without the policy.
- **A `--secpol=no` image.** The policy was pushed at runtime into an image without a policy of its own, so the system services started without a type (results/lwfc-dev-guest); of the pushed texts only `sshd-privsep.secpol` has a `derive_type` rule, `derive_type default privsep sshd_privsep_t;`, by which sshd's privilege separation child takes the type `sshd_privsep_t` at each SSH login.
- **Untyped root is outside the policy.** This folder shows the type of no other process: the type snapshots list only the LWFC processes (`grep lwfc_`). On this image, in every `pidin` capture of results/lwfc-dev-guest the processes outside the LWFC set had no type; such processes, root's shells over SSH among them, keep root's default abilities and are not confined by this policy. Under push 6 of results/lwfc-dev-guest, the file of this push, the untyped root shell of smoke-2 read `/dev/lwfc/fleet` (`exit=0`).
- **The set ran as root:** all 19 `READY` lines of the three runs' `controller/super.ndjson` report `uid=0`, and all 3 `START` lines `user=root`. The `-U` path of `lwfc_super` was not exercised.
- **No separation between roles.** `lwfc-single.secpol` declares one type, `lwfc_t`, and all 21 LWFC processes of the three type snapshots are of type `lwfc_t`. The per-role `lwfc.secpol` of the policy floor was not pushed (below).
- **Development add-ons.** `sshd-privsep.secpol`, `lwfc-probes.secpol` and `lwfc-gw-socket.secpol` ([runtime/lwfc/image/policy](../../runtime/lwfc/image/policy/)) were written for this development guest: sshd's privilege separation on a `--secpol=no` image, probe types for stock tools, and io-sock's custom ability for `lwfc_t`. They are not part of the policy floor: results/lwfc-policy/compile-receipt.json binds none of them.
- **The policy floor lacks `network/jailroot`.** Its receipt-bound texts are `lwfc.secpol`, `lwfc-single.secpol` and `default-permissive.secpol` ([runtime/lwfc/policy](../../runtime/lwfc/policy/)): all three have the LF SHA-256 that results/lwfc-policy/compile-receipt.json binds, and none of them names `network/jailroot`; this push compiled `default-permissive.secpol` and `lwfc-single.secpol` of them, not `lwfc.secpol`, and `lwfc-gw-socket.secpol` declares it and grants it to `lwfc_t`. Under push 5 of results/lwfc-dev-guest (`0x5a15c85e`: the floor's `default-permissive.secpol` and `lwfc-single.secpol` with the add-ons `sshd-privsep.secpol` and `lwfc-probes.secpol`, without `lwfc-gw-socket.secpol`), io-sock refused lwfc_gw `network/jailroot` (smoke-1), so these runs do not show the floor at work on its own.
- **The snapshot precedes the fault.** In the traffic-kill run the snapshot's `lwfc_traffic` is pid 3436574, the process the fault killed; its successor, pid 3559454, is in no snapshot, so its type is not recorded. run_shift.py's own `pidin` snapshots (`controller/snapshot-*.txt`) print no types.
- **No other fault case, and no repeat:** one run each of `shift-smoke`, `shift-a` and `shift-f` with fault case `traffic-kill`: the other 7 of the 8 fault cases of results/lwfc/faults.json did not run under the policy, and no run was repeated.

## Clocks

Host UTC: `started_utc` and `finished_utc` of the push record, of `policy.json` and of `run.json`, the `host_utc` of `policy.json`'s guest queries and `checked_utc` of `check.json`. They are stamps of whole seconds, and the checker only requires them not to go backwards along the session: the push, then for each run the query before it, its run, its type snapshot, its check and the query after it. Host monotonic: `sent_ns` and `done_ns` of the push record (counted from its identity step), and the times of `frames.ndjson.gz`, `actions.ndjson` and `controller/super.ndjson` (ns from the shift's start). The plant steps in real time on the host monotonic clock, as `run.json` `clocks` says; there is no simulated time. Guest CLOCK_MONOTONIC in ms: the field after the kind in every `LWFC1` line, the journal's times and `STATUS` `guest_ms`. No time of a clock is subtracted from a time of another clock or compared with it, and no time here is quoted as a result.

## Files

| Path | What |
|---|---|
| `manifest.json` | the push (record, file, bytes, SHA-256, policy id, and the pushes of results/lwfc-dev-guest with the same file), the tool's LF SHA-256, each run with its shift, fault case and policy_shift.py arguments, and the clocks |
| `SHA256SUMS` | the raw SHA-256 of every other file here |
| `push/` | the push record (schema `loadwise-lwfc-policy-push/1`) as `lwfc_image.py push` wrote it |
| `runs/<run>/` | run_shift.py's run folder as it wrote it: `run.json`, `check.json`, `shift.json`, `fault.json` (fault run), `actions.ndjson`, `frames.ndjson.gz`, `plant.ndjson.gz`, `host-load.ndjson`, and `controller/` with `super.ndjson`, `qnx-build.json`, `pidin-info.txt`, `slog2info.txt`, run_shift.py's `snapshot-*.txt` and the fetched `guest/traffic.journal.gz`; and policy_shift.py's `policy.json` |

run_shift.py gzipped the large files itself, and `run.json` `files_sha256` binds every file of its folder except `run.json` and `check.json`. `policy.json` was written after them, so `run.json` does not list it; it binds `run.json` and `check.json` by their SHA-256 instead. The `.gitattributes` here keeps every file byte for byte on every platform.

## Check

```
python -B runtime/lwfc/check_policy_shifts.py --check
python -B runtime/lwfc/check_policy_shifts.py --negative
python runtime/lwfc/build_lwfc.py --replay-core results/lwfc/replay-cores/8a62ad5
python -B runtime/lwfc/check_policy_shifts.py --recheck --negative --host-build build/lwfc-host-8a62ad5
python -B -m unittest discover -s tests -p test_lwfc_policy_shifts.py -v
(cd results/lwfc-policy-shift && sha256sum --check SHA256SUMS)
```

`--check` verifies SHA256SUMS; that no file, decompressed where gzipped, names an address, an e-mail address, a link-layer address, a workstation path, an SSH key fingerprint or key material; the manifest against the run folders and their records; the push record against the session of results/lwfc-dev-guest; each run's `run.json` (a pilot on the QNX guest, the shift and fault files and their digests, its file digests, the runner's sources in this checkout, the registered build), its `check.json` and its `policy.json` (the policy ids, the start command, the pids against `controller/super.ndjson`, the type snapshot from pidin's own lines with no row but those of the LWFC processes, no problem, and the LF SHA-256 of `runtime/lwfc/policy_shift.py` in this checkout); host UTC in order; the policy texts; and every figure of this README, each of which is a claim of the checker rendered from the files. Outside the claims, a digit fails the check unless it belongs to commit 8a62ad5, to QNX 8.0, SDP 8.0 or Python 3.12, or to a name that is a path of this checkout, a file of this folder, a word of the JSON records described here or `sha256sum`; a run name of results/lwfc-dev-guest fails, and so does a number written as a word, unless it is part of such a name. `--recheck` runs check_lwfc.py on a copy of each run folder in a temporary folder, as the evidence job re-checks the registered runs (`scripts/recheck_lwfc_pilots.py`, whose functions it reuses), with the replay tool built against results/lwfc/replay-cores/8a62ad5, the core of the registered build. Each copy must pass and reproduce its committed `check.json`: the same verdict, every check's status and every number, with the replay provenance; only `checked_utc` and the replay build's path and digest may differ, and the digest must be the digest its `build.json` records. The replay binds every record of the journal to what the core makes of the journal's input records, but not the journal's guest CLOCK_MONOTONIC times as such: a copy whose every journal line is a millisecond later, with `run.json`'s digests made to fit, replays equal and reproduces `check.json`. Those times are bound only by the digests (`run.json`, `policy.json`'s digest of `run.json`, SHA256SUMS) and by Git, and no figure here depends on them. `--negative` requires each of a set of changed in-memory copies to fail for its own reason; with `--recheck` it also requires the re-check to reject tampered copies (check_lwfc.py's own cases, a journal decision changed and a decision a millisecond later, each with `run.json`'s digests made to fit, and a committed `check.json` that a copy does not reproduce), and it requires the copy with every journal line a millisecond later to be reproduced by the re-check and rejected by `--check`. The checker contacts no guest and writes nothing outside a temporary folder.
