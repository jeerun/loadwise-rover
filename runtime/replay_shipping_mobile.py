"""Exercise negative mobile admissions and compare the host law with archived QNX replies."""
import argparse
import gzip
import json
import math
from pathlib import Path
import subprocess

from gazebo_bridge.shipping_mobile_world import RESULTS
from runtime import shipping_mobile,shipping_pallet
from runtime.shipping_pick import digest,require


def read(path):
    return json.loads(path.read_bytes())


def negative_tests(binary, model, pallet=False):
    world=model["world_sha256"]
    slot=model["slot"]
    prefix="LWPP1" if pallet else "LWMP1"
    bottom=model["pocket_top"]-model["channel"] if pallet else model["stock_bottom"]
    fields=[prefix,"binding-test",world,"1",".02",slot,str(model["channel"]),str(model["source_x"]),
            str(model["start_y"]),"0",str(math.pi/2),"0","0",str(model["source_x"]),str(model["source_y"]),
            str(bottom),"0","0","1","0","15"]
    if pallet:
        fields.extend(["1",str(model["source_x"]),str(model["source_y"]),str(bottom+model["carton_above_pallet"])])
    command=[binary,"binding-test",world]
    wrong_world=subprocess.run([binary,"binding-test","0"*64],capture_output=True,check=False)
    require(wrong_world.returncode==6 and not wrong_world.stdout,"Unknown world admitted")
    for ix,value in [(2,"0"*64),(3,"2"),(4,".01"),(9,"nan"),(20,"16"),(5,"F-N1-L1-B5")]:
        parts=fields.copy()
        parts[ix]=value
        result=subprocess.run(command,input=" ".join(parts)+"\n",capture_output=True,text=True,timeout=5)
        commands=[line.split() for line in result.stdout.splitlines() if line.startswith(prefix+" C ")]
        if ix==5:
            require(result.returncode==0 and len(commands)==1 and commands[0][4]=="SLOT_HOLD"
                    and float(commands[0][7])==0,"Another registered carton admitted on this world")
        else:
            require(result.returncode==3 and not commands,"Malformed observation generated an actuation")
    print("PASS unknown world, altered packet identity, sequence, time, nonfinite speed, wheel mask and mismatched slot")
    if pallet:
        # Simulated policy inputs only. Force the seated-contact edge case seen
        # commissioning the still pallet and invalidate it with a 4 mm move.
        for witnessed in (False,True):
            lines=[]
            for i in range(1,55):
                row=fields.copy()
                row[3:5]=[str(i),str(i*.02)]
                row[18]=str(int(witnessed and i<=17))
                if witnessed and i>=27:
                    row[13]=row[22]=str(model["source_x"]+.004)
                lines.append(" ".join(row))
            result=subprocess.run(command,input="\n".join(lines)+"\n",capture_output=True,text=True,check=True,timeout=5)
            phases=[r.split()[4] for r in result.stdout.splitlines() if r.startswith(prefix+" C ")]
            if witnessed:
                require(phases[24]=="PRELIFT" and phases[26]=="DONOR_HOLD","Reused a displaced support seat")
            else:
                require(set(phases)=={"CHECK","DONOR_HOLD"},"Inferred a seat with no contact observation")
        print("PASS stationary support requires a witnessed seat and rejects a displaced load")


def replay(folder, binary, proof, prefix="LWMP1"):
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
    require(len(output)==len(rows)+2 and output[0]==f"{prefix} READY {run} {world} 0"
            and output[-1]==guest["end"]==f"{prefix} END {run} {len(rows)}","Incomplete host replay")
    maximum=[0.]*4
    for seq,(reply,row) in enumerate(zip(output[1:-1],rows,strict=True),1):
        got,wanted=reply.split(),row["command"].split()
        require(row["seq"]==seq and got[:5]==wanted[:5] and got[:4]==[prefix,"C",run,str(seq)]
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
    args.add_argument("--root",type=Path)
    args.add_argument("--pallet",action="store_true",help="replay the separate intact-board pallet controller")
    args.add_argument("--binding-only",action="store_true",help="only exercise model and message rejection")
    config=args.parse_args()
    module=shipping_pallet if config.pallet else shipping_mobile
    root=config.root or (shipping_pallet.PLAN.parent if config.pallet else RESULTS)
    base,binary=module.paths(False)
    proof=read(base/"build.json")
    include,registered=module.header()
    require(proof["target"]=="host" and proof["elf_sha256"]==digest(binary.read_bytes()) and
            proof["registrations"]==registered and proof["header_sha256"]==digest(include) and
            all(proof[k]==v for k,v in module.source_identity().items()),"Rebuild the mobile controller before replay")
    negative_tests(binary,next(m for m in registered if m["case"]==module.CASES[0]),config.pallet)
    if not config.binding_only:
        seen=[]
        for receipt in sorted(root.glob("*/native.json")):
            if read(receipt)["mode"]=="QNX":
                seen.append(replay(receipt.parent,binary,proof,"LWPP1" if config.pallet else "LWMP1"))
        require(set(seen)==set(module.CASES),"Missing a registered physical QNX case")
