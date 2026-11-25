"""Run or replay a model-bound QNX wheel controller through the measured powered-foot hop."""
import argparse
import base64
import gzip
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from gazebo_bridge import industrial_linear_hop as hop
from gazebo_bridge.crossing_contacts import decode
from runtime import build_linear_hop as build
from runtime.check_scout_arm import PROOF
from runtime.check_scout_qnx import config_line, local_runner, parse_command, sample_line
from runtime.scout_qnx import Session, deploy
from runtime.scout_pivot_qnx import require, read, store
from runtime.takeover_qnx import live_target, safe_error
from runtime.target_proof import sha, utc
from scripts.provenance import source_sha256

DEST = hop.DEST/"native"
HOST = hop.DEST/"active-1ms"


def verify(out, binary=None, proof=PROOF):
    r=read(out/"native.json")
    motion=out/"motion"
    m=read(motion/"receipt.json")
    host=read(HOST/"receipt.json")
    require((r["status"],m["mode"],r["run_id"])==("completed","LIVE QNX",m["run_id"]),"Missing native motion")
    require(r["guest_identity"]==read(proof)["guest_identity"] and r["guest_identity"]["system"]=="QNX" and
            r["guest_identity"]["release"]=="8.0.0" and r["proof_sha256"]==sha(proof),"Wrong guest")
    require(r["ids"]==build.IDS and r["build"]["robot_sha256"]==build.IDS[2] and
            r["build"]["binary_sha256"]==r["guest_readback_sha256"] and
            r["build"]["header_sha256"]==hashlib.sha256(build.header()).hexdigest() and
            r["build"]["sources_sha256_lf"]=={k:source_sha256(build.ROOT/k) for k in build.SOURCES},
            "Native executable model or source changed")
    require(r["host_gate_sha256"]==sha(HOST/"receipt.json") and m["plan_sha256"]==host["plan_sha256"] and
            (motion/"world.sdf").read_bytes()==hop.world(.001)==(HOST/"world.sdf").read_bytes() and
            m["enabled"] and m["mass_kg"]==host["mass_kg"],"Physically unmatched run")
    require(r["motion_sha256"]==sha(motion/"receipt.json") and r["wire_sha256"]==sha(out/"exchange.jsonl.gz") and
            all(sha(motion/k)==v for k,v in m["recorded_sha256"].items()),"Motion/wire bytes changed")
    with gzip.open(out/"exchange.jsonl.gz","rt",encoding="ascii") as f:
        wire=[json.loads(line) for line in f]
    inputs=hop.files.load_rows(motion/"wheel-applications.ndjson.gz")
    control=hop.files.load_rows(motion/"control.ndjson.gz")
    plant=hop.derive_plant(hop.world(.001,True))
    require(r["configuration"]["request"]==config_line("wheels",plant.config) and
            r["ack"]["transport"]=="neutrino-msg" and r["ack"]["intake_process"]!=r["ack"]["governor_process"] and
            int(r["guest_stats"]["ipc_samples"])==len(wire)==len(inputs)==600,"Incomplete sample stream or IPC")
    nonzero=0
    coast=0
    for i,(a,w) in enumerate(zip(inputs,wire,strict=True),1):
        obs=a["observation"]
        command=parse_command(w["reply"])
        tau=command["wheel_torque_nm"]
        row=control[5*i-1]
        require(a["tick"]==w["tick"]==command["tick"]==i and w["request"]==sample_line(i,obs) and
                obs[0]==row["t"]==a["t"] and obs[1:3]==[row["x_m"],row["vx_mps"]] and
                abs(math.degrees(obs[3])-row["pitch_deg"])<1e-12 and obs[10]==a["tire_gap_m"] and
                abs(tau)<=plant.config[4] and
                tau==a["left_drive_nm"]==a["right_drive_nm"]==row["wheel_torque_nm"],"Physical wheel join failed")
        if obs[10]>.002:
            require(tau==0.,"The guest applied a powered wheel torque in flight")
            coast+=1
        else:
            expected=hop.wheel_command(plant.config,*obs[1:5])
            require(abs(expected-tau)<1e-10,"Incorrect stance/landing torque")
            nonzero+=tau!=0.
    require(coast>0 and nonzero>0,"Missing either stance or flight exercise")
    frames=hop.files.load_rows(motion/"frames.ndjson.gz")
    require(len(frames)==150,"Missing physical pose history")
    solids=hop.shapes((motion/"world.sdf").read_bytes())
    for i,frame in enumerate(frames,1):
        a=inputs[4*i-1]
        poses=dict(zip(frame["links"],frame["poses"],strict=True))
        observed_tires=max(0.,min(poses[s][2] for s in ("left","right"))-plant.wheel_radius)
        grounded=hop.ground_gaps(poses,solids)
        require(frame["seq"]==i and frame["session_id"]==r["run_id"] and frame["time_s"]==a["t"]
                and abs(observed_tires-a["tire_gap_m"])<=1e-9 and
                abs(min(grounded.values())-frame["telemetry"]["minimum_collider_z_m"])<=1e-8,
                "Measured link pose disagrees with tire observation or clearance")
    if binary is not None:
        local=local_runner(binary)
        require(build.fixtures(local)==r["fixtures"],"Guest commissioning discrepancy")
        request="\n".join([r["configuration"]["request"],*(w["request"] for w in wire)])+"\n"
        result=local(r["ids"],request.encode("ascii"))
        require(result.returncode==0 and result.stdout.decode().splitlines()[1:1+len(wire)]==[w["reply"] for w in wire],
                "Portable C++ replay differs from the actual guest")
    packets=json.loads(gzip.decompress((motion/"contact-packets.json.gz").read_bytes()))
    contacts=hop.files.pairs(e for packet in packets for e in decode(base64.b64decode(packet,validate=True)))
    outcome=hop.evaluate(control,contacts,m["step_s"])
    require(m["outcome"]==outcome and outcome["whole_machine_airborne"] and outcome["terminal_balance"],"Physical gate failed")
    latencies=sorted(w["host_roundtrip_ns"] for w in wire)
    return dict(schema="loadwise-linear-hop-native-review/1",run_id=m["run_id"],model=m["model"],
                guest=r["guest_identity"],mass_kg=m["mass_kg"],native_sha256=sha(out/"native.json"),
                guest_binary_sha256=r["guest_readback_sha256"],source_wire_sha256=r["wire_sha256"],
                host_roundtrip_ms={k:latencies[math.ceil(q*len(latencies))-1]/1e6
                                   for k,q in (("p50",.50),("p95",.95),("max",1.))},
                paired_wheel_decisions=len(wire),native_airborne_coast_samples=coast,
                nonzero_grounded_samples=nonzero,peak_all_collider_clearance_m=outcome["max_minimum_whole_machine_gap_m"],
                full_vehicle_airborne_s=outcome["longest_full_vehicle_airborne_s"],terminal_balance=outcome["terminal_balance"])


