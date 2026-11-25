"""Drive to either of two outbound approach gates using the real native LW3 governor."""
import argparse
import gzip
from pathlib import Path
import secrets
import subprocess
from gazebo_bridge.outbound_dispatch_world import BASE,FOLDER,ROOT,compose,read,register,run_plan,sha
from gazebo_bridge.endurance_campaign import native_target
from gazebo_bridge.native_campaign import Service
from gazebo_bridge.packing_passage import simulate,json_file
from route_net.client import EnduranceLink
from scripts.provenance import source_sha256
from sim.endurance import MODEL_ID,model_sha256,parameters


def run(args):
    root=args.out
    root.mkdir(parents=True,exist_ok=False)
    frozen=read(FOLDER/"plan.json");layout=read(FOLDER/"layout.json")
    if register(frozen)!=layout:raise ValueError("Shared facility no longer matches the pre-registered geometry")
    (root/"plan.json").write_bytes((FOLDER/"plan.json").read_bytes())
    (root/"layout.json").write_bytes((FOLDER/"layout.json").read_bytes())
    target,_=native_target(args);target.verify()
    sources=("gazebo_bridge/outbound_dispatch.py","gazebo_bridge/outbound_dispatch_world.py","gazebo_bridge/packing_passage.py",
             "gazebo_bridge/endurance_plant.py","gazebo_bridge/endurance_traffic.py","gazebo_bridge/network_mission.py","route_net/client.py")
    sources_digest={n:source_sha256(ROOT/n) for n in sources}
    (root/"sources").mkdir()
    for name,digest in sources_digest.items():
        raw=(ROOT/name).read_bytes().replace(b"\r\n",b"\n")
        (root/"sources"/(Path(name).stem+"-"+digest[:16]+".gz")).write_bytes(gzip.compress(raw,mtime=0))
    all_passed=True
    for destination in ([args.destination] if args.destination else frozen["destinations"]):
        folder=root/destination;folder.mkdir()
        plan=run_plan(frozen,layout,destination)
        json_file(folder/"plan.json",plan);(folder/"world.sdf").write_bytes(compose(frozen,layout))
        rid="outbound-"+secrets.token_hex(8)
        vehicles={k:dict(profile=plan["profile"],role="moving" if k=="transfer" else "parked") for k in plan["spawn_xy_m"]}
        service=Service(target,rid,plan["policy"])
        try:
            service.ready_state()
            evidence=dict(run_id=rid,guest_identity=target.proof["guest_identity"],governor_pid=service.pid,
                          receiver_pid=service.receiver,ready_line=service.ready,elf_sha256=target.expected,
                          proof_sha256=sha(args.proof),deployment_sha256=sha(args.deployment),status="in_progress")
            json_file(folder/"native.json",evidence)
            with EnduranceLink((target.guest,service.port),rid,plan["profile"],plan["policy"],parameters(plan["profile"])) as link:
                # Original D features have ended before this start; this entire approach is level.
                reached=simulate(folder,plan,read(BASE/"layout.json"),link,rid,vehicles)
            service.confirm()
            evidence.update(status="passed",exit_line=service.exit_line)
            json_file(folder/"native.json",evidence)
        finally:service.close()
        all_passed=all_passed and reached
        names=("plan.json","world.sdf","native.json","poses.json.gz","trace.csv","wire.json.gz")
        json_file(folder/"trial.json",dict(schema="loadwise-outbound-trial/1",run_id=rid,destination=destination,model=MODEL_ID,
            model_sha256=model_sha256(),reached_pose_goal=reached,layout_sha256=sha(root/"layout.json"),
            parent_plan_sha256=sha(root/"plan.json"),sources_sha256_lf=sources_digest,
            source_revision=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip(),
            dirty=bool(subprocess.check_output(["git","status","--porcelain"],cwd=ROOT)),files={n:sha(folder/n) for n in names}))
        print(destination,rid,"goal reached",reached,flush=True)
    return 0 if all_passed else 1


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--owner-config",type=Path,required=True)
    parser.add_argument("--destination",choices=("outfeed","shipping"),help="Acquire only this selection in a new output directory")
    parser.add_argument("--proof",type=Path,default=ROOT/"results/native-recheck-20261124/proof02/proof.json")
    parser.add_argument("--deployment",type=Path,default=ROOT/"results/endurance-v2/native-build.json")
    raise SystemExit(run(parser.parse_args()))
