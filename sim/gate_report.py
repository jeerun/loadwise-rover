"""Evaluate saved host component evidence against the decision criteria in docs/MECHANICS.md."""
import argparse
import json
from pathlib import Path

from parameters import PROFILES


def read(path):
    return json.loads(path.read_text())


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--results",type=Path,default=Path(__file__).resolve().parents[1]/"results")
    args=ap.parse_args()
    root=args.results
    contact=read(root/"contact_v1/contact.json")
    motion=read(root/"motion_v2/motion.json")["trials"]
    results={}
    results["initial_rest"]=len(contact["rest"])==8 and all(r["pass"] for r in contact["rest"])
    results["initial_ramps"]=len(contact["ramps"])==12 and all(r["passed"] for r in contact["ramps"])
    for case in ("reference","soft","low_grip"):
        data=read(root/f"contact_solver/{case}/contact.json")
        results["solver_"+case] = (len(data["ramps"])==12 and all(r["passed"] for r in data["ramps"]) and
                                    len(data["rest"])==8 and all(r["pass"] for r in data["rest"]) and
                                    len(data["timestep_sensitivity"])==6 and all(r["passed"] for r in data["timestep_sensitivity"]))
    for name in PROFILES:
        fast=[r for r in motion if r["profile"]==name and r["scenario"]=="fast"]
        results[name+"_halved_fast"]=len(fast)==2 and len({(r["contact_loss"],r["rollover"]) for r in fast})==1
        for dt in (0.001,0.002):
            cases={r["scenario"]:r for r in motion if (r["profile"],r["dt_s"])==(name,dt)}
            g,b=cases["gentle"],cases["brake"]
            results[f"{name}_{dt:g}_gentle"]=(not g["contact_loss"] and not g["rollover"] and
               abs(g["actual_mean_curvature_inv_m"]/g["target_curvature_inv_m"]-1)<=0.2 and
               abs(g["actual_mean_speed_mps"]/g["target_speed_mps"]-1)<=0.2)
            results[f"{name}_{dt:g}_brake"]=(b["brake_entry_mps"]>1.5 and b["brake_path_length_m"]>0 and b["final_speed_mps"]<=0.05)
    for name in ("low_centered","raised_offset"):
        filename=f"{name}_fast_0.001.csv"
        results[name+"_replay"]=((root/"motion_v2"/filename).read_bytes()==(root/"motion_replay"/filename).read_bytes())
    excluded=read(root/"contact_compliance/contact.json")["ramps"]
    failed=[r for r in excluded if not r["passed"]]
    print(json.dumps(dict(scope="host component criteria; native QNX and integrated route decision separate",
                          checks=results,passed=all(results.values()),
                          retained_soft_contact_failures=len(failed)),indent=2))
    if not all(results.values()):
        raise SystemExit(1)


if __name__=="__main__":
    main()

