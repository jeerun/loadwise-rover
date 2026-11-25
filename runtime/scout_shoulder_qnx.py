"""Run and audit the native wheel governor on the 1 kg industrial Scout pickup."""
import argparse
import gzip
import json
import math
from pathlib import Path
import re
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from gazebo_bridge.scout_shoulder_control import derive_plant
from runtime.build_scout_shoulder import folder as build_dir, host_elf, identity_args, identity_checks, operator_check, specialization
from runtime.check_scout_arm import PROOF
from runtime.check_scout_qnx import CONFIG_FIELDS, GUEST_CHECKS, HOST_BINARY, SOURCES, ReferenceLaw, config_line, exercise, local_runner, parse_command, sample_line
from runtime.scout_qnx import Session, deploy
from runtime.scout_pivot_qnx import read, rows, require, store
from runtime.takeover_qnx import live_target, safe_error
from runtime.target_proof import sha, utc
from scripts.provenance import source_sha256
from sim import scout_shoulder_v2 as rig

PLAN=ROOT/"results/scout-shoulder-v2/plan.json"


def physical(folder):
    motion=read(folder/"receipt.json")
    require(motion["schema"]=="loadwise-scout-shoulder-grip/1" and motion["model"]==rig.MODEL and
            motion["plan_sha256"]==sha(PLAN),"Unexpected industrial plant or test plan")
    world=(folder/"world.sdf").read_bytes()
    require(world==rig.make_world(motion["step_s"],motion["mass_g"]/1000),"Industrial SDF differs from canonical actuators or geometry")
    plant=derive_plant(world)
    require(plant.mechanics==motion["mechanics"] and plant.masses["specimen"]==motion["mass_g"]/1000 in rig.PAYLOADS,"Different physical mass model")
    for path,v in motion["source_sha256_lf"].items():
        require(v==source_sha256(ROOT/path),"Physical source changed: "+path)
    for path,v in motion["recorded_sha256"].items():
        require(v==sha(folder/path),"Recording changed: "+path)
    return motion,plant


