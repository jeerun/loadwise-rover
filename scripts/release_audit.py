"""Inventory a release checkout and reachable Git history. Never print matched text."""
import argparse
import collections
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
LIMIT = 10 * 1024**2  # Review threshold for this project's compact assets.
KEYS = {
    "private-key-block": rb"-----BEGIN (?:OPENSSH |EC |RSA |DSA |ENCRYPTED )?PRIVATE KEY-----",
    "credential-token": rb"\b(?:gh[pousr]_[A-Za-z0-9]{35,}|github_pat_[A-Za-z0-9_]{40,}|glpat-[A-Za-z0-9_-]{16,}|AKIA[A-Z0-9]{16}|ASIA[A-Z0-9]{16}|xox[baprs]-[A-Za-z0-9-]{14,}|AIza[A-Za-z0-9_-]{35}|sk-(?:proj-)?[A-Za-z0-9_-]{32,})\b",
    "assigned-secret": rb"""(?im)\b(?:password|passwd|client_secret|refresh_token|api_key|access_token|authorization)["']?\s*[:=]\s*["'](?:bearer |basic )?[A-Za-z0-9+/=_-]{12,}["']""",
    "embedded-url-login": rb"(?i)\b(?:https?|ssh|ftp)://[A-Za-z0-9_+.%~-]+:[^\s/@]{4,96}@",
    "authorization-header": rb"(?i)\bauthorization:\s*(?:bearer|basic)\s+[A-Za-z0-9+/=_.-]{18,}",
    "structured-license-key": rb"(?im)^(?:SERVER\s+\S+\s+[0-9A-Fa-f]{12}|(?:FEATURE|INCREMENT)\s+\S+\s+(?:qnx|qnxld)[^\r\n]+)",
    "personal-registration-field": rb"(?im)^(?:registration confirmation number|date of birth|billing address|cardholder name)\s*[:=]",
    "user-home-path": rb"""(?i)(?:[a-z]:[/\\]{1,2}Users[/\\]{1,2}|/(?:home|Users)/)[a-z0-9][a-z0-9_.-]{0,63}(?:[/\\]|["'\s])""",
    "ssh-public-material": rb"\b(?:ssh-ed25519|ssh-rsa|ecdsa-sha2-nistp256)\s+AAAA[A-Za-z0-9+/]{32,}",
    "email-address": rb"\b[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9.-]+\.[A-Za-z]{2,20}\b",
}
PATTERNS = {k: re.compile(v) for k,v in KEYS.items()}
BINARY_SUFFIXES = set("exe dll pdb lib so dylib a o obj elf ifs vdi vmdk vhd vhdx iso qcow qcow2 img qpk qpkg qpr qnx cso dmg msi deb rpm".split())
ASSET_SUFFIXES = set("mp4 mov avi mkv wav mp3 zip 7z rar tar bz2 xz pdf doc docx xls xlsx ppt pptx pfx p12 pem key lic".split())


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def names(*args):
    return {os.fsdecode(n) for n in git("ls-files","-z",*args).split(b"\0") if n}


def sumhash(data):
    return hashlib.sha256(data).hexdigest()


def png_data(data):
    # Text/Exif metadata can contain an author or home path independently of pixels.
    pos = 8
    while pos + 12 <= len(data):
        n = int.from_bytes(data[pos:pos+4], "big")
        kind = data[pos+4:pos+8]
        if kind in (b"eXIf", b"tEXt", b"zTXt", b"iTXt"):
            return True
        pos += 12 + n
    return False


