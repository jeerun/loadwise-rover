"""Drive a free-pallet Gazebo experiment through the verified QNX speed and steering executable."""
import argparse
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
    parser.add_argument("--height", choices=("low", "high"), required=True)
    parser.add_argument("--step", type=float, choices=(.001, .002), default=.002)
    args = parser.parse_args()
    from gazebo_bridge.forklift_trial import run_trial
    args.out.mkdir(parents=True, exist_ok=False)
    rid = "fork-" + secrets.token_hex(8)
    with NativeRoute(args.owner_config, args.proof, args.out / "native-session", rid) as native:
        native.receipt.update(schema="loadwise-forklift-native/1", scenario="Free pallet pickup and carry",
                              height=args.height, lift_owner="Gazebo host finite-force carriage controller")
        run_trial(args.out, args.height, args.step, native.exchange, "qnx-lockstep", rid,
                  native.receipt["route_governor_sha256"])
        native.bind_trial(args.out)
    print(f"{args.height} carry recorded with {len(native.roundtrips)} audited QNX replies.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        sys.exit(safe_error(exc))
