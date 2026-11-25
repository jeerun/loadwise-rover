"""Drive the registered four-body transfer with a native QNX or portable governor."""
import argparse
import hashlib
import secrets
from pathlib import Path

from gazebo_bridge.industrial_floor_course import save_rows
from gazebo_bridge.scout_shoulder_control import derive_plant
from gazebo_bridge.shoulder_transfer import run
from gazebo_bridge.transfer_authority import LEASE_MS, TransferAuthority
from sim.shoulder_transfer import world_sdf


def execute(out, mode, owner, fault, step):
    from runtime.shoulder_transfer_qnx import TransferSession
    from runtime.build_shoulder_transfer import registration
    active = registration()
    if step != active["step_s"] or hashlib.sha256(world_sdf(step)).hexdigest() != active["world_sha256"]:
        raise ValueError("The transfer governor and Gazebo world registration must match before motion.")
    out.mkdir(parents=True,exist_ok=False)
    rid="transfer-"+secrets.token_hex(8)
    with TransferSession(output=out/"controller",owner_config=owner,run_id=rid,mode=mode,lease_ms=LEASE_MS) as session:
        plant=derive_plant(world_sdf(step))
        authority=TransferAuthority(session,rid,mode,wheel_limit_nm=plant.limits["left_drive"],fault=fault)
        try:
            receipt=run(out/"motion",step,False,authority)
        finally:
            save_rows(out/"authority.ndjson.gz",authority.events)
    return receipt


if __name__ == "__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out",required=True,type=Path)
    cli.add_argument("--mode",choices=("qnx","host"),default="qnx")
    cli.add_argument("--owner-config",type=Path)
    cli.add_argument("--fault",action="store_true",help="Run paced physics and terminate this run's governor at 10 s")
    cli.add_argument("--step",type=float,choices=(.001,),default=.001)
    args=cli.parse_args()
    if (args.fault and args.mode!="qnx") or (args.mode=="qnx" and args.owner_config is None):
        cli.error("The process-loss study requires native QNX. Native work requires --owner-config.")
    execute(args.out,args.mode,args.owner_config,args.fault,args.step)
