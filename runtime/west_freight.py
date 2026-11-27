"""Run PT1 and a Production B conveyor order on two registered QNX guest processes."""
import argparse
from contextlib import ExitStack, contextmanager
import gzip
import hashlib
import ipaddress
import json
import math
import re
import secrets
import shutil
import subprocess
from pathlib import Path

from gazebo_bridge.native_campaign import Target
from runtime import factory_handoff
from runtime.check_scout_arm import PROOF
from runtime.rail_loading_zones import manifests, read, require, save
from runtime.rail_transfer import advance
from runtime.scout_qnx import Session, deploy
from runtime.target_proof import sha, trusted_identity, utc
from scripts.provenance import source_sha256
from sim.endurance import model_sha256

ROOT = Path(__file__).resolve().parents[1]
ROUTE = ROOT / "sim/shipping_west_route.json"
AGV = ROOT / "sim/ground_freight.json"
STOCK = ROOT / "sim/shipping_f_cartons.json"
SRC = Path(__file__).with_suffix(".cpp")
BUILD = ROOT / "build/west-freight-qnx"
RESULT = ROOT / "results/endurance-v2/west-freight-transfer"
CARGO = "F-N1-L1-B1"
HOLD_S = 18.0
CASES = ("clear", "restraint_hold")
B_STATION = ROOT / "results/endurance-v2/shelf/conveyor/trial.json"
SCOPE = ("Two live QNX processes on one x86_64 virtual guest, sampled in lockstep. "
         "PT1 follows a surveyed centreline with finite longitudinal actuation. Production B drives "
         "a separate finite pusher and belt model. Repacking, restraint, support and contact switches "
         "are declared inputs. No fresh rigid-body contact, path tracking, tyre or hardware test.")


