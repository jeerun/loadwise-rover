"""Build and run the QNX battery-exchange sequencer and its periodic watchdog."""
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
from sim.battery_exchange import make_world

SOURCE=Path(__file__).with_suffix(".cpp")
BUNDLE=ROOT/"build/outbound-battery-qnx"
BITS=("docked","stationary","isolated","latched","old_out","indexed","seated","id_ok","power_ready")
ACTIONS=("ISOLATE","UNLOCK","EXTRACT","INDEX","INSERT","LATCH","ENERGIZE","DEPART")
REASONS={"READY","VEHICLE_MOVING","DOCK_OPEN","STALE_OBSERVATION","GUEST_TIMEOUT","LATCH_CLOSED","BUS_LIVE",
         "OLD_PACK_NOT_STOWED","INDEX_NOT_ALIGNED","NEW_PACK_NOT_SEATED","PACK_ID","LOCK_UNCONFIRMED","SUPPLY_FEEDBACK"}


def check(condition,message):
    if not condition:raise ValueError(message)


def world_hash():
    return hashlib.sha256(make_world(.001)).hexdigest()


def encode(run,digest,seq,sim_s,obs):
    check(type(seq) is int and 1<=seq<=50000 and math.isfinite(sim_s) and sim_s>=0,"Invalid battery station clock")
    bits=[obs[k] for k in BITS]
    age=float(obs.get("age_ms",0.))
    check(all(v in (False,True) for v in bits) and math.isfinite(age) and age>=0,"Invalid battery station sensor")
    return " ".join(["LWBAT1",run,digest,str(seq),format(sim_s,".17g"),*[str(int(v)) for v in bits],format(age,".17g")])


def parse(run,seq,line):
    v=line.split()
    check(len(v)==7 and v[:4]==["LWBAT1","C",run,str(seq)] and v[4] in (*ACTIONS,"HOLD") and
          v[5] in REASONS and v[6].isdigit(),"Wrong QNX interlock reply")
    return dict(seq=seq,run_id=run,action=v[4],reason=v[5],guest_pulses=int(v[6]))


class Reference:
    """The portable stateful comparator. Position, contact and electrical inputs come from the trial."""
    def __init__(self):
        self.stage=0

    def decide(self,seq,sim_s,obs):
        def answer(action="HOLD",reason="READY"):
            return dict(seq=seq,run_id="host-reference",action=action,reason=reason,guest_pulses=0)
        if obs.get("age_ms",0.)>100:return answer(reason="STALE_OBSERVATION")
        if not obs["docked"]:return answer(reason="DOCK_OPEN")
        if not obs["stationary"]:return answer(reason="VEHICLE_MOVING")
        if 0<self.stage<6 and not obs["isolated"]:return answer(reason="BUS_LIVE")
        if 2<=self.stage<=4 and obs["latched"]:return answer(reason="LATCH_CLOSED")
        if self.stage>=3 and not obs["old_out"]:return answer(reason="OLD_PACK_NOT_STOWED")
        if self.stage>=4 and not obs["indexed"]:return answer(reason="INDEX_NOT_ALIGNED")
        if self.stage>=5 and not obs["seated"]:return answer(reason="NEW_PACK_NOT_SEATED")
        if self.stage>=5 and not obs["id_ok"]:return answer(reason="PACK_ID")
        if self.stage>=6 and not obs["latched"]:return answer(reason="LOCK_UNCONFIRMED")
        completed=(obs["isolated"],not obs["latched"],obs["old_out"],obs["indexed"],obs["seated"],obs["latched"],
                   not obs["isolated"] and obs["power_ready"])
        while self.stage<7:
            if self.stage==4 and completed[4] and not obs["id_ok"]:return answer(reason="PACK_ID")
            if self.stage==6 and not obs["isolated"] and not obs["power_ready"]:return answer(reason="SUPPLY_FEEDBACK")
            if not completed[self.stage]:return answer(ACTIONS[self.stage])
            self.stage+=1
        if obs["isolated"] or not obs["power_ready"]:return answer(reason="SUPPLY_FEEDBACK")
        return answer("DEPART")


def build():
    BUNDLE.mkdir(parents=True,exist_ok=True)
    digest=world_hash()
    (BUNDLE/"battery_world.inc").write_text(f'constexpr const char *battery_world_digest="{digest}";\n',"ascii",newline="\n")
    qcc=shutil.which("q++")
    check(qcc,"Source the licensed QNX SDP 8.0 environment")
    elf=BUNDLE/"battery_interlock"
    flags=["-Vgcc_ntox86_64","-D_QNX_SOURCE","-std=c++17","-O2","-Wall","-Wextra","-I"+BUNDLE.relative_to(ROOT).as_posix(),
           SOURCE.relative_to(ROOT).as_posix(),"-o",elf.relative_to(ROOT).as_posix()]
    subprocess.run([qcc,*flags],cwd=ROOT,check=True)
    write(BUNDLE/"build.json",dict(model="outbound-e-exchange/1",world_sha256=digest,elf_sha256=sha(elf),source_sha256_lf=source_sha256(SOURCE),
          compiler=subprocess.check_output([qcc,"--version"],text=True).splitlines()[0],target="gcc_ntox86_64",flags=flags))


