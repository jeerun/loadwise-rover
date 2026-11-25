"""Build or launch the surveyed single-carton reach and mast controller."""
import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess

from gazebo_bridge.shipping_pick_world import PLAN, plan, world
from scripts.host import compiler
from scripts.provenance import source_sha256

ROOT = Path(__file__).resolve().parents[1]
SOURCE = Path(__file__).with_suffix(".cpp")
STEPS = (.001, .0005, .002)
CASES = ("adapter", "flat")


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def paths(native):
    folder = ROOT / "build" / ("shipping-pick-qnx" if native else "shipping-pick-host")
    return folder, folder / ("picker" if native or os.name != "nt" else "picker.exe")


def header():
    spec = plan()
    registrations = [
        dict(step_s=step, case=case, world_sha256=digest(world(step, case))) for step in STEPS for case in CASES
    ]
    entries = ",\n".join('    Registration{"%s", %s}' % (r["world_sha256"], "true" if r["case"]=="adapter" else "false")
                         for r in registrations)
    source = ("#include <array>\nstruct Registration { const char* digest; bool open_channel; };\n"
              f"constexpr std::array<Registration, {len(registrations)}> models = {{\n{entries}\n}};\n")
    source += "constexpr char selected_slot[] = "+json.dumps(spec["slot"])+";\n"
    values = dict(period=spec["control_s"], reach_source=spec["reach_source_m"], reach_receiver=spec["reach_receiver_m"],
                  mast_lift=spec["mast_lift_m"], minimum_channel=spec["channel_min_m"], fork_mass=spec["fork_mass_kg"],
                  payload_mass=spec["carton_mass_kg"], gravity=spec["gravity_mps2"], reach_cap=spec["reach_force_limit_n"],
                  mast_cap=spec["mast_force_limit_n"], reach_slew=spec["reach_slew_mps"],
                  mast_slew=spec["mast_slew_mps"], support_top=spec["support_top_m"],
                  source_x=spec["carton_center_m"][0], source_y=spec["carton_center_m"][1], receiver_y=spec["receiver_xy_m"][1])
    source += "".join(f"constexpr double {k}={v:.17g};\n" for k,v in values.items())
    source += f"constexpr int samples={round(spec['duration_s']/spec['control_s'])};\n"
    return source.encode("ascii"),registrations


def source_identity():
    return dict(source_sha256_lf=source_sha256(SOURCE), plan_sha256=digest(PLAN.read_bytes()))


def build(native, override=None):
    folder,binary = paths(native)
    folder.mkdir(parents=True, exist_ok=True)
    include,models = header()
    (folder/"shipping_pick_registration.inc").write_bytes(include)
    cc = override or (shutil.which("q++") if native else compiler())
    require(cc, "Initialize the QNX SDP environment or specify the host compiler")
    options=(["-Vgcc_ntox86_64","-D_QNX_SOURCE"] if native else ["-static"])+[
        "-std=c++17","-O2","-Wall","-Wextra","-ffp-contract=off", "-I"+folder.relative_to(ROOT).as_posix(),
        SOURCE.relative_to(ROOT).as_posix(), "-o",binary.relative_to(ROOT).as_posix()]
    subprocess.run([str(cc),*options],cwd=ROOT,timeout=90,check=True)
    proof = dict(target="QNX x86_64" if native else "host",elf_sha256=digest(binary.read_bytes()),
                 header_sha256=digest(include), registrations=models, **source_identity(),flags=options,
                 compiler=subprocess.check_output([str(cc),"--version"],text=True).splitlines()[0])
    (folder/"build.json").write_bytes((json.dumps(proof,indent=2)+"\n").encode("utf-8"))
    print(proof["target"], proof["elf_sha256"], len(models), "registered worlds")


@contextmanager
def controller(owner, run, world_sha):
    from runtime.check_scout_arm import PROOF
    from runtime.scout_qnx import Session, deploy
    from runtime.takeover_qnx import live_target
    require(re.fullmatch("[a-z0-9-]{1,80}",run) is not None, "Invalid pick experiment ID")
    folder,binary = paths(bool(owner))
    proof = json.loads((folder/"build.json").read_bytes())
    include,models = header()
    require(proof["registrations"]==models and any(world_sha==r["world_sha256"] for r in models)
            and proof["header_sha256"]==digest(include) and proof["elf_sha256"]==digest(binary.read_bytes())
            and all(proof.get(k)==v for k,v in source_identity().items()),
            "Shipping pick controller does not match this shelf, plan or source; rebuild the controller")
    identity = dict(schema="loadwise-shipping-pick-controller/1",run_id=run,world_sha256=world_sha,build=proof,
                    mode="QNX" if owner else "HOST")
    if owner:
        target,_=live_target(owner,PROOF)
        program,returned=deploy(target,binary,proof["elf_sha256"])
        def launch(model):
            return target.ssh(f"exec {program} {run} {model}")
        identity.update(guest_identity=target.proof["guest_identity"],guest_elf_sha256=returned,
                        proof_sha256=digest(PROOF.read_bytes()))
    else:
        def launch(model):
            return [str(binary),run,model]
    rejected = subprocess.run(launch("0"*64),input=b"",capture_output=True,timeout=8)
    require(rejected.returncode==6 and not rejected.stdout,"Controller admitted an unknown world")
    identity["wrong_world_exit"] = rejected.returncode
    with subprocess.Popen(launch(world_sha),stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL) as proc:
        try:
            session = Session(proc,None)
            ready=session.receive().split()
            require(len(ready)==5 and ready[:4]==["LWSP1","READY",run,world_sha] and (not owner or int(ready[4])>1),
                    "Unregistered pick controller process")
            identity.update(ready=" ".join(ready),pid=int(ready[4]))
            yield session,identity
            proc.stdin.close()
            ending=session.receive()
            spec=plan()
            require(ending==f"LWSP1 END {run} {round(spec['duration_s']/spec['control_s'])}" and proc.wait(timeout=6)==0,
                    "Pick controller did not acknowledge every observation")
            identity.update(end=ending,status="complete")
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=6)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--qnx",action="store_true")
    cli.add_argument("--compiler")
    args=cli.parse_args()
    build(args.qnx,args.compiler)
