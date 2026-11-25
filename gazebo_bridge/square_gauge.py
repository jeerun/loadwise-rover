"""Pass two finite-force width gauges through the registered Scout service entrance."""
import argparse
import base64
import csv
import gzip
import json
import os
from pathlib import Path
import platform
import secrets
import subprocess
from sim.square_layout import ARCHIVE, INVENTORY, ROOT, SITE, digest, enclosure, read, require, world
from gazebo_bridge.crossing_contacts import decode

RULES = Path(__file__).with_name("square_gauge_criteria.json")


def run(folder, name):
    from gazebo_bridge.mission import gz
    from gazebo_bridge.leveling_trial import joint_handle
    from gazebo_bridge.crossing_contacts import ContactRecorder
    site, rules = read(SITE), read(RULES)
    width = rules["test_width_m"][name]
    folder.mkdir(parents=True,exist_ok=False)
    sdf = folder/"world.sdf"
    sdf.write_bytes(world(site,read(INVENTORY),width))
    runner = gz.TestFixture(str(sdf.resolve()))
    contacts = ContactRecorder()
    dt = rules["solver_step_s"]
    stride = round(rules["sample_interval_s"]/dt)
    joint, head = None, None
    records, failures = [], []
    def step(info,ecm):
        nonlocal joint,head
        if failures:
            return
        try:
            if joint is None:
                scene=gz.World(gz.world_entity(ecm))
                gauge=gz.Model(scene.model_by_name(ecm,"gauge"))
                head=gz.Link(gauge.link_by_name(ecm,"head"))
                joint=joint_handle(gauge,"travel",ecm)
            i=int(info.iterations)-1
            if not i or not joint.velocity(ecm):
                return
            q,v=joint.position(ecm)[0],joint.velocity(ecm)[0]
            force=max(-rules["max_push_n"],min(rules["max_push_n"],60*(rules["target_travel_m"]-q)-28*v))
            joint.set_force(ecm,[force])
            if i % stride == 0:
                p=head.world_pose(ecm).pos()
                records.append([i,round(i*dt,6),p.x(),p.y(),p.z(),q,v,force])
        except Exception as exc:
            failures.append(exc)
    runner.on_pre_update(step)
    runner.finalize()
    try:
        ok=runner.server().run(True,round(rules["duration_s"]/dt)+1,False)
        if failures:
            raise failures[0]
        require(ok,"Gazebo failed to advance")
    finally:
        contacts.finish(folder)
    with (folder/"trace.csv").open("w",newline="",encoding="utf8") as stream:
        writer=csv.writer(stream,lineterminator="\n")
        writer.writerow(["iteration","sim_s","x_m","y_m","z_m","travel_m","velocity_mps","push_n"])
        writer.writerows(records)
    git=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip()
    (folder/"trial.json").write_text(json.dumps(dict(schema="loadwise-square-gauge/1",case=name,
        mode="GAZEBO HOST",system=platform.system(),release=platform.release(),physics="Gazebo Harmonic / DART",
        revision=git,source_dirty=bool(subprocess.check_output(["git","status","--porcelain"],cwd=ROOT)),
        gauge_width_m=width,source_sha256_lf=source_hashes(),world_sha256=digest(sdf),site_sha256=digest(SITE),inventory_sha256=digest(INVENTORY),
        criteria_sha256=digest(RULES),trace_sha256=digest(folder/"trace.csv"),contact_sha256=digest(folder/"contact-packets.json.gz")),
        indent=2)+"\n",encoding="utf8",newline="\n")


def source_hashes():
    import hashlib
    files=["sim/square_layout.py","gazebo_bridge/square_gauge.py","gazebo_bridge/crossing_contacts.py"]
    return {f:hashlib.sha256((ROOT/f).read_bytes().replace(b"\r\n",b"\n")).hexdigest() for f in files}


