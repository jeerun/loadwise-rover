"""Bundle observed 3-D ascent and descent on matched rigid-cargo vehicles."""
import argparse
import base64
import csv
import gzip
import json
import math
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gazebo_bridge.check_forklift import body
from operator_ui.export_downhill import LINKS, grade_rms
from operator_ui.export_forklift import check, read_json
from operator_ui.export_leveling import geometry
from operator_ui.export_terrain import digest, floor_edges
from operator_ui.target_records import proof_files
from runtime.check_axle import adapter_matches, verify as verify_axle
from scripts.evidence_compare import check_record

RESULTS = ROOT/"results"
STATIC = ROOT/"operator_ui/static"
HOST_DIR = {"ascent":"leveling-climb", "descent":"leveling-drive-approach"}
NATIVE_DIR = {"ascent":"leveling-climb-native", "descent":"leveling-native"}
WHEELS = ("fl","fr","rl","rr")


def recorded_trial(direction, policy, step, use_qnx, params, grid):
    host = RESULTS/HOST_DIR[direction]/f"{policy}-{step}"
    receipt_root = RESULTS/(NATIVE_DIR[direction]+("-1ms" if step=="1ms" else ""))
    folder = receipt_root/"motion" if use_qnx else host
    m = read_json(folder/"mission.json")
    plan_path = RESULTS/("leveling-climb" if direction=="ascent" else "leveling-drive")/"plan.json"
    check(m["mode"]==policy and math.isclose(m["step_s"],int(step[:-2])*.001) and
          m["mechanism_plan_sha256"]==digest(RESULTS/"leveling-study/plan.json"),"Different mechanism or policy")
    plan_field = "terrain_plan_sha256" if direction=="ascent" else "plan_sha256"
    check(m[plan_field]==digest(plan_path) and m["approach"]=="distance" and
          m["approach_plan_sha256"]==digest(RESULTS/"leveling-drive-approach/plan.json"),
          "Trial does not identify the declared grade and stopping plans")
    hashes={name:digest(folder/name) for name in ("world.sdf","trace.csv","poses.json.gz","mission.json")}
    check(all(m["artifact_sha256"][key]==hashes[key] for key in ("world.sdf","trace.csv","poses.json.gz")),
          "Physical archive digest differs")
    native = None
    wire = []
    if use_qnx:
        verify_axle(receipt_root)
        receipt = read_json(receipt_root/"native.json")
        check(adapter_matches(receipt) and receipt["actuator_delay_samples"]==4 and
              receipt["run_id"]==m["run_id"] and hashes["world.sdf"]==digest(host/"world.sdf") and
              receipt["drive_control"]=="host torque and speed control","Different native plant or adapter")
        proof_path = next((p for p,d,proof in proof_files(RESULTS) if d==receipt["proof_sha256"] and
                           proof["guest_identity"]==receipt["guest_identity"]),None)
        check(proof_path is not None,"No matching QNX identity proof")
        native=dict(identity=receipt["guest_identity"],samples=receipt["samples"],binary_sha256=receipt["downloaded_guest_elf_sha256"],
                    receipt_sha256=digest(receipt_root/"native.json"),exchange_sha256=digest(receipt_root/"exchange.jsonl.gz"),
                    proof_sha256=receipt["proof_sha256"],proof_path=proof_path.relative_to(ROOT).as_posix())
        with gzip.open(receipt_root/"exchange.jsonl.gz","rt",encoding="ascii") as file:
            wire=[json.loads(line)["reply"] for line in file]
    with gzip.open(folder/"poses.json.gz","rt",encoding="utf-8") as file:
        poses=json.load(file)
    with (folder/"trace.csv").open(encoding="utf-8",newline="") as file:
        rows=list(csv.DictReader(file))
    check(poses["run_id"]==m["run_id"] and tuple(poses["link_order"])==LINKS and
          poses["pose_components"]==["x","y","z","qx","qy","qz","qw"] and len(rows)==m["samples"],
          "Incorrect pose schema or count")
    tree=ET.parse(folder/"world.sdf")
    segments=floor_edges(tree)
    raw_solids=tree.findall(".//model[@name='terrain']/link/collision")
    for panel,collision in zip(segments,raw_solids,strict=True):
        panel["width_m"]=float(collision.findtext("geometry/box/size").split()[1])
    expect_names=["lower_plateau","ascent","upper_plateau"] if direction=="ascent" else ["upper_plateau","descent","lower_plateau"]
    endpoints=[[1.,.04],[3.,.18]] if direction=="ascent" else [[1.,.18],[3.,.04]]
    check([p["name"] for p in segments]==expect_names and all(math.dist(a,b)<2e-6 for a,b in
          zip(segments[1]["corners"][1:3],endpoints)), "Grade direction, extent or elevation differs")
    for left,right in zip(segments,segments[1:]):
        check(math.dist(left["corners"][2],right["corners"][1])<2e-6, "Floor solids do not meet")
    frames=[]
    reference=[]
    for i,(r,f) in enumerate(zip(rows,poses["frames"],strict=True),1):
        t=f["time_s"]
        ps=f["poses"]
        deck=ps[0]
        check(len(ps)==len(LINKS) and all(len(p)==7 and all(map(math.isfinite,p)) and
              abs(sum(x*x for x in p[3:])-1)<1e-7 for p in ps), "Invalid body pose")
        a,b,c,d=deck[3:]
        pitch=math.degrees(math.asin(max(-1.,min(1.,2*(d*b-c*a)))))
        check(abs(pitch-float(r["deck_pitch_deg"]))<1e-7 and t==float(r["time_s"]) and
              math.isclose(t,i*.02) and deck[:3]==[float(r["deck_"+s+"_m"]) for s in "xyz"],"Measured deck/clock drift")
        actuators=[]
        for j,side in enumerate(("front","rear")):
            measured,delayed,force=[float(r[side+"_"+s]) for s in ("q_m","target_m","force_n")]
            z=body(deck,[ps[j+1][:3]])[0][2]
            check(abs(-z-params["neutral_axle_to_deck_m"]-measured)<1e-7 and
                  abs(force)<=params["strut_force_limit_n"]+1e-6,"Measured travel or force differs")
            actuators.append([measured,delayed,force])
        wheel_efforts=[float(r[w+"_torque_nm"]) for w in WHEELS]
        check(all(abs(v)<=2.4+1e-7 for v in wheel_efforts),"Wheel command above limit")
        frames.append([t,ps,pitch,float(r["speed_mps"]),*actuators,wheel_efforts])
        reference.append([t,deck[:3],pitch])
    if use_qnx:
        comparison=read_json(RESULTS/NATIVE_DIR[direction]/"comparison.json")
        audit=(comparison["runs"][f"{policy}-{step}"] if direction=="ascent"
               else comparison["pairs"][step]["native_active"])
    else:
        audit=read_json(RESULTS/HOST_DIR[direction]/"audit.json")["runs"][f"{policy}-{step}"]
    rms=grade_rms(reference,grid)
    check(m["run_id"]==audit["run_id"] and math.isclose(rms,audit["grade_rms_pitch_deg"],abs_tol=1e-7),
          "Independent common-grade audit and spatial pose RMS differ")
    return dict(run_id=m["run_id"],direction=direction,policy=policy,step=step,frames=frames,wire=wire,native=native,
                outcome=m["outcome"],terminal_s=m["terminal"]["time_s"],terminal_x_m=m["terminal"]["deck_x_m"],
                root=folder.relative_to(ROOT).as_posix(),digests=hashes,rms_pitch_deg=rms,
                peak_pitch_deg=max(abs(f[2]) for f in frames),parts=geometry(folder/"world.sdf",policy,LINKS),road=segments)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check",action="store_true")
    p.add_argument("--out",type=Path,default=ROOT/"submission/Grade-Drive.html")
    args=p.parse_args()
    cfg=read_json(RESULTS/"leveling-study/plan.json")["inputs"]
    grid=read_json(RESULTS/"leveling-drive/plan.json")["acceptance"]["grade_grid_from_to_increment_m"]
    runs={}
    for direction in HOST_DIR:
        for step in ("2ms","1ms"):
            for policy in ("locked","active","qnx"):
                runs["-".join((direction,policy,step))]=recorded_trial(
                    direction,"active" if policy=="qnx" else policy,step,policy=="qnx",cfg,grid)
    data=dict(schema="loadwise-grade-drive/1",links=LINKS,runs=runs,grid_m=grid,plot_limit_m=cfg["strut_limit_m"],
              wheelbase_m=cfg["wheelbase_m"],dock_x_m=4.75,dock_tolerance_m=.065)
    html=(STATIC/"grade.html").read_text(encoding="utf-8")
    for tag,ext in (("CSS","css"),("JS","js")):
        html=html.replace("{{"+tag+"}}",(STATIC/("grade."+ext)).read_text(encoding="utf-8"))
    a,b=html.split("{{DATA}}")
    blob=json.dumps(data,separators=(",",":"),allow_nan=False).encode()
    if args.check:
        saved=args.out.read_text(encoding="utf-8")
        check(saved.startswith(a) and saved.endswith(b), "Grade templates differ")
        check_record(json.loads(gzip.decompress(base64.b64decode(saved[len(a):-len(b)],validate=True))),json.loads(blob))
    else:
        args.out.write_text(a+base64.b64encode(gzip.compress(blob,mtime=0)).decode()+b,encoding="utf-8",newline="\n")
    print(f"{args.out.name}: {len(runs)} measured drives, {digest(args.out)}")


if __name__=="__main__":
    main()
