# Policy shift: one LWFC pilot under a QNX security policy

**Demonstration, not registered.** Everything this tool produces is a development pilot under a security policy on the policy development guest: a demonstration, not registered evidence.

## Purpose

`runtime/lwfc/policy_shift.py` runs one shift of `runtime/lwfc/run_shift.py`, unchanged, on the separate policy development guest `loadwise-lwfc-dev`, with `lwfc_super` started under a QNX security type (`on -T`, default `lwfc_t`). It calls run_shift.py's own entry, `run_shift.main()`, with the arguments a run_shift.py user would give, and adds `--pilot`. The registered runs of `results/lwfc/plan.json` ran on another guest without a policy; this tool does not change them or their files.

The only change to what run_shift.py sends is the command with which `GuestController.prepare` starts `lwfc_super`:

```text
cd <dir> && echo LWFC_SUPER_PID $$ && exec ./lwfc_super <args>                (run_shift.py)
cd <dir> && echo LWFC_SUPER_PID $$ && exec on -T <type> ./lwfc_super <args>   (sent instead)
```

For the duration of the run the tool replaces `guest.Stream` with a wrapper that makes this one rewrite, and `run_shift.GuestController` with a subclass that adds the checks below once `prepare()` has returned. While `run_shift.main()` parses the arguments, the tool also replaces `run_shift.run` and `sys.argv`. It restores every patched attribute afterwards, also after a failure. A start command of any other shape, a second start command, and any stream other than `guest.Shell`'s are refused before they are sent.

## Command

Only the orchestrator runs it, as the single owner of the guest session. The guest must run with a policy pushed by `runtime/lwfc/lwfc_image.py push`, and `build/gcc_ntox86_64/lwfc/` must hold the QNX build that run_shift.py deploys.

```sh
python -m runtime.lwfc.policy_shift --owner-config <dev guest operator-local.json> --shift <shift file> [--expect-policy-id 2e60b298] [--type lwfc_t] [other run_shift.py arguments]
```

- Run it first with `--dry-run`. The dry run makes every check that needs no guest (the refusals before any guest contact, below), prints every step and contacts nothing.
- `<dev guest operator-local.json>` is the owner configuration that `lwfc_image.py pin` wrote into the session folder `lwfc-policy-dev-v1`.
- `<shift file>` is any shift that run_shift.py accepts, for example the smoke shift `tests/lwfc/shift_smoke.json` or `results/lwfc/shift-a.json`.
- `2e60b298` is the policy id that `secpol -Q` printed after the last push of the orchestrator's policy session: `result.policy_id` of the push record `results/lwfc-dev-guest/pushes/push-p1-single-sshd3-probes-gw-mutable-20261202t002138z.json` (schema `loadwise-lwfc-policy-push/1`). `tests/test_lwfc_policy_shift.py` compares the two whenever that record is in the checkout. *Earlier text (on branch `lwfc/policy-shift`, before the tool and the record were merged into `release/rc3`):* this file named the branch `lwfc/policy-image` after `lwfc_image.py push` and after the push record. Give the id of the policy in force. The tool refuses to start the shift when `secpol -Q` reports a different id.
- run_shift.py refuses a guest run when the host monotonic clock is too coarse. The tool applies the same rule before any guest contact, and its message names the remedy. `--allow-coarse-clock` is for development only; run.json records the clock.

## What it does and records

1. **Before any guest contact**, it refuses:
   - `--stand-in`;
   - `--no-pilot` or `--registered`;
   - an `--out` that is not a new folder under `build/lwfc-dev/` of this checkout, for example one under `results/lwfc`, under another results folder or in another checkout (a relative `--out` is taken from the working folder, as run_shift.py takes it);
   - without `--out`, a `build/lwfc-dev/<run-id>` that exists;
   - a type name that does not match `[a-z][a-z0-9_]{0,62}`;
   - an owner configuration outside a folder named `lwfc-policy-dev-v1`, or one without `"hostname": "loadwise-lwfc-dev"` and `"label": "demonstration, not registered"`;
   - an owner configuration, identity file or known_hosts whose path names `rover-8.0.6-v1`, `loadwise-rover`, `scout-service-v1` or `loadwise-scout`, the guests that hold evidence;
   - what run_shift.py itself refuses before its own first guest contact: a file that is not a shift, a fault case that does not exist or that belongs to another shift, a host monotonic clock coarser than run_shift.py allows (without `--allow-coarse-clock`), a run id that run_shift.py refuses (also the one it makes up when `--run-id` is not given), an owner configuration that `guest.Guest` cannot read (its address, account, port or key files), and a QNX build in `--bundle` that lacks a binary or its receipt `build.json`, or differs from that receipt. The shift file, the fault case and the owner configuration are read with run_shift.py's and guest.py's own code. run_shift.py checks all of these again.
