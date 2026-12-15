"""Guard repository size and reviewer links in committed content.

The checks read Git objects, not the working tree:
- every tracked file in HEAD must be at most 50 MiB (GitHub refuses files over 100 MiB);
- with --changed-since REV, every file added or changed since REV must be at most 25 MiB;
- with --changed-since REV, a new or edited submission/*.html page must match the offline Chrome sweep;
- tracked Markdown and HTML must not send readers to a branch other than main: every ref in
  .../tree/<ref>, .../blob/<ref>, .../raw/<ref>, .../commits/<ref>, refs/heads/<ref> and --branch <ref> must be
  main, a commit SHA (7 to 40 hex digits), a v-numbered release tag (v1, v6.2.0) or one of the listed third-party
  upstream refs (UPSTREAM_REFS). Task and integration branches (feat/, fix/, lwfc/, release/, ...) are deleted or
  moved after landing, so point readers at main, a commit or a tag instead;
- JSON receipts under results/ (up to 2 MiB each) must not name a workstation path: a file:// URL with a
  drive letter, C:\\Users\\..., /home/<name>/ or /Users/<name>/. Record pages and files relative to the
  checkout instead.

Files listed in scripts/size_baseline.json are exempt from the size limits only while their path
still holds the exact recorded Git blob. They are reported as warnings so the debt stays visible.
Changing such a file, or adding a new large one, has to meet the limits.

In a partial clone (for example a CI checkout with --filter=blob:none) the blobs that the check
needs are fetched in one request before they are read.

usage:
  python -m scripts.check_repo_hygiene                        every tracked file in HEAD
  python -m scripts.check_repo_hygiene --changed-since HEAD^1 files a pull request adds or changes
  python -m scripts.check_repo_hygiene --print-baseline       files in HEAD over the change limit
"""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
MIB = 1024 * 1024
TRACKED_LIMIT = 50 * MIB
CHANGED_LIMIT = 25 * MIB
BASELINE = ROOT / "scripts" / "size_baseline.json"
SCHEMA = "loadwise-size-baseline/1"
SWEEP = "results/web-sweep/receipt.json"
DESCRIPTION = ("Tracked files above the 25 MiB pull-request limit when the size guard was introduced. Each entry is "
               "exempt only while its path holds this exact Git blob. Split, shrink or move a listed file to retire "
               "its entry. Adding or refreshing an entry needs owner review.")
LINK_SUFFIXES = {".md", ".markdown", ".html", ".htm"}
# A ref-bearing link: the ref starts with a letter or digit, so placeholders such as <branch> or $REF are not refs.
REF_LINK = re.compile(rb"(?:/(?:tree|blob|raw|commits)/(?:refs/(?:heads|tags)/)?|refs/heads/|--branch[= ]+)"
                      rb"([A-Za-z0-9][^\s\"'<>)\]`]*)")
ALLOWED_REF = re.compile(r"main|[0-9a-f]{7,40}|v\d[0-9A-Za-z.+-]*")
# Release branches and tags of third-party projects that the documentation cites at a fixed upstream revision.
UPSTREAM_REFS = frozenset({"r160", "gz-sim8", "gz-transport13", "gz-msgs10"})
RECEIPT_LIMIT = 2 * MIB
WORKSTATION_PATH = re.compile(rb"file:///[A-Za-z]:[\\/]|[A-Za-z]:(?:\\\\|\\|/)+[Uu]sers(?:\\\\|\\|/)|/home/[A-Za-z0-9_.-]+/|/Users/[A-Za-z0-9_.-]+/")


class HygieneError(RuntimeError):
    pass


def git(repo, *args, data=None, env=None):
    result = subprocess.run(["git", *args], cwd=repo, input=data, capture_output=True,
                            env=dict(os.environ, **(env or {})))
    if result.returncode:
        message = result.stderr.decode(errors="replace").strip().splitlines()
        raise HygieneError(f"git {' '.join(args[:3])} failed: {message[-1] if message else result.returncode}")
    return result.stdout


def tracked(repo, rev="HEAD"):
    """Yield (path, blob id) for every file in a commit."""
    for record in git(repo, "ls-tree", "-r", "-z", "--full-tree", rev).split(b"\0"):
        if record:
            meta, _, path = record.partition(b"\t")
            mode, kind, oid = meta.split()
            if kind == b"blob":
                yield os.fsdecode(path), oid.decode()


def changed(repo, base):
    """Yield (path, blob id) for files added, modified or retyped between base and HEAD."""
    fields = git(repo, "diff-tree", "-r", "-z", "--no-renames", "--no-commit-id", "--diff-filter=d",
                 base, "HEAD").split(b"\0")
    for meta, path in zip(fields[0::2], fields[1::2]):
        if not meta.startswith(b":"):
            raise HygieneError("Unexpected git diff-tree output")
        _, dst_mode, _, dst_oid, _ = meta[1:].split()
        if dst_mode != b"160000":  # submodule links have no blob
            yield os.fsdecode(path), dst_oid.decode()


