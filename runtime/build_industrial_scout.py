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
from sim.scout_industrial_pickup import JOINT_EFFORT, MODEL, make_world

HERE="runtime/build_industrial_scout.py"
BASE_HEADER="include/loadwise/scout_balance.hpp"
ENTRY="runtime/industrial_scout_entry.cpp"
EXTRA=(HERE,ENTRY,"sim/scout_industrial_pickup.py","include/loadwise/scout_status.hpp")
TARGET_FOLDER=ROOT/"build/industrial-scout-qnx"
HOST_FOLDER=ROOT/"build/industrial-scout-host"
HOST_ELF=HOST_FOLDER/("scout_balance.exe" if sys.platform=="win32" else "scout_balance")


def header():
    """The historical micro header has a literal 1 Nm ceiling. Change that operand only."""
    source=(ROOT/BASE_HEADER).read_text(encoding="utf8")
    old="torque_limit_nm > 0.0 && torque_limit_nm <= 1.0"
    if source.count(old)!=1:
        raise ValueError("Inspect the upstream Scout configuration contract before rebuilding this target")
    return source.replace(old,f"torque_limit_nm > 0.0 && torque_limit_nm <= {JOINT_EFFORT['drive']:.1f}").encode("utf8")


def specialization():
    return dict(method="immutable shared Scout service with a model-specific wheel authority ceiling",
                ceiling_nm=JOINT_EFFORT["drive"],derived_header_sha256=hashlib.sha256(header()).hexdigest(),
                model_id=MODEL,robot_sha256=robot_sha256(make_world(.001)),
                source_lf_sha256={k:source_sha256(ROOT/k) for k in EXTRA})


def robot_sha256(world):
    robot=ET.fromstring(world).find("world/model[@name='balance_scout']")
    if robot is None:raise ValueError("Missing articulated industrial Scout")
    return hashlib.sha256(ET.tostring(robot,encoding="utf8")).hexdigest()


def identity_args(world):
    return ["--plant",MODEL,robot_sha256(world)]


def identity_checks(runner):
    args=identity_args(make_world(.001))
    msg=runner(args+["--identify"],b"")
    if msg.returncode or msg.stdout.decode("ascii").splitlines()!=["LWPLANT1 "+args[1]+" "+args[2]]:
        raise ValueError("Compiled industrial Scout model identity is not the requested one")
    checks={"identity":msg.stdout.decode("ascii").strip()}
    for key,values in (("missing",[]),("wrong_model",[args[0],"scout-pivot-pickup-v1",args[2]]),
                       ("wrong_digest",[args[0],args[1],"0"*64])):
        result=runner(values,b"")
        if result.returncode!=6 or result.stdout:raise ValueError("Industrial firmware accepted a mismatched physical model")
        checks[key]=dict(exit=result.returncode,output_bytes=len(result.stdout))
    return checks


def operator_check(runner):
    values=registered_config()
    tested={}
    for torque in (JOINT_EFFORT["drive"],JOINT_EFFORT["drive"]+.001):
        values[4]=torque
        result=runner([], (config_line("wheels",values)+"\n").encode("ascii"))
        accepted=result.returncode==0 and result.stdout.startswith(b"LWSACK1 ")
        if accepted!=(torque==JOINT_EFFORT["drive"]):
            raise ValueError("Compiled wheel authority differs from the rated actuator")
        tested[str(torque)]=dict(accepted=accepted,exit=result.returncode)
    return tested


def build(qnx):
    dest=TARGET_FOLDER if qnx else HOST_FOLDER
    derived=dest/"include/loadwise"
    derived.mkdir(parents=True,exist_ok=True)
    (derived/"scout_balance.hpp").write_bytes(header())
    identifiers=identity_args(make_world(.001))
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
             flags=flags,source_lf_sha256={k:source_sha256(ROOT/k) for k in SOURCES},specialization=specialization(),
             binary_sha256=hashlib.sha256(exe.read_bytes()).hexdigest())
    if not qnx:
        raw=local_runner(exe)
        rec["identity_fixtures"]=identity_checks(raw)
        rec["wheel_authority_fixture"]=operator_check(lambda args,data:raw(identifiers+args,data))
    (dest/"scout-build.json").write_text(json.dumps(rec,indent=2)+"\n",encoding="utf8",newline="\n")
    print(json.dumps(rec))


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--qnx",action="store_true")
    build(ap.parse_args().qnx)
