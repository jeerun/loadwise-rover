"""Verify observed passing-bay motion, native permits and matched A/B results without Gazebo."""
import argparse
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET

from sim.endurance import SPEC, model_sha256

ROOT=Path(__file__).resolve().parents[1]


def require(test,message):
    if not test:
        raise ValueError(message)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def corners(pose):
    x,y,z,rx,ry,rz,rw=pose
    yaw=math.atan2(2*(rw*rz+rx*ry),1-2*(ry*ry+rz*rz))
    width=SPEC["contact_half_width_m"]+math.hypot(SPEC["wheel_radius_m"],SPEC["wheel_width_m"]/2)
    nose=next(p for p in SPEC["fixed_parts"] if p[0]=="crash_nose")
    tail=next(p for p in SPEC["fixed_parts"] if p[0]=="rear_crush")
    ends=tail[3][0]-tail[2][0]/2,nose[3][0]+nose[2][0]/2
    return [(x+math.cos(yaw)*l-math.sin(yaw)*w,y+math.sin(yaw)*l+math.cos(yaw)*w)
            for l in ends for w in (-width,width)]


def orient(a,b,c):
    return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])


def hull(vertices):
    def chain(pts):
        h=[]
        for v in pts:
            while len(h)>1 and orient(h[-2],h[-1],v)<=0:
                h.pop()
            h.append(v)
        return h[:-1]
    pts=sorted(set(vertices))
    return chain(pts)+chain(reversed(pts))


def separation(a,b):
    # Independently audit clearance from the origin to the boundary of the
    # convex configuration-space obstacle (Minkowski difference).
    h=hull([(x-u,y-v) for x,y in a for u,v in b])
    edges=list(zip(h,h[1:]+h[:1]))
    if all(orient(u,v,(0,0))>=0 for u,v in edges):
        return 0.
    distances=[]
    for (x,y),(u,v) in edges:
        dx,dy=u-x,v-y
        t=max(0.,min(1.,-(x*dx+y*dy)/(dx**2+dy**2)))
        distances.append(math.hypot(x+t*dx,y+t*dy))
    return min(distances)


def static_shapes(world):
    shapes=[]
    for m in ET.parse(world).findall("./world/model"):
        link=m.find("link[@name='barrier']/collision/geometry/box/size")
        if link is not None:
            x,y=map(float,m.findtext("pose").split()[:2])
            l,w=map(float,link.text.split()[:2])
            shapes.append([(x+i*l/2,y+j*w/2) for i in (-1,1) for j in (-1,1)])
    return shapes


