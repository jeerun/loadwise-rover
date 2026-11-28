"""Issue matching traffic conflict-zone decisions on the host or a verified QNX guest."""
import argparse
import gzip
import json
import math
import os
from pathlib import Path
import queue
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from gazebo_bridge.endurance_campaign import native_target
from gazebo_bridge.native_campaign import ensure, write_json
from runtime.takeover_qnx import safe_error
from runtime.target_proof import sha, utc
from scripts.host import compiler, run
from scripts.provenance import source_sha256
from sim.endurance import MODEL_ID, model_sha256

SOURCE=ROOT/"runtime/factory_traffic.cpp"
PROOF=ROOT/"results/native-recheck-20261124/proof02/proof.json"
DEPLOYMENT=ROOT/"results/endurance-v2/native-build.json"
TRAFFIC_BUILD=ROOT/"results/endurance-v2/traffic-build.json"
HOST_BIN=ROOT/"build/endurance-v2"/("factory_traffic.exe" if os.name=="nt" else "factory_traffic")
GUEST_BIN=ROOT/"build/endurance-v2/gcc_ntox86_64/factory_traffic"


def compile_arbiter(qnx=False):
    dest=GUEST_BIN if qnx else HOST_BIN
    cxx=shutil.which("q++") if qnx else compiler()
    ensure(cxx,"Missing selected C++ compiler")
    dest.parent.mkdir(parents=True,exist_ok=True)
    hdr=dest.parent/"endurance_config.inc"
    hdr.write_text(f'constexpr const char* model_id = "{MODEL_ID}";\nconstexpr const char* model_digest = "{model_sha256()}";\n',
                   encoding="ascii")
    flags=["-Vgcc_ntox86_64","-D_QNX_SOURCE"] if qnx else (["-static"] if os.name=="nt" else [])
    # scripts.host.run compiles from the checkout root. Pass checkout-relative paths: the QNX driver
    # (qcc/q++) splits an absolute -I path at spaces when it forwards it to cc1plus.
    local=lambda path:path.relative_to(ROOT).as_posix()
    run([cxx,*flags,"-std=c++17","-O2","-Wall","-Wextra","-I"+local(dest.parent),local(SOURCE),"-o",local(dest)])
    if not qnx:
        run([dest,"--self-test"])


def scp(target,source,dest):
    subprocess.run(["scp","-B","-q",*target.options,"-P",target.port,str(source),str(dest)],
                   capture_output=True,timeout=20,check=True)


def deploy(args):
    target,base=native_target(args)
    target.verify()
    ensure(not args.traffic_build.exists(),"Choose a new traffic deployment receipt")
    digest=sha(GUEST_BIN)
    remote=target.remote_directory+"/factory_traffic-"+digest[:16]
    scp(target,GUEST_BIN,target.destination+":"+remote)
    with tempfile.TemporaryDirectory(prefix="lw-permit-") as tmp:
        returned=Path(tmp)/"traffic"
        scp(target,target.destination+":"+remote,returned)
        ensure(sha(returned)==digest,"Traffic executable differs on guest")
    native=subprocess.run(target.ssh("chmod 700 "+remote+" && "+remote+" --self-test"),
                          capture_output=True,check=True,text=True,timeout=10)
    args.traffic_build.parent.mkdir(parents=True,exist_ok=True)
    write_json(args.traffic_build,dict(schema="loadwise-traffic-deployment/1",status="passed",utc=utc(),
              guest_identity=base["guest_identity"],model_sha256=model_sha256(),traffic_source_sha256_lf=source_sha256(SOURCE),
              local_elf_sha256=digest,guest_roundtrip_sha256=digest,remote=remote,
              parent_deployment_sha256=sha(args.deployment),compiler="q++ -Vgcc_ntox86_64 -std=c++17 -O2 -D_QNX_SOURCE",
              fixture_output=native.stdout.splitlines(),exit=native.returncode))
    print(native.stdout.strip(),digest)


