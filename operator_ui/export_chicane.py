"""Package real Gazebo chicane records, score checks and plan geometry for offline replay."""
import argparse
import base64
import csv
import gzip
import json
import math
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from operator_ui.export_terrain import digest
from operator_ui.export_forklift import check, read_json
from operator_ui.target_records import proof_files,suite_facts
from scripts.evidence_compare import check_record

DATA=ROOT/"results/chicane"
STATIC=ROOT/"operator_ui/static"
LINKS=["base","wheel_fl","wheel_fr","wheel_rl","wheel_rr"]


def geometry(folder,plan,case):
    tree=ET.parse(folder/"world.sdf").find("world")
    solids=[]
    for i,name in enumerate(LINKS):
        link=tree.find(f"model[@name='rover']/link[@name='{name}']")
        for col in link.findall("collision"):
            xyz=list(map(float,col.findtext("pose").split()))
            check(xyz[3:]==[0,0,0],"Vehicle primitive has an unhandled local rotation")
            solid=col.find("geometry")[0]
            part=dict(link=i,name=col.get("name"),center=xyz[:3])
            if solid.tag=="box":
                part["size"]=list(map(float,solid.findtext("size").split()))
            else:
                check(solid.tag=="sphere","Unexpected wheel geometry")
                part["radius"]=float(solid.findtext("radius"))
            solids.append(part)
    blocks=[]
    for obs in plan["obstacles"]:
        model=tree.find("model[@name='"+obs["name"]+"']")
        if not plan["cases"][case]["obstacles"]:
            check(model is None,"Open floor has a barrier")
            continue
        col=model.find("link/collision")
        p=list(map(float,col.findtext("pose").split()))
        s=list(map(float,col.findtext("geometry/box/size").split()))
        check(model.findtext("static")=="true" and p[:3]==obs["center_m"] and p[3:]==[0,0,0] and s==obs["size_m"],
              "Barrier differs from planned position or shape")
        blocks.append(obs)
    return solids,blocks


def record(folder,plan,case,step):
    m=read_json(folder/"mission.json")
    hashes={n:digest(folder/n) for n in m["artifact_sha256"]}
    check(hashes==m["artifact_sha256"] and m["plan_sha256"]==digest(DATA/"plan.json") and
          m["case"]==case and m["step_s"]==step and m["profile"]=="raised_centered","Run inputs or artifact hashes differ")
    hashes["mission.json"]=digest(folder/"mission.json")
    with gzip.open(folder/"poses.json.gz","rt",encoding="utf-8") as f:
        poses=json.load(f)
    with (folder/"trace.csv").open(encoding="utf-8",newline="") as f:
        rows=list(csv.DictReader(f))
    check(poses["run_id"]==m["run_id"] and poses["link_order"]==LINKS and m["samples"]==len(rows),"Unexpected motion journal")
    frames=[]
    for i,(r,p) in enumerate(zip(rows,poses["frames"],strict=True),1):
        t=float(r["time_s"])
        ps=p["poses"]
        check(t==p["time_s"] and math.isclose(t,i*plan["control"]["sample_s"]) and
              ps[0][:3]==[float(r[axis+"_m"]) for axis in "xyz"] and len(ps)==5 and
              all(len(v)==7 and all(map(math.isfinite,v)) and abs(sum(a*a for a in v[3:])-1)<1e-7 for v in ps),
              "Invalid world pose or simulation time")
        frames.append([t,ps,float(r["speed_mps"]),float(r["roll_deg"]),float(r["pitch_deg"]),
                       float(r["curvature_1pm"]),float(r["clearance_m"]) if r["clearance_m"] else None])
    for gate in plan["gates"]:
        crossing=next(((a,b) for a,b in zip(frames,frames[1:]) if a[1][0][0]<gate["x_m"]<=b[1][0][0]),None)
        hit=next((item for item in m["gate_hits"] if item["name"]==gate["name"]),None)
        if crossing is None:
            check(hit is None,"Unexpected gate crossing")
            continue
        a,b=crossing
        x=(gate["x_m"]-a[1][0][0])/(b[1][0][0]-a[1][0][0])
        gy=a[1][0][1]+x*(b[1][0][1]-a[1][0][1])
        check(hit is not None and abs(hit["time_s"]-(a[0]+x*(b[0]-a[0])))<1e-8 and
              abs(hit["y_m"]-gy)<1e-8 and hit["passed"]==(gate["min_y_m"]<=gy<=gate["max_y_m"]),
              "Measured gate record differs")
    contacts=read_json(folder/"contacts.json")
    names=set()
    first=None
    for contact in contacts["contacts"]:
        def ident(part):
            obj=contact[part]
            return contacts["entities"].get(str(obj["id"]),obj["name"])
        pair=sorted([ident("collision1"),ident("collision2")])
        if any(n.startswith("rover::") for n in pair) and any(n.startswith(("block_a::","block_b::")) for n in pair):
            names.add(" | ".join(pair));first=min(first,contact["sim_s"]) if first is not None else contact["sim_s"]
    check(names==set(m["contact_pairs"]) and first==m["events"]["contact_s"] and m["checks"]["no_contact"]==(not names),
          "Solver contacts differ from recorded outcome")
    required=plan["cases"][case]["required_gates"]
    check(m["checks"]["gates"]==all(any(hit["name"]==g and hit["passed"] for hit in m["gate_hits"]) for g in required) and
          m["checks"]["upright"]==(max(m["peak_roll_deg"],m["peak_pitch_deg"])<=plan["acceptance"]["max_abs_roll_pitch_deg"]) and
          m["passed"]==all(m["checks"].values()),"Score / acceptance mismatch")
    parts,barriers=geometry(folder,plan,case)
    return dict(run_id=m["run_id"],case=case,step_s=step,producer=m["producer"],frames=frames,parts=parts,barriers=barriers,
                events=m["events"],gates=m["gate_hits"],contacts=sorted(names),checks=m["checks"],outcome=m["outcome"],
                terminal=m["terminal_cause"],result="contact" if names else "clean" if m["passed"] else "incomplete",
                minimum_gap_m=m["min_clearance_m"],max_tilt_deg=max(m["peak_roll_deg"],m["peak_pitch_deg"]),
                digests=hashes,root=folder.relative_to(ROOT).as_posix())