def check_trial(folder,plan):
    trial=json.loads((folder/"trial.json").read_bytes())
    poses=json.loads(gzip.decompress((folder/"poses.json.gz").read_bytes()))
    require(trial["model_sha256"]==poses["model_sha256"]==model_sha256(),"Model fingerprint mismatch")
    require(poses["run_id"]==trial["run_id"],"Mixed sessions")
    for file,digest in trial["files"].items():
        require(sha(folder/file)==digest,"Evidence hash mismatch: "+file)
    with (folder/"trace.csv").open(encoding="utf8",newline="") as f:
        rows=list(csv.DictReader(f))
    require(len(rows)==len(poses["frames"])==trial["total_samples"],"Incomplete synchronized trace")
    walls=static_shapes(folder/"world.sdf")
    slow={l:[] for l in ("a","b")}
    dock={l:None for l in slow}
    nearest=(math.inf,None)
    nearest_static=math.inf
    for i,(r,p) in enumerate(zip(rows,poses["frames"])):
        require(int(r["seq"])==p["seq"]==i+1 and abs(float(r["time_s"])-i*plan["control_step_s"])<1e-7 and
                p["time_s"]==float(r["time_s"]),"Sequence/time join failed")
        polygons=[]
        for lab,d in (("a",1),("b",-1)):
            links=p["poses_"+lab]
            require(len(links)==9 and all(len(v)==7 and all(math.isfinite(n) for n in v) and
                    abs(sum(n*n for n in v[3:])-1)<1e-6 for v in links),"Nonphysical link transform")
            x,y=links[0][:2]
            require(max(abs(x-float(r[lab+"_x_m"])),abs(y-float(r[lab+"_y_m"])))<1e-7,"Pose differs from CSV")
            v=abs(float(r[lab+"_speed_mps"]))
            if abs(float(r["a_x_m"])-float(r["b_x_m"]))<=plan["encounter_center_separation_x_m"]:
                slow[lab].append(v)
            if dock[lab] is None and abs(x-d*5.2)<.085 and v<.055:
                require(abs(y)<.10,"Dock lateral error exceeds 100 mm")
                dock[lab]=p["time_s"]
            polygons.append(corners(links[0]))
        gap=separation(*polygons)
        wall_gap=min(separation(poly,w) for poly in polygons for w in walls)
        require(abs(gap-float(r["clearance_m"]))<3e-7 and
                abs(wall_gap-float(r["static_clearance_m"]))<3e-7,"Producer clearance disagrees with independent geometry")
        nearest=min(nearest,(gap,p["time_s"]))
        nearest_static=min(nearest_static,wall_gap)
    require(list(dock.values())==trial["dock_times_s"],"Dock detector disagrees with observed data")
    require(nearest[0]>=plan["minimum_measured_vehicle_clearance_m"] and
            nearest_static>=plan["minimum_measured_static_clearance_m"],"Physical clearance gate failed")
    mins={l:min(s) if s else None for l,s in slow.items()}
    since={l:sum(v<.06 for v in s)*plan["control_step_s"] for l,s in slow.items()}
    require(mins==trial["encounter_min_mps"] and since==trial["encounter_stopped_s"],"Encounter metrics disagree")
    if trial["blocked_bay"]:
        require(all(q is None for q in dock.values()) and all(v is None for v in mins.values()) and
                all(abs(float(rows[-1][l+"_speed_mps"]))<.06 and d*float(rows[-1][l+"_x_m"])<=-3.6
                    for l,d in (("a",1),("b",-1))),"Blocked entrance stopping gate failed")
    else:
        require(None not in dock.values(),"Incomplete delivery")
        require(all(v is not None and v>.45 for v in mins.values()) if trial["mode"]=="rolling"
                else max(since.values())>=.10,"Encounter speed gate failed")
    return dict(run_id=trial["run_id"],status="PASS",control=trial["control"],priority=trial["priority"],
                mode=trial["mode"],blocked=trial["blocked_bay"],samples=len(rows),makespan_s=trial["makespan_s"],
                min_clearance_m=nearest[0],closest_time_s=nearest[1],min_static_clearance_m=nearest_static,
                encounter_min_mps=mins,encounter_stopped_s=since,dock_times_s=dock,
                route_lengths_m=trial["route_lengths_m"],trial_sha256=sha(folder/"trial.json"),
                files=trial["files"])


def compare(directory):
    plan=json.loads((directory/"plan.json").read_bytes())
    reports={name:check_trial(directory/name,plan) for name in plan["trials"]}
    baseline,rolling=reports["hold-release"],reports["rolling-pass"]
    require(baseline["files"]["world.sdf"]==rolling["files"]["world.sdf"],"A/B initial worlds differ")
    require(reports["swapped-pass"]["priority"]!=rolling["priority"],"Missing reversed priority")
    fine=check_trial(directory/"rolling-fine",plan)
    repeated=dict(step_s=plan["repeat_step_s"],run_id=fine["run_id"],
                  min_clearance_difference_m=abs(rolling["min_clearance_m"]-fine["min_clearance_m"]),
                  makespan_difference_s=abs(rolling["makespan_s"]-fine["makespan_s"]),record=fine)
    require(json.loads((directory/"rolling-fine/trial.json").read_bytes())["step_s"]==plan["repeat_step_s"] and
            repeated["min_clearance_difference_m"]<=plan["repeat_max_measured_min_clearance_difference_m"] and
            repeated["makespan_difference_s"]<=plan["repeat_max_makespan_difference_s"],"Reduced timestep convergence failed")
    improvement=baseline["makespan_s"]-rolling["makespan_s"]
    return dict(schema="loadwise-passing-comparison/1",model_id="endurance-v2",model_sha256=model_sha256(),
                plan_sha256=sha(directory/"plan.json"),open_bay_world_sha256=rolling["files"]["world.sdf"],
                makespan_saved_s=round(improvement,6),makespan_reduction_percent=100*improvement/baseline["makespan_s"],
                records=reports,timestep_repeat=repeated)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dir",type=Path,default=ROOT/"results/endurance-v2/traffic")
    parser.add_argument("--write",action="store_true")
    args=parser.parse_args()
    result=compare(args.dir)
    path=args.dir/"comparison.json"
    if args.write:
        path.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n",encoding="utf8",newline="\n")
    else:
        require(json.loads(path.read_bytes())==result,"Published comparison is stale")
    print(json.dumps(result))
