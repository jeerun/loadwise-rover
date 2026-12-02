# LWFC film: LoadWise Factory Control on QNX 8.0

[`submission/LoadWise-Factory-Control.mp4`](../../../submission/LoadWise-Factory-Control.mp4) runs 170.0 s (2:50): 1920 x 1080, 25 fps (4,250 frames), H.264 with English narration, selectable English captions ([SRT](../../../submission/LoadWise-Factory-Control.srt)) and 17 chapter markers, one per cut, under 10 titles. It follows three registered batch-2 runs of LoadWise Factory Control (LWFC) from two shifts. In the shift-a run, plain-text orders reach QNX through a resource manager, every move runs on a lease and an ESTOP stops the fleet. In the traffic-kill run of shift-f, a `kill -9` hits the traffic manager and `lwfc_super` respawns it from its journal; the forged run of shift-f gives the forged-frame result. The narration bridges the first two runs as one shift ([known limits](#known-limits-kept-in-the-film), item 1). The film then shows the security work (marked partial), a startup snippet from a separate image, the independent check with the batch-1 FAIL, the limits and a product line. Its receipt is [`submission/LoadWise-Factory-Control.json`](../../../submission/LoadWise-Factory-Control.json); the cut midpoints are in [`preview.jpg`](preview.jpg).

**What is on screen.** Every QNX frame is recorded output kept in this repository. Nothing ran on the guest for the film (variant G0):

- the registered batch-2 runs [`shift-a-20261201t124203z`](../shift-a-20261201t124203z/), [`shift-f-traffic-kill-20261201t130124z`](../shift-f-traffic-kill-20261201t130124z/) and [`shift-f-forged-20261201t131342z`](../shift-f-forged-20261201t131342z/), replayed by the committed [`Factory-Control.html`](../../../submission/Factory-Control.html) and by a film-source copy of the same page for the traffic-kill run ([`source/`](source/));
- the first session after boot of the separate scout image of 2026-11-24 ([`results/scout-boot`](../../scout-boot/README.md)).

Each cut carries one tag that says what it is: QNX 8.0.0 guest output (recorded, with the run and batch), a host runner command, the host kinematic plant (with its replay or slow-motion factor), QNX decisions, the independent checker (host), controller-reported tables, a diagram, the separate image, or the limits. Two cuts fall short of this: S4's tag does not name the host plant, and S12's does not give its slow-motion factor ([known limits](#known-limits-kept-in-the-film), items 4 and 5). The guest is called a virtual machine; no hypervisor, simulator, CPU vendor, browser or AI product is named. Host monotonic time (plant time), guest `CLOCK_MONOTONIC` and guest wall-clock stamps are labelled where they appear and are never subtracted from one another. The batch-1 gw-kill FAIL (894 ms against a 500 ms limit, 5 replies before READY, a tie on the runner's 15.625 ms host-clock tick) is spoken in the independent-check cut and shown there and on the limits card, in the same type size as the passes.

## Files here

| File | What it is |
| --- | --- |
| [`takes.json`](takes.json) | The 14 takes T01-T14: page, plant window and step, factor, real inputs, scripted scrolls and highlights, clips with their output scale and position, expected feed rows |
| [`screen/`](screen/) | The recorded takes (`<take>-<clip>.mp4`, or `.png` for a one-frame clip) and one receipt per take (schema `loadwise-lwfc-film-screen/1`): page digest, inputs, per-frame plant time, sample, current row and latest decision, expected rows found, text guard, console errors, exceptions and network requests (all 0) |
| [`figures.json`](figures.json) | The 103 figures, claims, code excerpts and references the film shows or speaks, each with its file, locator, clock and expected value |
| [`reference/`](reference/) | The composited frame at each cut's midpoint, made before the final encode; `--check` compares the film with them (SSIM) |
| [`preview.jpg`](preview.jpg) | Contact sheet of the 17 cut midpoints |
| [`source/`](source/) | The film-source page of the traffic-kill run (gzip) with `pages.json` and its two browser-check records (see Deviations, item 1) |
| `SHA256SUMS` | SHA-256 of every file of the release build here, that is every file except this README and `after-review/`; check with `sha256sum --check SHA256SUMS` in this folder |
| [`after-review/`](after-review/) | Added after the independent review of the film (2026-12-02), with its own `SHA256SUMS`: [`living-sources.json`](after-review/living-sources.json), which marks the documents whose film claims are bound by their text (Deviations, item 7); [`source-pages.json`](after-review/source-pages.json), which says which page each kept browser-check receipt checked and how both re-verify (Deviations, item 1); [`check-traffic-kill-reverify.txt`](after-review/check-traffic-kill-reverify.txt), the transcript of that re-verification |

## How it was made

All of it ran on the Windows host on 2026-12-01. No command contacted the QNX guest. The tools were: Python 3.12 for the page wrapper, the recorder's server and `--check`; a Python with Pillow and NumPy (the workstation's Isaac Python, as in [docs/DEMO.md](../../../docs/DEMO.md)) for the build; Node 24; headless Chrome; ffmpeg 9.1 from the project's pixi environment; the built-in SAPI voice through `operator_ui/narrate.ps1`.

```powershell
$py = "<Python 3.12>"; $kit = Join-Path $env:USERPROFILE "isaac62/python.bat"; $chrome = "<chrome.exe>"
$ffmpeg = Join-Path $env:LOCALAPPDATA "LoadWise/gazebo-harmonic/.pixi/envs/default/Library/bin/ffmpeg.exe"
& $py -m operator_ui.export_lwfc_film_pages --run results/lwfc/shift-f-traffic-kill-20261201t130124z
node operator_ui/capture_lwfc_film.mjs $py $chrome $ffmpeg results/lwfc/film/takes.json results/lwfc/film/screen
& $py -m scripts.capture_lwfc_edit --prepare --work build/lwfc-edit
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File operator_ui/narrate.ps1 -Capture build/lwfc-edit
& $kit -m scripts.capture_lwfc_edit --work build/lwfc-edit --ffmpeg $ffmpeg
& $py -m scripts.capture_lwfc_edit --check --ffmpeg $ffmpeg
```

Every producer refuses to replace an existing output; a new version takes a new name. Do not run `operator_ui/capture_dispatch_film.mjs` or `scripts/capture_dispatch_edit.py` for this film: they rewrite the Rack-Dispatch takes and films. Do not run `operator_ui/export_factory_control.py` without `--check`: it rewrites `submission/Factory-Control.html`.

**Recorder.** For every frame it seeks the page with `window.factoryControl.seekNs`, waits two animation frames, checks that the page is at that plant time and captures each clip. A take therefore has exactly one frame per 40 ms of film at its factor, whatever the host load. Clicks and keys are real and hit-tested. The terminal's line wrapping, its scrolls and its line highlights are scripted and recorded as such in each receipt; the highlights use the page's own `.hl` colours, and the text is unchanged. Each terminal take compares the lines it shows with the raw file of the run.

**Edit.** The edit places each take at the position `takes.json` gives it, without rescaling, and draws the band, chips and cards with Pillow. It renders each cut as a lossless segment with its voice and concatenates the segments. The final encode is H.264 at crf 14 (maxrate 3 Mb/s, tune stillimage). The voice is mixed at 1.17 with `sound_bed(170.0)` (seed 5930, 102 BPM), and one measured gain (+0.2 dB) brings the mix to -16 LUFS before a limiter at 0.88. The audio is AAC 144 kb/s, 48 kHz, stereo. The narration reaches the synthesizer as a speech string spelled for it ("Q N X", "Load Wise", "E stop", numbers in words). Captions use the display text, split at sentence ends where a sentence fits two lines of about 42 characters and between words otherwise ([known limits](#known-limits-kept-in-the-film), item 8).

## How it is checked

`python -m scripts.capture_lwfc_edit --check --ffmpeg <ffmpeg>` (Python 3.12, no Pillow) checks the following:

- **Figures.** Every figure is re-read from its file and must equal `figures.json`. Each drawn and spoken number must be licensed by a figure of its element, an identifier (run, file and line, code reference, vehicle, release) or the take's factor. A listed figure must be shown, its clock must match the element's, and the tags must come from the vocabulary. The banned words are checked, and the batch-1 FAIL must appear on the check and limits cards.
- **Integrity.** The film, captions, takes, receipts, reference frames and preview must match the receipt. The edit and its imports must equal the digests it recorded. Every filmed page whose path ends in `.html` must be unchanged; the film-source page of takes T08–T12, a `.html.gz`, is not re-hashed here (see below).
- **Container and media.** 1920 x 1080 H.264 yuv420p at 25/1 with 4,250 frames; AAC LC, 48 kHz, stereo; English mov_text equal to the SRT; 17 chapters equal to the cuts; a clean full decode. Loudness must be -16 ± 1.5 LUFS with true peak at most -1 dBTP, there may be no black frames, and SSIM must be at least 0.97 against every reference frame.
- **Privacy.** The receipt, captions, figure table and take plan may hold no address or workstation path.

For the release build it printed `PASS LoadWise-Factory-Control.mp4 170.0 s, 17 cuts, 103 figures re-read from their files`. The values it recorded:

- 20,525,480 bytes, below the 26,214,400-byte limit of `scripts/check_repo_hygiene.py`;
- SSIM 0.982 to 0.997;
- -16.0 LUFS integrated, -1.1 dBTP true peak;
- spoken pace at most 3.04 tokens per second of voice; every cut's narration starts 0.38 to 0.59 s into the cut and ends at least 1.5 s before the next one.

`scripts/package_submission.py` (`lwfc_film_evidence`) checks the film, its producer, cuts, takes, reference frames and figure table again in the kit.

**What `--check` leaves out.** The independent review found that `--check` passes with the film-source page replaced by another gzip: it re-hashes only pages whose path ends in `.html`, and the five traffic-kill takes recorded the `.html.gz`. The edit is bound to the film by its digest and stays unchanged, so the missing checks are in `python -m scripts.check_lwfc_film --check --negative` (the Python 3.12 standard library, no ffmpeg; git is optional, see below):

- **pages**: every take receipt's page equals the page that the take plan and the film receipt name; the `.html.gz` is gunzipped, and its gzip and page digests and sizes must equal `source/pages.json`, the take receipts and `after-review/source-pages.json`; a `.html` page must equal its digest; the browser-check folders keep their files;
- **sums**: `SHA256SUMS` and `after-review/SHA256SUMS` hold, and each lists every file of its part of this folder;
- **living**: `after-review/living-sources.json` lists exactly the receipt's figures that cite the living documents, with the build-time digests the receipt recorded, and every bound phrase is in its document and in the edit's source;
- **limits**: the [known limits](#known-limits-kept-in-the-film) below still describe the film's record;
- **--negative**: a forged or recompressed film-source page, a changed reference frame, unlisted files, a living document without its phrase, a marker with another build digest and a caption cue that no longer ends mid-sentence must each fail the check that covers it.

With git, a repository and the build commit in the clone, **living** also compares each living document at that commit with its build digest; without git, in an extracted kit (no `.git`) or in a shallow clone, it skips this step and says why. A file that a check needs and that is missing or unreadable is a FAIL line of that check.

`python -m unittest -v scripts.test_check_lwfc_film` runs in a repository checkout, or in a kit that ships `scripts/test_check_lwfc_film.py`. It runs the same checks, also with a missing file, without git and without a repository. It also removes each phrase of `living-sources.json` from its document in memory, requiring the edit's own figure to change. Since the review, `lwfc_film_evidence` also compares the film-source page with `source/pages.json` and the take receipts, checks both `SHA256SUMS` lists against the kit, and reads the living documents' exemption from `after-review/living-sources.json`.

## Deviations from the film plan, kept visible

1. **The film-source page's browser check.** In a scratch export of the tree, the unchanged `operator_ui/check_factory_control.mjs` checked the traffic-kill page: 214 rows and 75 plant times on desktop and phone; 0 console errors, exceptions and requests. It then failed its own receipt verification, because for a fault run it expects `fault.json` twice in the raw-file list (once from `run.json` `files_sha256`, once more as an existing extra file). That FAIL is kept in [`source/check-traffic-kill/`](source/check-traffic-kill/). A scratch copy with the one-line change in [`check_factory_control.dedup.diff`](source/check-traffic-kill-dedup/check_factory_control.dedup.diff) passed ([`source/check-traffic-kill-dedup/`](source/check-traffic-kill-dedup/)). The committed check is unchanged: `submission/Factory-Control.html` embeds its digest. The kept FAIL receipt itself records no failure (`"failures": []`), because the check writes its receipt before it verifies it, and its `page.path` is `submission/Factory-Control.html`, the fixed path the check reads, which in the scratch export held the film-source page (`e4bce714…`, not the committed page `f65e9186…`). [`after-review/source-pages.json`](after-review/source-pages.json) records this for both receipts, and [`after-review/check-traffic-kill-reverify.txt`](after-review/check-traffic-kill-reverify.txt) shows the FAIL again: re-verified on 2026-12-02 in a scratch export, the unchanged check stops with `AssertionError [ERR_ASSERTION]: desktop raw-file links` (exit 1) on either receipt, and the deduplicated copy passes both (exit 0).
2. **Viewport.** The takes use the page's desktop layout (1536 CSS px wide, device scale 1.25). The viewport is 4,400 CSS px tall rather than 864, so that every clip lies inside it at window scroll 0. A trial with beyond-viewport captures moved the feed's own scroll position past the current row; the tall viewport removed that.
3. **Clip scales.** The scales were set so that each clip fits the 1920 x 968 picture area at 1:1 next to its chips: 1.8 to 2.0 for the terminal, 0.97 to 1.6 for the map, feed and cards. They replace the plan's nominal 1.25 to 2.5. `takes.json` lists them.
4. **Encode.** At crf 20 with a 1.0 Mb/s cap the first trial came to 12.2 MB, and the text-dense terminal cuts fell below SSIM 0.97. The film uses crf 14 with a 3 Mb/s cap (20.5 MB). SSIM is measured on the exact frame number, not by seeking.
5. **Frozen frames.** freezedetect (n = 0.001, d = 2) also reports slowed replays of 100 ms plant samples and small moving glyphs. The check therefore uses the holds the edit composed: the freezedetect spans of the lossless cut segments. A film span outside them fails only when its first and last frames are the same picture (PSNR ≥ 45 dB). Two such spans remain, recorded with their PSNR: 38.28-42.0 s (S4, 39.5 dB) and 161.28-165.76 s (S17, 36.7 dB). In both, vehicles move and the clock advances.
6. **Loudness.** The limiter runs with auto-level off, so its 0.88 limit holds. One measured gain sets the integrated loudness.
7. **Living documents.** Claims from `submission/ENTRY.md`, `docs/SOURCES.md`, `results/lwfc/README.md` and `results/scout-boot/README.md` are bound by their text, not their line, so later edits to those files keep `--check` meaningful. The line numbers the film shows (for example `results/lwfc/README.md l.143`) are those of the build commit. The receipt's figure table and `figures.json` still record a digest for each of these files, as for every other source, and until the review nothing in the data said that these four digests are provenance only: the exemption was in code (`LIVING` in the edit, a tuple in `lwfc_film_evidence`). The film branch then edited `submission/ENTRY.md` and `results/lwfc/README.md` to link the film (`fbb1ecf`), after the receipt had recorded their digests, so 12 figure-table digests no longer equal those files. [`after-review/living-sources.json`](after-review/living-sources.json) now states the exemption in data: for each document its build commit and digest, and each figure's bound phrases.
8. **S7 role labels.** The dated section "QNX references for the LWFC film" in [docs/SOURCES.md](../../../docs/SOURCES.md) records the two QNX 8.0 pages, read in a browser on 2026-12-01. The film therefore uses variant S7-A.

## Known limits kept in the film

The independent review of the film (2026-12-01/02) found these. The film, its captions and its receipt stay as made; a remake would be a new film under a new name, and the wording given here is for it. `python -m scripts.check_lwfc_film --check` (limits) re-derives each item from the film's record and the files cited.

1. **Three runs, narrated as one shift.** The film joins three registered batch-2 runs of two shifts. S1–S7, S15 and S17 show `shift-a-20261201t124203z` (shift-a: 12 orders and an ESTOP line); S9–S13 show `shift-f-traffic-kill-20261201t130124z` (shift-f: 4 orders and no ESTOP); the S13 card shows `shift-f-forged-20261201t131342z` (shift-f). Of S9–S13, only the band tags of S9 and S13 name the run. The narration bridges the runs as one shift: "Mid-shift, ESTOP goes into the control file" (S5), "Now, kill the traffic manager outright" (S9) and "All four orders finished" (S12, the four orders of shift-f, after S3 showed shift-a's orders O01–O05). The receipt's title ("one shift, stop, crash, recover"), the edit's docstring and the subject of commit `c115f53` also say one shift. A remake would name the run in every tag and say at S9: "In a second registered run, of the four-order shift-f, kill the traffic manager outright."
2. **"Ours are seven more, each at a fixed priority" (S7).** `lwfc_super`, `lwfc_traffic` and the cells receive on channels created with `_NTO_CHF_FIXED_PRIORITY` ([`lwfc_super.cpp`](../../../runtime/lwfc/lwfc_super.cpp) line 159; `kServerFlags` in [`qnx.hpp`](../../../include/lwfc/qnx/qnx.hpp) line 258), and `lwfc_gw` has no channel. `lwfc_statusd` starts at SCHED_RR 10, but its resource-manager channel (`dispatch_create()`) has no fixed priority, so each request runs at the priority of the client that sent it ([`lwfc_statusd.cpp`](../../../runtime/lwfc/lwfc_statusd.cpp) lines 1–2; [`runtime/lwfc/README.md`](../../../runtime/lwfc/README.md) line 244). The S7 chip and the S8 diagram show the base priorities. A remake would say "each started at its own SCHED_RR priority".
3. **"answers only registered senders" (S13).** `lwfc_traffic` and the cells accept a request only from the pid that `lwfc_super`'s roster registered for its role ([`runtime/lwfc/README.md`](../../../runtime/lwfc/README.md) line 248). `lwfc_statusd` is a resource manager: `/dev/lwfc/fleet`, `cells` and `orders` (mode 0444) and `/dev/lwfc/control` (mode 0200) serve any local process that the file modes allow, with no roster check ([`lwfc_statusd.cpp`](../../../runtime/lwfc/lwfc_statusd.cpp) line 227). The film shows this itself: S6 reads `cat /dev/lwfc/*` from a guest shell, and S3 says the host runner writes the operator lines into `/dev/lwfc/control` from a guest shell. The figure `c_registered_senders` only checks that line 248 holds the roster rule, so `--check` could not catch the generalisation. A remake would say "the traffic manager and the cells answer only senders the supervisor registered".
4. **The S4 tag does not name the host plant.** S4's tag reads "QNX DECISIONS, RECORDED · D GRANT / D PERMIT, journal l.573-800 · guest CLOCK_MONOTONIC 2,829,694-2,831,893 ms · slowed 2.5x". The left half of the picture is the host kinematic plant's map, with FL1 driving, and the slow-down (take T04: 16 ms of plant time per 40 ms frame) belongs to that replay, not to the guest clock beside it. A remake would tag it "HOST KINEMATIC PLANT UNDER QNX DECISIONS + QNX DECISIONS, RECORDED", with the factor next to the plant.
5. **S12 does not state its slow-down.** S12 replays the host plant 8x slowed (take T11: 5 ms of plant time per 40 ms frame), but its tag, "HOST PLANT + INDEPENDENT CHECKER (host clock), then QNX 8.0.0 GUEST OUTPUT · snapshot-t175000.txt, the first after the kill", gives no factor, and no clock clip is on screen. The edit's text check validates a factor only where one is drawn. A remake would add "slowed 8x" to the tag.
6. **The S8 journal label.** The diagram labels `lwfc_traffic` "journal: fdatasync before the reply". Every journal record is written before the reply it covers, but only a batch that holds a W record is `fdatasync()`ed first (`--sync w`; [`lwfc_traffic.cpp`](../../../runtime/lwfc/lwfc_traffic.cpp) lines 124–126; [`runtime/lwfc/README.md`](../../../runtime/lwfc/README.md) line 241). In the shift-a run, `controller/snapshot-t132500.txt` line 31 reports 13,006 journal writes and 41 syncs. A remake would label it "journal written before the reply; W batches fdatasync'd".
7. **The S11 chip covers a table row.** The GUEST CLOCK_MONOTONIC chip starts at y = 300 px and overlaps the bottom of the process-table clip (y = 9 to 357 px), so the `lwfc_statusd` row shows through the 95 % opaque chip as a ghosted line (frame 2587, 103.48 s). The chip's own figures are unaffected. A remake would place the chip below y = 360 px or make it opaque.
8. **Captions break inside sentences.** The edit splits the captions at sentence ends where a sentence fits two lines of about 42 characters, and between words otherwise, so cues 13, 21, 25 and 29 of the 34 end mid-sentence. A remake would split long sentences at clause boundaries.
9. **Chapter titles repeat.** The film has 17 chapter markers, one per cut, under 10 titles: "Orders and leases" (S3, S4), "Emergency stop" (S5, S6), "Why QNX" (S7, S8), "Kill the traffic manager" (S9–S12) and "Security and startup" (S13, S14) each mark more than one cut, so a player's chapter list repeats them. A remake would use the cut titles or merge those markers.

## Owner decisions taken as defaults

The film uses the defaults until the owner says otherwise:

- "virtual machine" on screen, with no hypervisor name;
- the IFR figure with its docs/SOURCES.md citation on screen;
- the synthesized voice;
- the S14 boot insert kept (170 s);
- the security-policy slot S13-P omitted;
- no G2 demonstration session; S1 shows the recorded `pidin info`, and a later take T00 can replace it.

The film is linked beside the existing films; it is not the primary "Video for review", and `recommended_film()` in `scripts/package_submission.py` still names Rack-Dispatch. Making it primary changes three places: that function, the "Video for review" paragraph of [submission/ENTRY.md](../../../submission/ENTRY.md), and the film named in [docs/JUDGES.md](../../../docs/JUDGES.md). The YouTube upload of exactly this receipted MP4 (SHA-256 in its receipt) belongs to the owner.

## Earlier text (corrected after the independent review of the film, 2026-12-02)

These passages described the film before the review and were corrected before the film branch was merged. They are kept verbatim. `README.md` and `submission/ENTRY.md` keep their earlier text in place.

- This page, opening paragraph: "It follows one registered factory shift of LoadWise Factory Control (LWFC). Plain-text orders reach QNX through a resource manager, every move runs on a lease, an ESTOP stops the fleet, and after a `kill -9` of the traffic manager `lwfc_super` respawns it from its journal."
- `docs/DEMO.md`: "The 2:50 LWFC film follows one registered QNX shift and has its own producers."
- `submission/REVIEW.md`: "For the QNX process set itself, watch the 2:50 LWFC film: one registered shift's orders, leases, ESTOP and a `kill -9` of the traffic manager with its respawn from the journal, each cut labelled as recorded guest output, host runner, host plant or checker, then the independent check with the batch-1 FAIL and the limits."
- `submission/HANDOFF.md`: "The 170-second LWFC film shows one registered factory shift decided on QNX 8.0, from recorded guest output, with its batch-1 FAIL and limits."
- `docs/JUDGES.md`, the registered factory shift's row: "[Film of the shift, 2:50]".
- `scripts/package_submission.py`, the comment on `LWFC_FILM`: "The film of one registered LWFC shift (scripts/capture_lwfc_edit.py); not the recommended film until the owner says so."
- This page, opening paragraph, on the chapters: "selectable English captions ([SRT](../../../submission/LoadWise-Factory-Control.srt)) and 17 chapters."
- This page, How it was made, Edit: "Captions use the display text, split at sentence ends."
- This page, Files here, `SHA256SUMS`: "SHA-256 of every file here except this README; check with `sha256sum --check SHA256SUMS` in this folder".
- This page, How it is checked, Integrity: "Every page filmed must be unchanged."

The confirmation review of these corrections found that the corrected `submission/REVIEW.md` sentence named two of the three runs and still said that every cut was labelled, that `scripts/check_lwfc_film.py` stopped with a traceback where git was not installed, and that the known limits held numbers that no script checked. These passages were replaced after it and are kept verbatim:

- `submission/REVIEW.md`, as first corrected after the review: "For the QNX process set itself, watch the 2:50 LWFC film: the orders, leases and ESTOP of the registered shift-a run, then a `kill -9` of the traffic manager and its respawn from the journal in a registered shift-f run, each cut labelled as recorded guest output, host runner, host plant or checker, then the independent check with the batch-1 FAIL and the limits."
- This page, How it is checked, what `--check` leaves out: "The edit is bound to the film by its digest and stays unchanged, so the missing checks are in `python -m scripts.check_lwfc_film --check --negative` (Python 3.12, no ffmpeg):"
- This page, How it is checked, the unit test: "`python -m unittest -v scripts.test_check_lwfc_film` runs the same checks and also removes each phrase of `living-sources.json` from its document in memory, requiring the edit's own figure to change."
