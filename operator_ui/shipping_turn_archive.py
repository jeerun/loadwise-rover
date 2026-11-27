"""Build and audit the portable contact and actuation downloads for the loaded turn."""
import argparse
import base64
from collections import Counter, defaultdict
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import re
import struct
import tarfile
import tempfile


STUDY = "results/endurance-v2/shipping-loaded-turn"
CASES = (
    "direct-high-fine", "direct-high", "direct-low-fine", "direct-low", "native-high", "native-low",
    "recheck-20261127/direct-high-fine", "recheck-20261127/direct-high", "recheck-20261127/direct-low",
)
FILENAMES = {"contacts": "contact-packets.json.gz", "actuation": "actuation.json.gz"}
ENCODINGS = {"contacts": "packet-byte-columns/1", "actuation": "json"}
LIMIT = 32 * 1024 * 1024


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def source_paths(kind):
    return [f"{STUDY}/{case}/{FILENAMES[kind]}" for case in CASES]


def check_manifest(manifest, kind):
    require(kind in FILENAMES and manifest["kind"] == kind and
            manifest["schema"] == "loadwise-turn-source-archive/1", "Unknown loaded-turn archive")
    rows = manifest["trials"]
    require(isinstance(rows, list) and len(rows) == len(CASES) and
            {row["source"] for row in rows} == set(source_paths(kind)) and
            len({row["run_id"] for row in rows}) == len(rows), "Missing or repeated trial")
    for row in rows:
        require(re.fullmatch(r"loaded-turn-[0-9a-f]{16}", row["run_id"]) and
                all(re.fullmatch(r"[0-9a-f]{64}", row[k]) for k in ("json_sha256","original_gzip_sha256")) and
                all(type(row[k]) is int and 0 < row[k] <= LIMIT for k in ("json_bytes","original_gzip_bytes")),
                "Invalid trial identity or source length")
        require(row["member"] == "data/" + row["json_sha256"] and row["encoding"] == ENCODINGS[kind],
                "Unexpected packed source address or encoding")
    return rows


def encode_packets(raw):
    # Group equal-length byte strings so ordinary XZ can compress corresponding
    # fields across publications. The lengths preserve every original position.
    lengths = []
    groups = defaultdict(bytearray)
    for encoded in json.loads(raw):
        packet = base64.b64decode(encoded, validate=True)
        lengths.append(len(packet))
        groups[len(packet)].extend(packet)
    blocks = [struct.pack("<I", len(lengths)), struct.pack(f"<{len(lengths)}I", *lengths)]
    for width, block in sorted(groups.items()):
        blocks.extend(block[index::width] for index in range(width))
    return b"".join(blocks)


def decode_packets(packed):
    require(4 <= len(packed) <= LIMIT, "Invalid packet stream length")
    count = struct.unpack_from("<I", packed)[0]
    require(0 < count <= 200000 and 4+count*4 <= len(packed), "Invalid packet count")
    lengths = struct.unpack_from(f"<{count}I", packed, 4)
    pos = 4 + count*4
    require(all(0 < n <= 131072 for n in lengths) and sum(lengths) == len(packed)-pos,
            "Packet lengths differ from recorded bytes")
    groups = {}
    for width, rows in sorted(Counter(lengths).items()):
        size = width * rows
        block = memoryview(packed)[pos:pos+size]
        flat = bytearray(size)
        for index in range(width):
            flat[index::width] = block[index*rows:(index+1)*rows]
        view = memoryview(flat)
        groups[width] = iter([view[i:i+width] for i in range(0, size, width)])
        pos += size
    packets = [base64.b64encode(next(groups[w])).decode("ascii") for w in lengths]
    return json.dumps(packets, separators=(",",":")).encode("ascii")


def restored(row, packed):
    require(len(packed) <= LIMIT, "Unexpected packed member size")
    raw = decode_packets(packed) if row["encoding"] == ENCODINGS["contacts"] else packed
    require(len(raw) == row["json_bytes"] and sha(raw) == row["json_sha256"], "Decoded JSON hash mismatch")
    return raw


def source_record(root, kind, source):
    original = (root/source).read_bytes()
    trial = json.loads((root/source).with_name("trial.json").read_bytes())
    digest = sha(original)
    require(digest == trial["files"][FILENAMES[kind]], "Source differs from registered trial: " + source)
    raw = gzip.decompress(original)
    body_hash = sha(raw)
    return dict(run_id=trial["run_id"], source=source, original_gzip_sha256=digest,
                original_gzip_bytes=len(original), json_sha256=body_hash, json_bytes=len(raw),
                member="data/"+body_hash, encoding=ENCODINGS[kind]), raw


def script_bytes():
    # Ship the same decoder that verified the evidence. Normalize checkout line endings.
    return Path(__file__).read_text(encoding="utf-8").encode("utf-8")


