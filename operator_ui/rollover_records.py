"""Read and run the independent Gazebo GuardianLab rollover fixture."""

import csv
import io
import json
from pathlib import Path
import subprocess
import zipfile


def catalog(results):
    entries = {}
    for path in sorted(results.rglob("campaign.json")):
        if not path.resolve().is_relative_to(results.resolve()):
            continue
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if record.get("schema") == "GUARDIAN-GZ-1":
            entries[path.parent.relative_to(results).as_posix()] = record
    return entries


def read(results, key):
    record = catalog(results).get(key)
    if not record:
        raise ValueError("Select an available physical experiment.")
    return results / key, record


def trace(results, key, trial, checked_child):
    folder, record = read(results, key)
    row = next((r for r in record["records"] if r["id"] == trial), None)
    if row is None:
        raise ValueError("Select a recorded trial.")
    evaluation = checked_child(folder, row["record"])
    info = json.loads(evaluation.read_text(encoding="utf-8"))
    with checked_child(evaluation.parent, info["trace"]).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def export(results, key, checked_child):
    folder, record = read(results, key)
    names = {"campaign.json", "report.md"}
    if record.get("reduced_file"):
        names.add(record["reduced_file"])
    for row in record["records"]:
        evaluation = checked_child(folder, row["record"])
        info = json.loads(evaluation.read_text(encoding="utf-8"))
        data_dir = evaluation.parent.relative_to(folder.resolve())
        names.add(row["record"])
        names.update((data_dir / file).as_posix() for file in
                     ("case.json", info["trace"], Path(info["trace"]).with_suffix(".json")))
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in sorted(names):
            file = checked_child(folder, name)
            archive.write(file, file.relative_to(folder.resolve()))
    return buffer.getvalue()


def run(root, results, dest, runtime, parent, checked_child):
    if not runtime:
        raise ValueError("Install the Gazebo environment to execute a physical trial.")
    pixi, manifest = runtime
    args = [str(pixi), "run", "--locked", "--manifest-path", str(manifest),
            "python", "sim/search_rollover.py", "--out", dest.as_posix()]
    if parent is not None:
        folder, record = read(results, parent)
        if not record["reduced_file"]:
            raise ValueError("This experiment has no reduced case.")
        args += ["--replay", str(checked_child(folder, record["reduced_file"]))]
    child = subprocess.run(args, cwd=root, timeout=600, capture_output=True, text=True, errors="replace")
    if child.returncode:
        raise ValueError("Physical experiment failed. " + (child.stderr or child.stdout)[-1200:])
