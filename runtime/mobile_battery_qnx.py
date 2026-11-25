"""Run the mobile battery exchange with separate native station and travel decisions."""
import argparse
from contextlib import ExitStack
import gzip
import hashlib
import json
import math
from pathlib import Path
import shutil
import subprocess
import time

from gazebo_bridge.mixed_floor import host_route, write
from runtime import battery_interlock as station
from runtime.battery_interlock import ROOT, SOURCE, PROOF, check, sha
from runtime.scout_qnx import Session, deploy
from runtime.takeover_qnx import NativeRoute, live_target
from scripts.provenance import source_sha256
from sim.mobile_battery import loaded_parameters, make_world


BUNDLE = ROOT / "build/mobile-battery-qnx"
LEASE_MS = 100
REACTION_S = .09


def world_hash():
    return hashlib.sha256(make_world(.001)).hexdigest()


def build():
    BUNDLE.mkdir(parents=True, exist_ok=True)
    digest = world_hash()
    (BUNDLE / "battery_world.inc").write_text(
        f'constexpr const char *battery_world_digest="{digest}";\n',encoding="ascii",newline="\n")
    qcc = shutil.which("q++")
    check(qcc, "Source the QNX 8 SDP environment")
    elf = BUNDLE / "mobile_battery"
    args = ["-Vgcc_ntox86_64", "-D_QNX_SOURCE", "-std=c++17", "-O2", "-Wall", "-Wextra",
            "-I" + BUNDLE.relative_to(ROOT).as_posix(), SOURCE.relative_to(ROOT).as_posix(),
            "-o", elf.relative_to(ROOT).as_posix()]
    subprocess.run([qcc, *args], cwd=ROOT, check=True)
    write(BUNDLE / "build.json", dict(model="mobile-battery/1", world_sha256=digest, elf_sha256=sha(elf),
          source_sha256_lf=source_sha256(SOURCE), compiler=subprocess.check_output([qcc,"--version"], text=True).splitlines()[0],
          target="gcc_ntox86_64", flags=args))


