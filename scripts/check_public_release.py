"""Check the record of the releases that the hosted judge site has served.

The online browser receipts describe deployed releases, not the current checkout. Their checks
(node operator_ui/check_*.mjs --check-public) compare each receipt with the release that registers it in
results/endurance-review/factory-square/online/release.json, which lists observed releases oldest first.
The newest entry describes the last recorded visit. This script checks that record itself:

  python -m scripts.check_public_release                    the releases, their publication and Pages
                                                            verification records, and their receipts
  python -m scripts.check_public_release --history          also rebuild every digest from each release's
                                                            Git revision, and compare the release's manifest
                                                            entries and its coverage receipt with that revision
  python -m scripts.check_public_release --require-current  also fail unless the newest release serves this
                                                            checkout's pages and staged manifest (run it
                                                            before submission)
  python -m scripts.check_public_release --add-release ID --url URL
      after a deployment, record it as a new release from the Pages verification and the five online
      receipts recorded into online/releases/ID/ (online/README.md lists the commands)

A release is never removed from the record. RECORDED below names every release, and the check fails for a record
that lists other releases: after --add-release, name the new release there.

--history needs a clone containing each source revision. The evidence job fetches those revisions explicitly.
Nothing here contacts the hosted site.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import posixpath
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
ONLINE = ROOT / "results/endurance-review/factory-square/online"
RECORD = ONLINE / "release.json"
SCHEMA = "loadwise-public-release/2"
HEX = re.compile(r"[0-9a-f]{64}")
SITE = re.compile(r"https://[^/?#\s]+(?:/[^?#\s]*)?")
RELEASE_ID = re.compile(r"[a-z0-9][a-z0-9.-]*")
# The pages whose application digests the online checks read, and the manifest entries they compare.
PAGES = ("index.html", "submission/Fleet-Orders.html", "submission/Paired-Pickup.mp4", "submission/Pallet-Fleet.html",
         "submission/QNX-Coverage.html", "submission/Twin-Mobile-Pick.html")
APPLICATION_SOURCES = {"index.html": "operator_ui/static/factory_entry.html"}
MANIFEST_FILES = ("index.html", "submission/Factory-Square.html", "submission/Fleet-Orders.html")
# Entries that later editions of the site added and the online checks of such an edition read. A release records
# each one that its manifest lists: the driving and scenery bundles and the driving application
# (check_first_visit.mjs), the loader's start script and its two external order members (check_pallet_quick.mjs),
# and two pages that the site serves
# in another form than the checkout's file (check_qnx_coverage.mjs): the public reading copy of the factory-control
# replay, and the forklift page as a transport, with the page that this transport writes.
# The Shift F browser check reads the standalone replay directly from its public URL.
LATER_MANIFEST_FILES = ("submission/forklift-drive.min.js", "submission/factory-environment.min.js",
                        "submission/open-fleet.js", "submission/Factory-Control.html", "submission/Shipping-Forklift.html",
                        "submission/fleet-tour.css", "submission/fleet-orders-extension.bin",
                        "submission/fleet-orders-edits.bin", "submission/Traffic-Stop.html")
LATER_MANIFEST_DIGESTS = ("forklift_driving_application_sha256",)
SHARED_PAGES = ("submission/Shipping-Forklift.html",)
# online/releases/<id>/<folder>/<receipt>, recorded with the command's recorder and checked by the command.
RECORDERS = {
    "first-visit": ("browser.json", "node operator_ui/check_first_visit.mjs --check-public"),
    "usability": ("browser.json", "node operator_ui/check_pallet_quick.mjs --check-public"),
    "rack-slot-orders": ("browser.json", "node operator_ui/check_rack_slot_desk.mjs --check-public"),
    "practice-visibility": ("check.json", "node operator_ui/check_practice_visibility.mjs --check"),
    "qnx-coverage": ("browser.json", "node operator_ui/check_qnx_coverage.mjs --check-public"),
}
# The page that each of these checks opens, below the site. Its receipt records that address.
OPENED = {"first-visit": "", "usability": "submission/Fleet-Orders.html", "rack-slot-orders": "submission/Fleet-Orders.html",
          "practice-visibility": "submission/Fleet-Orders.html", "qnx-coverage": "submission/QNX-Coverage.html"}
VERIFICATION = "pages-verification.json"
# The releases of the record, oldest first. A release left out of the record would take its receipts with it, and
# the record cannot state that it is complete. So the record lists exactly the releases named here: after
# --add-release, name the new one.
RECORDED = ("archive-20261127", "pages-2026-12-07", "pages-2026-12-11", "pages-2026-12-12",
            "pages-2026-12-12-shift-f", "pages-2026-12-12-touch-map", "pages-2026-12-12-one-map",
            "pages-2026-12-12-mobile-shift", "pages-2026-12-13-shift-results",
            "pages-2026-12-13-rack-carrier", "pages-2026-12-13-reach-balance",
            "pages-2026-12-13-map-brake-pair", "pages-2026-12-13-load-shift",
            "pages-2026-12-14-wheel-reactions",
            "pages-2026-12-14-phone-map", "pages-2026-12-14-relay-studio",
            "pages-2026-12-14-aisle-planning", "pages-2026-12-14-shift-review",
            "pages-2026-12-15-operator-floor",
            "pages-2026-12-15-stop-comparison",
            "pages-2026-12-15-route-focus",
            "pages-2026-12-15-shift-motion")
# The first of them was published in November, before a release kept its Pages verification and its receipts in a
# folder of its own. It has a publication record instead, and an inventory of its archived copies: every copy with
# the digest of its original (check_redacted_origin). That archive does not change, so the inventory is named here
# by its SHA-256, and through it every archived copy.
ARCHIVE = "archive-20261127"
ARCHIVE_REDACTION = "origin-redaction-20261127.json"
ARCHIVE_REDACTION_SHA256 = "989d80f8adad412e75e09fc40a3d33d2b2edfd8b00134903cbeb80156a0c143f"
# Browser receipts of the loopback stage; check_judge_gallery.mjs --stage binds them to this checkout's stage.
GALLERY_RECEIPTS = ("results/endurance-review/factory-square/gallery/browser/browser.json",
                    "results/endurance-review/factory-square/driver-gallery/workstation/browser.json")
# The gallery recorder saves the stage manifest it observed beside its receipt (check_judge_gallery.mjs). A release
# that records the digest of the manifest it served is compared with the copy that has this digest.
MANIFEST_COPIES = tuple(posixpath.dirname(receipt) + "/manifest.json" for receipt in GALLERY_RECEIPTS)
# The index that check_qnx_coverage.mjs opens. Its markup lists every group and entry, its own count of them, and
# inside each entry the sources that the entry cites, each with its SHA-256.
COVERAGE_PAGE = "submission/QNX-Coverage.html"
COVERAGE_MARKUP = re.compile(rb'<section class="coverage-group" id="([^"]+)" data-group="([^"]+)"'
                             rb'|<article class="coverage-item" data-item="([^"]+)"'
                             rb'|<code data-source="([^"]+)" data-sha256="([0-9a-f]{64})">'
                             rb'|(</article>)')
COVERAGE_COUNT = re.compile(rb'id="coverage-count" data-items="(\d+)" data-groups="(\d+)"')
# The entries whose replay the coverage check opens, and the section of each view that records that replay.
COVERAGE_SECTIONS = {"shipping-pick": "shipping_pick", "shipping-forklift": "shipping_forklift",
                     "shipping-pallet-matrix": "pallet_rack", "rail-roller-zones": "roller_zones",
                     "west-freight-transfer": "west_transfer", "lwfc-shift": "factory_control"}
COVERAGE_VIEW = {"width", "height", "fits", "opened_groups", "evidence_open", "arrived_from_fleet", "replay_loaded"}


def need(ok, message):
    if not ok:
        raise SystemExit("FAIL " + message)


def load(path):
    return json.loads(Path(path).read_bytes())


def sha(data):
    return hashlib.sha256(data).hexdigest()


def site(url):
    return url if url.endswith("/") else url + "/"


def contains(release, url):
    base = site(release["url"])
    return isinstance(url, str) and (url in (base, base[:-1]) or url.startswith(base))


def visited(receipt):
    """Every URL that a receipt recorded as the page it opened."""
    urls = (receipt.get("source"), receipt.get("url"), (receipt.get("served") or {}).get("requested_url"))
    return [url for url in urls if isinstance(url, str) and url.startswith(("http://", "https://"))]


def online_path(name):
    return posixpath.normpath((ONLINE.relative_to(ROOT) / name).as_posix())


def application_bytes(page, raw):
    # The entrance is served with LF line endings; a Windows checkout may hold CRLF.
    return raw.replace(b"\r\n", b"\n") if page == "index.html" else raw


def checkout_file(path):
    file = ROOT / path
    return file.read_bytes() if file.is_file() else None


def observed_entries(manifest):
    """The entries of a served manifest that a release records: the ones the online checks read."""
    listed = MANIFEST_FILES + tuple(name for name in LATER_MANIFEST_FILES if name in manifest["files"])
    observed = {"fleet_orders_application_sha256": manifest["fleet_orders_application_sha256"],
                **{key: manifest[key] for key in LATER_MANIFEST_DIGESTS if key in manifest},
                "files": {name: manifest["files"][name]["sha256"] for name in listed}}
    shared = {page: digest for page, digest in manifest.get("shared_page_application_sha256", {}).items() if page in SHARED_PAGES}
    if shared:
        observed["shared_page_application_sha256"] = shared
    return observed


def served_manifest(release, read):
    """The manifest that the release served, from the copy a gallery receipt keeps; None without such a copy.

    read(path) returns the bytes of a repository path, or None where the path does not exist.
    """
    for path in MANIFEST_COPIES:
        raw = read(path)
        if raw is not None and sha(raw) == release.get("manifest_sha256"):
            return json.loads(raw)
    return None


def manifest_entries(release, manifest):
    """Fail unless the release records exactly the entries of this manifest that the online checks read."""
    recorded, served = release["manifest_observed"], observed_entries(manifest)
    differing = ({key for key in recorded.keys() | served.keys() if key != "files" and recorded.get(key) != served.get(key)}
                 | {name for name in recorded["files"].keys() | served["files"].keys()
                    if recorded["files"].get(name) != served["files"].get(name)})
    need(not differing, f"release {release['id']}: manifest_observed differs from the manifest "
                        f"{release['manifest_sha256'][:12]} that the release served: " + ", ".join(sorted(differing)))
    return sum(len(value) if isinstance(value, dict) else 1 for value in served.values())


def verified_files(release, manifest):
    """Fail unless the release's Pages verification, if it has one, counts the files that this manifest lists."""
    if release.get("verification"):
        need(load(ONLINE / release["verification"]).get("files") == len(manifest["files"]),
             f"release {release['id']}: its Pages verification counts another number of files than the "
             f"{len(manifest['files'])} that the manifest {release['manifest_sha256'][:12]} lists")


