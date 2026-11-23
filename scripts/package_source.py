"""Export a committed, history-free source candidate and verify its archived run receipts."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile


ROOT = Path(__file__).resolve().parents[1]


def package(destination):
    destination = destination.resolve()
    if destination.suffix.lower() != ".zip":
        raise ValueError("Choose a new .zip file")
    if not destination.parent.is_dir():
        raise ValueError("Create the output directory first")
    revision = subprocess.check_output(["git", "rev-parse", "--verify", "HEAD"], cwd=ROOT, text=True).strip()
    with tempfile.TemporaryDirectory(prefix="loadwise-source-review-") as scratch:
        scratch = Path(scratch)
        archive = scratch / "source.zip"
        subprocess.run(["git", "archive", "--format=zip", "--prefix=loadwise-rover/",
                        "--output", str(archive), revision], cwd=ROOT, check=True)
        with zipfile.ZipFile(archive) as zipped:
            if zipped.testzip() is not None or zipped.comment.decode("ascii") != revision:
                raise ValueError("Archive checksum or declared source revision is invalid")
            entries = [p for p in zipped.namelist() if not p.endswith("/")]
            if any(not p.startswith("loadwise-rover/") or ".git" in Path(p).parts
                   or ".." in Path(p).parts for p in entries):
                raise ValueError("Unexpected source archive path")
            zipped.extractall(scratch)
        extracted = scratch / "loadwise-rover"
        subprocess.run([sys.executable, "-I", "scripts/check_demo.py"], cwd=extracted, check=True)
        data = archive.read_bytes()
        with destination.open("xb") as target:
            target.write(data)
    return {"source_commit": revision, "filename": destination.name, "files": len(entries),
            "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(),
            "extracted_native_receipts_verified": True}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new local ZIP path")
    try:
        print(json.dumps(package(parser.parse_args().output), indent=2))
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(str(error))
