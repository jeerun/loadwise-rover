# Frozen LWFC cores for replaying earlier journals

`check_lwfc.py` replays a run's journal through a host build of the portable core (the files directly in `include/lwfc/`) and requires that core to be the one the run's controller was built from (its replay provenance). When the core changes, journals written by the earlier core can only be replayed by a build of that earlier core. Each folder here keeps one such core, byte for byte, so the evidence it wrote stays checkable without the repository history.

| Folder | Core | Runs it replays |
| --- | --- | --- |
| `68bddd6/lwfc/` | `include/lwfc/` of `68bddd6` (release/rc1): the ten files `admission.hpp`, `cells.hpp`, `core.hpp`, `journal.hpp`, `protocol.hpp`, `replay.hpp`, `site.hpp`, `site_model.inc`, `traffic.hpp`, `types.hpp`, extracted with `git cat-file blob 68bddd6:include/lwfc/<file>` | The eleven build-D guest pilots that the `evidence` job re-checks: `dev-07494b`, `dev-bc77ed`, `dev-504ed3`, `dev-d91144`, `dev-7fb9be`, `dev-dbbb17`, `dev-f19abd`, `dev-7100f3`, `dev-40970c`, `dev-2fef27`, `dev-a98d7a` ([pilot index](../pilots/README.md)). The LF SHA-256 of every file equals the core digests each of these runs recorded in `run.json` (checked on 2026-12-01). |
| `8a62ad5/lwfc/` | `include/lwfc/` of `8a62ad5` (release/rc2, the liveness build that [`plan.json`](../plan.json) `registered_build` binds): the same ten files, extracted with `git cat-file blob 8a62ad5:include/lwfc/<file>`. Each file's Git blob id equals that of `8a62ad5:include/lwfc/<file>` (checked with `git ls-files -s` on 2026-12-01). Eight of the ten are the same blobs as in `68bddd6`; `cells.hpp` and `traffic.hpp` differ. | The 18 registered runs `results/lwfc/<run>/`, shift-a and the eight fault cases in two batches ([registered results](../README.md#registered-results)), which the `evidence` job re-checks. The LF SHA-256 of every file equals `core_sources_sha256_lf` in each run's `run.json` and the core digests of its `controller/qnx-build.json`, the registered build receipt whose SHA-256 `plan.json` `registered_build` names (checked on 2026-12-01; `scripts/test_recheck_lwfc_pilots.py` checks it in every `core` job). |

On 2026-12-01 every file directly in `include/lwfc/` of `release/rc2` at `7ff61cd` still had the same Git blob as at `8a62ad5` (and `include/lwfc/qnx/` the same tree), so `build/lwfc-host` from `--host` replays the registered runs too. The copy keeps them replayable, with their provenance, once the core changes.

[`8a62ad5/recheck-local-2026-12-01.txt`](8a62ad5/recheck-local-2026-12-01.txt) is the transcript (`bash -x`, stdout and stderr) of the `evidence` job's step "Re-check the 18 registered LWFC guest runs …", run as written on the Windows host on 2026-12-01 from 15:17:25 to 15:18:35Z, with `CXX=clang++` of the pinned llvm-mingw toolchain instead of `g++` and CPython 3.12.10. It is host validation, not a GitHub run and not a guest run. All 18 runs reproduced their recorded `check.json`, the 24 tampered copies were rejected, and no retained file changed ([what that means](../README.md#how-it-is-tested)). The reason it prints for `checks.replay.executable_sha256` is the script's wording before a correction made after the run ([earlier text](../README.md#earlier-text-corrected-after-the-review-of-the-registered-re-check-2026-12-01)).

Build and use them:

```sh
python runtime/lwfc/build_lwfc.py --replay-core results/lwfc/replay-cores/68bddd6
python -m scripts.recheck_lwfc_pilots --host-build build/lwfc-host-68bddd6 dev-07494b dev-504ed3 ...
python runtime/lwfc/build_lwfc.py --replay-core results/lwfc/replay-cores/8a62ad5
python -m scripts.recheck_lwfc_pilots --registered --require-all --host-build build/lwfc-host-8a62ad5 shift-a-20261201t120305z ... --negative shift-a-20261201t124203z
```

`--replay-core` compiles only `runtime/lwfc/lwfc_host.cpp`, with `-I` on this folder and not on `include/`, so a file missing from the copy fails the compile instead of falling back to the current core. Its `build/lwfc-host-<commit>/build.json` records the copy's LF digests under their `include/lwfc/` names, which the replay provenance compares with the run's record. `lwfc_host.cpp` itself is the current file; it has not changed since `68bddd6`. Do not edit these copies: a changed byte makes the provenance check fail, which is the point.

To keep another core, create `<commit>/lwfc/` here, extract every file directly in `include/lwfc/` of that commit into it with `git cat-file blob <commit>:include/lwfc/<file>` (not `include/lwfc/qnx/`, which the replay does not compile), compare their LF SHA-256 with the `core_sources_sha256_lf` of the runs that core wrote, and add a row to the table above.