def promisor(repo):
    """Name the remote that serves missing objects of a partial clone, or None for a full clone."""
    try:
        config = git(repo, "config", "--get-regexp", r"^(extensions\.partialclone|remote\..*\.promisor)$")
    except HygieneError:  # no matching keys
        return None
    settings = [line.partition(" ")[::2] for line in config.decode().splitlines()]
    for key, value in settings:
        if key == "extensions.partialclone" and value:
            return value
    for key, value in settings:
        if key.endswith(".promisor") and value.lower() == "true":
            return key[len("remote."):-len(".promisor")]
    return None


def prefetch(repo, oids):
    """Fetch missing blobs of a partial clone in one request; lazy fetching remains the fallback."""
    remote = promisor(repo)
    if not remote or not oids:
        return 0
    try:
        report = git(repo, "cat-file", "--batch-check", data="".join(o + "\n" for o in oids).encode(),
                     env={"GIT_NO_LAZY_FETCH": "1"})
        missing = [line.split()[0].decode() for line in report.splitlines() if line.endswith(b" missing")]
        if missing:
            git(repo, "-c", "fetch.negotiationAlgorithm=noop", "fetch", "--no-tags", "--no-write-fetch-head",
                "--recurse-submodules=no", "--filter=blob:none", "--stdin", remote,
                data="".join(o + "\n" for o in missing).encode())
        return len(missing)
    except HygieneError as error:
        print(f"note: bulk prefetch skipped ({error}); objects are fetched one at a time", file=sys.stderr)
        return 0


def sizes(repo, oids):
    if not oids:
        return {}
    report = git(repo, "cat-file", "--batch-check=%(objectname) %(objecttype) %(objectsize)",
                 data="".join(o + "\n" for o in oids).encode())
    result = {}
    for line in report.splitlines():
        oid, kind, size = line.decode().split()
        if kind != "blob":
            raise HygieneError(f"{oid} is a {kind}, not a blob")
        result[oid] = int(size)
    return result


def contents(repo, oids):
    """Yield (blob id, bytes) through one git cat-file process."""
    with subprocess.Popen(["git", "cat-file", "--batch"], cwd=repo, stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE) as child:
        for oid in oids:
            child.stdin.write(oid.encode() + b"\n")
            child.stdin.flush()
            header = child.stdout.readline().split()
            if len(header) != 3 or header[0].decode() != oid:
                raise HygieneError(f"Unable to read blob {oid}")
            data = child.stdout.read(int(header[2]))
            if child.stdout.read(1) != b"\n":
                raise HygieneError("Invalid git cat-file framing")
            yield oid, data
        child.stdin.close()


def load_baseline(path):
    if not path.is_file():
        return {}
    record = json.loads(path.read_text(encoding="utf-8"))
    if record.get("schema") != SCHEMA:
        raise HygieneError(f"{path.name}: expected schema {SCHEMA}")
    for name, entry in record["files"].items():
        if not (isinstance(entry.get("bytes"), int) and re.fullmatch(r"[0-9a-f]{40}", entry.get("blob", ""))):
            raise HygieneError(f"{path.name}: invalid entry for {name}")
    return record["files"]


def annotate(level, path, message):
    if os.environ.get("GITHUB_ACTIONS") == "true":
        print(f"::{level} file={path}::{message}")
    else:
        print(f"{level}: {path}: {message}")


def link_ref(text):
    """The ref a matched link names: its first path segment, without a fragment, query or closing punctuation."""
    return re.split(r"[/#?&]", text, maxsplit=1)[0].rstrip(".,;:!")


def branch_links(data):
    """Yield (line number, matched text) for each link to a branch other than main."""
    for match in REF_LINK.finditer(data):
        ref = link_ref(match.group(1).decode("utf-8", errors="replace"))
        if ALLOWED_REF.fullmatch(ref) or ref in UPSTREAM_REFS:
            continue
        line = data.count(b"\n", 0, match.start()) + 1
        yield line, match.group().decode("utf-8", errors="replace")[:120]


def is_receipt(path):
    return path.startswith("results/") and PurePosixPath(path).suffix.lower() == ".json"


def workstation_paths(data):
    """Yield (line number, matched text) for each workstation path in a receipt."""
    for match in WORKSTATION_PATH.finditer(data):
        line = data.count(b"\n", 0, match.start()) + 1
        yield line, match.group().decode("utf-8", errors="replace")[:60]


