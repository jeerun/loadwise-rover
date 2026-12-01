# Factory Control page: browser check

`submission/Factory-Control.html` replays one recorded LWFC run on the Transfer Court map. `operator_ui/export_factory_control.py` builds it from the run folder named by `RUN`: since December 1 `results/lwfc/shift-a-20261201t124203z`, the shift-a run of registered batch 2 (`plan.json` was registered at 2026-12-01T12:02:11Z, before the run; its `check.json` confirms the registration). Until then the page replayed `results/lwfc/pilots/dev-504ed3`, a guest development pilot. Everything on the page comes from the run folder:

- **Motion** is the host kinematic plant's 100 ms samples from `plant.ndjson.gz`, shown as recorded and not interpolated. The plant is not physics and not QNX.
- **Decisions** are every W and D record of `controller/guest/traffic.journal.gz`, verbatim. Each row gives the `lwfc_traffic` pid of its incarnation (from the READY line in `super.ndjson`) and its guest `CLOCK_MONOTONIC` ms. The page labels them "Decided on QNX 8.0.0 (recorded)".
- **Process lines** are every non-STATS line `lwfc_super` and its children printed (`controller/super.ndjson`), verbatim, with process, pid and guest ms. STATS lines feed the process table.
- **Terminal** shows the `/dev/lwfc` and `pidin` snapshots and `slog2info.txt`, verbatim. The snapshot shown is the last one the runner had back at that plant time.
- **Host rows** are the runner's operator lines into `/dev/lwfc/control` and fault commands, from `actions.ndjson`.
- **Registration and host**: `plan.json`'s registration time, the host-load summary and runner clock from `run.json`, the guest's `pidin info` (a terminal tab, verbatim), and the checker verdict of every registered run, read from their run folders by `operator_ui/lwfc_registered.py`.
- **Sources** are the files of this tree, in four groups. For a registered run the page claims for each group only what is compared (SHA-256 after LF), and the exporter refuses to build the page unless each comparison holds:
  - *Programs and headers: identical to the registered build* (`release/rc2` `8a62ad5`, `plan.json` `registered_build.source`): each equals its digest in the run's build receipt, `controller/qnx-build.json`, whose own digest `plan.json` registers.
  - *Host scripts: as run*: `plant.py`, `run_shift.py` and `check_lwfc.py` each equal `run.json` `sources_sha256_lf`. `run_shift.py` includes `20e7fbd`, the runner's host-clock record, committed after registration; the page says so only because this run recorded `host_clock` and registered batch 1, which also started after registration, ran an earlier copy without it.
  - *plan.json: as registered*: its `registered_utc`, the shift digest and the five ELF digests are the ones this run's `check.json` and build receipt confirm.
  - *Page tools and notes: this tree*: `runtime/lwfc/README.md`, the exporter and this check are not part of the run.

  Each program shows the ELF digest from `run.json`. The raw-file and source lists are static links, so the judge-site stager sees every file the page links and publishes each one byte for byte.

  *Earlier text of this item (December 1, before `web/finish`; it said more than was compared, because four of the 16 links, `run_shift.py`, `plan.json`, the exporter and this check, differ from `8a62ad5`):* "**Sources** are the files of this tree. For a registered run the page names them as the tree at the registered build (`plan.json` `registered_build.source`), and the exporter refuses to unless every linked program and header equals the run's build receipt (`controller/qnx-build.json`, SHA-256 after LF). Host scripts are compared with `run.json`. Each program shows the ELF digest from `run.json`. The raw-file and source lists are static links, so the judge-site stager sees every file the page links and publishes each one byte for byte."

## Clocks

The timeline is the host's monotonic clock after the shift start. That clock stamps plant samples, frames, runner actions and the arrival of each `lwfc_super` line. Guest `CLOCK_MONOTONIC` values are shown and never converted or subtracted. Slog2 lines carry the guest's wall clock and are not placed on the timeline.

