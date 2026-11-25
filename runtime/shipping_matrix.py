"""Build and launch the registered QNX controller for a pallet at any surveyed address."""
import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET

from gazebo_bridge.shipping_matrix_world import PLAN,plan,registration,world
from runtime.shipping_pick import digest,require
from scripts.host import compiler
from scripts.provenance import source_sha256

ROOT=Path(__file__).resolve().parents[1]
SOURCE=Path(__file__).with_suffix(".cpp")


def paths(native):
    base=ROOT/"build"/("shipping-matrix-qnx" if native else "shipping-matrix-host")
    return base,base/("shelf_matrix" if native or os.name!="nt" else "shelf_matrix.exe")


def properties(xml,station,p):
    truck=xml.find("world/model[@name='rover']")
    mast=truck.find("joint[@name='lift']/axis/limit")
    require(float(mast.findtext("upper"))==p["maximum_mast_travel_m"] and
            float(mast.findtext("effort"))==p["mast_force_limit_n"] and
            p["mast_slew_mps"]<=float(mast.findtext("velocity")),"Different mast limits")
    total,mx,mz=0.,0.,0.
    for link in truck.findall("link"):
        x,y,z,*r=map(float,link.findtext("pose","0 0 0 0 0 0").split())
        ix,iy,iz,*ir=map(float,link.findtext("inertial/pose","0 0 0 0 0 0").split())
        require(not any(r+ir),"Unsupported rotated component frame")
        mass=float(link.findtext("inertial/mass"))
        if link.get("name")=="fork":
            require(mass==p["fork_mass_kg"],"Wrong fork mass")
            z+=station["carry_mast_m"]
        total+=mass
        mx+=mass*(x+ix)
        mz+=mass*(z+iz)
    pm,cm=p["pallet_mass_kg"],p["carton_mass_kg"]
    require(abs(total-p["truck_mass_kg"])<1e-8 and
            float(xml.findtext("world/model[@name='pallet']/link/inertial/mass"))==pm and
            float(xml.findtext("world/model[@name='selected_carton']/link/inertial/mass"))==cm,"Wrong stock masses")
    total+=pm+cm
    source=station["carton_center_m"]
    mx+=(source[1]-p["pickup_base_y_m"])*(pm+cm)
    # Top of the pallet and a fully raised carton centre conservatively bound
    # both source COM heights. Use the actual front and rear support stations.
    mz+=pm*(station["board_top_m"]+.25)+cm*(source[2]+.20)
    axle=[float(truck.findtext(f"link[@name='wheel_{tag}']/pose").split()[0]) for tag in ("fl","rl")]
    x,z=mx/total,mz/total
    margin=min(axle[0]-x,x-axle[1])
    require(margin>0 and z>0,"Loaded COM lies outside wheel support")
    return dict(com_forward_m=x,com_height_bound_m=z,
                tip_accel=.45*p["gravity_mps2"]*margin/z)


def header():
    p=plan()
    registrations,rows=[],[]
    for case in p["conditions"]:
        r=registration(case)
        for step in (.001,.0005):
            geometry=world(step,case)
            info=dict(case=case,step_s=step,world_sha256=digest(geometry),slot=r["slot"],
                      x=r["carton_center_m"][0],source_y=r["carton_center_m"][1],start_y=r["start_xy_m"][1],
                      board=r["board_top_m"],q_entry=r["approach_mast_m"],q_lift=r["carry_mast_m"],
                      gap=r["channel_free_m"],aisle_gap=r["corridor_gap_m"],
                      box_above_pallet=r["source_bottom_m"]-r["pallet_bottom_m"],
                      half_length=max(.395,r["carton_size_m"][1]/2),
                      **properties(ET.fromstring(geometry),r,p))
            keys=("x","source_y","start_y","board","q_entry","q_lift","gap","aisle_gap",
                  "box_above_pallet","half_length","tip_accel")
            fields=[json.dumps(info["world_sha256"]),json.dumps(info["slot"]),*(format(info[k],".17g") for k in keys)]
            rows.append("Registration{"+",".join(fields)+"}")
            registrations.append(info)
    require(len({r["world_sha256"] for r in registrations})==2*len(p["conditions"])==60,"Expected 60 distinct worlds")
    include=("#include <array>\nstruct Registration{const char *digest,*slot;double "+",".join(keys)+";};\n"
             +f"constexpr std::array<Registration,{len(rows)}> models={{\n"+",\n".join(rows)+"\n};\n")
    values=dict(max_q=p["maximum_mast_travel_m"],gravity=p["gravity_mps2"],min_gap=p["channel_min_m"],
                min_aisle=p["minimum_aisle_gap_m"],truck_mass=p["truck_mass_kg"],fork_mass=p["fork_mass_kg"],
                payload_mass=p["pallet_mass_kg"]+p["carton_mass_kg"],mast_limit=p["mast_force_limit_n"],
                drive_limit=p["drive_force_limit_n"],brake_limit=p["brake_force_limit_n"],speed_limit=p["speed_cap_mps"],
                high_speed=min(.16,p["speed_cap_mps"]),mast_slew=p["mast_slew_mps"],period=p["control_s"],
                receiver_y=p["receiver_y_m"],stand_top=p["support_top_m"],pick_y=p["pickup_base_y_m"],
                drop_y=p["receiver_base_y_m"],park_y=p["retire_base_y_m"],clear_y=p["withdraw_clear_base_y_m"],
                travel_q=p["travel_mast_m"],release_q=p["release_mast_m"],rack_front_y=p["rack_front_y_m"])
    values["loaded_mass"]=values["payload_mass"]+values["fork_mass"]
    include+="".join(f"constexpr double {key}={v:.17g};\n" for key,v in values.items())
    include+=f"constexpr int samples={round(p['duration_s']/p['control_s'])};\n"
    return include.encode("ascii"),registrations


