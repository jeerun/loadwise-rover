"""Run the registered Endurance v2 campaign against an owned native QNX guest."""
import argparse
import ipaddress
import json
from pathlib import Path
import re
import secrets
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gazebo_bridge.native_campaign import Target, ensure, trial, write_json
from runtime.target_proof import sha, trusted_identity, utc
from runtime.takeover_qnx import safe_error
from scripts.provenance import source_sha256
from sim.endurance import MODEL_ID, model_sha256

DEFAULT_PLAN = ROOT / "results/endurance-v2/native-plan.json"
BUILD_SOURCES = ["route_net/build.py", "route_net/endurance_law.hpp", "route_net/endurance_checks.cpp",
                 "route_net/law.hpp", "runtime/governord.cpp", "runtime/session.hpp",
                 "include/guardianlab/route_control.hpp", "sim/parameters.py", "sim/endurance.py", "sim/endurance-v2.json"]


def target_for(args):
    owner = json.loads(args.owner_config.read_bytes())
    return Target(argparse.Namespace(proof=args.proof, guest=ipaddress.IPv4Address(owner["guest"]),
                  user=owner["user"], ssh_port=int(owner.get("ssh_port",22)),
                  identity_file=Path(owner["identity_file"]), known_hosts=Path(owner["known_hosts"])))


def deploy(args):
    ensure(not args.deployment.exists(), "Choose a new deployment receipt; previous results are immutable")
    target = target_for(args)
    folder = ROOT / "build/endurance-v2/gcc_ntox86_64"
    digest = model_sha256()
    ensure(digest in (folder / "endurance_config.inc").read_text("ascii"), "Rebuild native service for current physical model")
    identity = subprocess.run(target.ssh("uname -s; uname -r; uname -m; uname -p"), check=True, capture_output=True, text=True, timeout=10)
    guest = trusted_identity(identity.stdout, "x86_64")
    ensure(guest == target.proof["guest_identity"], "Guest identity differs from pinned target proof")
    bundle = {n:sha(folder/n) for n in ("route_governord","route_checks")}
    remote = "/tmp/lw-endurance-" + secrets.token_hex(8)
    subprocess.run(target.ssh("umask 077 && mkdir " + remote), check=True, capture_output=True, timeout=12)
    # Individual scp operations bind two source artifacts to freshly downloaded guest bytes.
    targets = {}
    with tempfile.TemporaryDirectory(prefix="lw-native-endurance-") as temp:
        scp = ["scp","-B","-q",*target.options,"-P",target.port]
        for name in bundle:
            dest = target.destination + ":" + remote + "/" + name
            subprocess.run([*scp,str(folder/name), dest], check=True, capture_output=True, timeout=30)
            subprocess.run([*scp,dest,str(Path(temp)/name)], check=True, capture_output=True, timeout=30)
            targets[name] = sha(Path(temp)/name)
    ensure(targets == bundle, "Round-trip ELF hashes differ")
    command = "cd " + remote + " && chmod 700 route_checks route_governord && ./route_checks"
    checks = subprocess.run(target.ssh(command), check=True, capture_output=True, text=True, timeout=15)
    ensure("LW3 native model " + MODEL_ID + " " + digest in checks.stdout, "Native fixtures use a different calibration")
    args.deployment.parent.mkdir(parents=True, exist_ok=True)
    write_json(args.deployment, dict(schema="loadwise-endurance-deploy/1", status="passed", utc=utc(),
        source_revision=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip(),
        dirty=bool(subprocess.check_output(["git","status","--porcelain","--",*BUILD_SOURCES],cwd=ROOT)),
        source_sha256={name:source_sha256(ROOT/name) for name in BUILD_SOURCES},
        guest_identity=guest,model_id=MODEL_ID,model_sha256=digest,remote_directory=remote,
        original_guest_proof_sha256=sha(args.proof),local_elf_sha256=bundle,guest_roundtrip_sha256=targets,
        generated_header_sha256={n:source_sha256(folder/n) for n in ("endurance_config.inc","route_profiles.inc")},
        compile_command="python route_net/build.py --model endurance-v2 --qnx-target gcc_ntox86_64",
        compiler="QNX q++ -Vgcc_ntox86_64 -std=c++17 -O2 -D_QNX_SOURCE",
        native_fixture_command="./route_checks",native_fixture_exit=checks.returncode,native_fixture_output=checks.stdout.splitlines()))
    print("QNX verified ELF bundle", targets, flush=True)


