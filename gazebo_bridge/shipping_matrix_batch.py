"""Run independently addressed pallet experiments in isolated Gazebo partitions and QNX processes."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import sys
import time

from gazebo_bridge.shipping_matrix_world import RESULTS, plan


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,default=RESULTS)
    parser.add_argument("--owner-config",type=Path,required=True)
    parser.add_argument("--jobs",type=int,choices=(1,2,3,4),default=1)
    parser.add_argument("--slots",nargs="+",choices=plan()["conditions"],default=plan()["conditions"])
    parser.add_argument("--journal",type=Path,help="New journal for actual child exit codes and elapsed wall times")
    options=parser.parse_args()
    if len(set(options.slots))!=len(options.slots):
        parser.error("Specify each stock address once")
    if options.journal and options.journal.exists():
        parser.error("Choose a new launcher journal")
    options.out.mkdir(parents=True,exist_ok=True)
    def acquire(slot):
        out=options.out/slot
        if out.exists():
            # Do not resume an interrupted or different acquisition as completed.
            mark=out/"trial.json"
            if mark.is_file():
                previous=json.loads(mark.read_bytes())
                if (previous["slot"]==slot and previous["case"]==slot and previous["mode"]=="QNX" and
                        previous["model_id"]==plan()["model_id"]):
                    print(slot,"already has a recorded native trial",flush=True)
                    return dict(slot=slot,existing=True,exit_code=None)
            print(slot,"directory exists without a matching completed trial; preserve it for diagnosis",flush=True)
            return dict(slot=slot,existing=True,error="partial existing directory",exit_code=1)
        cmd=[sys.executable,"-X","faulthandler","-m","gazebo_bridge.shipping_matrix_pick","--case",slot,"--owner-config",
             str(options.owner_config),"--out",str(out)]
        print(slot,"starting independent native session",flush=True)
        started=time.monotonic()
        proc=subprocess.run(cmd,check=False,capture_output=True)
        # The workstation's Gazebo prints a descriptor diagnostic with a private install
        # path at startup. Record only the path-independent diagnosis and full crash signal.
        stderr=proc.stderr.decode("utf8","replace").splitlines()
        stderr=[s.split(" from [")[0] if s.startswith("DynamicFactory()") else s for s in stderr]
        record=dict(slot=slot,existing=False,exit_code=proc.returncode,elapsed_wall_s=time.monotonic()-started,
                    diagnostic=stderr,stdout=proc.stdout.decode("utf8","replace").splitlines())
        print(slot,"exit",proc.returncode,record["stdout"][-1:] or stderr[-1:],flush=True)
        return record
    with ThreadPoolExecutor(max_workers=options.jobs) as pool:
        statuses=list(pool.map(acquire,options.slots))
    if options.journal:
        with options.journal.open("x",encoding="utf8",newline="\n") as f:
            json.dump(dict(schema="loadwise-shipping-matrix-launcher/1",jobs=options.jobs,processes=statuses),f,indent=2)
            f.write("\n")
    failed=[r["slot"] for r in statuses if r["exit_code"] not in (None,0)]
    if failed:
        raise SystemExit("Failed acquisitions: "+", ".join(failed))


if __name__=="__main__":
    main()
