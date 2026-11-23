"""Create an offline paired replay of the four torque-driven downhill recordings."""
import argparse
import base64
import csv
import gzip
import itertools
import json
import math
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.evidence_compare import check_record
from gazebo_bridge.check_forklift import body, world
from operator_ui.export_forklift import check, read_json
from operator_ui.export_leveling import geometry
from operator_ui.export_terrain import digest, floor_edges
from operator_ui.target_records import proof_files
from runtime.check_axle import verify as verify_axle
from scripts.provenance import source_sha256

STUDIES = {"original":ROOT/"results/leveling-drive", "revised":ROOT/"results/leveling-drive-approach"}
STATIC = ROOT/"operator_ui/static"
WHEELS = ("fl","fr","rl","rr")
LINKS = ("deck","front_axle","rear_axle",*("wheel_"+w for w in WHEELS))


def section(pose, points):
    """Orthographically project actual link points into world X/Z at 10 micrometre resolution."""
    return [[round(p[0],5),round(p[2],5)] for p in world(pose,points)]


def outline(pts):
    ordered = sorted(set(tuple(p) for p in pts))
    def half(seq):
        chain = []
        for x,y in seq:
            while len(chain)>1:
                (p,q),(u,v) = chain[-2:]
                if (u-p)*(y-q) > (v-q)*(x-p):
                    break
                chain.pop()
            chain.append((x,y))
        return chain[:-1]
    return half(ordered)+half(reversed(ordered))


def grade_rms(frames, grid):
    """First outgoing crossings with linear angular interpolation on the declared station grid."""
    stations = [grid[0]+i*grid[2] for i in range(round((grid[1]-grid[0])/grid[2])+1)]
    values = []
    for x in stations:
        pair = next(((a,b) for a,b in zip(frames,frames[1:]) if a[1][0] <= x <= b[1][0] and a[1][0]<b[1][0]),None)
        if pair is None:
            return None
        a,b = pair
        fraction = (x-a[1][0])/(b[1][0]-a[1][0])
        values.append(a[2]+fraction*(b[2]-a[2]))
    return math.sqrt(sum(v*v for v in values)/len(values))


def trial(folder, plan, bench, key=None):
    key = key or folder.name
    mode, step = key.split("-")
    mission = read_json(folder/"mission.json")
    hashes = {p:digest(folder/p) for p in ("mission.json","world.sdf","trace.csv","poses.json.gz")}
    check(mission["mode"]==mode and mission["step_s"]==int(step[:-2])*.001 and
          mission["plan_sha256"]==digest(STUDIES["original"]/"plan.json") and
          mission["mechanism_plan_sha256"]==plan["mechanism_plan_sha256"] and
          all(mission["artifact_sha256"][n]==hashes[n] for n in ("world.sdf","trace.csv","poses.json.gz")),
          "Trial, plan and artifacts differ")
    if folder.parent==STUDIES["revised"]:
        check(mission["approach"]=="distance" and mission["approach_plan_sha256"]==digest(folder.parent/"plan.json")
              and hashes["world.sdf"]==digest(STUDIES["original"]/key/"world.sdf"), "Revised world or approach plan differs")
    geom = ET.parse(folder/"world.sdf")
    rover = geom.find(".//model[@name='rover']")
    check(all(j.findtext("parent")!="world" for j in rover.findall("joint")), "Vehicle must be free in the world")
    shapes = geometry(folder/"world.sdf",mode,LINKS)
    panels = floor_edges(geom)
    check([p["name"] for p in panels]==["upper_plateau","descent","lower_plateau"], "Unexpected road solids")
    route = plan["route"]
    lo,hi = [route[n] for n in ("entry_x_m","exit_x_m")]
    expect = [[lo,route["upper_z_m"]],[hi,route["lower_z_m"]]]
    check(all(math.dist(a,b)<2e-6 for a,b in zip(panels[1]["corners"][1:3],expect)), "Different ramp section")
    shapes.sort(key=lambda s: (0 if s["link"]=="deck" else 1 if s["link"].endswith("axle") else
                               2 if s["link"].endswith("l") else 3))
    solids = []
    for shape in shapes:
        idx = LINKS.index(shape["link"])
        center = shape["pos"]
        if "radius" in shape:
            radius = shape["radius"]
            mark = [center[0]+radius*.72,*center[1:]]
            solids.append((idx,[center,mark],False))
        else:
            pts = [tuple(c+sgn*d/2 for c,d,sgn in zip(center,shape["size"],sign)) for sign in itertools.product((-1,1),repeat=3)]
            solids.append((idx,pts,True))
    with gzip.open(folder/"poses.json.gz","rt",encoding="utf-8") as f:
        poses = json.load(f)
    with (folder/"trace.csv").open(encoding="utf-8",newline="") as f:
        rows = list(csv.DictReader(f))
    check(poses["run_id"]==mission["run_id"] and tuple(poses["link_order"])==LINKS and
          len(rows)==mission["samples"], "Unexpected rolling pose journal")
    frames = []
    for i,(r,f) in enumerate(zip(rows,poses["frames"],strict=True),1):
        t = float(r["time_s"])
        ps = f["poses"]
        deck = ps[0]
        check(len(ps)==len(LINKS) and all(len(p)==7 and all(map(math.isfinite,p)) and
              abs(sum(x*x for x in p[3:])-1)<1e-7 for p in ps), "Invalid rolling body poses")
        qx,qy,qz,qw = deck[3:]
        pitch = math.degrees(math.asin(max(-1.,min(1.,2*(qw*qy-qz*qx)))))
        check(f["time_s"]==t and math.isclose(t,i*route["control_period_s"]) and
              deck[:3]==[float(r["deck_"+axis+"_m"]) for axis in "xyz"] and
              abs(pitch-float(r["deck_pitch_deg"]))<1e-7, "Deck pose and trace differ")
        drawn = []
        for j,points,is_box in solids:
            projected = section(ps[j],points)
            drawn.append(outline(projected) if is_box else projected)
        mounts = section(deck,[(sign*bench["wheelbase_m"]/2,0,0) for sign in (1,-1)])
        axles = []
        for k,side in enumerate(("front","rear")):
            q, target, force = (float(r[side+"_"+s]) for s in ("q_m","target_m","force_n"))
            z = body(deck,[ps[k+1][:3]])[0][2]
            check(abs(q+z+bench["neutral_axle_to_deck_m"])<1e-7 and abs(force)<=bench["strut_force_limit_n"]+1e-6,
                  "Incorrect measured axle stroke or effort")
            axles.append([q,target,force,mounts[k],section(ps[k+1],[(0,0,0)])[0]])
        torques = [float(r[w+"_torque_nm"]) for w in WHEELS]
        check(all(abs(v)<=plan["common_drive"]["wheel_torque_limit_nm"]+1e-7 for v in torques), "Wheel effort exceeds configured limit")
        frames.append([t,deck[:3],pitch,float(r["speed_mps"]),*axles,torques,drawn])
    return dict(run_id=mission["run_id"],outcome=mission["outcome"],terminal_time_s=mission["terminal"]["time_s"],
                terminal_x_m=mission["terminal"]["deck_x_m"],digests=hashes,shapes=shapes,road=panels,
                rms_deg=grade_rms(frames,plan["acceptance"]["grade_grid_from_to_increment_m"]),
                peak_abs_deg=max(abs(f[2]) for f in frames),frames=frames)


