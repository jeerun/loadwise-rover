"""Exercise the receiving interlock wire contract on the physical workstation and authorized QNX guest."""
import argparse
import json
from pathlib import Path
import secrets
import subprocess

from gazebo_bridge.endurance_campaign import native_target
from gazebo_bridge.native_campaign import ensure,write_json
from runtime.factory_handoff import BUILD, DEPLOYMENT, HOST, PROOF, ROOT, arrival_binding, attest_copy
from runtime.target_proof import sha,utc
from sim.endurance import MODEL_ID, model_sha256

SAVE=ROOT/"results/endurance-v2/handoff-wire.json"


def sequences(run,source):
    digest=model_sha256()
    def state(seq,age=0):
        return ["LWHANDOFF1","S",run,str(seq),str(seq),digest,source,".015",".002",".001",
                "1","0","0",".02",str(age),"0","1","0"]
    template=state(1)
    negatives={
        "wrong_station":(2,run.replace("cell-a","cell-b")),"wrong_source":(6,"another-arrival"),
        "wrong_model":(5,"0"*64),"future_sequence":(3,"3"),"invalid_sensor":(10,"2"),
        "nonfinite":(7,"nan"),"negative_age":(14,"-1"),
    }
    inputs=[];expect=[]
    for label,(index,bad) in negatives.items():
        s=template.copy();s[index]=bad
        inputs.append(" ".join(s));expect.append((label,"STOP"))
    for i in range(1,7):
        inputs.append(" ".join(state(i)));expect.append(("fresh_"+str(i),"TRANSFER" if i==6 else "WAIT"))
    inputs.append(" ".join(state(7,101)));expect.append(("stale_during_push","STALE"))
    inputs.append(" ".join(state(8)));expect.append(("no_automatic_rearm","RESET_REQUIRED"))
    inputs.append(" ".join(state(8)));expect.append(("duplicate","STOP"))
    return inputs,expect


def evaluate(input_lines,expect,reply,run,source):
    lines=reply.splitlines()
    ensure(lines[0]==" ".join(("LWHANDOFF1","READY",run,source,"shelf",MODEL_ID,model_sha256())),"Fixture READY mismatches")
    ensure(len(lines)==len(expect)+1,"Incomplete reject stream")
    for raw,line,(label,want) in zip(input_lines,lines[1:],expect):
        f=line.split()
        if want=="STOP":
            ensure(f==["LWHANDOFF1","STOP",run,raw.split()[3],"INVALID","0"],"Bad rejection for "+label)
        else:
            ensure(f[:6]==["LWHANDOFF1","C",run,*raw.split()[3:5],source] and f[-1]==model_sha256() and
                   want in (f[6],f[9]) and float(f[8])==(.13 if want=="TRANSFER" else 0.) and float(f[11])==0,
                   "Unexpected actuation for "+label)
    return lines


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--owner-config",type=Path)
    p.add_argument("--deployment",type=Path,default=DEPLOYMENT)
    p.add_argument("--proof",type=Path,default=PROOF)
    p.add_argument("--handoff-build",type=Path,default=BUILD)
    p.add_argument("--out",type=Path,default=SAVE)
    p.add_argument("--check",action="store_true")
    args=p.parse_args()
    build=json.loads(args.handoff_build.read_bytes())
    source="curve-34c539e1ac8e4132"
    arrival=arrival_binding(source,"shelf")
    try:
        arrival_binding(source,"conveyor")
    except ValueError:
        pass
    else:
        raise ValueError("Accepted Receiving A arrival at Receiving B")
    if args.check:
        saved=json.loads(args.out.read_bytes())
        run=saved["session"]
    else:
        ensure(args.owner_config and not args.out.exists(),"Supply local target config and a new evidence path")
        run="handoff-cell-a-"+secrets.token_hex(8)
    requests,expected=sequences(run,source)
    data="\n".join(requests)+"\n"
    if args.check:
        ensure(saved["guest_identity"]==build["guest_identity"] and saved["guest_elf_sha256"]==build["guest_roundtrip_sha256"]
               and saved["deployment_sha256"]==sha(args.handoff_build) and saved["source_binding"]==arrival
               and saved["requests"]==requests,"Saved native wire proof differs")
        native=evaluate(requests,expected,"\n".join(saved["native_stdout"]),run,source)
    else:
        target,base=native_target(args)
        target.verify()
        remote=target.remote_directory+"/factory_handoff-"+build["local_elf_sha256"][:16]
        ensure(build["remote"]==remote and build["parent_deployment_sha256"]==sha(args.deployment),"Wrong guest executable")
        attest_copy(target,remote,build["local_elf_sha256"])
        observed=subprocess.run(target.ssh("exec "+remote+" "+run+" "+source+" shelf"),input=data.encode("ascii"),
                                capture_output=True,check=True,timeout=15)
        native=evaluate(requests,expected,observed.stdout.decode("ascii"),run,source)
    host=subprocess.run([str(HOST),run,source,"shelf"],input=data,capture_output=True,text=True,check=True,timeout=10)
    ensure(host.stdout.splitlines()==native,"Native and portable receiving interlocks differ on the wire stream")
    if not args.check:
        write_json(args.out,dict(schema="loadwise-station-wire-probes/1",utc=utc(),kind="Synthetic protocol inputs",
            session=run,source_binding=arrival,guest_identity=base["guest_identity"],guest_elf_sha256=build["local_elf_sha256"],
            deployment_sha256=sha(args.handoff_build),requests=requests,native_stdout=native,
            probes=[label for label,_ in expected],host_matched=True,rejected_mismatched_station_arrival=True))
    print(len(expected),"wire probes; native and host replies matched; wrong receiving cell rejected")


if __name__=="__main__":
    main()
