"""A bounded observation queue for the native two-stand transfer governor."""
import argparse
import gzip
import hashlib
import json
import math
from pathlib import Path
import queue
import re
import subprocess
import threading
import time

from runtime.build_shoulder_transfer import SOURCES, ROOT, binary, folder, header, registration
from runtime.check_scout_arm import PROOF
from runtime.scout_qnx import deploy
from runtime.takeover_qnx import live_target, safe_error
from runtime.target_proof import sha, utc
from scripts.provenance import source_sha256

OBS = ("time_s","axle_x_m","axle_speed_mps","pitch_rad","pitch_rate_radps","case_x_m","case_clearance_m")
FIELDS = ("wheel_torque_nm","grip_fraction","lift_fraction","axle_goal_m","axle_reference_velocity_mps")
PHASES = {"ALIGN","CLAMP","RAISE","TRANSPORT","LOWER","RELEASE","WITHDRAW","COMPLETE","INTERLOCK"}
REASONS = {"SCHEDULE","TILT","LOW_CLEARANCE","RECEIVER_ALIGNMENT"}


def write_json(path, data):
    path.write_text(json.dumps(data,indent=2,allow_nan=False)+"\n",encoding="utf8",newline="\n")


def sample(run,obs):
    tick=obs["tick"]
    values=[float(obs[k]) for k in OBS]
    if type(tick) is not int or not 1<=tick<=2700 or not all(map(math.isfinite,values)):
        raise ValueError("Invalid sample")
    return " ".join(["LWXFER1","S",run,str(tick),*(format(v,".17g") for v in values)])


def parse(line,run,tick,reg):
    p=line.split()
    if len(p)!=12 or p[:5]!=["LWXFER1","C",run,str(tick),str(reg["lease_ms"])] or p[5] not in PHASES or p[6] not in REASONS:
        raise ValueError("Rejected command envelope")
    nums=list(map(float,p[7:]))
    if (not all(map(math.isfinite,nums)) or abs(nums[0])>reg["per_wheel_limit_nm"] or
            not all(0<=n<=1 for n in nums[1:3]) or abs(nums[3])>10 or abs(nums[4])>10):
        raise ValueError("Invalid actuator value")
    return dict(run_id=run,tick=tick,lease_ms=reg["lease_ms"],phase=p[5],reason=p[6],**dict(zip(FIELDS,nums,strict=True)))