class RegisteredStation(station.BatterySession):
    """Bind the existing station protocol and watchdog to this specific mobile plant."""
    def __enter__(self):
        self.out.mkdir(parents=True, exist_ok=False)
        record = json.loads((BUNDLE / "build.json").read_bytes())
        elf = BUNDLE / "mobile_battery"
        check(record["world_sha256"] == world_hash() == self.digest and sha(elf) == record["elf_sha256"]
              and source_sha256(SOURCE) == record["source_sha256_lf"], "Unregistered mobile station build")
        target, _ = live_target(self.owner, PROOF)
        remote, returned = deploy(target, elf, record["elf_sha256"])
        self.rec = dict(schema="loadwise-mobile-station-qnx/1", run_id=self.run_id, world_sha256=self.digest,
                        build=record, guest_elf_sha256=returned, guest_identity=target.proof["guest_identity"],
                        proof_sha256=sha(PROOF), guest_clock="CLOCK_MONOTONIC", pulse_interval_ms=50,
                        watchdog_ms=500, host_lease_ms=LEASE_MS, status="started")
        try:
            self.proc = subprocess.Popen(target.ssh("exec " + remote + " " + self.run_id + " " + self.digest),
                                        stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
            self.log = gzip.open(self.out / "wire.jsonl.gz", "xt", encoding="ascii", newline="\n")
            self.io = Session(self.proc, self.log)
            ready = self.io.receive().split()
            check(len(ready)==6 and ready[:4]==["LWBAT1","READY",self.run_id,self.digest] and
                  len(set(ready[4:]))==2 and min(map(int,ready[4:]))>1, "Mobile native station registration failed")
            self.rec.update(ready=" ".join(ready), intake_pid=int(ready[4]), governor_pid=int(ready[5]), status="running")
            write(self.out / "native.json", self.rec)
            return self
        except Exception:
            self.__exit__(Exception, None, None)
            raise


def route_message(params, speed, request, distance):
    x, y, h = params["com_m"]
    vals = (abs(speed), request, distance, 1000., 0., params["mass_kg"], x, y, h, *params["support_half_m"],
            params["friction_mu"], params["drive_force_n"], params["brake_force_n"], REACTION_S, h)
    check(all(math.isfinite(v) for v in vals) and request >= 0, "Invalid mobile drive sample")
    return "LWROUTE1 adaptive " + " ".join(format(v, ".17g") for v in vals)


class MobileBatterySession:
    """One outstanding decision per native process; station permission gates all departure requests."""
    def __init__(self,out,owner,run_id,world_sha256):
        self.out, self.owner, self.run_id, self.digest = Path(out), owner, run_id, world_sha256
        self.seq, self.last_t = 0, -1.
        self.engaged = self.released = False
        self.stack = ExitStack()
        self.params = loaded_parameters()

    def __enter__(self):
        allowed = {world_hash()}
        if self.owner is None:
            allowed.add(hashlib.sha256(make_world(.0005)).hexdigest())
        check(self.digest in allowed, "Mobile battery source and station registration disagree")
        self.out.mkdir(parents=True, exist_ok=True)
        try:
            self.journal = self.stack.enter_context(gzip.open(self.out/"mobile-control.jsonl.gz","xt",encoding="ascii",newline="\n"))
            if self.owner is not None:
                drive = self.stack.enter_context(NativeRoute(Path(self.owner),PROOF,self.out/"drive-control",self.run_id))
                self.exchange = drive.exchange
                self.station = self.stack.enter_context(RegisteredStation(self.out/"station-control",self.owner,self.run_id,self.digest))
            else:
                binary = ROOT / "build/route_governor"
                if not binary.exists(): binary = binary.with_suffix(".exe")
                self.exchange = self.stack.enter_context(host_route(binary))
                self.station = station.Reference()
            return self
        except Exception:
            self.stack.close()
            raise

    def decide(self,seq,sim_s,station_obs,*,requested_mps,speed_mps,clearance_m,departing,params):
        check(seq == self.seq+1 and sim_s > self.last_t and params == self.params, "Invalid mobile model or sequence")
        check(type(departing) is bool and math.isfinite(requested_mps) and requested_mps>=0, "Invalid mobile route proposal")
        start = time.monotonic_ns()
        decision = self.station.decide(seq, sim_s, station_obs)
        action = decision["action"]
        provisional_release = self.released or action == "DEPART"
        if action != "HOLD": self.engaged = True
        eligible = provisional_release if departing else not self.engaged
        fresh = decision["reason"] not in {"GUEST_TIMEOUT","STALE_OBSERVATION","HOST_LEASE_EXPIRED"}
        nominal = requested_mps if eligible and fresh else 0.
        request = route_message(params, speed_mps, nominal, clearance_m)
        reply = self.exchange(request).strip()
        values = reply.split()
        check(len(values)==5 and values[3]!="INVALID", "Invalid registered travel decision")
        approved, advance, brake = map(float, values[:3])
        elapsed = (time.monotonic_ns()-start)/1e6
        expired = self.owner is not None and elapsed+station_obs.get("age_ms", 0.)>LEASE_MS
        if expired:
            approved = 0.
            decision = {**decision,"action":"HOLD","reason":"HOST_LEASE_EXPIRED"}
        else:
            self.released = provisional_release
        result = dict(**{**decision, "run_id":self.run_id}, sequence=seq, nominal_after_interlock_mps=nominal,
                      approved_mps=approved,advance_mps2=advance,brake_mps2=brake,
                      drive_reason="HOST_LEASE_EXPIRED" if expired else values[3], departure_latched=self.released)
        self.journal.write(json.dumps(dict(seq=seq, sim_s=sim_s, observation=station_obs, requested_mps=requested_mps,
            speed_mps=speed_mps, clearance_m=clearance_m, departing=departing, station=decision,
            route_request=request, route_reply=reply, host_elapsed_ms=elapsed, decision=result), separators=(",",":"))+"\n")
        self.seq, self.last_t = seq, sim_s
        return result

    def __exit__(self,typ,exc,tb):
        self.stack.__exit__(typ,exc,tb)
        files = ["mobile-control.jsonl.gz"]
        if self.owner is not None:
            files += ["station-control/native.json","station-control/wire.jsonl.gz","drive-control/native.json","drive-control/interactions.jsonl.gz"]
        write(self.out/"mobile-native.json",dict(schema="loadwise-mobile-battery-control/1",run_id=self.run_id,
            world_sha256=self.digest,mode="QNX" if self.owner is not None else "HOST REFERENCE",
            samples=self.seq,status="complete" if typ is None and self.seq else "failed",departure_latched=self.released,
            route_parameters=self.params,host_lease_ms=LEASE_MS,adapter_sha256_lf=source_sha256(Path(__file__)),
            registered_files={name:sha(self.out/name) for name in files if (self.out/name).is_file()}))
        return False


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", action="store_true", required=True)
    parser.parse_args()
    build()
