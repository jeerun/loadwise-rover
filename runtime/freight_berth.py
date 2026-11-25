"""Run the freight lift, independent pallet and receiver through one measured interlock."""
import argparse
import gzip
import json
import math
from pathlib import Path
import re
import shutil
import subprocess

from gazebo_bridge.mixed_floor import write
from gazebo_bridge.mixed_floor_world import ROOT, read, sha
from runtime.check_scout_arm import PROOF
from runtime.scout_qnx import Session, deploy
from runtime.takeover_qnx import live_target
from scripts.provenance import source_sha256

SRC=Path(__file__).with_suffix(".cpp")
BUILD=ROOT/"build/freight-berth-qnx"
FLAGS=("docked","berth_locked","pallet_on_lift","platform_level","platform_stopped","receiver_supported",
       "pallet_at_slot","pusher_home","lift_home","receiver_clear")
ACTIONS=("HOLD","RAISE","HOLD_HOIST","FEED","RETRACT","LOWER","COMPLETE")


def require(ok,message):
    if not ok:
        raise ValueError(message)


def sample_line(run,world,seq,t,o):
    return " ".join(["LWBERTH1",run,world,str(seq),format(t,".12g"),
                     *(str(int(o[k])) for k in FLAGS),str(o["load_kg"]),str(o["age_ms"])])


def fixture_samples():
    initial={k:False for k in FLAGS}
    initial.update(docked=True,berth_locked=True,pallet_on_lift=True,platform_stopped=True,
                   pusher_home=True,lift_home=True,receiver_clear=True,load_kg=120.,age_ms=0.)
    def with_(**changes):
        return {**initial,**changes}
    on_car=dict(pallet_on_lift=False,receiver_supported=True,pallet_at_slot=True,receiver_clear=False)
    raised=dict(lift_home=False,platform_level=True)
    return [(with_(docked=False),"HOLD","UNDOCKED"),(with_(age_ms=101.),"HOLD","STALE"),
            (with_(berth_locked=False),"HOLD","UNLOCKED"),(with_(load_kg=121.),"HOLD","LOAD_MASS"),
            (with_(receiver_clear=False),"HOLD","RECEIVER_OCCUPIED"),
            (with_(pallet_on_lift=False),"HOLD","FLOOR_SUPPORT"),(with_(),"RAISE","FLOOR_SUPPORT"),
            (with_(lift_home=False),"RAISE","LIFT_TRAVEL"),
            (with_(**raised,platform_stopped=False),"HOLD_HOIST","LEVEL_SETTLE"),
            (with_(**raised),"FEED","PALLET_FEED"),
            (with_(**raised,**on_car,pusher_home=False),"RETRACT","RECEIVER_SUPPORTED"),
            (with_(**raised,**on_car),"LOWER","EMPTY_RETURN"),
            (with_(**on_car),"COMPLETE","LOAD_SEATED")]


def native_fixtures(target,exe,world):
    run="berth-probe"
    samples=fixture_samples()
    lines=[sample_line(run,world,i,i*.01,o) for i,(o,_,_) in enumerate(samples,1)]
    invalid=[lines[0].replace(run,"wrong-run"),lines[0].replace(world,"0"*64),lines[0].replace(" 1 0.01 "," 2 0.01 "),
             lines[0].replace("120.0","nan"),lines[0].replace("120.0","inf")]
    stream=invalid+lines+[lines[-1]]
    proc=subprocess.run(target.ssh("exec "+exe+" "+run+" "+world),input=("\n".join(stream)+"\n").encode(),
                        capture_output=True,timeout=12,check=True)
    replies=proc.stdout.decode("ascii").splitlines()
    require(len(replies)==len(stream)+2 and all(x.startswith("LWBERTH1 STOP ") for x in replies[1:1+len(invalid)]+replies[-2:-1]),
            "Malformed or repeated native test frame advanced the state")
    for i,(_,action,reason) in enumerate(samples,1):
        require(replies[len(invalid)+i]==f"LWBERTH1 C {run} {i} {action} {reason}","Wrong physical guard test")
    wrong=subprocess.run(target.ssh("exec "+exe+" "+run+" "+"0"*64),capture_output=True,timeout=6)
    require(wrong.returncode==6 and not wrong.stdout,"Unregistered SDF admitted")
    return dict(requests=stream,replies=replies,wrong_world_exit=wrong.returncode)


