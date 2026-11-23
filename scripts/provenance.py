"""Match source text bytes to the repository's LF checkout convention."""
import hashlib
from pathlib import Path


def source_sha256(path):
    return hashlib.sha256(Path(path).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