def path_to_guest(owner,digest):
    build_receipt=read(BUNDLE/"build.json");elf=BUNDLE/"battery_interlock"
    check(digest==world_hash()==build_receipt["world_sha256"] and sha(elf)==build_receipt["elf_sha256"] and
          build_receipt["source_sha256_lf"]==source_sha256(SOURCE),"Rebuild battery interlock for the registered world")
    target,_=live_target(Path(owner),PROOF)
    remote,returned=deploy(target,elf,build_receipt["elf_sha256"])
    return target,remote,dict(build=build_receipt,guest_elf_sha256=returned,guest_identity=target.proof["guest_identity"],proof_sha256=sha(PROOF))


class BatterySession:
    def __init__(self,out,owner,run_id,world_sha256):
        check(re.fullmatch("[A-Za-z0-9_-]{1,80}",run_id),"Invalid battery session")
        self.out,self.owner,self.run_id,self.digest=Path(out),Path(owner),run_id,world_sha256
        self.seq=0;self.prev_t=-1.;self.pulses=0;self.proc=None;self.log=None

    def __enter__(self):
        self.out.mkdir(parents=True,exist_ok=True)
        check(not any((self.out/k).exists() for k in ("native.json","wire.jsonl.gz")),"Existing battery recording")
        target,remote,base=path_to_guest(self.owner,self.digest)
        self.rec=dict(schema="loadwise-battery-station-qnx/1",run_id=self.run_id,world_sha256=self.digest,status="started",
                      guest_clock="CLOCK_MONOTONIC",pulse_interval_ms=50,watchdog_ms=500,host_lease_ms=100,**base)
        try:
            self.proc=subprocess.Popen(target.ssh("exec "+remote+" "+self.run_id+" "+self.digest),
                                       stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
            self.log=gzip.open(self.out/"wire.jsonl.gz","xt",encoding="ascii",newline="\n")
            self.io=Session(self.proc,self.log)
            ready=self.io.receive().split()
            check(len(ready)==6 and ready[:4]==["LWBAT1","READY",self.run_id,self.digest] and ready[4]!=ready[5] and
                  min(int(ready[4]),int(ready[5]))>1,"Battery native processes lack registration")
            self.rec.update(status="running",ready=" ".join(ready),intake_pid=int(ready[4]),governor_pid=int(ready[5]))
            write(self.out/"native.json",self.rec)
            return self
        except Exception:
            self.__exit__(Exception,None,None)
            raise

    def decide(self,seq,sim_s,observation):
        check(seq==self.seq+1 and sim_s>self.prev_t,"Non-increasing battery sample")
        request=encode(self.run_id,self.digest,seq,sim_s,observation)
        response,elapsed=self.io.send(request)
        decision=parse(self.run_id,seq,response)
        check(decision["guest_pulses"]>=self.pulses,"Guest monotonic pulse counter regressed")
        self.pulses=decision["guest_pulses"]
        if decision["action"]!="HOLD" and elapsed/1e6+observation.get("age_ms",0)>self.rec["host_lease_ms"]:
            decision.update(action="HOLD",reason="HOST_LEASE_EXPIRED")
        self.log.write(json.dumps(dict(seq=seq,request=request,reply=response,host_roundtrip_ns=elapsed,applied=decision),
                                  separators=(",",":"))+"\n")
        self.seq,self.prev_t=seq,sim_s
        return decision

    def __exit__(self,exc,value,trace):
        if self.log:self.log.close()
        if self.proc:
            complete=False
            try:
                self.proc.stdin.close()
                if not exc:
                    end=self.io.receive().split()
                    check(len(end)==5 and end[:4]==["LWBAT1","END",self.run_id,str(self.seq)] and int(end[4])>=self.pulses,"Wrong battery completion")
                    self.rec.update(end=" ".join(end),guest_pulses=int(end[4]))
                complete=self.proc.wait(timeout=5)==0 and not exc
            finally:
                if self.proc.poll() is None:self.proc.terminate();self.proc.wait(timeout=5)
                self.rec.update(status="complete" if complete else "failed",samples=self.seq,exit_code=self.proc.returncode)
                if self.log:self.rec["wire_sha256"]=sha(self.out/"wire.jsonl.gz")
                write(self.out/"native.json",self.rec)
        return False


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--build",action="store_true",required=True)
    p.parse_args();build()
