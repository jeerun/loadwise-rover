"""Commission the same physical floor with external contact probes, then run native wheel feedback."""
import argparse
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET

from gazebo_bridge import industrial_floor_course as trial
from gazebo_bridge.industrial_control import derive_plant
from runtime.build_industrial_scout import HOST_ELF, TARGET_FOLDER, identity_args, identity_checks, operator_check, specialization
from runtime.check_scout_arm import PROOF
from runtime.check_scout_qnx import GUEST_CHECKS, ReferenceLaw, config_line, local_runner, parse_command, sample_line
from runtime.scout_industrial_qnx import acquire
from sim import industrial_floor_course as course
from sim import scout_industrial_pickup as rig

EXTRA=("gazebo_bridge/industrial_floor_native.py","runtime/scout_industrial_qnx.py")
SCHEMA="loadwise-industrial-floor-qnx/1"


def world(step):
    root=ET.fromstring(course.make_world(step))
    element=root.find("world")
    robot=element.find("model[@name='balance_scout']")
    for side in ("left","right"):
        link=robot.find(f"link[@name='{side}']")
        link.remove(link.find("sensor[@name='tire_contact']"))
    for m in ("ground","floor_course"):
        link=element.find(f"model[@name='{m}']/link")
        for c in link.findall("collision"):
            name=c.get("name")
            probe=ET.SubElement(link,"sensor",name="contact_"+name,type="contact")
            ET.SubElement(probe,"always_on").text="true"
            contact=ET.SubElement(probe,"contact")
            ET.SubElement(contact,"collision").text=name
            ET.SubElement(contact,"topic").text="/loadwise/crossing/contact"
    result=ET.tostring(root,encoding="utf-8",xml_declaration=True)
    if identity_args(result)!=identity_args(rig.make_world(step)):raise ValueError("Unrecognized robot")
    def passive_shapes(data):
        shape=ET.fromstring(data)
        for link in shape.findall("world/model/link"):
            for s in link.findall("sensor"):link.remove(s)
        return ET.tostring(shape)
    if passive_shapes(result)!=passive_shapes(course.make_world(step)):raise ValueError("Different physical course")
    return result


def clearance_inputs(poses,plant,*,profile=course.PROFILE):
    # Shortest XZ distance to the actual piecewise-linear top, including the
    # cover corners. The symmetric straight course keeps both tyres inside the lane.
    def nearest(x,z):
        best=math.inf
        for (xa,za),(xb,zb) in zip(profile,profile[1:]):
            dx,dz=xb-xa,zb-za
            f=max(0.,min(1.,((x-xa)*dx+(z-za)*dz)/(dx*dx+dz*dz)))
            best=min(best,math.hypot(x-xa-f*dx,z-za-f*dz))
        return best
    wheel=max(abs(nearest(poses[k][0],poses[k][2])-plant.wheel_radius) for k in ("left","right"))
    # Evaluate both front and rear shell bottom corners in the measured world
    # orientation. This nonnegative proximity input is separate from solver contacts.
    x,y,z,qx,qy,qz,qw=poses["body"]
    center,size=plant.shell_shape
    shell=math.inf
    for sx in (-1,1):
        for sy in (-1,1):
            a,b,c=center[0]+sx*size[0]/2,center[1]+sy*size[1]/2,center[2]-size[2]/2
            X=x+(1-2*qy*qy-2*qz*qz)*a+2*(qx*qy-qz*qw)*b+2*(qx*qz+qy*qw)*c
            Z=z+2*(qx*qz-qy*qw)*a+2*(qy*qz+qx*qw)*b+(1-2*qx*qx-2*qy*qy)*c
            shell=min(shell,nearest(X,Z))
    return shell,wheel


def wire_values(t,x,v,pitch,omega,xref,vref,shell,wheel):
    return t,x,v,pitch,omega,xref,vref,pitch,shell,0.,wheel,0.,0.


def simulate(out,step,session=None):
    return trial.run(out,step,session=session,world_factory=world,extra_sources=EXTRA)


def require(condition,message):
    if not condition:raise ValueError(message)


