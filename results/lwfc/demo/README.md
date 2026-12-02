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
  10. stop `lwfc_super` and confirm that `pidin` prints no `lwfc_` line;
  11. the session's slog2 lines and the journal.
- `g2-policy-dev.json` adds optional steps: `secpol -Q`, the security type of each process (`pidin -f a_n`), and probes the pushed policy is expected to refuse.

Both scripts run only on the policy development guest, `lwfc-policy-dev-v1` (hostname `loadwise-lwfc-dev`, built with `mkqnximage --secpol=no`). The guest is the one the owner configuration names, which only `runtime/lwfc/guest.py` reads. Before any guest contact, the tool:

- refuses an owner configuration that does not lie inside a folder named `lwfc-policy-dev-v1`. This ties `--guest-class policy-development-guest` to the configuration, because the hostname is never read;
- never touches the guest that holds the native and registered evidence: an owner configuration, SSH identity file or known_hosts file in a folder named `loadwise-rover` or `rover-8.0.6-v1` is refused, as `runtime/scout_image.py` refuses those names;
- refuses ELFs whose SHA-256 differs from `results/lwfc/plan.json` `registered_build.elf_sha256`, and refuses an existing session folder.

During the session, the tool:

- Checks the guest's identity (QNX 8.0) and refuses to start while another LWFC process runs, or when `pidin` does not answer with its listing.
- Deploys into a fresh `/tmp/lwfc-demo-<session>/` with the digest round trip of `guest.deploy()`.
- Signals `lwfc_super` (the pid of its START line) only while its SSH stream is open, and a child only when its pid is in `lwfc_super`'s SPAWN lines and `pidin` lists it under its name. After the stop, a pid of the session that `pidin` still lists gets `kill -9`. No other process is signalled.
- Removes the guest folder at the end, also after a failure.
- Never runs `uname -n`, `ifconfig`, a network listing, `pidin fds` or `run_shift.py`.
- Ends `completed` (exit 0) only when every step that is not optional passed, `pidin` answered after the stop and printed no `lwfc_` line, and the guest folder was removed. An LWFC process that the session did not start is left alone and noted, and it fails step 10. Otherwise the status is `completed_with_failures`, `failed` or `aborted`, and the session folder is kept as recorded.
- Counts `pidin` as answered only when `grep` ends with 0 or 1 and every line printed is a row of the listing. The shell sees only `grep`'s status, so a `pidin` that fails inside the pipeline prints its message, leaves `grep` with 1 and confirms nothing.

`receipt.json` records in `guest_residue` what a session leaves on the guest:

- The five ELFs and the journal are written into `/tmp/lwfc-demo-<session>/`. In images made by `mkqnximage` (default `--union=yes`), `/tmp` links to `/data/var/tmp` on the guest's persistent data partition, which a boot does not clean. The tool removes the folder at the end.
- slogger2 keeps the `lwfc.<pid>` buffer sets of the session's processes after they exit. The tool removes none.

## A session folder

| File | Content |
| --- | --- |
| `session.jsonl` | One record per line in arrival order: `{host_ns, stream, text, exit}`. `stream` is `note` (the recorder), `cmd` (a command sent to the guest), `out`, `super` (lwfc_super's stdout) or `exit`. |
| `receipt.json` | Schema `loadwise-lwfc-demo/1`. It records the purpose `demonstration session, not registered`, the declared guest class and where it is configured (folder names and yes/no only), never a path, the address or the hostname. It also holds the identity, the ELF digests (plan, local, guest read-back), the digests of the script and the tool, the host clock source and resolution, the UTC start and end, every step and command with its exit code, and the guest residue. |
| `traffic.journal.gz` | The guest journal of `lwfc_traffic`. |
| `slog2info.txt` | The slog2 lines of this session's processes only (`run_shift.slog2_for_run`). |
| `SHA256SUMS` | The digests of the files above. |

Every guest text passes `guest.redact()` and `guest.has_address()` before it is written. A line that names a workstation path (a home folder, the owner configuration or an SSH file it names), SSH key material or an SSH file of the owner is withheld. When the SSH client itself fails (exit 255), only the kind of failure is recorded, never OpenSSH's message, which names the known_hosts path and the host key's fingerprint. The exporter refuses a session folder that still holds such a line or an address.

The clocks are kept apart:

- `host_ns` is `time.perf_counter_ns()` after the session start.
- `LWFC1` lines carry the guest's `CLOCK_MONOTONIC` in ms.
- The two clocks are never subtracted from each other.

## Commands

```sh
python -m runtime.lwfc.demo_terminal --dry-run --bundle <folder of the five ELFs>        # review; contacts no guest
python -m runtime.lwfc.demo_terminal --owner-config <lwfc-policy-dev-v1/operator-local.json> --guest-class policy-development-guest --bundle <folder>
python -m operator_ui.export_lwfc_demo_terminal --session results/lwfc/demo/<session> --out <page.html>
node operator_ui/check_lwfc_demo_terminal.mjs <chrome> <page.html> results/lwfc/demo/<session>
node operator_ui/check_lwfc_demo_terminal.mjs --check <page.html> results/lwfc/demo/<session>
```

The exporter writes one self-contained page with this header: "QNX 8.0 guest · demonstration session <id> · recorded <UTC date> · not registered". The page also has a host-time ruler and `window.demoTerminal.seekNs(n)`, which shows exactly the records with `host_ns <= n`. The browser check compares the shown rows with `session.jsonl` at a set of seek points. It runs at 1920x1080 and at 1536x864 at device scale 1.25, and writes its receipt beside the page.

Rendered pages and their check receipts go into `pages/`, not into a session folder, so that each session folder holds exactly the files its `SHA256SUMS` lists. They also stay out of `results/lwfc/film/`, whose `SHA256SUMS` must list every file in that folder (`scripts/check_lwfc_film.py`).

## Recorded sessions

| Session | Script | Receipt status | Page |
| --- | --- | --- | --- |
| `policy-20261202t002253z` | `g2-policy-dev.json`, on the policy development guest with the development policy in force (the policy id is the output of step 2a in `session.jsonl`) | `completed` | [`pages/demo-terminal-policy-20261202t002253z.html`](pages/demo-terminal-policy-20261202t002253z.html), checked by `check_lwfc_demo_terminal.mjs` (receipt beside it) |

Host tests on a stand-in guest (not QNX): `python -m unittest discover -s tests -p test_lwfc_demo_terminal.py -v`. Set `LWFC_CHROME` to a Chrome executable, with node 22 or later on `PATH`, to include the browser check.