def negative_controls(source, proof):
    with tempfile.TemporaryDirectory(prefix="linear-hop-check-") as temporary:
        clone=Path(temporary)/"native"
        shutil.copytree(source,clone)
        original=read(clone/"native.json")
        # Recompute enclosing hashes, as an internally consistent bundle should
        # still fail if it changes a physical wheel application or guest identity.
        for kind in ("different_guest","wrong_actuation","different_model"):
            receipt=dict(original)
            if kind=="different_guest":
                receipt["guest_identity"]=dict(original["guest_identity"],release="wrong")
            elif kind=="different_model":
                receipt["ids"]=["--plant",hop.base.MODEL,build.IDS[2]]
            else:
                motion=clone/"motion"
                record=read(motion/"receipt.json")
                path=motion/"wheel-applications.ndjson.gz"
                applications=hop.files.load_rows(path)
                applications[160]["left_drive_nm"]+=.5
                hop.files.save_rows(path,applications)
                record["recorded_sha256"][path.name]=sha(path)
                store(motion/"receipt.json",record)
                receipt["motion_sha256"]=sha(motion/"receipt.json")
            store(clone/"native.json",receipt)
            try:
                verify(clone,proof=proof)
            except ValueError:
                pass
            else:
                raise ValueError("Mutated evidence incorrectly passed: "+kind)
            if kind=="wrong_actuation":
                for name in ("wheel-applications.ndjson.gz","receipt.json"):
                    shutil.copyfile(source/"motion"/name,clone/"motion"/name)


