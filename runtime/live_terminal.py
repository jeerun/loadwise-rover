"""Execute the fixed film commands on a verified QNX guest; stream only public evidence as JSONL."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gazebo_bridge.native_campaign import Target
from runtime.target_proof import sha, utc

COMMANDS = [
    ("Target identity", "uname -sr && uname -p", "The operating system, release and processor reported by the guest."),
    ("Native execution", "./hello_qnx", "The cross-compiled executable queries the running guest."),
    ("Braking decision", "printf '%s\\n' '2 .4 1.2 18 30 200 .9 .12 .25 0 0 .18 30' | ./governor_cli adaptive",
     "At 2 m/s with 0.4 m clearance, the governor requests a target speed of zero."),
    ("Matched payloads", "head -n 3 route_cases.txt | ./route_governor",
     "Rows: low/centered, raised/centered, raised/offset. The first column is permitted speed in m/s."),
]


def emit(**message):
    print(json.dumps(message, ensure_ascii=True), flush=True)


def run(args):
    config = json.loads(args.owner_config.read_bytes())
    target = Target(argparse.Namespace(proof=args.proof, guest=config["guest"], user=config["user"],
                    ssh_port=int(config.get("ssh_port", 22)), identity_file=Path(config["identity_file"]),
                    known_hosts=Path(config["known_hosts"])))
    target.verify()
    names = ("hello_qnx", "governor_cli", "route_governor", "route_cases.txt")
    with tempfile.TemporaryDirectory(prefix="loadwise-live-terminal-") as tmp:
        subprocess.run(["scp", "-B", "-q", *target.options, "-P", target.port,
                        *(target.destination + ":" + target.remote_directory + "/" + n for n in names), "."],
                       cwd=tmp, check=True, capture_output=True, timeout=40)
        hashes = {n: sha(Path(tmp)/n) for n in names}
    proof = target.proof
    if any(hashes[n] != proof["guest_roundtrip_sha256"][n] or hashes[n] != proof["local_bundle_sha256"][n]
           for n in names):
        raise ValueError("Live guest program or fixture differs from its deployment proof")
    emit(event="ready", guest_identity=proof["guest_identity"], build_revision=proof["build_revision_declared"],
         proof_run_id=proof["run_id"], proof_sha256=sha(args.proof), guest_file_sha256=hashes,
         commands=[dict(label=label, command=command, description=desc) for label, command, desc in COMMANDS])
    for index, (_, command, _) in enumerate(COMMANDS):
        if sys.stdin.readline().strip() != str(index):
            raise ValueError("Recording controller did not request the expected fixed command")
        started = time.monotonic()
        emit(event="started", index=index, started_utc=utc())
        result = subprocess.run(target.ssh("cd " + target.remote_directory + " && " + command),
                                stdin=subprocess.DEVNULL, capture_output=True, timeout=8)
        output = result.stdout.decode("ascii").strip()
        if result.stderr or result.returncode or not output:
            emit(event="failed", index=index, exit_code=result.returncode)
            raise ValueError("Guest command failed")
        emit(event="exited", index=index, output=output, exit_code=result.returncode,
             finished_utc=utc(), elapsed_s=round(time.monotonic()-started, 4))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--proof", required=True, type=Path)
    p.add_argument("--owner-config", required=True, type=Path)
    try:
        run(p.parse_args())
    except Exception as error:
        emit(event="failed", error=type(error).__name__)
        sys.exit(1)