def source_identity():
    return dict(source_sha256_lf=source_sha256(SOURCE),plan_sha256=digest(PLAN.read_bytes()))


def build(native,override=None):
    base,binary=paths(native)
    base.mkdir(parents=True,exist_ok=True)
    include,registered=header()
    (base/"matrix_registration.inc").write_bytes(include)
    cc=override or (shutil.which("q++") if native else compiler())
    require(cc,"Initialize QNX SDP or choose a host compiler")
    flags=(["-Vgcc_ntox86_64","-D_QNX_SOURCE"] if native else ["-static"])+[
        "-O2","-std=c++17","-Wall","-Wextra","-ffp-contract=off","-I"+base.relative_to(ROOT).as_posix(),
        SOURCE.relative_to(ROOT).as_posix(),"-o",binary.relative_to(ROOT).as_posix()]
    subprocess.run([str(cc),*flags],cwd=ROOT,check=True,timeout=90)
    proof=dict(target="QNX x86_64" if native else "host",elf_sha256=digest(binary.read_bytes()),registrations=registered,
               header_sha256=digest(include),**source_identity(),flags=flags,
               compiler=subprocess.check_output([str(cc),"--version"],text=True).splitlines()[0])
    (base/"build.json").write_text(json.dumps(proof,indent=2)+"\n",encoding="utf8")
    print(proof["target"],proof["elf_sha256"],len(registered),"addressed reach-truck worlds")


@contextmanager
def controller(owner,run,world_sha):
    from runtime.check_scout_arm import PROOF
    from runtime.scout_qnx import Session,deploy
    from runtime.takeover_qnx import live_target
    require(re.fullmatch("[a-z0-9-]{1,80}",run),"Invalid pallet matrix run")
    base,binary=paths(bool(owner))
    proof=json.loads((base/"build.json").read_bytes())
    include,registered=header()
    require(proof["registrations"]==registered and proof["header_sha256"]==digest(include) and
            proof["elf_sha256"]==digest(binary.read_bytes()) and all(proof[k]==v for k,v in source_identity().items()) and
            any(r["world_sha256"]==world_sha for r in registered),"Rebuild against the registered warehouse")
    identity=dict(schema="loadwise-pallet-matrix-controller/1",mode="QNX" if owner else "HOST",run_id=run,
                  world_sha256=world_sha,build=proof)
    if owner:
        target,_=live_target(owner,PROOF)
        program,remote_hash=deploy(target,binary,proof["elf_sha256"])
        def launch(model):return target.ssh(f"exec {program} {run} {model}")
        identity.update(guest_identity=target.proof["guest_identity"],guest_elf_sha256=remote_hash,proof_sha256=digest(PROOF.read_bytes()))
    else:
        def launch(model):return [str(binary),run,model]
    wrong=subprocess.run(launch("0"*64),input=b"",capture_output=True,timeout=8)
    require(wrong.returncode==6 and not wrong.stdout,"Unsigned warehouse accepted")
    identity["wrong_world_exit"]=wrong.returncode
    with subprocess.Popen(launch(world_sha),stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL) as proc:
        try:
            session=Session(proc,None)
            ready=session.receive().split()
            require(len(ready)==5 and ready[:4]==["LWPM1","READY",run,world_sha] and (not owner or int(ready[4])>1),
                    "Wrong reach-truck session")
            identity.update(ready=" ".join(ready),pid=int(ready[4]))
            yield session,identity
            proc.stdin.close()
            end=session.receive()
            p=plan()
            require(end==f"LWPM1 END {run} {round(p['duration_s']/p['control_s'])}" and proc.wait(timeout=6)==0,
                    "Incomplete reach-truck command session")
            identity.update(end=end,status="complete")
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