def cases():
    plan = json.loads(DEFAULT_PLAN.read_bytes())
    step=plan["simulation"]["step_s"]
    selections = [(f"{p}-{y}",p,y,"mission",step) for y in plan["policies"] for p in plan["placements"]]
    selections.sort(key=lambda case: case[0]!="raised_offset-adaptive")
    return selections + [("raised_offset-adaptive-loss","raised_offset","adaptive","producer-loss",step),
                         ("raised_offset-adaptive-fine","raised_offset","adaptive","mission",plan["repeat"]["step_s"])]


def native_target(args):
    build = json.loads(args.deployment.read_bytes())
    remote = build["remote_directory"]
    ensure(re.fullmatch(r"/tmp/lw-endurance-[0-9a-f]{16}",remote) and
           build["schema"]=="loadwise-endurance-deploy/1" and build["status"]=="passed" and
           build["model_sha256"]==model_sha256()==json.loads(DEFAULT_PLAN.read_bytes())["model_sha256"]
           and sha(args.proof)==build["original_guest_proof_sha256"] and
           build["guest_roundtrip_sha256"]==build["local_elf_sha256"] and
           all(source_sha256(ROOT/name)==digest for name,digest in build["source_sha256"].items()),
           "Deployment differs from current source or target proof; rebuild and redeploy")
    target = target_for(args)
    target.remote_directory = remote
    target.expected = build["local_elf_sha256"]["route_governord"]
    return target, build


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--owner-config",type=Path,required=True)
    parser.add_argument("--proof",type=Path,default=ROOT/"results/native-recheck-20261124/proof02/proof.json")
    parser.add_argument("--deployment",type=Path,required=True)
    parser.add_argument("--deploy",action="store_true")
    parser.add_argument("--out",type=Path)
    parser.add_argument("--only",choices=[x[0] for x in cases()])
    parser.add_argument("--worker",action="store_true",help=argparse.SUPPRESS)
    args=parser.parse_args()
    if args.deploy:
        deploy(args)
        return 0
    if not args.out:
        parser.error("--out is required for a campaign")
    selected = [x for x in cases() if not args.only or args.only==x[0]]
    if args.worker:
        ensure(args.only and len(selected)==1, "Select exactly one worker case")
        name,args.profile,args.policy,args.scenario,step = selected[0]
        args.out = args.out / name
        args.capture_poses = True
        target, build = native_target(args)
        return trial(args,target=target,model_id=MODEL_ID,step_s=step,build_proof=build)
    args.out.mkdir(parents=True,exist_ok=True)
    (args.out/".gitattributes").write_bytes(b"* -text\n")
    results = []
    for name,*_ in selected:
        ensure(not (args.out/name).exists(), "Choose a new campaign output or select an unrun case: "+name)
        invocation = [sys.executable,str(Path(__file__).resolve()),"--worker","--only",name,
                      "--owner-config",str(args.owner_config.resolve()),"--proof",str(args.proof.resolve()),
                      "--deployment",str(args.deployment.resolve()),"--out",str(args.out.resolve())]
        status = subprocess.run(invocation,timeout=100).returncode
        results.append(dict(case=name,exit=status))
        write_json(args.out/("campaign-"+(args.only or "all")+".json"),dict(plan_sha256=source_sha256(DEFAULT_PLAN),
                   model_sha256=model_sha256(),trials=results))
        if status and not (args.out/name/"mission.json").is_file():
            break
    return int(len(results)!=len(selected) or any(r["exit"]!=0 for r in results))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        sys.exit(safe_error(exc))