2. It sends `uname -n && secpol -Q` in one SSH login through `guest.Guest`, over the same owner configuration. The guest must print `loadwise-lwfc-dev` and a policy id other than 0. When `--expect-policy-id` is given, the id must equal it.
3. run_shift.py runs the shift with the one rewrite above.
4. After `prepare()` has returned, `lwfc_super`'s START line must report the pid of the `LWFC_SUPER_PID` marker, because `on -T` execs in place. The tool waits up to 10 s for the START line. When the pids differ or the line is missing, it stops the run through run_shift.py's own failure path: run.json gets status `failed` with the reason, then `GuestController.abort()` sends its `kill -TERM`. When the pids differ, the tool hands `abort()` the START pid, so the signal reaches `lwfc_super`. When there is no START line, `abort()` signals the marker pid, the only one known. Otherwise the tool waits up to 20 s more for the READY lines of the six children. It then sends `pidin -f a_n | grep lwfc_` (pid, security type and path) in one SSH login, before the plant pairs.
5. After run_shift.py returns or fails, it sends `uname -n && secpol -Q` again and writes `policy.json`.

Each SSH login of the tool is given 30 s. These one-shot commands do not appear in run_shift.py's records (`actions.ndjson`), and none of them runs while the plant runs.

`policy.json` is never overwritten. It records:

- schema `loadwise-lwfc-policy-shift/1`, the label "demonstration, not registered" (the label of every record from the development guest) and the purpose, which begins "development pilot under a security policy";
- the type;
- the policy id before and after the shift, and the expected id;
- the start command as run_shift.py built it and as it was sent, with the guest's address replaced by a placeholder;
- the marker pid and the START pid, with the two lines of `lwfc_super`'s stdout that give them. run_shift.py writes that stdout to `controller/super.ndjson` only when the run completes, so after a stop these two lines are kept only in `policy.json`;
- the type snapshot of the seven LWFC processes (`lwfc_super` and its six children);
- the run's status, purpose and label as run.json gives them, the SHA-256 of run.json and check.json, and the check verdict. An address or a workstation path in this copied text is redacted and reported as a problem;
- every problem found;
- the LF SHA-256 of `policy_shift.py`;
- host UTC times for the tool's own events. The START line carries the guest's `CLOCK_MONOTONIC` in ms as `lwfc_super` printed it; the other guest times stay in run_shift.py's records. No guest time is compared with a host time.

No address, workstation path or key is written. A record that would still hold one is not written at all, and the tool says so.

The exit status is run_shift.py's. When run_shift.py succeeded but the policy record has a problem, the tool exits with status 3 instead. Such a problem is, for example, a policy that changed or could not be read after the shift, another host name after the shift, a process that is not of the type, copied text that held an address, or a missing `policy.json`. A refusal exits with a message.

## Result

The result is a development pilot in a new folder under `build/lwfc-dev/` of this checkout: `build/lwfc-dev/<run>/`, or the folder given with `--out`. It is never under `results/`. The folder is run_shift.py's run folder, unchanged in format: run.json `purpose` is "guest development pilot (not registered evidence)". The folder also holds `policy.json`.

run_shift.py runs `runtime/lwfc/check_lwfc.py` on the folder at the end of the run, unless `--no-check` is given. To check a pilot again, check a copy: `check_lwfc.py` writes `check.json` into the folder it checks, and `policy.json` records the digest of the first one. The checker's replay needs a host build of the same core as the deployed build (runtime/lwfc/README.md, "Checker").

## Limits

- This is a development pilot on one development guest. It is not registered, and it changes nothing about the registered runs.
- run_shift.py does not know about the type. The `super_start` entry of `actions.ndjson` shows `./lwfc_super` without `on -T`, and run.json's `controller.super_args`, written only when the run completes, holds only `lwfc_super`'s argument template. Only `policy.json` records the command that was sent.
- For its checks before any guest contact, the tool restates four of run_shift.py's rules: a fault case runs only on its own shift, the host clock, the run id and the QNX build. `tests/test_lwfc_policy_shift.py` runs each case through run_shift.py alone as well and requires the same outcome.
- The policy is identified only by the id that `secpol -Q` prints. Which policy texts were compiled into it is recorded by `lwfc_image.py push`, not by this tool.
- The type snapshot shows one moment, after the start and before the plant pairs. Processes that are respawned later in the shift, for example in fault cases, are not in it. run_shift.py's own `pidin` snapshots do not print types.
- A policy pushed while the shift runs is noticed only by the query after the shift, which then records a problem.
- `lwfc_super` runs as root under its type, with run_shift.py's default command line. The `-U` path is not exercised.
