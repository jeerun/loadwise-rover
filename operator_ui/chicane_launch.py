"""Run a fresh pair of four-wheel Gazebo simulations for the local simulation desk."""
import hashlib
import io
import json
import re
import subprocess
import zipfile
from pathlib import Path

PAIR_FILES = ("mission.json", "world.sdf", "trace.csv", "poses.json.gz",
              "commands.json.gz", "contacts.json", "contact-packets.json.gz")


def launch(root, results, key, runtime, binary):
    if not runtime or not binary.is_file():
        raise ValueError("Build the host route governor and install the locked Gazebo environment.")
    from operator_ui.export_sim_desk import render_pair
    destination = results / key
    destination.mkdir(parents=True, exist_ok=False)
    pixi, manifest = runtime
    summary = {"action": "chicane_pair", "controller": "Host C++", "physics_step_s": .002,
               "source_revision": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip(),
               "engine_lock_sha256": hashlib.sha256((manifest.parent / "pixi.lock").read_bytes()).hexdigest(),
               "runs": []}
    receipt = destination / "operator.json"
    for case in ("early", "late"):
        folder = destination / case
        args = ["gazebo_bridge/chicane_trial.py", "--case", case, "--step", ".002", "--out",
                folder.relative_to(root).as_posix()]
        job = subprocess.run([str(pixi), "run", "--locked", "--manifest-path", str(manifest), "python", *args],
                             cwd=root, capture_output=True, text=True, errors="replace", timeout=180)
        summary["runs"].append({"case": case, "args": args, "exit_code": job.returncode})
        receipt.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        if job.returncode:
            raise ValueError(f"Gazebo stopped during {case}. Evidence is retained in {key}. {(job.stderr or job.stdout)[-600:]}")
    html = render_pair(destination / "early", destination / "late", "Host C++")
    (destination / "Simulation-Desk.html").write_bytes(html)
    summary["replay_sha256"] = hashlib.sha256(html).hexdigest()
    receipt.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return {"record": key, "replay_url": "/simulation-desk?record=" + key,
            "download_url": "/api/chicane-export?record=" + key}


def completed(results, record):
    if not re.fullmatch(r"operator/\d{8}T\d{6}Z_[a-f0-9]{8}", record):
        raise ValueError("Select a completed simulation pair.")
    directory = (results / record).resolve()
    if not directory.is_relative_to(results.resolve()):
        raise ValueError("Unknown simulation directory.")
    receipt = json.loads((directory / "operator.json").read_text(encoding="utf-8"))
    viewer = directory / "Simulation-Desk.html"
    if (receipt.get("action") != "chicane_pair" or
            receipt.get("replay_sha256") != hashlib.sha256(viewer.read_bytes()).hexdigest()):
        raise ValueError("Simulation pair is incomplete or has changed.")
    return directory


def evidence(directory):
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as bundle:
        for name in ("operator.json", "Simulation-Desk.html", *(f"{c}/{n}" for c in ("early","late") for n in PAIR_FILES)):
            bundle.write(directory / name, arcname=name)
    return archive.getvalue()
