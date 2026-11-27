"""Distribute a committed LoadWise team ZIP over files or HTTP using resumable, verified parts."""
import argparse
from contextlib import contextmanager
import hashlib
from http.client import HTTPException
import json
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, urlopen
from zipfile import BadZipFile, ZipFile


MIB = 1024 ** 2
BLOCK = 4 * MIB
MAX_PART = 1024 * MIB
MAX_MANIFEST = 4 * MIB
SCHEMA = "loadwise-team-download/1"
HEX = re.compile(r"[0-9a-f]{64}")
SAFE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,126}")
RESERVED = {"CON", "PRN", "AUX", "NUL", *("COM"+str(i) for i in range(10)), *("LPT"+str(i) for i in range(10))}


class KitError(ValueError):
    pass


def need(test, message):
    if not test:
        raise KitError(message)


def validate(m):
    need(isinstance(m, dict) and m.get("schema") == SCHEMA, "Unknown kit manifest")
    name, version = m.get("file"), m.get("version")
    need(isinstance(name, str) and SAFE.fullmatch(name) and name.lower().endswith(".zip")
         and name.split(".")[0].upper() not in RESERVED, "Invalid kit filename")
    need(isinstance(version, str) and SAFE.fullmatch(version), "Invalid kit version")
    need(isinstance(m.get("source_revision"), str) and re.fullmatch(r"[0-9a-f]{40}", m["source_revision"]),
         "Invalid source revision")
    need(isinstance(m.get("sha256"), str) and HEX.fullmatch(m["sha256"]), "Invalid kit checksum")
    need(type(m.get("bytes")) is int and m["bytes"] > 0, "Invalid kit length")
    limit, parts = m.get("part_bytes"), m.get("parts")
    need(type(limit) is int and 0 < limit <= MAX_PART, "Invalid part size")
    need(isinstance(parts, list) and len(parts) == (m["bytes"] + limit - 1) // limit, "Incorrect part count")
    for i, p in enumerate(parts):
        size = min(limit, m["bytes"] - i * limit)
        need(isinstance(p, dict) and set(p) == {"bytes", "sha256"} and type(p["bytes"]) is int
             and p["bytes"] == size and isinstance(p["sha256"], str) and HEX.fullmatch(p["sha256"]),
             "Invalid part length or checksum")
    return m


@contextmanager
def temporary(directory):
    """A distinct incomplete file per writer. Only a finished verification can promote it."""
    f = NamedTemporaryFile(dir=directory, prefix=".partial-", delete=False)
    try:
        with f:
            yield f
    finally:
        Path(f.name).unlink(missing_ok=True)


def child(parent, name):
    p = parent / name
    need(p.resolve().parent == parent.resolve() and not p.is_symlink(), "Unexpected linked output path")
    return p


def directory(parent, name):
    p = child(parent, name)
    p.mkdir(exist_ok=True)
    return p


def hash_file(p):
    h = hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda: f.read(BLOCK), b""):
            h.update(b)
    return h.hexdigest()


def matches(p, n, sha):
    return p.is_file() and p.stat().st_size == n and hash_file(p) == sha


def part_copy(source, target, limit, whole=None):
    h = hashlib.sha256()
    count = 0
    while count < limit:
        b = source.read(min(BLOCK, limit - count))
        if not b:
            break
        h.update(b)
        if whole is not None:
            whole.update(b)
        target.write(b)
        count += len(b)
    return {"sha256": h.hexdigest(), "bytes": count}


def kit_revision(path):
    with ZipFile(path) as z:
        need(z.getinfo("MANIFEST.json").file_size <= 16 * MIB, "Package build manifest is too large")
        receipt = json.loads(z.read("MANIFEST.json"))
        revision = receipt.get("private_source_revision")
        need(receipt.get("schema") == "loadwise-submission-kit/1" and isinstance(revision, str)
             and re.fullmatch("[0-9a-f]{40}", revision) and z.comment == revision.encode(),
             "Expected a LoadWise team ZIP from scripts/package_submission.py")
        return revision


def pack(kit, destination, version=None, part_mib=1024, progress=print):
    need(1 <= part_mib <= 1024, "Use a part size from 1 to 1024 MiB")
    kit, dest = Path(kit), Path(destination).resolve()
    revision = kit_revision(kit)
    limit = part_mib * MIB
    dest.mkdir(parents=True, exist_ok=True)
    parts_dir = directory(dest, "parts")
    h = hashlib.sha256()
    parts = []
    with kit.open("rb") as source:
        total = os.fstat(source.fileno()).st_size
        for position in range(0, total, limit):
            expected = min(limit, total - position)
            with temporary(parts_dir) as f:
                result = part_copy(source, f, expected, h)
                need(result["bytes"] == expected, "ZIP length changed during packing")
                f.close()
                final = child(parts_dir, result["sha256"] + ".part")
                if not matches(final, result["bytes"], result["sha256"]):
                    os.replace(f.name, final)
            parts.append(result)
            progress(f"Packed {position+result['bytes']:,} / {total:,} bytes")
        need(not source.read(1), "ZIP length changed during packing")
    manifest = validate(dict(schema=SCHEMA, version=version or kit.stem, file=kit.name, source_revision=revision,
                             bytes=total, sha256=h.hexdigest(), part_bytes=limit, parts=parts))
    encoded = (json.dumps(manifest, indent=2) + "\n").encode()
    need(len(encoded) <= MAX_MANIFEST, "Manifest is too large. Select a larger part size")
    with temporary(dest) as f:
        f.write(encoded)
        f.close()
        os.replace(f.name, child(dest, "kit.json"))
    return manifest


