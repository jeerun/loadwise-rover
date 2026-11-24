"""Verify the archived native window captures against their physical world, poses and producer."""
import gzip
import hashlib
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.recorded_source import source_matches
from scripts.scout_gazebo_gui import with_scene
from sim.scout_place import make_world

BASE = ROOT/"results/scout-live/native-gui"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify():
    receipt = json.loads((BASE/"receipt.json").read_bytes())
    mission = json.loads((BASE/"mission.json").read_bytes())
    if mission["run_id"] != receipt["session_id"] or sha(BASE/"mission.json") != receipt["physics_receipt_sha256"]:
        raise ValueError("Wrong Gazebo run receipt")
    for file in ("poses.json.gz","world.sdf"):
        if sha(BASE/file) != mission["artifact_sha256"][file]:
            raise ValueError(f"Altered physical artifact: {file}")
    artifact = (BASE/"world.sdf").read_bytes()
    if artifact != with_scene(make_world(mission["step_s"])) or sha(BASE/"world.sdf") != receipt["native_sdf_sha256"]:
        raise ValueError("Native world differs from the physical fixture plus the visual additions")
    if hashlib.sha256(make_world(mission["step_s"])).hexdigest() != receipt["canonical_sdf_sha256"]:
        raise ValueError("Canonical fixture changed")
    for name, checksum in mission["source_sha256_lf"].items():
        if not source_matches(ROOT/name, checksum):
            raise ValueError("Different producer: "+name)
    bag = json.loads(gzip.decompress((BASE/"poses.json.gz").read_bytes()))
    frames = {round(f["time_s"]*100): f for f in bag["frames"]}
    assert len(frames) == mission["samples"] == receipt["physics_samples"] == 1850
    assert len({s["sha256"] for s in receipt["screen_captures"]}) == 2
    for shot in receipt["screen_captures"]:
        path = BASE/shot["file"]
        if sha(path) != shot["sha256"] or path.read_bytes()[:8] != b"\x89PNG\r\n\x1a\n":
            raise ValueError("Screenshot digest or format changed")
        width, height = struct.unpack(">II", path.read_bytes()[16:24])
        if min(width, height)<300:
            raise ValueError("Native window dimensions are unexpectedly small")
        f = frames[round(shot["sim_s"]*100)]
        for link, field in (("specimen","sample_world_xyz_m"),("body","body_world_xyz_m")):
            if f["poses"][bag["link_order"].index(link)][:3] != shot[field]:
                raise ValueError("Captured instant no longer matches archived link pose")
        print(f"{shot['phase']} at {shot['sim_s']:.2f} s verified, {width} x {height} native pixels")


if __name__ == "__main__":
    verify()

