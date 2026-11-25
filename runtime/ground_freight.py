"""Commission an at-grade freight AGV with real native clearances and a finite longitudinal plant."""
import argparse
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess

from gazebo_bridge.mixed_floor import write
from gazebo_bridge.mixed_floor_world import ROOT,read,sha
from runtime.check_scout_arm import PROOF
from runtime.rail_transfer import advance,require
from runtime.scout_qnx import Session,deploy
from runtime.takeover_qnx import live_target
from scripts.host import compiler
from scripts.provenance import source_sha256

SITE=ROOT/"sim/ground_freight.json"
SRC=Path(__file__).with_suffix(".cpp")
CASE_NAMES=("clear","occupied","off_berth_load","closed_door","unreserved","stale","unsecured")


def parameters(site):
    c=site["control"];end=site["stations"][-1]["s_m"]
    return dict(dt=c["step_s"],top=c["max_speed_mps"],accel=c["acceleration_mps2"],brake=c["service_brake_mps2"],
                emergency=c["emergency_brake_mps2"],tolerance=c["berth_tolerance_m"],stopped=c["stopped_tolerance_mps"],
                age=c["max_observation_age_ms"],kg=site["load"]["mass_kg"],end=end,stop=site["shared"]["stop_s_m"])


def header(p):
    mm=lambda x:round(1000*x)
    constants=dict(end_mm=mm(p["end"]),registered_load_kg=round(p["kg"]),maximum_mm_s=mm(p["top"]),
                   brake_mm_s2=mm(p["brake"]),stop_mm_s=mm(p["stopped"]),dock_tolerance_mm=mm(p["tolerance"]),
                   age_limit_ms=p["age"])
    return (f'constexpr char site_digest[]="{sha(SITE)}";\nconstexpr double period_s={p["dt"]:.12g};\n'
            +"".join(f"constexpr int {name}={value};\n" for name,value in constants.items())).encode("ascii")


def build(native):
    folder=ROOT/"build"/("ground-freight-qnx" if native else "ground-freight-host")
    folder.mkdir(parents=True,exist_ok=True);include=folder/"ground_freight_model.inc"
    include.write_bytes(header(parameters(read(SITE))))
    cc=shutil.which("q++") if native else compiler()
    require(cc,"Activate QNX SDP or the host compiler")
    elf=folder/("ground-freight" if native else "ground-freight.exe")
    options=(["-Vgcc_ntox86_64","-D_QNX_SOURCE"] if native else ["-static"])+[
        "-std=c++17","-O2","-Wall","-Wextra","-I"+folder.relative_to(ROOT).as_posix(),
        SRC.relative_to(ROOT).as_posix(),"-o",elf.relative_to(ROOT).as_posix()]
    if os.name=="nt" and not native:options.append("-lwinpthread")
    subprocess.run([str(cc),*options],cwd=ROOT,timeout=90,check=True)
    write(folder/"build.json",dict(site_sha256=sha(SITE),source_sha256_lf=source_sha256(SRC),
          header_sha256=sha(include),elf_sha256=sha(elf),options=options,
          compiler=subprocess.check_output([str(cc),"--version"],text=True).splitlines()[0]))


