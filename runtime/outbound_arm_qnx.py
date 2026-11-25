"""Build, exercise and connect the QNX SCARA transfer/release interlock."""
import argparse
import gzip
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
import subprocess
import time

from gazebo_bridge.mixed_floor import write
from gazebo_bridge.mixed_floor_world import ROOT,read,sha
from runtime.check_scout_arm import PROOF
from runtime.scout_qnx import Session,deploy
from runtime.takeover_qnx import live_target
from scripts.provenance import source_sha256
from sim.outbound_arm import make_world

SOURCE = Path(__file__).with_suffix(".cpp")
BUILD = ROOT / "build/outbound-arm-qnx"
LEASE_MS = 100


def check(ok, message):
    if not ok:raise ValueError(message)


def registered_world():
    return hashlib.sha256(make_world(.001)).hexdigest()


def build():
    BUILD.mkdir(parents=True,exist_ok=True)
    digest=registered_world()
    (BUILD/"arm_world.inc").write_text(f'constexpr const char* arm_world_digest="{digest}";\n',"ascii",newline="\n")
    compiler=shutil.which("q++")
    check(compiler,"Source QNX SDP 8.0 before building")
    elf=BUILD/"outbound_arm"
    flags=["-Vgcc_ntox86_64","-D_QNX_SOURCE","-std=c++17","-O2","-Wall","-Wextra",
           "-I"+BUILD.relative_to(ROOT).as_posix(),SOURCE.relative_to(ROOT).as_posix(),"-o",elf.relative_to(ROOT).as_posix()]
    subprocess.run([compiler,*flags],cwd=ROOT,check=True)
    write(BUILD/"build.json",dict(target="gcc_ntox86_64",flags=flags,compiler=subprocess.check_output([compiler,"--version"],text=True).splitlines()[0],
          source_sha256_lf=source_sha256(SOURCE),world_sha256=digest,elf_sha256=sha(elf)))


def reference(request,both_contacts,fixture_clearance_m,at_destination,receiver_supported,station_ready):
    """Stateless mechanical guards used by the host baseline. Native code also owns leg order."""
    if request=="IDLE":reason="IDLE"
    elif not station_ready:reason="STATION_OCCUPIED"
    elif request=="MOVE":
        reason=("BILATERAL_GRIP" if not both_contacts else "LIFT_CLEARANCE" if fixture_clearance_m<.075 else "TRAVEL_GRANTED")
    elif request=="OPEN":
        reason=("ALIGNMENT" if not at_destination else "RECEIVER_SUPPORT" if not receiver_supported else "RELEASE_GRANTED")
    else:raise ValueError("Unknown requested SCARA transition")
    return dict(reason=reason,travel_permit=reason=="TRAVEL_GRANTED",release_permit=reason=="RELEASE_GRANTED")


def text_sample(run,digest,seq,t,request,a,b,both,gap,aligned,supported,ready,age):
    check(request in ("IDLE","MOVE","OPEN") and (a,b) in (("A","B"),("B","A")),"Unknown SCARA request")
    flags=(both,aligned,supported,ready)
    check(all(v in (True,False) for v in flags) and all(math.isfinite(v) for v in (t,gap,age)),"Invalid SCARA sample")
    return " ".join(("LWARM1",run,digest,str(seq),format(t,".17g"),request,a,b,str(int(both)),format(gap,".17g"),
                      str(int(aligned)),str(int(supported)),str(int(ready)),format(age,".17g")))


def parsed(run,seq,line):
    f=line.split()
    check(len(f)==7 and f[:4]==["LWARM1","C",run,str(seq)] and f[4:6] in (["0","0"],["0","1"],["1","0"]),
          "Native arm permit failed closed or mismatched its sample")
    reasons={"IDLE","LEG_DIRECTION","PHASE_ORDER","STALE_SAMPLE","STATION_OCCUPIED","BILATERAL_GRIP",
             "LIFT_CLEARANCE","ALIGNMENT","RECEIVER_SUPPORT","TRAVEL_GRANTED","RELEASE_GRANTED"}
    check(f[6] in reasons and (f[4]=="1")== (f[6]=="TRAVEL_GRANTED") and (f[5]=="1")== (f[6]=="RELEASE_GRANTED"),
          "Unexpected arm response")
    return dict(run_id=run,seq=seq,travel_permit=f[4]=="1",release_permit=f[5]=="1",reason=f[6])


def fixtures(target,program,digest):
    run="arm-wire-fixture"
    # Three invalid stream frames precede each real permit; none can advance the sequence.
    plan=[("A","B","OPEN",True,.10,True,True,True,0,"PHASE_ORDER"),
          ("A","B","MOVE",False,.1,False,False,True,0,"BILATERAL_GRIP"),
          ("A","B","MOVE",True,.0749,False,False,True,0,"LIFT_CLEARANCE"),
          ("A","B","MOVE",True,.1,False,False,False,0,"STATION_OCCUPIED"),
          ("A","B","MOVE",True,.1,False,False,True,101,"STALE_SAMPLE"),
          ("A","B","MOVE",True,.1,False,False,True,0,"TRAVEL_GRANTED"),
          ("A","B","OPEN",True,.01,False,True,True,0,"ALIGNMENT"),
          ("A","B","OPEN",True,.01,True,False,True,0,"RECEIVER_SUPPORT"),
          ("A","B","OPEN",True,.01,True,True,True,0,"RELEASE_GRANTED"),
          ("B","A","MOVE",True,.1,False,False,True,0,"TRAVEL_GRANTED"),
          ("B","A","OPEN",True,.01,True,True,True,0,"RELEASE_GRANTED")]
    requests=[text_sample(run,digest,i,i*.01,k,a,b,c,g,al,s,ready,age) for i,(a,b,k,c,g,al,s,ready,age,_) in enumerate(plan,1)]
    invalid=[requests[0].replace(run,"old-session"),requests[0].replace(digest,"0"*64),requests[0].replace(" 1 "," 9 ",1)]
    stream=invalid+requests+[requests[-1]]
    proc=subprocess.run(target.ssh("exec "+program+" "+run+" "+digest),input=("\n".join(stream)+"\n").encode("ascii"),
                        capture_output=True,timeout=10,check=True)
    answers=proc.stdout.decode("ascii").splitlines()
    check(len(answers)==len(stream)+2 and all(s.startswith("LWARM1 STOP ") for s in answers[1:4]+answers[-2:-1]),"Unexpected negative arm permit")
    for i,row in enumerate(plan,1):
        check(parsed(run,i,answers[i+3])["reason"]==row[-1],"Wrong native guard result")
    wrong=subprocess.run(target.ssh("exec "+program+" "+run+" "+"0"*64),capture_output=True,timeout=8)
    check(wrong.returncode==6 and not wrong.stdout,"Wrong world accepted")
    return dict(requests=stream,replies=answers,wrong_world_exit=wrong.returncode)


