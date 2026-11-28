"""Check the record of the release that the hosted judge site serves.

The online browser receipts describe a deployed release, not the current checkout. Their checks
(node operator_ui/check_*.mjs --check-public) compare each receipt with
results/endurance-review/factory-square/online/release.json. This script checks that record itself:

  python -m scripts.check_public_release            the record, its publication record and its receipts
  python -m scripts.check_public_release --history  also rebuild every digest from the recorded Git revision

--history needs a clone that contains the revision (a full clone, not the shallow CI checkout). It hashes
each registered page at that revision and every source that the published QNX-Coverage page cites.
Nothing here contacts the hosted site.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
ONLINE = ROOT / "results/endurance-review/factory-square/online"
HEX = re.compile(r"[0-9a-f]{64}")


def need(ok, message):
    if not ok:
        raise SystemExit("FAIL " + message)


def load(path):
    return json.loads(Path(path).read_bytes())


def record():
    release = load(ONLINE / "release.json")
    publication = load(ONLINE / release["publication_record"])
    need(release["schema"] == "loadwise-public-release/1", "unknown release schema")
    need(publication["schema"] == "loadwise-publication/1", "unknown publication schema")
    need(release["url"] == publication["url"], "release and publication record name different sites")
    need(re.fullmatch(r"[0-9a-f]{40}", release["repository_revision"]), "release revision must be a full commit id")
    digests = [*release["applications"].values(), *release["manifest_observed"]["files"].values(),
               release["manifest_observed"]["fleet_orders_application_sha256"]]
    need(all(HEX.fullmatch(d) for d in digests), "every release digest must be a SHA-256")
    need(release["manifest_observed"]["fleet_orders_application_sha256"] ==
         release["applications"]["submission/Fleet-Orders.html"], "manifest and application digests of the map differ")
    for receipt in release["observed_by"]:
        need((ROOT / receipt).is_file(), "missing online receipt " + receipt)
        need(load(ROOT / receipt).get("source", release["url"]).startswith(release["url"]),
             "receipt from another site: " + receipt)
    coverage = ONLINE / publication["qnx_coverage_evidence"]
    need(coverage.relative_to(ROOT).as_posix() in release["observed_by"], "publication cites an unregistered coverage receipt")
    return release, publication, load(coverage)


def at_revision(revision, path):
    result = subprocess.run(["git", "show", f"{revision}:{path}"], cwd=ROOT, capture_output=True)
    need(result.returncode == 0, f"{path} is not readable at {revision[:12]}; use a full clone that contains the release")
    return result.stdout


def history(release, coverage):
    revision = release["repository_revision"]
    present = subprocess.run(["git", "cat-file", "-e", revision + "^{commit}"], cwd=ROOT, capture_output=True)
    need(present.returncode == 0, f"revision {revision[:12]} is not in this clone; fetch it or use a full clone")
    for page, digest in release["applications"].items():
        source = release.get("application_sources", {}).get(page, page)
        raw = at_revision(revision, source)
        if page == "index.html":
            raw = raw.replace(b"\r\n", b"\n")
        need(hashlib.sha256(raw).hexdigest() == digest, f"{page} at {revision[:12]} differs from the release record")
    cited = coverage["sources"]
    for path, digest in cited.items():
        text = at_revision(revision, path).replace(b"\r\n", b"\n")
        need(hashlib.sha256(text).hexdigest() == digest, f"published citation of {path} differs from {revision[:12]}")
    return len(release["applications"]), len(cited)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--history", action="store_true", help="rebuild every digest from the recorded revision")
    args = parser.parse_args()
    release, publication, coverage = record()
    print(f"release record: {release['url']} revision {release['repository_revision'][:12]}, "
          f"{len(release['observed_by'])} receipts, publication version {publication['version']}")
    if args.history:
        pages, cited = history(release, coverage)
        print(f"PASS {pages} published files and {cited} cited sources match revision {release['repository_revision'][:12]}")
    else:
        print("PASS release record, publication record and online receipts are consistent")


if __name__ == "__main__":
    sys.exit(main())