def inspect(folder, name):
    rules,site=read(RULES),read(SITE)
    trial=read(folder/"trial.json")
    width=rules["test_width_m"][name]
    require(trial["case"]==name and trial["world_sha256"]==digest(folder/"world.sdf")
            and (folder/"world.sdf").read_bytes()==world(site,read(INVENTORY),width)
            and trial["criteria_sha256"]==digest(RULES) and trial["site_sha256"]==digest(SITE)
            and trial["inventory_sha256"]==digest(INVENTORY)
            and trial["trace_sha256"]==digest(folder/"trace.csv")
            and trial["contact_sha256"]==digest(folder/"contact-packets.json.gz"),"Gauge registration changed")
    with (folder/"trace.csv").open(encoding="utf8",newline="") as f:
        rows=[{k:float(v) for k,v in row.items()} for row in csv.DictReader(f)]
    require(len(rows)==round(rules["duration_s"]/rules["sample_interval_s"])
            and all(abs(r["sim_s"]-(i+1)*rules["sample_interval_s"])<1e-7 and abs(r["push_n"])<=rules["max_push_n"]
                    for i,r in enumerate(rows)), "Missing time sample or unbounded effort")
    portal=next(p for p in site["portals"] if p["id"]==rules["portal"])
    x,y=portal["xy_m"]
    require(all(abs(r["x_m"]-x)<.001 and abs(r["z_m"]-.42)<.001 for r in rows),"Gauge escaped the guide")
    with gzip.open(folder/"contact-packets.json.gz", "rt", encoding="ascii") as f:
        packets=json.load(f)
    hits=[h for p in packets for h in decode(base64.b64decode(p,validate=True)) if h["points"]]
    times={h["sim_s"] for h in hits}
    jambs={"site::works::"+key for key,pos,size in enclosure(site)
           if abs(pos[1]-y)<1e-8 and abs(pos[2]-size[2]/2)<1e-8 and
           abs(abs(pos[0]-x)-size[0]/2-portal["width_m"]/2)<1e-8}
    require(len(jambs)==2,"The two portal jambs must be identifiable in the imported world")
    witnesses=set()
    for hit in hits:
        pair={hit["collision1"]["name"],hit["collision2"]["name"]}
        require("gauge::head::gauge_face" in pair and bool(pair & jambs),"Unexpected contact pair")
        witnesses.update(pair & jambs)
    tail=[r for r in rows if r["sim_s"] >= rules["duration_s"]-.5]
    rear_past=min(r["y_m"]-.15-y for r in tail)
    front_past=max(r["y_m"]+.15-y for r in tail)
    if name=="narrow":
        require(rear_past>=rules[name]["last_0_5s_min_rear_beyond_wall_m"]
                and len(times)<=rules[name]["maximum_positive_contacts"],"Narrow gauge failed to pass the portal")
    else:
        require(front_past<=rules[name]["last_0_5s_max_front_past_wall_m"] and
                min(r["travel_m"] for r in tail)>=rules[name]["minimum_travel_m"] and
                len(times)>=rules[name]["minimum_contact_timestamps"] and
                witnesses==jambs and all(r["push_n"]>0 for r in tail),"Wide gauge did not stop against both jambs under positive effort")
    return dict(case=name,width_m=width,portal_width_m=portal["width_m"],samples=len(rows),
                final_travel_m=round(rows[-1]["travel_m"],6),terminal_rear_beyond_wall_m=round(rear_past,6),
                terminal_front_beyond_wall_m=round(front_past,6),contact_timestamps=len(times),
                jambs_in_contact=sorted(witnesses),first_contact_s=round(min(times),6) if times else None,trace_sha256=trial["trace_sha256"],
                packets_sha256=trial["contact_sha256"])


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--case",choices=("narrow","wide"))
    p.add_argument("--out",type=Path)
    p.add_argument("--check",action="store_true")
    args=p.parse_args()
    if args.case:
        if not args.out:
            p.error("Supply a new output folder")
        os.environ.setdefault("GZ_IP","127.0.0.1")
        os.environ["GZ_PARTITION"]="square-gauge-"+secrets.token_hex(5)
        run(args.out,args.case)
        print(json.dumps(inspect(args.out,args.case),indent=2))
    elif args.check:
        for name in ("narrow","wide"):
            print(json.dumps(inspect(ARCHIVE/name,name),indent=2))
    else:
        p.error("Choose --case/--out for Gazebo acquisition or --check for archive verification")
