# LWFC off root (`-U`): the first guest run, 2026-12-07

**Demonstration, not registered. This pilot failed its check, and it is kept.** It ran on the policy development guest `loadwise-lwfc-dev`, not on the guest of the registered runs.

The registered study lists as a limit that "the `-U` path has not been run on the guest" ([results/lwfc/README.md](../lwfc/README.md#limits-of-a-virtualbox-guest)). This is that run: one 30 s smoke shift of `runtime/lwfc/run_shift.py` with the five ELFs of the registered build and `-U 100` added to `lwfc_super`'s arguments, so that every service drops root after its setup. No security policy was in force.

## What happened

Run [nonroot-smoke-20261207t161754z](nonroot-smoke-20261207t161754z/), from `controller/super.ndjson`, `controller/slog2info.txt` and `check.json`:

1. **Every service dropped root.** `lwfc_super`'s START line reports `user=100`, and all six services printed READY with `abilities=dropped_to_user,uid=100`.
2. **Then no client trusted its server.** 264 ms after its READY line, `lwfc_gw` reported `OWNER_LOST` with `errno=13` for `lwfc_traffic` and for all three cells. The system log holds 70 lines such as "refused the server behind lwfc_traffic: pid 2465822, parent -1 (trusted: pid 0, parent 2457629)". Each client checks that the process behind a name was spawned by its own `lwfc_super`, by reading the server's parent with `DCMD_PROC_INFO` on `/proc/<pid>/ctl` (`parent_of()` in [`include/lwfc/qnx/qnx.hpp`](../../include/lwfc/qnx/qnx.hpp)). As user 100 that read gave no parent (-1) for a server that also runs as user 100, so every client refused.
3. **So the set made no decision.** The gateway received 2,464 frames, sent 49 and dropped 2,445. The cells counted 277–278 untrusted servers each and `lwfc_statusd` 11. The journal holds 618 lines, no order was accepted, and no vehicle moved.
4. **The checker says FAIL**: `operator_ops_accepted`, `closure`, `estop`, `forged`, `expectations` and `wire_vs_journal` (0 wire replies to compare).

The run's records do not say whether `open()` or `devctl()` failed in `parent_of()`, or with which error: the function returns -1 for both. A probe run afterwards on the same guest does.

## The cause, from a probe

[`probe/procprobe.cpp`](probe/procprobe.cpp) repeats what the services do, apart from LWFC: one process drops to user 100 and sleeps, and a second one reads the first one's parent as root and again after dropping to the same user ([transcript](probe/transcript.jsonl), no policy in force):

- Every entry of the first process under `/proc/<pid>/` belongs to user 100 and has no permission bit set (`----------`), `ctl` among them.
- As root, `open()` and `DCMD_PROC_INFO` succeed and give the parent.
- As user 100, `open("/proc/<pid>/ctl", O_RDONLY)` fails with errno 1 (`EPERM`).

So the comment above `parent_of()`, which relies on a process with the same user ID having access, does not hold on this guest: the entry gives its owner no read access. A fix has to do one of three things: keep for the dropped user the ability that lets it query another process, give `procnto` a umask that leaves the owner's read bit, or let `lwfc_super` tell each child the process IDs to trust instead of having it look up a parent. None of them was tried.

**Later the same day** the first of the three was tried, and it works. The next build keeps `PROCMGR_AID_XPROCESS_QUERY` for the dropped user, and four pilots with `-U 100` pass on this guest ([results/lwfc-next](../lwfc-next/README.md#off-root)). The run above stays as it is: it shows what the registered build does.

## What it means

- With the registered build, the `-U` path does not work on this guest: the services drop root and then cannot authenticate each other. The fleet stays at rest, which is the safe outcome, but nothing is delivered.
- The registered runs are not affected. They ran as root with locked abilities (`abilities=root_locked`).
- A fix changes `include/lwfc/qnx/qnx.hpp`, a source of the registered build. It waits for the same step as the other source changes ([review notes](../../docs/REVIEW_QNX_HARDENING.md)). Since later that day the fix is on main as an overlay beside the registered file ([runtime/lwfc/next](../../runtime/lwfc/next/README.md)); the registered file is unchanged.

## The check that would have missed it

`runtime/lwfc/check_nonroot.py`, as first written, passed this run: it looked only at the START and READY lines. It now also fails a run in which a client refused a server or whose `check.json` does not say PASS:

```sh
python runtime/lwfc/check_nonroot.py results/lwfc-nonroot/nonroot-smoke-20261207t161754z --user 100   # FAIL, 9 problems
python runtime/lwfc/check_nonroot.py --negative    # the registered root run and this pilot must both be rejected
```

## How it was run

```sh
python runtime/lwfc/run_shift.py --owner-config <dev guest operator-local.json> --shift tests/lwfc/shift_smoke.json --pilot \
    --bundle <the registered build> --super-args "--run-id {run} --bin-dir {dir} --run-dir {dir} --port {port} -U 100"
```

`run_shift.py` accepts no `:` in `--super-args`, so `-U 100:100` is refused; with `-U 100` the group ID equals the user ID. The host ran CPython 3.14.5 (host clock `QueryPerformanceCounter()`); its CPU load was 5.71 % at the median. `run.json` binds the files of the run folder; `controller/qnx-build.json` is the build receipt of the registered ELFs (`lwfc_traffic` `57f3b89d…`).

## Files

| File | Content |
| --- | --- |
| `nonroot-smoke-20261207t161754z/` | The run folder as `run_shift.py` wrote it (`purpose` "guest development pilot (not registered evidence)") |
| `probe/` | The probe's source, the script that ran it and the transcript of its output; the ELF (`d8f70faa…`, built with the SDP's `q++` without a warning) is not kept |
| `SHA256SUMS` | SHA-256 of every file here |
