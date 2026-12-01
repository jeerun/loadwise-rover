# LWFC demonstration sessions (not registered)

Each folder here holds one demonstration terminal session on a QNX 8.0 guest. The sessions were recorded for the LWFC film (variant G2 of the film plan).

**They are demonstrations, not registered evidence.** A session folder has no `run.json`, so `scripts/recheck_lwfc_pilots.py` and the registered-run listings ignore it. Its numbers are never cited as results or compared with the 18 registered runs in `results/lwfc/`. No plant is connected: `lwfc_gw` listens only on the guest's loopback interface, the vehicles stay at their home nodes, and no motion is claimed. Only the single guest-session owner records a session.

## How a session is made

`runtime/lwfc/demo_terminal.py` runs a reviewed JSON script from `runtime/lwfc/demo/`:

- `g2-default.json` is the film plan's eleven steps:
  1. deploy and read back the five registered ELFs;
  2. `uname -sr`;
  3. start `lwfc_super`;
  4. `pidin`;
  5. `ls -l /dev/lwfc`;
  6. `cat /dev/lwfc/fleet`;
  7. ESTOP, the fleet table, RESUME;
  8. `kill -9` of the door cell, which is respawned;
  9. `pidin` again;
  10. stop `lwfc_super` and confirm in `pidin` that nothing of the session is left;
  11. the session's slog2 lines and the journal.
- `g2-policy-dev.json` is for the policy development guest. It adds optional steps: `secpol -Q`, the security type of each process (`pidin -f a_n`), and probes the pushed policy is expected to refuse.

The guest is the one the owner configuration names, which only `runtime/lwfc/guest.py` reads. The tool:

- Before any guest contact, refuses ELFs whose SHA-256 differs from `results/lwfc/plan.json` `registered_build.elf_sha256`, and refuses an existing session folder.
- Checks the guest's identity (QNX 8.0) and refuses to start while another LWFC process runs.
- Deploys into a fresh `/tmp/lwfc-demo-<session>/` with the digest round trip of `guest.deploy()`.
- Kills only processes whose pid `lwfc_super`'s own START or SPAWN lines name and `pidin` confirms.
- Removes the guest folder at the end, also after a failure.
- Never runs `uname -n`, `ifconfig`, a network listing, `pidin fds` or `run_shift.py`.

## A session folder

| File | Content |
| --- | --- |
| `session.jsonl` | One record per line in arrival order: `{host_ns, stream, text, exit}`. `stream` is `note` (the recorder), `cmd` (a command sent to the guest), `out`, `super` (lwfc_super's stdout) or `exit`. |
| `receipt.json` | Schema `loadwise-lwfc-demo/1`. It records the purpose `demonstration session, not registered` and the declared guest class, never the address or hostname. It also holds the identity, the ELF digests (plan, local, guest read-back), the digests of the script and the tool, the host clock source and resolution, the UTC start and end, and every step and command with its exit code. |
| `traffic.journal.gz` | The guest journal of `lwfc_traffic`. |
| `slog2info.txt` | The slog2 lines of this session's processes only (`run_shift.slog2_for_run`). |
| `SHA256SUMS` | The digests of the files above. |

Every guest text passes `guest.redact()` and `guest.has_address()` before it is written.

The clocks are kept apart:

- `host_ns` is `time.perf_counter_ns()` after the session start.
- `LWFC1` lines carry the guest's `CLOCK_MONOTONIC` in ms.
- The two clocks are never subtracted from each other.

## Commands

```sh
python -m runtime.lwfc.demo_terminal --dry-run --bundle <folder of the five ELFs>        # review; contacts no guest
python -m runtime.lwfc.demo_terminal --owner-config <operator-local.json> --guest-class registered-evidence-guest --bundle <folder>
python -m operator_ui.export_lwfc_demo_terminal --session results/lwfc/demo/<session> --out <page.html>
node operator_ui/check_lwfc_demo_terminal.mjs <chrome> <page.html> results/lwfc/demo/<session>
node operator_ui/check_lwfc_demo_terminal.mjs --check <page.html> results/lwfc/demo/<session>
```

The exporter writes one self-contained page with this header: "QNX 8.0 guest · demonstration session <id> · recorded <UTC date> · not registered". The page also has a host-time ruler and `window.demoTerminal.seekNs(n)`, which shows exactly the records with `host_ns <= n`. The browser check compares the shown rows with `session.jsonl` at a set of seek points. It runs at 1920x1080 and at 1536x864 at device scale 1.25, and writes its receipt beside the page.

Host tests on a stand-in guest (not QNX): `python -m unittest discover -s tests -p test_lwfc_demo_terminal.py -v`. Set `LWFC_CHROME` to a Chrome executable, with node 22 or later on `PATH`, to include the browser check.
