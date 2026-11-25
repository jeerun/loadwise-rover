"""Audit the simultaneous three-machine recording, the free pallet and each decision owner."""
import argparse
import base64
from bisect import bisect_left,bisect_right
import csv
import gzip
import hashlib
import itertools
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET
from gazebo_bridge.crossing_contacts import decode
from gazebo_bridge.check_packing_passage import rotate,same_element
from gazebo_bridge.mixed_floor_world import MODELS,PLAN,ROOT,compose,read,sha
from gazebo_bridge.industrial_control import wheel_command
from gazebo_bridge.scout_shoulder_control import derive_plant
from sim.scout_shoulder_v2 import make_world
from sim.forklift_world import loaded_parameters
from sim.parameters import SPEC


def check(condition,message):
    if not condition:raise ValueError(message)


def near(a,b,tol=1e-7):
    return math.isclose(float(a),float(b),abs_tol=tol,rel_tol=0.)


def gzjson(path):
    return json.loads(gzip.decompress(path.read_bytes()))


def rotations(r,p,y):
    cr,sr=math.cos(r/2),math.sin(r/2)
    cp,sp=math.cos(p/2),math.sin(p/2)
    cy,sy=math.cos(y/2),math.sin(y/2)
    return (sr*cp*cy-cr*sp*sy,cr*sp*cy+sr*cp*sy,cr*cp*sy-sr*sp*cy,cr*cp*cy+sr*sp*sy)


def solids(link):
    result=[]
    for shape in link.findall("collision"):
        s=shape.find("geometry")[0]
        pose=list(map(float,shape.findtext("pose","0 0 0 0 0 0").split()))
        axes=[rotate(rotations(*pose[3:]),k) for k in ((1,0,0),(0,1,0),(0,0,1))]
        if s.tag=="box":size=tuple(float(v)/2 for v in s.findtext("size").split())
        elif s.tag=="sphere":size=(float(s.findtext("radius")),)
        elif s.tag=="cylinder":size=(float(s.findtext("radius")),float(s.findtext("length"))/2)
        else:raise ValueError("Unsupported physical shape "+s.tag)
        result.append((shape.get("name"),s.tag,pose[:3],axes,size))
    return result


def bounds(solid,link_pose):
    name,kind,local,axes,size=solid
    xyz=[a+b for a,b in zip(link_pose,rotate(link_pose[3:],local))]
    if kind=="sphere":half=size*3
    elif kind=="cylinder":
        axis=rotate(link_pose[3:],axes[2])
        half=[size[0]*math.sqrt(max(0.,1-v*v))+size[1]*abs(v) for v in axis]
    else:
        world=[rotate(link_pose[3:],v) for v in axes]
        half=[sum(size[j]*abs(world[j][i]) for j in range(3)) for i in range(3)]
    return tuple((v-h,v+h) for v,h in zip(xyz,half))


def union(shapes):
    return tuple((min(x[i][0] for x in shapes),max(x[i][1] for x in shapes)) for i in range(3))


def separation(a,b):
    return math.hypot(*(max(0.,a[i][0]-b[i][1],b[i][0]-a[i][1]) for i in (0,1)))


def contact_stamps(folder):
    pairs={}
    raw=gzjson(folder/"contact-packets.json.gz")
    for packet in raw:
        for hit in decode(base64.b64decode(packet,validate=True)):
            if hit["points"]:
                pair=tuple(sorted((hit["collision1"]["name"],hit["collision2"]["name"])))
                pairs.setdefault(pair,set()).add(round(hit["sim_s"],6))
    return {k:sorted(v) for k,v in pairs.items()},len(raw)


def source_evidence(folder,trial,seal):
    for name,digest in trial["sources_sha256_lf"].items():
        rel=Path(name)
        check(not rel.is_absolute() and ".." not in rel.parts and len(digest)==64
              and all(c in "0123456789abcdef" for c in digest),"Invalid source identifier")
        archived=folder/"sources"/(rel.stem+"-"+digest[:16]+".gz")
        if not archived.exists():
            check(seal,"Source snapshot missing: "+name)
            raw=(ROOT/rel).read_bytes().replace(b"\r\n",b"\n")
            check(hashlib.sha256(raw).hexdigest()==digest,"Cannot register changed captured source: "+name)
            archived.parent.mkdir(exist_ok=True)
            with archived.open("xb") as fp:fp.write(gzip.compress(raw,mtime=0))
        check(hashlib.sha256(gzip.decompress(archived.read_bytes())).hexdigest()==digest,"Recorded source hash mismatch")


