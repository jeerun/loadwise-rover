"""Commission the overhead north spur on a survey-bound QNX curve controller."""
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
from runtime.rail_transfer import advance,parameters as base_parameters,require
from runtime.scout_qnx import Session,deploy
from runtime.takeover_qnx import live_target
from runtime.check_scout_arm import PROOF
from scripts.host import compiler
from scripts.provenance import source_sha256

SITE=ROOT/"sim/square_rail_curve.json"
PARENT=ROOT/"sim/square_rail.json"
CPP=ROOT/"runtime/rail_curve.cpp"
RESULT=ROOT/"results/endurance-v2/rail-curve"


def numbers(spec,rail):
    require(spec["parent_rail_sha256_lf"]==source_sha256(PARENT),"Unregistered parent machine")
    c=spec["control"];p=base_parameters(rail)
    start,end=map(float,(c["curve_entry_s_m"],c["curve_exit_s_m"]))
    arc=next(s for s in spec["segments"] if s["kind"]=="arc")
    r=arc["radius_m"]
    require(abs((end-start)-r*abs(arc["sweep_rad"]))<1e-8,"Arc stationing differs")
    cap=math.floor(1000*min(p["top"],c["curve_speed_mps"],math.sqrt(c["max_lateral_acceleration_mps2"]*r)))
    stations={s["id"]:s["s_m"] for s in spec["stations"]}
    margin=c["protection_margin_m"]
    return dict(**p,stations=stations,entry=start,exit=end,radius=r,limit=cap,
                guard_start=math.floor(1000*(start-margin)),guard_end=math.ceil(1000*(end+margin)),
                preview_mm=50,sensor_mm_s=2)


def header():
    p=numbers(read(SITE),read(PARENT))
    fields=dict(north_mm=round(1000*p["stations"]["north"]),max_age_ms=p["age_limit"],max_speed_mm_s=round(p["top"]*1000),
                berth_tolerance_mm=round(p["tolerance"]*1000),stopped_mm_s=round(p["stopped"]*1000),
                brake_mm_s2=round(p["brake"]*1000),bend_mm_s=p["limit"],guard_start_mm=p["guard_start"],
                guard_end_mm=p["guard_end"],guard_preview_mm=p["preview_mm"],speed_sensor_tolerance=p["sensor_mm_s"])
    return (f'constexpr char survey_sha[]="{sha(SITE)}";\nconstexpr double interval_s={p["dt"]:.12g};\n'
            +"".join(f'constexpr int {k}={v};\n' for k,v in fields.items())).encode("ascii")


def build(native):
    folder=ROOT/"build"/("rail-curve-qnx" if native else "rail-curve-host");folder.mkdir(parents=True,exist_ok=True)
    include=folder/"rail_curve_model.inc";include.write_bytes(header())
    exe=folder/("curve" if native else "curve.exe");cc=shutil.which("q++") if native else compiler()
    require(cc,"Activate the appropriate C++ toolchain")
    flags=(["-Vgcc_ntox86_64","-D_QNX_SOURCE"] if native else ["-static"])+["-std=c++17","-Wall","-Wextra","-O2",
            "-I"+folder.relative_to(ROOT).as_posix(),CPP.relative_to(ROOT).as_posix(),"-o",exe.relative_to(ROOT).as_posix()]
    if os.name=="nt" and not native:flags.append("-lwinpthread")
    subprocess.run([str(cc),*flags],check=True,cwd=ROOT,timeout=90)
    write(folder/"build.json",dict(site_sha256=sha(SITE),binary_sha256=sha(exe),source_sha256_lf=source_sha256(CPP),
          header_sha256=sha(include),target="gcc_ntox86_64" if native else "host",
          compiler=subprocess.check_output([str(cc),"--version"],text=True).splitlines()[0],flags=flags))


def acquire(out,owner):
    from sim.square_rail_curve import pose
    native=owner is not None
    folder=ROOT/"build"/("rail-curve-qnx" if native else "rail-curve-host")
    exe=folder/("curve" if native else "curve.exe");proof=read(folder/"build.json")
    require(sha(exe)==proof["binary_sha256"] and sha(SITE)==proof["site_sha256"]
            and source_sha256(CPP)==proof["source_sha256_lf"] and hashlib.sha256(header()).hexdigest()==proof["header_sha256"],
            "Recompile for the registered survey before acquisition")
    out.mkdir(parents=True,exist_ok=False);(out/"site.json").write_bytes(SITE.read_bytes())
    spec=read(SITE);p=numbers(spec,read(PARENT));rid="rail-curve-"+secrets.token_hex(8);digest=sha(SITE)
    src=("runtime/rail_curve.cpp","runtime/rail_curve.py","runtime/rail_transfer.py","sim/square_rail_curve.py")
    receipt=dict(schema="loadwise-rail-curve-native/1",run_id=rid,site_sha256=digest,mode="QNX" if native else "HOST",
                 status="started",build=proof,source_sha256_lf={k:source_sha256(ROOT/k) for k in src})
    write(out/"native.json",receipt)
    if native:
        target,_=live_target(owner,PROOF);remote,observed=deploy(target,exe,proof["binary_sha256"])
        require(re.fullmatch(r"/tmp/scout-[0-9a-f]{16}/scout_balance",remote) and observed==proof["binary_sha256"],"Incorrect native ELF")
        command=lambda world:target.ssh("exec "+remote+" "+rid+" "+world)
        receipt.update(guest_identity=target.proof["guest_identity"],guest_elf_sha256=observed,target_proof_sha256=sha(PROOF))
    else:
        command=lambda world:[str(exe),rid,world]
    try:
        trials(out,rid,digest,spec,p,receipt,command,pose)
    finally:
        if native:
            subprocess.run(target.ssh("rm -f "+remote+" && rmdir "+remote.rsplit("/",1)[0]),capture_output=True,timeout=10,check=True)


