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

Each check prints a `NOTE` when the checkout no longer holds a page of a release. That is expected for
earlier releases: the current pages are covered by the offline and loopback-staged receipts (`--check`,
`--check-offline`), which bind the checkout's own page digests. No check contacts the site, and no online
receipt was regenerated without a browser visit to the site.

`python -m scripts.check_public_release` checks the record itself: its schema, each release's publication
and Pages verification records, and that every registered receipt exists, is registered once and came from
its release's site. In GitHub Actions it raises a warning while the newest release is behind the checkout.
`python -m scripts.check_public_release --history` also rebuilds every application digest, and every source
that a published QNX-Coverage page cites, from each release's revision. It needs a clone that contains those
revisions; a shallow CI checkout does not.

## Before submission: fail while the site is stale

`python -m scripts.check_public_release --require-current` fails unless the newest release serves this
checkout: every registered page must carry the checkout's digest, and the release's served manifest must be
the stage that the gallery browser receipts observed (which `check_judge_gallery.mjs --stage` binds to this
checkout in CI). `python scripts/package_submission.py KIT.zip --require-current` applies the same rule to a
kit. Both fail today; see the current state below.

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
3. append the release: `python -m scripts.check_public_release --add-release <id> --url $SITE`. It takes
   the revision from HEAD, the page digests from the checkout (they must equal HEAD), the served manifest
   from the verification record (it must equal the stage and the gallery receipts' manifest), and registers
   every receipt found in `$R`. The earlier releases and their receipts stay as they are;
4. verify: the five checks above (each now also verifies the new receipts), then
   `python -m scripts.check_public_release --require-current`, which passes once the newest release serves
   this checkout.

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