def coverage_index(page):
    """A coverage page's index as its markup lists it: the groups in order, the entries with their groups in order,
    the sources that each entry cites, and the digest that the page gives for each source."""
    groups, entries, cited, digests, group, inside = [], [], [], {}, None, False
    for section, name, entry, source, digest, close in COVERAGE_MARKUP.findall(page):
        if section:
            groups.append(section.decode())
            group = name.decode()
        elif entry:
            entries.append([entry.decode(), group])
            cited.append([])
            inside = True
        elif close:
            inside = False
        elif inside:
            cited[-1].append(source.decode())
            need(digests.setdefault(source.decode(), digest.decode()) == digest.decode(),
                 f"{COVERAGE_PAGE} cites {source.decode()} with two digests")
    count = COVERAGE_COUNT.search(page)
    need(count and [int(number) for number in count.groups()] == [len(entries), len(groups)],
         f"the markup of {COVERAGE_PAGE} differs from the page's own count of entries and groups")
    return groups, entries, cited, digests


def coverage_receipt(receipt, data, page, where):
    """Fail unless the receipt lists the page's whole index, cites for each entry exactly the sources that the page
    cites, and records exactly the replays that its entries link."""
    groups, entries, cited, digests = coverage_index(page)
    need(data["groups"] == groups and [[item["id"], item["group"]] for item in data["items"]] == entries,
         f"{receipt}: its groups and entries differ from the index {where}")
    # history() compares every source of the receipt with the release's revision. Held to the page's citations,
    # the receipt cannot leave a source out of that comparison.
    need([item["sources"] for item in data["items"]] == cited and data["sources"] == digests,
         f"{receipt}: its entries do not cite exactly the sources, each with its digest, that the page cites {where}")
    linked = {COVERAGE_SECTIONS[entry] for entry, group in entries if entry in COVERAGE_SECTIONS}
    need(set(data["views"]) == {"desktop", "phone"}
         and all(set(view) - COVERAGE_VIEW == linked for view in data["views"].values()),
         f"{receipt}: its views do not record exactly the replays that the index {where} links")
    return len(entries)


