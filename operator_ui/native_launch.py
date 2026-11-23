"""Run one operator-selected LW2 mission with the target owner's local configuration."""
import ipaddress
import json
from pathlib import Path
import re
import subprocess

from sim.parameters import PROFILES
from operator_ui import gazebo_records
from operator_ui.target_records import inside


def owner_args(root, results, config_file):
    try:
        data = json.loads(config_file.read_text(encoding="utf-8-sig"))
        guest = str(ipaddress.IPv4Address(data["guest"]))
        user = data["user"]
        port = int(data.get("ssh_port", 22))
        proof = (root / data["proof"]).resolve()
        identity, known_hosts = (Path(data[k]).expanduser().resolve() for k in ("identity_file", "known_hosts"))
        if (not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.-]{0,31}", user) or not 0 < port <= 65535 or
                not inside(results, proof) or proof.name != "proof.json" or
                not identity.is_file() or not known_hosts.is_file()):
            raise ValueError
        receipt = json.loads(proof.read_text(encoding="utf-8"))
        if receipt["schema"] != "loadwise-target-proof/1" or receipt["status"] != "passed":
            raise ValueError
        return ["--proof", str(proof), "--guest", guest, "--user", user, "--ssh-port", str(port),
                "--identity-file", str(identity), "--known-hosts", str(known_hosts)]
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        raise ValueError("Check the owner config, passed target proof, IPv4 endpoint and local SSH file paths.") from None


def run(root, results, destination, runtime, args, request):
    if not args or not runtime:
        raise ValueError("Start the console with the target owner's local configuration and installed Gazebo runtime.")
    profile, policy = request.get("profile"), request.get("policy")
    if profile not in PROFILES or policy not in ("nominal", "conservative", "adaptive"):
        raise ValueError("Select a declared load and QNX policy.")
    pixi, manifest = runtime
    cmd = [str(pixi), "run", "--locked", "--manifest-path", str(manifest), "python",
           "gazebo_bridge/native_campaign.py", *args, "--profile", profile, "--policy", policy,
           "--out", str(destination)]
    # Subprocess arguments contain local SSH paths; only report experiment IDs to the browser.
    try:
        trial = subprocess.run(cmd, cwd=root, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=125)
    except subprocess.TimeoutExpired:
        raise ValueError("The native campaign exceeded the operator timeout. Inspect the saved attempt.") from None
    member = (destination / f"{profile}_{policy}_mission").relative_to(results).as_posix()
    for entry in gazebo_records.groups(results).values():
        if entry["members"].get(policy) == member and policy in entry.get("native_members", {}):
            return {"record": entry["id"]}
    raise ValueError(f"Native launch exited {trial.returncode}. Review results/{destination.relative_to(results).as_posix()} for the recorded attempt.")
