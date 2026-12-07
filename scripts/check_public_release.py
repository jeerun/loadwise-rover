"""Check the record of the releases that the hosted judge site has served.

The online browser receipts describe deployed releases, not the current checkout. Their checks
(node operator_ui/check_*.mjs --check-public) compare each receipt with the release that registers it in
results/endurance-review/factory-square/online/release.json, which lists observed releases oldest first.
The newest entry describes the last recorded visit. This script checks that record itself:

  python -m scripts.check_public_release                    the releases, their publication and Pages
                                                            verification records, and their receipts
  python -m scripts.check_public_release --history          also rebuild every digest from each release's
                                                            Git revision
  python -m scripts.check_public_release --require-current  also fail unless the newest release serves this
                                                            checkout's pages and staged manifest (run it
                                                            before submission)
  python -m scripts.check_public_release --add-release ID --url URL
      after a deployment, record it as a new release from the Pages verification and the online receipts
      recorded into online/releases/ID/ (online/README.md lists the commands)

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
# (check_first_visit.mjs), the loader's start script (check_pallet_quick.mjs), and two pages that the site serves
# in another form than the checkout's file (check_qnx_coverage.mjs): the public reading copy of the factory-control
# replay, and the forklift page as a transport, with the page that this transport writes.
LATER_MANIFEST_FILES = ("submission/forklift-drive.min.js", "submission/factory-environment.min.js",
                        "submission/open-fleet.js", "submission/Factory-Control.html", "submission/Shipping-Forklift.html")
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
VERIFICATION = "pages-verification.json"
# Browser receipts of the loopback stage; check_judge_gallery.mjs --stage binds them to this checkout's stage.
GALLERY_RECEIPTS = ("results/endurance-review/factory-square/gallery/browser/browser.json",
                    "results/endurance-review/factory-square/driver-gallery/workstation/browser.json")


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


def validate(record):
    """Check every release and its receipts; return the releases, oldest first."""
    need(record.get("schema") == SCHEMA, "unknown release schema (expected " + SCHEMA + ")")
    releases = record.get("releases")
    need(isinstance(releases, list) and releases, "the record lists no release")
    ids, owner = set(), {}
    for release in releases:
        rid = release.get("id", "")
        need(RELEASE_ID.fullmatch(rid) and rid not in ids, f"release id {rid!r} is invalid or repeated")
        ids.add(rid)
        need(SITE.fullmatch(release["url"]), f"release {rid}: url must be an https site, optionally with a project path")
        need(re.fullmatch(r"[0-9a-f]{40}", release["repository_revision"]), f"release {rid}: revision must be a full commit id")
        observed = release["manifest_observed"]
        digests = [*release["applications"].values(), *observed["files"].values(), observed["fleet_orders_application_sha256"],
                   *(observed[key] for key in LATER_MANIFEST_DIGESTS if key in observed),
                   *observed.get("shared_page_application_sha256", {}).values()]
        if "manifest_sha256" in release:
            digests.append(release["manifest_sha256"])
        need(all(isinstance(d, str) and HEX.fullmatch(d) for d in digests), f"release {rid}: every digest must be a SHA-256")
        need(observed["fleet_orders_application_sha256"] == release["applications"]["submission/Fleet-Orders.html"],
             f"release {rid}: manifest and application digests of the map differ")
        need(observed["files"]["index.html"] == release["applications"]["index.html"],
             f"release {rid}: manifest and application digests of the entrance differ")
        publication = None
        if release.get("publication_record"):
            publication = load(ONLINE / release["publication_record"])
            need(publication["schema"] == "loadwise-publication/1", f"release {rid}: unknown publication schema")
            need(release["url"] == publication["url"], f"release {rid} and its publication record name different sites")
        if release.get("verification"):
            check = load(ONLINE / release["verification"])
            need(check.get("schema") == "loadwise-pages-verification/1" and check.get("status") == "PASS"
                 and not check.get("mismatches") and site(check["url"]) == site(release["url"])
                 and check["served_manifest_sha256"] == check["staged_manifest_sha256"] == release.get("manifest_sha256"),
                 f"release {rid}: its Pages verification did not pass for this site and manifest")
        need(release["observed_by"], f"release {rid} registers no receipt")
        for receipt, command in release["observed_by"].items():
            need(receipt not in owner, f"{receipt} is registered by releases {owner.get(receipt)} and {rid}")
            owner[receipt] = rid
            need((ROOT / receipt).is_file(), "missing online receipt " + receipt)
            need(command.startswith("node operator_ui/check_"), f"{receipt}: unknown check {command!r}")
            urls = visited(load(ROOT / receipt))
            need(urls and all(contains(release, url) for url in urls), f"{receipt}: recorded on another site than release {rid}")
        if publication and "qnx_coverage_evidence" in publication:
            need(online_path(publication["qnx_coverage_evidence"]) in release["observed_by"],
                 f"release {rid}: its publication cites an unregistered coverage receipt")
        if release["url"].endswith(".invalid") or release.get("origin_redaction"):
            need(release.get("origin_redaction") == "origin-redaction-20261127.json",
                 f"release {rid}: unknown or missing historical origin-redaction record")
            check_redacted_origin(release)
    return releases


def at_revision(revision, path):
    result = subprocess.run(["git", "show", f"{revision}:{path}"], cwd=ROOT, capture_output=True)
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
    if release.get("origin_redaction"):
        check_redacted_origin(release, compare_originals=True)
    revision = release["repository_revision"]
    present = subprocess.run(["git", "cat-file", "-e", revision + "^{commit}"], cwd=ROOT, capture_output=True)
    need(present.returncode == 0, f"revision {revision[:12]} is not in this clone; fetch it or use a full clone")
    for page, digest in release["applications"].items():
        source = release.get("application_sources", {}).get(page, page)
        need(sha(application_bytes(page, at_revision(revision, source))) == digest,
             f"{page} at {revision[:12]} differs from release {release['id']}")
    cited = 0
    for receipt, command in release["observed_by"].items():
        if "operator_ui/check_qnx_coverage.mjs" in command.split():
            for path, digest in load(ROOT / receipt)["sources"].items():
                text = at_revision(revision, path).replace(b"\r\n", b"\n")
                need(sha(text) == digest, f"published citation of {path} differs from {revision[:12]}")
                cited += 1
    return len(release["applications"]), cited


def checkout_application(page):
    return sha(application_bytes(page, (ROOT / APPLICATION_SOURCES.get(page, page)).read_bytes()))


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
    releases = validate(record)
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
    manifest = json.loads(staged_raw)
    listed = MANIFEST_FILES + tuple(name for name in LATER_MANIFEST_FILES if name in manifest["files"])
    observed = {"fleet_orders_application_sha256": manifest["fleet_orders_application_sha256"],
                **{key: manifest[key] for key in LATER_MANIFEST_DIGESTS if key in manifest},
                "files": {name: manifest["files"][name]["sha256"] for name in listed}}
    shared = {page: digest for page, digest in manifest.get("shared_page_application_sha256", {}).items() if page in SHARED_PAGES}
    if shared:
        observed["shared_page_application_sha256"] = shared
    observed_by = {}
    for name, (receipt, command) in RECORDERS.items():
        path = folder / name / receipt
        if path.is_file():
            observed_by[path.relative_to(ROOT).as_posix()] = command
    need(observed_by, f"no online receipt in {folder.relative_to(ROOT).as_posix()}; record them first (online/README.md)")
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
    if args.add_release:
        need(args.url, "--add-release needs --url")
        add_release(args.add_release, args.url, args.dist)
        return 0
    releases = validate(load(RECORD))
    for release in releases:
        publication = release.get("publication_record")
        print(f"release {release['id']}: {release['url']} revision {release['repository_revision'][:12]}, "
              f"{len(release['observed_by'])} receipts" + (f", publication record {publication}" if publication else ""))
    if args.history:
        for release in releases:
            pages, cited = history(release)
            print(f"PASS release {release['id']}: {pages} published files and {cited} cited sources match "
                  f"revision {release['repository_revision'][:12]}")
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
