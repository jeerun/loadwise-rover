"""Recompute free-pitch and dispatch acceptance using stdlib only."""
import argparse
import base64
from collections import Counter
import csv
import gzip
import hashlib
import itertools
import json
import math
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from gazebo_bridge.crossing_contacts import decode
from scripts.recorded_source import source_matches
from scripts.provenance import source_sha256

BASE=ROOT/"results/balance-scout"


def check(value,msg):
    if not value:raise ValueError(msg)


def close(a,b,tol=2e-9):
    check(abs(a-b)<tol,f"Inconsistent measurement {a} vs {b}")


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def rms(values):return math.sqrt(sum(x*x for x in values)/len(values))
def vec(node):return list(map(float,node.split()))


def corner_bounds(p,center,size):
    x,y,z,qx,qy,qz,qw=p;points=[]
    for sign in itertools.product((-1,1),repeat=3):
        u,v,w=[a+s*b/2 for a,b,s in zip(center,size,sign)]
        a,b,c=2*(qy*w-qz*v),2*(qz*u-qx*w),2*(qx*v-qy*u)
        points.append((x+u+qw*a+qy*c-qz*b,y+v+qw*b+qz*a-qx*c,z+w+qw*c+qx*b-qy*a))
    return [min(t) for t in zip(*points)],[max(t) for t in zip(*points)]


def contact_metrics(directory,wall,horizon):
    packets=json.loads(gzip.decompress((directory/"contact-packets.json.gz").read_bytes()))
    pair=Counter();skipped=0
    for packet in packets:
        for e in decode(base64.b64decode(packet)):
            if e["sim_s"]>horizon+1e-10:skipped+=1;continue
            if e["points"]:pair[tuple(sorted((e["collision1"]["name"],e["collision2"]["name"])))]+=1
    floor=0;others=0
    for names,count in pair.items():
        if any(n.startswith("balance_scout::") for n in names):
            if any(n.startswith(("north_wall::","south_wall::","rover::")) for n in names):others+=count
            if any(n.endswith("::left::tire") for n in names) and any(n.startswith("ground::") for n in names):floor+=count
    return {"wheel_floor_positive_solver_events":floor,"scout_carrier_or_machine_solver_events":others,"events_outside_registered_horizon":skipped}


