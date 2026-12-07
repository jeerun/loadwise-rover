# The next LWFC build

**Demonstration, not registered.** This folder holds changes to the LWFC programs that came after the registered build. They are kept as an overlay beside the registered sources. No registered run used them, and nothing here changes a registered result.

## Why an overlay

The LWFC sources of this repository are those of the registered build: the 25 files its build receipt names (the headers of `include/lwfc/`, the five `runtime/lwfc/lwfc_*.cpp`, and `build_lwfc.py`, `contract.py` and `gen_model.py` beside them), and the host tests in `tests/lwfc/`, which are built against them. Several records bind the 25 files byte for byte:

- `results/lwfc/plan.json` names the build receipt of the registered build (`registered_build`), that receipt lists their digests, and `tests/test_lwfc_policy.py` compares the C++ sources of the tree with it;
- each of the 18 registered runs carries the build receipt with the same digests;
- the Factory Control page links the registered build's copy of the sources (`operator_ui/export_factory_control.py --check`);
- the film record cites two source lines by number (`scripts/check_lwfc_film.py`).

A change made in place would cut the tree loose from that evidence. So the registered files stay as they are. A change is reviewed here, built from here and demonstrated from here, and it moves into the tree when a new build is registered ([next actions](../../../docs/NEXT_ACTIONS.md)).

## What the overlay changes

`overlay/` mirrors the repository's paths. `build_next.py` copies the registered inputs of the build into `build/lwfc-next/tree/` and lays these six files over their namesakes:

| File | Change | Origin |
| --- | --- | --- |
| `include/lwfc/qnx/period.hpp` | `LatencyStats`, a fixed-size histogram for handling times | branch `feat/judge-ready-qnx-hardening`, `e16cea80` |
| `runtime/lwfc/lwfc_gw.cpp` | A `LATENCY` line after every `STATS` and `STOP` line: the time from `recvfrom()` to the last `sendto()` of the reply, for answered requests only | the same commit |
| `tests/lwfc/test_lwfc_qnx.cpp` | Host checks of `LatencyStats` | the same commit |
| `runtime/lwfc/lwfc_super.cpp` | With `LWFC_TYPED_SPAWN=1`, each child is spawned into its own security type by a derive name (`secpol_posix_spawnattr_settypeid()`); a child whose type cannot be set is not started | the same branch, `1adbd214` |
| `runtime/lwfc/build_lwfc.py` | `lwfc_super` links `libsecpol` | the same commit |
| `include/lwfc/qnx/qnx.hpp` | `drop_root()` keeps `PROCMGR_AID_XPROCESS_QUERY` allowed for the user the service drops to, so that `parent_of()` can still read a server's parent from `/proc/<pid>/ctl` | the review of 2026-12-07 ([the failed pilot and the probe](../../../results/lwfc-nonroot/README.md)) |

`policy/lwfc-roles.secpol` is the per-role policy the typed spawn needs: the reviewed floor `runtime/lwfc/policy/lwfc.secpol`, a `derive_type` rule per role, and io-sock's ability `network/jailroot` for `lwfc_gw_t` alone.

`tests/test_lwfc_next.py` pins both versions of every overlaid file by LF SHA-256, so neither the registered file nor the overlay file changes without a new review. It also reads the policy floor against the overlaid sources with the rules of `tests/test_lwfc_policy.py`.

## Build

```
python runtime/lwfc/next/build_next.py --list                      # the six files, registered and next digests
python runtime/lwfc/next/build_next.py --host                      # host build and tests of the overlaid tree
python runtime/lwfc/next/build_next.py --qnx-target gcc_ntox86_64  # inside the QNX SDP 8.0 environment (q++)
```

The host build needs no SDP and runs in CI. The QNX build writes the five ELFs and their receipt to `build/gcc_ntox86_64/lwfc-next/`. Nothing under `build/` is committed.

## Run on a guest

Only on a development guest, never on the guest of the registered runs. A run of the next build is a pilot (`run_shift.py --pilot`), written under `build/lwfc-dev/`.

```
# off root: the services drop to user 100 (run_shift.py accepts no ":" in --super-args)
python runtime/lwfc/run_shift.py --pilot --owner-config <operator-local.json> --shift tests/lwfc/shift_smoke.json \
    --bundle <absolute path>/build/gcc_ntox86_64/lwfc-next --super-args "--run-id {run} --bin-dir {dir} --run-dir {dir} --port {port} -U 100"
python runtime/lwfc/check_nonroot.py build/lwfc-dev/<run> --user 100

# one security type per process: push a policy that holds the role types first (runtime/lwfc/lwfc_image.py push)
python runtime/lwfc/next/roles_shift.py --owner-config <operator-local.json> --shift tests/lwfc/shift_smoke.json \
    --type lwfc_super_t --expect-policy-id <id> --bundle <absolute path>/build/gcc_ntox86_64/lwfc-next
```

`roles_shift.py` is `runtime/lwfc/policy_shift.py` with three differences: it exports `LWFC_TYPED_SPAWN=1`, it expects every process in its own role type, and it asks `pidin` for a 32-character type column.

## What ran

[results/lwfc-next](../../../results/lwfc-next/README.md) keeps the pilots of 2026-12-07 on the policy development guest: the set off root, the set with one type per process, and a probe of the channel rules. `python -m scripts.check_qnx_demonstrations` checks those records.

## What is still open

- **Not registered.** A registered build needs a new plan entry, runs on the evidence guest by its session owner, and the four bindings above moved to the new sources.
- **Off root and typed spawn were not combined.** `lwfc-roles.secpol` grants its abilities to root only. A run with both needs nonroot grants in the policy and a test of them.
- **One guest.** Every run so far is from one VirtualBox guest whose timers are irregular ([results/rt-latency](../../../results/rt-latency/dev-guest-20261207/README.md)).
