"""Run or independently replay a Scout rotary-arm pickup with wheel torque from QNX 8."""
import argparse
import gzip
import json
import math
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from runtime.check_scout_arm import PROOF
from runtime.check_scout_qnx import (CONFIG_FIELDS, GUEST_CHECKS, HOST_BINARY, SOURCES, ReferenceLaw,
                                     config_line, exercise, local_runner, parse_command, sample_line)
from runtime.scout_qnx import Session, deploy
from runtime.takeover_qnx import live_target, safe_error
from runtime.target_proof import sha, utc
from scripts.provenance import source_sha256
from sim import scout_pivot_grip as rig


def require(test, message):
    if not test:
        raise ValueError(message)


def read(path):
    return json.loads(path.read_bytes())


def rows(path):
    with gzip.open(path, "rt", encoding="utf8") as f:
        return [json.loads(line) for line in f]


def store(path, obj):
    path.write_text(json.dumps(obj, indent=2, allow_nan=False)+"\n", encoding="utf8", newline="\n")


def physical(folder, step):
    motion = read(folder / "receipt.json")
    require(motion["model"] == rig.MODEL and motion["step_s"] == step, "Different plant or timestep")
    for name, digest in motion["recorded_sha256"].items():
        require(sha(folder/name) == digest, "Physical artifact changed: "+name)
    for name, digest in motion["source_sha256_lf"].items():
        require(source_sha256(ROOT/name) == digest, "Physical source changed: "+name)
    require((folder/"world.sdf").read_bytes() == rig.make_world(step), "Physical world differs from model")
    return motion


def verify(folder, proof=PROOF, host_binary=HOST_BINARY):
    rec = read(folder/"native.json")
    require(rec["status"] == "completed" and rec["schema"] == "loadwise-pivot-qnx/1", "Incomplete native session")
    trial = physical(folder/"motion", rec["step_s"])
    require(rec["run_id"] == trial["run_id"] and trial["decision_owner"] == "QNX wheel torque", "Wrong native owner")
    require(rec["proof_sha256"] == sha(proof) and rec["guest_identity"] == read(proof)["guest_identity"],
            "Guest identity differs from verified QNX target")
    require(rec["guest_identity"]["system"] == "QNX" and rec["guest_identity"]["release"] == "8.0.0" and
            rec["build"]["binary_sha256"] == rec["downloaded_guest_elf_sha256"], "Different guest governor")
    require(rec["build"]["source_lf_sha256"] == {name:source_sha256(ROOT/name) for name in SOURCES},
            "Governor build source changed")
    require(rec["host_gate"]["world_sha256"] == trial["recorded_sha256"]["world.sdf"] and
            rec["host_gate"]["run_id"] != trial["run_id"] and all(rec["host_gate"]["gate"].values()), "Missing host gate")
    for name, digest in rec["artifact_sha256"].items():
        require(sha(folder/name) == digest, "Native record changed: "+name)
    require(rec["acknowledgement"]["transport"] == "neutrino-msg" and
            rec["acknowledgement"]["governor_process"] == rec["process"] != rec["acknowledgement"]["intake_process"],
            "Missing guest process identity")
    require(all(rec["guest_checks"].get(k)==v for k,v in GUEST_CHECKS.items()), "Missing QNX IPC fixtures")
    cfg = rec["configuration"]
    values = [cfg["values"][k] for k in CONFIG_FIELDS]
    require(cfg["policy"]=="wheels" and cfg["request"]==config_line("wheels", values), "Wrong governor configuration")
    law = ReferenceLaw("wheels", values)
    journal = rows(folder/"exchange.jsonl.gz")
    controls = rows(folder/"motion/control.ndjson.gz")
    require(len(journal) == len(controls) == trial["control_samples"] == rec["guest_ipc"]["samples"] == 900,
            "Missing wheel decisions")
    for tick,(pkt,r) in enumerate(zip(journal, controls, strict=True), 1):
        state = (r["time_s"],r["x_m"],r["axle_vx_mps"],r["pitch_rad"],r["pitch_rate_radps"],0.,0.,
                 r["pitch_rad"],r["shell_gap_m"],0.,r["wheel_gap_m"],0.,0.)
        require(tick == pkt["tick"] == r["tick"] and pkt["request"] == sample_line(tick,state), "Wrong state/tick")
        require(pkt["reply"] == law.command(tick,state), "Returned command differs from native wheel law")
        cmd = parse_command(pkt["reply"])
        require(cmd["phase"] == "handling" and cmd["wheel_torque_nm"] == r["wheel_torque_nm"] and
                abs(cmd["wheel_torque_nm"]) <= values[4], "Applied wheel torque differs from reply")
    payload = "\n".join([cfg["request"], *(p["request"] for p in journal)]) + "\n"
    replay = local_runner(host_binary)([],payload.encode("ascii"))
    require(replay.returncode == 0 and replay.stdout.decode("ascii").splitlines()[1:-1] == [p["reply"] for p in journal],
            "Independent host C++ replay differs from guest")
    return dict(run_id=rec["run_id"],guest=rec["guest_identity"],replies=len(journal),applied=len(controls),
                host_cpp_equal=len(journal),gate=trial["gate"],world_sha256=trial["recorded_sha256"]["world.sdf"])


