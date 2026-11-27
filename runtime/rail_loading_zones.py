"""Acquire or independently replay a native roller-zone acceptance run for a parked RT1."""
import argparse
import dataclasses
import gzip
import hashlib
import ipaddress
import json
import math
import re
import shutil
import subprocess
from pathlib import Path

from gazebo_bridge.native_campaign import Target
from runtime.check_scout_arm import PROOF
from runtime.scout_qnx import Session, deploy
from runtime.target_proof import sha, trusted_identity, utc
from scripts.provenance import source_sha256

ROOT = Path(__file__).resolve().parents[1]
RESULT = ROOT / "results/endurance-v2/freight-berth/roller-zones"
BUILD = ROOT / "build/rail-loading-zones-qnx"
CPP = Path(__file__).with_suffix(".cpp")
RAIL = ROOT / "sim/square_rail.json"
STOCK = ROOT / "sim/shipping_f_cartons.json"
STOCK_GEOMETRY = ROOT / "results/endurance-review/factory-square/shipping-stock-optics/camera.json"
PALLET_SOURCE = ROOT / "gazebo_bridge/freight_berth_world.py"
AGV = ROOT / "sim/ground_freight.json"
VMAX, ACCEL = .30, .25   # proposed zone drive in m/s and m/s²


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read(path):
    return json.loads(path.read_bytes())


