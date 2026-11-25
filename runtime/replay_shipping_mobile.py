"""Exercise negative mobile admissions and compare the host law with archived QNX replies."""
import argparse
import gzip
import json
import math
from pathlib import Path
import subprocess

from gazebo_bridge.shipping_mobile_world import RESULTS
from runtime.shipping_mobile import CASES, digest, header, paths, require, source_identity


def read(path):
    return json.loads(path.read_bytes())


def negative_tests(binary, model):
    world=model["world_sha256"]
    slot=model["slot"]
    fields=["LWMP1","binding-test",world,"1",".02",slot,str(model["channel"]),str(model["source_x"]),
            str(model["start_y"]),"0",str(math.pi/2),"0","0",str(model["source_x"]),str(model["source_y"]),
            str(model["stock_bottom"]),"0","0","1","0","15"]
    command=[binary,"binding-test",world]
    wrong_world=subprocess.run([binary,"binding-test","0"*64],capture_output=True,check=False)
    require(wrong_world.returncode==6 and not wrong_world.stdout,"Unknown world admitted")
    for ix,value in [(2,"0"*64),(3,"2"),(4,".01"),(9,"nan"),(20,"16"),(5,"F-N1-L1-B5")]:
        parts=fields.copy()
        parts[ix]=value
        result=subprocess.run(command,input=" ".join(parts)+"\n",capture_output=True,text=True,timeout=5)
        commands=[line.split() for line in result.stdout.splitlines() if line.startswith("LWMP1 C ")]
        if ix==5:
            require(result.returncode==0 and len(commands)==1 and commands[0][4]=="SLOT_HOLD"
                    and float(commands[0][7])==0,"Another registered carton admitted on this world")
        else:
            require(result.returncode==3 and not commands,"Malformed observation generated an actuation")
    print("PASS unknown world, altered packet identity, sequence, time, nonfinite speed, wheel mask and mismatched slot")


def replay(folder, binary, proof):
    trial,guest=read(folder/"trial.json"),read(folder/"native.json")
    require(trial["mode"]==guest["mode"]=="QNX" and guest["status"]=="complete" and guest["pid"]>1,
            "Expected a finished native session")
    run,world=trial["run_id"],trial["world_sha256"]
    require(guest["run_id"]==run and guest["world_sha256"]==world==digest((folder/"world.sdf").read_bytes())
            and guest["guest_elf_sha256"]==guest["build"]["elf_sha256"] and guest["wrong_world_exit"]==6,
            "Trial and native executable identities differ")
    require(all(proof[k]==guest["build"][k] for k in ("source_sha256_lf","plan_sha256","header_sha256","registrations")),
            "Host build and archived QNX source differ")
    raw=(folder/"wire.json.gz").read_bytes()
    require(digest(raw)==trial["files"]["wire.json.gz"],"Altered command journal")
    rows=json.loads(gzip.decompress(raw))
    require(len(rows)==trial["samples"]>0,"Missing native commands")
    output=subprocess.run([binary,run,world],input="".join(row["request"]+"\n" for row in rows),
                          text=True,capture_output=True,timeout=20,check=True).stdout.splitlines()
    require(len(output)==len(rows)+2 and output[0]==f"LWMP1 READY {run} {world} 0"
            and output[-1]==guest["end"]==f"LWMP1 END {run} {len(rows)}","Incomplete host replay")
    maximum=[0.]*4
    for seq,(reply,row) in enumerate(zip(output[1:-1],rows,strict=True),1):
        got,wanted=reply.split(),row["command"].split()
        require(row["seq"]==seq and got[:5]==wanted[:5] and got[:4]==["LWMP1","C",run,str(seq)]
                and len(got)==len(wanted)==9,"Native and replay phases differ")
        for i,(a,b) in enumerate(zip(got[5:],wanted[5:],strict=True)):
            error=abs(float(a)-float(b))
            require(math.isfinite(error),"Nonfinite replay error")
            maximum[i]=max(maximum[i],error)
    require(max(maximum[:2])<=1e-12 and max(maximum[2:])<=1e-9,"Admitted reference or effort differs")
    print(run, len(rows), "matched", "peak goal difference", max(maximum[:2]), "m; effort", max(maximum[2:]),"N")
    return trial["case"]


if __name__=="__main__":
    args=argparse.ArgumentParser(description=__doc__)
    args.add_argument("--root",type=Path,default=RESULTS)
    args.add_argument("--binding-only",action="store_true",help="only exercise model and message rejection")
    config=args.parse_args()
    base,binary=paths(False)
    proof=read(base/"build.json")
    include,registered=header()
    require(proof["target"]=="host" and proof["elf_sha256"]==digest(binary.read_bytes()) and
            proof["registrations"]==registered and proof["header_sha256"]==digest(include) and
            all(proof[k]==v for k,v in source_identity().items()),"Rebuild the mobile controller before replay")
    negative_tests(binary,next(m for m in registered if m["case"]=="adapter"))
    if not config.binding_only:
        seen=[]
        for receipt in sorted(config.root.glob("*/native.json")):
            if read(receipt)["mode"]=="QNX":
                seen.append(replay(receipt.parent,binary,proof))
        require(set(seen)==set(CASES),"Missing a registered physical QNX case")
