"""Run two ordered blocks against the same proven QNX guest and Gazebo route."""
import argparse
import ipaddress
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gazebo_bridge.native_campaign import Target, ensure, sha, utc, write_json
from scripts.provenance import source_sha256
from sim.parameters import PROFILES

# Latin-square profile order over three blocks (the original campaign is block 1).
# Each profile has at least one fixed-first and one adaptive-first pair.
BLOCKS = (
    (("raised_centered", "adaptive"), ("raised_centered", "conservative"),
     ("raised_offset", "conservative"), ("raised_offset", "adaptive"),
     ("low_centered", "adaptive"), ("low_centered", "conservative")),
    (("raised_offset", "adaptive"), ("raised_offset", "conservative"),
     ("low_centered", "conservative"), ("low_centered", "adaptive"),
     ("raised_centered", "adaptive"), ("raised_centered", "conservative")),
)
MEASUREMENTS = ("mission.json", "trace.csv", "packets.csv.gz", "world.sdf")
DIGEST_KEYS = ("mission_sha256", "trace_sha256", "wire_sha256", "world_sha256")
SAMPLE_S = .02


def readable_path(path, out):
    return Path(os.path.relpath(path, out)).as_posix()


def distribution(values):
    return dict(n=len(values), minimum=min(values), median=statistics.median(values),
                maximum=max(values)) if values else None


def observed(entry, out, proof):
    d = out / entry["directory"]
    row = dict(entry, outcome="missing", verified=False)
    if not (d/"native.json").is_file():
        return row
    r = json.loads((d/"native.json").read_bytes())
    row.update(native_status=r["status"], run_id=r["run_id"], receipt_sha256=sha(d/"native.json"),
               error=r.get("error"), scenario=r["scenario"])
    if not (d/"mission.json").is_file():
        return row
    m = json.loads((d/"mission.json").read_bytes())
    end = m["terminal"]
    matches = (all((d/n).is_file() and sha(d/n) == r.get(k) for n,k in zip(MEASUREMENTS, DIGEST_KEYS))
               and r["proof_sha256"] == proof["sha256"] and r["route_governord_sha256"] == proof["producer_sha256"]
               and m["run_id"] == r["run_id"] and m["profile"] == r["profile"] == row["profile"]
               and m["policy"] == r["policy"] == row["policy"] and m["scenario"] == r["scenario"]
               and r["guest_identity"] == proof["identity"])
    outcome = ("rollover" if end["rollover"] else "line crossing" if end["line_crossing"] else
               "docked" if end["complete"] else "host expiry stop" if m["torque_checks"].get("stopped_after_expiry")
               else "incomplete")
    row.update(outcome=outcome, verified=matches and r["status"]=="passed" and all(m["torque_checks"].values()),
               terminal_sim_s=end["time_s"], world_sha256=m["world_sha256"], step_s=m["step_s"],
               period_s=m["control_period_s"], build_revision=r["build_revision_declared"],
               clearance_m=end["clearance_m"], min_margin_m=m["min_margin_m"],
               infeasible_samples=m["reasons"].get("INFEASIBLE",0),
               steer_infeasible_samples=m["steering_reasons"].get("STEER_REQUEST_INFEASIBLE",0),
               roll_deg=m["max_roll_deg"], peak_speed_mps=m["peak_speed_mps"])
    return row


