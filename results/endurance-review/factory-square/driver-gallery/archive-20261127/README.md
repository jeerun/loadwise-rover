# Driver gallery of November 27, 2026 (archived)

These are the driver-gallery photographs, their previews and the onboard drive film, with the two receipts that bind them, exactly as they were at commit `89d5fc9`. Each file is byte for byte the blob `89d5fc9:results/endurance-review/factory-square/driver-gallery/<file>`. They are kept here so that no recorded media is lost.

**The current files are the ones next to this folder**, in `results/endurance-review/factory-square/driver-gallery/`. Pages, recorders, checks, the judge-site stager and the kit verifier read those named files (`scripts/driver_photographs.py`, `operator_ui/check_judge_gallery.mjs`, `operator_ui/check_onboard_motion.mjs`, `scripts/stage_judge_site.py`, `scripts/package_submission.py`), never this folder. It is not published on the judge site. The kit's source archive carries it with the rest of the repository.

- **What they show.** The factory control room of `submission/Fleet-Orders.html` with SHA-256 `d07bbf6a4e8b100102851eff989f1b5f6748313f5acdaa0b0e729edaaa264e8f` (`photographs.json` `browser.app_sha256`, `drive.json` `app_sha256`). That edition was committed in `55258fb` on 2026-11-27. It is the control room before `web/polish` added the replay of the registered LWFC shift: it has no **Registered QNX shift** button, no replay sentence under **What runs where** and no **Evidence** entry for it.
- **When they were recorded.** The receipts state no clock time. `photographs.json` names the checkout the photographs were taken from, `browser.revision` `55258fb`, committed at 2026-11-27 22:26:16 −07:00 (2026-11-28 05:26:16 UTC). The files were committed in `b58dd3e` at 2026-11-27 22:44:09 −07:00 (05:44:09 UTC). The folder is named after that date, November 27, in the workstation's time zone (UTC−07:00).
- **Until when they were current.** `web/polish` re-shot them on 2026-12-01 for the control room `0732194bd180c704a5c5f76ed392c6d37500018934a2af34fee32044515a6af9` (commit `37cd03b`, merged into `release/rc2` at `7ff61cd`), because `drive.json` and `photographs.json` bind the Fleet-Orders application digest. The exterior photograph, its preview, `reverse-angle.jpg` and `sensor-rtx.jpg` did not change and are not repeated here.
- **The drive film.** The archived `drive.json` records 930 composited frames (`composited_frames`), 61 forward and 82 reverse moving samples (`cameras.front.moving_samples`, `cameras.rear.moving_samples`) and an 18.6 s film (`movie.duration_s`), in Chrome/158.0.8127.38.

| File | Bytes | SHA-256 | Bound by |
| --- | --- | --- | --- |
| `front.jpg` | 470,054 | `cc9036dd63e17888bbc5957d613995c65eaca32a7e14dceae8d50441671868b7` | photographs.json `photos.front.full_sha256` |
| `front-preview.jpg` | 51,738 | `3d7a07c5381e4b5bb94ab864ad0cec8e33f35890e5aea951e50023a035a113bb` | photographs.json `photos.front.preview_sha256` |
| `rear.jpg` | 602,627 | `786dc0d97871c9e679e91649df6feab47235baf141aa2d3a810826a5e4d3da5b` | photographs.json `photos.rear.full_sha256` |
| `rear-preview.jpg` | 71,061 | `9b6917d23681ec7874a43a64f42f001123b99b180a225a6a4fe13ba4af1b324b` | photographs.json `photos.rear.preview_sha256` |
| `onboard-drive.mp4` | 3,878,997 | `ad129d11a794c51fd1c5c7391237c44c23377125f6044b3a7d7712850be69644` | drive.json `movie.sha256` |
| `drive.json` | 73,646 | `367a25689daf3e0032ee08f0058edc3ae2d6f217062c5160ca4575afb214b5a2` | the drive film's receipt |
| `photographs.json` | 21,547 | `d69ade639fa1599e1695da339e0e0b36b3ac11792f9339cc9a081d5d2ac9ca44` | the photographs' receipt |

To check a file against its source, compare `git hash-object --no-filters <file>` with `git rev-parse 89d5fc9:results/endurance-review/factory-square/driver-gallery/<file>`, or its SHA-256 with the digest its receipt binds.