def instructions(kind):
    return (f"Shipping F loaded turn / {kind}\n\n"
            f"Extract {kind}.tar.xz, then run from the extraction directory:\n"
            f"  python {kind}/unpack.py restored\n\n"
            "Python 3.9 or later is sufficient. Each trial is restored under its original project "
            "directory inside restored/, with its original JSON filename minus .gz. The decoder checks "
            "the exact JSON bytes and their SHA-256. manifest.json records the separate SHA-256 of "
            "each original gzip file in the source repository and submission kit.\n").encode()


def add(archive, name, data):
    info = tarfile.TarInfo(name)
    info.size = len(data)
    info.mode = 0o644
    archive.addfile(info, io.BytesIO(data))


def build(root, kind, output):
    records = []
    stored = set()
    with tarfile.open(output, "w:xz", preset=7) as archive:
        for source in source_paths(kind):
            row, raw = source_record(root, kind, source)
            records.append(row)
            if row["member"] in stored:
                continue
            data = encode_packets(raw) if kind == "contacts" else raw
            add(archive, kind+"/"+row["member"], data)
            stored.add(row["member"])
        manifest = {"schema":"loadwise-turn-source-archive/1", "kind":kind, "trials":records}
        check_manifest(manifest,kind)
        add(archive, kind+"/manifest.json", (json.dumps(manifest, indent=2)+"\n").encode())
        add(archive, kind+"/README.txt", instructions(kind))
        add(archive, kind+"/unpack.py", script_bytes())


def check(root, kind, path, inspect_text=None):
    # Validate structural and content identity across XZ implementations. Never
    # extract archive-controlled names to the filesystem during verification.
    files = {}
    with tarfile.open(path, "r|xz") as archive:
        for info in archive:
            require(info.isfile() and info.name.startswith(kind+"/") and 0 < info.size <= LIMIT and
                    len(files) < len(CASES)+3, "Unexpected source archive member")
            key = info.name[len(kind)+1:]
            require(key not in files and (key in ("manifest.json","README.txt","unpack.py") or
                    re.fullmatch(r"data/[0-9a-f]{64}",key)), "Invalid source archive member name")
            files[key] = archive.extractfile(info).read()
    require(files.pop("README.txt") == instructions(kind) and files.pop("unpack.py") == script_bytes(),
            "Bundled restoration source or instructions differ")
    rows = check_manifest(json.loads(files.pop("manifest.json")),kind)
    require(set(files) == {row["member"] for row in rows}, "Changed source file inventory")
    inspected = set()
    for row in rows:
        expected, raw = source_record(root, kind, row["source"])
        decoded = restored(row, files[row["member"]])
        require(row == expected and decoded == raw, "Restored trial differs: " + row["source"])
        if inspect_text is not None and row["member"] not in inspected:
            inspect_text(decoded)
            inspected.add(row["member"])
    print(f"{kind}: {len(rows)} trial identities, {len(files)} unique streams, {path.stat().st_size:,} bytes")


def unpack(out):
    here = Path(__file__).resolve().parent
    manifest = json.loads((here/"manifest.json").read_bytes())
    rows = check_manifest(manifest, here.name)
    out.mkdir(parents=True,exist_ok=True)
    out = out.resolve()
    for row in rows:
        src = (here/row["member"]).resolve()
        require(src.is_relative_to(here) and src.stat().st_size <= LIMIT, "Invalid data member")
        data = restored(row,src.read_bytes())
        target = (out/row["source"].removesuffix(".gz")).resolve()
        require(target.is_relative_to(out), "Invalid output address")
        target.parent.mkdir(parents=True,exist_ok=True)
        if target.exists():
            require(target.is_file() and target.stat().st_size == len(data) and target.read_bytes() == data,
                    "Existing output differs: "+str(target))
        else:
            with target.open("xb") as f:
                f.write(data)
        print(row["run_id"], row["json_sha256"],target)


def check_archives(inspect_text=None, *, directory=None):
    root = Path(__file__).resolve().parents[1]
    out = Path(directory) if directory is not None else root/"results/endurance-review/shipping-loaded-turn/downloads"
    for kind in FILENAMES:
        check(root,kind,out/(kind+".tar.xz"),inspect_text)
    require(sum((out/(kind+".tar.xz")).stat().st_size for kind in FILENAMES)<=26*1024**2,
            "Turn source downloads exceed release budget")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    if Path(__file__).name == "unpack.py":
        parser.add_argument("output",type=Path)
        unpack(parser.parse_args().output)
        return
    parser.add_argument("--check",action="store_true",help="Compare each decoded trial with the original registered gzip")
    parser.add_argument("--out",type=Path,help="Archive directory")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    out = args.out or root/"results/endurance-review/shipping-loaded-turn/downloads"
    if args.check:
        check_archives(directory=out)
    else:
        out.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=out) as scratch:
            fresh = Path(scratch)
            for kind in FILENAMES:
                file = fresh/(kind+".tar.xz")
                build(root,kind,file)
                check(root,kind,file)
            require(sum(f.stat().st_size for f in fresh.iterdir())<=26*1024**2,"Turn source downloads exceed release budget")
            for file in fresh.iterdir():
                os.replace(file,out/file.name)


if __name__ == "__main__":
    main()