def build(paths):
    digests=sorted({sha(Path(p)) for p in paths})
    require(digests,"At least one commissioning world is required")
    BUILD.mkdir(parents=True,exist_ok=True)
    header=BUILD/"berth_worlds.inc"
    header.write_text("constexpr const char* worlds[]={"+",".join(json.dumps(d) for d in digests)+"};\n",
                      encoding="ascii",newline="\n")
    cc=shutil.which("q++")
    require(cc,"Activate the QNX SDP before building")
    exe=BUILD/"freight-berth"
    options=["-Vgcc_ntox86_64","-D_QNX_SOURCE","-std=c++17","-O2","-Wall","-Wextra",
             "-I"+BUILD.relative_to(ROOT).as_posix(),SRC.relative_to(ROOT).as_posix(),"-o",exe.relative_to(ROOT).as_posix()]
    subprocess.run([cc,*options],cwd=ROOT,check=True,timeout=90)
    write(BUILD/"build.json",dict(registered_world_sha256=digests,elf_sha256=sha(exe),
          source_sha256_lf=source_sha256(SRC),header_sha256=sha(header),options=options,
          compiler=subprocess.check_output([cc,"--version"],text=True).splitlines()[0]))


class Reference:
    def __init__(self):
        self.phase="intake"

    def step(self,o):
        if o["age_ms"]>100: return "HOLD","STALE"
        if not o["docked"]: return "HOLD","UNDOCKED"
        if not o["berth_locked"]: return "HOLD","UNLOCKED"
        if abs(o["load_kg"]-120)>.05: return "HOLD","LOAD_MASS"
        if self.phase=="intake":
            if not o["receiver_clear"]: return "HOLD","RECEIVER_OCCUPIED"
            if not o["pallet_on_lift"]: return "HOLD","FLOOR_SUPPORT"
            if not o["lift_home"] or not o["pusher_home"]: return "HOLD","PLATFORM_POSITION"
            self.phase="raising"
            return "RAISE","FLOOR_SUPPORT"
        if self.phase=="raising":
            if not o["receiver_clear"]: return "HOLD","RECEIVER_OCCUPIED"
            if not o["pallet_on_lift"]: return "HOLD","SUPPORT_LOST"
            if not o["platform_level"]: return "RAISE","LIFT_TRAVEL"
            if not o["platform_stopped"]: return "HOLD_HOIST","LEVEL_SETTLE"
            self.phase="feeding"
        if self.phase=="feeding":
            if not o["platform_level"] or not o["platform_stopped"]: return "HOLD","PLATFORM_POSITION"
            if not (o["receiver_supported"] and o["pallet_at_slot"]): return "FEED","PALLET_FEED"
            self.phase="retracting"
        if not o["receiver_supported"] or not o["pallet_at_slot"]: return "HOLD","SUPPORT_LOST"
        if self.phase=="retracting":
            if not o["pusher_home"]: return "RETRACT","RECEIVER_SUPPORTED"
            self.phase="lowering"
        if self.phase=="lowering" and not o["lift_home"]: return "LOWER","EMPTY_RETURN"
        self.phase="completed"
        return "COMPLETE","LOAD_SEATED"


