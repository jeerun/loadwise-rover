"""Verify the public LWFC source edition and recover exact historical inputs when requested."""
import argparse
from functools import lru_cache
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
REVISION = "771cd639ad1892e14f8543e05796bdc65160f06c"
MANIFEST = "results/lwfc/public/evidence-index.json"
INDEX_SHA256 = "824a0bd816c87ced745ae1116e9a169442a60568015f307d3610d0334efbc173"
PLAN = "results/lwfc/plan.json"
DESIGN = "runtime/lwfc/README.md"
EDITOR = "scripts/capture_lwfc_edit.py"
PAGE = "submission/Factory-Control.html"
PAGE_SHA256 = "f65e918693de80b5614ffb4a1d88eab3937b021889e499bd2cac497e8ed1170d"
FILM = "results/lwfc/film/"
RECEIPT = "submission/LoadWise-Factory-Control.json"
RECEIPT_SHA256 = "2bcf7f3d71d141c2211ea37086f6078e5d63a5c4e4acfdcf8fd11818aee02481"
CHECKER = "scripts/check_lwfc_film.py"
CHECKER_SHA256 = "8390eb525ad8c4accfff5025706ad9bdc3a9276be671e8901a2fbebfabdb3006"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def parse_index(raw):
    if sha(raw) != INDEX_SHA256:
        raise ValueError("The LWFC public evidence index differs from its pinned release digest")
    index = json.loads(raw)
    if index["source_revision"] != REVISION or len(index["files"]) != 17:
        raise ValueError("Unexpected LWFC evidence edition")
    return index


def evidence_index(root=ROOT):
    return parse_index((Path(root) / MANIFEST).read_bytes())


def film_receipt(root):
    raw = (Path(root) / RECEIPT).read_bytes()
    if sha(raw) != RECEIPT_SHA256:
        raise ValueError("The original film receipt differs from its release digest")
    return json.loads(raw)


def canonical(path, raw):
    # Program receipts explicitly bind SHA-256 after LF normalisation. Recorded JSON is byte-exact.
    return raw.replace(b"\r\n", b"\n") if path == EDITOR else raw


def require_public(index, name, data):
    if sha(canonical(name, data)) != index["files"][name]["public_sha256"]:
        raise ValueError(f"Changed public LWFC evidence: {name}")


def original_bytes(root, path, archive=None):
    index = evidence_index(root)
    expected = CHECKER_SHA256 if path == CHECKER else index["files"][path]["original_sha256"]
    if archive is None:
        try:
            result = subprocess.run(["git", "-C", str(root), "show", f"{REVISION}:{path}"],
                                    capture_output=True, check=True)
        except (OSError, subprocess.CalledProcessError) as error:
            raise ValueError(f"Exact original needs repository object {REVISION} or its source ZIP: {path}") from error
        data = result.stdout
    else:
        def read_member(z):
            names = [n for n in z.namelist() if n == path or n.endswith("/" + path)]
            if len(names) != 1:
                raise ValueError(f"Expected one original archive member for {path}, found {len(names)}")
            return z.read(names[0])
        if isinstance(archive, zipfile.ZipFile):
            data = read_member(archive)
        else:
            with zipfile.ZipFile(archive) as z:
                data = read_member(z)
    if sha(data) != expected:
        raise ValueError(f"Wrong original bytes at {REVISION}: {path}")
    return data


def filmed_page(raw, index, expected=PAGE_SHA256):
    """Only two source-document digests differ. Authenticate the entire historical HTML against its take record."""
    if sha(raw) == expected:
        return raw
    for path in (PLAN, DESIGN):
        row = index["files"][path]
        current, original = (row[key].encode("ascii") for key in ("public_sha256", "original_sha256"))
        if raw.count(current) != 2:
            raise ValueError(f"Missing two copies of the source SHA in {PAGE}: {path}")
        raw = raw.replace(current, original)
    if sha(raw) != expected:
        raise ValueError(f"The reconstructed filmed version of {PAGE} differs from the take plan")
    return raw


