# Online receipts: what the hosted judge site served

The [saved shift release](releases/pages-2026-12-15-shift-motion/pages-verification.json) served the 410 entries of _c25aa66d1dd7_ from _28b8709137c4_. The only changed payload was `submission/Shift-Review.html`. Chrome repeated the [first visit](releases/pages-2026-12-15-shift-motion/first-visit/browser.json), [delivery and tour](releases/pages-2026-12-15-shift-motion/usability/browser.json), [rack exchange](releases/pages-2026-12-15-shift-motion/rack-slot-orders/browser.json), [practice drive](releases/pages-2026-12-15-shift-motion/practice-visibility/check.json) and [QNX index](releases/pages-2026-12-15-shift-motion/qnx-coverage/browser.json). On [loadwiserover.com](../../../web-sweep/shift-motion/), Chrome and WebKit reopened both operator stops and the other forklift's traffic yield.

The [route preview release](releases/pages-2026-12-15-route-focus/pages-verification.json) served all 410 entries of manifest _1d63946e6ab3_ from commit _09f637215b41_. The [first visit](releases/pages-2026-12-15-route-focus/first-visit/browser.json), [two deliveries](releases/pages-2026-12-15-route-focus/usability/browser.json), [rack positions](releases/pages-2026-12-15-route-focus/rack-slot-orders/browser.json), [driver visibility](releases/pages-2026-12-15-route-focus/practice-visibility/check.json) and [QNX evidence](releases/pages-2026-12-15-route-focus/qnx-coverage/browser.json) were checked on Pages. [Custom domain checks](../../../web-sweep/route-focus/#public-checks) covered both the five route previews and the stop comparison.

The [Packing D comparison](releases/pages-2026-12-15-stop-comparison/pages-verification.json) at `cb8e564bc665` served all 410 entries in manifest `7d8234d28d53`. We checked [the first visit](releases/pages-2026-12-15-stop-comparison/first-visit/browser.json), [two deliveries](releases/pages-2026-12-15-stop-comparison/usability/browser.json), [a rack exchange](releases/pages-2026-12-15-stop-comparison/rack-slot-orders/browser.json), [practice driving](releases/pages-2026-12-15-stop-comparison/practice-visibility/check.json) and [the QNX index](releases/pages-2026-12-15-stop-comparison/qnx-coverage/browser.json) on Pages. [Separate visits to loadwiserover.com](../../../web-sweep/stop-comparison/#public-checks) verified the same manifest and exercised the two stop times.

The [operator floor](releases/pages-2026-12-15-operator-floor/pages-verification.json) at `c4fdc33b5180` served the 407 assets in manifest `eb1916617e25`. The [first visit](releases/pages-2026-12-15-operator-floor/first-visit/browser.json), [two deliveries](releases/pages-2026-12-15-operator-floor/usability/browser.json), [rack swap](releases/pages-2026-12-15-operator-floor/rack-slot-orders/browser.json), [driving practice](releases/pages-2026-12-15-operator-floor/practice-visibility/check.json) and [QNX index](releases/pages-2026-12-15-operator-floor/qnx-coverage/browser.json) exercised the deployed site. [Camera and shift checks](../../../../docs/STATUS.md) used a local stage of that build.

The [shift review release](releases/pages-2026-12-14-shift-review/pages-verification.json) at `e547659aaab0` served all 405 assets from manifest `e7b8fcaac3ef`. The [first visit](releases/pages-2026-12-14-shift-review/first-visit/browser.json), [two deliveries](releases/pages-2026-12-14-shift-review/usability/browser.json), [rack swap](releases/pages-2026-12-14-shift-review/rack-slot-orders/browser.json), [driving practice](releases/pages-2026-12-14-shift-review/practice-visibility/check.json) and [control index](releases/pages-2026-12-14-shift-review/qnx-coverage/browser.json) were recorded on that deployment. The [shift log exercise](../aisle-capacity/shift-review/) uses synthetic data in desktop browsers.

The [aisle planner release](releases/pages-2026-12-14-aisle-planning/pages-verification.json) at `f8ecabe7c4cd` matched all 405 files in manifest `50455d939987`. The [first visit](releases/pages-2026-12-14-aisle-planning/first-visit/browser.json), [two orders](releases/pages-2026-12-14-aisle-planning/usability/browser.json), [rack swap](releases/pages-2026-12-14-aisle-planning/rack-slot-orders/browser.json), [driving](releases/pages-2026-12-14-aisle-planning/practice-visibility/check.json) and [control index](releases/pages-2026-12-14-aisle-planning/qnx-coverage/browser.json) used this deployment. The [larger shift check](../aisle-capacity/audit.json) separately exercises the local planner and its CSV exports using synthetic inputs.

The [relay release](releases/pages-2026-12-14-relay-studio/pages-verification.json) at `314e3cc23106` includes the new close-up camera and front lens. The [first visit](releases/pages-2026-12-14-relay-studio/first-visit/browser.json), [two-pallet dispatch](releases/pages-2026-12-14-relay-studio/usability/browser.json), [rack exchange](releases/pages-2026-12-14-relay-studio/rack-slot-orders/browser.json), [driving practice](releases/pages-2026-12-14-relay-studio/practice-visibility/check.json) and [control index](releases/pages-2026-12-14-relay-studio/qnx-coverage/browser.json) all used the same Pages build. The rack visit checks slot identity through the exchange. See the separate local camera checks in [engineering status](../../../../docs/STATUS.md) for motion and lighting tests.

The [phone map visit](releases/pages-2026-12-14-phone-map/first-visit/browser.json) is the first version 9 receipt. It checks a cold start on Pages and includes screenshots of the single-order form on both small screens. A second trusted tap sends the order. The keyboard path still goes straight to the desktop form. The other four visits cover delivery, rack exchange, practice and the control index. The [site check](releases/pages-2026-12-14-phone-map/pages-verification.json) compares every deployed file to the staged bytes. Revision `f62b31c8316d` keeps the gallery manifests for the same site deployed from `c47c80ff1d8f`.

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
receipt; the recorders refuse and ask for the release's own folder. Since December 8 every release
registers one receipt for each of the five checks below, and no other ("Leaving a part out"). Since the
second review of that day ("Removed together with what held it") the record lists exactly the releases
that `RECORDED` in `scripts/check_public_release.py` names, each receipt records exactly the address that
its check opens, and every release after the November archive keeps its Pages verification and its five
receipts in `releases/<id>/`.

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
kit. The final entry in `release.json` identifies the deployment these two checks expect.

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
   every receipt found in `$R`. Since December 8 it needs all five receipts of step 2 and records nothing
   while one is missing. Until the release is appended, `python -m scripts.check_public_release` fails and
   names the folder, because a folder under `releases/` must have its release in the record. A gallery
   receipt of that commit must keep the deployed manifest beside it
   (`gallery/browser/manifest.json` or `driver-gallery/workstation/manifest.json`, as the gallery recorder
   saves it), because `--history` compares the release's entries with that copy. The earlier releases and
   their receipts stay as they are. Then name the new release in `RECORDED` in
   `scripts/check_public_release.py`, after the others; the command prints this reminder. The record cannot
   state that it is complete, so `python -m scripts.check_public_release` fails until the checker names the
   release too;
4. verify: the five checks above (each now also verifies the new receipts), then
   `python -m scripts.check_public_release --require-current`, which passes once the newest release serves
   this checkout.

## Where the weight sits

[Pages](https://github.com/jeerun/loadwise-rover/actions/runs/49213418080) published the truck profile and wheel displays from
[`b0e79acb1d26`](https://github.com/jeerun/loadwise-rover/commit/b0e79acb1d260db6cc90ccab4e8f700da4d40227).
The [Pages download](releases/pages-2026-12-14-wheel-reactions/pages-verification.json)
and [custom domain](../../../web-sweep/reach-balance/published/domain.json) both matched all 403 staged
assets. The files and manifest (`b86c7a3a0f93`) total 299,285,898 bytes.
[Five operator visits](releases/pages-2026-12-14-wheel-reactions/) cover first dispatch,
two orders, practice visibility, QNX coverage and rack selection.

[Inspect the loaded truck](https://loadwiserover.com/?relay=F-N2-L3-B5&view=qnx) and choose **Side view**
or **First grant**. [Both public hosts](../../../web-sweep/reach-balance/published/) displayed the
registered QNX replies, wheel loads and axle distances. The [paired tire view](https://loadwiserover.com/?relay=F-N2-L3-B5&view=compare&detail=tires)
uses two independent host stops. Recheck these visits with `python -m unittest scripts.test_reach_hosted`.

## Follow the pallet during the stop

[Pages](https://github.com/jeerun/loadwise-rover/actions/runs/49179177190) deployed
`329b9bd8a3c6`. [Host verification](https://github.com/jeerun/loadwise-rover/actions/runs/49179177019)
passed on that merge. The [download](releases/pages-2026-12-13-load-shift/pages-verification.json)
matched all 401 assets. With the manifest (`c7e8230828ba`) the site is 299,179,769 bytes.
The [five visits](releases/pages-2026-12-13-load-shift/) use the project path on Pages.

The [comparison](https://loadwiserover.com/?relay=F-N2-L3-B5&view=compare&metric=pallet)
shares a cursor across two independent host tests. It adds pallet shift relative to the forks,
carton shift relative to the pallet and body roll. Each plot uses 276 samples per run.
The native hold and grant still belong to the separate QNX recording.

## Paired brake inspection

[Pages deployed the paired view](https://github.com/jeerun/loadwise-rover/actions/runs/49164588498) from
`6e1e291cf6a4`. The [full check](https://github.com/jeerun/loadwise-rover/actions/runs/49164588472)
found that the saved gallery still described its predecessor. We repeated both gallery captures and the
loopback first visit at that revision. The release record names `691343dd3c10`, the commit that
stores those captures. The application files and staging inputs are identical to the deployed revision.

[All five visits](releases/pages-2026-12-13-map-brake-pair/) use the public Pages origin.
The [independent download](releases/pages-2026-12-13-map-brake-pair/pages-verification.json)
matched all 401 listed files and manifest `6357b28601de`. With the manifest the stage is 299,178,472 bytes.
The [browser comparison](../../../web-sweep/reach-balance/paired/) reads two level-pad recordings at
the same elapsed time. The separate QNX command track retains its own clock.

## Reach truck balance

[Pages deployed `895a71cf04a7`](https://github.com/jeerun/loadwise-rover/actions/runs/49141757054).
[All five Pages recorders](releases/pages-2026-12-13-reach-balance/) observed this revision.
[Pages](releases/pages-2026-12-13-reach-balance/pages-verification.json) and the
[judge domain](../../../web-sweep/reach-balance/production.json) each served all 401 listed files
and manifest `ed1ac93e71d5` unchanged. The staged directory is 299,178,151 bytes including the manifest.
Only the relay inspection needs the recorded wheel poses.

The [desktop](../../../web-sweep/reach-balance/desktop/), [phone-width WebKit](../../../web-sweep/reach-balance/phone/)
and [Pages](../../../web-sweep/reach-balance/pages/) visits follow the same carton.
In the [unaccelerated browser visit](../../../web-sweep/reach-balance/running.json), PT1 waited for
operator release. The [offline verification](../../../../docs/TEAM_ONBOARDING.md#verify-the-published-balance-views)
checks which truck owns the carton and matches the selected recorded test, instant and command.
The moving handoff is a browser scenario. The earlier open-pad recordings are separate experiments.

## Rack to carrier

[Pages deployed `08959294835c`](https://github.com/jeerun/loadwise-rover/actions/runs/49109494476).
[Pages](releases/pages-2026-12-13-rack-carrier/pages-verification.json) and the
[judge domain](../../../web-sweep/rack-carrier/production.json) each served the 400 files listed in
manifest `299f306c520d`, plus the manifest itself and the correct landing page.
The full stage is 299,113,012 bytes. [All five online visits](releases/pages-2026-12-13-rack-carrier/)
are separate from the [walkthrough](../../../web-sweep/rack-carrier/walkthrough/browser-frames.json).

[Start the relay](https://loadwiserover.com/?relay=F-N2-L3-B5) or inspect the
[Chrome handoff](../../../web-sweep/rack-carrier/desktop/handoff.jpg),
[WebKit release control](../../../web-sweep/rack-carrier/phone/release.jpg) and
[route across the map](../../../web-sweep/rack-carrier/desktop/route.jpg).
The two [desktop](../../../web-sweep/rack-carrier/desktop/check.json) and
[touch](../../../web-sweep/rack-carrier/phone/check.json) visits recorded the same seven samples and
the same delivery events. Their final wheel angles differ by about 7 × 10⁻¹⁵ rad. All phone sizes
were desktop browser viewports.

In [Chrome on the normal animation clock](../../../web-sweep/rack-carrier/running.json) we selected
1× after launch. PT1 made no progress along the route before operator release. The load and
both vehicles stayed still during a separate pause at 10.196 m. The
[downloaded receipt](../../../web-sweep/rack-carrier/desktop/receipt.json) is byte-identical to
Chrome's scripted delivery. Another [two orders](../../../web-sweep/rack-carrier/reorders/result.json)
delivered 8.1 and 3.9 kg of stock. The second included 92.658 s for PT1 to return empty.
[Reproduce the checks](../../../../docs/TEAM_ONBOARDING.md#verify-the-published-handoff).

These are interactive browser results. The linked QNX turn study and the Isaac render have their own scopes.

## Five-robot shift results

[Pages deployed `9db0d2b60adc`](https://github.com/jeerun/loadwise-rover/actions/runs/49086316738) on December 13.
The first [Pages check](../../../web-sweep/shift-results/pages-initial.json) received HTTP 503 on one rack replay.
The [full retry](releases/pages-2026-12-13-shift-results/pages-verification.json) at 08:25 UTC and
[loadwiserover.com](../../../web-sweep/shift-results/production.json) at 08:26 UTC both matched 396 files
and manifest `2a19527338fa`. The stage totals 299,506,714 bytes including the manifest.
All five hosted recorders visited this release, including [the first visit](releases/pages-2026-12-13-shift-results/first-visit/browser.json).

The [desktop report](../../../web-sweep/shift-results/desktop-results.jpg) and
[phone layout](../../../web-sweep/shift-results/phone-results.jpg) separate four placements from the empty Scout visit.
[Chromium](../../../web-sweep/shift-results/chromium.json), [WebKit](../../../web-sweep/shift-results/webkit.json)
and [Firefox](../../../web-sweep/shift-results/firefox.json) saved identical [order logs](../../../web-sweep/shift-results/shift.json)
under the same scripted inputs. The [running browser](../../../web-sweep/shift-results/running.json) used a separate
clock and handoff times. [Repeat the checks](../../../../docs/TEAM_ONBOARDING.md#review-the-five-orders).

## Mobile camera release

[Pages deployed `8a45a5167543`](https://github.com/jeerun/loadwise-rover/actions/runs/49066667180).
On December 12 in Vancouver (December 13 UTC), [Pages](releases/pages-2026-12-12-mobile-shift/pages-verification.json)
and [loadwiserover.com](../../../web-sweep/one-map/mobile/production.json) matched 394 files and
manifest `0b414c6243c7`. The full stage was 299,485,335 bytes including the manifest.
[Chrome first visits](releases/pages-2026-12-12-mobile-shift/first-visit/browser.json) and the four other hosted
checks reference this release.

The [closing QR](../../../web-sweep/one-map/mobile/scan-through.json) opens the same map. A [five-robot rehearsal](../../../web-sweep/one-map/mobile/domain-session.json)
checked the 588 times sampled during filming and the four unloads. Test the [small-screen controls](../../../../docs/TEAM_ONBOARDING.md#check-the-five-front-cameras)
and [verify the upload](../../../../docs/TEAM_ONBOARDING.md#verify-the-one-map-film) separately.

## One Map release

[Pages deployed `7de55baca2ea`](https://github.com/jeerun/loadwise-rover/actions/runs/49059048165).
On December 12 in Vancouver (December 13 UTC), [Pages](releases/pages-2026-12-12-one-map/pages-verification.json)
and [the film destination](../../../web-sweep/one-map/production.json) matched all 394 published assets and
manifest `ae39767ed0ae`. [The Chrome visit](releases/pages-2026-12-12-one-map/first-visit/browser.json)
and the four other hosted checks reference this release. The production [dispatch check](../../../web-sweep/one-map/domain-dispatch-check.json)
compares the five numbered routes before and after confirmation. The [film handoff](../../../../docs/TEAM_ONBOARDING.md#verify-the-one-map-film)
ties the browser orders to their recorded QNX decisions.

## December 12 touch map release

[Pages deployed `7d797db534ea`](https://github.com/jeerun/loadwise-rover/actions/runs/49021792203).
At 20:27 UTC the [anonymous check](releases/pages-2026-12-12-touch-map/pages-verification.json)
matched all 394 files, the landing page and manifest `21c77320bc25`. The stage totals
299,480,945 bytes including the manifest. Five map files changed after the Shift F release.

Chrome 158 repeated the [first visits](releases/pages-2026-12-12-touch-map/first-visit/browser.json),
[deliveries](releases/pages-2026-12-12-touch-map/usability/browser.json),
[rack exchange](releases/pages-2026-12-12-touch-map/rack-slot-orders/browser.json),
[practice drives](releases/pages-2026-12-12-touch-map/practice-visibility/check.json)
and [QNX index visit](releases/pages-2026-12-12-touch-map/qnx-coverage/browser.json).

The [touch recording](../corner-front-cameras/touch-map/receipt.json) checks all five camera
views and 18 map controls with two active orders in [small portrait](../corner-front-cameras/touch-map/two-trucks-320.jpg),
[portrait](../corner-front-cameras/touch-map/two-trucks-390.jpg) and
[landscape](../corner-front-cameras/touch-map/two-trucks-844.jpg).
Stopping Forklift 02 left 01 moving and both order IDs intact. Chrome emulated touch on a desktop.
The [repeat visit to Shift F](../../../web-sweep/traffic-stop/touch-map.json) also returned to the
same order after all 21 recorded timestamps. These two additional checks use this release's
manifest even after a future deployment.

```text
node operator_ui/check_touch_lenses.mjs --check
python -m unittest operator_ui.test_traffic_stop.ShiftFDeployment
```

## December 12 Shift F release

[Pages deployed `990142e1206c`](https://github.com/jeerun/loadwise-rover/actions/runs/49011524247).
At 18:47 UTC the [anonymous check](releases/pages-2026-12-12-shift-f/pages-verification.json)
matched all 394 files, the landing page and manifest `8bc91053f215`. The complete stage is
299,480,527 bytes. The map opens the 1,889,140-byte Shift F page on demand.

Chrome 158 started from [three clean visits](releases/pages-2026-12-12-shift-f/first-visit/browser.json),
exercised [delivery and handoff](releases/pages-2026-12-12-shift-f/usability/browser.json),
exchanged [two cartons on different tiers](releases/pages-2026-12-12-shift-f/rack-slot-orders/browser.json),
checked [both driving routes](releases/pages-2026-12-12-shift-f/practice-visibility/check.json)
and visited the [QNX control index](releases/pages-2026-12-12-shift-f/qnx-coverage/browser.json).
Phone widths used desktop touch emulation.

A separate [Shift F check](../../../web-sweep/traffic-stop/public.json) followed the map into
the recorded stop and back to the same order at 1440 and 390 pixels. It compared the camera,
speed and received command at 21 timestamps. Three samples share a stationary pose, so there are
19 distinct pictures. The release records the served digest for `submission/Traffic-Stop.html`.
[Reproduce the visit](../../../../docs/TEAM_ONBOARDING.md#reproduce-the-shift-f-stop)

## December 12 Pages release

[Pages deployed `da84c1bb548a`](https://github.com/jeerun/loadwise-rover/actions/runs/48973423122).
At 12:42 UTC, [anonymous verification](releases/pages-2026-12-12/pages-verification.json) matched the
manifest and all 392 files. Revision `e7066b385467` adds gallery and entrance receipts for that same
stage. It is the comparison revision in `pages-2026-12-12`. Its manifest starts with `ce1f05452901`.
This release includes the individual hashes of the two compressed order attachments. The delivery
check rebuilds the public loader with those hashes and verifies the application it opened.

Chrome 158 opened the [map and pickup comparison](releases/pages-2026-12-12/first-visit/browser.json),
ran the [order walkthrough](releases/pages-2026-12-12/usability/browser.json), exchanged
[two rack locations](releases/pages-2026-12-12/rack-slot-orders/browser.json), checked
[vehicle visibility](releases/pages-2026-12-12/practice-visibility/check.json) and followed
[QNX source links](releases/pages-2026-12-12/qnx-coverage/browser.json). Phone widths used desktop touch emulation.

## December 11 Pages release

The public site served revision `1b42e83bf88f` during the five Chrome 158 visits registered as
`pages-2026-12-11`. At 10:41 UTC the file check matched all 384 files plus the manifest and landing
page against stage `559249e27ec1`. [Deployment verification](releases/pages-2026-12-11/pages-verification.json)

The [first visit](releases/pages-2026-12-11/first-visit/browser.json) enters the driving edition from the site root.
The [delivery visit](releases/pages-2026-12-11/usability/browser.json) opens the six-step walkthrough from that
entrance and checks its stylesheet identity. It also exercises the base map's three-step delivery walkthrough
and places two forklifts' loads. The [rack exchange](releases/pages-2026-12-11/rack-slot-orders/browser.json)
retains the selected shelf addresses. The [practice drive](releases/pages-2026-12-11/practice-visibility/check.json)
checks the carrier on both routes. The [QNX index](releases/pages-2026-12-11/qnx-coverage/browser.json) covers
35 entries and 75 distinct source paths. The phone visits use Chrome touch emulation.

## December 7 Pages release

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
| The sources that each entry of a coverage receipt cites, and the digest recorded for each source | The citations in the markup of the release's `submission/QNX-Coverage.html`, entry by entry, each with the digest the page gives. `--history` compares every recorded source with the release's revision, so a receipt held to the page's citations cannot leave a source out of that comparison. | `check_qnx_coverage.mjs` while the checkout holds the release's page; `--history` at the release's revision |
| The transport in a first-order receipt (`usability/browser.json`) | The release's manifest. Where it lists a loader in place of `Fleet-Orders.html`, the receipt records that loader, and it records a start script exactly when the manifest lists `open-fleet.js`. | `check_pallet_quick.mjs` |
| The edition of a first-visit receipt | The release's manifest. The receipt has the rules of the edition with the driving application, and of the one with the scenery bundle, exactly when the manifest lists them. The schema that the receipt names no longer decides this alone. | `check_first_visit.mjs` |
| The receipts that a release registers | The five online checks: one receipt for each, and no other. A receipt that the release's folder keeps for one of the checks is the one registered for it. | `python -m scripts.check_public_release`; each of the five checks requires its own receipt of every release (`published_release.mjs`) |
| The releases that the record lists | What a release keeps on disk. Every folder under `releases/` has its release in the record, and so has the redaction record of the November archive. | `python -m scripts.check_public_release` |
| The copies that the redaction record of the November archive lists | Every JSON file under `results/endurance-review/` that names the archive's alias. Besides the copies, only `release.json` and the redaction record name it. | `python -m scripts.check_public_release` |
| The number of files that a release's Pages verification compared | The number of files in the manifest that the release served. The verification also lists its mismatches, and the list is empty. | `python -m scripts.check_public_release` while the checkout keeps the copy with that digest; `--history` at the release's revision |
| The releases of the record (second review, below) | The releases that `RECORDED` in `scripts/check_public_release.py` names, oldest first: none left out, and none added without being named there. | `python -m scripts.check_public_release` |
| What a release after the November archive names | `releases/<id>/pages-verification.json` as its verification, and the five receipts of that folder, whether or not the folder still keeps them. The archive release is known by its id and names the redaction record. | `python -m scripts.check_public_release` |
| The redaction record of the November archive | Its SHA-256, which `scripts/check_public_release.py` names. The archive does not change, so an entry cannot leave the record, and each entry holds its copy byte for byte. | `python -m scripts.check_public_release` |
| The address that a receipt records | Exactly the address that its check opens on the release's site: the entrance (first visit), `submission/Fleet-Orders.html` (first order, rack slots, practice visibility) or `submission/QNX-Coverage.html` (coverage). | `python -m scripts.check_public_release`; each of the five checks |
| The route evidence, itineraries, map locator and named pins of a first-order receipt, and the cargo finder of a rack-slot receipt | Required of every release except the November archive, whose map predates them (`release.archive` in `published_release.mjs`). Whether the checkout still holds the release's page no longer decides this. | `check_pallet_quick.mjs`, `check_rack_slot_desk.mjs` |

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

### Leaving a part out

The altered copies above were chosen by a reader. A second test on December 8 was mechanical. It took the
eleven receipts that these five checks read outside the November archive: the five of the Pages release,
the five offline ones, and the practice-visibility receipt that reproduces the earlier defect. In each
receipt every key was removed in turn, at every depth, and the receipt's check ran on the result. Of a
list, only the last element was removed; the other elements of a list were not removed one at a time, so
"every part" below means these keys and last elements. *Earlier text of the last two sentences:* "In each
receipt every part was removed in turn, at every depth, and the receipt's check ran on the result. Of a
list, the last element was removed." Where a check accepted the removal of a single value, the value was
also replaced by another of its kind. A check that rejects the other value reads the part, so the removal
had skipped a rule.

| Receipt | Parts removed | Accepted | Had skipped a rule | Accepted now |
| --- | --- | --- | --- | --- |
| First visit, Pages release | 1,021 | 231 | 24 | 209 |
| First visit, offline | 1,021 | 223 | 22 | 203 |
| First order, Pages release | 1,150 | 381 | 0 | 381 (this check gained no rule) |
| First order, offline | 1,114 | 377 | 0 | 377 (this check gained no rule) |
| Rack slots, Pages release | 610 | 11 | 2 | 9 |
| Rack slots, offline | 602 | 10 | 2 | 8 |
| Practice visibility, Pages release | 2,359 | 1,514 | 28 | 1,486 |
| Practice visibility, offline | 2,340 | 1,509 | 28 | 1,481 |
| Practice visibility, the reproduction of the defect (`before/`) | 551 | 387 | 0 | 387 |
| Coverage, Pages release | 328 | 6 | 1 | 5 |
| Coverage, offline | 316 | 5 | 1 | 4 |
| All eleven | 11,412 | 4,654 | 108 | 4,550 |

The 108 removals that skipped a rule are of seven kinds. Six are rejected now:

- **The motion record of one view of a first visit.** Its rules ran for each view that the record held.
  The record must hold the desktop and the phone view.
- **`overflow` of a shutter in that motion record** (18 values in a receipt). The rule passed unless the
  value was true. Every shutter must record `false`.
- **The frame that the time slider selected**, in the first-visit receipt of the Pages release. For a
  published receipt the frame shown after the seek stood in for a missing one, as a receipt of the edition
  before the frame was recorded needs. The release's manifest fixes the edition, and from the driving
  edition on the frame is required.
- **A location record of a rack-slot receipt.** The loads were checked for each location that the receipt
  listed. There must be one location record for every slot and both stations.
- **A coordinate of an image point in a practice-visibility receipt** (28 points in a receipt). The rule
  held for every coordinate present. A point must have both.
- **A source that a coverage entry cites.** The sources of an entry must be those that the page cites for
  it (the table above).

One kind is left as it is: a sample of continuous playback in the motion record. Every sample present is
compared with the camera's frame table, the samples must advance, and together they must cover braking,
standstill and restart. Their number depends on the browser's timing and no rule fixes it, so the last
sample of a view can still be removed. These are the 4 removals that still skip a rule.

The other accepted removals are values that no rule reads: the check accepts another value in their place
as well. Every receipt has one, the browser's version. The rest is descriptive detail around the measured
values: the fields of a displayed order that no rule names, the position and text of buttons, the video
state of a shutter, a served page's own digest where the application's digest is the one compared, and in
the practice-visibility receipts the camera, pose and renderer readings of each sampled frame, which are
most of those receipts. A reader can use these values as context. No check relies on them, and a receipt
that states one of them wrongly still passes.

**The record itself.** The same test then ran on `release.json` and the three records beside it: the Pages
verification of `pages-2026-12-07`, the redaction record of the November archive, and `publication.json`.
Every key and every list element was removed in turn, 183 removals. After each one the five online
checks ran, and then `python -m scripts.check_public_release --history`. 40 removals were accepted.
32 of them are rejected now (the table above lists the rules):

- **A receipt that a release registers** (9 of the 10; the tenth is the coverage receipt that the
  publication record cites). Which receipts belong to a release is stated by the record alone, and each
  check verified the receipts it found registered. A record that left one out, or named another check for
  it, left that receipt unread. Every release must register one receipt for each of the five online
  checks and no other, and each check requires its own receipt of every release.
- **A whole release** (2). Its receipts went unread with it. A folder under `releases/` must have its
  release in the record, and so must the redaction record of the November archive.
- **A copy in the redaction record** (19 of the 25; the other six are the publication record and the five
  registered receipts). The copies that the record listed were compared, and nothing said that the list
  was complete. It must list every JSON file under `results/endurance-review/` that names the archive's
  alias.
- **Two values of the Pages verification.** A verification without its list of mismatches passed, and no
  rule read the number of files it had compared. The list must be present and empty, and the number must
  be that of the manifest which the release served (382).

The 8 removals that are still accepted change nothing that a rule reads. Six are text: the record's
description, the status and the revision basis of each release, and the publication note of the archive.
One is the time of the Pages verification. One is the `publication_record` of the Pages release, which is
`null`: a release without a publication record may leave the key out.

### Removed together with what held it

A second independent review on December 8 read the change above and tried what the mechanical test does
not try: two changes at once. Several of the new rules held a part by a file kept on disk, so a part
removed together with that file passed again. The review also found an error in the change itself. What
it showed, and what holds now (the table above lists the rules):

- **A release removed with its folder, and the archive release removed with its redaction record.** The
  rule asked for a release wherever a folder or the redaction record was kept. `RECORDED` in
  `scripts/check_public_release.py` names the releases of the record, oldest first, and the check fails for
  a record that lists others. A new release is named there after `--add-release`; the command says so.
- **A Pages verification removed with its name in the record.** The rule asked for the name while the file
  was kept. Every release after the November archive names `releases/<id>/pages-verification.json` and
  registers the five receipts of that folder. The archive release is known by its id, and it names the
  redaction record.
- **A copy left out of the redaction record, with the alias written with escaped slashes inside the copy.**
  The search for the alias reads bytes and did not find it. The November archive does not change, so the
  checker names the redaction record by its SHA-256. An entry cannot leave it.
- **A receipt re-pointed to another page of its release's site.** The rule asked for an address under the
  release's `url`. Each receipt records exactly the address that its check opens, and
  `python -m scripts.check_public_release` and the receipt's own check both compare it.
- **Parts of a first-order or rack-slot receipt, once the checkout no longer holds the release's page.**
  The route evidence, the itineraries, the map locator, the named pins and the cargo finder were required
  while the checkout held the page that the release served, because the receipts of the November archive
  predate them. After any later edit of `submission/Fleet-Orders.html` the Pages receipts could have left
  them out. They are required of every release except the archive. At the reviewed commit the checkout
  still held the page, so the mechanical test could not reach this.
- **A named record that is missing, and a receipt that is not JSON,** ended the release check with a Python
  traceback. It ends with a `FAIL` line, also in `--add-release`.
- **The unit test that came with the change** imported the kit packager, which the `core` job cannot load
  from its sparse checkout, so `core` failed on that commit (GitHub run 47988886522). The test is in
  `scripts/test_nested_source.py`, which the `evidence` job runs on the whole checkout.

Each of these was tried on December 8 on the registered files in place, and every file was restored: 39
alterations, 49 runs of the checks. The 37 alterations that must be rejected are rejected in each of their
45 runs. Two must pass and do: a folder named like a receipt, and the unaltered receipts of the Pages
release after an edit of `submission/Fleet-Orders.html` in the checkout. The altered copies of the earlier
rounds are still rejected (27, 6 and 13 copies, and the 15 runs on the citations of a coverage receipt),
and the five rewrites without a change still pass. The counts in the two tables of removals above are
those of the mechanical test; they were not taken again after these rules.

What this leaves open:

- The mechanical test removed keys and last elements. The review removed the other list elements of four
  receipts of the Pages release, 4,129 removals, all but the first-order receipt, and reported no further
  skipped rule. That pass is the review's own. It was not repeated here, and the other seven receipts did
  not have it.
- The rules of `scripts/check_public_release.py` have unit tests, which `core` runs. The rules of the five
  browser checks have none: CI runs those checks on the registered receipts, which must pass, and the
  altered copies were tried on the workstation only. A rule of a browser check that stopped rejecting
  would not fail CI.
- `RECORDED` and the SHA-256 of the redaction record are part of the checker. A change that removed a
  release together with its name there would pass, as any change to a rule would; it shows in the diff of
  the checker.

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
The final entry in [the release register](release.json) identifies the latest deployment observed by all five online recorders.