def trial(key,command,receipt,site,p,wire):
    from sim.ground_freight import pose_at
    rid=receipt["run_id"]+"-"+key;world=receipt["site_sha256"];frames=[]
    acquired=False;started=None;released=None;v=0.;seat=None
    s=p["stop"] if key=="off_berth_load" else 0.
    trigger=p["stop"]-p["top"]**2/(2*p["brake"])-.22
    with subprocess.Popen(command(rid,world),stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL) as proc:
        io=Session(proc,None)
        try:
            banner=io.receive();ready=banner.split()
            require(len(ready)==6 and ready[:4]==["LWFRT1","READY",rid,world] and
                    (receipt["mode"]!="QNX" or min(map(int,ready[4:]))>0),"Unregistered freight process")
            for tick in range(5000):
                seq=tick+1;t=round(tick*p["dt"],8)
                if started is None and s>=trigger:started=t
                hazard=started is not None and t-started<3.0
                occupied=key=="occupied" and hazard
                door=not (key=="closed_door" and started is not None)
                clear=key!="unreserved"
                age=p["age"]+1 if key=="stale" else 0
                secured=key!="unsecured"
                op="WAIT" if t<.40 else "MOVE" if acquired else "LOAD"
                kg=round(p["kg"])
                flags=[round(1000*s),round(1000*v),age,int(occupied),int(door),int(clear),int(secured),kg]
                query=" ".join(["LWFRT1",rid,world,str(seq),op,*map(str,flags)])
                answer,elapsed=io.send(query);f=answer.split()
                require(len(f)==9 and f[:4]==["LWFRT1","C",rid,str(seq)] and f[6] in ("0","1") and f[7] in ("0","1"),
                        "Out-of-sequence ground freight response")
                speed=int(f[5])/1000;accept=f[6]=="1";release=f[7]=="1";reason=f[4]
                if accept:acquired=True
                x,y,yaw=pose_at(site,s)
                if release and released is None:
                    released=t
                    seat=(x,y,yaw)
                onboard=acquired and released is None
                px,py,pallet_yaw=(x,y,yaw) if onboard else seat or (*site["stations"][0]["xy_m"],0.)
                dx,dy=site["load"]["offset_xy_m"]
                bottom=site["load"]["transport_bottom_m"] if onboard else 0.
                fork=site["vehicle"]["fork"]
                frames.append(dict(tick=tick,seq=seq,time_s=t,s_m=round(s,9),v_m_s=round(v,9),
                                   x_m=round(x,9),y_m=round(y,9),yaw_rad=round(yaw,9),command_m_s=speed,
                                   request=op,reason=reason,payload_kg=kg if onboard else 0,presented_load_kg=kg,
                                   occupied=occupied,door_proved_open=door,route_clear=clear,load_secured=secured,
                                   pallet_onboard=onboard,pallet_bottom_m=bottom,fork_top_m=fork["raised_top_m" if onboard else "lowered_top_m"],
                                   pallet_xyz_m=[round(px+dx*math.cos(pallet_yaw)-dy*math.sin(pallet_yaw),9),
                                                 round(py+dx*math.sin(pallet_yaw)+dy*math.cos(pallet_yaw),9),bottom],
                                   pallet_yaw_rad=round(pallet_yaw,9),
                                   input_age_ms=age,at_pickup=abs(s)<=p["tolerance"] and abs(v)<=p["stopped"],
                                   at_dropoff=abs(s-p["end"])<=p["tolerance"] and abs(v)<=p["stopped"],
                                   load_accepted=accept,release_permit=release,guest_decision_ns=int(f[8])))
                wire.append(dict(case=key,tick=tick,request=query,reply=answer,host_roundtrip_ns=elapsed))
                if released is not None and release and t-released>=.4:break
                if key in ("off_berth_load","stale","unsecured","unreserved") and t>=2:break
                if key=="closed_door" and started is not None and t-started>=3.2 and abs(v)<1e-9:break
                s,v=advance(s,v,speed,reason=="STALE_INPUT",p)
            else:raise ValueError("Ground car failed to settle: "+key)
            proc.stdin.close();ending=io.receive()
            require(ending==f"LWFRT1 END {rid} {seq}" and proc.wait(timeout=5)==0,"Unclean QNX freight terminal state")
        finally:
            if proc.poll() is None:proc.terminate();proc.wait(timeout=5)
    return dict(origin="outbound" if key!="off_berth_load" else "crossing_fixture",destination="shipping",
                arrived=release,first_release_s=released,frames=frames),dict(ready=banner,end=ending,samples=seq)