class ArmPermit:
    """One owned 100 Hz session. Grants apply only to the originating transition."""
    def __init__(self,*,out,owner_config,geometry_sha256,run_id):
        self.out=Path(out);self.owner=Path(owner_config);self.digest=geometry_sha256;self.run_id=run_id
        check(re.fullmatch(r"[A-Za-z0-9_-]{1,80}",run_id) and self.digest==registered_world(),"Invalid arm run or world")
        self.seq=0;self.log=None;self.proc=None;self.grants=[]

    def __enter__(self):
        self.out.mkdir(parents=True,exist_ok=True)
        check(not any((self.out/p).exists() for p in ("native.json","wire.jsonl.gz")),"Existing arm session")
        b=read(BUILD/"build.json");elf=BUILD/"outbound_arm"
        check(b["world_sha256"]==self.digest and b["source_sha256_lf"]==source_sha256(SOURCE) and b["elf_sha256"]==sha(elf),"Rebuild the registered QNX arm binary")
        target,_=live_target(self.owner,PROOF)
        exe,deployed=deploy(target,elf,b["elf_sha256"])
        tests=fixtures(target,exe,self.digest)
        self.rec=dict(schema="loadwise-outbound-arm-qnx/1",status="starting",run_id=self.run_id,world_sha256=self.digest,build=b,
                      guest_identity=target.proof["guest_identity"],proof_sha256=sha(PROOF),guest_binary_sha256=deployed,
                      wire_fixtures=tests,host_lease_ms=LEASE_MS,transport="QNX Neutrino MsgSend/MsgReceive/MsgReply; 100 ms send/reply TimerTimeout")
        try:
            self.proc=subprocess.Popen(target.ssh("exec "+exe+" "+self.run_id+" "+self.digest),stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
            self.log=gzip.open(self.out/"wire.jsonl.gz","xt",encoding="ascii",newline="\n")
            self.io=Session(self.proc,self.log)
            ready=self.io.receive().split()
            check(len(ready)==6 and ready[:4]==["LWARM1","READY",self.run_id,self.digest] and
                  int(ready[4])>1 and int(ready[5])>1 and ready[4]!=ready[5],"Native arm IPC identities unproven")
            self.rec.update(status="running",intake_pid=int(ready[4]),governor_pid=int(ready[5]),ready_line=" ".join(ready))
            write(self.out/"native.json",self.rec)
            return self
        except Exception:
            self.__exit__(Exception,None,None)
            raise

    def decide(self,seq,sim_s,request,origin,destination,both_contacts,fixture_clearance_m,at_destination,receiver_supported,station_ready,*,sample_age_ms=0.):
        check(type(seq) is int and seq==self.seq+1,"Repeated or skipped arm observation")
        request_line=text_sample(self.run_id,self.digest,seq,sim_s,request,origin,destination,both_contacts,fixture_clearance_m,
                                 at_destination,receiver_supported,station_ready,sample_age_ms)
        reply,elapsed=self.io.send(request_line)
        decision=parsed(self.run_id,seq,reply)
        if (decision["travel_permit"] or decision["release_permit"]) and elapsed/1e6+sample_age_ms>LEASE_MS:
            decision.update(travel_permit=False,release_permit=False,reason="HOST_EXPIRED")
        self.seq=seq
        if decision["travel_permit"] or decision["release_permit"]:
            self.grants.append(dict(seq=seq,sim_s=sim_s,request=request,origin=origin,destination=destination))
        self.log.write(json.dumps(dict(seq=seq,request=request_line,reply=reply,host_roundtrip_ns=elapsed,applied=decision),separators=(",",":"))+"\n")
        return decision

    def __exit__(self,kind,value,trace):
        if self.log:self.log.close()
        complete=False
        if self.proc:
            try:
                self.proc.stdin.close()
                if not kind:
                    done=self.io.receive()
                    check(done==f"LWARM1 END {self.run_id} {self.seq}","Unclean native shutdown")
                    self.rec["end_line"]=done
                complete=self.proc.wait(timeout=5)==0 and not kind
            finally:
                if self.proc.poll() is None:
                    self.proc.terminate()
                    self.proc.wait(timeout=5)
                if hasattr(self,"rec"):
                    self.rec.update(status="completed" if complete else "failed",samples=self.seq,transition_grants=self.grants,process_exit=self.proc.returncode)
                    if (self.out/"wire.jsonl.gz").is_file():self.rec["wire_sha256"]=sha(self.out/"wire.jsonl.gz")
                    write(self.out/"native.json",self.rec)
        return False


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build",required=True,action="store_true")
    parser.parse_args()
    build()
