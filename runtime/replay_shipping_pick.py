"""Run the archived native shelf observations through the host build of the same law."""
import argparse
import gzip
import json
import math
from pathlib import Path
import subprocess

from runtime.shipping_pick import ROOT, digest, header, paths, require, source_identity

RESULTS = ROOT / "results/endurance-v2/shipping-pick"


def replay(folder, binary, build):
    native = json.loads((folder/"native.json").read_bytes())
    trial = json.loads((folder/"trial.json").read_bytes())
    wire = (folder/"wire.json.gz").read_bytes()
    require(native["mode"]=="QNX" and native["status"]=="complete"
            and native["guest_elf_sha256"]==native["build"]["elf_sha256"]
            and int(native["pid"])>1 and native["wrong_world_exit"]==6, "Missing native controller identity")
    require(all(build[key]==native["build"][key] for key in
                ("source_sha256_lf","plan_sha256","header_sha256","registrations")),
            "Host and native controllers are built against different sources or registered worlds")
    run,model = native["run_id"],native["world_sha256"]
    require(run==trial["run_id"] and model==digest((folder/"world.sdf").read_bytes())
            and digest(wire)==trial["files"]["wire.json.gz"], "Trial transcript or world changed")
    rows = json.loads(gzip.decompress(wire))
    require(len(rows)==trial["samples"]>0,"Incomplete trial")
    observed = "".join(row["request"]+"\n" for row in rows)
    proc = subprocess.run([binary,run,model],input=observed,capture_output=True,text=True,timeout=15,check=True)
    lines = proc.stdout.splitlines()
    require(len(lines)==len(rows)+2 and lines[0]==f"LWSP1 READY {run} {model} 0" and
            lines[-1]==native["end"]==f"LWSP1 END {run} {len(rows)}", "Incomplete host response")
    max_ref_m = max_effort_n = 0.
    for seq,(row,line) in enumerate(zip(rows,lines[1:-1],strict=True),1):
        actual,expected=line.split(),row["command"].split()
        require(row["seq"]==seq and len(actual)==len(expected)==9 and actual[:5]==expected[:5] and
                actual[:4]==["LWSP1","C",run,str(seq)], f"Control phase or sequence changed at {seq}")
        errors = [abs(float(a)-float(b)) for a,b in zip(actual[5:],expected[5:],strict=True)]
        require(all(map(math.isfinite,errors)), f"Nonfinite replay difference at {seq}")
        max_ref_m = max(max_ref_m,*errors[:2])
        max_effort_n = max(max_effort_n,*errors[2:])
    require(max_ref_m<=1e-12 and max_effort_n<=1e-9, "Host replay changed admitted motion or applied effort")
    return dict(run_id=run,phase_matches=len(rows),maximum_reference_difference_m=max_ref_m,
                maximum_effort_difference_n=max_effort_n,wire_sha256=digest(wire))


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root",type=Path,default=RESULTS)
    args=cli.parse_args()
    folder,binary=paths(False)
    local=json.loads((folder/"build.json").read_bytes())
    include,models=header()
    require(local["target"]=="host" and digest(binary.read_bytes())==local["elf_sha256"]
            and local["header_sha256"]==digest(include) and local["registrations"]==models and
            all(local[k]==v for k,v in source_identity().items()), "Rebuild runtime.shipping_pick on this host")
    for name in ("native","native-flat"):
        print(name,json.dumps(replay(args.root/name,binary,local),sort_keys=True))