def native_trial(folder, plan, bench, key, revised):
    verify_axle(folder)
    record=trial(folder/"motion",plan,bench,key)
    receipt=read_json(folder/"native.json")
    mission=read_json(folder/"motion/mission.json")
    check(receipt["schema"]=="loadwise-axle-native/1" and receipt["actuator_delay_samples"]==4
          and receipt["drive_control"]=="host torque and speed control"
          and receipt["adapter_lf_sha256"]==source_sha256(ROOT/"runtime/leveling_qnx.py")
          and mission["approach_plan_sha256"]==digest(STUDIES["revised"]/"plan.json")
          and record["digests"]["world.sdf"]==revised["digests"]["world.sdf"],"Wrong native mechanism or physical fixture")
    matching=next((path for path,sha,proof in proof_files(ROOT/"results") if sha==receipt["proof_sha256"]
                   and proof["guest_identity"]==receipt["guest_identity"]),None)
    check(matching is not None,"Guest identity has no matching QNX proof")
    with gzip.open(folder/"exchange.jsonl.gz","rt",encoding="ascii") as f:
        exchanges=[json.loads(line) for line in f]
    record["wire"]=[[line["request"],line["reply"]] for line in exchanges]
    record["native"]={k:receipt[k] for k in ("guest_identity","build","samples","guest_process","drive_control",
                       "actuator_delay_samples","downloaded_guest_elf_sha256","proof_sha256","adapter_lf_sha256")}
    record["native"].update(native_sha256=digest(folder/"native.json"),journal_sha256=digest(folder/"exchange.jsonl.gz"),
                            proof_path=matching.relative_to(ROOT).as_posix())
    return record


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check",action="store_true")
    parser.add_argument("--out",type=Path,default=ROOT/"submission/Downhill-Drive.html")
    args=parser.parse_args()
    bench_path=ROOT/"results/leveling-study/plan.json"
    bench=read_json(bench_path)["inputs"]
    studies={}
    plan=read_json(STUDIES["original"]/"plan.json")
    check(digest(bench_path)==plan["mechanism_plan_sha256"],"Mechanism plan differs")
    for key,folder in STUDIES.items():
        if key=="revised":
            check(read_json(folder/"plan.json")["base_plan_sha256"]==digest(STUDIES["original"]/"plan.json"),
                  "Stopping experiment refers to a different drive")
        runs={name:trial(folder/name,plan,bench) for name in plan["runs"]}
        studies[key]=dict(runs=runs,plan_sha256=digest(folder/"plan.json"),plan=plan)
    qnx={}
    for step,suffix in (("2ms",""),("1ms","-1ms")):
        key="active-"+step
        qnx[key]=native_trial(ROOT/("results/leveling-native"+suffix),plan,bench,key,studies["revised"]["runs"][key])
    studies["qnx"]=dict(runs=qnx,plan=plan,plan_sha256=studies["revised"]["plan_sha256"])
    data=dict(schema="loadwise-downhill-replay/1",studies=studies)
    template=(STATIC/"downhill.html").read_text(encoding="utf-8")
    for k,n in (("CSS","downhill.css"),("JS","downhill.js")):
        template=template.replace("{{"+k+"}}",(STATIC/n).read_text(encoding="utf-8"))
    before,after=template.split("{{DATA}}")
    payload=json.dumps(data,separators=(",",":"),allow_nan=False).encode()
    if args.check:
        saved=args.out.read_text(encoding="utf-8")
        check(saved.startswith(before) and saved.endswith(after), "Viewer template differs")
        got=gzip.decompress(base64.b64decode(saved[len(before):-len(after)],validate=True))
        check_record(json.loads(got), json.loads(payload))
    else:
        encoded=base64.b64encode(gzip.compress(payload,mtime=0)).decode()
        args.out.write_text(before+encoded+after,encoding="utf-8",newline="\n")
    print(f"{args.out.name}: {sum(len(s['runs']) for s in studies.values())} recorded drives, {digest(args.out)}")


if __name__=="__main__":
    main()