A journal record has no host time of its own, so the page places it through the observations around it. lwfc_traffic wrote the record after processing an observation the host had sent, which gives the lower bound. The host had the record no later than the reply to the next observation the same incarnation processed, which gives the upper bound. The row sits at the upper bound and its tooltip names both. Observations are matched to journal inputs by content, in order, per vehicle, as `runtime/lwfc/check_lwfc.py` `wire_vs_journal` does. In shift-a-20261201t124203z, 30,000 answered observations match 30,000 journal inputs, and the windows of the journal rows with both bounds are 99.8 to 103.3 ms wide (in the earlier pilot dev-504ed3, 5 to 102 ms). Within a window, rows of different processes can appear in the host's order rather than the guest's. The guest ms on each row gives the guest's own order.

## The check

`operator_ui/check_factory_control.mjs` opens the page over `file://` in Chrome with http, https, ws and wss blocked. It runs once at 1440 × 900 and once at 390 × 844 with mobile and touch emulation. It derives every expectation from the raw files itself, without the exporter. It re-verifies the journal checksums and the digests in `run.json`, then recomputes the matching and the placements from `frames.ndjson.gz`. It compares:

- every feed row: order, kind, placement in ns, verbatim text, guest ms, process and pid, both bounds in the tooltip, and the fault/ESTOP flag;
- at 126 plant times (every 20 s, each snapshot boundary, each operator line and alert and the ns before it, and 24 seeded random times):
  - each vehicle's pose as recorded numbers and as displayed text, its map transform, and its permit in force;
  - each cell's plant sensor, position and command, and the cell's last state printed on QNX;
  - the current row, the latest QNX decision, the ESTOP banner and the terminal text.

It also opens a `#t=` deep link and the run-independent `#incident` link, which must come up paused at that plant time and at the first incident. It clicks the pidin, pidin info and slog2info tabs (each verbatim), the next and previous incident buttons, the slider, and play and pause at 10×. An incident is the first QNX-side row that is an alert (else the first QNX-side row) after each host-side fault, ESTOP or RESUME, before the next one; the check recomputes them from the raw rows (in this run the W ESTOP and W RESUME decisions). It presses Space on a summary, an arrow key on a tab and on the terminal, which must keep their own keys, and Space and an arrow key on the page itself, which play and seek. It checks that the raw-file links are exactly the run's files and that each linked source states truly whether it equals the digest the run recorded. Since `web/finish` it also checks that each source is listed under the group its comparison supports, and that the Source note and the two **Sources** lines under **What runs where** make a group's claim only when the run's files support it: `plan.json` only if `check.json` confirms its registration, and `run_shift.py` after registration only if an earlier registered run, without the host-clock record, ran another copy. A load fails on any console error, exception, network request, missing local link or horizontal overflow. The two JPEG screenshots show the first QNX alert of the run, the `W ESTOP` decision. [Receipt](factory-control.json)

```powershell
python -m operator_ui.export_factory_control --check
node operator_ui/check_factory_control.mjs .venv/Scripts/python.exe "C:/Program Files/Google/Chrome/Application/chrome.exe"
node operator_ui/check_factory_control.mjs --check
```

Before the earlier receipt for dev-504ed3 was recorded, the check was run on three tampered copies of that page, in scratch folders. One moved CV1 by 1 cm at a sampled time, one changed one GRANT record's text, and one placed the W ESTOP 1 ms earlier. Each copy failed at the tampered item, and the page was then rebuilt. With the code of that receipt, the same check also passed, in scratch folders, on pages built from the ten other retained build-D runs: dev-07494b, dev-bc77ed, dev-d91144, dev-7fb9be, dev-dbbb17, dev-f19abd, dev-7100f3, dev-40970c, dev-2fef27 and dev-a98d7a. Those runs cover the 30 s smoke shift without any alert, the other shift-a pilot, and all eight draft fault cases. The fault cases include a second traffic incarnation, a cell DEATH and respawn, a gateway kill, a stop/continue, a silenced vehicle, a door obstruction and forged frames. They are pilots too; only dev-504ed3's page was committed then. The current receipt was recorded for the registered run only.

The check runs browser JavaScript and layout only. It shows that the page displays the recorded files faithfully. The QNX evidence itself is the run folder and its `check.json`, written by `runtime/lwfc/check_lwfc.py`. The receipt comes from Chrome on the Windows workstation. A physical phone, Safari and Firefox have not been tested.
