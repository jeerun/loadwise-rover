"""Exercise the LWAXLE1 executable and independently reconstruct a native rolling record."""
import argparse
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.recorded_source import source_matches
from scripts.provenance import source_sha256


def exercise(command):
    if not __debug__:
        raise RuntimeError("Run the axle verifier with Python assertions enabled.")
    payload = "".join(f"LWAXLE1 {i} 0.20 0.30\n" for i in range(1,71))
    result = subprocess.run(command,input=payload.encode("ascii"),capture_output=True,timeout=10,check=True)
    replies = [line.split() for line in result.stdout.decode("ascii").splitlines()]
    assert len(replies) == 70
    for tick, (tag, seq, front, rear) in enumerate(replies,1):
        assert tag == "LWEXT1" and int(seq) == tick
        assert math.isclose(float(front), min(.035,tick*.0006), abs_tol=1e-12)
        assert float(front) == -float(rear)
    failures = [b"LWAXLE1 2 0 0\n", b"LWAXLE1 1 nan 0\n", b"LWAXLE1 1 0 2.1\n",
                b"LWAXLE1 1 0 0 trailer\n", b"LWAXLE1 1 0 0\0trailer\n", b"x"*220+b"\n",
                b"LWAXLE1 1 0 0\nLWAXLE1 1 0 0\n", b"LWAXLE1 1 0 0"]
    for item in failures:
        run = subprocess.run(command,input=item,capture_output=True,timeout=10)
        assert run.returncode == 2 and run.stdout.splitlines()[-1] == b"LWERR1"
    return {"bounded_steps":70, "rejected_streams":len(failures)}


def adapter_matches(receipt):
    if receipt["adapter_lf_sha256"] == source_sha256(ROOT/"runtime/leveling_qnx.py"):
        return True
    historical = ROOT/"results/leveling-native/recorded-adapter.py.gz"
    return (receipt.get("direction","downhill") == "downhill" and
            receipt["adapter_lf_sha256"] == hashlib.sha256(gzip.decompress(historical.read_bytes())).hexdigest())


def verify(folder, proof=None):
    if not __debug__:
        raise RuntimeError("Run the axle verifier with Python assertions enabled.")
    receipt=json.loads((folder/"native.json").read_bytes())
    mission=json.loads((folder/"motion/mission.json").read_bytes())
    assert receipt["status"]=="completed" and receipt["run_id"]==mission["run_id"]
    assert receipt["guest_identity"]["system"]=="QNX" and receipt["guest_process"] > 0
    assert receipt["build"]["binary_sha256"]==receipt["downloaded_guest_elf_sha256"]
    assert receipt["build"]["source_lf_sha256"]==source_sha256(ROOT/"runtime/axle_reference.cpp")
    assert receipt["guest_checks"]=={"bounded_steps":70,"rejected_streams":8}
    for name,digest in receipt["artifact_sha256"].items():
        assert hashlib.sha256((folder/name).read_bytes()).hexdigest()==digest
    assert "QNX" in mission["producer"]
    for source, expected in mission["source_sha256_lf"].items():
        if source_matches(ROOT/source,expected):
            continue
        assert source == "gazebo_bridge/leveling_drive.py" and receipt.get("direction","downhill") == "downhill"
        archived = ROOT/"results/leveling-native/recorded-motion-driver.py.gz"
        assert hashlib.sha256(gzip.decompress(archived.read_bytes())).hexdigest() == expected
    with (folder/"motion/trace.csv").open() as stream:
        samples=list(csv.DictReader(stream))
    with gzip.open(folder/"motion/poses.json.gz","rt",encoding="utf-8") as stream:
        positions=json.load(stream)
    with gzip.open(folder/"exchange.jsonl.gz","rt",encoding="ascii") as stream:
        journal=[json.loads(line) for line in stream]
    assert len(samples)==len(journal)==len(positions["frames"])==receipt["samples"] > 4
    front=positions["link_order"].index("front_axle")
    rear=positions["link_order"].index("rear_axle")
    issued=[0.0]*4
    for i,(sample,entry,frame) in enumerate(zip(samples,journal,positions["frames"]),1):
        tag,tick,front_z,rear_z=entry["request"].split()
        reply,seq,f,r=entry["reply"].split()
        assert tag=="LWAXLE1" and reply=="LWEXT1" and int(tick)==int(seq)==i
        assert math.isclose(float(sample["time_s"]),frame["time_s"],abs_tol=1e-10)
        for observed,link in ((front_z,front),(rear_z,rear)):
            assert math.isclose(float(observed),frame["poses"][link][2],abs_tol=1e-7)
        assert float(f)==-float(r) and math.isclose(float(sample["front_reference_m"]),float(f),abs_tol=1e-12)
        assert math.isclose(float(sample["front_target_m"]),issued[-4],abs_tol=1e-12)
        issued.append(float(f))
    assert receipt["build"]["target"] == "gcc_ntox86_64"
    assert adapter_matches(receipt)
    if proof is not None:
        assert receipt["proof_sha256"] == hashlib.sha256(proof.read_bytes()).hexdigest()
        assert receipt["guest_identity"] == json.loads(proof.read_bytes())["guest_identity"]
    print(f"PASS {len(journal)} native axle references, measured poses and four-sample delayed actuation; {mission['outcome']}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, nargs="?", default=ROOT/"results/leveling-native")
    parser.add_argument("--proof", type=Path, default=ROOT/"results/qnx_native/trial04/proof.json")
    args = parser.parse_args()
    verify(args.folder, args.proof)