def verify(out,commission,proof=PROOF,host_binary=HOST_ELF,*,world_factory=world,plan_path=None,
           evaluator=trial.evaluate,schema=SCHEMA,profile=course.PROFILE,report_schema="loadwise-industrial-floor-qnx-review/1"):
    native=json.loads((out/"native.json").read_bytes())
    motion,frames=trial.verify(out/"motion",world_factory,plan_path=plan_path,evaluator=evaluator)
    reference,_=trial.verify(commission,world_factory,plan_path=plan_path,evaluator=evaluator)
    raw=json.loads((out/"motion/receipt.json").read_bytes())
    require(native["schema"]==schema and native["status"]=="completed" and native["run_id"]==motion["run_id"] and
            motion["mode"]=="LIVE QNX" and all(motion["gates"].values()),"Incomplete QNX floor experiment")
    require(native["guest_identity"]==json.loads(proof.read_bytes())["guest_identity"] and
            native["proof_sha256"]==trial.sha(proof) and native["guest_identity"]["release"]=="8.0.0",
            "QNX target identity does not match verified target")
    require(native["host_gate"]["run_id"]==reference["run_id"]!=motion["run_id"] and
            reference["mode"]=="HOST REFERENCE" and native["host_gate"]["receipt_sha256"]==trial.sha(commission/"receipt.json")
            and native["host_gate"]["world_sha256"]==motion["recorded_sha256"]["world.sdf"]==
            reference["recorded_sha256"]["world.sdf"] and all(reference["gates"].values()),"Source commissioning is different")
    require(all(trial.sha(out/p)==h for p,h in native["artifact_sha256"].items()),"Changed native output")
    elf=native["build"];ack=native["acknowledgement"]
    ids=identity_args((out/"motion/world.sdf").read_bytes())
    require(elf["target"]=="gcc_ntox86_64" and native["downloaded_guest_elf_sha256"]==elf["binary_sha256"] and
            elf["specialization"]==specialization() and ids==native["identity_args"] and
            ack["transport"]=="neutrino-msg" and ack["governor_process"]==native["process"]!=ack["intake_process"] and
            all(native["guest_checks"][k]==v for k,v in GUEST_CHECKS.items()),"Missing attested QNX processes or model")
    plant=derive_plant(rig.make_world(motion["step_s"]));cfg=plant.config
    records=trial.load_rows(out/"exchange.jsonl.gz")
    control=trial.load_rows(out/"motion/control.ndjson.gz")
    require(len(records)==len(control)==native["guest_ipc"]["samples"]==2300 and
            native["configuration"]["request"]==config_line("wheels",cfg),"Missing requests or gain mismatch")
    law=ReferenceLaw("wheels",cfg);host=local_runner(host_binary)
    require(identity_checks(host)==native["identity_fixtures"] and
            operator_check(lambda args,data:host(ids+args,data))==native["wheel_authority_fixture"],"Invalid binary fixture")
    for i,(pkt,r) in enumerate(zip(records,control,strict=True),1):
        xref,vref=course.reference(r["time_s"])
        values=wire_values(r["time_s"],r["axle_x_m"],r["axle_vx_mps"],r["pitch_rad"],r["pitch_rate_radps"],
                           xref,vref,r["wire_shell_m"],r["wire_wheel_gap_m"])
        require(pkt["tick"]==r["tick"]==r["command_tick"]==i and pkt["request"]==sample_line(i,values),"Changed sensor/command sample")
        require(pkt["reply"]==law.command(i,values),"Incorrect native command")
        reply=parse_command(pkt["reply"])
        require(reply["phase"]=="handling" and r["efforts"]["left_drive"]==r["efforts"]["right_drive"]==
                r["per_wheel_nm"]==reply["wheel_torque_nm"] and all(abs(v)<=plant.limits[k] for k,v in r["efforts"].items()),
                "Guest decision differs from applied actuation")
    source_frames=trial.load_rows(out/"motion/frames.ndjson.gz")
    for f in source_frames:
        sample=control[4*f["seq"]-1]
        shell,wheel=clearance_inputs(dict(zip(f["links"],f["poses"],strict=True)),plant,profile=profile)
        require(abs(shell-sample["wire_shell_m"])<1e-9 and abs(wheel-sample["wire_wheel_gap_m"])<1e-9,
                "Payload or surface distance differs from physical source")
    data="\n".join([native["configuration"]["request"],*(r["request"] for r in records)])+"\n"
    replay=host(ids,data.encode("ascii"))
    require(replay.returncode==0 and replay.stdout.decode("ascii").splitlines()[1:-1]==[r["reply"] for r in records],
            "Host C++ replay differs from native decisions")
    return dict(schema=report_schema,run_id=native["run_id"],mode="RECORDED REPLAY",
                decision_owner="QNX 8.0.0 on x86_64 QEMU",model=rig.MODEL,robot_digest=ids[2],
                scene_sha256=raw["recorded_sha256"]["world.sdf"],native_receipt_sha256=trial.sha(out/"native.json"),
                pose_sha256=raw["recorded_sha256"]["frames.ndjson.gz"],commands=len(control),matched_both_wheels=len(control),
                cpp_replay_equal=len(records),frames=frames,trace_step_s=.04,step_s=motion["step_s"],
                profile_xz_m=profile,width_m=course.WIDTH,goal_x_m=course.GOAL,
                gates=motion["gates"],summary=motion["summary"],guest_ipc=native["guest_ipc"],
                host_roundtrip_ms=native["host_roundtrip_ms"],commission=reference["run_id"])


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--commission",action="store_true")
    cli.add_argument("--verify",action="store_true")
    cli.add_argument("--write-review",action="store_true")
    cli.add_argument("--out",type=Path,required=True)
    cli.add_argument("--host-gate",type=Path)
    cli.add_argument("--owner-config",type=Path)
    cli.add_argument("--proof",type=Path,default=PROOF)
    cli.add_argument("--bundle",type=Path,default=TARGET_FOLDER)
    cli.add_argument("--host-binary",type=Path,default=HOST_ELF)
    args=cli.parse_args()
    if args.commission:
        simulate(args.out,.001)
    else:
        if not args.host_gate:cli.error("Select a commissioned --host-gate")
        if not args.verify:
            if not args.owner_config:cli.error("Set your local --owner-config for native runs")
            receipt,_=trial.verify(args.host_gate,world)
            gate=dict(receipt,gate=receipt["gates"])
            acquire(args,gate,simulate,SCHEMA,"unloaded factory transfer ramp and covered cable")
        report=verify(args.out,args.host_gate,args.proof,args.host_binary)
        output=args.out/"review.json"
        if args.write_review:trial.write(output,report)
        elif output.is_file():require(json.loads(output.read_bytes())==json.loads(json.dumps(report)),"Changed native floor review")
        print(json.dumps({k:v for k,v in report.items() if k!="frames"}))