def run(args):
    from gazebo_bridge.scout_pivot_pickup import run as run_physics
    gate = physical(args.host_gate, args.step)
    require(gate["decision_owner"] == "Host reference wheel torque" and all(gate["gate"].values()),
            "This exact host plant has not passed the registered pickup gates")
    require(not args.out.exists(), "Existing output folder: choose a new run")
    binary = args.bundle/"scout_balance"
    build = read(args.bundle/"scout-build.json")
    require(build["target"] == "gcc_ntox86_64" and "-ffp-contract=off" in build["flags"] and
            build["binary_sha256"] == sha(binary) and build["source_lf_sha256"] == {n:source_sha256(ROOT/n) for n in SOURCES},
            "QNX binary and source provenance mismatch")
    target,_ = live_target(args.owner_config, args.proof)
    program,downloaded = deploy(target,binary,build["binary_sha256"])
    def guest(arguments,data):
        return subprocess.run(target.ssh("exec "+program+"".join(" "+a for a in arguments)),
                              input=data,capture_output=True,timeout=40)
    checks = exercise(guest,qnx=True)
    args.out.mkdir(parents=True,exist_ok=False)
    rec = dict(schema="loadwise-pivot-qnx/1",status="started",started_utc=utc(),step_s=args.step,
               interface="LWSCFG1 and LWSCOUT1, one request per physics control tick over SSH",
               decision_owner="QNX final wheel torque for both drive joints",
               hand_owner="Gazebo host schedules and applies finite shoulder/elbow/wrist/pad servos",
               model_binding="Host compares the instantiated SDF to the passed model; LWSCOUT1 carries measured state and gain configuration.",
               model=rig.MODEL,host_gate=dict(run_id=gate["run_id"],receipt_sha256=sha(args.host_gate/"receipt.json"),
                   world_sha256=gate["recorded_sha256"]["world.sdf"],gate=gate["gate"]),
               build=build,downloaded_guest_elf_sha256=downloaded,guest_identity=target.proof["guest_identity"],
               proof_sha256=sha(args.proof),adapter_sha256_lf=source_sha256(Path(__file__)),guest_checks=checks)
    store(args.out/"native.json",rec)
    process = None
    try:
        process=subprocess.Popen(target.ssh("echo LWPROC1 $$ && exec "+program),stdin=subprocess.PIPE,
                                 stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
        with gzip.open(args.out/"exchange.jsonl.gz","wt",encoding="ascii",newline="\n") as log:
            session=Session(process,log)
            started=re.fullmatch(r"LWPROC1 ([1-9][0-9]*)",session.receive())
            require(started, "Missing guest process ID")
            trial=run_physics(args.out/"motion",args.step,session)
            stat=session.finish()
        require(int(stat["replies"]) == len(session.roundtrips_ns) == trial["control_samples"], "Incomplete native trial")
        times=sorted(session.roundtrips_ns)
        files=["exchange.jsonl.gz","motion/receipt.json",*("motion/"+k for k in trial["recorded_sha256"])]
        rec.update(status="completed",finished_utc=utc(),run_id=trial["run_id"],process=int(started.group(1)),
                   configuration=session.config,acknowledgement=session.ack,
                   host_roundtrip_ms={k:times[math.ceil(p*len(times))-1]/1e6 for k,p in (("p50",.5),("p95",.95),("max",1))},
                   guest_ipc={"samples":int(stat["ipc_samples"]),**{k+"_ns":int(stat["ipc_"+k+"_ns"]) for k in ("min","mean","max")}},
                   artifact_sha256={k:sha(args.out/k) for k in files})
        store(args.out/"native.json",rec)
        return verify(args.out,args.proof,args.host_binary)
    except Exception as error:
        rec.update(status="failed",error=safe_error(error),finished_utc=utc())
        store(args.out/"native.json",rec)
        raise
    finally:
        if process and process.poll() is None:
            process.terminate()
            process.wait(timeout=5)


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out",type=Path,required=True,help="Unique target directory or a completed trial to verify")
    ap.add_argument("--host-gate",type=Path)
    ap.add_argument("--owner-config",type=Path)
    ap.add_argument("--bundle",type=Path,default=ROOT/"build/gcc_ntox86_64")
    ap.add_argument("--proof",type=Path,default=PROOF)
    ap.add_argument("--host-binary",type=Path,default=HOST_BINARY)
    ap.add_argument("--step",type=float,default=.001,choices=(.0005,.001,.002))
    ap.add_argument("--verify",action="store_true")
    args=ap.parse_args()
    if not args.verify and (not args.owner_config or not args.host_gate):
        ap.error("A live trial needs --owner-config and --host-gate")
    try:
        print(json.dumps(verify(args.out,args.proof,args.host_binary) if args.verify else run(args)))
    except Exception as exc:
        sys.exit(safe_error(exc))