def native_record(case,plan):
    folder=DATA/f"qnx-{case}-2ms";run=record(folder,plan,case,.002)
    rec=read_json(folder/"native-session/native.json")
    check(rec["status"]=="passed" and rec["schema"]=="loadwise-chicane-native/1" and rec["run_id"]==run["run_id"]
          and rec["case"]==case and rec["ssh_remote_exit"]==0 and run["digests"]==rec["physical_artifact_sha256"]
          and rec["interactions_sha256"]==digest(folder/"native-session/interactions.jsonl.gz"),
          "Native service, physical archive and exchange journal differ")
    with gzip.open(folder/"commands.json.gz","rt",encoding="ascii") as f:
        cmd=json.load(f)
    with gzip.open(folder/"native-session/interactions.jsonl.gz","rt",encoding="ascii") as f:
        wire=[json.loads(line) for line in f]
    check(cmd["run_id"]==run["run_id"] and len(wire)==rec["response_count"]==len(run["frames"])*2 and
          rec["command_audit"]["exact_matched_requests_and_replies"]==len(wire),"Native reply count differs")
    for i,(packet,actual) in enumerate(zip(cmd["records"],wire,strict=True)):
        check(actual["index"]==i and packet["tick"]==i//2 and packet["request"].split()[0]==("LWSTEER1" if i%2 else "LWROUTE1")
              and all(actual[k]==packet[k] for k in ("request","reply")),"Wrong applied native request or reply")
    check(any(h==rec["proof_sha256"] and proof["guest_identity"]==rec["guest_identity"] and
              suite_facts(proof,"route_governor")["binary_sha256"]==rec["route_governor_sha256"]
              for _,h,proof in proof_files(ROOT/"results")),"Guest or executed ELF differs")
    run["native"]=dict(guest=rec["guest_identity"],replies=len(wire),exchanges_sha256=rec["interactions_sha256"],
                       binary_sha256=rec["route_governor_sha256"],receipt_sha256=digest(folder/"native-session/native.json"))
    run["steering_replies"]=[wire[i]["reply"] for i in range(1,len(wire),2)]
    return run


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check",action="store_true");p.add_argument("--out",type=Path,default=ROOT/"submission/Chicane-Challenge.html")
    args=p.parse_args();plan=read_json(DATA/"plan.json")
    runs={case+"-"+str(ms)+"ms":record(DATA/"data"/(case+"-"+str(ms)+"ms"),plan,case,ms*.001)
          for case in plan["cases"] for ms in (2,1)}
    for case in ("early","late"):
        runs[case+"-qnx-2ms"]=native_record(case,plan)
    data=dict(schema="loadwise-chicane-challenge/1",runs=runs,plan=plan,plan_sha256=digest(DATA/"plan.json"))
    template=(STATIC/"chicane.html").read_text(encoding="utf-8")
    for k,e in (("CSS","css"),("JS","js")):
        template=template.replace("{{"+k+"}}",(STATIC/("chicane."+e)).read_text(encoding="utf-8"))
    a,b=template.split("{{DATA}}");blob=json.dumps(data,separators=(",",":"),allow_nan=False).encode()
    if args.check:
        saved=args.out.read_text(encoding="utf-8");check(saved.startswith(a) and saved.endswith(b),"Templates differ")
        check_record(json.loads(gzip.decompress(base64.b64decode(saved[len(a):-len(b)],validate=True))),json.loads(blob))
    else:
        args.out.write_text(a+base64.b64encode(gzip.compress(blob,mtime=0)).decode()+b,encoding="utf-8",newline="\n")
    print(f"{args.out.name}: {len(runs)} recordings, {digest(args.out)}")


if __name__=="__main__":
    main()
