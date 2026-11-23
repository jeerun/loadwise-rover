"""Execute the preregistered takeover search in fresh Gazebo processes."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
PLAN=ROOT/"results/takeover/plan.json"


def write(path,data):
    tmp=path.with_suffix(".tmp")
    tmp.write_bytes((json.dumps(data,indent=2,allow_nan=False)+"\n").encode())
    tmp.replace(path)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out",type=Path,required=True)
    ap.add_argument("--binary",type=Path,required=True)
    args=ap.parse_args()
    out=args.out.resolve()
    out.mkdir(parents=True,exist_ok=True)
    if (out/"grid").exists() or (out/"replays").exists() or (out/"search.json").exists():
        ap.error("Choose a new experiment location")
    if (out/"plan.json").resolve()!=PLAN:
        if (out/"plan.json").exists():
            ap.error("The destination already has a plan")
        (out/"plan.json").write_bytes(PLAN.read_bytes())
    plan=json.loads(PLAN.read_bytes())
    report=dict(schema="loadwise-takeover-search/1",started_utc=datetime.now(timezone.utc).isoformat(),
                plan_sha256=hashlib.sha256(PLAN.read_bytes()).hexdigest(),trials=[],confirmed=False)
    def trial(tick,stage,folder,compact=True):
        cmd=[sys.executable,str(ROOT/"gazebo_bridge/takeover_trial.py"),"--tick","never" if tick is None else str(tick),
             "--out",str(out/folder),"--binary",str(args.binary.resolve())]
        if compact:cmd.append("--compact")
        subprocess.run(cmd,check=True,timeout=90)
        r=json.loads((out/folder/"mission.json").read_bytes())
        row=dict(stage=stage,directory=folder,activation_tick=tick,activation_s=r["activation_s"],
                 outcome=r["outcome"],terminal_s=r["terminal_s"],max_tilt_deg=r["max_tilt_deg"],
                 run_id=r["run_id"],activation_observed=r["activation_observed"])
        report["trials"].append(row)
        write(out/"search.json",report)
        return row
    trial(None,"control","grid/never")
    coarse=[trial(k,"coarse",f"grid/k{k:03}") for k in plan["coarse_ticks"]]
    relevant=[r for r in coarse if r["outcome"] in ("docked","rollover")]
    known={r["activation_tick"] for r in coarse}
    for a,b in zip(relevant,relevant[1:]):
        if a["outcome"]=="docked" and b["outcome"]=="rollover":
            for k in range(a["activation_tick"]+1,b["activation_tick"]):
                if k not in known:
                    trial(k,"refinement",f"grid/k{k:03}")
                    known.add(k)
    candidates=[r for r in report["trials"] if r["activation_tick"] is not None]
    pairs=[(b["activation_tick"]-a["activation_tick"],a["activation_tick"],b["activation_tick"])
           for a in candidates for b in candidates if a["outcome"]=="docked" and b["outcome"]=="rollover"
           and a["activation_tick"]<b["activation_tick"] and a["activation_observed"] and b["activation_observed"]]
    if not pairs:
        report["selection"]=None
        write(out/"search.json",report)
        print("No tested dock-to-rollover pair")
        return 1
    gap,early,late=min(pairs)
    report["selection"]=dict(earlier_tick=early,later_tick=late,gap_ticks=gap)
    write(out/"search.json",report)
    print(f"Selected ticks {early} and {late}. Beginning full articulated repeats.",flush=True)
    repeats=[trial(k,"repeat",f"replays/{role}_{rep}",compact=False)
             for rep in (1,2) for role,k in (("earlier",early),("later",late))]
    report["confirmed"]=all(r["outcome"]==("docked" if r["activation_tick"]==early else "rollover") for r in repeats)
    report["ended_utc"]=datetime.now(timezone.utc).isoformat()
    write(out/"search.json",report)
    return 0 if report["confirmed"] else 1


if __name__=="__main__":
    raise SystemExit(main())
