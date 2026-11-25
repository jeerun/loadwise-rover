"""Build or invoke the independent two-body pallet pickup controller on an intact Shipping F shelf."""
import argparse
from contextlib import contextmanager
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET

from gazebo_bridge.shipping_pallet_world import PLAN, plan, registration, world
from runtime.shipping_pick import digest, require
from scripts.host import compiler
from scripts.provenance import source_sha256

ROOT = Path(__file__).resolve().parents[1]
SOURCE = Path(__file__).with_suffix(".cpp")
STEPS = (.001, .0005)
CASES = ("pallet", "bare")


def paths(native):
    base = ROOT / "build" / ("shipping-pallet-qnx" if native else "shipping-pallet-host")
    return base, base / ("pallet" if native or os.name!="nt" else "pallet.exe")


def header():
    spec = plan()
    records, lines = [], []
    for case in CASES:
        station = registration(case)
        for step in STEPS:
            geometry = world(step,case)
            tree = ET.fromstring(geometry)
            rover = tree.find("world/model[@name='rover']")
            fork = rover.find("link[@name='fork']")
            tine = next(c for c in fork.findall("collision") if "tine_left" in c.get("name"))
            top = float(tine.findtext("pose").split()[2]) + float(tine.findtext("geometry/box/size").split()[2])/2
            travel = float(rover.findtext("joint[@name='lift']/axis/limit/upper"))
            mass = sum(float(link.findtext("inertial/mass")) for link in rover.findall("link"))
            require(abs(mass-spec["truck_mass_kg"])<1e-8 and
                    abs(float(fork.findtext("inertial/mass"))-spec["fork_mass_kg"])<1e-8,
                    "Forklift SDF mass and native drive mapping differ")
            carton=tree.find("world/model[@name='selected_carton']/link/inertial/mass")
            require(carton is not None and abs(float(carton.text)-spec["carton_mass_kg"])<1e-8,
                    "Carton and native load mass differ")
            by_mass=[m for m in tree.findall("world/model") if m.findtext("static","false")!="true"
                     and m.get("name") not in ("rover","selected_carton")]
            if station["pallet_present"]:
                require(len(by_mass)==1 and abs(sum(float(l.findtext("inertial/mass")) for l in by_mass[0].findall("link"))-
                    spec["pallet_mass_kg"])<1e-8,"Expected a separate free pallet of the registered mass")
            info = dict(case=case,step_s=step,world_sha256=digest(geometry),slot=station["slot"],
                        source_x=station["carton_center_m"][0],source_y=station["carton_center_m"][1],
                        start_y=station["start_xy_m"][1],pocket_top=station["pallet_bottom_m"]+station["channel_free_m"] if station["pallet_present"] else station["source_bottom_m"],
                        carton_above_pallet=station["initial_carton_bottom_m"]-station["pallet_bottom_m"],
                        pallet=station["pallet_present"],
                        channel=station["channel_free_m"],corridor_gap=station["corridor_gap_m"],max_fork_top=top+travel)
            fields = [json.dumps(info["world_sha256"]),json.dumps(info["slot"])]
            fields.extend(format(info[k], ".17g") for k in ("source_x","source_y","start_y","pocket_top",
                                                            "channel","corridor_gap","max_fork_top","carton_above_pallet"))
            fields.append("true" if info["pallet"] else "false")
            records.append(info)
            lines.append("Registration{" + ",".join(fields) + "}")
    source = ("#include <array>\nstruct Registration { const char *digest, *slot; "
              "double source_x,source_y,start_y,pocket_top,channel,corridor_gap,max_fork_top,carton_above_pallet; bool pallet; };\n"
              f"constexpr std::array<Registration,{len(records)}> models = {{\n" + ",\n".join(lines) + "\n};\n")
    values = dict(gravity=spec["gravity_mps2"],fork_mass=spec["fork_mass_kg"],truck_mass=spec["truck_mass_kg"],
                  carton_mass=spec["carton_mass_kg"],pallet_mass=spec["pallet_mass_kg"],
                  drive_cap=spec["drive_force_limit_n"],brake_cap=spec["brake_force_limit_n"],
                  mast_cap=spec["mast_force_limit_n"],speed_cap=spec["speed_cap_mps"],mast_slew=spec["mast_slew_mps"],
                  period=spec["control_s"],start_yaw=math.pi/2,pick_y=spec["pickup_base_y_m"],drop_y=spec["receiver_base_y_m"],
                  receiver_y=spec["receiver_xy_m"][1],park_y=spec["retire_base_y_m"],entry_q=spec["approach_mast_m"],
                  carry_q=spec["carry_mast_m"],release_q=spec["release_mast_m"],stow_q=.02,
                  shelf_top=spec["support_top_m"],min_channel=spec["channel_min_m"])
    source += "".join(f"constexpr double {k}={v:.17g};\n" for k,v in values.items())
    source += f"constexpr int samples={round(spec['duration_s']/spec['control_s'])};\n"
    return source.encode("ascii"), records