class FreightBerthSession:
    """Sample at 100 Hz. Native mode checks binary, run, finite sensors, sequence, and reply age."""
    def __init__(self,output,owner_config,run_id,world_sha256):
        self.out=Path(output); self.owner=owner_config; self.run=run_id; self.world=world_sha256
        require(re.fullmatch(r"[A-Za-z0-9_-]{1,80}",run_id) and re.fullmatch(r"[a-f0-9]{64}",world_sha256),
                "Invalid workcell identity")
        self.seq=0;self.last=None;self.reference=Reference();self.proc=None;self.log=None;self.target=None;self.remote=None
        self.receipt=dict(schema="loadwise-freight-berth-control/1",run_id=run_id,world_sha256=world_sha256,
                          mode="QNX" if owner_config else "HOST",status="starting")

    def __enter__(self):
        if not self.owner:
            return self
        self.out.mkdir(parents=True,exist_ok=True)
        require(not any((self.out/n).exists() for n in ("native.json","wire.jsonl.gz")),"Existing freight-berth session")
        b=read(BUILD/"build.json");exe=BUILD/"freight-berth"
        require(self.world in b["registered_world_sha256"] and sha(exe)==b["elf_sha256"] and
                source_sha256(SRC)==b["source_sha256_lf"],"Rebuild for this measured workcell")
        try:
            self.target,_=live_target(self.owner,PROOF)
            self.remote,deployed=deploy(self.target,exe,b["elf_sha256"])
            require(deployed==b["elf_sha256"] and re.fullmatch(r"/tmp/scout-[a-f0-9]{16}/scout_balance",self.remote),
                    "Guest binary or owned path mismatch")
            fixtures=native_fixtures(self.target,self.remote,self.world)
            self.proc=subprocess.Popen(self.target.ssh("exec "+self.remote+" "+self.run+" "+self.world),
                                       stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
            self.io=Session(self.proc,None)
            ready=self.io.receive().split()
            require(len(ready)==6 and ready[:4]==["LWBERTH1","READY",self.run,self.world] and
                    min(map(int,ready[4:]))>1 and ready[4]!=ready[5],"Missing distinct QNX intake and governor processes")
            self.receipt.update(build=b,guest_elf_sha256=deployed,guest_identity=self.target.proof["guest_identity"],
                                ready=" ".join(ready),ipc_deadline_ms=100,status="running",
                                adapter_sha256_lf=source_sha256(Path(__file__)),fixtures=fixtures)
            self.log=gzip.open(self.out/"wire.jsonl.gz","xt",encoding="ascii",newline="\n")
            write(self.out/"native.json",self.receipt)
            return self
        except BaseException:
            self.__exit__(Exception,None,None)
            raise

    def decide(self,seq,sim_s,obs):
        require(seq==self.seq+1 and math.isfinite(sim_s) and 0<=sim_s<=600 and
                (self.last is None or abs(sim_s-self.last-.01)<1e-7),"Nonmonotone freight sample")
        require(all(obs[k] in (False,True) for k in FLAGS) and all(math.isfinite(obs[k]) for k in ("load_kg","age_ms"))
                and 0<=obs["load_kg"]<=5000 and 0<=obs["age_ms"]<=10000,"Invalid freight observation")
        self.seq=seq;self.last=sim_s
        if not self.owner:
            action,reason=self.reference.step(obs)
            return dict(action=action,reason=reason,seq=seq,run_id=self.run)
        line=sample_line(self.run,self.world,seq,sim_s,obs)
        reply,elapsed=self.io.send(line)
        tokens=reply.split()
        require(len(tokens)==6 and tokens[:4]==["LWBERTH1","C",self.run,str(seq)] and tokens[4] in ACTIONS,
                "Unexpected QNX freight decision")
        action,reason=tokens[4:6]
        require((action,reason)==self.reference.step(obs),"Native decision disagrees with independent commissioning model")
        # A late decision cannot start or continue plant motion.
        if elapsed>100_000_000:
            action,reason="HOLD","HOST_EXPIRED"
        d=dict(action=action,reason=reason,seq=seq,run_id=self.run)
        self.log.write(json.dumps(dict(seq=seq,time_s=sim_s,request=line,reply=reply,applied=d,host_roundtrip_ns=elapsed),
                                  separators=(",",":"))+"\n")
        return d

    def __exit__(self,kind,value,traceback):
        if not self.owner: return False
        try:
            if self.proc:
                self.proc.stdin.close()
                if not kind:
                    end=self.io.receive()
                    require(end==f"LWBERTH1 END {self.run} {self.seq}","Guest did not finish the measured session")
                    self.receipt["end"]=end
                self.receipt["exit_code"]=self.proc.wait(timeout=5)
                if not kind: require(self.proc.returncode==0,"Guest stopped early")
        finally:
            if self.proc and self.proc.poll() is None:
                self.proc.terminate();self.proc.wait(timeout=5)
            if self.log:
                self.log.close()
                self.receipt.update(status="failed" if kind or self.proc.returncode!=0 else "complete",
                                    samples=self.seq,wire_sha256=sha(self.out/"wire.jsonl.gz"))
                write(self.out/"native.json",self.receipt)
            if self.target and self.remote and re.fullmatch(r"/tmp/scout-[a-f0-9]{16}/scout_balance",self.remote):
                subprocess.run(self.target.ssh("rm -f "+self.remote+" && rmdir "+self.remote.rsplit("/",1)[0]),
                               timeout=10,check=True,capture_output=True)
        return False


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build",action="store_true",required=True)
    parser.add_argument("--world",type=Path,action="append",required=True)
    build(parser.parse_args().world)