def verify(folder,proof=PROOF,host_binary=None):
    r=read(folder/"native.json")
    m,plant=physical(folder/"motion")
    mass=plant.masses["specimen"]
    host_binary=host_binary or host_elf(mass)
    require(r["status"]=="completed" and r["schema"]=="loadwise-shoulder-grip-qnx/1" and
            m["run_id"]==r["run_id"] and m["decision_owner"]=="QNX wheel torque","Incomplete native industrial record")
    require(r["guest_identity"]==read(proof)["guest_identity"] and r["proof_sha256"]==sha(proof)
            and r["guest_identity"]["system"]=="QNX" and r["guest_identity"]["release"]=="8.0.0","Incorrect native target")
    require(r["build"]["target"]=="gcc_ntox86_64" and r["build"]["source_lf_sha256"]==
            {k:source_sha256(ROOT/k) for k in SOURCES} and
            r["build"]["binary_sha256"]==r["downloaded_guest_elf_sha256"] and
            r["build"]["specialization"]==specialization(mass),"Changed QNX wheel governor")
    ids=identity_args((folder/"motion/world.sdf").read_bytes())
    local=local_runner(host_binary)
    require(r["identity_args"]==ids and r["identity_fixtures"]==identity_checks(local,mass) and
            r["wheel_authority_fixture"]==operator_check(lambda args,data:local(ids+args,data)),
            "Native/portable model identity or wheel ceilings differ")
    for name,v in r["artifact_sha256"].items():
        require(sha(folder/name)==v,"Native artifact differs: "+name)
    require(r["host_gate"]["world_sha256"]==m["recorded_sha256"]["world.sdf"] and
            r["host_gate"]["run_id"]!=m["run_id"] and all(r["host_gate"]["gate"].values()),"Missing prior host qualification")
    require(r["acknowledgement"]["governor_process"]==r["process"]!=r["acknowledgement"]["intake_process"] and
            r["acknowledgement"]["transport"]=="neutrino-msg" and all(r["guest_checks"][k]==v for k,v in GUEST_CHECKS.items()),
            "No proof of distinct guest processes and genuine Neutrino IPC")
    config=plant.config
    require(r["configuration"]["request"]==config_line("wheels",config) and
            config==[r["configuration"]["values"][k] for k in CONFIG_FIELDS],"Gains differ from actual industrial SDF")
    law=ReferenceLaw("wheels",config)
    packets=rows(folder/"exchange.jsonl.gz")
    samples=rows(folder/"motion/control.ndjson.gz")
    n=len(packets)
    require(n==len(samples)==m["control_samples"]==r["guest_ipc"]["samples"]==round(read(PLAN)["horizon_s"]/config[5]),
            "Incomplete or cross-session industrial wheel trace")
    for tick,(pkt,sample) in enumerate(zip(packets,samples,strict=True),1):
        s=sample
        values=(s["time_s"],s["x_m"],s["axle_vx_mps"],s["pitch_rad"],s["pitch_rate_radps"],0.,0.,
                s["pitch_rad"],s["shell_gap_m"],0.,s["wheel_gap_m"],0.,0.)
        require(pkt["tick"]==s["tick"]==tick and pkt["request"]==sample_line(tick,values),"Request mismatches physical state")
        require(pkt["reply"]==law.command(tick,values),"Unexpected native wheel response")
        command=parse_command(pkt["reply"])
        forces=s["applied_efforts"]
        require(command["phase"]=="handling" and command["wheel_torque_nm"]==s["wheel_torque_nm"]==
                forces["left_drive"]==forces["right_drive"],"Native torque did not reach both wheels")
        require(all(abs(val)<=plant.limits[key] for key,val in forces.items()),"Physical actuator exceeds its limit")
    stdin="\n".join([r["configuration"]["request"],*(p["request"] for p in packets)])+"\n"
    replay=local(ids,stdin.encode("ascii"))
    require(replay.returncode==0 and replay.stdout.decode("ascii").splitlines()[1:-1]==[p["reply"] for p in packets],
            "Host build could not reproduce the QNX commands")
    return dict(run_id=m["run_id"],commands=n,joined_to_both_wheels=n,host_cpp_equal=n,
                mass_kg=plant.mechanics["unloaded_mass_kg"],payload_kg=plant.masses["specimen"],gate=m["gate"])


