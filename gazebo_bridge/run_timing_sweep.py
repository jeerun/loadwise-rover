"""Launch the frozen crossing-time grid or one of its two selected verification stages."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import uuid

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "results/timing-sweep"


def offset_tag(seconds):
    millis = round(abs(seconds)*1000)
    sign = "m" if seconds < 0 else "p" if seconds > 0 else "z"
    return f"{sign}{millis:04d}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("host-2ms", "host-1ms", "qnx-2ms"))
    parser.add_argument("--output", type=Path, required=True, help="Trial root. Each new stage directory must be empty.")
    parser.add_argument("--selection", type=Path, help="Independent auditor's selection.json for the two repeat stages")
    parser.add_argument("--owner-config", type=Path, help="Target owner's private connection configuration for qnx-2ms")
    args = parser.parse_args()
    plan = json.loads((DATA/"plan.json").read_bytes())
    offsets = plan["offsets_s"]
    native = args.stage == "qnx-2ms"
    if native != bool(args.owner_config):
        parser.error("Supply the private owner configuration only for a native QNX run")
    if args.stage == "host-2ms":
        if args.selection:
            parser.error("The primary grid uses all seven frozen offsets")
    else:
        if not args.selection:
            parser.error("Supply the completed primary grid selection")
        pair = json.loads(args.selection.read_bytes())["selected_offsets_s"]
        if pair not in [offsets[i:i+2] for i in range(len(offsets)-1)]:
            parser.error("Selection must contain two adjacent declared offsets in increasing order")
        offsets = pair
    stage = args.output.resolve()/args.stage
    stage.mkdir(parents=True, exist_ok=False)
    for offset in offsets:
        for strategy in plan["strategies"]:
            out = stage/f"{offset_tag(offset)}-{strategy}"
            tool = "runtime/crossing_qnx.py" if native else "gazebo_bridge/crossing_trial.py"
            command = [sys.executable, "-X", "faulthandler", "-u", tool, "--scenario", "late", "--blind-corner", strategy,
                       "--cart-offset", str(offset), "--step", ".001" if args.stage == "host-1ms" else ".002",
                       "--out", str(out)]
            if native:
                command.extend(["--owner-config", str(args.owner_config.resolve())])
            print(f"{args.stage}: cart {offset:+.2f} s, {strategy}", flush=True)
            for attempt in range(1,4):
                # Isolate each contact subscriber from unrelated Gazebo simulations on this machine.
                env = dict(os.environ, GZ_PARTITION="loadwise-timing-"+uuid.uuid4().hex)
                run = subprocess.run(command,cwd=ROOT,env=env)
                if run.returncode == 0:
                    break
                status = run.returncode & 0xffffffff
                if os.name != "nt" or status not in (0xc0000005,0xc0000409) or not out.is_dir():
                    run.check_returncode()
                # The Windows simulator occasionally closed abnormally after writing a physical
                # trace. A native receipt may still be incomplete. Preserve each attempt in full.
                diagnostics = stage.parent/(stage.name+"-interrupted")
                diagnostics.mkdir(exist_ok=True)
                archived = diagnostics/f"{out.name}-attempt{attempt}"
                out.rename(archived)
                (archived/"process-exit.json").write_bytes((json.dumps(
                    dict(exit_code=status,accepted=False,attempt=attempt),indent=2)+"\n").encode())
                if attempt == 3:
                    run.check_returncode()
                print(f"Preserved interrupted process 0x{status:08X}. Retrying from a fresh world.",flush=True)


if __name__ == "__main__":
    main()
