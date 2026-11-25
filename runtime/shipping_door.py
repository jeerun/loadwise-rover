"""Build a world-bound shipping interlock and start it on the host or QNX 8 target."""
import argparse
import hashlib
from pathlib import Path
import shutil
import subprocess

from gazebo_bridge.mixed_floor import write
from gazebo_bridge.mixed_floor_world import read, sha
from runtime.check_scout_arm import PROOF
from runtime.scout_qnx import deploy
from runtime.takeover_qnx import live_target
from scripts.host import compiler
from scripts.provenance import source_sha256
from sim.shipping_door import ROOT, SITE, PIN_STROKE, site, world

CPP="runtime/shipping_door.cpp"


def bundle(native):
    return ROOT/"build"/("shipping-door-qnx" if native else "shipping-door-host")


def build(native):
    folder=bundle(native);folder.mkdir(exist_ok=True,parents=True);data=site()["door"]
    worlds=[hashlib.sha256(world(dt)).hexdigest() for dt in (.001,.0005)]
    constants=dict(gate_x=data["center_xy_m"][0],gate_y=data["center_xy_m"][1],start_x=data["start_x_m"],
                   exit_x=data["exit_x_m"],wait_x=data["wait_x_m"],clear_width=data["clear_width_m"],
                   pin_stroke=PIN_STROKE,closed_bottom=data["closed_bottom_m"],travel=data["stroke_m"])
    inc=folder/"shipping_door_model.inc"
    inc.write_text(f'constexpr char world1[]="{worlds[0]}", world05[]="{worlds[1]}";\n'+
                   "".join(f"constexpr double {k}={v:.17g};\n" for k,v in constants.items()),encoding="ascii",newline="\n")
    cc=shutil.which("q++") if native else compiler()
    if not cc:raise RuntimeError("Activate QNX SDP 8 for the target or install the registered C++17 host toolchain.")
    binary=folder/("arbiter" if native else "arbiter.exe")
    args=(["-Vgcc_ntox86_64","-D_QNX_SOURCE"] if native else ["-static"])+[
        "-std=c++17","-Wall","-Wextra","-O2","-I"+folder.relative_to(ROOT).as_posix(),CPP,"-o",binary.relative_to(ROOT).as_posix()]
    subprocess.run([str(cc),*args],cwd=ROOT,check=True)
    write(folder/"build.json",dict(schema="loadwise-shipping-door-build/1",target="gcc_ntox86_64" if native else "host",
          compiler=subprocess.check_output([str(cc),"--version"],text=True).splitlines()[0],flags=args,
          elf_sha256=sha(binary),world_sha256=worlds,site_sha256=sha(SITE),header_sha256=sha(inc),
          source_sha256_lf=source_sha256(ROOT/CPP)))


def service(owner,sdf,rid):
    native=owner is not None;folder=bundle(native);p=read(folder/"build.json");binary=folder/("arbiter" if native else "arbiter.exe")
    digest=hashlib.sha256(sdf).hexdigest()
    if digest not in p["world_sha256"] or sha(SITE)!=p["site_sha256"] or sha(binary)!=p["elf_sha256"] or p["source_sha256_lf"]!=source_sha256(ROOT/CPP):
        raise ValueError("Unregistered door controller, world or shipping cell")
    receipt=dict(schema="loadwise-shipping-door-controller/1",run_id=rid,world_sha256=digest,build=p,mode="QNX" if native else "HOST")
    if native:
        target,_=live_target(owner,PROOF);remote,actual=deploy(target,binary,p["elf_sha256"])
        cmd=lambda h:target.ssh("exec "+remote+" "+rid+" "+h)
        receipt.update(guest_identity=target.proof["guest_identity"],verified_elf_sha256=actual,proof_sha256=sha(PROOF))
    else:cmd=lambda h:[str(binary),rid,h]
    prefix=f"LWDOOR1 {rid} {digest} "
    valid=prefix+"1 .02 39.6 0 40.16 39.08 .84 1.82 1.18 0 0 0 0\n"
    tests={}
    for name,challenge,input_,expected in (("world","0"*64,"",0),("duplicate",digest,valid+valid,1),
                                            ("stale",digest,valid.replace("1 .02","1 .04"),0),
                                            ("reversed-body",digest,valid.replace("40.16 39.08","39.08 40.16"),0),
                                            ("nonfinite",digest,valid.replace(" .84 "," nan "),0),
                                            ("infinity",digest,valid.replace(" .84 "," inf "),0),
                                            ("malformed",digest,valid.replace(" .84 "," 0.84x "),0)):
        proc=subprocess.run(cmd(challenge),input=input_,text=True,capture_output=True,timeout=12)
        accepted=sum(line.startswith("LWDOOR1 C ") for line in proc.stdout.splitlines())
        if proc.returncode==0 or accepted!=expected:raise RuntimeError("Controller failed registration probe "+name)
        tests[name]=dict(exit=proc.returncode,accepted=accepted,input=input_,output=proc.stdout.splitlines())
    receipt["rejected_probes"]=tests
    regression=valid.replace(" 0 0 0 0\n"," 0 0 1.364509167020559e-308 0\n")
    ret=subprocess.run(cmd(digest),input=regression,text=True,capture_output=True,timeout=10)
    if ret.returncode!=0 or len([s for s in ret.stdout.splitlines() if s.startswith("LWDOOR1 C ")])!=1:
        raise RuntimeError("Controller rejected a physically valid settled sensor")
    receipt["accepted_probes"]={"subnormal-position":dict(input=regression,output=ret.stdout.splitlines(),exit=ret.returncode)}
    return subprocess.Popen(cmd(digest),stdin=subprocess.PIPE,stdout=subprocess.PIPE,encoding="ascii",text=True,bufsize=1),receipt


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__);cli.add_argument("--qnx",action="store_true")
    build(cli.parse_args().qnx)
