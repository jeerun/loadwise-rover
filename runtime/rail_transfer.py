"""Exercise a real QNX rail governor against a bounded longitudinal model of the court shuttle."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import time

from gazebo_bridge.mixed_floor import write
from gazebo_bridge.mixed_floor_world import ROOT, read, sha
from runtime.check_scout_arm import PROOF
from runtime.scout_qnx import Session, deploy
from runtime.takeover_qnx import live_target
from scripts.host import compiler
from scripts.provenance import source_sha256

SITE = ROOT / "sim/square_rail.json"
CPP = ROOT / "runtime/rail_transfer.cpp"
RESULT = ROOT / "results/endurance-v2/rail-transfer"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def parameters(site):
    """Return the control and station register in SI units."""
    control = site["control"]
    centres = {s["id"]: s["x_m"] for s in site["stations"]}
    return dict(centres=centres, dt=control["step_s"], top=control["max_speed_mps"],
                accel=control["acceleration_mps2"], brake=control["service_brake_mps2"],
                emergency=control["emergency_brake_mps2"], tolerance=control["berth_tolerance_m"],
                stopped=control["stopped_tolerance_mps"],age_limit=control["max_observation_age_ms"],
                payload=sum(row["design_loaded_kg"] for row in site["car"]["pallets"]),
                max_payload=site["car"]["design_payload_limit_kg"])


def header(site):
    p = parameters(read(site))
    west,east = (p["centres"][name] for name in ("west","east"))
    require(east>west and p["emergency"]>=p["brake"]>0 and p["top"]>p["stopped"]>0 and
            0<p["dt"]<=0.1 and p["accel"]>0 and 0<p["tolerance"]<0.1, "Invalid rail control register")
    mm = lambda value: round(value*1000)
    return (f'constexpr char site_digest[]="{sha(site)}";\n'
            'constexpr int station_count=2;\nconstexpr const char* station_ids[]={"west","east"};\n'
            f'constexpr int stations_mm[]={{{mm(west)},{mm(east)}}};\n'
            f'constexpr int min_position_mm={mm(west-p["tolerance"])}, max_position_mm={mm(east+p["tolerance"])};\n'
            f'constexpr int station_tolerance_mm={mm(p["tolerance"])}, stopped_mm_s={mm(p["stopped"])};\n'
            f'constexpr int max_speed_mm_s={mm(p["top"])}, brake_mm_s2={mm(p["brake"])};\n'
            f'constexpr double control_interval_s={p["dt"]:.12g};\nconstexpr int max_age_ms={p["age_limit"]};\n'
            f'constexpr int max_payload_kg={p["max_payload"]};\n').encode("ascii")


def build(native):
    folder=ROOT/"build"/("rail-transfer-qnx" if native else "rail-transfer-host")
    folder.mkdir(parents=True,exist_ok=True)
    model=folder/"rail_transfer_model.inc"
    model.write_bytes(header(SITE))
    cc=shutil.which("q++") if native else compiler()
    require(cc,"Activate the QNX SDP or the host C++ toolchain")
    binary=folder/("rail-transfer" if native else "rail-transfer.exe")
    flags=(["-Vgcc_ntox86_64","-D_QNX_SOURCE"] if native else ["-static"])+[
        "-std=c++17","-O2","-Wall","-Wextra","-I"+folder.relative_to(ROOT).as_posix(),
        CPP.relative_to(ROOT).as_posix(),"-o",binary.relative_to(ROOT).as_posix()]
    if os.name=="nt" and not native:
        flags.append("-lwinpthread")  # Windows clang/MinGW provides clock_gettime through winpthreads.
    subprocess.run([str(cc),*flags],cwd=ROOT,check=True,timeout=90)
    write(folder/"build.json",dict(target="gcc_ntox86_64" if native else "host",site_sha256=sha(SITE),
          source_sha256_lf=source_sha256(CPP),generated_header_sha256=sha(model),
          binary_sha256=sha(binary),flags=flags,compiler=subprocess.check_output([str(cc),"--version"],text=True).splitlines()[0]))


def advance(x,v,target,emergency,p):
    braking=abs(target)<abs(v) or target*v<0
    limit=p["emergency"] if emergency else p["brake"] if braking else p["accel"]
    delta=max(-limit*p["dt"], min(limit*p["dt"],target-v))
    next_v=v+delta
    return x+(v+next_v)*0.5*p["dt"],next_v


def acquisition(out,owner):
    native=owner is not None
    folder=ROOT/"build"/("rail-transfer-qnx" if native else "rail-transfer-host")
    binary=folder/("rail-transfer" if native else "rail-transfer.exe")
    proof=read(folder/"build.json")
    digest=sha(SITE)
    require(sha(binary)==proof["binary_sha256"] and proof["site_sha256"]==digest and
            proof["source_sha256_lf"]==source_sha256(CPP) and proof["generated_header_sha256"]==hashlib.sha256(header(SITE)).hexdigest(),
            "Build differs from current rail and control source")
    out.mkdir(parents=True,exist_ok=False)
    (out/"site.json").write_bytes(SITE.read_bytes())
    p=parameters(read(SITE))
    rid="rail-transfer-"+secrets.token_hex(8)
    receipt=dict(schema="loadwise-rail-transfer-native/1",run_id=rid,site_sha256=digest,build=proof,
                 mode="QNX" if native else "HOST",status="started",plant="Finite one-dimensional host rail model",
                 source_sha256_lf={f:source_sha256(ROOT/f) for f in ("runtime/rail_transfer.cpp","runtime/rail_transfer.py")})
    write(out/"native.json",receipt)
    if native:
        target,_=live_target(owner,PROOF)
        remote,attested=deploy(target,binary,proof["binary_sha256"])
        require(attested==proof["binary_sha256"] and re.fullmatch(r"/tmp/scout-[0-9a-f]{16}/scout_balance",remote),
                "Unexpected owned target executable")
        receipt.update(guest_identity=target.proof["guest_identity"],guest_elf_sha256=attested,target_proof_sha256=sha(PROOF))
        command=lambda model:target.ssh("exec "+remote+" "+rid+" "+model)
    else:
        command=lambda model:[str(binary),rid,model]
    try:
        record(out,receipt,p,command)
    finally:
        if native:
            # Both names are validated above and were created exclusively by this run.
            dirname=remote.rsplit("/",1)[0]
            subprocess.run(target.ssh("rm -f "+remote+" && rmdir "+dirname),check=True,capture_output=True,timeout=10)


def record(out,receipt,p,command):
    rid=receipt["run_id"]; digest=receipt["site_sha256"]; native=receipt["mode"]=="QNX"
    command_log=[]; cases={}; seq=0
    with subprocess.Popen(command(digest),stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL) as proc:
        session=Session(proc,None)
        try:
            ready=session.receive().split()
            require(len(ready)==6 and ready[:4]==["LWRAIL1","READY",rid,digest] and
                    (not native or min(map(int,ready[4:]))>0),"Invalid control channel identity")
            receipt.update(ready=" ".join(ready),pid=int(ready[4]),channel=int(ready[5]))
            for case in ("eastbound","westbound","obstruction","stale","unsecured","overload","emergency","bridge_loss"):
                origin,destination=("east","west") if case=="westbound" else ("west","east")
                start,end=(p["centres"][s] for s in (origin,destination));x=start;v=0.
                frames=[];hazard_time=None;closed=False;first_release=None
                # A finite occupied block begins with a fixed physical stopping margin.
                obstacle=start+min(8.,abs(end-start)/2)
                trigger=obstacle-1.75
                min_gap=None
                for tick in range(2400):
                    now=round(tick*p["dt"],6)
                    if hazard_time is None and x>=trigger:
                        hazard_time=now
                    obstruction=case=="obstruction" and hazard_time is not None and now-hazard_time<3.
                    age=p["age_limit"]+1 if case=="stale" else 0
                    secured=case!="unsecured"
                    payload=p["max_payload"]+1 if case=="overload" else p["payload"]
                    e_stop=case=="emergency" and hazard_time is not None
                    if case=="bridge_loss" and hazard_time is not None and not closed:
                        proc.stdin.close()
                        terminal=session.receive()
                        require(terminal==f"LWRAIL1 END {rid} {seq}" and proc.wait(timeout=5)==0,"Native disconnect boundary missing")
                        receipt.update(end=terminal,exit_code=0)
                        closed=True
                    if closed:
                        current_seq=guest_ns=None
                        approved=None;reason="HOST_DISCONNECTED";release=False
                    else:
                        seq+=1;current_seq=seq
                        req=f"LWRAIL1 {rid} {digest} {seq} {destination} {round(x*1000)} {round(v*1000)} {age} {int(obstruction)} {int(secured)} {int(e_stop)} {payload}"
                        reply,rtt=session.send(req);a=reply.split()
                        require(len(a)==8 and a[:4]==["LWRAIL1","C",rid,str(seq)],"Unmatched native reply")
                        reason=a[4];approved=int(a[5])/1000;release=bool(int(a[6]));guest_ns=int(a[7])
                        command_log.append(dict(case=case,tick=tick,request=req,reply=reply,host_roundtrip_ns=rtt))
                    frames.append(dict(tick=tick,seq=current_seq,time_s=now,x_m=round(x,9),v_m_s=round(v,9),
                         command_m_s=approved,reason=reason,obstructed=obstruction,input_age_ms=age,load_secured=secured,
                         payload_kg=payload,emergency_stop=e_stop,release_permit=release,guest_decision_ns=guest_ns))
                    if obstruction:
                        # Coordinate of the first unavailable centre position already accounts for the car nose.
                        gap=obstacle-x
                        min_gap=gap if min_gap is None else min(gap,min_gap)
                    if release and first_release is None:
                        first_release=now
                    if ((first_release is not None and release and now-first_release>=0.4) or
                        (case in ("stale","unsecured","overload") and now>=1.) or
                        ((e_stop or closed) and hazard_time is not None and now-hazard_time>=2. and abs(v)<1e-10)):
                        break
                    x,v=advance(x,v,approved or 0,reason not in ("TRAVEL","APPROACH","ARRIVED"),p)
                else:
                    raise ValueError("Incomplete bounded case "+case)
                cases[case]=dict(origin=origin,destination=destination,arrived=reason=="ARRIVED",frames=frames,
                     first_release_s=first_release,
                     minimum_clearance_m=None if min_gap is None else round(min_gap,9),
                     obstruction_center_limit_x_m=obstacle if case=="obstruction" else None)
        finally:
            if proc.poll() is None:
                proc.terminate();proc.wait(timeout=5)
    initial=command_log[0]["request"]
    fields=initial.split()
    def changed(index,value):
        row=fields.copy();row[index]=value;return " ".join(row)
    probes={}
    for key,model,text,count in (("wrong_site","0"*64,"",0),("wrong_row_site",digest,changed(2,"0"*64),0),
                                ("duplicate",digest,initial+"\n"+initial,1),("malformed",digest,changed(5,"NaN"),0)):
        bad=subprocess.run(command(model),input=text+"\n",text=True,capture_output=True,timeout=10)
        lines=bad.stdout.splitlines()
        require(bad.returncode!=0 and sum(s.startswith("LWRAIL1 C ") for s in lines)==count,"Invalid packet granted")
        probes[key]=dict(exit=bad.returncode,input=text,output=lines)
    raw=b"".join((json.dumps(line,separators=(",",":"))+"\n").encode("ascii") for line in command_log)
    (out/"wire.jsonl.gz").write_bytes(gzip.compress(raw,mtime=0))
    payload=dict(schema="loadwise-rail-transfer-review/1",run_id=rid,site_sha256=digest,
                 authority=receipt["mode"],sample_period_s=p["dt"],cases=cases,
                 scope="Native traffic and berth-release permissions. The synchronous host model integrates longitudinal motion, finite braking and fixture inputs.")
    write(out/"report.json",payload)
    receipt.update(status="complete",samples=seq,probes=probes,
                   files={k:sha(out/k) for k in ("site.json","wire.jsonl.gz","report.json")})
    write(out/"native.json",receipt)
    print(rid,receipt["mode"],seq,{k:(v["arrived"],v["frames"][-1]["time_s"]) for k,v in cases.items()})


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build",action="store_true");parser.add_argument("--qnx",action="store_true")
    parser.add_argument("--out",type=Path);parser.add_argument("--owner-config",type=Path)
    args=parser.parse_args()
    if args.build: build(args.qnx)
    elif args.out: acquisition(args.out,args.owner_config)
    else: parser.error("Select --build [--qnx] or --out NEW_DIRECTORY [--owner-config PRIVATE_PATH]")