class TrafficArbiter:
    def __init__(self,*,output,mode="rolling",priority="a",owner_config=None,deployment=DEPLOYMENT,proof=PROOF,
                 traffic_build=TRAFFIC_BUILD,host_binary=HOST_BIN):
        ensure(mode in ("rolling","hold") and priority in ("a","b"),"Unknown traffic policy")
        self.out=Path(output)
        self.out.mkdir(parents=True,exist_ok=True)
        ensure(not (self.out/"receipt.json").exists(),"An existing traffic run must be preserved")
        self.run_id="traffic-"+secrets.token_hex(8)
        self.mode,self.priority=mode,priority
        self.owner_config=Path(owner_config) if owner_config else None
        self.deployment=Path(deployment) if deployment else DEPLOYMENT
        self.proof=Path(proof) if proof else PROOF
        self.host_binary=Path(host_binary) if host_binary else HOST_BIN
        self.traffic_build=Path(traffic_build)
        self.proc=self.journal=None
        self.seq=0
        self.latencies=[]
        self.incoming=queue.Queue(maxsize=8)
        self.receipt=dict(schema="loadwise-factory-traffic/1",status="starting",run_id=self.run_id,
            model_id=MODEL_ID,model_sha256=model_sha256(),mode=mode,priority=priority,utc=utc(),
            execution="LIVE QNX" if self.owner_config else "HOST REFERENCE",
            coupling="Synchronous: physics waits for the native decision at each control sample",
            source_sha256_lf=source_sha256(SOURCE),adapter_sha256_lf=source_sha256(Path(__file__)))

    def read(self):
        try:
            line=self.incoming.get(timeout=4)
        except queue.Empty:
            raise TimeoutError("Timed out waiting for the owned traffic arbiter") from None
        ensure(line is not None,"Traffic arbiter exited unexpectedly")
        return line

    def __enter__(self):
        target=None
        try:
            if self.owner_config:
                target,base=native_target(self)
                record=json.loads(self.traffic_build.read_bytes())
                digest=record["local_elf_sha256"]
                remote=target.remote_directory+"/factory_traffic-"+digest[:16]
                ensure(record["status"]=="passed" and record["parent_deployment_sha256"]==sha(self.deployment)
                       and record["remote"]==remote and digest==record["guest_roundtrip_sha256"] and
                       record["model_sha256"]==model_sha256() and record["traffic_source_sha256_lf"]==source_sha256(SOURCE),
                       "QNX admission source, ELF or vehicle differs")
                with tempfile.TemporaryDirectory(prefix="lw-traffic-session-") as tmp:
                    returned=Path(tmp)/"traffic"
                    scp(target,target.destination+":"+remote,returned)
                    ensure(sha(returned)==digest,"Session guest executable differs from deployed binary")
                # exec keeps the shell PID. The diagnostic below verifies the process while stdin is open.
                invocation=target.ssh('echo LWOWNER $$; exec '+remote+' '+self.run_id+' '+self.mode+' '+self.priority)
                self.receipt.update(guest_identity=base["guest_identity"],traffic_deployment_sha256=sha(self.traffic_build),
                                    guest_binary_sha256=digest)
            else:
                ensure(self.host_binary.is_file(),"Build host program with python -m runtime.factory_traffic --build-host")
                invocation=[str(self.host_binary),self.run_id,self.mode,self.priority]
                self.receipt["host_binary_sha256"]=sha(self.host_binary)
            self.proc=subprocess.Popen(invocation,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                                       text=True,encoding="ascii",errors="replace",bufsize=1)
            self.proc.stdin.reconfigure(newline="\n")
            def consume():
                for line in self.proc.stdout:
                    self.incoming.put(line.rstrip("\r\n"))
                self.incoming.put(None)
            threading.Thread(target=consume,daemon=True).start()
            if target:
                owner=self.read().split()
                ensure(len(owner)==2 and owner[0]=="LWOWNER" and owner[1].isdigit(),"Missing native arbiter ownership")
                pid=int(owner[1])
                ensure(pid>1,"Invalid QNX owner PID")
                self.receipt["guest_pid"]=pid
            ready=self.read()
            ensure(ready=="LWTRAFFIC1 READY "+self.run_id+" "+MODEL_ID+" "+model_sha256(),"Invalid traffic READY")
            self.receipt["ready"]=ready
            if target:
                diag=subprocess.run(target.ssh(f"pidin -p {pid} threads"),capture_output=True,text=True,timeout=10,check=True)
                self.receipt["pidin_threads"]=diag.stdout.splitlines()
            self.journal=gzip.open(self.out/"exchange.ndjson.gz","xt",encoding="ascii",newline="\n")
            write_json(self.out/"receipt.json",self.receipt)
            return self
        except Exception:
            self.__exit__(*sys.exc_info())
            raise

    def resolve(self,observation):
        o=observation
        seq=int(o["seq"])
        ensure(seq==self.seq+1 and o.get("mode",self.mode)==self.mode and o.get("priority",self.priority)==self.priority,
               "Traffic state sequence or policy changed")
        values=[o[k] for k in ("a_x_m","b_x_m","a_speed_mps","b_speed_mps")]
        controls=[int(o[k]) for k in ("a_dir","b_dir","bay_available")]
        envelope=[o[k] for k in ("predicted_clearance_m","body_half_width_m","bay_offset_m")]
        ensure(all(math.isfinite(float(v)) for v in values+envelope),"Non-finite traffic observation")
        fields=["LWTRAFFIC1","S",self.run_id,str(seq),model_sha256(),*[format(float(v),".17g") for v in values],
                *map(str,controls),*[format(float(v),".17g") for v in envelope]]
        request=" ".join(fields)
        start=time.monotonic()
        self.proc.stdin.write(request+"\n")
        self.proc.stdin.flush()
        reply=self.read()
        elapsed=(time.monotonic()-start)*1000
        fields=reply.split()
        ensure(len(fields)==15 and fields[:4]==["LWTRAFFIC1","C",self.run_id,str(seq)] and fields[-1]==model_sha256(),
               "No matching native traffic permit: "+reply)
        result=dict(run_id=self.run_id,seq=seq,a_lane=fields[4],b_lane=fields[5],a_hold=bool(int(fields[6])),
                    b_hold=bool(int(fields[7])),hold_line_m=float(fields[8]),a_cap_mps=float(fields[9]),
                    b_cap_mps=float(fields[10]),reason=fields[11],predicted_gap_m=float(fields[12]),ttm_s=float(fields[13]))
        ensure(all(result[k] in ("main","bay") for k in ("a_lane","b_lane")) and
               all(0<=result[k]<=1.05 for k in ("a_cap_mps","b_cap_mps")),"Invalid native speed or lane")
        self.journal.write(json.dumps(dict(seq=seq,request=request,reply=reply,host_roundtrip_ms=elapsed),
                           separators=(",",":"),allow_nan=False)+"\n")
        self.seq=seq
        self.latencies.append(elapsed)
        return result

    def __exit__(self,kind,value,traceback):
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
        self.receipt.update(status="passed" if not kind and self.seq and self.receipt.get("process_exit")==0 else "failed",
                            responses=self.seq,ended_utc=utc())
        if self.latencies:
            ordered=sorted(self.latencies)
            self.receipt["host_roundtrip_ms"]={key:ordered[math.ceil(q*len(ordered))-1]
                for key,q in (("p50",.5),("p95",.95),("max",1.))}
        write_json(self.out/"receipt.json",self.receipt)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    action=ap.add_mutually_exclusive_group(required=True)
    action.add_argument("--build-host",action="store_true")
    action.add_argument("--build-qnx",action="store_true")
    action.add_argument("--deploy",action="store_true")
    ap.add_argument("--owner-config",type=Path)
    ap.add_argument("--proof",type=Path,default=PROOF)
    ap.add_argument("--deployment",type=Path,default=DEPLOYMENT)
    ap.add_argument("--traffic-build",type=Path,default=TRAFFIC_BUILD)
    args=ap.parse_args()
    if args.deploy:
        ensure(args.owner_config,"Native deployment requires --owner-config")
        deploy(args)
    else:
        compile_arbiter(args.build_qnx)


if __name__=="__main__":
    try:
        main()
    except Exception as exc:
        sys.exit(safe_error(exc))
