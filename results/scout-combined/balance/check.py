"""Measure signed ground travel of the wheel axle through the recorded lift and fall."""
import argparse
import gzip
import hashlib
import json
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))
from scripts.evidence_compare import check_record

SMOOTH_HALF = 5  # 5 samples on either side gives a 100 ms centered derivative.
SPEED_BAND = .005
LEG_MIN_S = .10
LEG_MIN_M = .002


def segment(a, b):
    """Displacement projected on the mean horizontal forward direction of both axle poses."""
    heading = [a["heading"][i]+b["heading"][i] for i in range(2)]
    length = math.hypot(*heading)
    return sum((b["xy"][i]-a["xy"][i])*heading[i]/length for i in range(2))


def leg(points, a, b):
    window = points[a:b+1]
    delta = points[b]["s"]-points[a]["s"]
    avals = [p["pitch"] for p in window]
    requests = [p["wheel_speed_ref"] for p in window if p["wheel_speed_ref"] is not None]
    return dict(start_s=points[a]["t"], end_s=points[b]["t"], travel_mm=round(1000*delta,4),
                pitch_deg=[round(min(avals),4), round(max(avals),4)],
                wheel_speed_reference_mm_s=[round(min(requests)*1000,4),round(max(requests)*1000,4)] if requests else None,
                max_abs_wheel_effort_nm=round(max(p["wheel_effort"] for p in window),6),
                max_wheel_gap_abs_mm=round(max(p["wheel_gap"] for p in window)*1000,4))


def summarize(all_points, begin, end):
    points = [p for p in all_points if begin-1e-8<=p["t"]<=end+1e-8]
    best_forward = best_reverse = (0,0)
    lo = hi = 0
    legs=[]
    direction=0
    start=0
    for i,p in enumerate(points):
        s = p["s"]
        if s-points[lo]["s"]>points[best_forward[1]]["s"]-points[best_forward[0]]["s"]:
            best_forward=(lo,i)
        if points[hi]["s"]-s>points[best_reverse[0]]["s"]-points[best_reverse[1]]["s"]:
            best_reverse=(hi,i)
        if s<points[lo]["s"]: lo=i
        if s>points[hi]["s"]: hi=i
        d=1 if p["speed"] is not None and p["speed"]>SPEED_BAND else -1 if p["speed"] is not None and p["speed"] < -SPEED_BAND else 0
        # Flush the final leg without requiring a following frame during the same phase.
        if d!=direction or i==len(points)-1:
            last=i if d==direction and i==len(points)-1 else i-1
            if direction and points[last]["t"]-points[start]["t"]>=LEG_MIN_S-1e-8 and abs(points[last]["s"]-points[start]["s"])>=LEG_MIN_M:
                legs.append(leg(points,start,last))
            start=i;direction=d
    velocities=[p["speed"] for p in points if p["speed"] is not None]
    return dict(window_s=[points[0]["t"],points[-1]["t"]],samples=len(points),net_mm=round(1000*(points[-1]["s"]-points[0]["s"]),4),
                min_max_velocity_mm_s=[round(min(velocities)*1000,4),round(max(velocities)*1000,4)],
                greatest_forward_displacement=leg(points,*best_forward),greatest_backward_displacement=leg(points,*best_reverse),
                sustained_legs=legs)


