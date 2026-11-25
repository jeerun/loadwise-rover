"""Build the existing Scout service with the configuration ceiling from the industrial wheel specification."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from runtime.check_scout_qnx import SOURCES, config_line, local_runner, registered_config
from scripts.host import compiler
from scripts.provenance import source_sha256
from sim.scout_shoulder_v2 import JOINT_EFFORT, MODEL, PAYLOADS, make_world

HERE="runtime/build_scout_shoulder.py"
BASE_HEADER="include/loadwise/scout_balance.hpp"
ENTRY="runtime/industrial_scout_entry.cpp"
EXTRA=(HERE,ENTRY,"runtime/build_industrial_scout.py","sim/scout_industrial_pickup.py","sim/scout_shoulder_v2.py","include/loadwise/scout_status.hpp")
def folder(mass,qnx):
    return ROOT/"build"/("shoulder-v2-"+str(int(mass))+"kg-"+("qnx" if qnx else "host"))

def host_elf(mass):
    return folder(mass,False)/("scout_balance.exe" if sys.platform=="win32" else "scout_balance")

from runtime.build_industrial_scout import header, operator_check

def specialization(mass):
    return dict(method="immutable shared Scout service with a model-specific wheel authority ceiling",
                ceiling_nm=JOINT_EFFORT["drive"],derived_header_sha256=hashlib.sha256(header()).hexdigest(),
                model_id=MODEL,payload_kg=mass,plant_sha256=plant_sha256(make_world(.001,mass)),
                source_lf_sha256={k:source_sha256(ROOT/k) for k in EXTRA})


def plant_sha256(world):
    tree=ET.fromstring(world).find("world")
    # Include the FREE specimen in the executable startup challenge. Keep the
    # integration timestep outside the signature, as it is checked separately.
    body=ET.Element("plant")
    for name in ("balance_scout","specimen","source_table"):
        model=tree.find(f"model[@name='{name}']")
        if model is None:raise ValueError("Missing registered body "+name)
        body.append(model)
    return hashlib.sha256(ET.tostring(body,encoding="utf8")).hexdigest()

def identity_args(world):
    return ["--plant",MODEL,plant_sha256(world)]

def identity_checks(runner,mass):
    args=identity_args(make_world(.001,mass))
    msg=runner(args+["--identify"],b"")
    if msg.returncode or msg.stdout.decode("ascii").splitlines()!=["LWPLANT1 "+args[1]+" "+args[2]]:
        raise ValueError("Shoulder governor lacks this registered plant and payload")
    checks={"identity":msg.stdout.decode("ascii").strip()}
    other_mass=next(m for m in PAYLOADS if m!=mass)
    wrong_load=identity_args(make_world(.001,other_mass))
    for key,values in (("missing",[]),("wrong_model",[args[0],"scout-industrial-pickup-v1",args[2]]),
                       ("wrong_digest",[args[0],args[1],"0"*64]),("other_payload",wrong_load)):
        result=runner(values,b"")
        if result.returncode!=6 or result.stdout:raise ValueError("Governor accepted an unregistered physical configuration")
        checks[key]=dict(exit=result.returncode,output_bytes=len(result.stdout))
    return checks

def build(qnx,mass):
    dest=folder(mass,qnx)
    derived=dest/"include/loadwise"
    derived.mkdir(parents=True,exist_ok=True)
    (derived/"scout_balance.hpp").write_bytes(header())
    identifiers=identity_args(make_world(.001,mass))
    (derived.parent/"industrial_scout_identity.inc").write_text(
        f'constexpr const char* industrial_model_id = "{identifiers[1]}";\n'
        f'constexpr const char* industrial_model_digest = "{identifiers[2]}";\n',
        encoding="ascii",newline="\n")
    cc=shutil.which("q++") if qnx else compiler()
    if not cc:raise ValueError("Source QNX SDP for the native build or install the portable C++ compiler")
    target="gcc_ntox86_64" if qnx else "host"
    exe=dest/("scout_balance.exe" if not qnx and sys.platform=="win32" else "scout_balance")
    flags=["-std=c++17","-O2","-Wall","-Wextra","-I"+(dest/"include").relative_to(ROOT).as_posix(),"-Iinclude","-ffp-contract=off"]
    if qnx:flags=["-Vgcc_ntox86_64","-D_QNX_SOURCE",*flags]
    elif sys.platform=="win32":flags.append("-static")
    args=[str(cc),*flags,ENTRY,"-o",exe.relative_to(ROOT).as_posix(),*(["-lslog2"] if qnx else [])]
    subprocess.run(args,cwd=ROOT,check=True)
    rec=dict(target=target,compiler=Path(cc).name,compiler_version=subprocess.check_output([cc,"--version"],text=True).splitlines()[0],
             flags=flags,source_lf_sha256={k:source_sha256(ROOT/k) for k in SOURCES},specialization=specialization(mass),
             binary_sha256=hashlib.sha256(exe.read_bytes()).hexdigest())
    if not qnx:
        raw=local_runner(exe)
        rec["identity_fixtures"]=identity_checks(raw,mass)
        rec["wheel_authority_fixture"]=operator_check(lambda args,data:raw(identifiers+args,data))
    (dest/"scout-build.json").write_text(json.dumps(rec,indent=2)+"\n",encoding="utf8",newline="\n")
    print(json.dumps(rec))


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--qnx",action="store_true")
    ap.add_argument("--mass",type=float,choices=PAYLOADS,default=1.)
    args=ap.parse_args()
    build(args.qnx,args.mass)