def validate(record, *, adding=None):
    """Check every release and its receipts; return the releases, oldest first.

    adding: the id of the release that --add-release is about to append; its folder has no release yet."""
    need(record.get("schema") == SCHEMA, "unknown release schema (expected " + SCHEMA + ")")
    releases = record.get("releases")
    need(isinstance(releases, list) and releases, "the record lists no release")
    need([release.get("id") for release in releases[:len(RECORDED)]] == list(RECORDED),
         "the record begins with the releases " + ", ".join(RECORDED) + ", which RECORDED in scripts/check_public_release.py "
         "names oldest first; a release is never removed from the record")
    ids, owner = set(), {}
    for release in releases:
        rid = release.get("id", "")
        need(RELEASE_ID.fullmatch(rid) and rid not in ids, f"release id {rid!r} is invalid or repeated")
        ids.add(rid)
        need(SITE.fullmatch(release["url"]), f"release {rid}: url must be an https site, optionally with a project path")
        need(re.fullmatch(r"[0-9a-f]{40}", release["repository_revision"]), f"release {rid}: revision must be a full commit id")
        observed = release["manifest_observed"]
        shared = observed.get("shared_page_application_sha256", {})
        need(isinstance(observed["files"], dict) and isinstance(shared, dict)
             and (shared or "shared_page_application_sha256" not in observed),
             f"release {rid}: manifest_observed lists its files, and its shared pages if it has any, as objects of digests")
        digests = [*release["applications"].values(), *observed["files"].values(), observed["fleet_orders_application_sha256"],
                   *(observed[key] for key in LATER_MANIFEST_DIGESTS if key in observed), *shared.values()]
        if "manifest_sha256" in release:
            digests.append(release["manifest_sha256"])
        need(all(isinstance(d, str) and HEX.fullmatch(d) for d in digests), f"release {rid}: every digest must be a SHA-256")
        need(observed["fleet_orders_application_sha256"] == release["applications"]["submission/Fleet-Orders.html"],
             f"release {rid}: manifest and application digests of the map differ")
        need(observed["files"]["index.html"] == release["applications"]["index.html"],
             f"release {rid}: manifest and application digests of the entrance differ")
        # While this checkout keeps the manifest that the release served, the release must record exactly the
        # entries of it that the online checks read. --history compares them at the release's revision.
        manifest = served_manifest(release, checkout_file)
        if manifest is not None:
            manifest_entries(release, manifest)
        publication = None
        if release.get("publication_record"):
            publication = load(ONLINE / release["publication_record"])
            need(publication["schema"] == "loadwise-publication/1", f"release {rid}: unknown publication schema")
            need(release["url"] == publication["url"], f"release {rid} and its publication record name different sites")
        if release.get("verification"):
            check = load(ONLINE / release["verification"])
            # A passing verification lists no mismatch; a record without that list does not pass.
            need(check.get("schema") == "loadwise-pages-verification/1" and check.get("status") == "PASS"
                 and check.get("mismatches") == [] and site(check["url"]) == site(release["url"])
                 and check["served_manifest_sha256"] == check["staged_manifest_sha256"] == release.get("manifest_sha256"),
                 f"release {rid}: its Pages verification did not pass for this site and manifest")
            # It also counts the files it compared, which are the files of that manifest. --history compares the
            # count at the release's revision.
            if manifest is not None:
                verified_files(release, manifest)
        # A verification kept in the release's folder belongs to the release: leaving it out of the record would
        # also leave out the manifest digest, and with it the comparison of the manifest entries.
        kept = ONLINE / "releases" / rid / VERIFICATION
        need(not kept.is_file() or release.get("verification") == kept.relative_to(ONLINE).as_posix(),
             f"release {rid}: its folder keeps {VERIFICATION}; the release must name it as its verification")
        need(release["observed_by"], f"release {rid} registers no receipt")
        for receipt, command in release["observed_by"].items():
            need(receipt not in owner, f"{receipt} is registered by releases {owner.get(receipt)} and {rid}")
            owner[receipt] = rid
            need((ROOT / receipt).is_file(), "missing online receipt " + receipt)
            need(command.startswith("node operator_ui/check_"), f"{receipt}: unknown check {command!r}")
            urls = visited(load(ROOT / receipt))
            need(urls and all(contains(release, url) for url in urls), f"{receipt}: recorded on another site than release {rid}")
        # Which receipts belong to a release is stated by the record alone, so the record does not choose their
        # number: every release is observed by all five online checks, one receipt each. A record that left a
        # receipt out, or named another check for it, would leave that receipt unread.
        registered = list(release["observed_by"].values())
        uneven = sorted(name for name, (_, command) in RECORDERS.items() if registered.count(command) != 1)
        need(not uneven and len(registered) == len(RECORDERS),
             f"release {rid}: a release registers one receipt for each of the five online checks; "
             + ("it does not for " + ", ".join(uneven) if uneven else "it also registers a receipt of another check"))
        # A receipt that the release's folder keeps for one of these checks is the one registered for it.
        for name, (file, command) in RECORDERS.items():
            kept = ONLINE / "releases" / rid / name / file
            need(not kept.is_file() or release["observed_by"].get(kept.relative_to(ROOT).as_posix()) == command,
                 f"release {rid}: its folder keeps {name}/{file}; the release must register it for its check")
        # Each receipt records the one address that its check opens on this release's site. Another page of the same
        # site is another observation.
        opened = {command: site(release["url"]) + OPENED[name] for name, (_, command) in RECORDERS.items()}
        for receipt, command in release["observed_by"].items():
            need(visited(load(ROOT / receipt)) == [opened[command]],
                 f"{receipt}: recorded at another address than {opened[command]}, which its check opens on release {rid}")
        if publication and "qnx_coverage_evidence" in publication:
            need(online_path(publication["qnx_coverage_evidence"]) in release["observed_by"],
                 f"release {rid}: its publication cites an unregistered coverage receipt")
        if rid == ARCHIVE or release["url"].endswith(".invalid") or release.get("origin_redaction"):
            # The November archive, and no other release: it names the inventory of its archived copies, and the
            # inventory is the one that this checker names by its SHA-256. An entry cannot leave that inventory.
            need(rid == ARCHIVE and release.get("origin_redaction") == ARCHIVE_REDACTION,
                 f"release {rid}: unknown or missing historical origin-redaction record")
            need(sha((ONLINE / ARCHIVE_REDACTION).read_bytes()) == ARCHIVE_REDACTION_SHA256,
                 f"{ARCHIVE_REDACTION} differs from the inventory that scripts/check_public_release.py names by its SHA-256")
            check_redacted_origin(release)
        else:
            # Every later release keeps its Pages verification and its five receipts in a folder of its own, as
            # --add-release records them. What a release has to name does not depend on what its folder still keeps:
            # a verification removed together with its name, or receipts registered from elsewhere, are missing.
            folder = (ONLINE / "releases" / rid).relative_to(ROOT).as_posix()
            need(release.get("verification") == f"releases/{rid}/{VERIFICATION}"
                 and release["observed_by"] == {f"{folder}/{name}/{file}": command
                                                for name, (file, command) in RECORDERS.items()},
                 f"release {rid}: a release names releases/{rid}/{VERIFICATION} as its verification and registers the "
                 f"five receipts of its folder {folder}/")
    # A release left out of the record would take all of its receipts with it. What a release keeps on disk
    # therefore has its release in the record: a folder under releases/, and the inventory of the November archive.
    folders = {folder.name for folder in (ONLINE / "releases").glob("*") if folder.is_dir()} - {adding}
    need(folders <= ids, "the record lists no release for the folder releases/" + ", releases/".join(sorted(folders - ids))
         + "; record it with --add-release (online/README.md)")
    need(not (ONLINE / ARCHIVE_REDACTION).is_file() or any(r.get("origin_redaction") == ARCHIVE_REDACTION for r in releases),
         f"{ARCHIVE_REDACTION} is kept, and no release of the record names it")
    return releases


