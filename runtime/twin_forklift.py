"""Build and invoke the registered host/QNX two-bay mast controller."""
import argparse
from contextlib import contextmanager
import json
from pathlib import Path
import shutil
import subprocess

from gazebo_bridge.twin_forklift_world import PLAN, ROOT, plan, sha, world
from scripts.provenance import source_sha256
from sim.forklift_world import PALLET_X, PICKUP_X

SOURCE = ROOT/"runtime/twin_forklift.cpp"


def build(native, compiler):
    spec = plan()
    base = ROOT/"build"/("twin-forklift-qnx" if native else "twin-forklift-host")
    base.mkdir(parents=True, exist_ok=True)
    binary = base/("mast" if native else "mast.exe")
    models = [sha(world(step, offset)) for step in spec["physics_steps_s"] for offset in (False,True)]
    header = "const std::string worlds[]={"+",".join(map(json.dumps,models))+"};\n"
    for name, values in (("start",spec["start_s"]),("high",spec["height_m"]),("down",spec["lower_start_s"])):
        header += f"constexpr double {name}[]={{"+",".join(map(str,values))+"};\n"
    const = dict(period=spec["control_s"], ramp=spec["rise_duration_s"], effort=spec["max_effort_n"],
                 expected_dx=PALLET_X-PICKUP_X, x_tolerance=spec["longitudinal_tolerance_m"],
                 y_tolerance=spec["lateral_tolerance_m"])
    header += "".join(f"constexpr double {k}={v:.17g};\n" for k,v in const.items())
    header += f"constexpr int samples={round(spec['duration_s']/spec['control_s'])};\n"
    (base/"twin_registration.inc").write_bytes(("#include <string>\n"+header).encode("ascii"))
    cc = compiler or shutil.which("q++" if native else "clang++")
    if not cc:
        raise ValueError("Initialize the QNX SDP or specify --compiler")
    flags = (["-Vgcc_ntox86_64","-D_QNX_SOURCE"] if native else ["-static"]) + ["-std=c++17","-O2","-ffp-contract=off",
        "-I"+base.relative_to(ROOT).as_posix(),"runtime/twin_forklift.cpp","-o",binary.relative_to(ROOT).as_posix()]
    subprocess.run([cc,*flags],cwd=ROOT,check=True)
    proof = dict(target="QNX x86_64" if native else "host", elf_sha256=sha(binary.read_bytes()),
        source_sha256_lf=source_sha256(SOURCE),plan_sha256=sha(PLAN.read_bytes()), world_hashes=models,
        compiler=subprocess.check_output([cc,"--version"],text=True).splitlines()[0], flags=flags,
        header_sha256=sha((base/"twin_registration.inc").read_bytes()))
    (base/"build.json").write_bytes((json.dumps(proof,indent=2)+"\n").encode())
    print(proof["target"],proof["elf_sha256"])


@contextmanager
def controller(owner, run, digest):
    from runtime.scout_qnx import Session, deploy
    from runtime.takeover_qnx import live_target
    from runtime.check_scout_arm import PROOF
    base=ROOT/"build"/("twin-forklift-qnx" if owner else "twin-forklift-host")
    binary=base/("mast" if owner else "mast.exe")
    proof=json.loads((base/"build.json").read_bytes())
    if (digest not in proof["world_hashes"] or proof["elf_sha256"]!=sha(binary.read_bytes())
        or proof["plan_sha256"]!=sha(PLAN.read_bytes()) or proof["source_sha256_lf"]!=source_sha256(SOURCE)):
        raise ValueError("Unregistered controller, world or schedule")
    identity=dict(build=proof,run_id=run,world_sha256=digest)
    if owner:
        target,_=live_target(owner,PROOF)
        remote,returned=deploy(target,binary,proof["elf_sha256"])
        launch=lambda args: target.ssh("exec "+remote+" "+" ".join(args))
        identity.update(guest_identity=target.proof["guest_identity"],guest_elf_sha256=returned,proof_sha256=sha(PROOF.read_bytes()))
    else:
        launch=lambda args: [str(binary),*args]
    bad=subprocess.run(launch([run,"0"*64]),capture_output=True,timeout=8)
    if bad.returncode!=6 or bad.stdout:
        raise ValueError("Wrong-world challenge failed")
    identity["wrong_world_exit"]=bad.returncode
    proc=subprocess.Popen(launch([run,digest]),stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
    try:
        io=Session(proc,None)
        ready=io.receive().split()
        if len(ready)!=5 or ready[:4]!=["LWTWIN1","READY",run,digest] or (owner and int(ready[4])<=1):
            raise ValueError("Invalid controller identity")
        identity.update(ready=" ".join(ready),pid=int(ready[4]))
        yield io,identity
        proc.stdin.close()
        ending=io.receive()
        if ending!=f"LWTWIN1 END {run} {round(plan()['duration_s']/plan()['control_s'])}" or proc.wait(timeout=6)!=0:
            raise ValueError("Controller ended without confirming every sample")
        identity.update(end=ending,status="complete")
    finally:
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=6)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--qnx", action="store_true")
    cli.add_argument("--compiler")
    args=cli.parse_args()
    build(args.qnx,args.compiler)