def analyze(out, plan):
    rows = [observed(e, out, plan["proof"]) for e in plan["order"]]
    decisions = []
    statistics_by_profile = {}
    for profile in PROFILES:
        ordinary = [r for r in rows if r["profile"] == profile and r["scenario"] == "mission"
                    and r["policy"] in ("conservative", "adaptive")]
        models = {r.get("world_sha256") for r in ordinary if r["verified"]}
        for block in (1,2,3):
            pair = {r["policy"]:r for r in ordinary if r["block"]==block}
            delta = None
            if (set(pair) == {"conservative","adaptive"} and len(models)==1 and
                    all(r["verified"] and r["outcome"]=="docked" and r["step_s"]==.002
                        and r["period_s"]==SAMPLE_S for r in pair.values())):
                delta = round(pair["adaptive"]["terminal_sim_s"] - pair["conservative"]["terminal_sim_s"], 6)
            direction = ("unmatched" if delta is None else "within one sample" if abs(delta)<=SAMPLE_S
                         else "adaptive faster" if delta<0 else "adaptive slower")
            decisions.append(dict(profile=profile,block=block,adaptive_minus_fixed_s=delta,direction=direction))
        metrics = {}
        for policy in ("conservative","adaptive"):
            selected = [r for r in ordinary if r["policy"]==policy]
            docked = [r["terminal_sim_s"] for r in selected if r["verified"] and r["outcome"]=="docked"]
            metrics[policy] = dict(planned=len(selected), verified_dockings=len(docked), dock_sim_s=distribution(docked))
        metrics["paired_adaptive_minus_fixed_s"] = distribution([p["adaptive_minus_fixed_s"] for p in decisions
            if p["profile"]==profile and p["adaptive_minus_fixed_s"] is not None])
        statistics_by_profile[profile] = metrics
    result = dict(schema="loadwise-native-route-replicates/1", plan_sha256=sha(out/"plan.json"),
                  outcomes=rows, paired_differences=decisions, by_profile=statistics_by_profile)
    write_json(out/"comparison.json", result)

    def fmt(dist):
        return "—" if not dist else f"{dist['minimum']:.2f} / {dist['median']:.2f} / {dist['maximum']:.2f}"
    lines = ["# Repeated native QNX route missions", "",
             "Three ordered blocks use one guest session, the same deployed controller binary and the same wheel-force model. "
             "The first block comes from the original matrix. Each policy generates its own physical observations.",
             "", "| Profile | Fixed dockings | Fixed min / median / max (s) | Adaptive dockings | Adaptive min / median / max (s) | Paired adaptive − fixed min / median / max (s) |",
             "|---|---:|---|---:|---|---|"]
    for p,metric in statistics_by_profile.items():
        f,a = metric["conservative"],metric["adaptive"]
        lines.append(f"| {p} | {f['verified_dockings']}/{f['planned']} | {fmt(f['dock_sim_s'])} | "
                     f"{a['verified_dockings']}/{a['planned']} | {fmt(a['dock_sim_s'])} | {fmt(metric['paired_adaptive_minus_fixed_s'])} |")
    lines.extend(["","| Block | Profile | Adaptive − fixed (s) | Direction |", "|---:|---|---:|---|"])
    for pair in decisions:
        delta = pair["adaptive_minus_fixed_s"]
        label = "—" if delta is None else f"{delta:+.2f}"
        lines.append(f"| {pair['block']} | {pair['profile']} | {label} | {pair['direction']} |")
    lines.extend(["", "## All scheduled outcomes", "",
                  "| Block / order | Profile / policy / scenario | Receipt | Outcome | Terminal sim s | Min margin (m) | Infeasible samples |",
                  "|---|---|---|---|---:|---:|---:|"])
    for row in rows:
        directory = row["directory"]
        link = f"[{row.get('native_status','missing')}]({directory}/native.json)" if "native_status" in row else "missing"
        lines.append(f"| {row['block']} / {row['order']} | {row['profile']} / {row['policy']} / {row['scenario']} "
                     f"| {link} | {row['outcome']} | {row.get('terminal_sim_s','—')} "
                     f"| {format(row['min_margin_m'],'.3f') if 'min_margin_m' in row else '—'} | {row.get('infeasible_samples','—')} |")
    lines.extend(["", "Durations are observed simulation seconds from the end of settling. "
                  "Only matched dockings with matching evidence contribute a paired time difference. Differences at or below one "
                  "20 ms control sample in magnitude are labeled within one sample. Negative margins and infeasibility interventions "
                  "are risk indicators, recorded alongside physical outcomes. The ranges describe these runs on this VM.", ""])
    (out/"report.md").write_text("\n".join(lines), encoding="utf-8")
    return result


