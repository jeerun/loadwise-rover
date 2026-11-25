"""Independently run the host build on the exact observations sent to every registered QNX pickup."""
import argparse
import json
import subprocess
from gazebo_bridge.shipping_matrix_world import RESULTS,plan
from runtime.replay_shipping_mobile import replay
from runtime.shipping_matrix import header,paths,source_identity
from runtime.shipping_pick import digest,require


def verify(slots):
    base,binary=paths(False)
    proof=json.loads((base/"build.json").read_bytes())
    include,models=header()
    require(proof["target"]=="host" and proof["elf_sha256"]==digest(binary.read_bytes()) and
            proof["registrations"]==models and proof["header_sha256"]==digest(include) and
            all(proof[k]==v for k,v in source_identity().items()),"Rebuild registered reach-truck controller")
    for slot in slots:
        require(slot in plan()["conditions"],"Unregistered address")
        require(replay(RESULTS/slot,binary,proof,"LWPM1")==slot,"Different physical recording")
    bad=subprocess.run([binary,"negative-world","0"*64],capture_output=True,timeout=3)
    require(bad.returncode==6 and not bad.stdout,"Unknown warehouse configuration accepted")
    model=next(m for m in models if m["slot"]==slots[0])
    wrong=next(s for s in plan()["conditions"] if s!=model["slot"])
    fields=["LWPM1","negative-address",model["world_sha256"],"1",".02",wrong,model["gap"],model["x"],model["start_y"],
            0,1.5707963267948966,0,0,model["x"],model["source_y"],model["board"],0,0,1,0,15,1,model["x"],model["source_y"],
            model["board"]+model["box_above_pallet"]]
    run=subprocess.run([binary,"negative-address",model["world_sha256"]],input=" ".join(map(str,fields))+"\n",
                       text=True,capture_output=True,timeout=3,check=True)
    output=run.stdout.splitlines()[1].split()
    require(output[0:5]==["LWPM1","C","negative-address","1","SLOT_HOLD"] and float(output[7])==0.,"Wrong slot moved truck")
    print("PASS unknown world and wrong-address motion rejection")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--slots",nargs="+")
    verify(parser.parse_args().slots or plan()["conditions"])