def trials(out,rid,digest,spec,p,receipt,command,pose):
    cases={};wire=[];seq=0
    with subprocess.Popen(command(digest),stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL) as proc:
        session=Session(proc,None)
        try:
            ready=session.receive().split()
            require(len(ready)==6 and ready[:4]==["LWCURVE1","READY",rid,digest]
                    and (receipt["mode"]!="QNX" or min(map(int,ready[4:]))>0),"Native channel handshake differs")
            receipt.update(ready=" ".join(ready),pid=int(ready[4]),channel=int(ready[5]))
            for key in ("corner_north","corner_west","obstructed","stale","overspeed"):
                origin,dest=("north","west") if key=="corner_west" else ("west","north")
                s=p["stations"][origin];v=0.;frames=[];arrival=None;blocked_at=None
                if key=="overspeed":s=(p["entry"]+p["exit"])/2;v=p["top"];origin="curve_fixture"
                for tick in range(4200):
                    sec=round(tick*p["dt"],6)
                    if key=="obstructed" and blocked_at is None and s>=p["entry"]+.75:blocked_at=sec
                    blocked=blocked_at is not None and sec-blocked_at<2.5
                    age=p["age_limit"]+1 if key=="stale" else 0;seq+=1
                    query=f"LWCURVE1 {rid} {digest} {seq} {dest} {round(s*1000)} {round(v*1000)} {age} {int(blocked)}"
                    answer,elapsed=session.send(query);fields=answer.split()
                    require(len(fields)==8 and fields[:4]==["LWCURVE1","C",rid,str(seq)],"Invalid native curve reply")
                    reason=fields[4];approved=int(fields[5])/1000;release=bool(int(fields[6]))
                    geometry=pose(spec,s)
                    segment="arc" if p["entry"]<=s<=p["exit"] else ("west_line" if s<p["entry"] else "north_line")
                    frame=dict(tick=tick,seq=seq,time_s=sec,s_m=round(s,9),v_m_s=round(v,9),command_m_s=approved,
                               reason=reason,segment=segment,curvature_1pm=1/p["radius"] if segment=="arc" else 0,
                               release_permit=release,obstructed=blocked,input_age_ms=age,payload_kg=p["payload"],
                               guest_decision_ns=int(fields[7]),**geometry)
                    frames.append(frame);wire.append(dict(case=key,tick=tick,request=query,reply=answer,host_roundtrip_ns=elapsed))
                    if release and arrival is None:arrival=sec
                    if ((arrival is not None and release and sec-arrival>=.4) or
                        (key in ("stale","overspeed") and sec>=2 and abs(v)<1e-10)):break
                    s,v=advance(s,v,approved,reason in ("OCCUPIED","OVERSPEED","LIMIT","STALE_INPUT"),p)
                else:raise ValueError("No settled terminal state: "+key)
                cases[key]=dict(origin=origin,destination=dest,arrived=release,first_release_s=arrival,frames=frames)
            proc.stdin.close();end=session.receive()
            require(end==f"LWCURVE1 END {rid} {seq}" and proc.wait(timeout=5)==0,"Missing guest completion")
            receipt.update(end=end,exit_code=0)
        finally:
            if proc.poll() is None:proc.terminate();proc.wait(timeout=6)
    probes={};first=wire[0]["request"];parts=first.split()
    badnum=" ".join(parts[:5]+["NaN"]+parts[6:])
    for key,world,payload,count in (("wrong_site","0"*64,first,0),("wrong_row",digest,first.replace(digest,"1"*64),0),
                                  ("duplicate",digest,first+"\n"+first,1),("malformed",digest,badnum,0)):
        trial=subprocess.run(command(world),input=payload+"\n",text=True,capture_output=True,timeout=10)
        require(trial.returncode!=0 and sum(l.startswith("LWCURVE1 C ") for l in trial.stdout.splitlines())==count,"Invalid curve request accepted")
        probes[key]=dict(exit=trial.returncode,input=payload,output=trial.stdout.splitlines())
    report=dict(schema="loadwise-rail-curve-review/1",run_id=rid,site_sha256=digest,authority=receipt["mode"],
                sample_period_s=p["dt"],curve_speed_m_s=p["limit"]/1000,guard_s_m=[p["guard_start"]/1000,p["guard_end"]/1000],cases=cases,
                scope="QNX decides signed speed and berth release. A finite host model advances path station; deck and swivelling bogie poses follow the surveyed alignment.")
    write(out/"report.json",report)
    raw=b"".join((json.dumps(r,separators=(",",":"))+"\n").encode("ascii") for r in wire)
    (out/"wire.jsonl.gz").write_bytes(gzip.compress(raw,mtime=0))
    receipt.update(status="complete",samples=seq,probes=probes,files={k:sha(out/k) for k in ("site.json","wire.jsonl.gz","report.json")})
    write(out/"native.json",receipt)
    print(rid,receipt["mode"],seq,"native bound",p["limit"]/1000,[(k,c["first_release_s"]) for k,c in cases.items()])


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__);cli.add_argument("--build",action="store_true");cli.add_argument("--qnx",action="store_true")
    cli.add_argument("--out",type=Path);cli.add_argument("--owner-config",type=Path);a=cli.parse_args()
    if a.build:build(a.qnx)
    elif a.out:acquire(a.out,a.owner_config)
    else:cli.error("Choose --build [--qnx] or --out NEW_FOLDER [--owner-config PRIVATE_PATH]")
