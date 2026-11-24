"""Validate retained experiment source and mission records without Git, Gazebo or QNX."""
import gzip
import hashlib
import json
import re

from scripts.recorded_source import ARCHIVE, CROSSING_PATHS, ROOT, snapshot_path, source_matches


def verify():
    index = json.loads((ARCHIVE / "index.json").read_bytes())
    if index["schema"] != "loadwise-crossing-source-history/1":
        raise ValueError("Unknown crossing archive format")
    expected_files = set()
    for version in index["versions"]:
        name, digest = version["path"], version["sha256_lf"]
        snapshot = snapshot_path(name, digest)
        if snapshot is None or snapshot in expected_files or not re.fullmatch("[0-9a-f]{40}", version["commit"]):
            raise ValueError(f"Invalid source index entry for {name}")
        data = gzip.decompress(snapshot.read_bytes())
        git_header = b"blob " + str(len(data)).encode("ascii") + b"\0"
        if hashlib.sha256(data).hexdigest() != digest or hashlib.sha1(git_header + data).hexdigest() != version["git_blob"]:
            raise ValueError(f"Historical blob differs for {name} at {version['commit']}")
        expected_files.add(snapshot)
    if expected_files != set(ARCHIVE.glob("*.gz")):
        raise ValueError("Historical source index and files differ")
    frozen = index["mission_sha256_lf"]
    seen = set()
    bound = 0
    for path in (ROOT / "results").rglob("mission.json"):
        data = path.read_bytes()
        hashes = json.loads(data).get("source_sha256_lf", {})
        names = hashes.keys() & set(CROSSING_PATHS)
        if not names:
            continue
        relative = path.relative_to(ROOT).as_posix()
        if relative in frozen and hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest() != frozen[relative]:
            raise ValueError(f"Retained mission bytes differ: {relative}")
        for name in names:
            if not source_matches(ROOT / name, hashes[name]):
                raise ValueError(f"Missing or changed source for {relative}: {name}")
        bound += len(names)
        seen.add(relative)
    if not frozen or frozen.keys() - seen:
        raise ValueError("Missing historical crossing mission or source declaration")
    print(f"{len(seen)} missions, {bound} path/digest pairs, {len(expected_files)} archived Git blobs verified")


if __name__ == "__main__":
    verify()