def evaluate(directory):
    m=json.loads((directory/"mission.json").read_bytes());dispatch=directory.name.startswith("dispatch")
    planfile=BASE/("dispatch-plan.json" if dispatch else "plan.json");p=json.loads(planfile.read_bytes())
    check(m["plan_sha256"]==sha(planfile),"Plan digest mismatch")
    for name,d in m["artifact_sha256"].items():check(sha(directory/name)==d,f"Bad artifact {directory}/{name}")
    for name,d in m["source_sha256_lf"].items():check(source_matches(ROOT/name,d),f"Changed producer {name}")
    model=ET.parse(directory/"world.sdf").find("world/model[@name='balance_scout']")
    check([j.get("type") for j in model.findall("joint")]==["revolute","revolute"],"Unexpected constraint")
    check([n.get("name") for n in model.findall("link")]==["body","left","right"],"Extra ground support")
    g=p["geometry"];a=p["acceptance"];body=model.find("link[@name='body']");sz=vec(body.findtext("collision/geometry/box/size"))
    com=vec(body.findtext("inertial/pose"))[:3];close(com[2],g["com_above_axle_m"])
    close(vec(model.findtext("pose"))[4],math.radians(p["disturbance"]["initial_pitch_deg"]))
    for wheel,side in [("left",1),("right",-1)]:
        w=model.find(f"link[@name='{wheel}']");close(vec(w.findtext("pose"))[1],side*g["wheel_track_m"]/2)
        close(float(w.findtext("collision/geometry/sphere/radius")),g["wheel_radius_m"])
        j=model.find(f"joint[@name='{wheel}_drive']");check(vec(j.findtext("axis/xyz"))==[0,1,0] and j.findtext("parent")=="body","Wrong spin axis")
    data=json.loads(gzip.decompress((directory/"poses.json.gz").read_bytes()))
    check(data["links"]==["body","left","right"],"Unexpected pose frame")
    with (directory/"trace.csv").open(encoding="utf-8",newline="") as stream:
        rr=[{k:float(v) if k!="phase" and v!="" else v for k,v in r.items()} for r in csv.DictReader(stream)]
    check(len(data["frames"])==len(rr)==round(p["horizon_s"]/p["control_period_s"]), "Sample count")
    if dispatch:
        source=ROOT/p["fixture"]["source_world_pattern"].format(step_ms=round(m["step_s"]*1000))
        if "passage_source" in m:check(source==ROOT/m["passage_source"] and sha(source)==m["passage_sha256"],"Unverified carrier fixture")
        world=ET.parse(directory/"world.sdf").getroot().find("world")
        original=ET.parse(source).getroot().find("world")
        for name in ("floor","ground","rover","north_wall","south_wall"):
            old=original.find(f"model[@name='{name}']")
            if old is not None:check(ET.tostring(old)==ET.tostring(world.find(f"model[@name='{name}']")),f"Changed {name}")
        deck=world.find("model[@name='rover']/link[@name='base']/collision[@name='deck']")
        deck_center=vec(deck.findtext("pose"))[:3];deck_size=vec(deck.findtext("geometry/box/size"))
    overlaps=[];unders=[];passage=[]
    for i,(r,f) in enumerate(zip(rr,data["frames"])):
        t=f["time_s"];close(t,(i+1)*p["control_period_s"]);close(t,r["time_s"])
        shell,left,right=f["poses"]
        for name,j in (("x_m",0),("y_m",1),("axle_z_m",2)):close(r[name],(left[j]+right[j])/2)
        _,_,_,qx,qy,qz,qw=shell
        tilt=math.degrees(math.asin(max(-1,min(1,2*(qw*qy-qz*qx)))))
        close(tilt,r["pitch_deg"],1e-5)
        lo,hi=corner_bounds(shell,com,sz);close(lo[2],r["shell_ground_gap_m"])
        for k,q in (("left",left),("right",right)):
            close(r[k+"_floor_gap_m"],q[2]-g["wheel_radius_m"])
            check(abs(r[k+"_torque_nm"])<=p["controller"]["per_wheel_torque_limit_nm"]+1e-10,"Unbounded torque")
            if m["mode"]=="off":close(r[k+"_torque_nm"],0)
        if dispatch:
            lower=[min(lo[j],left[j]-g["wheel_radius_m"],right[j]-g["wheel_radius_m"]) for j in range(3)]
            upper=[max(hi[j],left[j]+g["wheel_radius_m"],right[j]+g["wheel_radius_m"]) for j in range(3)]
            mo=[r["mother_"+k] for k in ("x","y","z","qx","qy","qz","qw")];ml,mh=corner_bounds(mo,deck_center,deck_size)
            if all(lower[j]<=mh[j] and upper[j]>=ml[j] for j in (0,1)):
                under=ml[2]-upper[2];close(under,r["deck_clearance_m"]);unders.append(under)
            if lower[0]<=p["fixture"]["wall_interval_x_m"][1] and upper[0]>=p["fixture"]["wall_interval_x_m"][0]:
                margin=min(p["fixture"]["wall_gap_m"]/2-upper[1],lower[1]+p["fixture"]["wall_gap_m"]/2)
                close(margin,r["corridor_gap_m"]);overlaps.append(margin);passage.append(r["phase"])
    def window(name):return [r for r in rr if a[name][0]-1e-10<=r["time_s"]<=a[name][1]+1e-10]
    recovery=window("recovery_window_s");station=window("station_window_s");final=window("final_window_s")
    fall=next((r["time_s"] for r in rr if abs(r["pitch_deg"])>=a["fall_pitch_deg"]),None)
    results={"mode":m["mode"],"step_s":m["step_s"],"samples":len(rr),"fall_s":fall,"peak_abs_pitch_deg":max(abs(r["pitch_deg"]) for r in rr),
       "recovery_rms_pitch_deg":rms([r["pitch_deg"] for r in recovery]),"station_max_error_m":max(abs(r["x_m"]-p["trajectory"]["station_x_m"]) for r in station),
       "terminal_x_m":rr[-1]["x_m"],"final_window_max_abs_x_m":max(abs(r["x_m"]) for r in final),"final_window_max_speed_mps":max(abs(r["speed_mps"]) for r in final),
       "final_rms_pitch_deg":rms([r["pitch_deg"] for r in final]),"max_forward_mps":max(r["speed_mps"] for r in rr),"max_reverse_mps":min(r["speed_mps"] for r in rr),
       "max_abs_y_m":max(abs(r["y_m"]) for r in rr),"peak_wheel_torque_nm":max(abs(r["left_torque_nm"]) for r in rr),
       "min_shell_ground_gap_m":min(r["shell_ground_gap_m"] for r in rr),"final_pitch_deg":rr[-1]["pitch_deg"]}
    v=results
    checks={"upright":fall is None,"recovery":v["recovery_rms_pitch_deg"]<=a["recovery_rms_pitch_deg"],"station":v["station_max_error_m"]<=a["station_max_abs_x_error_m"],
       "return_position":v["final_window_max_abs_x_m"]<=a["final_max_abs_x_m"],"stop":v["final_window_max_speed_mps"]<=a["final_max_abs_speed_mps"],
       "final_pitch":v["final_rms_pitch_deg"]<=a["final_rms_pitch_deg"],"forward_and_reverse":min(v["max_forward_mps"],-v["max_reverse_mps"])>=a["required_forward_and_reverse_mps"],"lateral":v["max_abs_y_m"]<=a["max_y_m"]}
    if dispatch:
        check(unders and overlaps,"Missing under-deck or passage samples")
        journal=(directory/"contact-packets.json.gz").is_file()
        v.update(contact_metrics(directory,p["fixture"],p["horizon_s"]) if journal else
                 {"wheel_floor_positive_solver_events":None,"scout_carrier_or_machine_solver_events":None,"events_outside_registered_horizon":None})
        v.update(min_deck_clearance_m=min(unders),min_passage_side_clearance_m=min(overlaps),
                 max_mother_planar_shift_m=max(math.hypot(r["mother_x"]-rr[0]["mother_x"],r["mother_y"]-rr[0]["mother_y"]) for r in rr))
        checks.update(two_passage_directions="outbound" in passage and "return" in passage,deck=v["min_deck_clearance_m"]>=a["min_deck_gap_m"],
                      side=v["min_passage_side_clearance_m"]>=a["min_corridor_margin_m"],mother=v["max_mother_planar_shift_m"]<=a["max_mother_planar_shift_m"],
                      positive_witness=v["wheel_floor_positive_solver_events"]>0 if journal else None,contact=v["scout_carrier_or_machine_solver_events"]==0 if journal else None)
    return dict(**results,checks=checks,evidence_complete=all(c is not None for c in checks.values()),passed=all(checks.values()))


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--write",action="store_true");args=parser.parse_args()
    names=["active-2ms","off-2ms","active-1ms","off-1ms","dispatch-2ms","dispatch-1ms","dispatch-1ms-repeat"]
    runs={name:evaluate(BASE/name) for name in names}
    a=json.loads((BASE/"plan.json").read_bytes())["acceptance"]
    convergence={}
    for policy in ("active","off","dispatch"):
        fine=policy+("-1ms-repeat" if policy=="dispatch" else "-1ms")
        lo,hi=runs[policy+"-2ms"],runs[fine]
        pitch_diff=abs(lo["peak_abs_pitch_deg"]-hi["peak_abs_pitch_deg"])
        x_diff=abs(lo["terminal_x_m"]-hi["terminal_x_m"])
        convergence[policy]={"fine_run":fine,"peak_abs_pitch_diff_deg":pitch_diff,"terminal_x_diff_m":x_diff,"same_class":lo["passed"]==hi["passed"],
                             "passed":lo["passed"]==hi["passed"] and pitch_diff<=a["finer_step_max_peak_pitch_difference_deg"] and x_diff<=a["finer_step_max_terminal_x_diff_m"]}
    report={"schema":"loadwise-balance-audit/1","producer":"Host Gazebo physics and host torque feedback",
            "runs":runs,"timesteps":convergence}
    path=BASE/"audit.json"
    if args.write:path.write_bytes((json.dumps(report,indent=2,allow_nan=False)+"\n").encode())
    else:
        expected=json.loads(path.read_bytes())
        def compare(left,right):
            if isinstance(left,dict):return left.keys()==right.keys() and all(compare(left[k],right[k]) for k in left)
            if type(left) is float:return isinstance(right,(float,int)) and math.isclose(left,right,abs_tol=1e-9,rel_tol=1e-9)
            return left==right
        check(compare(expected,report),"Stored audit disagrees with independently recomputed results")
    for name,row in runs.items():print(name,"pass" if row["passed"] else "fail","fall",row["fall_s"],"final x",round(row["terminal_x_m"],5))


if __name__=="__main__":main()