def check(repo, base=None, baseline=None, tracked_limit=TRACKED_LIMIT, changed_limit=CHANGED_LIMIT):
    """Return (errors, warnings, summary) for HEAD, or for the files changed since base."""
    entries = sorted(changed(repo, base) if base else tracked(repo))
    baseline = baseline or {}
    limit = min(tracked_limit, changed_limit) if base else tracked_limit
    exempt = {path for path, oid in entries if baseline.get(path, {}).get("blob") == oid}
    pages = [(path, oid) for path, oid in entries if PurePosixPath(path).suffix.lower() in LINK_SUFFIXES]
    needed = {oid for path, oid in entries if path not in exempt} | {oid for _, oid in pages}
    # The pull-request job has a sparse checkout. The full browser sweep still
    # checks the page inventory, deep links and outcomes in the evidence job.
    changed_html = {path for path, _ in pages if base and re.fullmatch(r"submission/[^/]+\.html", path)}
    sweep_oid = None
    if changed_html:
        record = git(repo, "ls-tree", "HEAD", "--", SWEEP).split()
        if record and record[1] == b"blob":
            sweep_oid = record[2].decode()
            needed.add(sweep_oid)
    needed = sorted(needed)
    fetched = prefetch(repo, needed)
    size = sizes(repo, needed)
    # Every non-exempt file is already sized; only small receipts are read (large contact data is not one).
    receipts = [(path, oid) for path, oid in entries
                if is_receipt(path) and path not in exempt and size[oid] <= RECEIPT_LIMIT]
    for path, oid in entries:
        if path in exempt:
            size.setdefault(oid, baseline[path]["bytes"])
    errors, warnings = [], []
    sweep_pages = {}
    if changed_html:
        if sweep_oid and size[sweep_oid] <= RECEIPT_LIMIT:
            try:
                sweep = json.loads(git(repo, "cat-file", "blob", sweep_oid))
            except (ValueError, UnicodeError):
                sweep = None
            if (isinstance(sweep, dict) and sweep.get("schema") == "loadwise-web-sweep/1"
                    and isinstance(sweep.get("pages"), dict)):
                sweep_pages = sweep["pages"]
        if not sweep_pages:
            errors.append((SWEEP, "missing or invalid offline sweep for the changed submission pages"))
    for path, oid in entries:
        if size[oid] <= limit:
            continue
        message = f"{size[oid]:,} bytes is over the {limit // MIB} MiB limit"
        if path in exempt:
            warnings.append((path, message + " (kept by scripts/size_baseline.json until it is split or moved)"))
        else:
            errors.append((path, message + ("" if base else "; GitHub rejects files over 100 MiB")))
    by_oid = {}
    for path, oid in pages:
        by_oid.setdefault(oid, []).append(path)
    for oid, data in contents(repo, sorted(by_oid)):
        for path in by_oid[oid]:
            if path in changed_html and sweep_pages:
                saved = sweep_pages.get(PurePosixPath(path).name)
                if (not isinstance(saved, dict) or saved.get("bytes") != len(data)
                        or saved.get("sha256") != hashlib.sha256(data).hexdigest()):
                    errors.append((path, "offline receipt does not match this page. "
                                   "Rerun node operator_ui/check_web_sweep.mjs PYTHON CHROME "
                                   "and commit results/web-sweep/receipt.json"))
        for line, text in branch_links(data):
            for path in by_oid[oid]:
                errors.append((f"{path}:{line}", f"links to a branch other than main ({text}); point readers at main, "
                                                 "a commit SHA or a v-numbered tag"))
    by_receipt = {}
    for path, oid in receipts:
        by_receipt.setdefault(oid, []).append(path)
    for oid, data in contents(repo, sorted(by_receipt)):
        for line, text in workstation_paths(data):
            for path in by_receipt[oid]:
                errors.append((f"{path}:{line}", f"names a workstation path ({text}); record it relative to the checkout"))
    largest = max(((size[oid], path) for path, oid in entries), default=(0, "-"))
    summary = dict(scope=f"changed since {base}" if base else "HEAD", files=len(entries), pages=len(pages),
                   receipts=len(receipts),
                   limit_bytes=limit, largest_bytes=largest[0], largest=largest[1], baseline_exempt=len(exempt),
                   prefetched=fetched)
    return errors, warnings, summary


def print_baseline(repo, changed_limit):
    head = git(repo, "rev-parse", "HEAD").decode().strip()
    entries = list(tracked(repo))
    size = sizes(repo, sorted({oid for _, oid in entries}))
    files = {path: dict(bytes=size[oid], blob=oid) for path, oid in sorted(entries) if size[oid] > changed_limit}
    print(json.dumps(dict(schema=SCHEMA, description=DESCRIPTION, recorded_at=head, files=files), indent=2))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--changed-since", metavar="REV", help="check only files added or changed since REV")
    mode.add_argument("--print-baseline", action="store_true", help="print HEAD files over the change limit")
    parser.add_argument("--repo", type=Path, default=ROOT, help=argparse.SUPPRESS)
    parser.add_argument("--baseline", type=Path, default=BASELINE, help=argparse.SUPPRESS)
    parser.add_argument("--tracked-limit", type=int, default=TRACKED_LIMIT, help=argparse.SUPPRESS)
    parser.add_argument("--changed-limit", type=int, default=CHANGED_LIMIT, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    try:
        if args.print_baseline:
            print_baseline(args.repo, args.changed_limit)
            return 0
        errors, warnings, summary = check(args.repo, args.changed_since, load_baseline(args.baseline),
                                          args.tracked_limit, args.changed_limit)
    except HygieneError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    for path, message in sorted(warnings):
        annotate("warning", path, message)
    for path, message in sorted(errors):
        annotate("error", path, message)
    print(("FAIL" if errors else "PASS"), json.dumps(summary))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
