# Online receipts: what the hosted judge site served

Each receipt in this folder (and the `online/` folders beside the offline receipts) records what a real
Chrome browser read from the hosted judge site at one moment. An online receipt therefore describes a
**published release**, not the pages in the current checkout.

## How the online receipts are checked

`release.json` is the record of the release that the online receipts observed:

- the site URL, which must match `publication.json`;
- the Git revision whose pages carry the same SHA-256 digests (`repository_revision`);
- the application digest of every page the receipts bind, and the served `/manifest.json` digests that
  the receipts read;
- the receipts that observed it (`observed_by`) and the check that verifies each one.

The online modes of the browser checks compare each stored receipt with this record:

| Receipt | Check |
| --- | --- |
| `twin-mobile-pick/first-visit/online/browser.json` | `node operator_ui/check_first_visit.mjs --check-public` |
| `factory-square/usability/online/browser.json` | `node operator_ui/check_pallet_quick.mjs --check-public` |
| `factory-square/rack-slot-orders/online/browser.json` | `node operator_ui/check_rack_slot_desk.mjs --check-public` |
| `factory-square/practice-visibility/online/check.json` | `node operator_ui/check_practice_visibility.mjs --check` (online edition) |
| `factory-square/online/qnx-coverage/pallet-rack/browser.json` | `node operator_ui/check_qnx_coverage.mjs --check-public` |

Each check prints a `NOTE` when the checkout no longer holds a published page's bytes. That is expected:
the current pages are covered by the offline and loopback-staged receipts (`--check`, `--check-offline`),
which bind the checkout's own page digests. No check contacts the site, and no online receipt was
regenerated without a browser visit to the site.

`python -m scripts.check_public_release` checks the record itself: its schema, its agreement with
`publication.json`, and that every registered receipt exists and came from the same site.
`python -m scripts.check_public_release --history` also rebuilds every application digest, and every
source that the published QNX-Coverage page cites, from the recorded revision. It needs a clone that
contains that revision; a shallow CI checkout does not.

## Current state (2026-11-28)

The hosted site is stale. The newest online receipts were recorded on 2026-11-27 and bind
Fleet-Orders.html `a5a9f346…`, revision `9211cd06cae1`. The checkout's Fleet-Orders.html is the factory
control room (`d07bbf6a…`), which no online receipt has observed.

The hosted site is to be replaced by the GitHub Pages build of main (`.github/workflows/pages.yml`), which
deploys the package staged by `python -m scripts.stage_judge_site`. After that deployment:

1. verify the deployed site against the staged manifest with
   `python -m scripts.verify_pages_site https://<owner>.github.io/loadwise-rover/`;
2. rerun the online browser recorders against the new site, which writes new online receipts;
3. replace `release.json` with a record of that release (its URL, revision and the digests those receipts
   read) and register the new receipts in `observed_by`.

Until then the receipts above stay as the record of the release they observed.
