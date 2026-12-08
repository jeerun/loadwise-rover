# Online receipts: what the hosted judge site served

Each receipt in this folder (and the `online/` folders beside the offline receipts) records what a real
Chrome browser read from a hosted deployment of the judge site at one moment. An online receipt therefore
describes a **published release**, not the pages in the current checkout.

## The release record

`release.json` lists the releases observed by the online browser checks, oldest first. The last entry is
the most recent documented visit. Use the Pages deployment verification to check what the live site serves.
Each release records:

- `id` and the site `url`, which may carry a project path (`https://<owner>.github.io/loadwise-rover/`);
- the Git revision whose pages carry the same SHA-256 digests (`repository_revision`);
- the application digest of every page the receipts bind, and the served `/manifest.json` digests that the
  receipts read (`manifest_observed`);
- optionally its publication record (`publication_record`, `publication.json` for the November archive)
  and its Pages verification (`verification`, with the served manifest digest `manifest_sha256`);
- the receipts that observed it (`observed_by`) and the check that verifies each one.

A receipt belongs to exactly one release: the one whose `observed_by` lists it, and every URL the receipt
recorded as its source lies under that release's `url`. A new recording never overwrites a registered
receipt; the recorders refuse and ask for the release's own folder.

The online modes of the browser checks verify every registered receipt against the release that lists it:

| Receipt of the November archive | Check |
| --- | --- |
| `twin-mobile-pick/first-visit/online/browser.json` | `node operator_ui/check_first_visit.mjs --check-public` |
| `factory-square/usability/online/browser.json` | `node operator_ui/check_pallet_quick.mjs --check-public` |
| `factory-square/rack-slot-orders/online/browser.json` | `node operator_ui/check_rack_slot_desk.mjs --check-public` |
| `factory-square/practice-visibility/online/check.json` | `node operator_ui/check_practice_visibility.mjs --check` (online editions) |
| `factory-square/online/qnx-coverage/pallet-rack/browser.json` | `node operator_ui/check_qnx_coverage.mjs --check-public` |

The Pages release `pages-2026-12-07` has the same five receipts, in
`factory-square/online/releases/pages-2026-12-07/`: `first-visit/browser.json`, `usability/browser.json`,
`rack-slot-orders/browser.json`, `practice-visibility/check.json` and `qnx-coverage/browser.json`, beside
the release's Pages verification, `pages-verification.json`. The same five commands verify them against
that release.

Each check prints a `NOTE` when the checkout no longer holds a page of a release. That is expected for
earlier releases: the current pages are covered by the offline and loopback-staged receipts (`--check`,
`--check-offline`), which bind the checkout's own page digests. No check contacts the site, and no online
receipt was regenerated without a browser visit to the site.

`python -m scripts.check_public_release` checks the record itself: its schema, each release's publication
and Pages verification records, and that every registered receipt exists, is registered once and came from
its release's site. In GitHub Actions it raises a warning while the newest release is behind the checkout.
`python -m scripts.check_public_release --history` also rebuilds every application digest, and every source
that a published QNX-Coverage page cites, from each release's revision. Since December 8 it also compares a
release's manifest entries with the manifest copy at that revision, and its coverage receipt with the index
of the page at that revision ("What holds a receipt to its release" below). It needs a clone that contains
those revisions; a shallow CI checkout does not. The `evidence` job therefore fetches the revision of every
release in the record before it runs this check.

## Before submission: fail while the site is stale

`python -m scripts.check_public_release --require-current` fails unless the newest release serves this
checkout: every registered page must carry the checkout's digest, and the release's served manifest must be
the stage that the gallery browser receipts observed (which `check_judge_gallery.mjs --stage` binds to this
checkout in CI). `python scripts/package_submission.py KIT.zip --require-current` applies the same rule to a
kit. Both failed until the first Pages release was recorded on December 7; see the current state below.
*Earlier text:* "Both fail today; see the current state below."

## After a GitHub Pages deployment: record the new release

`.github/workflows/pages.yml` deploys the package staged by `python -m scripts.stage_judge_site` from main.
The stage is byte-identical on every Python and zlib build, because the stager reuses committed gzip
encodings instead of compressing (`scripts/judge_fleet_orders.py`, `scripts/judge_shared_pages.py`). With
the deployed commit checked out, `SITE=https://<owner>.github.io/loadwise-rover/`, a release id such as
`pages-YYYY-MM-DD` and `R=results/endurance-review/factory-square/online/releases/<id>`:

1. stage that commit and verify the deployment file by file, keeping the record:
   `python -m scripts.stage_judge_site` and
   `python -m scripts.verify_pages_site $SITE --receipt $R/pages-verification.json`;