def acquire(out,owner):
    native=owner is not None;site=read(SITE);p=parameters(site)
    folder=ROOT/"build"/("ground-freight-qnx" if native else "ground-freight-host")
    elf=folder/("ground-freight" if native else "ground-freight.exe")
    b=read(folder/"build.json");world=sha(SITE)
    require(b["site_sha256"]==world and b["elf_sha256"]==sha(elf) and b["source_sha256_lf"]==source_sha256(SRC)
            and b["header_sha256"]==hashlib.sha256(header(p)).hexdigest(),"Freight source differs from build")
    out.mkdir(parents=True,exist_ok=False);(out/"site.json").write_bytes(SITE.read_bytes())
    rid="ground-freight-"+secrets.token_hex(8);target=None;remote=None
    src=("runtime/ground_freight.cpp","runtime/ground_freight.py","runtime/rail_transfer.py","sim/ground_freight.py")
    receipt=dict(schema="loadwise-ground-freight-native/1",run_id=rid,site_sha256=world,build=b,
                 mode="QNX" if native else "HOST",status="started",source_sha256_lf={f:source_sha256(ROOT/f) for f in src})
    write(out/"native.json",receipt)
    try:
        if native:
            target,_=live_target(owner,PROOF);remote,verified=deploy(target,elf,b["elf_sha256"])
            require(verified==b["elf_sha256"] and re.fullmatch(r"/tmp/scout-[a-f0-9]{16}/scout_balance",remote),
                    "Unverified ground freight binary")
            receipt.update(guest_identity=target.proof["guest_identity"],guest_elf_sha256=verified,target_proof_sha256=sha(PROOF))
            command=lambda run,model:target.ssh("exec "+remote+" "+run+" "+model)
        else: command=lambda run,model:[str(elf),run,model]
        wire=[];cases={};sessions={}
        for key in CASE_NAMES:
            cases[key],sessions[key]=trial(key,command,receipt,site,p,wire)
        origin=rid+"-clear";first=wire[0]["request"];probes={}
        for name,model,text,accepted in (("duplicate",world,first+"\n"+first,1),("wrong_site","0"*64,first,0),
            ("wrong_request_site",world,first.replace(world,"1"*64),0),("invalid_input",world,first.replace(" WAIT 0 0 "," WAIT nan 0 "),0)):
            test=subprocess.run(command(origin,model),input=text+"\n",capture_output=True,text=True,timeout=10)
            require(test.returncode and sum(v.startswith("LWFRT1 C ") for v in test.stdout.splitlines())==accepted,
                    "Invalid commissioning input accepted: "+name)
            probes[name]=dict(request=text,reply=test.stdout.splitlines(),exit=test.returncode)
        report=dict(schema="loadwise-ground-freight-review/1",run_id=rid,site_sha256=world,authority=receipt["mode"],
                    sample_period_s=p["dt"],cases=cases,
                    scope="Native guest commands gate a finite host model on a surveyed planar path. Load acceptance is a docking input. The pallet is captive during travel. The crossing occupancy and door-open proof are injected commissioning sensors, separate from the Shipping F physical door study.")
        write(out/"report.json",report)
        (out/"wire.jsonl.gz").write_bytes(gzip.compress(b"".join((json.dumps(row,separators=(",",":"))+"\n").encode("ascii") for row in wire),mtime=0))
        receipt.update(status="complete",sessions=sessions,samples=len(wire),probes=probes,
                       files={f:sha(out/f) for f in ("report.json","wire.jsonl.gz","site.json")})
        write(out/"native.json",receipt)
        print(rid,receipt["mode"],len(wire),[(k,v["first_release_s"]) for k,v in cases.items()])
    finally:
        if target and remote and re.fullmatch(r"/tmp/scout-[a-f0-9]{16}/scout_balance",remote):
            subprocess.run(target.ssh("rm -f "+remote+" && rmdir "+remote.rsplit("/",1)[0]),capture_output=True,check=True,timeout=10)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build",action="store_true");parser.add_argument("--qnx",action="store_true")
    parser.add_argument("--out",type=Path);parser.add_argument("--owner-config",type=Path);args=parser.parse_args()
    if args.build:build(args.qnx)
    elif args.out:acquire(args.out,args.owner_config)
    else:parser.error("Choose --build or --out NEW_FOLDER")