def registration(spec):
    return hashlib.sha256(json.dumps(spec, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def model():
    route = read(ROUTE)
    controls = read(AGV)["control"]
    stock = next(c for c in read(STOCK)["cartons"] if c["cargo_id"] == CARGO)
    _, _, gross = next(row for row in manifests()["three_cartons_on_freight_carriers"] if row[1] == CARGO)
    legs = route["legs"]
    require(legs and abs(legs[-1]["end_s_m"] - route["length_m"]) < 1e-6, "Missing route terminal")
    start = 0.
    limits = []
    for leg in legs:
        require(abs(start-leg["start_s_m"]) < 1e-6 and leg["end_s_m"] > start and leg["gear"] in (-1, 1),
                "Bad signed route leg")
        cap = min(controls["max_speed_mps"], leg["max_speed_mps"])
        require(0 < cap <= controls["max_speed_mps"], "Unregistered speed range")
        limits.append(dict(end_m=leg["end_s_m"], gear=leg["gear"], cap_mps=cap))
        start = leg["end_s_m"]
    return dict(route_id=route["id"], route_sha256=source_sha256(ROUTE), length_m=route["length_m"],
                controls=controls, legs=limits, cargo_id=CARGO, net_kg=stock["net_mass_kg"], gross_kg=gross,
                reference_sha256_lf={p.relative_to(ROOT).as_posix():source_sha256(p) for p in (
                    AGV, STOCK, ROOT/"gazebo_bridge/freight_berth_world.py", ROOT/"runtime/rail_loading_zones.py")})


def header(spec):
    c = spec["controls"]
    lines = [f'constexpr char registration[]="{registration(spec)}", cargo_id[]="{CARGO}";',
             f'constexpr int cargo_g={round(1000*spec["gross_kg"])}, max_age_ms={c["max_observation_age_ms"]};',
             f'constexpr double period_s={c["step_s"]}, brake_mm_s2={1000*c["service_brake_mps2"]};',
             # The manoeuvre study commands a full stop inside this tighter part of the dock tolerance.
             f'constexpr int tolerance_mm={min(6,round(1000*c["berth_tolerance_m"]))};',
             'struct Leg {int end_mm, gear, speed_mm_s;};', 'constexpr Leg legs[]={']
    for leg in spec["legs"]:
        lines.append('{%d,%d,%d},' % (round(leg["end_m"]*1000),leg["gear"],round(leg["cap_mps"]*1000)))
    return ("\n".join(lines)+"\n};\nconstexpr int leg_count=sizeof(legs)/sizeof(Leg);\n").encode("ascii")


def build():
    spec=model(); BUILD.mkdir(exist_ok=True,parents=True)
    include=BUILD/"west_freight_model.inc"; include.write_bytes(header(spec))
    cc=shutil.which("q++")
    require(cc, "Activate the installed QNX SDP environment first")
    elf=BUILD/"west-freight"
    flags=["-Vgcc_ntox86_64","-D_QNX_SOURCE","-std=c++17","-O2","-Wall","-Wextra","-Werror",
           "-I"+BUILD.relative_to(ROOT).as_posix(), SRC.relative_to(ROOT).as_posix(), "-o",elf.relative_to(ROOT).as_posix()]
    subprocess.run([cc,*flags],cwd=ROOT,check=True,timeout=90)
    save(BUILD/"build.json",dict(model_sha256=registration(spec),source_sha256_lf=source_sha256(SRC),
         header_sha256=sha(include),elf_sha256=sha(elf),flags=flags,
         compiler=subprocess.check_output([cc,"--version"],text=True).splitlines()[0]))


def target_from(owner):
    config=read(owner)
    target=Target(argparse.Namespace(proof=PROOF,guest=ipaddress.IPv4Address(config["guest"]),user=config["user"],
          ssh_port=int(config.get("ssh_port",22)),identity_file=Path(config["identity_file"]),
          known_hosts=Path(config["known_hosts"])))
    uname=subprocess.run(target.ssh("uname -s && uname -r && uname -m && uname -p"),
                         capture_output=True,check=True,text=True,timeout=10).stdout
    identity=trusted_identity(uname,target.proof["expected_arch"])
    require(identity==target.proof["guest_identity"],"Unexpected guest identity")
    return target,identity


@contextmanager
def program(target,path,digest):
    remote,actual=deploy(target,path,digest)
    require(re.fullmatch(r"/tmp/scout-[0-9a-f]{16}/scout_balance",remote) and actual==digest,
            "Incorrect roundtrip ELF")
    try:
        yield remote
    finally:
        subprocess.run(target.ssh("rm -f "+remote+" && rmdir "+remote.rsplit("/",1)[0]),
                       capture_output=True,check=True,timeout=10)


@contextmanager
def connected(command):
    proc=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
    try:
        io=Session(proc,None)
        yield proc,io
    finally:
        if proc.poll() is None:
            if not proc.stdin.closed: proc.stdin.close()
            try: proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.terminate();proc.wait(timeout=5)
        proc.stdout.close()


def b_request(order,source,seq,plant):
    x,v,pad=plant
    contact=x>=.45
    retained=contact and x>=.675 and abs(v)<.032
    # Grounded carrier, cleared receiving cell. The two switch thresholds are metres.
    return " ".join(map(str,("LWHANDOFF1","S",order,seq,seq,model_sha256(),source,0,0,0,1,
                  int(contact),int(retained),format(x,".9f"),0,int(pad<.06),1,int(x>=1.12))))


def b_step(plant,reply,dt):
    x,v,pad=plant; f=reply.split()
    reason=f[9];push=float(f[8]);belt=float(f[11])
    require((push in (0.,.13) and belt in (0.,.11) and not (push and belt)), "Unexpected B actuator target")
    withdraw=reason=="WITHDRAW_PUSHER" or f[6] in ("CONVEY","COMPLETE")
    pad=max(0.,min(.97,pad+(-.35 if withdraw else push)*dt))
    # A simplified parcel on a finite axis. Changed commands produce finite speed changes.
    return (*advance(x,v,max(push,belt),False,dict(dt=dt,accel=.36,brake=.60)),pad)


def pt_request(order,reg,seq,x,v,locked,kg):
    return " ".join(map(str,("LWWEST1",order,reg,seq,CARGO,round(1000*x),round(1000*v),
                             round(kg*1000),int(locked),1,1,0)))


def step_pt(x,v,cmd,control):
    target_v=cmd/1000
    p=dict(dt=control["step_s"],accel=control["acceleration_mps2"],brake=control["service_brake_mps2"])
    _,new_v=advance(0,v,target_v,False,p)
    require(new_v*v>=0, "Reversal without a measured stop")
    return x+(abs(v)+abs(new_v))*p["dt"]*.5,new_v


def capture(target,pt_remote,b_remote,rid,key,spec):
    reg=registration(spec); order=rid+"-"+key+"-PT1"; companion=rid+"-"+key+"-sorterB"
    source=read(B_STATION)["source_dock"]["run_id"]
    dt=spec["controls"]["step_s"]
    rows=[];station_done=False; x=v=0.;plant=(0.,0.,0.)
    with ExitStack() as stack:
        pt,pi=stack.enter_context(connected(target.ssh("exec "+pt_remote+" "+order+" "+reg)))
        bp,bi=stack.enter_context(connected(target.ssh("echo LWOWNER $$; exec "+b_remote+" "+companion+" "+source+" conveyor")))
        ready=pi.receive();f=ready.split()
        require(len(f)==6 and f[:4]==["LWWEST1","READY",order,reg] and min(map(int,f[4:]))>0,
                "Wrong QNX PT1 session")
        owner=bi.receive().split();bready=bi.receive()
        require(len(owner)==2 and owner[0]=="LWOWNER" and owner[1].isdigit() and int(owner[1])>1 and
                int(owner[1])!=int(f[4]) and bready==" ".join(("LWHANDOFF1","READY",companion,source,"conveyor",
                "endurance-v2",model_sha256())),"Independent native B session missing")
        sessions=dict(pt1_ready=ready,b_ready=bready,pt1_pid=int(f[4]),b_pid=int(owner[1]),pt1_channel=int(f[5]))
        snapshots={}
        for name,pid in (("pt1",sessions["pt1_pid"]),("sorter_b",sessions["b_pid"])):
            lines=subprocess.run(target.ssh(f"pidin -p {pid} threads"),check=True,capture_output=True,
                                 text=True,timeout=10).stdout.splitlines()
            require(any(line.split() and line.split()[0]==str(pid) for line in lines),"Missing concurrent guest PID")
            snapshots[name]=lines
        sessions["pidin_threads"]=snapshots
        for seq in range(1,18000):
            t=(seq-1)*dt; lock=key=="clear" or t>=HOLD_S
            req=pt_request(order,reg,seq,x,v,lock,spec["gross_kg"])
            reply,_=pi.send(req);a=reply.split()
            require(len(a)==8 and a[:5]==["LWWEST1","C",order,str(seq),CARGO],"Wrong PT1 reply")
            row=dict(seq=seq,pt=[req,reply],pt_state=[round(x,9),round(v,9)])
            if not station_done:
                req=b_request(companion,source,seq,plant)
                breply,_=bi.send(req);b=breply.split()
                require(len(b)==13 and b[:6]==["LWHANDOFF1","C",companion,str(seq),str(seq),source]
                        and b[12]==model_sha256(),"Wrong B reply")
                row["b"]=[req,breply];row["b_state"]=[round(n,9) for n in plant]
                station_done=b[6]=="COMPLETE"
                plant=b_step(plant,breply,dt)
            rows.append(row)
            x,v=step_pt(x,v,int(a[7]),spec["controls"])
            if station_done and a[5]=="AT_WEST":break
        else:raise ValueError("Commissioning timed out")
        pt.stdin.close();sessions["pt1_end"]=pi.receive()
        bp.stdin.close()
        require(sessions["pt1_end"]==f"LWWEST1 END {order} {seq}" and pt.wait(timeout=5)==bp.wait(timeout=5)==0,
                "Unclean guest session termination")
    return rows,sessions


def probes(target,remote,spec):
    modelid=registration(spec);order="west-negative";seed=pt_request(order,modelid,1,0.,0.,True,spec["gross_kg"])
    cases={"old_model":("0"*64,[seed],None,6),"wrong_order":(modelid,[seed.replace(order,"other")],None,3),
           "duplicate":(modelid,[seed,seed],"LOAD_ACCEPTED",3)}
    for name,i,value,expected in (("unknown_carton",4,"F-N1-L1-B4","WRONG_CARGO"),
            ("incorrect_gross",7,"30000","WRONG_MASS"),("expired",11,"101","STALE_INPUT"),
            ("no_lane",9,"0","ROUTE_UNRESERVED"),("closed_door",10,"0","DOOR_CLOSED"),
            ("rolling_load",6,"50","OFF_PICKUP")):
        f=seed.split();f[i]=value
        cases[name]=(modelid,[" ".join(f)],expected,0)
    results={}
    for name,(reg,reqs,reason,expected_exit) in cases.items():
        test=subprocess.run(target.ssh("exec "+remote+" "+order+" "+reg),input="\n".join(reqs)+"\n",
                            text=True,capture_output=True,timeout=8)
        lines=test.stdout.splitlines()
        decisions=[line.split() for line in lines if line.startswith("LWWEST1 C ")]
        require(test.returncode==expected_exit and len(decisions)==int(reason is not None)
                and all(d[5]==reason and d[7]=="0" for d in decisions),"Native negative probe failed: "+name)
        results[name]=dict(requests=reqs,responses=lines,exit=test.returncode)
    return results


def acquire(out,owner):
    spec=model();built=read(BUILD/"build.json");bproof=read(factory_handoff.BUILD)
    require(built["model_sha256"]==registration(spec) and built["elf_sha256"]==sha(BUILD/"west-freight") and
            built["header_sha256"]==hashlib.sha256(header(spec)).hexdigest() and
            built["source_sha256_lf"]==source_sha256(SRC),"Rebuild PT1 against this register")
    require(sha(factory_handoff.GUEST)==bproof["guest_roundtrip_sha256"] and
            bproof["source_sha256_lf"]==source_sha256(factory_handoff.SOURCE) and
            bproof["model_sha256"]==model_sha256(),"Missing registered station build")
    target,identity=target_from(owner)
    out.mkdir(parents=True,exist_ok=False)
    rid="west-"+secrets.token_hex(8)
    native=dict(schema="loadwise-west-commissioning/1",run_id=rid,started_utc=utc(),authority="QNX",
             guest_identity=identity,owner_proof_sha256_lf=source_sha256(PROOF),spec=spec,pt1_build=built,
             b_elf_sha256=sha(factory_handoff.GUEST),b_build_sha256_lf=source_sha256(factory_handoff.BUILD),
             b_dock_trial_sha256_lf=source_sha256(B_STATION),source_sha256_lf={p.relative_to(ROOT).as_posix():source_sha256(p)
             for p in (Path(__file__).resolve(),SRC,factory_handoff.SOURCE,ROOT/"runtime/rail_transfer.py")},
             sessions={},journals={},scope=SCOPE)
    (out/"route.json").write_bytes(ROUTE.read_bytes())
    with program(target,BUILD/"west-freight",built["elf_sha256"]) as pt, program(
            target,factory_handoff.GUEST,native["b_elf_sha256"]) as b:
        native["negative_probes"]=probes(target,pt,spec)
        for case in CASES:
            rows,sess=capture(target,pt,b,rid,case,spec)
            dest=out/(case+".jsonl.gz")
            dest.write_bytes(gzip.compress("".join(json.dumps(row,separators=(",",":"))+"\n" for row in rows)
                                           .encode("ascii"),mtime=0))
            native["sessions"][case]=sess;native["journals"][case]=dict(file=dest.name,sha256=sha(dest),ticks=len(rows))
    native["ended_utc"]=utc();save(out/"native.json",native)
    from runtime.check_west_freight import review
    save(out/"report.json",review(out))
    print(rid, json.dumps({name:v["ticks"] for name,v in native["journals"].items()}))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build",action="store_true");parser.add_argument("--owner-config",type=Path)
    parser.add_argument("--out",type=Path)
    args=parser.parse_args()
    if args.build: build()
    elif args.out and args.owner_config:acquire(args.out,args.owner_config)
    else:parser.error("Use --build or --owner-config FILE --out NEW_DIRECTORY")
