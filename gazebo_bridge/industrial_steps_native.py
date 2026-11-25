"""Use QNX wheel torque for the host-qualified three 10 mm vertical rises and descent."""
import argparse
from functools import partial
import json
from pathlib import Path
from gazebo_bridge import industrial_floor_course as core
from gazebo_bridge import industrial_floor_native as wire
from gazebo_bridge import industrial_steps as stairs
from runtime.build_industrial_scout import HOST_ELF,TARGET_FOLDER
from runtime.check_scout_arm import PROOF
from runtime.scout_industrial_qnx import acquire

HEIGHT=.010
SCHEMA="loadwise-industrial-threshold-qnx/1"
SCENE=partial(stairs.world,h=HEIGHT)
GRADE=partial(stairs.score,h=HEIGHT)
PROFILE=stairs.profile(HEIGHT)


def simulate(out,step,session):
    return core.run(out,step,session=session,world_factory=SCENE,plan_path=stairs.PLAN,evaluator=GRADE,
                    extra_sources=(*stairs.EXTRA,"gazebo_bridge/industrial_steps_native.py","gazebo_bridge/industrial_floor_native.py","runtime/scout_industrial_qnx.py"),
                    scenario="industrial-steps",observer=partial(stairs.tyre_gaps,h=HEIGHT),
                    native_clearance=partial(wire.clearance_inputs,profile=PROFILE))


def verify(out,source,proof=PROOF,binary=HOST_ELF):
    r=wire.verify(out,source,proof,binary,world_factory=SCENE,plan_path=stairs.PLAN,evaluator=GRADE,schema=SCHEMA,
                  profile=PROFILE,report_schema="loadwise-industrial-threshold-qnx-review/1")
    r["riser_m"]=HEIGHT
    return r


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__);cli.add_argument("--out",type=Path,required=True)
    cli.add_argument("--owner-config",type=Path);cli.add_argument("--host-gate",type=Path,default=stairs.BASE/"10mm-1ms")
    cli.add_argument("--verify",action="store_true");cli.add_argument("--write-review",action="store_true")
    cli.add_argument("--proof",type=Path,default=PROOF);cli.add_argument("--bundle",type=Path,default=TARGET_FOLDER)
    cli.add_argument("--host-binary",type=Path,default=HOST_ELF);args=cli.parse_args()
    if not args.verify:
        if not args.owner_config:cli.error("Select the owner's private target configuration")
        gate,_=stairs.verify(args.host_gate,HEIGHT)
        acquire(args,dict(gate,gate=gate["gates"]),simulate,SCHEMA,"three 10 mm factory thresholds and descent")
    r=verify(args.out,args.host_gate,args.proof,args.host_binary)
    path=args.out/"review.json"
    if args.write_review:core.write(path,r)
    elif path.exists():wire.require(json.loads(path.read_bytes())==json.loads(json.dumps(r)),"Changed QNX threshold evidence")
    print(json.dumps({k:v for k,v in r.items() if k!="frames"}))
