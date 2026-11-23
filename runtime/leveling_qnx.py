"""Operate one Gazebo rolling trial with both axle displacement references issued on QNX."""
import argparse
import gzip
import json
import math
from pathlib import Path
import queue
import re
import secrets
import subprocess
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from runtime.check_axle import exercise, verify
from runtime.takeover_qnx import live_target, safe_error
from runtime.target_proof import sha, utc
from scripts.provenance import source_sha256


def run(args):
    if args.grade == "uphill":
        from gazebo_bridge.leveling_climb import run as drive
    else:
        from gazebo_bridge.leveling_drive import run as drive
    from gazebo_bridge.forklift_trial import write_json
    binary = args.bundle / "axle_reference"
    build = json.loads((args.bundle/"axle-build.json").read_bytes())
    if (build["binary_sha256"] != sha(binary) or build["source_lf_sha256"] != source_sha256(ROOT/"runtime/axle_reference.cpp")
            or build["target"] != "gcc_ntox86_64"):
        raise ValueError("Build receipt does not match the required QNX binary and source")
    folder = args.out.resolve()
    folder.mkdir(parents=True,exist_ok=False)
    receipt = dict(schema="loadwise-axle-native/1", status="started", started_utc=utc(), build=build, direction=args.grade,
                   clock="Gazebo simulation steps; roundtrip in host monotonic nanoseconds",
                   drive_control="host torque and speed control", actuator_delay_samples=4,
                   proof_sha256=sha(args.proof), adapter_lf_sha256=source_sha256(Path(__file__)))
    write_json(folder/"native.json",receipt)
    process = None
    try:
        target,_ = live_target(args.owner_config,args.proof)
        remote = "/tmp/axle-" + secrets.token_hex(8)
        subprocess.run(target.ssh("umask 077 && mkdir "+remote),capture_output=True,check=True,timeout=10)
        scp = ["scp","-q","-B",*target.options,"-P",target.port]
        destination = target.destination + ":" + remote + "/axle_reference"
        subprocess.run([*scp,str(binary.resolve()),destination],capture_output=True,check=True,timeout=30)
        with tempfile.TemporaryDirectory(prefix="lw-axle-") as scratch:
            local = Path(scratch)/"roundtrip"
            subprocess.run([*scp,destination,str(local)],capture_output=True,check=True,timeout=30)
            deployed = sha(local)
        if deployed != build["binary_sha256"]:
            raise ValueError("The round-tripped target executable differs from the build")
        program = remote + "/axle_reference"
        subprocess.run(target.ssh("chmod 700 "+program),capture_output=True,check=True,timeout=10)
        receipt.update(guest_identity=target.proof["guest_identity"], downloaded_guest_elf_sha256=deployed,
                       guest_checks=exercise(target.ssh("exec "+program)))
        process = subprocess.Popen(target.ssh("echo LWPROC1 $$ && exec "+program),stdin=subprocess.PIPE,
                                   stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
        responses = queue.Queue()
        def reader():
            for line in process.stdout:
                responses.put(line.decode("ascii").rstrip("\r\n"))
            responses.put(None)
        threading.Thread(target=reader,daemon=True).start()
        def receive():
            try:
                value = responses.get(timeout=4)
            except queue.Empty:
                raise TimeoutError("Timed out waiting for the axle reference on the guest") from None
            if value is None:
                raise RuntimeError("Guest axle process closed early")
            return value
        start = re.fullmatch(r"LWPROC1 ([1-9][0-9]*)",receive())
        if not start:
            raise ValueError("Missing guest PID")
        receipt["guest_process"] = int(start.group(1))
        write_json(folder/"native.json",receipt)
        count = 0
        with gzip.open(folder/"exchange.jsonl.gz","wt",encoding="ascii",newline="\n") as log:
            def reference(tick,front_z,rear_z):
                nonlocal count
                if tick != count+1:
                    raise ValueError("Skipped or repeated simulation sample")
                request = f"LWAXLE1 {tick} {front_z:.17g} {rear_z:.17g}"
                before = time.monotonic_ns()
                process.stdin.write((request+"\n").encode("ascii"))
                process.stdin.flush()
                reply = receive()
                elapsed = time.monotonic_ns()-before
                fields = reply.split()
                if len(fields)!=4 or fields[:2]!=["LWEXT1",str(tick)]:
                    raise ValueError("Unexpected axle reference or tick")
                front,rear = map(float,fields[2:])
                if not math.isfinite(front) or abs(front)>.035 or front!=-rear:
                    raise ValueError("Invalid paired axle references")
                count += 1
                log.write(json.dumps(dict(request=request,reply=reply,host_roundtrip_ns=elapsed),
                                     separators=(",",":"))+"\n")
                return front
            drive(folder/"motion","active",args.step,"distance",axle_reference=reference,
                  reference_producer="QNX 8 x86_64 LWAXLE1")
        process.stdin.close()
        if process.wait(timeout=4) != 0:
            raise RuntimeError("Guest axle process exited unsuccessfully")
        mission=json.loads((folder/"motion/mission.json").read_bytes())
        assets=["exchange.jsonl.gz","motion/mission.json",*("motion/"+n for n in mission["artifact_sha256"])]
        receipt.update(status="completed",finished_utc=utc(),samples=count,run_id=mission["run_id"],
                       outcome=mission["outcome"],artifact_sha256={n:sha(folder/n) for n in assets})
        write_json(folder/"native.json",receipt)
        verify(folder)
    except Exception as error:
        receipt.update(status="failed",error=safe_error(error),finished_utc=utc())
        write_json(folder/"native.json",receipt)
        raise
    finally:
        if process and process.poll() is None:
            process.terminate()
            process.wait(timeout=5)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--owner-config",type=Path,required=True)
    parser.add_argument("--bundle",type=Path,default=ROOT/"build/gcc_ntox86_64")
    parser.add_argument("--proof",type=Path,default=ROOT/"results/qnx_native/trial04/proof.json")
    parser.add_argument("--grade",choices=["downhill","uphill"],default="downhill")
    parser.add_argument("--step",type=float,choices=[.001,.002],default=.002)
    parser.add_argument("--out",type=Path,required=True)
    try:
        run(parser.parse_args())
    except Exception as exc:
        sys.exit(safe_error(exc))