def acquire(out, owner, proof):
    require(not out.exists(),"Use a new recording directory")
    gates=hop.verify()
    require(gates["reproduced"] and gates["same_mass_disabled_stays_grounded"],"Host gate failed")
    artifact=read(build.bundle(True)/"build.json")
    elf=build.executable(True)
    require(artifact["binary_sha256"]==sha(elf) and artifact["model"]==hop.MODEL and artifact["robot_sha256"]==build.IDS[2] and
            artifact["target"]=="gcc_ntox86_64" and artifact["sources_sha256_lf"]=={k:source_sha256(build.ROOT/k) for k in build.SOURCES},
            "Rebuild the registered native ELF")
    target,_=live_target(owner,proof)
    program,readback=deploy(target,elf,artifact["binary_sha256"])
    def guest(args,data):
        return subprocess.run(target.ssh("exec "+" ".join([program,*args])),input=data,capture_output=True,timeout=30)
    fixtures=build.fixtures(guest)
    require(fixtures==build.fixtures(local_runner(build.executable(False))),"Host and guest commissioning differ")
    out.mkdir(parents=True)
    receipt=dict(schema="loadwise-linear-hop-qnx/1",status="started",started_utc=utc(),ids=build.IDS,
                 build=artifact,guest_readback_sha256=readback,guest_identity=target.proof["guest_identity"],
                 proof_sha256=sha(proof),host_gate_sha256=sha(HOST/"receipt.json"),fixtures=fixtures,
                 decision_owner="QNX fielded final bilateral wheel torque, including measured airborne coasting.",
                 foot_owner="Host simulation runs finite foot actuation, launch phase and neutral arm servos.",
                 pacing="Lockstep 100 Hz in simulation time; no wall-clock control guarantee.")
    store(out/"native.json",receipt)
    child=None
    try:
        child=subprocess.Popen(target.ssh("echo LWPROC1 $$ && exec "+" ".join([program,*build.IDS])),
                               stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
        with gzip.open(out/"exchange.jsonl.gz","wt",encoding="ascii",newline="\n") as wire:
            session=Session(child,wire)
            pid=re.fullmatch(r"LWPROC1 ([1-9][0-9]*)",session.receive())
            require(pid,"Missing native session PID")
            def finalize(m):
                stats=session.finish()
                wire.close()
                receipt.update(status="completed",finished_utc=utc(),guest_process=int(pid.group(1)),ack=session.ack,
                               configuration=session.config,guest_stats=stats,run_id=m["run_id"],wire_sha256=sha(out/"exchange.jsonl.gz"),
                               motion_sha256=sha(out/"motion/receipt.json"))
                store(out/"native.json",receipt)
            hop.run(out/"motion",.001,True,session,finalize)
        return verify(out,build.executable(False),proof)
    except Exception as error:
        receipt.update(status="failed",error=safe_error(error),finished_utc=utc())
        store(out/"native.json",receipt)
        raise
    finally:
        if child is not None and child.poll() is None:
            child.terminate()
            child.wait(timeout=5)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out",type=Path,default=DEST)
    cli.add_argument("--owner-config",type=Path)
    cli.add_argument("--proof",type=Path,default=PROOF)
    cli.add_argument("--verify",action="store_true")
    cli.add_argument("--negative",action="store_true",help="Exercise portable verification on three privately mutated copies")
    cli.add_argument("--host-binary",type=Path)
    cli.add_argument("--write-review",action="store_true",help="Save independently verified recorded outcomes in the evidence directory")
    args=cli.parse_args()
    if not args.verify and not args.owner_config:cli.error("Supply the local owner config or use --verify")
    result=verify(args.out,args.host_binary,args.proof) if args.verify else acquire(args.out,args.owner_config,args.proof)
    if args.negative:negative_controls(args.out,args.proof)
    if args.write_review:store(args.out/"review.json",result)
    print(json.dumps(result))
