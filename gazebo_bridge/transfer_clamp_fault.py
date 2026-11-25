"""Exercise a native low-clearance interlock with a physically open clamp in Gazebo."""
import argparse
import base64
import gzip
import hashlib
import json
from pathlib import Path
import secrets

from gazebo_bridge.crossing_contacts import decode
from gazebo_bridge.industrial_floor_course import load_rows, pairs, save_rows
from gazebo_bridge.scout_shoulder_control import derive_plant
from gazebo_bridge.shoulder_transfer import run
from gazebo_bridge.transfer_authority import TransferAuthority
from runtime.build_shoulder_transfer import registration
from runtime.shoulder_transfer_qnx import TransferSession
from sim.shoulder_transfer import PLAN, world_sdf
from scripts.provenance import source_sha256


class OpenClamp(TransferAuthority):
    @property
    def arm_targets(self):
        lift,_ = super().arm_targets
        return lift,0.


def verify(out):
    motion=out/"motion"
    report=json.loads((motion/"receipt.json").read_bytes())
    native=json.loads((out/"controller/native.json").read_bytes())
    samples=load_rows(motion/"control.ndjson.gz")
    wire=load_rows(out/"controller/exchange.jsonl.gz")
    events=load_rows(out/"authority.ndjson.gz")
    if any(e["event"]!="accepted" for e in events):
        raise ValueError("Unexpected authority transition in the open-clamp study")
    rid=report["run_id"]
    def sha(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()
    if (rid!=native["run_id"] or native["status"]!="completed" or native["ipc"]!="neutrino-msg" or
        native["guest_identity"]["release"]!="8.0.0" or native["governor_pid"]==native["intake_pid"] or
        sha(motion/"world.sdf")!=registration()["world_sha256"] or
        native["downloaded_guest_elf_sha256"]!=native["build"]["binary_sha256"] or
        sha(out/"controller/exchange.jsonl.gz")!=native["exchange_sha256"] or
        any(sha(motion/name)!=v for name,v in report["files_sha256"].items())):
        raise ValueError("The native registration, physical recording or exchange has changed")
    if len(wire)!=len(samples) or len(wire)!=len(events) or len(wire)!=2700:
        raise ValueError("Incomplete command chain")
    locked=[]
    for state,packet,accept in zip(samples,wire,events,strict=True):
        cmd=packet["reply"].split()
        applied=state["applied_efforts"]
        if not (cmd[:3]==["LWXFER1","C",rid] and int(cmd[3])==packet["tick"]==accept["tick"]==state["command_tick"]
                and state["grip_fraction"]==0. and float(cmd[7])==applied["left_drive"]==applied["right_drive"]
                and float(cmd[9])==state["lift_fraction"] and float(cmd[8])==accept["grip_fraction"]):
            raise ValueError("Faulted clamping, native phase or bilateral wheel efforts differ")
        if cmd[5]=="INTERLOCK":
            locked.append((state,cmd))
    packets=json.loads(gzip.decompress((motion/"contact-packets.json.gz").read_bytes()))
    actual=pairs(row for packet in packets for row in decode(base64.b64decode(packet,validate=True)))
    if actual!=json.loads(gzip.decompress((motion/"contact-times.json.gz").read_bytes())):
        raise ValueError("Decoded contact times differ")
    last=samples[-1]
    terminal=[r for r in samples if PLAN["terminal_window_s"][0]<=r["time_s"]<=PLAN["terminal_window_s"][1]]
    def contact_times(needle):
        return {t for names,times in actual.items() if "specimen::" in names and needle in names for t in times}
    source=contact_times("source_table::source::support")
    case_on_source=sum(round(row["time_s"],6) in source for row in terminal)/len(terminal)
    first,cmd=locked[0] if locked else ({},[])
    gates=dict(native_requested_closure=any(e["grip_fraction"]>=.99 for e in events),
               underlift_rejected=bool(locked) and first["case_clearance_m"]<PLAN["minimum_transport_clearance_m"],
               continued_native_hold=bool(locked) and len(locked)==len(samples)-first["tick"]+1 and
                  all(c[6]=="LOW_CLEARANCE" and float(c[11])==0 and float(c[10])==float(cmd[10]) for _,c in locked),
               no_bilateral_grasp=not(contact_times("::pad_l::face")&contact_times("::pad_r::face")),
               case_stayed_at_A=case_on_source>=.95 and abs(report["metrics"]["case_transport_m"])<.005,
               B_not_reached=not contact_times(PLAN["receiver_selection"]),completed=report["status"]=="PASS")
    return dict(run_id=rid,physics_outcome=report["status"],interlock_verified=all(v for k,v in gates.items() if k!="completed") and not gates["completed"],
                commands=len(wire),first_interlock_tick=first.get("tick"),first_interlock_sim_s=first.get("time_s"),
                clearance_at_interlock_m=first.get("case_clearance_m"),registered_clearance_m=PLAN["minimum_transport_clearance_m"],
                held_command_count=len(locked),case_displacement_m=report["metrics"]["case_transport_m"],
                terminal_source_contact_fraction=case_on_source,final_case_xyz_m=last["case_xyz_m"],gates=gates,
                actuator_fault="Host overrides both clamp position targets to open from initial rest; the native controller receives the measured free-case pose.",
                checker_source_sha256_lf=source_sha256(Path(__file__)),world_sha256=sha(motion/"world.sdf"),
                authority_sha256=sha(out/"authority.ndjson.gz"),controller_sha256=sha(out/"controller/native.json"),
                motion_sha256=sha(motion/"receipt.json"))


def execute(out,owner):
    world=world_sdf(.001)
    if hashlib.sha256(world).hexdigest()!=registration()["world_sha256"]:
        raise ValueError("Wrong world for native clamp fault")
    out.mkdir(parents=True,exist_ok=False)
    rid="clamp-fault-"+secrets.token_hex(8)
    with TransferSession(output=out/"controller",run_id=rid,mode="qnx",owner_config=owner) as session:
        authority=OpenClamp(session,rid,"qnx",wheel_limit_nm=derive_plant(world).limits["left_drive"])
        try:
            run(out/"motion",.001,False,authority)
        finally:
            save_rows(out/"authority.ndjson.gz",authority.events)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--owner-config",type=Path)
    p.add_argument("--verify",action="store_true")
    args=p.parse_args()
    if not args.verify:
        if not args.owner_config:p.error("Supply your operator-local QNX file or --verify")
        execute(args.out,args.owner_config)
    result=verify(args.out)
    receipt=args.out/"interlock.json"
    if args.verify:
        if result!=json.loads(receipt.read_bytes()):raise ValueError("Changed interlock report")
    else:
        receipt.write_text(json.dumps(result,indent=2)+"\n",encoding="utf8",newline="\n")
    print(json.dumps(result))
    raise SystemExit(0 if result["interlock_verified"] else 1)