class Source:
    def __init__(self, location):
        self.url = None
        self.file = None
        if re.match(r"^[A-Za-z][A-Za-z0-9+.-]*://",location):
            p = urlsplit(location)
            need(p.scheme in ("http","https") and p.hostname and not p.username and not p.password
                 and not p.fragment,"Use a local manifest path or an HTTP(S) URL without embedded credentials")
            self.url = location
        else:
            self.file = Path(location).resolve()

    @contextmanager
    def open(self, digest=None):
        # All part names come from validated hexadecimal checksums in a fixed directory.
        if self.url is None:
            path = self.file if digest is None else child(child(self.file.parent, "parts"), digest + ".part")
            with path.open("rb") as f:
                yield f
        else:
            url = self.url if digest is None else urljoin(self.url, "parts/" + digest + ".part")
            try:
                with urlopen(Request(url, headers={"Accept-Encoding": "identity"}), timeout=45) as response:
                    need(response.status == 200, "Server did not return the complete object")
                    yield response
            except HTTPError as exc:
                raise KitError(f"Server returned HTTP {exc.code}. Resume by running fetch again.") from None
            except (URLError, OSError, EOFError, HTTPException):
                raise KitError("Transfer interrupted. Run fetch again to reuse verified parts.") from None


def fetch(location, output, manifest_sha256=None, progress=print):
    source = Source(str(location))
    with source.open() as f:
        raw = f.read(MAX_MANIFEST + 1)
    need(len(raw) <= MAX_MANIFEST, "Manifest exceeds 4 MiB")
    if manifest_sha256 is not None:
        need(hashlib.sha256(raw).hexdigest() == manifest_sha256, "Manifest checksum differs from trusted digest")
    m = validate(json.loads(raw))
    dest = Path(output).resolve()
    dest.mkdir(parents=True, exist_ok=True)
    target = child(dest, m["file"])
    if matches(target, m["bytes"], m["sha256"]):
        need(kit_revision(target) == m["source_revision"], "Kit source revision differs from manifest")
        progress("Complete ZIP already verified")
        return dict(downloaded_parts=0, cached_parts=0, already_complete=True, file=str(target), sha256=m["sha256"])
    cache = directory(dest, ".loadwise-parts")
    downloaded = reused = 0
    for i, p in enumerate(m["parts"], 1):
        digest, n = p["sha256"], p["bytes"]
        final = child(cache, digest + ".part")
        if matches(final, n, digest):
            reused += 1
            progress(f"Reused part {i}/{len(m['parts'])}")
            continue
        with temporary(cache) as f:
            with source.open(digest) as src:
                actual = part_copy(src, f, n)
                need(not src.read(1) and actual == p, f"Part {i} incomplete or damaged. Resume with fetch.")
            f.close()
            os.replace(f.name, final)
        downloaded += 1
        progress(f"Verified part {i}/{len(m['parts'])} ({n:,} bytes)")
    # A concurrent fetch may share the immutable cache. Recheck the assembled bytes before publishing the ZIP.
    whole = hashlib.sha256()
    with temporary(dest) as f:
        for p in m["parts"]:
            with child(cache, p["sha256"] + ".part").open("rb") as src:
                actual = part_copy(src, f, p["bytes"], whole)
                need(actual == p and not src.read(1), "Cached part changed during assembly. Resume with fetch.")
        need(f.tell() == m["bytes"] and whole.hexdigest() == m["sha256"], "Assembled ZIP checksum mismatch")
        f.close()
        need(kit_revision(f.name) == m["source_revision"], "Kit source revision differs from manifest")
        os.replace(f.name, target)
    return dict(downloaded_parts=downloaded, cached_parts=reused, already_complete=False,
                file=str(target), sha256=m["sha256"])


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)
    p = commands.add_parser("pack", help="Split a verified team ZIP for a versioned directory")
    p.add_argument("zip", type=Path)
    p.add_argument("directory", type=Path)
    p.add_argument("--version")
    p.add_argument("--part-mib", type=int, default=1024)
    g = commands.add_parser("fetch", help="Resume from a local kit.json path or HTTP(S) link")
    g.add_argument("manifest")
    g.add_argument("directory", type=Path)
    g.add_argument("--manifest-sha256", help="Check a trusted, separately provided manifest digest")
    a = cli.parse_args()
    try:
        if a.command == "pack":
            m = pack(a.zip, a.directory, a.version, a.part_mib)
            print(f"{len(m['parts'])} parts. kit.json SHA-256 {hash_file(a.directory/'kit.json')}")
        else:
            r = fetch(a.manifest, a.directory, a.manifest_sha256)
            print(f"Verified {Path(r['file']).name}  {r['sha256']}")
    except (KitError, OSError, BadZipFile, KeyError, json.JSONDecodeError) as exc:
        # Local filesystem failures may contain private paths. A remote request URL is never printed.
        cli.exit(1, f"{exc}\n" if isinstance(exc,KitError) else f"Kit operation failed ({type(exc).__name__}).\n")


if __name__ == "__main__":
    main()
