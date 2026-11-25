"""Build and attest the QNX receiving-station interlock, or run the same C++ law locally."""
import argparse
import gzip
import json
import math
import os
from pathlib import Path
import queue
import re
import secrets
import shutil
import subprocess
import tempfile
import threading
import time

from gazebo_bridge.endurance_campaign import native_target
from gazebo_bridge.native_campaign import ensure, write_json
from runtime.factory_traffic import DEPLOYMENT, PROOF, scp
from runtime.target_proof import sha, utc
from scripts.host import compiler, run
from scripts.provenance import source_sha256
from sim.endurance import MODEL_ID, model_sha256
from sim.factory_destinations import station

ROOT=Path(__file__).resolve().parents[1]
SOURCE=Path(__file__).with_suffix(".cpp")
OUT=ROOT/"build/endurance-v2/handoff"
BUILD=ROOT/"results/endurance-v2/handoff-build.json"
HOST=OUT/("factory_handoff.exe" if os.name=="nt" else "factory_handoff")
GUEST=OUT/"gcc_ntox86_64/factory_handoff"


def arrival_binding(source_run,kind,station_id=None,arrival_directory=None):
    expected="cell-b" if kind=="conveyor" else "cell-a"
    ensure(station_id in (None,expected),"Receiving operation belongs to a different factory cell")
    spec=station(expected)
    x,y=spec["stop_line_midpoint_xy_m"]
    y-=.15
    root=ROOT/"results/endurance-v2"/("native" if expected=="cell-b" else "near")
    candidates=[Path(arrival_directory)] if arrival_directory else [root/(p+"-adaptive") for p in ("low_centered","raised_centered","raised_offset")]
    for folder in candidates:
        m=json.loads((folder/"mission.json").read_bytes())
        if m["run_id"]!=source_run:
            continue
        n=json.loads((folder/"native.json").read_bytes())
        end=m["terminal"]
        ensure(n["status"]=="passed" and n["run_id"]==source_run and m["completed"] and
               m["model_sha256"]==model_sha256() and m["model_id"]==MODEL_ID and
               n["mission_sha256"]==sha(folder/"mission.json") and n["poses_sha256"]==sha(folder/"poses.json.gz")
               and m.get("route_id",expected)==expected and math.hypot(end["x_m"]-x,end["y_m"]-y)<=.12,
               "Source arrival was not successfully measured in the specified receiving pocket")
        return dict(station_id=expected,route_sha256=spec["route_sha256"],registered_dock_xy_m=[x,y],
                    arrival_run_id=source_run,arrival_mission_sha256=n["mission_sha256"],
                    arrival_native_sha256=sha(folder/"native.json"),arrival_poses_sha256=n["poses_sha256"])
    raise ValueError("Source arrival belongs to another station or was not supplied")


def build(qnx):
    dest=GUEST if qnx else HOST
    dest.parent.mkdir(parents=True,exist_ok=True)
    cxx=shutil.which("q++") if qnx else compiler()
    ensure(cxx,"Source the selected QNX SDP or install the host C++ compiler")
    header=dest.parent/"endurance_config.inc"
    header.write_text(f'constexpr const char *model_id="{MODEL_ID}", *model_digest="{model_sha256()}";\n',"ascii")
    flags=["-Vgcc_ntox86_64","-D_QNX_SOURCE"] if qnx else (["-static"] if os.name=="nt" else [])
    # q++ on Windows passes joined include switches through its internal driver.
    # Repository-relative arguments also work when the checkout contains a space.
    run([cxx,*flags,"-std=c++17","-O2","-Wall","-Wextra","-I"+dest.parent.relative_to(ROOT).as_posix(),
         SOURCE.relative_to(ROOT).as_posix(),"-o",dest.relative_to(ROOT).as_posix()])
    if not qnx:
        run([dest,"--self-test"])


def attest_copy(target,path,digest):
    with tempfile.TemporaryDirectory(prefix="lw-handoff-") as tmp:
        returned=Path(tmp)/"interlock"
        scp(target,target.destination+":"+path,returned)
        ensure(sha(returned)==digest,"Received guest ELF differs from the approved build")


def deploy(args):
    ensure(not args.handoff_build.exists(),"Choose a new receipt path to preserve the original")
    target,base=native_target(args)
    target.verify()
    digest=sha(GUEST)
    remote=target.remote_directory+"/factory_handoff-"+digest[:16]
    scp(target,GUEST,target.destination+":"+remote)
    attest_copy(target,remote,digest)
    fixture=subprocess.run(target.ssh("chmod 700 "+remote+" && "+remote+" --self-test"),
                           capture_output=True,text=True,check=True,timeout=12)
    ensure("PASS dock pose" in fixture.stdout,"Missing native fixture record")
    args.handoff_build.parent.mkdir(parents=True,exist_ok=True)
    write_json(args.handoff_build,dict(schema="loadwise-handoff-deployment/1",status="passed",utc=utc(),
               guest_identity=base["guest_identity"],model_sha256=model_sha256(),local_elf_sha256=digest,
               guest_roundtrip_sha256=digest,source_sha256_lf=source_sha256(SOURCE),remote=remote,
               parent_deployment_sha256=sha(args.deployment),compiler="q++ -Vgcc_ntox86_64 -std=c++17 -O2 -D_QNX_SOURCE",
               fixture_stdout=fixture.stdout.splitlines(),fixture_exit=fixture.returncode))
    print(fixture.stdout.strip(),digest)


