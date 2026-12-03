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
DRIVE_SOURCES = ("operator_ui/static/fleet_corner_motion.js", "operator_ui/static/fleet_bay_light.js")
DRIVE_OUTPUT = "operator_ui/static/forklift-drive.min.js"
DRIVE_PUBLIC = "submission/forklift-drive.min.js"
DRIVE_RECEIPT = ROOT / "operator_ui/static/forklift-drive-build.json"
VERSION = "0.25.12"
FLAGS = ["--minify", "--target=es2020", "--charset=utf8", "--legal-comments=none"]


def digest(data):
    return hashlib.sha256(data).hexdigest()


def sources(drive=False):
    names = DRIVE_SOURCES if drive else SOURCES
    return {name: (ROOT / name).read_text(encoding="utf-8").encode() for name in names}


def registration(raw, inputs, drive=False):
    return dict(schema="loadwise-forklift-drive-build/1" if drive else "loadwise-paired-optics-build/1",
                compiler="esbuild " + VERSION, flags=FLAGS,
                sources={name: digest(source) for name, source in inputs.items()},
                output=dict(path=DRIVE_OUTPUT if drive else OUTPUT, public_path=DRIVE_PUBLIC if drive else PUBLIC,
                            bytes=len(raw), sha256=digest(raw)))


def checked_bundle(drive=False):
    raw = (ROOT / (DRIVE_OUTPUT if drive else OUTPUT)).read_bytes()
    receipt = DRIVE_RECEIPT if drive else RECEIPT
    if json.loads(receipt.read_text(encoding="utf-8")) != registration(raw, sources(drive), drive):
        option = " --drive" if drive else ""
        raise ValueError(f"Camera or driving sources changed. Rebuild using python -m operator_ui.paired_optics_build{option} --build PATH_TO_ESBUILD")
    return raw


def build(executable, drive=False):
    command = str(executable.resolve())
    version = subprocess.check_output([command, "--version"], text=True).strip()
    if version != VERSION:
        raise ValueError(f"Expected esbuild {VERSION}, found {version}")
    inputs = sources(drive)
    raw = subprocess.run([command, *FLAGS], check=True, input=b"\n".join(inputs.values()), stdout=subprocess.PIPE).stdout
    (ROOT / (DRIVE_OUTPUT if drive else OUTPUT)).write_bytes(raw)
    receipt = DRIVE_RECEIPT if drive else RECEIPT
    receipt.write_bytes((json.dumps(registration(raw, inputs, drive), indent=2) + "\n").encode())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--drive", action="store_true", help="Build or verify the forklift motion and reflection bundle")
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--build", type=Path, metavar="ESBUILD")
    action.add_argument("--check", action="store_true")
    options = parser.parse_args()
    if options.build:
        build(options.build, options.drive)
    print(f"PASS {len(checked_bundle(options.drive)):,} registered bundle bytes")
