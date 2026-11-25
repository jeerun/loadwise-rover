"""Commission the transfer wire contract using synthetic observations in fresh processes."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET

from runtime.build_shoulder_transfer import ROOT,binary,folder,registration
from runtime.check_scout_arm import PROOF
from runtime.scout_qnx import deploy
from runtime.shoulder_transfer_qnx import FIELDS,OBS,parse,sample,write_json
from runtime.takeover_qnx import live_target
from runtime.target_proof import sha
from sim.shoulder_transfer import world_sdf


def parity(actual,expected,run,reg):
    # Decimal conversion can round a final ULP differently in the two C++ runtimes.
    # Publish strict numerical tolerances and compare each command and discrete decision.
    tolerance={k:(1e-12 if k=="wheel_torque_nm" else 1e-14) for k in FIELDS}
    maxima=dict.fromkeys(FIELDS,0.)
    for tick,(out,prior) in enumerate(zip(actual,expected,strict=True),1):
        a,b=parse(out,run,tick,reg),parse(prior,run,tick,reg)
        if [a[k] for k in ("phase","reason")]!=[b[k] for k in ("phase","reason")]:
            raise ValueError("Replayed decision changed at sample "+str(tick))
        for k in FIELDS:
            maxima[k]=max(maxima[k],abs(a[k]-b[k]))
            if maxima[k]>tolerance[k]:
                raise ValueError("Replayed "+k+" exceeds tolerance at sample "+str(tick))
    return dict(all_decisions_match=True,commands=len(actual),text_identical=sum(a==b for a,b in zip(actual,expected)),
                max_abs_error=maxima,absolute_tolerances=tolerance)


def run_fixtures(call):
    reg=registration()
    identity=[reg[k] for k in ("model","world_sha256","plan_sha256")]
    token="transfer-wire-fixture"
    def line(tick,**changes):
        state=dict.fromkeys(OBS,0.)
        state.update(tick=tick,time_s=tick*.01,case_x_m=-.515,case_clearance_m=.22 if 750<=tick<1500 else 0.)
        state.update(changes)
        return sample(token,state)
    def transcript(lines,*,exit_code):
        p=call([*identity,"serve",token],("\n".join(lines)+"\n").encode())
        replies=p.stdout.decode("ascii").splitlines()
        if p.returncode!=exit_code or not replies or not replies[0].startswith("LWXFER1 READY "+token+" "):
            raise ValueError("Unexpected fixture exit or greeting")
        return replies[1:]
    def rejected(name,lines,replies):
        wire=transcript(lines,exit_code=7)
        if len(wire)!=replies:
            raise ValueError("Invalid input authorized motion in "+name)
        return dict(exit=7,replies_before_rejection=replies)
    invalid={}
    for name,last in {
        "old_session":line(2).replace(token,"another-session"),
        "wrong_version":line(2).replace("LWXFER1","LWXFER0"),"duplicate":line(1),
        "wrong_time":line(2,time_s=.1),"unbounded_speed":line(2,axle_speed_mps=11),
        "not_finite":line(2).rsplit(" ",1)[0]+" nan","extra_field":line(2)+" trailing",
        "oversize":"x"*1024,
    }.items():
        invalid[name]=rejected(name,[line(1),last],1)
    invalid["reordered"]=rejected("reordered",[line(1),line(2),line(1)],2)
    for index,key in enumerate(("model","world","plan")):
        args=list(identity)
        args[index]="unknown" if index==0 else "0"*64
        proc=call([*args,"serve",token],b"")
        if proc.returncode!=6 or proc.stdout:
            raise ValueError("Unregistered "+key+" accepted")
        invalid["wrong_"+key]=dict(exit=6,replies_before_rejection=0)
    # Same external dimensions, another load. Scale all inertia components with mass.
    plant=ET.fromstring(world_sdf(.001))
    body=plant.find("world/model[@name='specimen']/link/inertial")
    if float(body.findtext("mass"))!=1.:
        raise ValueError("Unexpected registered free specimen mass")
    body.find("mass").text="2.0"
    for element in body.find("inertia"):
        element.text=format(float(element.text)*2.,".17g")
    heavier=hashlib.sha256(ET.tostring(plant,encoding="utf-8",xml_declaration=True)).hexdigest()
    proc=call([identity[0],heavier,identity[2],"serve",token],b"")
    if proc.returncode!=6 or proc.stdout:
        raise ValueError("Unregistered 2 kg load accepted")
    invalid["two_kg_free_case"]=dict(challenged_world_sha256=heavier,exit=6,replies_before_rejection=0)
    routine=transcript([line(i) for i in range(1,2701)],exit_code=0)
    if len(routine)!=2700:
        raise ValueError("Incomplete 27-second synthetic sequence")
    commands=[parse(s,token,i,reg) for i,s in enumerate(routine,1)]
    sequence=list(dict.fromkeys(c["phase"] for c in commands))
    if sequence!=["ALIGN","CLAMP","RAISE","TRANSPORT","LOWER","RELEASE","WITHDRAW","COMPLETE"]:
        raise ValueError("Missing scheduled phase")
    tests={}
    for reason,i,change in [
        ("TILT",9,dict(pitch_rad=.24)),
        ("LOW_CLEARANCE",750,dict(case_clearance_m=.099)),
        ("RECEIVER_ALIGNMENT",1960,dict(case_x_m=-.2)),
        ("RECEIVER_HEIGHT",1960,dict(case_clearance_m=.014)),
    ]:
        wire=transcript([line(k,**(change if k==i else {})) for k in range(1,i+2)],exit_code=0)
        a,b=(parse(w,token,k,reg) for w,k in zip(wire[-2:],(i,i+1),strict=True))
        expected="RECEIVER_ALIGNMENT" if reason=="RECEIVER_HEIGHT" else reason
        if not (a["reason"]==b["reason"]==expected and a["phase"]==b["phase"]=="INTERLOCK"
                and a["axle_reference_velocity_mps"]==b["axle_reference_velocity_mps"]==0):
            raise ValueError("Protection or its latched state failed: "+reason)
        tests[reason]=dict(tick=i,observed_reason=expected,next_fresh_sample="INTERLOCK")
    return dict(synthetic_only=True,phases=sequence,accepted=len(commands),rejections=invalid,interlocks=tests),routine


def measured_replay(call,archive):
    reg=registration()
    record=json.loads((archive/"native.json").read_bytes())
    wire=archive/"exchange.jsonl.gz"
    if (record["mode"]!="qnx" or record["status"]!="completed" or record["submitted"]!=2700 or
            record["replies"]!=2700 or sha(wire)!=record["exchange_sha256"] or record["build"]["registration"]!=reg):
        raise ValueError("Expected an entire physical native nominal session")
    with gzip.open(wire,"rt",encoding="ascii") as stream:
        rows=[json.loads(line) for line in stream]
    payload="".join(r["request"]+"\n" for r in rows)
    proc=call([reg["model"],reg["world_sha256"],reg["plan_sha256"],"serve",record["run_id"]],payload.encode())
    replies=proc.stdout.decode().splitlines()[1:]
    if proc.returncode or len(replies)!=len(rows):
        raise ValueError("Incomplete measured-state replay")
    compared=parity(replies,[r["reply"] for r in rows],record["run_id"],reg)
    return dict(run_id=record["run_id"],states=len(rows),trace_sha256=sha(wire),
                source="results/shoulder-transfer/native/nominal/controller/exchange.jsonl.gz",
                parity_with_original=compared)


def check(owner,output,archive):
    def host(args,data):
        return subprocess.run([binary(folder(False),False),*args],input=data,capture_output=True,timeout=20)
    tests,host_wire=run_fixtures(host)
    result=dict(schema="loadwise-transfer-wire-fixtures/1",registration=registration(),host=tests)
    result["physical_observation_replay"]=measured_replay(host,archive)
    if owner:
        target,_=live_target(owner,PROOF)
        elf=binary(folder(True),True)
        native_build=json.loads((folder(True)/"transfer-build.json").read_bytes())
        if native_build["binary_sha256"]!=sha(elf):
            raise ValueError("QNX build receipt invalid")
        program,readback=deploy(target,elf,sha(elf))
        def native(args,data):
            return subprocess.run(target.ssh("exec "+program+" "+" ".join(args)),input=data,capture_output=True,timeout=30)
        actual,native_wire=run_fixtures(native)
        if result["host"]!=actual:
            raise ValueError("The QNX and host builds diverged on the same wire")
        result["native_physical_observation_replay"]=measured_replay(native,archive)
        result["synthetic_matched_pairs"]=parity(native_wire,host_wire,"transfer-wire-fixture",result["registration"])
        result.update(guest=native_build["target"],guest_identity=target.proof["guest_identity"],
                      guest_readback_sha256=readback,guest_proof_sha256=sha(PROOF),target_matches_host=True)
    if output:
        output.parent.mkdir(parents=True,exist_ok=True)
        write_json(output,result)
    return result


def verify_archive(reference,local,archive):
    proof=json.loads(PROOF.read_bytes())
    original=json.loads((archive/"native.json").read_bytes())
    if (reference["schema"]!=local["schema"] or not reference.get("target_matches_host") or
            reference["guest_identity"]!=proof["guest_identity"] or reference["guest_proof_sha256"]!=sha(PROOF) or
            reference["guest_readback_sha256"]!=original["downloaded_guest_elf_sha256"] or
            any(reference[k]!=local[k] for k in ("registration","host"))):
        raise ValueError("Fixture evidence is from a different model, service, target or plan")
    actual=local["physical_observation_replay"]
    for name in ("physical_observation_replay","native_physical_observation_replay"):
        if any(reference[name][k]!=actual[k] for k in ("run_id","states","trace_sha256","source")):
            raise ValueError("The measured-state replay refers to a different physical recording")
    bounds=actual["parity_with_original"]["absolute_tolerances"]
    comparisons=[reference[k]["parity_with_original"] for k in ("physical_observation_replay","native_physical_observation_replay")]
    for comparison in comparisons+[reference["synthetic_matched_pairs"]]:
        if (comparison["commands"]!=2700 or not comparison["all_decisions_match"] or
            not 0<=comparison["text_identical"]<=2700 or comparison["absolute_tolerances"]!=bounds or
            any(not 0<=comparison["max_abs_error"][k]<=v for k,v in bounds.items())):
            raise ValueError("Archived parity bounds were not satisfied")
    native=comparisons[1]
    if native["text_identical"]!=2700 or any(native["max_abs_error"].values()):
        raise ValueError("The preserved native replay lost byte-for-byte identity")


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--owner-config",type=Path)
    ap.add_argument("--out",type=Path)
    ap.add_argument("--check",type=Path,help="Compare the local portable replay to a preserved native fixture report")
    ap.add_argument("--archive",type=Path,default=ROOT/"results/shoulder-transfer/native/nominal/controller")
    args=ap.parse_args()
    result=check(args.owner_config,args.out,args.archive)
    if args.check:
        verify_archive(json.loads(args.check.read_bytes()),result,args.archive)
    print(json.dumps(result,indent=2))