def at_revision(revision, path, *, optional=False):
    result = subprocess.run(["git", "show", f"{revision}:{path}"], cwd=ROOT, capture_output=True)
    if optional and result.returncode != 0:
        return None
    need(result.returncode == 0, f"{path} is not readable at {revision[:12]}; use a full clone that contains the release")
    return result.stdout


def check_redacted_origin(release, *, compare_originals=False):
    """Check published archive copies; a history check also verifies the exact origin-only edit."""
    info = load(ONLINE / release["origin_redaction"])
    need(info["schema"] == "loadwise-origin-redaction/1"
         and info["alias"] == release["url"] and info["alias"].endswith(".invalid"),
         "the historical deployment needs its documented non-resolving alias")
    revision = info["source_revision"]
    need(re.fullmatch(r"[0-9a-f]{40}", revision) and HEX.fullmatch(info["origin_sha256"]),
         "invalid original revision or origin digest")
    pub = online_path(release["publication_record"])
    need({pub, *release["observed_by"]} <= info["files"].keys(), "incomplete redacted origin inventory")
    alias = info["alias"].encode("ascii")
    # The inventory lists every archived copy that the checkout keeps. A copy names the alias, and besides the
    # copies only the release record and this inventory do. A copy left out of the inventory would not be compared.
    named = {path.relative_to(ROOT).as_posix() for path in (ROOT / "results/endurance-review").rglob("*.json")
             if path.is_file() and alias in path.read_bytes()}
    unlisted = named - info["files"].keys() - {RECORD.relative_to(ROOT).as_posix(), online_path(release["origin_redaction"])}
    need(not unlisted, "the redacted origin inventory leaves out " + ", ".join(sorted(unlisted)))
    if compare_originals:
        origin = json.loads(at_revision(revision, pub))["url"].encode("ascii")
        need(sha(origin) == info["origin_sha256"], "original origin differs from its recorded SHA-256")
    for name, hashes in info["files"].items():
        need(name.startswith("results/endurance-review/") and ".." not in Path(name).parts
             and Path(name).suffix == ".json", f"invalid archived receipt path: {name}")
        copy = (ROOT / name).read_bytes()
        need(alias in copy and sha(copy) == hashes["copy_sha256"] and HEX.fullmatch(hashes["original_sha256"]),
             f"redacted copy differs: {name}")
        if compare_originals:
            original = at_revision(revision, name)
            need(sha(original) == hashes["original_sha256"] and alias not in original
                 and original.replace(origin, alias) == copy, f"origin-only redaction cannot be reproduced: {name}")