def capture_pattern(root=ROOT, archive=None):
    source = FILM + "screen/T01-identity.json"
    data = original_bytes(root, source, archive)
    pattern = json.loads(data)["guard"]["pattern"]
    if sha(pattern.encode()) != "f3cf494087f4708abb98c9dc87b29f14e700902a35dfe85b0fe9a3a9fad226c5":
        raise ValueError("The historical recording vocabulary has changed")
    return pattern


class CaptureGuard:
    """New acquisitions require the authentic filtered vocabulary. Offline record readers need no vocabulary."""
    @lru_cache(maxsize=1)
    def compiled(self):
        return re.compile(capture_pattern(archive=os.environ.get("LWFC_ORIGINAL_ZIP")))

    def search(self, text):
        return self.compiled().search(text)


def historical_editor(root, arguments, archive=None, independent=False):
    """Execute the original registered editor with its original source bytes against today's footage and raw data."""
    root = Path(root).resolve()
    index = evidence_index(root)
    for path in index["files"]:
        require_public(index, path, (root / path).read_bytes())
    film = film_receipt(root)
    files = {name for figure in film["figure_table"] for name in figure["sources"]}
    files.update(film["imports"])
    files.update({EDITOR, PAGE, RECEIPT, "submission/" + film["film"], "submission/" + film["captions"]})
    files.update({cut["reference"]["file"] for cut in film["cuts"]})
    files.update({out["file"] for cut in film["cuts"] for out in cut["takes"]})
    files.update(film[key] for key in ("figures", "takes_plan"))
    files.add(film["preview"]["path"])
    files.update(index["files"])
    files.add("results/scout-boot/no-policy/guest.txt.gz")
    if independent:
        for directory in (FILM, "results/lwfc/shift-a-20261201t124203z",
                          "results/lwfc/shift-f-traffic-kill-20261201t130124z",
                          "results/lwfc/shift-f-forged-20261201t131342z"):
            files.update(p.relative_to(root).as_posix() for p in (root / directory).rglob("*") if p.is_file())
        files.update(p.relative_to(root).as_posix() for p in (root / "runtime/lwfc").glob("*.cpp"))
        files.update({CHECKER, "operator_ui/check_factory_control.mjs", "results/lwfc/shift-f.json"})
    for folder in (root / "results/lwfc").glob("*/run.json"):
        files.add(folder.relative_to(root).as_posix())
        check = folder.with_name("check.json")
        if check.is_file():
            files.add(check.relative_to(root).as_posix())
    with tempfile.TemporaryDirectory(prefix="lwfc-original-") as temporary:
        # Immutable source overlay for a read-only --check. No checkout or archived evidence is edited.
        target = Path(temporary)
        for name in sorted(files):
            if Path(name).is_absolute() or ".." in Path(name).parts:
                raise ValueError(f"Unexpected film input path: {name}")
            dest = target / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            if name in index["files"] or name == CHECKER:
                dest.write_bytes(original_bytes(root, name, archive))
            elif name == PAGE:
                dest.write_bytes(filmed_page((root / PAGE).read_bytes(), index))
            else:
                try:
                    os.link(root / name, dest)
                except OSError:
                    shutil.copyfile(root / name, dest)
        env = os.environ.copy()
        env.update(PYTHONDONTWRITEBYTECODE="1", PYTHONPATH=os.pathsep.join([str(root), env.get("PYTHONPATH", "")]))
        subprocess.run([sys.executable, str(target / EDITOR), "--check", *arguments], cwd=target, env=env, check=True)
        if independent:
            subprocess.run([sys.executable, str(target / CHECKER), "--check", "--negative"], cwd=target, env=env, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group(required=True)
    actions.add_argument("--capture-pattern", action="store_true")
    actions.add_argument("--filmed-page", action="store_true")
    parser.add_argument("--original-zip", default=os.environ.get("LWFC_ORIGINAL_ZIP"))
    args = parser.parse_args()
    if args.filmed_page:
        sys.stdout.buffer.write(filmed_page((ROOT / PAGE).read_bytes(), evidence_index(ROOT)))
    else:
        print(capture_pattern(archive=args.original_zip))


if __name__ == "__main__":
    main()