class HandoffSession:
    """One owned controller and explicitly named source arrival. Lockstep 20 ms simulation samples."""
    def __init__(self,*,output,source_run,kind="shelf",station_id=None,arrival_directory=None,owner_config=None,
                 deployment=DEPLOYMENT,handoff_build=BUILD,proof=PROOF):
        ensure(re.fullmatch(r"[A-Za-z0-9_-]{1,96}",source_run),"Invalid source arrival ID")
        ensure(kind in ("shelf","conveyor"),"Invalid receiving station type")
        self.station=arrival_binding(source_run,kind,station_id,arrival_directory)
        self.kind=kind
        self.out=Path(output)
        self.out.mkdir(parents=True,exist_ok=True)
        ensure(not (self.out/"receipt.json").exists() and not (self.out/"exchange.ndjson.gz").exists(),
               "An existing station session must be preserved")
        self.owner_config=Path(owner_config) if owner_config else None
        self.deployment=Path(deployment or DEPLOYMENT)
        self.handoff_build=Path(handoff_build or BUILD)
        self.proof=Path(proof or PROOF)
        self.source=source_run
        self.run_id="handoff-"+self.station["station_id"]+"-"+secrets.token_hex(8)
        self.seq,self.tick=0,-1
        self.proc=self.journal=None
        self.mail=queue.Queue(maxsize=8)
        self.latencies=[]
        self.receipt=dict(schema="loadwise-station-interlock/1",run_id=self.run_id,arrival_run_id=self.source,kind=kind,
                          execution="LIVE QNX" if self.owner_config else "HOST REFERENCE",utc=utc(),
                          model_id=MODEL_ID,model_sha256=model_sha256(),status="starting",
                          station=self.station,source_sha256_lf=source_sha256(SOURCE),adapter_sha256_lf=source_sha256(Path(__file__)),
                          coupling="Synchronous 20 ms physical control update; host waits for each station interlock decision.")

    def read(self):
        try:
            data=self.mail.get(timeout=4)
        except queue.Empty:
            raise TimeoutError("Station interlock failed to reply within the host deadline") from None
        ensure(data is not None,"Station interlock exited before replying")
        return data

    def __enter__(self):
        target=None
        try:
            if self.owner_config:
                target,base=native_target(self)
                proof=json.loads(self.handoff_build.read_bytes())
                digest=proof["local_elf_sha256"]
                ensure(re.fullmatch("[0-9a-f]{64}",digest),"Malformed deployment digest")
                remote=target.remote_directory+"/factory_handoff-"+digest[:16]
                ensure(proof["schema"]=="loadwise-handoff-deployment/1" and proof["status"]=="passed" and
                       proof["guest_identity"]==base["guest_identity"] and proof["parent_deployment_sha256"]==sha(self.deployment)
                       and proof["remote"]==remote and proof["model_sha256"]==model_sha256() and
                       proof["source_sha256_lf"]==source_sha256(SOURCE) and proof["guest_roundtrip_sha256"]==digest,
                       "Native station build does not match this guest, vehicle and controller")
                attest_copy(target,remote,digest)
                invocation=target.ssh("echo LWOWNER $$; exec "+" ".join((remote,self.run_id,self.source,self.kind)))
                self.receipt.update(guest_identity=base["guest_identity"],guest_binary_sha256=digest,
                                    handoff_deployment_sha256=sha(self.handoff_build))
            else:
                ensure(HOST.is_file(),"Run python -m runtime.factory_handoff --build-host first")
                invocation=[str(HOST),self.run_id,self.source,self.kind]
                self.receipt["host_binary_sha256"]=sha(HOST)
            self.proc=subprocess.Popen(invocation,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                                       text=True,encoding="ascii",errors="replace",bufsize=1)
            self.proc.stdin.reconfigure(newline="\n")
            def receive():
                for line in self.proc.stdout:
                    self.mail.put(line.rstrip("\r\n"))
                self.mail.put(None)
            threading.Thread(target=receive,daemon=True).start()
            if target:
                owner=self.read().split()
                ensure(len(owner)==2 and owner[0]=="LWOWNER" and owner[1].isdigit() and int(owner[1])>1,"Bad native PID")
                self.receipt["guest_pid"]=int(owner[1])
            ready=self.read()
            ensure(ready==" ".join(("LWHANDOFF1","READY",self.run_id,self.source,self.kind,MODEL_ID,model_sha256())),
                   "Station interlock did not bind the original arrival and chassis")
            self.receipt["ready"]=ready
            if target:
                diag=subprocess.run(target.ssh(f'pidin -p {self.receipt["guest_pid"]} threads'),
                                    check=True,capture_output=True,text=True,timeout=12)
                self.receipt["pidin_threads"]=diag.stdout.splitlines()
            self.journal=gzip.open(self.out/"exchange.ndjson.gz","xt",encoding="ascii",newline="\n")
            write_json(self.out/"receipt.json",self.receipt)
            return self
        except Exception as err:
            self.__exit__(type(err),err,err.__traceback__)
            raise

    def decide(self,seq,tick,position_error_m,speed_mps,height_error_m,shelf_clear,receiver_contact,cargo_retained,
               transfer_progress_m,sample_age_ms,pusher_clear=False,downstream_clear=True,downstream_received=False):
        ensure(isinstance(seq,int) and isinstance(tick,int) and seq==self.seq+1 and tick>self.tick,"Reused station observation")
        def decimal(v):
            ensure(math.isfinite(v),"Non-finite station observation")
            return format(v,".17g")
        flags=(shelf_clear,receiver_contact,cargo_retained,pusher_clear,downstream_clear,downstream_received)
        ensure(all(v in (True,False) for v in flags),"Invalid contact or occupancy sensor")
        request=" ".join(("LWHANDOFF1","S",self.run_id,str(seq),str(tick),model_sha256(),self.source,
                          *map(decimal,(position_error_m,speed_mps,height_error_m)),*(str(int(v)) for v in flags[:3]),
                          *map(decimal,(transfer_progress_m,sample_age_ms)),*(str(int(v)) for v in flags[3:])))
        start=time.monotonic()
        self.proc.stdin.write(request+"\n")
        self.proc.stdin.flush()
        reply=self.read()
        elapsed=(time.monotonic()-start)*1000.
        f=reply.split()
        ensure(len(f)==13 and f[:6]==["LWHANDOFF1","C",self.run_id,str(seq),str(tick),self.source]
               and f[6] in ("WAIT","TRANSFER","SETTLE","COMPLETE","FAULT","CONVEY") and f[7] in ("0","1")
               and float(f[8]) in (0.,.13) and (float(f[8])>0)==(f[7]=="1")==(f[6]=="TRANSFER") and
               f[10] in ("0","1") and float(f[11]) in (0.,.11) and (float(f[11])>0)==(f[10]=="1")==(f[6]=="CONVEY")
               and f[12]==model_sha256(),"Invalid native station permit: "+reply)
        self.seq,self.tick=seq,tick
        self.latencies.append(elapsed)
        self.journal.write(json.dumps(dict(seq=seq,tick=tick,request=request,reply=reply,host_roundtrip_ms=elapsed),
                                      separators=(",",":"),allow_nan=False)+"\n")
        return dict(run_id=self.run_id,seq=seq,tick=tick,phase=f[6],permit=f[7]=="1",target_mps=float(f[8]),
                    reason=f[9],belt_permit=f[10]=="1",belt_mps=float(f[11]))

    def __exit__(self,kind,value,trace):
        if self.journal:
            self.journal.close()
            self.receipt["exchange_sha256"]=sha(self.out/"exchange.ndjson.gz")
        if self.proc:
            try:
                self.proc.stdin.close()
            except OSError:
                pass
            try:
                code=self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                code=self.proc.wait(timeout=5)
            self.receipt["process_exit"]=code
        if self.latencies:
            ordered=sorted(self.latencies)
            self.receipt["roundtrip_ms"]={key:ordered[math.ceil(p*len(ordered))-1] for key,p in (("p50",.5),("p95",.95),("max",1))}
        self.receipt.update(status="passed" if not kind and self.seq and self.receipt.get("process_exit")==0 else "failed",
                            samples=self.seq,ended_utc=utc())
        write_json(self.out/"receipt.json",self.receipt)


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    action=ap.add_mutually_exclusive_group(required=True)
    for name in ("build-host","build-qnx","deploy"):
        action.add_argument("--"+name,action="store_true")
    ap.add_argument("--deployment",type=Path,default=DEPLOYMENT)
    ap.add_argument("--proof",type=Path,default=PROOF)
    ap.add_argument("--handoff-build",type=Path,default=BUILD)
    ap.add_argument("--owner-config",type=Path)
    args=ap.parse_args()
    if args.deploy:
        ensure(args.owner_config,"Supply the local owner configuration to reach the pinned QNX guest")
        deploy(args)
    else:
        build(args.build_qnx)
