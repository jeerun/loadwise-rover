"""Resolve recorded producer bytes from a checkout or its history-free source kit."""
import gzip
import hashlib
from pathlib import Path
import re

from scripts.provenance import source_sha256

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "results/crossing/sources"
CROSSING_PATHS = ("gazebo_bridge/crossing_trial.py", "sim/crossing_world.py", "runtime/crossing_qnx.py")
PRE_ENDURANCE = ROOT / "results/endurance-v2/sources/pre-endurance"
PRE_ENDURANCE_PATHS = {
    "sim/gazebo_world.py", "sim/parameters.py", "route_net/law.hpp", "route_net/build.py",
    "route_net/client.py", "gazebo_bridge/network_mission.py", "gazebo_bridge/pose_capture.py",
    "isaac_bridge/stage.py", "isaac_bridge/check_stage.py", "isaac_bridge/replay_stage.py",
}


def snapshot_path(name, expected):
    if not re.fullmatch(r"[0-9a-f]{64}", expected):
        return None
    if name in PRE_ENDURANCE_PATHS:
        archive = PRE_ENDURANCE
    elif name == "gazebo_bridge/shoulder_transfer.py":
        archive = ROOT / "results/shoulder-transfer/sources"
    elif name in CROSSING_PATHS:
        archive = ARCHIVE
    else:
        return None
    # Short filenames keep extracted ZIP paths usable on Windows. Resolution
    # always verifies all 256 bits against the decompressed file.
    return archive / (Path(name).stem + "-" + expected[:16] + ".gz")


def source_matches(path, expected):
    """Require the expected LF content at this path or in its own archived versions."""
    if source_sha256(path) == expected:
        return True
    name = path.relative_to(ROOT).as_posix()
    snapshot = snapshot_path(name, expected)
    if snapshot is None or not snapshot.is_file():
        return False
    return hashlib.sha256(gzip.decompress(snapshot.read_bytes())).hexdigest() == expected
