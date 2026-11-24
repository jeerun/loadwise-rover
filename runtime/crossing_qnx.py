"""Run a crossing-cart trial with the verified native QNX motion governor."""
import argparse
import hashlib
import json
from pathlib import Path
import secrets
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from runtime.takeover_qnx import NativeRoute, safe_error


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--owner-config", type=Path, required=True)
    parser.add_argument("--proof", type=Path, default=ROOT / "results/qnx_native/trial04/proof.json")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--scenario", choices=("clear", "yield", "late"), required=True)
    parser.add_argument("--actor", choices=("cart", "shuttle"), default="cart")
    parser.add_argument("--step", type=float, choices=(.001, .002), default=.002)
    parser.add_argument("--blind-corner", choices=("ordinary", "zoned"))
    parser.add_argument("--cart-offset", type=float, help="Use a predeclared cart start offset in simulated seconds")
    args = parser.parse_args()
    from gazebo_bridge.crossing_trial import run_trial
    args.out.mkdir(parents=True, exist_ok=False)
    run_id = "cross-" + secrets.token_hex(8)
    with NativeRoute(args.owner_config, args.proof, args.out/"native-session", run_id) as native:
        native.receipt.update(schema="loadwise-crossing-native/1", scenario=args.scenario,
                              observation_owner="Gazebo host", drive_owner="QNX route_governor")
        if args.blind_corner:
            native.receipt.update(blind_strategy=args.blind_corner, zone_owner="Host route planner")
        run_trial(args.out, args.scenario, args.step, native.exchange, "qnx-lockstep", run_id,
                  native.receipt["route_governor_sha256"], blind_strategy=args.blind_corner,
                  timing_offset=args.cart_offset, actor=args.actor)
        native.bind_trial(args.out)
        mission = json.loads((args.out/"mission.json").read_bytes())
        for name, expected in mission["artifact_sha256"].items():
            if Path(name).name != name or hashlib.sha256((args.out/name).read_bytes()).hexdigest() != expected:
                raise ValueError("Crossing artifact differs from the completed trial.")
        native.receipt["crossing_artifact_sha256"] = mission["artifact_sha256"]
        native.receipt["physical_outcome"] = mission["outcome"]
        if args.cart_offset is not None:
            native.receipt.update(timing_offset_s=mission["timing_offset_s"], cart_start_s=mission["cart_start_s"],
                                  timing_plan_sha256=mission["timing_plan_sha256"])
    print(f"{args.scenario} | {mission['outcome']} | {len(native.roundtrips)} audited native replies")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        sys.exit(safe_error(exc))
