"""Rebuild or verify the small browser bundle for the paired factory cameras."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
SOURCES = tuple("operator_ui/static/paired_" + part + ".js" for part in ("scene", "materials", "tracking"))
OUTPUT = "operator_ui/static/paired-optics.min.js"
PUBLIC = "submission/paired-optics.min.js"
RECEIPT = ROOT / "operator_ui/static/paired-optics-build.json"
VERSION = "0.25.12"
FLAGS = ["--minify", "--target=es2020", "--charset=utf8", "--legal-comments=none"]


def digest(data):
    return hashlib.sha256(data).hexdigest()


def sources():
    return {name: (ROOT / name).read_text(encoding="utf-8").encode() for name in SOURCES}


def registration(raw, inputs):
    return dict(schema="loadwise-paired-optics-build/1", compiler="esbuild " + VERSION, flags=FLAGS,
                sources={name: digest(source) for name, source in inputs.items()},
                output=dict(path=OUTPUT, public_path=PUBLIC, bytes=len(raw), sha256=digest(raw)))


def checked_bundle():
    raw = (ROOT / OUTPUT).read_bytes()
    if json.loads(RECEIPT.read_text(encoding="utf-8")) != registration(raw, sources()):
        raise ValueError("Paired camera sources changed. Rebuild using python -m operator_ui.paired_optics_build --build PATH_TO_ESBUILD")
    return raw


def build(executable):
    command = str(executable.resolve())
    version = subprocess.check_output([command, "--version"], text=True).strip()
    if version != VERSION:
        raise ValueError(f"Expected esbuild {VERSION}, found {version}")
    inputs = sources()
    raw = subprocess.run([command, *FLAGS], check=True, input=b"\n".join(inputs.values()), stdout=subprocess.PIPE).stdout
    (ROOT / OUTPUT).write_bytes(raw)
    RECEIPT.write_bytes((json.dumps(registration(raw, inputs), indent=2) + "\n").encode())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--build", type=Path, metavar="ESBUILD")
    action.add_argument("--check", action="store_true")
    options = parser.parse_args()
    if options.build:
        build(options.build)
    print(f"PASS {len(checked_bundle()):,} registered camera bundle bytes")