def history(release):
    """Rebuild what the release records from its revision; return what matched, for the report."""
    if release.get("origin_redaction"):
        check_redacted_origin(release, compare_originals=True)
    revision = release["repository_revision"]
    present = subprocess.run(["git", "cat-file", "-e", revision + "^{commit}"], cwd=ROOT, capture_output=True)
    need(present.returncode == 0, f"revision {revision[:12]} is not in this clone; fetch it or use a full clone")
    for page, digest in release["applications"].items():
        source = release.get("application_sources", {}).get(page, page)
        need(sha(application_bytes(page, at_revision(revision, source))) == digest,
             f"{page} at {revision[:12]} differs from release {release['id']}")
    matched = [f"{len(release['applications'])} published files"]
    if "manifest_sha256" in release:
        manifest = served_manifest(release, lambda path: at_revision(revision, path, optional=True))
        need(manifest is not None, f"release {release['id']}: no gallery receipt at {revision[:12]} keeps the manifest "
                                   f"{release['manifest_sha256'][:12]} that the release served")
        matched.append(f"{manifest_entries(release, manifest)} manifest entries")
        verified_files(release, manifest)
    cited = entries = 0
    for receipt, command in release["observed_by"].items():
        if "operator_ui/check_qnx_coverage.mjs" in command.split():
            data = load(ROOT / receipt)
            for path, digest in data["sources"].items():
                text = at_revision(revision, path).replace(b"\r\n", b"\n")
                need(sha(text) == digest, f"published citation of {path} differs from {revision[:12]}")
                cited += 1
            # The receipt must list the whole index of the page that the release published, and record every replay
            # that this index links: a receipt cannot leave out an entry or a replay of its release.
            entries += coverage_receipt(receipt, data, at_revision(revision, COVERAGE_PAGE), f"at {revision[:12]}")
    matched.append(f"{cited} cited sources")
    if entries:
        matched.append(f"the coverage index of {entries} entries")
    return matched


