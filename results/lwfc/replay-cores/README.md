# Frozen LWFC cores for replaying earlier journals

`check_lwfc.py` replays a run's journal through a host build of the portable core (the files directly in `include/lwfc/`) and requires that core to be the one the run's controller was built from (its replay provenance). When the core changes, journals written by the earlier core can only be replayed by a build of that earlier core. Each folder here keeps one such core, byte for byte, so the evidence it wrote stays checkable without the repository history.

| Folder | Core | Runs it replays |
| --- | --- | --- |
| `68bddd6/lwfc/` | `include/lwfc/` of `68bddd6` (release/rc1): the ten files `admission.hpp`, `cells.hpp`, `core.hpp`, `journal.hpp`, `protocol.hpp`, `replay.hpp`, `site.hpp`, `site_model.inc`, `traffic.hpp`, `types.hpp`, extracted with `git cat-file blob 68bddd6:include/lwfc/<file>` | The eleven build-D guest pilots that the `evidence` job re-checks: `dev-07494b`, `dev-bc77ed`, `dev-504ed3`, `dev-d91144`, `dev-7fb9be`, `dev-dbbb17`, `dev-f19abd`, `dev-7100f3`, `dev-40970c`, `dev-2fef27`, `dev-a98d7a` ([pilot index](../pilots/README.md)). The LF SHA-256 of every file equals the core digests each of these runs recorded in `run.json` (checked on 2026-12-01). |

Build and use it:

```sh
python runtime/lwfc/build_lwfc.py --replay-core results/lwfc/replay-cores/68bddd6
python -m scripts.recheck_lwfc_pilots --host-build build/lwfc-host-68bddd6 dev-07494b dev-504ed3 ...
```

`--replay-core` compiles only `runtime/lwfc/lwfc_host.cpp`, with `-I` on this folder and not on `include/`, so a file missing from the copy fails the compile instead of falling back to the current core. Its `build/lwfc-host-68bddd6/build.json` records the copy's LF digests under their `include/lwfc/` names, which the replay provenance compares with the run's record. `lwfc_host.cpp` itself is the current file; it has not changed since `68bddd6`. Do not edit these copies: a changed byte makes the provenance check fail, which is the point.

To keep another core, create `<commit>/lwfc/` here, extract every file directly in `include/lwfc/` of that commit into it with `git cat-file blob <commit>:include/lwfc/<file>` (not `include/lwfc/qnx/`, which the replay does not compile), compare their LF SHA-256 with the `core_sources_sha256_lf` of the runs that core wrote, and add a row to the table above.