def validate(folder,mutation=None):
    plan,trial=read(folder/"plan.json"),read(folder/"trial.json")
    check(plan==read(PLAN) and trial["schema"]=="loadwise-mixed-floor-trial/1","Registered trial or plan changed")
    actual=ET.parse(folder/"world.sdf").getroot()
    check(same_element(actual,ET.fromstring(compose(plan))),"Vehicle, payload, support or facility differs from the registered model")
    for name,digest in trial["files"].items():
        rel=Path(name)
        check(not rel.is_absolute() and ".." not in rel.parts and sha(folder/rel)==digest,"Registered bytes differ: "+name)
    world=actual.find("world")
    models={m.get("name"):m for m in world.findall("model")}
    dynamic={k for k,v in models.items() if v.findtext("static","false").lower() not in ("true","1")}
    check(dynamic==set(MODELS) and not world.findall("joint") and len(models["pallet"].findall("joint"))==0,
          "Vehicle or load fixed to ground/another model")
    masses={name:sum(float(l.findtext("inertial/mass")) for l in models[name].findall("link")) for name in MODELS}
    check(near(masses["pallet"],33.) and near(masses["carrier"],61.64),"Different factory load")
    recording=gzjson(folder/"poses.json.gz");control=gzjson(folder/"commands.json.gz")
    scout=gzjson(folder/"scout-control.json.gz");mission=read(folder/"mission.json")
    run=trial["run_id"]
    check(run==recording["run_id"]==scout["run_id"]==control["run_id"]==mission["run_id"],"Mixed run IDs")
    orders=recording["link_order"]
    check(orders=={k:[n.get("name") for n in models[k].findall("link")] for k in MODELS},"Incomplete articulated model list")
    mapped={k:[solids(l) for l in models[k].findall("link")] for k in MODELS}
    rows=list(csv.DictReader((folder/"trace.csv").open(encoding="utf8",newline="")))
    frames=recording["frames"];commands=control["records"];srows=scout["records"]
    dt=plan["control_period_s"];n=round(plan["horizon_s"]/dt)
    check(len(frames)==len(rows)==mission["samples"]==n and len(commands)==len(srows)==2*n,"Missing observations or decisions")
    native=trial["producer"]=="qnx-lockstep"
    if native:
        proof=read(ROOT/"results/native-recheck-20261124/proof02/proof.json")
        log=read(folder/"native-session/native.json");wire_path=folder/"native-session/interactions.jsonl.gz"
        check(log["run_id"]==run and log["status"]=="passed" and log["ssh_remote_exit"]==0 and
              log["guest_identity"]==proof["guest_identity"] and log["guest_identity"]["system"]=="QNX" and
              log["route_governor_sha256"]==proof["guest_roundtrip_sha256"]["route_governor"]==proof["local_bundle_sha256"]["route_governor"] and
              log["proof_sha256"]==sha(ROOT/"results/native-recheck-20261124/proof02/proof.json")
              and log["response_count"]==2*n and log["interactions_sha256"]==sha(wire_path),"Unproven native controller")
        check(all(sha(folder/k)==digest for k,digest in log["physical_artifact_sha256"].items()),"Native provenance detached from the plant")
        messages=[json.loads(line) for line in gzip.decompress(wire_path.read_bytes()).splitlines()]
        check(len(messages)==2*n and all(a["index"]==i and all(a[k]==b[k] for k in ("request","reply"))
              for i,(a,b) in enumerate(zip(messages,commands))),"Native reply disagrees with the applied capture")
    else:check(trial["producer"]=="host-reference","Unsupported authority")
    cfg=derive_plant(make_world(plan["step_s"])).config
    check(all(near(a,b) for a,b in zip(cfg,scout["config"],strict=True)),"Unregistered Scout gain or limit")
    for i,row in enumerate(srows):
        expect=wheel_command(cfg,row["axle_x_m"],row["axle_vx_mps"],row["pitch_rad"],row["pitch_rate_radps"],
                             xref=plan["spawn_xy_m"]["balance_scout"][0])
        check(near(row["time_s"],(i+1)*plan["scout_control_period_s"]) and
              all(near(row["efforts"][k],expect) for k in ("left_drive","right_drive")),"Unobserved Scout wheel command")
    pairs,count=contact_stamps(folder)
    check(count==mission["source_contact_packets"],"Different contact acquisition")
    key=lambda a,b:tuple(sorted((a,b)))
    tines={s:pairs.get(key("pallet::load::pallet_deck","rover::fork::tine_"+s),[]) for s in ("left","right")}
    wheels={s:pairs.get(key("ground::floor::ground","balance_scout::"+s+"::tire"),[]) for s in ("left","right")}
    if mutation=="drive-force":
        rows[35]["force_n"]=str(float(rows[35]["force_n"])+10.)
    elif mutation=="scout-wheel":
        rows[50]["scout_per_wheel_nm"]=str(float(rows[50]["scout_per_wheel_nm"])+1.)
    elif mutation=="floating-pallet":
        frames[-1]["poses"]["pallet"][0][2]+=.05
    elif mutation=="missing-tine-contact":
        tines["right"]=[]
    def witnessed(times,t):return bisect_right(times,round(t,6))>bisect_left(times,round(t-dt,6))
    params=loaded_parameters(plan["forklift_height"]);mass=params["mass_kg"]
    ab=["rover","carrier","balance_scout"]
    closest={a+"/"+b:math.inf for a,b in itertools.combinations(ab,2)}
    gap=parked=scout_drift=scout_pitch=hold_offset=mast_error=0.;held_z=math.inf;hold_count=0
    contact_count=dict(left=0,right=0);positive_wheels=dict(left=0,right=0)
    fixed=[]
    for k,m in models.items():
        if k in MODELS or k in ("ground","cable-protector","receiving-deck"):continue
        planar=[bounds(shape,(0.,0.,0.,0.,0.,0.,1.)) for link in m.findall("link") for shape in solids(link)]
        if planar:fixed.append(union(planar))
    layout=read(ROOT/plan["layout_source"]);fixture_gap=math.inf
    groups={s:orders[s].index("base" if s!="balance_scout" else "body") for s in ab}
    for i,(r,frame) in enumerate(zip(rows,frames)):
        t=frame["time_s"];P=frame["poses"]
        check(int(r["tick"])==i==frame["tick"] and near(t,r["time_s"]) and near(t,(i+1)*dt) and set(P)==set(MODELS),"Mixed sample clock")
        named={};ext={}
        for model in MODELS:
            named[model]={}
            for link,pipe,pose in zip(orders[model],mapped[model],P[model],strict=True):
                check(len(pose)==7 and all(math.isfinite(v) for v in pose) and near(sum(v*v for v in pose[3:]),1.,2e-6),"Invalid physical transform")
                for part in pipe:named[model][(link,part[0])]=bounds(part,pose)
            ext[model]=union(list(named[model].values()))
        # A single enclosing rectangle per machine is conservative even for angled tines.
        ext["rover"]=union([ext["rover"],ext["pallet"]])
        for a,b in itertools.combinations(ab,2):closest[a+"/"+b]=min(closest[a+"/"+b],separation(ext[a],ext[b]))
        for model in ab:
            fixture_gap=min(fixture_gap,*(separation(ext[model],obstacle) for obstacle in fixed))
            for (link,part),box in named[model].items():
                if part!="tire":continue
                check(all(box[1][1]<f["center_y_m"]-f["width_y_m"]/2 or box[1][0]>f["center_y_m"]+f["width_y_m"]/2
                          or box[0][1]<f["profile_xz_m"][0][0] or box[0][0]>f["profile_xz_m"][-1][0]
                          for f in layout["floor_features"]), "Tire is not on the registered level apron")
                gap=max(gap,abs(box[2][0]))
        base=P["rover"][groups["rover"]];cargo=P["pallet"][0]
        body=P["balance_scout"][groups["balance_scout"]];fork=P["rover"][orders["rover"].index("fork")]
        fork_q=sum((fork[j]-base[j])*v for j,v in enumerate(rotate(base[3:],(0.,0.,1.))))
        clearance=min(zone[2][0] for (l,k),zone in named["pallet"].items() if k.startswith("runner_"))
        c=P["carrier"][groups["carrier"]];sc=P["balance_scout"]
        ax=[sum(sc[orders["balance_scout"].index(s)][j] for s in ("left","right"))/2 for j in range(2)]
        parked=max(parked,math.dist(c[:2],plan["spawn_xy_m"]["carrier"]));scout_drift=max(scout_drift,math.dist(ax,plan["spawn_xy_m"]["balance_scout"]))
        qx,qy,qz,qw=body[3:];pitch=math.asin(max(-1.,min(1.,2*(qw*qy-qz*qx))))
        scout_pitch=max(scout_pitch,abs(math.degrees(pitch)))
        srow=srows[2*i+1]
        check(near(pitch,srow["pitch_rad"]) and near(ax[0],srow["axle_x_m"]) and near(srow["efforts"]["left_drive"],r["scout_per_wheel_nm"])
              and near(float(r["carrier_drive_nm"]),0.) and near(fork_q,r["fork_q_m"],1e-5) and near(clearance,r["pallet_lowest_m"]),
              "Measured plant, load or controller registration mismatch")
        source=i-4 # 80 ms delay at the registered 20 ms update.
        a,b=commands[2*i:2*i+2]
        check(a["tick"]==b["tick"]==i and a["request"].startswith("LWROUTE1 adaptive ") and b["request"].startswith("LWSTEER1 adaptive ")
              and near(a["request"].split()[2],r["forklift_speed_mps"]) and near(a["request"].split()[3],r["nominal_mps"])
              and near(a["request"].split()[4],plan["forklift_stop_line_x_m"]-base[0]) and int(r["steer_source_tick"])==i
              and near(b["reply"].split()[0],r["curvature_1pm"]) and r["steer_reason"]==b["reply"].split()[1],"Controller observation or steering mismatch")
        allowed,drive,brake,reason=(0.,0.,2.,"SETTLE") if source<0 else commands[2*source]["reply"].split()[:4]
        force=mass*max(-float(brake),min(float(drive),(float(allowed)-float(r["forward_mps"]))/.12))
        check(int(r["drive_source_tick"])==max(-1,source) and near(r["approved_mps"],allowed) and r["drive_reason"]==reason
              and near(r["force_n"],force) and near(r["per_wheel_drive_nm"],force*SPEC["wheel_radius_m"]/4),"Wheel effort did not implement approval")
        ref=float(r["mast_reference_m"]);dq=float(r["fork_dq_mps"])
        mast=max(-750.,min(750.,(6.+33*min(1.,max(0.,(ref-.019)/.026)))*9.80665+8500*(ref-float(r["fork_q_m"]))-550*dq))
        check(near(r["mast_force_n"],mast,2e-4),"Mast finite-force mismatch")
        for s in wheels:positive_wheels[s]+=witnessed(wheels[s],t)
        if plan["hold_window_s"][0]<=t<=plan["hold_window_s"][1]:
            held_z=min(held_z,clearance);mast_error=max(mast_error,abs(fork_q-.45));hold_count+=1
            hold_offset=max(hold_offset,math.dist(cargo[:2],plan["spawn_xy_m"]["pallet"]))
            for s in tines:contact_count[s]+=witnessed(tines[s],t)
    coverage={s:count/hold_count for s,count in contact_count.items()};L=plan["gates"]
    advance=P["rover"][groups["rover"]][0]-plan["spawn_xy_m"]["rover"][0]
    checks=dict(inserted=advance>=L["minimum_fork_truck_advance_m"],lifted=held_z>=L["minimum_held_runner_clearance_m"],
                mast=mast_error<=L["maximum_held_mast_error_m"],retained=hold_offset<=L["maximum_held_pallet_offset_m"],
                bilateral=min(coverage.values())>=L["minimum_hold_contact_fraction_per_tine"],
                balanced=scout_pitch<=L["maximum_scout_pitch_deg"] and scout_drift<=L["maximum_scout_axle_displacement_m"],
                parked=parked<=L["maximum_parked_carrier_displacement_m"],wheel_support=gap<=L["maximum_wheel_floor_gap_m"] and min(positive_wheels.values())>0,
                separated=min(closest.values())>=L["minimum_planar_machine_separation_m"] and fixture_gap>0.)
    check(all(checks.values()),"Physical gates: "+str(checks))
    return dict(schema="loadwise-mixed-floor-audit/1",status="PASS",run_id=run,producer=trial["producer"],trial_sha256=sha(folder/"trial.json"),
                gates=checks,physical_samples=n,world_poses=n*sum(map(len,orders.values())),native_decisions=2*n if native else 0,
                mass_kg={k:round(v,5) for k,v in masses.items()},scout_balance_samples=len(srows),solver_contact_packets=count,
                hold_samples=hold_count,hold_tine_contacts=contact_count,hold_tine_coverage=coverage,
                scout_tire_contact_windows=positive_wheels,actual_forklift_advance_m=round(advance,7),minimum_held_runner_height_m=round(held_z,7),
                held_free_pallet_max_xy_shift_m=round(hold_offset,7),peak_scout_pitch_deg=round(scout_pitch,7),
                peak_scout_axle_displacement_m=round(scout_drift,7),max_parked_carrier_drift_m=round(parked,7),
                maximum_absolute_wheel_elevation_error_m=round(gap,7),minimum_fixture_separation_m=round(fixture_gap,7),
                conservative_minimum_machine_xy_clearance_m={k:round(v,7) for k,v in closest.items()})


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--dir",type=Path,default=PLAN.parent)
    p.add_argument("--negative",action="store_true",help="Reject corrupted wheel effort, arm support, free-pallet pose and native actuation")
    options=p.add_mutually_exclusive_group();options.add_argument("--write",action="store_true");options.add_argument("--check",action="store_true")
    args=p.parse_args()
    source_evidence(args.dir,read(args.dir/"trial.json"),args.write)
    result=validate(args.dir);out=args.dir/"report.json"
    if args.write:out.write_text(json.dumps(result,indent=2)+"\n",encoding="utf8",newline="\n")
    if args.check:check(result==read(out),"Portable measurements differ from the archived audit")
    if args.negative:
        for mutation in ("drive-force","scout-wheel","floating-pallet","missing-tine-contact"):
            try:validate(args.dir,mutation)
            except ValueError:continue
            raise ValueError("Corrupted evidence accepted: "+mutation)
    print(json.dumps(result,indent=2))
