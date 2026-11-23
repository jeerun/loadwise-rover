"""Run one declared load through independent finite-actuation trajectories on a flat route."""
import argparse
import collections
import csv
import hashlib
import json
import math
import os
import platform
import subprocess
import sys
from pathlib import Path

from parameters import HERE, PROFILES, SPEC, parameters

ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
from scripts.provenance import source_sha256
BINARY = ROOT / "build" / ("route_governor.exe" if os.name == "nt" else "route_governor")
TURN_START = 4.5
RADIUS = 0.95
TURN_END = TURN_START + RADIUS * math.pi / 2
END = TURN_END + 3.2
DT = 0.02
DELAY = 0.08
FIELDS = ("time_s", "s_m", "x_m", "y_m", "speed_mps", "ax_mps2", "ay_mps2", "target_mps",
          "reason", "margin_m", "infeasible")


def point(s):
    if s < TURN_START:
        return s, 0.
    angle = min(s-TURN_START, TURN_END-TURN_START)/RADIUS
    return TURN_START + RADIUS*math.sin(angle), RADIUS*(1-math.cos(angle)) + max(0, s-TURN_END)


def command(proc, mode, p, velocity, s):
    remaining = END - s
    nominal = min(3.15, math.sqrt(max(0, 2*2.6*(remaining-0.15))))
    turn_k = 1/RADIUS if s < TURN_END else 0
    cx, cy, height = p["com_m"]
    worst = [parameters(name)["com_m"] for name in PROFILES]
    if mode == "conservative":
        cy = min(c[1] for c in worst)
    values = (velocity, nominal, remaining, TURN_START-s, turn_k, p["mass_kg"], cx, cy,
              height, *p["support_half_m"], p["friction_mu"], p["drive_force_n"],
              p["brake_force_n"], DELAY+DT, max(c[2] for c in worst))
    proc.stdin.write("LWROUTE1 " + mode + " " + " ".join(format(x, ".15g") for x in values) + "\n")
    proc.stdin.flush()
    fields = proc.stdout.readline().split()
    if len(fields) != 5 or fields[3] == "INVALID":
        raise RuntimeError(f"route governor rejected observation: {fields}")
    return float(fields[0]), float(fields[1]), float(fields[2]), fields[3], bool(int(fields[4]))


def govern_curvature(proc, mode, p, speed, requested_curvature, ax, previous_ax=0.0):
    cx, cy, height = p["com_m"]
    if mode == "conservative":
        centers = [parameters(name)["com_m"] for name in PROFILES]
        # For all version-1 loads cx is zero. Both effective longitudinal edges match.
        cy = (min(c[1] for c in centers) if requested_curvature >= 0 else max(c[1] for c in centers))
        height = max(c[2] for c in centers)
    fields = (speed, requested_curvature, ax, previous_ax, p["drive_force_n"]/p["mass_kg"],
              DELAY+DT, cx, cy, height, *p["support_half_m"], p["friction_mu"])
    proc.stdin.write("LWSTEER1 "+mode+" "+" ".join(format(x,".15g") for x in fields)+"\n")
    proc.stdin.flush()
    response=proc.stdout.readline().split()
    if len(response)!=2 or response[1]=="INVALID":
        raise RuntimeError(f"invalid steering decision {response}")
    return float(response[0]),response[1]


def run(mode, p, out, binary, case):
    queue = collections.deque()
    target, drive, brake, reason, infeasible = 0., 0., 0., "RESET", False
    v, s = (3., END-0.2) if case == "late_stop" else (0., 0.)
    minimum, interventions, impossible, completed, collision = math.inf, 0, 0, False, False
    trace = f"{mode}.csv"
    with subprocess.Popen([str(binary)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
                          bufsize=1) as proc, (out/trace).open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        for tick in range(round(25/DT)):
            t = tick*DT
            decision = command(proc, mode, p, v, s)
            queue.append((tick + round(DELAY/DT), decision))
            if queue[0][0] <= tick:
                _, (target, drive, brake, reason, infeasible) = queue.popleft()
            ax = max(-brake, min(drive, (target-v)/DT))
            ay = v*v/RADIUS if TURN_START <= s < TURN_END else 0.
            cx, cy, h = p["com_m"]
            px, py = cx - h*ax/SPEC["gravity_mps2"], cy - h*ay/SPEC["gravity_mps2"]
            hx, hy = p["support_half_m"]
            margin = min(hx-abs(px), hy-abs(py))
            minimum = min(minimum, margin)
            interventions += reason in ("TURN", "DOCK", "INFEASIBLE")
            impossible += infeasible
            x, y = point(s)
            writer.writerow(dict(zip(FIELDS, (round(t,5), s, x, y, v, ax, ay, target, reason, margin, int(infeasible)))))
            completed = 0 <= END-s <= 0.25 and v <= 0.03
            collision = s >= END
            if completed or collision:
                break
            new_v = max(0., v + ax*DT)
            s += 0.5*(new_v+v)*DT
            v = new_v
        proc.stdin.close()
    return dict(policy=mode, completed=completed, elapsed_s=round(t, 5), collision=collision,
                min_margin_m=minimum, infeasible_steps=impossible, intervention_steps=interventions,
                stopping_clearance_m=END-s, contact_loss=None, slip=None, rollover=None, trace=trace)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=PROFILES, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--binary", type=Path, default=BINARY)
    parser.add_argument("--case", choices=("ordinary", "late_stop"), default="ordinary")
    args = parser.parse_args()
    binary = args.binary.resolve()
    if not binary.is_file():
        parser.error(f"Missing {binary}. Run the host bootstrap.")
    args.out.mkdir(parents=True, exist_ok=True)
    if any(args.out.iterdir()):
        parser.error("Choose an empty output directory to preserve earlier evidence.")
    p = parameters(args.profile)
    results = [run(mode, p, args.out, binary, args.case) for mode in ("nominal", "conservative", "adaptive")]
    try:
        rev = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, stderr=subprocess.DEVNULL, text=True).strip()
    except (OSError, subprocess.SubprocessError):
        rev = None
    inputs = [HERE/"profiles.json", HERE/"parameters.py", Path(__file__).resolve(), ROOT/"src"/"route_governor.cpp",
              ROOT/"include/guardianlab/route_control.hpp"]
    hashes = {str(f.relative_to(ROOT)).replace(os.sep, "/"): source_sha256(f) for f in inputs}
    record = dict(version=1, profile=args.profile, case=args.case, parameters=p, policies=results, schema="LWROUTE1",
                  model="Finite planar path-coordinate plant; contact, slip and attitude are unobserved",
                  dt_s=DT, delay_s=DELAY, clock="simulation seconds", seed=None, source_revision=rev,
                  source_sha256=hashes, source_digest_format="SHA-256 of LF-normalized source text", binary_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),
                  python=platform.python_version(), host=platform.system()+" "+platform.machine(),
                  route=dict(turn_start_m=TURN_START, turn_end_m=TURN_END, radius_m=RADIUS, end_m=END))
    (args.out/"route.json").write_text(json.dumps(record, indent=2)+"\n")
    for r in results:
        print(f"{r['policy']:12} {r['elapsed_s']:6.2f} s  completed={r['completed']}  "
              f"collision={r['collision']}  min analytic margin={r['min_margin_m']:.4f} m")


if __name__ == "__main__":
    main()

