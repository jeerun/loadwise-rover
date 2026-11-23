"""Exercise a steering release against two staggered solids with the verified QNX route service."""
import argparse
import gzip
import json
from pathlib import Path
import secrets
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from runtime.takeover_qnx import NativeRoute, safe_error
from runtime.target_proof import sha


def main():
    from gazebo_bridge.chicane_trial import run_trial
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--owner-config",type=Path,required=True)
    parser.add_argument("--proof",type=Path,default=ROOT/"results/qnx_native/trial04/proof.json")
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--case",choices=["early","late"],required=True)
    parser.add_argument("--step",type=float,choices=[.001,.002],default=.002)
    args=parser.parse_args()
    args.out.mkdir(parents=True,exist_ok=False)
    rid="chicane-"+secrets.token_hex(8)
    with NativeRoute(args.owner_config,args.proof,args.out/"native-session",rid) as native:
        native.receipt.update(schema="loadwise-chicane-native/1",case=args.case,
                              drive_owner="QNX x86_64 governed speed and curvature", observation_owner="Gazebo host")
        mission=run_trial(args.out,args.case,args.step,native.exchange,"QNX x86_64",rid,native.receipt["route_governor_sha256"])
        native.stream.close()
        with gzip.open(args.out/"commands.json.gz","rt",encoding="ascii") as f:
            commands=json.load(f)
        with gzip.open(args.out/"native-session/interactions.jsonl.gz","rt",encoding="ascii") as f:
            observed=[json.loads(line) for line in f]
        rows=commands["records"]
        if commands["run_id"]!=rid or not rows or len(rows)!=len(observed) or len(rows)%2:
            raise ValueError("Native and applied-command journals differ in run or length")
        for i,(row,reply) in enumerate(zip(rows,observed)):
            expected="LWROUTE1" if i%2==0 else "LWSTEER1"
            if (reply["index"]!=i or row["tick"]!=i//2 or row["request"].split()[0]!=expected
                    or any(row[k]!=reply[k] for k in ("request","reply"))):
                raise ValueError("Native command mismatch at packet "+str(i))
        files=mission["artifact_sha256"]
        if any(Path(n).name!=n or sha(args.out/n)!=h for n,h in files.items()):
            raise ValueError("Physical archive mismatch")
        native.receipt.update(command_audit=dict(matched_all=True,exact_matched_requests_and_replies=len(rows),
                              control_ticks=len(rows)//2),physical_artifact_sha256={**files,"mission.json":sha(args.out/"mission.json")})
    print(f"{args.case}: {len(rows)} consecutive QNX replies bound to {rid}")


if __name__=="__main__":
    try:
        main()
    except Exception as exc:
        sys.exit(safe_error(exc))
