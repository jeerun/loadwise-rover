"""Build and verify the same floor-elevator interlock on host or QNX x86_64."""
import argparse
import hashlib
from pathlib import Path
import shutil
import subprocess
import xml.etree.ElementTree as ET

from gazebo_bridge.mixed_floor import write
from gazebo_bridge.mixed_floor_world import read,sha
from sim.floor_lift import build as world,ROOT,settings,PLAN
from scripts.provenance import source_sha256

SRC="runtime/floor_lift.cpp"
def build(qnx=False,compiler=None):
    p=settings();g=p["gates"]
    base=ROOT/"build"/("floor-lift-qnx" if qnx else "floor-lift-host");base.mkdir(exist_ok=True,parents=True)
    binary=base/("arbiter" if qnx else "arbiter.exe")
    h1,h2=[hashlib.sha256(world(step)).hexdigest() for step in (.001,.0005)]
    header=f'constexpr char world_1ms[]="{h1}",world_fine[]="{h2}";\n'
    values=dict(center_allow=g["max_board_centre_error_m"],start_speed=g["max_chassis_speed_to_start_mps"],
                min_still=g["min_stationary_time_s"],travel=p["platform_max_stroke_m"],
                base_height=p["platform_low_top_m"]+p["cargo_deck_above_floor_m"])
    header+="".join(f"constexpr double {k}={v:.17g};\n" for k,v in values.items())
    inc=base/"floor_lift_model.inc";inc.write_text(header,encoding="ascii",newline="\n")
    cc=compiler or shutil.which("q++" if qnx else "clang++")
    if not cc:raise ValueError("Initialize QNX SDP or provide the host C++ compiler via --compiler.")
    flags=(["-Vgcc_ntox86_64","-D_QNX_SOURCE"] if qnx else [])+["-std=c++17","-O2","-I"+base.relative_to(ROOT).as_posix(),SRC,"-o",binary.relative_to(ROOT).as_posix()]
    subprocess.run([cc,*flags],cwd=ROOT,check=True)
    proof=dict(schema="loadwise-floor-lift-build/1",target="QNX 8.0 x86_64" if qnx else "host",elf_sha256=sha(binary),
               toolchain=subprocess.check_output([cc,"--version"],text=True).splitlines()[0],flags=flags,header_sha256=sha(inc),
               world_hashes={".001":h1,".0005":h2},plan_sha256=sha(PLAN),source_sha256_lf={f:source_sha256(ROOT/f) for f in [SRC,"runtime/floor_lift_station.py","sim/floor_lift.py"]})
    write(base/"build.json",proof)
    return binary,proof

def service(owner,world_bytes,run):
    native=owner is not None
    base=ROOT/"build"/("floor-lift-qnx" if native else "floor-lift-host")
    binary=base/("arbiter" if native else "arbiter.exe");proof=read(base/"build.json")
    digest=hashlib.sha256(world_bytes).hexdigest()
    if sha(binary)!=proof["elf_sha256"] or digest not in proof["world_hashes"].values() or sha(PLAN)!=proof["plan_sha256"]:
        raise ValueError("Build does not match this station and solver configuration")
    receipt=dict(build=proof,world_sha256=digest)
    if native:
        from runtime.takeover_qnx import live_target
        from runtime.check_scout_arm import PROOF
        from runtime.scout_qnx import deploy
        target,_=live_target(owner,PROOF);exe,actual=deploy(target,binary,proof["elf_sha256"])
        args=target.ssh("exec "+exe+" "+run+" "+digest)
        wrong=target.ssh("exec "+exe+" "+run+" "+"0"*64)
        receipt.update(guest_identity=target.proof["guest_identity"],target_proof_sha256=sha(PROOF),downloaded_guest_elf_sha256=actual)
    else:args=[str(binary),run,digest];wrong=[str(binary),run,"0"*64]
    challenge=subprocess.run(wrong,capture_output=True,timeout=8)
    if challenge.returncode!=6 or challenge.stdout:raise ValueError("Station accepted the wrong world")
    receipt["invalid_world_exit"]=challenge.returncode
    return subprocess.Popen(args,stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,encoding="ascii",bufsize=1),receipt

if __name__=="__main__":
    cli=argparse.ArgumentParser();cli.add_argument("--qnx",action="store_true");cli.add_argument("--compiler")
    args=cli.parse_args()
    print(build(args.qnx,args.compiler)[1])