def analyze(folder):
    meta=json.loads((folder/"combined.json").read_bytes())
    src=folder/"control.ndjson.gz"
    fingerprint=hashlib.sha256(src.read_bytes()).hexdigest()
    assert fingerprint==meta["artifact_sha256"][src.name]
    scene=(folder/"world.sdf").read_bytes()
    assert hashlib.sha256(scene).hexdigest()==meta["artifact_sha256"]["world.sdf"]
    rows=[json.loads(s) for s in gzip.decompress(src.read_bytes()).splitlines()]
    points=[]
    max_yaw=0.
    max_error=0.
    for i,r in enumerate(rows):
        t=round(r["time_s"],5)
        assert abs(t-(i+1)*.01)<1e-7
        p=dict(zip(r["links"],r["poses"],strict=True))
        l,rt=p["left"],p["right"]
        xy=[(l[j]+rt[j])/2 for j in (0,1)]
        lateral=[l[j]-rt[j] for j in (0,1)]
        n=math.hypot(*lateral)
        assert n>.15, "horizontal wheel-axle orientation became ambiguous"
        h=[lateral[1]/n,-lateral[0]/n]
        max_yaw=max(max_yaw,abs(math.degrees(math.atan2(h[1],h[0]))))
        x,y,z,w=p["body"][3:]
        pitch=math.degrees(math.atan2(-2*(x*z-w*y),1-2*(x*x+y*y)))
        tel=r["telemetry"]
        assert abs(pitch-tel["pitch_deg"])<1e-6 and abs(xy[0]-tel["axle_x_m"])<1e-8
        # After 17 s the nominal transfer continues in the planner telemetry only. The
        # wheel controller suspends drive through fall/deploy then uses a fixed catch anchor.
        if t<17:
            reference=tel["target_vx_mps"]
            regime="route"
        elif r["phase"] in ("fall","deploy"):
            reference=None
            regime="wheel_drive_off"
            assert tel["left_torque_nm"]==tel["right_torque_nm"]==0.
        else:
            assert r["phase"] in ("wheel_catch","recovered")
            reference=0.
            regime="hold_anchor"
        row=dict(t=t,xy=xy,heading=h,pitch=pitch,regime=regime,wheel_speed_ref=reference,
                 wheel_gap=max(abs(l[2]-.024),abs(rt[2]-.024)),wheel_effort=max(abs(tel[s+"_torque_nm"]) for s in ("left","right")))
        row["s"]=(points[-1]["s"]+segment(points[-1],row)) if points else 0.
        max_error=max(max_error,abs(row["s"]-(xy[0]-(points[0]["xy"][0] if points else xy[0]))))
        points.append(row)
    for i,p in enumerate(points):
        if i>=SMOOTH_HALF and i+SMOOTH_HALF<len(points):
            a,b=points[i-SMOOTH_HALF],points[i+SMOOTH_HALF]
            p["speed"]=(b["s"]-a["s"])/(b["t"]-a["t"]) if a["regime"]==b["regime"] else None
        else:
            p["speed"]=None
    wheel_catch=meta["events"]["wheel_catch_s"]
    changes=[(.01,2.30,"initial_balance"),(2.30,6.80,"reach_grasp_lift"),(9.,16.99,"carry"),
             (17.,wheel_catch-.01,"disturbance_and_lever"),(wheel_catch,24.,"catch_and_settle"),(24.,29.,"final_hold")]
    windows={name:summarize(points,a,b) for a,b,name in changes}
    return dict(session_id=meta["session_id"],step_s=meta["step_s"],source_sha256=fingerprint,
                max_abs_ground_heading_deg=round(max_yaw,5),max_body_forward_vs_world_x_difference_mm=round(1000*max_error,5),
                windows=windows)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check",action="store_true")
    args=parser.parse_args()
    result={"schema":"factory-balance-ground-travel/1",
            "rule":{"derivative_window_s":.1,"speed_deadband_m_s":SPEED_BAND,"min_leg_s":LEG_MIN_S,"min_leg_m":LEG_MIN_M},
            "runs":{f"lever-{ms}ms":analyze(HERE.parent/f"lever-{ms}ms") for ms in (1,2)}}
    destination=HERE/"audit.json"
    if args.check: check_record(json.loads(destination.read_bytes()),result)
    else: destination.write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
    for name,r in result["runs"].items():
        print(name,[(k,v["net_mm"],len(v["sustained_legs"])) for k,v in r["windows"].items()])


if __name__=="__main__":
    main()