def source_identity():
    return dict(source_sha256_lf=source_sha256(SOURCE), plan_sha256=digest(PLAN.read_bytes()))


def build(native, override):
    base,binary = paths(native)
    base.mkdir(parents=True,exist_ok=True)
    include,registered = header()
    (base/"shipping_pallet_registration.inc").write_bytes(include)
    cc = override or (shutil.which("q++") if native else compiler())
    require(cc, "Select a C++17 compiler or initialize the QNX SDP")
    flags = (["-Vgcc_ntox86_64","-D_QNX_SOURCE"] if native else ["-static"])+[
        "-O2","-std=c++17","-Wall","-Wextra","-ffp-contract=off","-I"+base.relative_to(ROOT).as_posix(),
        SOURCE.relative_to(ROOT).as_posix(),"-o",binary.relative_to(ROOT).as_posix()]
    subprocess.run([str(cc),*flags],cwd=ROOT,check=True,timeout=90)
    proof = dict(target="QNX x86_64" if native else "host",elf_sha256=digest(binary.read_bytes()),
                 registrations=registered,header_sha256=digest(include),**source_identity(),flags=flags,
                 compiler=subprocess.check_output([str(cc),"--version"],text=True).splitlines()[0])
    (base/"build.json").write_bytes((json.dumps(proof,indent=2,allow_nan=False)+"\n").encode())
    print(proof["target"],proof["elf_sha256"],len(registered),"registered wheeled worlds")


@contextmanager
def controller(owner, run, world_sha):
    from runtime.check_scout_arm import PROOF
    from runtime.scout_qnx import Session, deploy
    from runtime.takeover_qnx import live_target
    require(re.fullmatch("[a-z0-9-]{1,80}",run), "Invalid mobile pick run ID")
    base,binary = paths(bool(owner))
    proof = json.loads((base/"build.json").read_bytes())
    include,registered = header()
    require(proof["registrations"]==registered and proof["header_sha256"]==digest(include)
            and proof["elf_sha256"]==digest(binary.read_bytes()) and all(proof[k]==v for k,v in source_identity().items())
            and any(r["world_sha256"]==world_sha for r in registered), "Rebuild against the actual mobile world")
    identity = dict(schema="loadwise-pallet-pick-controller/1",run_id=run,world_sha256=world_sha,
                    build=proof,mode="QNX" if owner else "HOST")
    if owner:
        target,_ = live_target(owner,PROOF)
        program,returned = deploy(target,binary,proof["elf_sha256"])
        def launch(digest_value): return target.ssh(f"exec {program} {run} {digest_value}")
        identity.update(guest_identity=target.proof["guest_identity"],guest_elf_sha256=returned,
                        proof_sha256=digest(PROOF.read_bytes()))
    else:
        def launch(digest_value): return [str(binary),run,digest_value]
    wrong = subprocess.run(launch("0"*64),input=b"",capture_output=True,timeout=8)
    require(wrong.returncode==6 and not wrong.stdout,"Unknown forklift world admitted")
    identity["wrong_world_exit"] = wrong.returncode
    with subprocess.Popen(launch(world_sha),stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL) as proc:
        try:
            session = Session(proc,None)
            ready = session.receive().split()
            require(len(ready)==5 and ready[:4]==["LWPP1","READY",run,world_sha] and (not owner or int(ready[4])>1),
                    "Wrong mobile governor identity")
            identity.update(ready=" ".join(ready),pid=int(ready[4]))
            yield session,identity
            proc.stdin.close()
            ending = session.receive()
            spec = plan()
            require(ending==f"LWPP1 END {run} {round(spec['duration_s']/spec['control_s'])}" and proc.wait(timeout=6)==0,
                    "Incomplete mobile governor session")
            identity.update(end=ending,status="complete")
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=6)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--qnx",action="store_true")
    parser.add_argument("--compiler")
    args=parser.parse_args()
    build(args.qnx,args.compiler)