def checkout_application(page):
    return sha(application_bytes(page, (ROOT / APPLICATION_SOURCES.get(page, page)).read_bytes()))


def check_gallery_stage(raw):
    """A full site check must catch stale browser captures before Pages uploads the artifact."""
    expected = sha(raw)
    hint = ("Rebuild the site without --check, recapture both galleries and the first visit "
            "as described in docs/TEAM_ONBOARDING.md, then repeat the stage check.")
    for receipt, manifest in zip(GALLERY_RECEIPTS, MANIFEST_COPIES, strict=True):
        need((ROOT / receipt).is_file() and load(ROOT / receipt).get("staged_manifest_sha256") == expected,
             f"{receipt} did not observe stage {expected[:12]}. {hint}")
        need((ROOT / manifest).is_file() and (ROOT / manifest).read_bytes() == raw,
             f"{manifest} differs from stage {expected[:12]}. {hint}")


def staged_manifests():
    return {load(ROOT / receipt)["staged_manifest_sha256"] for receipt in GALLERY_RECEIPTS}


def behind(release):
    """How the release differs from this checkout; empty when the site serves this checkout."""
    rid, problems = release["id"], []
    for page, digest in release["applications"].items():
        now = checkout_application(page)
        if now != digest:
            problems.append(f"{page}: release {rid} serves {digest[:12]}, the checkout holds {now[:12]}")
    staged = staged_manifests()
    if len(staged) != 1:
        problems.append("the gallery receipts bind different staged manifests: " + ", ".join(sorted(d[:12] for d in staged)))
    elif "manifest_sha256" not in release:
        problems.append(f"release {rid} records no served manifest digest; this checkout stages {next(iter(staged))[:12]}")
    elif release["manifest_sha256"] not in staged:
        problems.append(f"release {rid} served manifest {release['manifest_sha256'][:12]}; this checkout stages {next(iter(staged))[:12]}")
    return problems


