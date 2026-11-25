"""Build and exercise a QNX aisle-graph admission controller bound to one factory survey."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import time

from gazebo_bridge.mixed_floor import compressed,write
from gazebo_bridge.mixed_floor_world import ROOT,read,sha
from runtime.check_scout_arm import PROOF
from runtime.scout_qnx import deploy
from runtime.takeover_qnx import live_target
from scripts.host import compiler
from scripts.provenance import source_sha256

SITE=ROOT/"sim/factory_square.json"
CPP=ROOT/"runtime/square_dispatch.cpp"
OUTPUT=ROOT/"results/endurance-v2/square-dispatch"
ROLES=("carrier","forklift","scout")
MAX_AGE=250


def require(ok,msg):
    if not ok:raise ValueError(msg)


def ident(value):
    require(isinstance(value,str) and re.fullmatch(r"[A-Za-z0-9_-]{1,64}",value), "Invalid route input ID")
    return '"'+value+'"'


def model(site):
    nodes=sorted(site["nodes"],key=lambda n:n["id"]);edges=sorted(site["edges"],key=lambda e:e["id"])
    destinations=sorted(site["stations"],key=lambda s:s["id"]);points={n["id"]:n["xy_m"] for n in nodes}
    require(1<len(nodes)<=128 and 1<=len(edges)<=256 and len(points)==len(nodes) and
            len({e["id"] for e in edges})==len(edges) and len({tuple(sorted((e["a"],e["b"]))) for e in edges})==len(edges)
            and len({s["id"] for s in destinations})==len(destinations), "Invalid or duplicate registered topology")
    for n in nodes:
        ident(n["id"]);require(len(n["xy_m"])==2 and all(math.isfinite(x) for x in n["xy_m"]),"Invalid XY coordinate")
    for k in ROLES:
        v=site["vehicles"][k];require(0<v["width_m"]<6 and 0<v["margin_m"]<1,"Invalid vehicle envelope")
    for e in edges:
        require(e["a"] in points and e["b"] in points and math.dist(points[e["a"]],points[e["b"]])>0
                and 0<e["width_m"]<=20 and e.get("gate") in (None,"shipping_gate"),"Invalid aisle geometry")
        ident(e["id"])
    for d in destinations:
        require(d["node"] in points and d["vehicles"] and set(d["vehicles"])<=set(ROLES),"Unregistered station")
        ident(d["id"])
    return nodes,edges,destinations


def header(file):
    site=read(file);nodes,edges,stations=model(site);index={n["id"]:i for i,n in enumerate(nodes)}
    points={n["id"]:n["xy_m"] for n in nodes};f=lambda x:format(float(x),".17g")
    out=[f'constexpr char site_digest[]="{sha(file)}";',f'constexpr int max_age_ms={MAX_AGE};',
         'constexpr double min_margin[3]={'+','.join(f(site["vehicles"][k]["margin_m"]) for k in ROLES)+'};',
         'constexpr Node nodes[]={']
    out.extend('{'+','.join([ident(n["id"]),*map(f,n["xy_m"])])+'},' for n in nodes);out+=['};','constexpr Edge edges[]={']
    for e in edges:
        clear=[(e["width_m"]-site["vehicles"][v]["width_m"])/2 for v in ROLES]
        args=[ident(e["id"]),str(index[e["a"]]),str(index[e["b"]]),f(math.dist(points[e["a"]],points[e["b"]])),
              '{'+','.join(map(f,clear))+'}','true' if e.get("gate") else 'false']
        out.append('{'+','.join(args)+'},')
    out+=['};','constexpr Destination destinations[]={']
    for s in stations:
        mask=sum(1<<i for i,k in enumerate(ROLES) if k in s["vehicles"])
        out.append('{'+','.join([ident(s["id"]),str(index[s["node"]]),str(mask)])+'},')
    return '\n'.join(out+['};','']).encode("ascii")


def build(native):
    out=ROOT/"build"/("square-dispatch-qnx" if native else "square-dispatch-host");out.mkdir(parents=True,exist_ok=True)
    h=out/"square_dispatch_model.inc";h.write_bytes(header(SITE))
    cc=shutil.which("q++") if native else compiler();require(cc,"Activate the corresponding C++17 toolchain")
    binary=out/("admission" if native else "admission.exe")
    args=(["-Vgcc_ntox86_64","-D_QNX_SOURCE"] if native else ["-static"])+["-std=c++17","-O2","-Wall","-Wextra",
          "-I"+out.relative_to(ROOT).as_posix(),CPP.relative_to(ROOT).as_posix(),"-o",binary.relative_to(ROOT).as_posix()]
    subprocess.run([str(cc),*args],cwd=ROOT,check=True)
    write(out/"build.json",dict(schema="loadwise-square-dispatch-build/1",target="gcc_ntox86_64" if native else "host",
          elf_sha256=sha(binary),site_sha256=sha(SITE),table_sha256=sha(h),source_sha256_lf=source_sha256(CPP),flags=args,
          compiler=subprocess.check_output([str(cc),"--version"],text=True).splitlines()[0]))


def requests(site):
    design=read(ROOT/"gazebo_bridge/square_dispatch_cases.json")
    stations={s["id"]:s["node"] for s in site["stations"]}
    cases=[]
    for vehicle in ROLES:
        for origin in stations:
            for destination in stations:
                if origin==destination:continue
                for door_open in (True,False):
                    state="open" if door_open else "closed"
                    cases.append(dict(case=f"{vehicle}-{origin}-{destination}-{state}",vehicle=vehicle,
                                      origin_station=origin,destination=destination,door_open=door_open,
                                      input_age_ms=0,closed_edges=[]))
    cases.extend(design["extra"])
    for case in cases:case["origin"]=stations[case["origin_station"]]
    return dict(schema="loadwise-square-requests/1",input_scope=design["input_scope"],cases=cases)


def acquire(out,owner):
    native=owner is not None
    survey=SITE.read_bytes()
    site=json.loads(survey);nodes,edges,stations=model(site)
    digest=hashlib.sha256(survey).hexdigest()
    design=requests(site)
    folder=ROOT/"build"/("square-dispatch-qnx" if native else "square-dispatch-host")
    binary=folder/("admission" if native else "admission.exe");proof=read(folder/"build.json")
    require(proof["elf_sha256"]==sha(binary) and proof["site_sha256"]==digest and proof["source_sha256_lf"]==source_sha256(CPP)
            and proof["table_sha256"]==hashlib.sha256(header(SITE)).hexdigest(),"Mismatched survey, executable or route table")
    rid="square-dispatch-"+secrets.token_hex(8)
    receipt=dict(schema="loadwise-square-dispatch-native/1",run_id=rid,mode="QNX" if native else "HOST",
                 build=proof,site_sha256=digest,policy_max_age_ms=MAX_AGE)
    if native:
        target,_=live_target(owner,PROOF);exe,actual=deploy(target,binary,proof["elf_sha256"])
        cmd=lambda digest:target.ssh("exec "+exe+" "+rid+" "+digest)
        receipt.update(guest_identity=target.proof["guest_identity"],guest_elf_sha256=actual,target_proof_sha256=sha(PROOF))
    else:cmd=lambda d:[str(binary),rid,d]
    bad=subprocess.run(cmd("0"*64),input="",text=True,capture_output=True,timeout=15)
    require(bad.returncode==6 and not bad.stdout,"Different site accepted")
    receipt["wrong_world_exit"]=bad.returncode
    out.mkdir(parents=True,exist_ok=False);(out/"site.json").write_bytes(survey)
    write(out/"requests.json",design)
    ids=[e["id"] for e in edges];wire=[]
    with subprocess.Popen(cmd(digest),stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,encoding="ascii",bufsize=1) as proc:
        try:
            ready=proc.stdout.readline().strip();tokens=ready.split()
            require(len(tokens)==6 and tokens[:4]==["LWSQ1","READY",rid,digest], "Unregistered admission process")
            receipt.update(ready=ready,pid=int(tokens[4]),channel=int(tokens[5]));require(not native or int(tokens[4])>0,"Missing native PID")
            for seq,r in enumerate(design["cases"],1):
                require(all(k in ids for k in r["closed_edges"]), "Unknown closed aisle")
                mask="".join("1" if k in r["closed_edges"] else "0" for k in ids)
                req=f"LWSQ1 {rid} {digest} {seq} {r['vehicle']} {r['origin']} {r['destination']} {int(r['door_open'])} {r['input_age_ms']} {mask}"
                before=time.monotonic_ns();proc.stdin.write(req+"\n");proc.stdin.flush();reply=proc.stdout.readline().strip();after=time.monotonic_ns()
                require(reply.split()[:4]==["LWSQ1","C",rid,str(seq)],"No matching admission reply")
                wire.append(dict(case=r["case"],request=req,command=reply,host_send_ns=before,host_recv_ns=after))
            proc.stdin.close();ending=proc.stdout.readline().strip();code=proc.wait(timeout=10)
            require(ending==f"LWSQ1 END {rid} {len(wire)}" and code==0,"Incomplete route-admission session")
            receipt.update(end=ending,exit_code=code)
        finally:
            if proc.poll() is None:proc.terminate()
    # Replay the valid first input followed by a duplicate or an altered per-line site hash.
    rejected={}
    first=wire[0]["request"]
    for name,stream,n in (("duplicate",first+"\n"+first,1),("stale-survey",first.replace(digest,"1"*64),0)):
        p=subprocess.run(cmd(digest),input=stream+"\n",text=True,capture_output=True,timeout=15)
        require(p.returncode!=0 and sum(l.startswith("LWSQ1 C ") for l in p.stdout.splitlines())==n,"Corrupt input accepted")
        rejected[name]=dict(input=stream,output=p.stdout.splitlines(),exit=p.returncode)
    require(sha(SITE)==sha(out/"site.json")==digest,"Survey changed while acquiring")
    compressed(out/"wire.json.gz",wire)
    receipt.update(rejected_probes=rejected,files={k:sha(out/k) for k in ("requests.json","wire.json.gz","site.json")},
                   sample_count=len(wire),source_sha256_lf={k:source_sha256(ROOT/k) for k in
                   ("runtime/square_dispatch.cpp","runtime/square_dispatch.py","gazebo_bridge/square_dispatch_cases.json")})
    write(out/("native.json" if native else "host.json"),receipt)
    print(rid,receipt["mode"],len(wire),"recorded decisions")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--build",action="store_true");p.add_argument("--qnx",action="store_true")
    p.add_argument("--out",type=Path);p.add_argument("--owner-config",type=Path)
    a=p.parse_args()
    if a.build:build(a.qnx)
    elif a.out:acquire(a.out,a.owner_config)
    else:p.error("Select --build or --out <fresh folder>")
