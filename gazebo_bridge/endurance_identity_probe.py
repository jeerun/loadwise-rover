"""Exercise the actual QNX UDP service using correct and stale model digests in an isolated session."""
import argparse
import json
from pathlib import Path
import secrets
import socket
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from gazebo_bridge.endurance_campaign import native_target
from gazebo_bridge.native_campaign import Service, ensure, write_json
from runtime.takeover_qnx import safe_error
from runtime.target_proof import sha, utc
from sim.endurance import MODEL_ID, model_sha256


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--owner-config",type=Path,required=True)
    ap.add_argument("--deployment",type=Path,required=True)
    ap.add_argument("--proof",type=Path,default=ROOT/"results/native-recheck-20261124/proof02/proof.json")
    ap.add_argument("--out",type=Path,required=True)
    ap.add_argument("--stale-deployment",type=Path,help="Receipt for a previous calibration with the same model and profile names")
    args=ap.parse_args()
    ensure(not args.out.exists(),"Choose a new identity-probe receipt")
    target,build=native_target(args)
    target.verify()
    rid="identity-"+secrets.token_hex(6)
    service=Service(target,rid,"adaptive")
    records=[]
    origin=time.monotonic()
    digest=model_sha256()
    wrong="0"*64 if digest!="0"*64 else "1"*64
    if args.stale_deployment:
        old=json.loads(args.stale_deployment.read_bytes())
        ensure(old["model_id"]==MODEL_ID and old["model_sha256"]!=digest,"Require a genuinely different older calibration")
        wrong=old["model_sha256"]
    receipt=dict(schema="loadwise-endurance-identity-probe/1",status="in_progress",utc=utc(),run_id=rid,
                 model_id=MODEL_ID,model_sha256=digest,guest_identity=build["guest_identity"],
                 deployment_sha256=sha(args.deployment),method="Native UDP commissioning fixture; no physical actuation",packets=records)
    receipt["rejected_model_sha256"]=wrong
    try:
        service.ready_state()
        receipt.update(ready=service.ready,governor_pid=service.pid,receiver_pid=service.receiver)
        with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as udp:
            udp.connect((target.guest,service.port))
            def send(msg):
                udp.send(msg.encode("ascii"))
                records.append(dict(direction="tx",elapsed_s=time.monotonic()-origin,data=msg))
            def read(timeout):
                udp.settimeout(timeout)
                try:
                    message=udp.recv(512).decode("ascii")
                except socket.timeout:
                    return []
                records.append(dict(direction="rx",elapsed_s=time.monotonic()-origin,data=message))
                return message.split()
            send(f"LW3 H {rid} adaptive {MODEL_ID} {wrong}")
            ensure(not read(.25),"Service paired on stale hash")
            send(f"LW3 H {rid} adaptive {MODEL_ID} {digest}")
            def probe():
                until=time.monotonic()+1.2
                while time.monotonic()<until:
                    fields=read(.10)
                    if fields[:3]==["LW3","P",rid]:
                        return fields[3]
                raise ValueError("No live native probe")
            witnesses=[]
            for seq,(token,generation,reason) in enumerate([(wrong,1,"INVALID"),(digest,1,"REARM"),
                                                           (digest,2,"REARM"),(digest,2,"TURN")],1):
                send(f"LW3 S {rid} {seq} {seq} {probe()} 100 100 0 0 1 {generation} low_centered 1 .8 4 3.15 .8 0 1 1 0 {MODEL_ID} {token}")
                until=time.monotonic()+1.2
                while time.monotonic()<until:
                    fields=read(.10)
                    if fields[:3]==["LW3","C",rid] and fields[4]==str(seq):
                        ensure(len(fields)==19 and fields[17:]==[MODEL_ID,digest] and fields[9]==reason,
                               "Wrong native identity or reason during model recovery")
                        ensure((float(fields[8])>0)==(reason=="TURN"),"Improper native motion authorization")
                        witnesses.append(dict(source_seq=seq,generation=generation,reason=reason,target_mps=float(fields[8])))
                        break
                else:
                    raise ValueError("No matching source command")
            receipt["witnesses"]=witnesses
        service.confirm()
        receipt.update(status="passed",exit_line=service.exit_line)
        print(rid,"native identity and deliberate rearm verified")
    finally:
        service.close()
        receipt["service_output"]=service.lines
        write_json(args.out,receipt)


if __name__=="__main__":
    try:
        main()
    except Exception as exc:
        sys.exit(safe_error(exc))