class TransferSession:
    """One worker performs all transport I/O. The physics loop can submit/poll without waiting."""
    def __init__(self, *, output,run_id,mode="qnx",owner_config=None,lease_ms=60,bundle=None,proof=PROOF):
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,80}",run_id) or mode not in ("qnx","host") or lease_ms!=60:
            raise ValueError("Invalid transfer session parameters")
        self.run_id,self.mode,self.lease_ms=run_id,mode,lease_ms
        self.output=Path(output)
        self.owner=Path(owner_config) if owner_config else None
        self.bundle=Path(bundle) if bundle else folder(mode=="qnx")
        self.proof=Path(proof)
        self.jobs,self.results=queue.Queue(maxsize=8),queue.Queue(maxsize=8)
        self.rows=[]
        self.last_tick=0
        self.failed=threading.Event()
        self.stop=threading.Event()
        self.kill_lock=threading.Lock()
        self.proc=self.target=self.worker=None
        self.record=dict(schema="loadwise-shoulder-transfer-session/1",mode=mode,status="starting",
                         run_id=run_id,lease_ms=lease_ms,started_utc=utc(),
                         adapter_sha256_lf=source_sha256(Path(__file__)))

    def __enter__(self):
        qnx=self.mode=="qnx"
        self.reg=registration()
        build=json.loads((self.bundle/"transfer-build.json").read_bytes())
        exe=binary(self.bundle,qnx)
        if (build["target"]!=("gcc_ntox86_64" if qnx else "host") or build["binary_sha256"]!=sha(exe) or
            build["registration"]!=self.reg or build["source_sha256_lf"]!={k:source_sha256(ROOT/k) for k in SOURCES} or
            build["generated_header_sha256"]!=hashlib.sha256(header(self.reg)).hexdigest()):
            raise ValueError("Rebuild the transfer governor for this exact registration")
        self.output.mkdir(parents=True,exist_ok=False)
        self.record["build"]=build
        identity=[self.reg[k] for k in ("model","world_sha256","plan_sha256")]
        try:
            if qnx:
                if self.owner is None:
                    raise ValueError("An operator-local QNX target configuration is required")
                self.target,route_hash=live_target(self.owner,self.proof)
                self.remote,readback=deploy(self.target,exe,build["binary_sha256"])
                self.record.update(guest_identity=self.target.proof["guest_identity"],proof_sha256=sha(self.proof),
                                   bootstrap_binary_sha256=route_hash,downloaded_guest_elf_sha256=readback)
                def argv(args):
                    return self.target.ssh("exec "+self.remote+" "+" ".join(args))
            else:
                def argv(args):
                    return [str(exe),*args]
            def probe(args,payload=b""):
                return subprocess.run(argv(args),input=payload,capture_output=True,timeout=8)
            correct=probe([*identity,"identify",self.run_id])
            wrong=probe([identity[0],"0"*64,identity[2],"identify",self.run_id])
            if (correct.returncode or correct.stdout.decode().strip()!="LWXFER1 ID "+" ".join(identity)
                    or wrong.returncode!=6 or wrong.stdout):
                raise ValueError("Native compiled registration challenge failed")
            self.record["identity_challenge"]=dict(response=correct.stdout.decode().strip(),wrong_world_exit=wrong.returncode)
            self.proc=subprocess.Popen(argv([*identity,"serve",self.run_id]),stdin=subprocess.PIPE,
                                       stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,bufsize=0)
            # Bound the READY wait separately to avoid hanging even before a plant is started.
            first=queue.Queue(1)
            threading.Thread(target=lambda:first.put(self.proc.stdout.readline(256)),daemon=True).start()
            line=first.get(timeout=8).decode("ascii").strip().split()
            if len(line)!=6 or line[:3]!=["LWXFER1","READY",self.run_id]:
                raise ValueError("No session-bound ready line")
            self.pids=tuple(map(int,line[3:5]))
            if qnx and (min(self.pids)<2 or self.pids[0]==self.pids[1] or line[5]!="neutrino-msg"):
                raise ValueError("No distinct native intake and governor")
            if not qnx and (self.pids!=(0,0) or line[5]!="host-reference"):
                raise ValueError("Wrong host reference mode")
            self.record.update(status="ready",governor_pid=self.pids[0],intake_pid=self.pids[1],ipc=line[5])
            self.worker=threading.Thread(target=self._io,daemon=True)
            self.worker.start()
            write_json(self.output/"native.json",self.record)
            return self
        except Exception as exc:
            if self.proc and self.proc.poll() is None:
                self.proc.stdin.close()
                self.proc.terminate()
                self.proc.wait(timeout=5)
            self.record.update(status="failed",error=safe_error(exc))
            write_json(self.output/"native.json",self.record)
            raise

    def _io(self):
        try:
            while not self.stop.is_set():
                try:
                    row=self.jobs.get(timeout=.05)
                except queue.Empty:
                    continue
                self.proc.stdin.write((row["request"]+"\n").encode("ascii"))
                reply=self.proc.stdout.readline(768)
                received=time.monotonic_ns()
                if not reply:
                    raise EOFError("Transfer controller closed its output")
                line=reply.decode("ascii").strip()
                decision=parse(line,self.run_id,row["tick"],self.reg)
                row.update(reply=line,reply_host_mono_ns=received)
                decision.update(sample_host_mono_ns=row["sample_host_mono_ns"],reply_host_mono_ns=received)
                # The physical consumer may be suspended; drop the oldest reply if the queue is full.
                try:
                    self.results.put_nowait(decision)
                except queue.Full:
                    try:
                        self.results.get_nowait()
                    except queue.Empty:
                        pass
                    self.results.put_nowait(decision)
        except (EOFError,OSError,UnicodeError,ValueError) as exc:
            self.record["transport_end"]=safe_error(exc)
            self.failed.set()

    def submit(self,obs):
        sent=time.monotonic_ns()
        line=sample(self.run_id,obs)
        if obs["tick"]<=self.last_tick:
            return False
        self.last_tick=obs["tick"]
        row=dict(tick=obs["tick"],sample_host_mono_ns=sent,request=line)
        self.rows.append(row)
        if self.failed.is_set() or self.stop.is_set():
            row["dropped"]="disconnected"
            return False
        try:
            self.jobs.put_nowait(row)
            return True
        except queue.Full:
            row["dropped"]="bounded_queue"
            return False

    def _fresh(self,d):
        return time.monotonic_ns()-d["sample_host_mono_ns"]<=self.lease_ms*1_000_000

    def poll(self):
        while True:
            try:
                decision=self.results.get_nowait()
            except queue.Empty:
                return None
            if self._fresh(decision):
                return decision

    def decide(self,obs):
        if not self.submit(obs):
            return None
        deadline=self.rows[-1]["sample_host_mono_ns"]+self.lease_ms*1_000_000
        while True:
            remaining=(deadline-time.monotonic_ns())/1e9
            if remaining<=0:
                return None
            try:
                decision=self.results.get(timeout=remaining)
            except queue.Empty:
                return None
            if decision["tick"]==obs["tick"] and self._fresh(decision):
                return decision

    def terminate_guest(self):
        """Signal the exact running process pair once, using a separate verified SSH channel."""
        with self.kill_lock:
            if "termination" in self.record:
                return self.record["termination"]
            if self.mode!="qnx":
                raise ValueError("Guest termination requires actual QNX mode")
            gov,intake=self.pids
            result=dict(governor_pid=gov,intake_pid=intake,signal="SIGTERM",requested_host_mono_ns=time.monotonic_ns())
            self.record["termination"]=result
            # A fresh random, mode-0700 upload path and the per-run token distinguish this session.
            # Holding the serving SSH pipe open prevents a normal close during the ownership check.
            def remote(command):
                return subprocess.run(self.target.ssh(command),capture_output=True,text=True,timeout=8)
            for pid in self.pids:
                identity=remote(f"pidin -p {pid} arguments")
                if (identity.returncode or self.remote not in identity.stdout or self.run_id not in identity.stdout
                        or str(pid) not in identity.stdout):
                    result["error"]="session process identity could not be verified"
                    raise RuntimeError(result["error"])
            result["pre_live"]=[True,True]
            signaled=remote(f"kill -TERM {gov} {intake}")
            result.update(signal_exit=signaled.returncode,signal_confirmed_host_mono_ns=time.monotonic_ns())
            for _ in range(8):
                report=remote(f"for p in {gov} {intake}; do if test -d /proc/$p; then echo live; else echo ended; fi; done")
                states=report.stdout.split()
                if report.returncode==0 and states==["ended","ended"]:
                    break
                time.sleep(.05)
            result.update(post_live=[s=="live" for s in states],verified_host_mono_ns=time.monotonic_ns())
            if result["signal_exit"] or states!=["ended","ended"]:
                raise RuntimeError("The guest did not confirm both owned processes ended")
            return result

    def __exit__(self,et,exc,tb):
        self.stop.set()
        with self.kill_lock:
            self.proc.stdin.close()
            try:
                code=self.proc.wait(timeout=4)
            except subprocess.TimeoutExpired:
                self.proc.terminate()
                code=self.proc.wait(timeout=4)
        self.worker.join(timeout=3)
        self.proc.stdout.close()
        trace=self.output/"exchange.jsonl.gz"
        with gzip.open(trace,"wt",encoding="ascii",newline="\n") as stream:
            for row in self.rows:
                stream.write(json.dumps(row,separators=(",",":"))+"\n")
        expected_exit=(code==0 or (self.record.get("termination",{}).get("post_live")==[False,False]))
        self.record.update(status="completed" if exc is None and expected_exit and not self.worker.is_alive() else "failed",
                           finished_utc=utc(),process_exit=code,submitted=len(self.rows),
                           replies=sum("reply" in row for row in self.rows),exchange_sha256=sha(trace))
        if exc:
            self.record["error"]=safe_error(exc)
        write_json(self.output/"native.json",self.record)
        if not exc and self.record["status"]!="completed":
            raise RuntimeError("Incomplete transfer controller session")


def probe(args):
    run="transfer-smoke-"+str(time.time_ns())
    def state(tick,**kwargs):
        return dict(dict.fromkeys(OBS,0.),tick=tick,time_s=tick*.01,**kwargs)
    with TransferSession(output=args.out,run_id=run,mode=args.mode,owner_config=args.owner_config) as ctl:
        observations=[state(1),state(200),state(520),state(888,case_clearance_m=.2),state(975,case_clearance_m=.01)]
        commands=[ctl.decide(o) for o in observations]
        if [d and d["phase"] for d in commands]!=["ALIGN","CLAMP","RAISE","TRANSPORT","INTERLOCK"]:
            raise RuntimeError("Commissioning fixture did not pass the native phase and clearance gates")
        if args.terminate:
            ctl.terminate_guest()
    print(json.dumps(dict(run_id=run,phases=[d["phase"] for d in commands],receipt=str(args.out/"native.json"))))


if __name__ == "__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--mode",choices=("host","qnx"),default="host")
    ap.add_argument("--owner-config",type=Path)
    ap.add_argument("--out",type=Path,required=True)
    ap.add_argument("--terminate",action="store_true")
    probe(ap.parse_args())
