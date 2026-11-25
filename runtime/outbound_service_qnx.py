"""Build and acquire the factory Scout's service-approach wheel controller."""
import argparse
import gzip
import hashlib
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from gazebo_bridge.mixed_floor import write
from gazebo_bridge.outbound_service import PLAN,ROOT,read,run,sha,world_and_plant
from runtime.build_industrial_scout import ENTRY,header
from runtime.check_scout_arm import PROOF
from runtime.check_scout_qnx import SOURCES
from runtime.scout_qnx import Session
from runtime.takeover_qnx import live_target
from scripts.provenance import source_sha256

BUNDLE=ROOT/"build/outbound-service-qnx"
ID="scout-shoulder-v2-empty-service"
INPUTS=(*SOURCES,ENTRY,"include/loadwise/scout_status.hpp","runtime/build_industrial_scout.py","runtime/outbound_service_qnx.py")


def world_digest():
    return hashlib.sha256(world_and_plant(read(PLAN))[0]).hexdigest()


def build():
    inc=BUNDLE/"include"
    dest=inc/"loadwise"
    dest.mkdir(parents=True,exist_ok=True)
    digest=world_digest()
    (dest/"scout_balance.hpp").write_bytes(header())
    (inc/"industrial_scout_identity.inc").write_text(
        f'constexpr const char* industrial_model_id="{ID}";\nconstexpr const char* industrial_model_digest="{digest}";\n',
        encoding="ascii",newline="\n")
    compiler=shutil.which("q++")
    if not compiler:raise RuntimeError("Source the licensed QNX SDP 8.0 toolchain first")
    elf=BUNDLE/"scout_balance"
    flags=["-Vgcc_ntox86_64","-D_QNX_SOURCE","-std=c++17","-O2","-ffp-contract=off",
           "-I"+inc.relative_to(ROOT).as_posix(),"-Iinclude",ENTRY,"-o",elf.relative_to(ROOT).as_posix(),"-lslog2"]
    subprocess.run([compiler,*flags],cwd=ROOT,check=True)
    write(BUNDLE/"build.json",dict(target="gcc_ntox86_64",toolchain=subprocess.check_output([compiler,"--version"],text=True).splitlines()[0],
          flags=flags,model=ID,world_sha256=digest,elf_sha256=sha(elf),header_sha256=sha(dest/"scout_balance.hpp"),
          source_sha256_lf={k:source_sha256(ROOT/k) for k in INPUTS}))


def acquire(out,owner):
    if out.exists():raise FileExistsError(out)
    evidence=read(BUNDLE/"build.json")
    elf=BUNDLE/"scout_balance"
    digest=world_digest()
    if not (evidence["elf_sha256"]==sha(elf) and evidence["world_sha256"]==digest and
            evidence["source_sha256_lf"]=={k:source_sha256(ROOT/k) for k in INPUTS}):
        raise ValueError("Rebuild the model-bound QNX ELF")
    target,_=live_target(owner,PROOF)
    # The stage and binary are unique to this session. Unrelated target processes stay intact.
    from runtime.scout_qnx import deploy
    exe,downloaded=deploy(target,elf,evidence["elf_sha256"])
    ids=" --plant "+ID+" "+digest
    good=subprocess.run(target.ssh("exec "+exe+ids+" --identify"),capture_output=True,timeout=8)
    wrong=subprocess.run(target.ssh("exec "+exe+" --plant "+ID+" "+"0"*64+" --identify"),capture_output=True,timeout=8)
    if good.returncode or good.stdout.decode().strip()!="LWPLANT1 "+ID+" "+digest or wrong.returncode!=6 or wrong.stdout:
        raise ValueError("Native scene identity challenge failed")
    # The native journal lives briefly alongside the new physical directory, then moves inside.
    out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as scratch:
        journal=Path(scratch)/"wire.jsonl.gz"
        with subprocess.Popen(target.ssh("echo LWPROC1 $$ && exec "+exe+ids),stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL) as child, gzip.open(journal,"wt",encoding="ascii",newline="\n") as log:
            try:
                session=Session(child,log)
                pid=re.fullmatch(r"LWPROC1 ([1-9][0-9]*)",session.receive())
                if not pid:raise ValueError("Missing guest process identity")
                trial=run(out,read(PLAN),session)
                stats=session.finish()
                if int(stats["replies"])!=trial["physical_control_samples"]:raise ValueError("QNX missed a physical sample")
            finally:
                if child.poll() is None:
                    child.stdin.close()
                    child.terminate()
        journal.replace(out/"wire.jsonl.gz")
    receipt=dict(schema="loadwise-outbound-service-qnx/1",run_id=trial["run_id"],status="completed",mode="lockstep",
                 guest_identity=target.proof["guest_identity"],proof_sha256=sha(PROOF),build=evidence,elapsed_clocks="ipc in guest cycles converted to ns; round trip host monotonic ns; trajectory simulation seconds",
                 downloaded_guest_elf_sha256=downloaded,identity_reply=good.stdout.decode().strip(),wrong_scene_exit=wrong.returncode,
                 guest_pid=int(pid.group(1)),exit_code=child.returncode,configuration=session.config,ack=session.ack,stats=stats,
                 trial_sha256=sha(out/"trial.json"),wire_sha256=sha(out/"wire.jsonl.gz"))
    write(out/"native.json",receipt)
    return receipt


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--build",action="store_true",required=True)
    p.parse_args()
    build()