def acquire(args,gate,simulate,schema,phase):
    """Record a physical industrial study driven by one verified guest wheel-governor session."""
    require(all(gate["gate"].values()),"Host qualification failed for this physical experiment")
    require(not args.out.exists(),"Output already exists")
    mass=gate["mass_g"]/1000
    args.bundle=args.bundle or build_dir(mass,True)
    build=read(args.bundle/"scout-build.json")
    elf=args.bundle/"scout_balance"
    require(sha(elf)==build["binary_sha256"] and build["target"]=="gcc_ntox86_64" and "-ffp-contract=off" in build["flags"] and
            build["specialization"]==specialization(mass) and
            build["source_lf_sha256"]=={k:source_sha256(ROOT/k) for k in SOURCES},"Invalid QNX build")
    target,_=live_target(args.owner_config,args.proof)
    executable,readback=deploy(target,elf,build["binary_sha256"])
    def raw_guest(argv,payload):
        return subprocess.run(target.ssh("exec "+executable+"".join(" "+a for a in argv)),input=payload,
                              capture_output=True,timeout=40)
    host_world=(args.host_gate/"world.sdf").read_bytes()
    ids=identity_args(host_world)
    require(ids==identity_args(rig.make_world(gate["step_s"],mass)) and
            gate["recorded_sha256"]["world.sdf"]==sha(args.host_gate/"world.sdf"),"Unqualified robot for industrial governor")
    identity=identity_checks(raw_guest,mass)
    def test_guest(argv,payload):
        return raw_guest(ids+argv,payload)
    fixtures=exercise(test_guest,qnx=True)
    args.out.mkdir(parents=True,exist_ok=False)
    r=dict(schema=schema,status="started",started_utc=utc(),model=rig.MODEL,
           phase=phase,decision_owner="QNX 8 final balancing torque for both drive wheels",
           hand_owner=gate["hand_owner"],interface="LWSCFG1 wheels; LWSCOUT1 lockstep 100 Hz simulation samples over SSH",
           model_binding="Both the host and native process check the articulated robot, specimen inertia and fixture identity before motion.",
           build=build,downloaded_guest_elf_sha256=readback,guest_identity=target.proof["guest_identity"],
           proof_sha256=sha(args.proof),adapter_sha256_lf=source_sha256(Path(__file__)),guest_checks=fixtures,
           wheel_authority_fixture=operator_check(test_guest),identity_args=ids,identity_fixtures=identity,
           host_gate=dict(run_id=gate["run_id"],world_sha256=gate["recorded_sha256"]["world.sdf"],
                          receipt_sha256=sha(args.host_gate/"receipt.json"),gate=gate["gate"]))
    store(args.out/"native.json",r)
    child=None
    try:
        child=subprocess.Popen(target.ssh("echo LWPROC1 $$ && exec "+executable+" "+" ".join(ids)),stdin=subprocess.PIPE,
                               stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
        with gzip.open(args.out/"exchange.jsonl.gz","wt",encoding="ascii",newline="\n") as stream:
            session=Session(child,stream)
            pid=re.fullmatch(r"LWPROC1 ([1-9][0-9]*)",session.receive())
            require(pid,"Missing launching guest PID")
            m=simulate(args.out/"motion",gate["step_s"],session,mass=mass)
            stat=session.finish()
        times=sorted(session.roundtrips_ns)
        require(len(times)==m["control_samples"]==int(stat["replies"]),"Truncated genuine native session")
        paths=["exchange.jsonl.gz","motion/receipt.json",*("motion/"+k for k in m["recorded_sha256"])]
        r.update(status="completed",finished_utc=utc(),run_id=m["run_id"],step_s=m["step_s"],process=int(pid.group(1)),
                 configuration=session.config,acknowledgement=session.ack,
                 guest_ipc={"samples":int(stat["ipc_samples"]),**{k+"_ns":int(stat["ipc_"+k+"_ns"]) for k in ("min","mean","max")}},
                 host_roundtrip_ms={k:times[math.ceil(q*len(times))-1]/1e6 for k,q in (("p50",.5),("p95",.95),("max",1))},
                 artifact_sha256={k:sha(args.out/k) for k in paths})
        store(args.out/"native.json",r)
        return r
    except Exception as e:
        r.update(status="failed",error=safe_error(e),finished_utc=utc())
        store(args.out/"native.json",r);raise
    finally:
        if child and child.poll() is None:
            child.terminate();child.wait(timeout=5)


def run(args):
    from gazebo_bridge.scout_shoulder_pickup import run as simulate
    gate,_=physical(args.host_gate)
    require(gate["decision_owner"]=="Host reference wheel torque","Pickup host qualification has the wrong producer")
    acquire(args,gate,simulate,"loadwise-shoulder-grip-qnx/1","static industrial pickup")
    return verify(args.out,args.proof,args.host_binary)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out",type=Path,required=True)
    cli.add_argument("--verify",action="store_true")
    cli.add_argument("--host-gate",type=Path)
    cli.add_argument("--owner-config",type=Path)
    cli.add_argument("--proof",type=Path,default=PROOF)
    cli.add_argument("--bundle",type=Path,default=None)
    cli.add_argument("--host-binary",type=Path,default=None)
    args=cli.parse_args()
    if not args.verify and not (args.host_gate and args.owner_config):cli.error("Supply --host-gate and --owner-config")
    try:print(json.dumps(verify(args.out,args.proof,args.host_binary) if args.verify else run(args)))
    except Exception as exc:sys.exit(safe_error(exc))