def add_release(release_id, url, dist):
    need(RELEASE_ID.fullmatch(release_id), "a release id uses lower-case letters, digits, dots and hyphens")
    need(SITE.fullmatch(url), "give the deployed site's https URL, for example https://<owner>.github.io/loadwise-rover/")
    record = load(RECORD)
    releases = validate(record, adding=release_id)
    need(all(r["id"] != release_id for r in releases), f"release {release_id} is already recorded")
    folder = ONLINE / "releases" / release_id
    verification = load(folder / VERIFICATION)
    need(verification.get("status") == "PASS" and site(verification["url"]) == site(url),
         f"{VERIFICATION} must be a passing verify_pages_site --receipt record of {url}")
    staged_raw = (dist / "manifest.json").read_bytes()
    need(sha(staged_raw) == verification["staged_manifest_sha256"] == verification["served_manifest_sha256"],
         f"the deployment was not verified against the stage in {dist}; restage this commit and verify again")
    need(staged_manifests() == {verification["served_manifest_sha256"]},
         "the deployed manifest is not the stage that this checkout's gallery receipts observed")
    revision = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    applications = {}
    for page in PAGES:
        source = APPLICATION_SOURCES.get(page, page)
        applications[page] = checkout_application(page)
        need(sha(application_bytes(page, at_revision(revision, source))) == applications[page],
             f"{source} differs from HEAD; record the release from the deployed commit without local changes")
    # --history compares the release with the manifest copy that a gallery receipt of this commit keeps.
    need(any(checkout_file(path) == staged_raw and at_revision(revision, path) == staged_raw for path in MANIFEST_COPIES),
         "no gallery receipt of this commit keeps the deployed manifest beside it (" + ", ".join(MANIFEST_COPIES)
         + "); record the gallery receipts from this stage and commit them before recording the release")
    observed = observed_entries(json.loads(staged_raw))
    observed_by = {}
    for name, (receipt, command) in RECORDERS.items():
        path = folder / name / receipt
        if path.is_file():
            observed_by[path.relative_to(ROOT).as_posix()] = command
    missing = sorted(set(RECORDERS) - {Path(receipt).parent.name for receipt in observed_by})
    need(not missing, f"no online receipt of {', '.join(missing)} in {folder.relative_to(ROOT).as_posix()}; "
                      "a release needs all five, so record them first (online/README.md)")
    record["releases"].append({
        "id": release_id, "url": url,
        "status": (f"Deployed by .github/workflows/pages.yml and verified file by file on {verification['checked_utc']} "
                   f"with python -m scripts.verify_pages_site ({VERIFICATION}). The receipts in observed_by were "
                   "recorded against this deployment."),
        "publication_record": None,
        "repository_revision": revision,
        "repository_revision_basis": ("Each application digest equals the SHA-256 of the same path at this commit; "
                                      "index.html is operator_ui/static/factory_entry.html with LF line endings. The "
                                      "served manifest equals the stage of this commit."),
        "verification": (folder / VERIFICATION).relative_to(ONLINE).as_posix(),
        "manifest_sha256": verification["served_manifest_sha256"],
        "applications": applications, "application_sources": dict(APPLICATION_SOURCES),
        "manifest_observed": observed, "observed_by": observed_by})
    validate(record)
    RECORD.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(f"recorded release {release_id}: {url} revision {revision[:12]}, {len(observed_by)} receipts")
    print(f'Now name it in RECORDED of scripts/check_public_release.py, after the others: "{release_id}". The record '
          "cannot state that it is complete, so the check fails until the checker names this release too.")
    print("Now verify each receipt against it: " + "; ".join(sorted(set(observed_by.values()))))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--history", action="store_true", help="rebuild every digest from each release's revision")
    parser.add_argument("--require-current", action="store_true",
                        help="fail unless the newest release serves this checkout (use before submission)")
    parser.add_argument("--add-release", metavar="ID", help="record a verified deployment and its receipts as a new release")
    parser.add_argument("--url", help="with --add-release: the deployed site, e.g. https://<owner>.github.io/loadwise-rover/")
    parser.add_argument("--dist", type=Path, default=ROOT / "build/judge-online/dist",
                        help="with --add-release: the stage that was deployed and verified")
    args = parser.parse_args()
    try:
        if args.add_release:
            need(args.url, "--add-release needs --url")
            add_release(args.add_release, args.url, args.dist)
            return 0
        releases = validate(load(RECORD))
        need(len(releases) == len(RECORDED),
             "release " + ", ".join(release["id"] for release in releases[len(RECORDED):]) + " is recorded, and RECORDED in "
             "scripts/check_public_release.py does not name it yet; name it there, so that the record cannot lose it")
        for release in releases:
            publication = release.get("publication_record")
            print(f"release {release['id']}: {release['url']} revision {release['repository_revision'][:12]}, "
                  f"{len(release['observed_by'])} receipts" + (f", publication record {publication}" if publication else ""))
        if args.history:
            for release in releases:
                matched = history(release)
                print(f"PASS release {release['id']}: {', '.join(matched[:-1])} and {matched[-1]} match "
                      f"revision {release['repository_revision'][:12]}")
    except (AttributeError, KeyError, TypeError) as error:
        # A record or receipt of another shape than the checks read is a failed check, not a crash.
        need(False, f"the release record or one of its receipts lacks the recorded structure ({type(error).__name__}: {error})")
    except (OSError, ValueError) as error:
        # So is a record or receipt that is named and missing, or that is not JSON.
        need(False, f"a record or receipt that the check reads is missing or is not JSON ({type(error).__name__}: {error})")
    current = releases[-1]
    problems = behind(current)
    for problem in problems:
        print("NOTE " + problem)
    if args.require_current:
        need(not problems, f"the hosted site is stale: release {current['id']} does not serve this checkout "
                           f"({len(problems)} differences above). Deploy this commit, record the release with "
                           "--add-release, then run this check again.")
        print(f"PASS release {current['id']} serves this checkout's pages and staged manifest")
    elif problems and os.environ.get("GITHUB_ACTIONS") == "true":
        print(f"::warning title=Hosted site is behind the checkout::release {current['id']} does not serve this checkout "
              f"({len(problems)} differences). Before submission: python -m scripts.check_public_release --require-current")
    if not args.history:
        print("PASS release record, publication and verification records and online receipts are consistent")
    return 0


if __name__ == "__main__":
    sys.exit(main())