class Audit:
    def __init__(self):
        self.inventory = collections.Counter()
        self.largest = 0
        self.flags = collections.defaultdict(list)
        self.cache = {}

    def scan(self, data):
        hits = set()
        if data.startswith(b"\x1f\x8b"):
            try:
                import io
                with gzip.GzipFile(fileobj=io.BytesIO(data)) as zipped:
                    body = zipped.read(32 * 1024**2 + 1)
                if len(body) > 32 * 1024**2:
                    hits.add("expansion-exceeds-32-MiB")
                else:
                    hits.update(self.scan(body))
            except (OSError, EOFError):
                hits.add("unreadable-gzip")
        elif data.startswith(b"\x89PNG\r\n\x1a\n"):
            if png_data(data):
                hits.add("image-metadata-review")
        elif data.startswith((b"MZ",b"\x7fELF",b"PK\x03\x04",b"\xd0\xcf\x11\xe0",b"%PDF-",b"QNXQVM")):
            hits.add("executable-archive-or-document-magic")
        else:
            if data.startswith((b"\xff\xfe",b"\xfe\xff")):
                data = data.decode("utf-16", errors="replace").encode()
            if b"\0" in data[:8192]:
                hits.add("unclassified-binary")
            else:
                for category, pattern in PATTERNS.items():
                    if category == "email-address":
                        for match in pattern.finditer(data):
                            value = match.group().lower()
                            hits.add("ssh-algorithm-identifier" if value.endswith(b"@openssh.com")
                                     and value.startswith((b"hmac-",b"chacha20-",b"curve25519-")) else category)
                    elif pattern.search(data):
                        hits.add(category)
                if data.startswith(b"version https://git-lfs.github.com/spec/v1"):
                    hits.add("external-lfs-pointer")
        return hits

    def file(self, name, data):
        self.inventory["files"] += 1
        self.inventory["bytes"] += len(data)
        self.largest = max(self.largest,len(data))
        ext = Path(name).suffix.lower().lstrip(".")
        if data.startswith(b"\x89PNG\r\n\x1a\n"):
            self.inventory["png_files"] += 1
        if data.startswith(b"\x1f\x8b"):
            self.inventory["gzip_files"] += 1
        digest = sumhash(data)
        if digest not in self.cache:
            self.cache[digest] = self.scan(data)
        hits = set(self.cache[digest])
        if ext in BINARY_SUFFIXES:
            hits.add("redistributable-binary-or-image-name")
        if ext in ASSET_SUFFIXES:
            hits.add("asset-key-or-document-name")
        if Path(name).name.lower() in (".env",".netrc","credentials","known_hosts","id_rsa","id_ed25519","authorized_keys"):
            hits.add("credential-filename")
        if len(data) > LIMIT:
            hits.add("over-10-MiB")
        for hit in hits:
            self.flags[hit].append(name)

    def result(self,paths):
        result = dict(self.inventory)
        result.update(largest_bytes=self.largest, findings={k:len(v) for k,v in sorted(self.flags.items())})
        if paths:
            result["finding_paths"] = {k:sorted(v) for k,v in sorted(self.flags.items())}
        return result


def current(paths):
    tracked = names("--cached")
    others = names("--others","--exclude-standard")
    audit = Audit()
    missing = symlinks = 0
    for name in sorted(tracked|others):
        path = ROOT/name
        if path.is_symlink() or not path.resolve().is_relative_to(ROOT):
            symlinks += 1
            continue
        if not path.is_file():
            missing += 1
            continue
        audit.file(name,path.read_bytes())
    return dict(tracked=len(tracked), nonignored_new=len(others), missing=missing,
                skipped_symlinks=symlinks, **audit.result(paths))


def history(paths):
    objects = {oid.decode():os.fsdecode(name) for line in git("rev-list","--objects","--all").splitlines()
               for oid,_,name in [line.partition(b" ")]}
    sizes = subprocess.run(["git","cat-file","--batch-check=%(objectname) %(objecttype) %(objectsize)"],
                           input=("\n".join(objects)+"\n").encode(),capture_output=True,cwd=ROOT,check=True).stdout
    object_types = {line.split()[0].decode():line.split()[1] for line in sizes.splitlines()}
    audit = Audit()
    message_hits = collections.Counter()
    with subprocess.Popen(["git","cat-file","--batch"],cwd=ROOT,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as child:
        for oid, objtype in object_types.items():
            if objtype not in (b"blob",b"commit",b"tag"):
                continue
            child.stdin.write(oid.encode()+b"\n")
            child.stdin.flush()
            info = child.stdout.readline().split()
            if info[:2] != [oid.encode(),objtype]:
                raise RuntimeError("Unable to read a reachable Git blob")
            data = child.stdout.read(int(info[2]))
            if objtype == b"blob":
                audit.file(objects[oid],data)
            else:
                message_hits.update(audit.scan(data.partition(b"\n\n")[2]))
            if child.stdout.read(1) != b"\n":
                raise RuntimeError("Invalid Git batch framing")
        child.stdin.close()
    refs = git("for-each-ref","--format=%(refname)").splitlines()
    def personal_candidates(contact):
        return not (contact.endswith((b"@users.noreply.github.com", b".invalid", b".local", b"@localhost",
                                     b"@example.com", b"@example.org")) or contact in
                    {b"noreply@github.com", b"web-flow@github.com"})
    sources = git("log","--all","--format=%ae%x00%ce").splitlines()
    pairs = [[c.lower() for c in pair.split(b"\x00")] for pair in sources]
    contacts = {c for pair in pairs for c in pair if personal_candidates(c)}
    flagged = sum(any(personal_candidates(c) for c in pair) for pair in pairs)
    return dict(refs=len(refs), commits=len(sources), commit_or_tag_message_findings=message_hits,
                distinct_git_contact_strings_for_owner_review=len(contacts),
                commits_with_contact_for_review=flagged, **audit.result(paths))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--paths",action="store_true",help="Include paths for review without matching lines or values")
    args = parser.parse_args()
    print(json.dumps(dict(head=git("rev-parse","HEAD").decode().strip(),
                          working_tree=current(args.paths),reachable_blobs=history(args.paths)),
                     indent=2, ensure_ascii=True))


if __name__ == "__main__":
    main()
