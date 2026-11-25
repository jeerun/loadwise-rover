"""Acquire two independently loaded lift axes in one Gazebo/DART solver."""
import argparse
import csv
import os
from pathlib import Path
import secrets
import xml.etree.ElementTree as ET

from gazebo_bridge.mixed_floor import write, compressed
from gazebo_bridge.twin_forklift_world import ROOT, PLAN, BAYS, plan, sha, world
from runtime.twin_forklift import controller
from scripts.provenance import source_sha256

SOURCES=("gazebo_bridge/twin_forklift.py","gazebo_bridge/twin_forklift_world.py","runtime/twin_forklift.py",
         "runtime/twin_forklift.cpp","sim/forklift_world.py","sim/gazebo_world.py","sim/profiles.json",
         "gazebo_bridge/crossing_contacts.py","gazebo_bridge/forklift_trial.py","gazebo_bridge/check_forklift.py")


def acquire(out,step,offset,owner):
    rid="twin-fork-"+secrets.token_hex(8)
    os.environ["GZ_PARTITION"]=rid
    from gazebo_bridge.mission import gz
    from gazebo_bridge.forklift_trial import pose_vector, lowest_runner
    from gazebo_bridge.leveling_trial import joint_handle
    from gazebo_bridge.crossing_contacts import ContactRecorder
    from gazebo_bridge.check_forklift import body
    p=plan()
    out.mkdir(exist_ok=False,parents=True)
    sdf=world(step,offset)
    file=out/"world.sdf"
    file.write_bytes(sdf)
    tree=ET.fromstring(sdf).find("world")
    order={f"{name}_{bay}":[l.get("name") for l in tree.find(f"model[@name='{name}_{bay}']").findall("link")]
           for bay in BAYS for name in ("forklift","pallet")}
    fixture=gz.TestFixture(str(file.resolve()))
    contacts=ContactRecorder()
    links,axes,forces={}, {}, {bay:0. for bay in BAYS}
    journal,frames,rows,applied,issues=[],[],[],[],[]
    stride=round(p["control_s"]/step)
    with controller(owner,rid,sha(sdf)) as (session,identity):
        def update(info,ecm):
            if issues:return
            try:
                n=int(info.iterations)-1
                if not links:
                    scene=gz.World(gz.world_entity(ecm))
                    for name,labels in order.items():
                        m=gz.Model(scene.model_by_name(ecm,name))
                        links[name]=[gz.Link(m.link_by_name(ecm,link)) for link in labels]
                        if name.startswith("forklift_"):
                            axes[name[-1]]=joint_handle(m,"lift",ecm)
                if n==0:return
                if n%stride==0:
                    t=n*step
                    seq=n//stride
                    poses={name:[pose_vector(l,ecm) for l in group] for name,group in links.items()}
                    values=[]
                    row=dict(seq=seq,time_s=t)
                    for k in BAYS:
                        machine=f"forklift_{k}"
                        base=poses[machine][order[machine].index("base")]
                        load=poses["pallet_"+k][0]
                        dx,dy,_=body(base,[load[:3]])[0]
                        q=axes[k].position(ecm)[0]
                        dq=axes[k].velocity(ecm)[0]
                        values.extend((q,dq,dx,dy))
                        row.update({k+"_q_m":q,k+"_dq_mps":dq,k+"_bottom_m":lowest_runner(load)})
                    request=" ".join(["LWTWIN1",rid,sha_world,str(seq),*[format(v,".17g") for v in [t,*values]]])
                    reply,elapsed=session.send(request)
                    v=reply.split()
                    if len(v)!=10 or v[:4]!=["LWTWIN1","C",rid,str(seq)]:
                        raise ValueError("Invalid two-axis decision: "+reply)
                    for i,k in enumerate(BAYS):
                        reason,target,force=v[4+i*3:7+i*3]
                        forces[k]=float(force)
                        if reason not in ("ALIGNED","OFFSET_HOLD") or not -750<=forces[k]<=750:
                            raise ValueError("Ineligible mast command")
                        row.update({k+"_target_m":float(target),k+"_force_n":forces[k],k+"_reason":reason})
                    rows.append(row);frames.append(dict(seq=seq,time_s=t,poses=poses))
                    journal.append(dict(seq=seq,request=request,command=reply,host_roundtrip_ns=elapsed))
                for k in BAYS:axes[k].set_force(ecm,[forces[k]])
                applied.append([n,n//stride,forces["a"],forces["b"]])
            except Exception as exc:
                issues.append(exc)
        sha_world=sha(sdf)
        fixture.on_pre_update(update)
        fixture.finalize()
        ok=fixture.server().run(True,round(p["duration_s"]/step)+1,False)
        if issues:raise issues[0]
        if not ok:raise RuntimeError("Gazebo stopped early")
    records=contacts.finish(out)
    (out/"contacts.json").unlink()  # raw solver messages are retained and independently decoded
    with (out/"trace.csv").open("x",newline="",encoding="utf8") as f:
        writer=csv.DictWriter(f,fieldnames=rows[0],lineterminator="\n")
        writer.writeheader();writer.writerows(rows)
    compressed(out/"poses.json.gz",dict(run_id=rid,frame="world xyz metres, quaternion xyzw",link_order=order,frames=frames))
    compressed(out/"wire.json.gz",journal)
    compressed(out/"actuation.json.gz",dict(columns=["iteration","source_seq","a_force_n","b_force_n"],rows=applied))
    write(out/("native.json" if owner else "controller.json"),identity)
    files={f.name:sha(f.read_bytes()) for f in out.iterdir() if f.is_file()}
    write(out/"trial.json",dict(schema="loadwise-twin-forklift/1",run_id=rid,step_s=step,
        mode="QNX" if owner else "HOST",case="offset-b" if offset else "aligned",engine="Gazebo Sim 8 / DART",
        samples=len(frames),physics_steps=len(applied),contact_packets=records["message_count"],files=files,
        plan_sha256=sha(PLAN.read_bytes()),source_sha256_lf={k:source_sha256(ROOT/k) for k in SOURCES}))
    print(rid, len(frames),"paired commands;",records["message_count"],"solver contact messages",flush=True)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out",type=Path,required=True)
    cli.add_argument("--step",type=float,choices=[.001,.002],default=.001)
    cli.add_argument("--offset-b",action="store_true")
    cli.add_argument("--owner-config",type=Path)
    a=cli.parse_args()
    acquire(a.out,a.step,a.offset_b,a.owner_config)