2. run the online recorders against the site, each into the release's folder (Chrome and a Python
   interpreter as for the offline recordings):
   - `node operator_ui/check_first_visit.mjs PYTHON CHROME $SITE $R/first-visit`
   - `node operator_ui/check_pallet_quick.mjs PYTHON CHROME ${SITE}submission/Fleet-Orders.html $R/usability`
   - `node operator_ui/check_rack_slot_desk.mjs PYTHON CHROME ${SITE}submission/Fleet-Orders.html $R/rack-slot-orders`
   - `node operator_ui/check_practice_visibility.mjs PYTHON CHROME ${SITE}submission/Fleet-Orders.html $R/practice-visibility`
   - `node operator_ui/check_qnx_coverage.mjs PYTHON CHROME ${SITE}submission/QNX-Coverage.html $R/qnx-coverage`
     (this recorder takes an `https` address, or none to open the checkout's file)
3. append the release: `python -m scripts.check_public_release --add-release <id> --url $SITE`. It takes
   the revision from HEAD, the page digests from the checkout (they must equal HEAD), the served manifest
   from the verification record (it must equal the stage and the gallery receipts' manifest), and registers
   every receipt found in `$R`. A gallery receipt of that commit must keep the deployed manifest beside it
   (`gallery/browser/manifest.json` or `driver-gallery/workstation/manifest.json`, as the gallery recorder
   saves it), because `--history` compares the release's entries with that copy. The earlier releases and
   their receipts stay as they are;
4. verify: the five checks above (each now also verifies the new receipts), then
   `python -m scripts.check_public_release --require-current`, which passes once the newest release serves
   this checkout.

## Current state: the Pages release of December 7

`pages-2026-12-07` is the newest release in `release.json`.

- **Deployment.** `python -m scripts.verify_pages_site` compared the site with the stage of commit
  `564dc7c9d8e3` file by file on December 7, 23:05 UTC: 382 files, no difference, served manifest
  `25d5612b…`. That manifest is also the one the gallery browser receipts observed.
- **Visits.** The five recorders opened the site with Chrome 158.0.8127.108 on the same day, between 23:06
  and 23:17 UTC. Their receipts bind Fleet-Orders.html `9c05b1c7…`, the application the map's loader
  assembles.
- **Check.** At the commit that records this release, the five commands above pass for both releases and
  `python -m scripts.check_public_release --require-current` passes. It fails again as soon as a later
  commit changes a registered page or the stage. Then deploy that commit and record a new release with
  the steps above. The earlier releases stay.

This edition of the site serves three files in another form than the checkout holds them. The recorders
store what they read, and `--add-release` stores the manifest's entry for each file
(`manifest_observed` in `release.json`), so a check can compare the two without the site:

- **The loader's start script.** The Fleet-Orders loader no longer carries its start script inline. It
  names `open-fleet.js` with an integrity value. `check_pallet_quick.mjs` stores the digest of the script
  Chrome received (`25dc7579…`) and the two pieces of text that the stage adds to the template's script.
  The check rebuilds the script and the loader from `operator_ui/static/fleet_orders_online.html` and
  compares both digests.
- **A page served as a transport.** `Shipping-Forklift.html` is served as a small document (`dd20d9a6…`)
  that assembles the page from a payload and byte ranges of the fleet map, checks its SHA-256 and writes it
  into itself. `check_qnx_coverage.mjs` stores the digest of the served document and the digest of the
  text it wrote (`021b92d4…`, the checkout's `submission/Shipping-Forklift.html`) under `hosted_pages`.
- **A public reading copy.** The stage publishes a public reading copy of `Factory-Control.html`
  (`scripts/lwfc_public_sources.py`). The recorder stores its digest (`911fdb71…`) under `hosted_pages`;
  the checkout's own file is covered by the offline receipt.

## What holds a receipt to its release

A receipt states what a browser read, and a check applies the rules that fit what the receipt states. A
receipt that left something out was therefore checked by fewer rules. An independent review on December 7
showed this with altered copies. A coverage receipt without one of its replays passed. So did a first-order
receipt rewritten as a visit to a whole page, and a release record with a changed manifest entry that no
check reads. Since December 8 each of these is compared with something that the receipt does not state
itself:

| What is compared | With what | Where |
| --- | --- | --- |
| A release's `manifest_observed` | Exactly the entries, as the online checks read them, of the manifest whose SHA-256 the release records (`manifest_sha256`). The gallery recorder keeps a copy of the stage manifest beside each gallery receipt. | `python -m scripts.check_public_release` while the checkout keeps the copy with that digest; `--history` at the release's revision |
| A release's Pages verification | A release names the `pages-verification.json` that its folder keeps, and that record names the same manifest digest. | `python -m scripts.check_public_release` |
| The groups and entries of a coverage receipt | The index in the markup of the release's `submission/QNX-Coverage.html`: every group in order, and every entry with its group. | `check_qnx_coverage.mjs` while the checkout holds the release's page; `--history` at the release's revision |
| The replays in the two views of a coverage receipt | Exactly the replays that the listed entries link; six entries link one each. Every recorded source is cited by an entry. | `check_qnx_coverage.mjs`; `--history` |
| The transport in a first-order receipt (`usability/browser.json`) | The release's manifest. Where it lists a loader in place of `Fleet-Orders.html`, the receipt records that loader, and it records a start script exactly when the manifest lists `open-fleet.js`. | `check_pallet_quick.mjs` |
| The edition of a first-visit receipt | The release's manifest. The receipt has the rules of the edition with the driving application, and of the one with the scenery bundle, exactly when the manifest lists them. The schema that the receipt names no longer decides this alone. | `check_first_visit.mjs` |

The November archive records no manifest digest, so the first row does not apply to it. Its registered
receipts are held byte for byte by the redaction record (below).

This was tested on December 8 with altered copies, each restored afterwards. The six alterations that the
review found accepted are rejected. Thirteen further alterations of the same kind were tried after that
fix, and two of them still passed: a first-visit receipt that named the earliest schema, and a release
without its manifest digest and verification. Both are rejected now. The 27 altered copies of December 7
are still rejected, and the five rewrites without a change still pass. A coverage visit recorded again
under the stricter rules gave a receipt equal to the registered one on the site, and from the checkout one
that differs only in the browser's version.

One value is not measured by the visit that records it. A coverage receipt's `fleet_sha256` is the SHA-256
of `submission/Pallet-Fleet.html` in the checkout that recorded the receipt, which is the digest the
release registers for that page. The coverage visit starts on the fleet page that the site serves, but it
does not hash that page. The site serves the page in its published form (`5f81b635…` in the Pages
release). The first-order receipt of the same release measured that form (`served.baseline`), and the Pages
verification compared the served file with the manifest.

## Files of this checkout that the registered receipts depend on

No check contacts the site, so each check rebuilds what a release served from files of this checkout, or
compares a recorded digest with them. A changed page of a release only gives a `NOTE` (above). A change to one
of the files below makes the check fail for the release named:

| Check | File | Release whose receipt then fails |
| --- | --- | --- |
| `check_pallet_quick.mjs` | `operator_ui/static/fleet_orders_online.html`, the loader template | `pages-2026-12-07` |
| `check_pallet_quick.mjs` | `operator_ui/static/fleet_orders_online-20261127.html`, the earlier loader template | `archive-20261127` |
| `check_pallet_quick.mjs` | `submission/Pallet-Fleet.html` and the driver sources `square_pilot.js`, `square_drive_follow.js` and `square_onboard_optics.js` in `operator_ui/static/` | both |
| `check_rack_slot_desk.mjs` | `sim/shipping_f_cartons.json` | both |
| `check_qnx_coverage.mjs` | `submission/Pallet-Rack.html`, `submission/Shipping-Pick.html`, `submission/Shipping-Forklift.html` | both |
| `check_qnx_coverage.mjs` | `submission/West-Transfer.html`, `submission/Roller-Commands.html` | `pages-2026-12-07` |

This was tested on December 7. One file at a time got a comment or a blank line appended, and the check ran
against each release's receipt alone (`--check-public <receipt folder>`). The same test changed
`operator_ui/static/factory_entry.html`, `submission/Fleet-Orders.html`, `submission/Twin-Mobile-Pick.html`,
`submission/QNX-Coverage.html` and, for the coverage check, `submission/Pallet-Fleet.html`: every check still
passed, with a `NOTE`. The eight files in the rows marked "both" have not changed since the November archive's
revision. The recorded results under `results/` that the checks also read were not part of the test, and
neither were the offline receipts, which bind the current pages on purpose. The test was repeated on
December 8 with the stricter checks of the section above, with the same outcome for every file.

Before changing one of these files, keep the earlier release verifiable. Store the earlier bytes under a dated
name and let the check choose them by release, as `fleet_orders_online-20261127.html` does for the November
archive. The coverage check has no such choice for the pages it links yet.

## Reading the November archive

`archive-20261127` identifies the earlier deployment. Its browser records use
`https://archive-20261127.invalid` as a non-resolving alias. The original browser visited the
host preserved in Git history. Only the origin string was substituted in the 25 JSON copies listed
in [the redaction record](origin-redaction-20261127.json). Paths, fragments, measurements and
application digests retain their recorded values.

`python -m scripts.check_public_release` checks each copy's SHA-256. Add `--history` in a full
clone to restore the original origin from commit `771cd639ad1892e14f8543e05796bdc65160f06c`,
verify every archived original's SHA-256, apply the substitution, and compare the result byte for byte.
To read an original directly, run `git show 771cd639:<repository-relative path>`.

These November observations bind Fleet-Orders.html `a5a9f346…` at revision `9211cd06cae1`.
The current public location is [GitHub Pages](https://jeerun.github.io/loadwise-rover/).
The registry can verify the current Pages release once its own online recordings have been added.
*Since December 7:* they have been added, as release `pages-2026-12-07` (above).