def run_campaign(args):
    target = Target(args)
    base_campaign = json.loads((args.base/"campaign.json").read_bytes())
    base = [dict(block=1, order=i, scenario=t["scenario"], profile=t["profile"],policy=t["policy"],
                 directory=readable_path(args.base/t["directory"],args.out))
            for i,t in enumerate(base_campaign["trials"],1)]
    ensure({(r["profile"],r["policy"]) for r in base if r["scenario"]=="mission"} >=
           {(p,y) for p in PROFILES for y in ("conservative","adaptive")}, "Original six governed runs are required")
    added = [dict(block=b, order=i, profile=p, policy=y, scenario="mission", directory=f"b{b}_{i:02}_{p}_{y}")
             for b,block in enumerate(BLOCKS,2) for i,(p,y) in enumerate(block,1)]
    args.out.mkdir(parents=True, exist_ok=False)
    (args.out/".gitattributes").write_bytes(b"* -text\n")
    plan = dict(schema="loadwise-native-block-plan/1", created_utc=utc(),
                base_campaign_sha256=sha(args.base/"campaign.json"),
                script_source_sha256=source_sha256(Path(__file__)),
                worker_source_sha256=source_sha256(ROOT/"gazebo_bridge/native_campaign.py"),
                proof=dict(sha256=sha(args.proof), producer_sha256=target.expected, identity=target.proof["guest_identity"]),
                geometry="Same profile SDF SHA-256 across all verified runs; 2 ms Gazebo step, 20 ms control",
                response="Dock without terminal-line crossing or rollover. Finite braking, freshness and torque checks must pass.",
                outcome="All recorded. Paired delta only for two verified same-block dockings; within one sample is |delta| <= 0.02 s",
                order=base+added)
    write_json(args.out/"plan.json",plan)
    cmd = [sys.executable, str(ROOT/"gazebo_bridge/native_campaign.py"), "--trial", "--guest", str(args.guest),
           "--user", args.user, "--ssh-port", str(args.ssh_port), "--identity-file", str(args.identity_file.resolve()),
           "--known-hosts", str(args.known_hosts.resolve()), "--proof", str(args.proof.resolve())]
    progress = []
    for case in added:
        directory = (args.out/case["directory"]).resolve()
        try:
            proc = subprocess.run([*cmd,"--profile",case["profile"],"--policy",case["policy"],"--scenario","mission",
                                   "--out",str(directory)], timeout=90)
            code = proc.returncode
        except subprocess.TimeoutExpired:
            code = "worker_timeout"
        progress.append(dict(directory=case["directory"], returncode=code))
        write_json(args.out/"progress.json", progress)
        if code and not (directory/"mission.json").is_file():
            break
    result = analyze(args.out,plan)
    return 0 if all(r["verified"] for r in result["outcomes"] if r["block"]>1) else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action",required=True)
    report = sub.add_parser("report",help="Rebuild the comparison from the frozen plan and original evidence")
    report.add_argument("--out",required=True,type=Path)
    run = sub.add_parser("run",help="Record two additional counterbalanced governed blocks (12 fresh processes)")
    for name in ("proof","base","identity-file","known-hosts","out"):
        run.add_argument("--"+name,required=True,type=Path)
    run.add_argument("--guest",type=ipaddress.IPv4Address,required=True)
    run.add_argument("--user",required=True)
    run.add_argument("--ssh-port",type=int,default=22)
    args = parser.parse_args()
    if args.action == "report":
        analyze(args.out,json.loads((args.out/"plan.json").read_bytes()))
        return 0
    return run_campaign(args)


if __name__ == "__main__":
    raise SystemExit(main())