def save(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8", newline="\n")


def model():
    rail = read(RAIL)
    bays = rail["car"]["pallets"]
    x0 = bays[0]["offset_xy_m"][0]
    return dict(sources={p.relative_to(ROOT).as_posix(): source_sha256(p)
                         for p in [RAIL, STOCK, STOCK_GEOMETRY, AGV, PALLET_SOURCE]},
                targets=[round(p["offset_xy_m"][0] - x0, 8) for p in bays],
                capacities=[p["design_loaded_kg"] for p in bays],
                parked_x=rail["stations"][0]["x_m"], entry_x=rail["stations"][0]["x_m"] + x0,
                interval=rail["control"]["step_s"], tolerance=rail["control"]["berth_tolerance_m"],
                stopped=rail["control"]["stopped_tolerance_mps"],
                max_age_ms=rail["control"]["max_observation_age_ms"], vmax=VMAX, accel=ACCEL)


def registration(spec):
    return hashlib.sha256(json.dumps(spec, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def build():
    spec = model()
    BUILD.mkdir(parents=True, exist_ok=True)
    reg = registration(spec)
    header = [f'constexpr char model_id[]="{reg}";']
    for name in ("interval", "tolerance", "stopped", "max_age_ms", "vmax", "accel"):
        header.append(f"constexpr double {name}={spec[name]};")
    for key in ("targets", "capacities"):
        header.append(f"constexpr double {key}[]={{" + ",".join(map(str,spec[key])) + "};")
    (BUILD / "rail_loading_model.inc").write_text("\n".join(header)+"\n",encoding="ascii",newline="\n")
    cc = shutil.which("q++")
    require(cc, "Activate the installed QNX SDP environment before building")
    binary = BUILD / "rail-zones"
    args = ["-Vgcc_ntox86_64", "-D_QNX_SOURCE", "-std=c++17", "-O2", "-Wall", "-Wextra", "-Werror",
            "-I"+BUILD.relative_to(ROOT).as_posix(), CPP.relative_to(ROOT).as_posix(),
            "-o", binary.relative_to(ROOT).as_posix()]
    subprocess.run([cc,*args],cwd=ROOT,check=True,timeout=90)
    receipt = dict(model=reg, source_sha256_lf=source_sha256(CPP), elf_sha256=sha(binary),
                   compiler=subprocess.check_output([cc,"--version"],text=True).splitlines()[0], flags=args)
    save(BUILD / "build.json",receipt)


def manifests():
    from gazebo_bridge.freight_berth_world import PALLET
    tare = sum(part[1] for part in PALLET if part[0] != "secured_parts_bin")
    stock = {row["cargo_id"]:row for row in read(STOCK)["cartons"]}
    ids = ["F-N1-L1-B5", "F-N1-L1-B3", "F-N1-L1-B1"]
    fits = carton_fit()
    require(all(fits[key]["fits"] for key in ids), "Mixed manifest includes incompatible carton geometry")
    return {"three_design_units":[(bay, f"RT1-0{bay}", float(kg))
                                  for bay,kg in reversed(list(enumerate(model()["capacities"],1)))],
            "three_cartons_on_freight_carriers":[(bay, key, tare+stock[key]["net_mass_kg"])
                                                  for bay,key in zip((3,2,1),ids)]}


def carton_fit():
    from gazebo_bridge.freight_berth_world import PALLET
    car=read(RAIL)["car"]
    bay=car["pallets"][0]
    board=next(piece for piece in PALLET if piece[0]=="top_board")
    top=board[3][2]+board[2][2]/2
    x,y=sorted(bay["size_xy_m"])
    height=bay["top_m"]-car["deck_top_m"]
    sizes={row["id"]:row["size_m"] for row in read(STOCK_GEOMETRY)["slots"]}
    fit={}
    for carton in read(STOCK)["cartons"]:
        key=carton["cargo_id"]
        require(key in sizes and len(sizes[key])==3 and
                all(math.isfinite(m) and m>0 for m in sizes[key]),"Missing or invalid registered carton size")
        a,b=sorted(sizes[key][:2])
        full=round(sizes[key][2]+top,8)
        fit[key]=dict(carton_size_m=sizes[key],loaded_height_m=full,
                      fits=a<=x+1e-9 and b<=y+1e-9 and full<=height+1e-9)
    return fit


@dataclasses.dataclass
class Frame:
    bay: int
    kg: float
    x: float = 0
    speed: float = 0
    occupied: int = 0
    locked: int = 1
    supported: int = 1
    clear: int = 1
    latched: int = 0
    age: int = 0

    def wire(self, seq):
        fields = [format(v,".13g") for v in dataclasses.astuple(self)]
        return " ".join(["LWZONE1",str(seq),*fields])


def commission(command, moves, spec):
    log = []
    with subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL) as process:
        session = Session(process,None)
        ready = session.receive()
        require(re.fullmatch(r"LWZONE1 READY "+registration(spec)+r" [1-9][0-9]*",ready), "Wrong live identity")

        def step(frame, expected=None):
            request = frame.wire(len(log)+1)
            reply, _ = session.send(request)
            fields = reply.split()
            require(len(fields)==5 and fields[:2]==["LWZONE1",str(len(log)+1)], "Unbound native reply")
            reason,speed,mask = fields[2],float(fields[3]),int(fields[4])
            require(math.isfinite(speed) and 0<=speed<=VMAX, "Unbounded native request")
            if expected:
                require(reason==expected and speed==0, "Unexpected control decision: "+reply)
            log.append((request,reply))
            return reason,speed,mask

        require(session.send("LWZONE1 0 7 nan")[0]=="LWZONE1 STOP INVALID","Invalid sensor input accepted")
        mask = 0
        for bay, _, kg in moves:
            frame = Frame(bay,kg,occupied=mask)
            for changes,reason in [({"age":101},"STALE"),({"locked":0},"BERTH_UNLOCKED"),
                                   ({"clear":0},"PUSHER_EXTENDED"),({"supported":0},"NO_SUPPORT"),
                                   ({"kg":121},"UNIT_MASS"),({"occupied":mask^1},"OCCUPANCY_MISMATCH")]:
                step(dataclasses.replace(frame,**changes),reason)
            if mask:
                step(dataclasses.replace(frame,bay=3),"PATH_OCCUPIED")
            for _ in range(2000):
                action,request,current = step(frame)
                if action=="SECURED":
                    require(current==mask|(1<<(bay-1)),"Incorrect secured mask")
                    mask=current
                    break
                require(current==mask and action in ("INDEX","CAPTURE"),"Unexpected index result")
                dt=spec["interval"]
                change = min(ACCEL*dt, max(-ACCEL*dt, request-frame.speed))
                next_speed=frame.speed + change
                frame.x += (frame.speed+next_speed)*dt/2
                frame.speed=next_speed
                frame.latched=int(action=="CAPTURE" and abs(next_speed)<1e-8)
            else:
                raise ValueError("Timed out indexing to the bay")
        process.stdin.close()
        require(process.wait(timeout=5)==0,"Native process failed")
    return ready,log


def acquire(out, owner_path):
    spec=model(); reg=registration(spec)
    built=read(BUILD/"build.json")
    require((built["model"],built["elf_sha256"],built["source_sha256_lf"]) ==
            (reg,sha(BUILD/"rail-zones"),source_sha256(CPP)), "Rebuild the registered target first")
    owner=read(owner_path)
    target=Target(argparse.Namespace(proof=PROOF,guest=ipaddress.IPv4Address(owner["guest"]),user=owner["user"],
                  ssh_port=int(owner.get("ssh_port",22)),identity_file=Path(owner["identity_file"]),
                  known_hosts=Path(owner["known_hosts"])))
    uname=subprocess.run(target.ssh("uname -s && uname -r && uname -m && uname -p"),
                         capture_output=True,check=True,text=True,timeout=10).stdout
    identity=trusted_identity(uname,target.proof["expected_arch"])
    require(identity==target.proof["guest_identity"],"Guest identity differs from the registered target")
    out.mkdir(parents=True,exist_ok=False)
    remote,digest=deploy(target,BUILD/"rail-zones",built["elf_sha256"])
    require(re.fullmatch(r"/tmp/scout-[0-9a-f]{16}/scout_balance",remote) and digest==built["elf_sha256"],
            "Unexpected roundtrip deployment")
    result=dict(schema="loadwise-rail-loading-native/1",started_utc=utc(),guest_identity=identity,
                guest_elf_sha256=digest,build=built,model=spec,host_source_sha256_lf=source_sha256(__file__),
                cases={},carton_fit=carton_fit(),scope="QNX interlock and a one-dimensional finite roller plant. Registered carton sizes screened on the host. Support, latches and berth lock are declared sensor inputs.")
    try:
        wrong=subprocess.run(target.ssh("exec "+remote+" "+"0"*64),capture_output=True,timeout=8)
        require(wrong.returncode==6 and not wrong.stdout,"Unregistered model accepted")
        result["wrong_model_exit"]=wrong.returncode
        for name,moves in manifests().items():
            ready,log=commission(target.ssh("exec "+remote+" "+reg),moves,spec)
            journal=out/(name+".jsonl.gz")
            with gzip.open(journal,"wt",encoding="ascii",newline="\n") as file:
                for row in log:
                    file.write(json.dumps(row,separators=(",",":"))+"\n")
            result["cases"][name]=dict(ready=ready,manifest=moves,journal=journal.name,sha256=sha(journal))
    finally:
        subprocess.run(target.ssh("rm -f "+remote+" && rmdir "+remote.rsplit("/",1)[0]),
                       check=True,capture_output=True,timeout=10)
    save(out/"native.json",result)
    save(out/"audit.json",audit(out))


def audit(out):
    receipt=read(out/"native.json"); spec=model()
    require(receipt["guest_identity"]==read(PROOF)["guest_identity"] and
            receipt["carton_fit"]==carton_fit() and receipt["model"]==spec and receipt["build"]["model"]==registration(spec) and
            receipt["host_source_sha256_lf"]==source_sha256(__file__) and
            receipt["build"]["source_sha256_lf"]==source_sha256(CPP) and
            receipt["build"]["elf_sha256"]==receipt["guest_elf_sha256"] and receipt["wrong_model_exit"]==6,
            "Source, model or native identity differs")
    result={}
    for name,expected in manifests().items():
        record=receipt["cases"][name]; journal=out/record["journal"]
        require(re.fullmatch(r"LWZONE1 READY "+registration(spec)+r" [1-9][0-9]*",record["ready"]) and
                record["manifest"]==[list(unit) for unit in expected] and sha(journal)==record["sha256"],
                "Manifest or journal differs")
        with gzip.open(journal,"rt",encoding="ascii") as file:
            rows=[json.loads(line) for line in file]
        stops=[]; held={}; prior=None; mask=0; max_v=0.; peak_accel=0.; dt=spec["interval"]
        for tick,(request,reply) in enumerate(rows,1):
            f=request.split(); answer=reply.split()
            require(len(f)==12 and f[:2]==answer[:2]==["LWZONE1",str(tick)],"Unpaired sensor and reply")
            bay=int(f[2]);kg,x,v=map(float,f[3:6]);occ,lock,supported,clear,latched=map(int,f[6:11])
            age=float(f[11]);reason,cmd,next_mask=answer[2],float(answer[3]),int(answer[4])
            if reason in ("INDEX","CAPTURE","SECURED"):
                require(len(stops)<len(expected) and (bay,kg)==(expected[len(stops)][0],expected[len(stops)][2])
                        and lock==supported==clear==1 and occ==mask and age<=spec["max_age_ms"]
                        and not occ & ((1<<bay)-1),"Guarded traversal or manifest identity violated")
                target=spec["targets"][bay-1]
                require(-1e-9<=x<=target+spec["tolerance"] and -1e-9<=v<=VMAX+1e-9,"Outside travel limits")
                if prior:
                    old_x,old_v,old_cmd=prior
                    dv=math.copysign(min(abs(old_cmd-old_v),ACCEL*dt),old_cmd-old_v)
                    require(abs(v-old_v-dv)<1e-8 and abs(x-old_x-(v+old_v)*dt/2)<1e-8,"Finite step lost")
                    peak_accel=max(peak_accel,abs(v-old_v)/dt)
                else:
                    require(x==0 and v==0,"Load jumped into the indexing study")
                max_v=max(max_v,v)
                if reason=="INDEX":
                    require(0<=cmd<=VMAX and not latched,"Unbounded index or closed restraint")
                else:
                    require(cmd==0 and abs(x-target)<=spec["tolerance"] and v<=spec["stopped"],"Capture outside stop")
                prior=(x,v,cmd)
                if reason=="SECURED":
                    require(latched==1 and v<1e-8 and next_mask==mask|(1<<(bay-1)),
                            "Unit declared secure before the observed stopped latch")
                    mask=next_mask;prior=None
                    stops.append(dict(unit_id=expected[len(stops)][1],bay="P"+str(bay),gross_kg=kg,
                                      measured_x_from_entry_m=round(x,6),position_error_mm=round(1000*(x-target),3)))
            else:
                require(cmd==0, "Held request moved the drive")
                faults={"STALE":age>spec["max_age_ms"],"BERTH_UNLOCKED":lock==0,"NO_SUPPORT":supported==0,
                        "PUSHER_EXTENDED":clear==0,"UNIT_MASS":kg>spec["capacities"][bay-1],
                        "OCCUPANCY_MISMATCH":occ!=mask,"PATH_OCCUPIED":bool(occ & ((1<<bay)-1))}
                require(faults.get(reason),"Hold has no matching injected failure")
                held[reason]=held.get(reason,0)+1
            require(next_mask==mask,"Secured flags changed outside latch confirmation")
        require(mask==7 and len(stops)==3 and len(held)==7,"Incomplete sequence or guard coverage")
        result[name]=dict(checked_replies=len(rows),max_speed_mps=round(max_v,6),max_accel_mps2=round(peak_accel,6),
                          secured=stops,refusals=held)
    return result


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    phase=parser.add_mutually_exclusive_group(required=True)
    phase.add_argument("--build",action="store_true")
    phase.add_argument("--owner-config",type=Path)
    phase.add_argument("--check",action="store_true")
    parser.add_argument("--out",type=Path,default=RESULT)
    args=parser.parse_args()
    if args.build:
        build()
    elif args.check:
        require(audit(args.out)==read(args.out/"audit.json"),"Changed audit")
        print("Native roller-zone journals verified.")
    else:
        try:
            acquire(args.out,args.owner_config)
        except subprocess.SubprocessError as exc:
            raise SystemExit(type(exc).__name__+" while accessing the configured native service") from None
