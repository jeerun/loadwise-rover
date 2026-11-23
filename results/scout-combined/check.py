"""Audit fall, lift, ground reaction and retention on each continuous combined-robot run."""
import argparse
import base64
from bisect import bisect_right
import gzip
import hashlib
import json
import math
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from gazebo_bridge.crossing_contacts import decode
from gazebo_bridge.scout_combined_model import combined_world
from gazebo_bridge.scout_combined_flush import combined_world_flush_trim
from scripts.evidence_compare import check_record
from scripts.provenance import source_sha256

GROUND = "ground::floor::ground"
SHELL = "balance_scout::body::shell"
ITEM = "specimen::specimen::loose"
SOURCE = "source_table::source::support"
TIPS = [f"balance_scout::{s}_lever::pad" for s in ("left","right")]


def up(p):
    x,y,z,w = p[3:]
    return 2*(x*z-w*y),2*(y*z+w*x),1-2*(x*x+y*y)


def bottom(p, local, extent):
    u = up(p)
    return p[2]+sum(x*y for x,y in zip(u,local))-sum(abs(x)*y/2 for x,y in zip(u,extent))


def first_span(samples, n):
    count=0
    for t, value in samples:
        count=count+1 if value else 0
        if count>=n:
            return round(t,5)
    return None


def read_contacts(folder):
    events={}
    for raw in json.loads(gzip.decompress((folder/"contact-packets.json.gz").read_bytes())):
        for hit in decode(base64.b64decode(raw,validate=True)):
            if hit["points"]:
                key=tuple(sorted(hit[k]["name"] for k in ("collision1","collision2")))
                events.setdefault(key,set()).add(round(hit["sim_s"],6))
    return {k:sorted(v) for k,v in events.items()}


def recent(times,t):
    i=bisect_right(times,t+1e-9)
    return i>0 and t-times[i-1]<=.012000001


def study(folder, original=None, sources=None):
    """Audit one run. A run stored outside this folder states its trim geometry and its source snapshots."""
    meta=json.loads((folder/"combined.json").read_bytes())
    assert meta["status"]=="complete"
    for name,sha in meta["artifact_sha256"].items():
        assert hashlib.sha256((folder/name).read_bytes()).hexdigest()==sha, name
    for name,sha in meta["source_sha256_lf"].items():
        if source_sha256(ROOT/name)!=sha:
            old=(sources or HERE/"sources")/(Path(name).name+".gz")
            assert hashlib.sha256(gzip.decompress(old.read_bytes()).replace(b"\r\n",b"\n")).hexdigest()==sha, name
    reg=json.loads((HERE/"plan.json").read_bytes())
    gate=json.loads((ROOT/"results/scout-righting/plan.json").read_bytes())["gate"]
    assert source_sha256(HERE/"plan.json")==meta["plan_sha256_lf"]
    if original is None:
        original="original" in folder.relative_to(HERE).parts
    if not original:
        assert meta["trim_registration_sha256_lf"]==source_sha256(HERE/"recessed-trim.json")
    world=(combined_world if original else combined_world_flush_trim)(meta["step_s"],mass_g=reg["mass_g"])
    assert world==(folder/"world.sdf").read_bytes()
    scene=ET.fromstring(world).find("world")
    robot=scene.find("model[@name='balance_scout']")
    assert len(scene.findall("model[@name='balance_scout']"))==1
    required={"left_drive","right_drive","left_hinge","right_hinge"}|{f"{s}_{k}" for s in ("raise","extend","close") for k in ("l","r")}
    assert required <= {j.get("name") for j in robot.findall("joint")}
    assert float(scene.findtext("model[@name='specimen']/link/inertial/mass"))==.004
    assert not any("specimen" in (j.findtext(s) or "") for j in scene.iter("joint") for s in ("child","parent"))
    rows=[json.loads(s) for s in gzip.decompress((folder/"control.ndjson.gz").read_bytes()).splitlines()]
    assert len(rows)==round(reg["horizon_s"]/reg["control_s"])
    by_tick={round(v["time_s"]/reg["control_s"]):v for v in rows}
    assert sorted(by_tick)==list(range(1,len(rows)+1))
    display=gzip.decompress((folder/"frames.ndjson.gz").read_bytes())
    receipt=json.loads((folder/"receipt.json").read_bytes())
    assert hashlib.sha256(display).hexdigest()==receipt["artifact_sha256"]["frames.ndjson"]
    for r in map(json.loads,display.splitlines()):
        assert r["session_id"]==meta["session_id"]
        true=by_tick[round(r["time_s"]/reg["control_s"])]
        assert all(true[k]==r[k] for k in ("links","poses","phase","telemetry"))
    hits=read_contacts(folder)
    def pair(a,b):
        return hits.get(tuple(sorted([a,b])),[])
    hand_times=[]
    for s in ("l","r"):
        hand_times.append(sorted(set(t for k,stamps in hits.items() if ITEM in k and any(v.startswith("balance_scout::pad_"+s+"::") for v in k) for t in stamps)))
    models={}
    for l in robot.findall("link"):
        if l.get("name") in ("left","right"): continue
        for c in l.findall("collision"):
            pose=list(map(float,c.findtext("pose","0 0 0 0 0 0").split()))
            assert pose[3:]==[0.,0.,0.]
            geom=c.find("geometry")[0]
            shape=float(geom.findtext("radius")) if geom.tag=="sphere" else list(map(float,geom.findtext("size").split()))
            models[l.get("name")+"/"+c.get("name")]=(pose[:3],shape)
    start=reg["disturbance"]["start_s"]
    snapshot=[]
    max_torque=0.
    for r in rows:
        t=round(r["time_s"],5); poses=dict(zip(r["links"],r["poses"],strict=True)); tel=r["telemetry"]
        d=up(poses["body"]); pitch=math.degrees(math.atan2(-d[0],d[2]))
        floors={}
        for key,(xyz,shape) in models.items():
            p=poses[key.split("/")[0]]
            floors[key]=bottom(p,xyz,[0,0,0])-shape if isinstance(shape,float) else bottom(p,xyz,shape)
        shell=floors["body/shell"]
        tips=min(floors[s+"_lever/pad"] for s in ("left","right"))
        wheels=max(abs(poses[s][2]-.024) for s in ("left","right"))
        assert abs(pitch-tel["pitch_deg"])<1e-6 and abs(shell-tel["shell_gap_m"])<1e-8
        assert abs(tips-tel["lever_tip_gap_m"])<1e-8 and abs(wheels-tel["wheel_gap_abs_m"])<1e-8
        assert tel["pulse_torque_y_nm"]==(reg["disturbance"]["torque_world_y_nm"] if start<=t<start+.08 else 0.)
        max_torque=max(max_torque,abs(tel["left_hinge_nm"]),abs(tel["right_hinge_nm"]))
        assert max_torque<=.12000001 and max(abs(tel[s+"_torque_nm"]) for s in ("left","right"))<=.02200001
        if start<=t: assert tel["desired_closure_m"]>0
        both=all(recent(h,t) for h in hand_times)
        shell_rest=(abs(pitch)>=gate["fallen_deg"] and shell<=gate["rest_gap_m"] and abs(tel["pitch_rate_radps"])<=gate["rest_rate_radps"])
        folded=max(abs(tel[s+"_hinge_rad"]) for s in ("left","right"))<=gate["folded_rad"]
        upright=(abs(pitch)<=gate["upright_deg"] and abs(tel["axle_vx_mps"])<=gate["stop_mps"]
                 and shell>=gate["body_clearance_m"] and tips>=gate["pad_clearance_m"] and wheels<=gate["tire_gap_abs_m"]
                 and folded and min(floors.values())>0)
        snapshot.append((t,pitch,shell,shell_rest,upright,both,tel["obj_x_m"],tel["obj_low_m"],tel["source_top_m"],tel["axle_x_m"],min(floors,key=floors.get),min(floors.values())))
    pre=[r for r in snapshot if 16.5<=r[0]<17]
    final=[r for r in snapshot if r[0]>=28.5]
    post=[r for r in snapshot if r[0]>=start]
    rest=first_span([(r[0],r[3]) for r in post],21)
    recovered=first_span([(r[0],r[4] and rest is not None and r[0]>=rest) for r in post],51)
    for k,t in [("settled_s",rest),("recovered_s",recovered)]:
        capture=meta["events"][k]
        assert (t is None and capture is None) or (t is not None and capture is not None and abs(t-capture)<.000001), (k,t,capture)
    def frac(seq):
        return round(sum(r[5] for r in seq)/len(seq),5)
    sources=pair(ITEM,SOURCE)
    floors=pair(ITEM,GROUND)
    body_floor=pair(SHELL,GROUND)
    def span(times):
        return [times[0],times[-1]] if times else None
    pre_clear=min(r[7]-r[8] for r in pre)
    moved=min(r[6] for r in pre)-snapshot[0][6]
    supported=bool(sources and sources[-1]<pre[0][0] and pre_clear>=reg["cargo"]["min_bottom_above_table_m"]
                   and moved>=reg["cargo"]["min_source_displacement_m"] and frac(pre)>=reg["cargo"]["min_bilateral_fraction"])
    return dict(mode=meta["mode"],step_s=meta["step_s"],geometry="original" if original else "recessed",
                displayed_samples=receipt["physical_samples"],physics_observations=len(rows),
                session_id=meta["session_id"],world_sha256=hashlib.sha256(world).hexdigest(),
                confirmed_carry_at_disturbance=supported,prefall_min_sample_travel_m=round(moved,6),
                prefall_min_clearance_above_source_m=round(pre_clear,6),prefall_bilateral_fraction=frac(pre),
                axle_x_at_disturbance_m=round(post[0][9],6),source_contact_span_s=span(sources),
                shell_floor_contact_span_s=span(body_floor),settled_shell_s=rest,
                lever_tip_floor_spans_s=[span(pair(s,GROUND)) for s in TIPS],wheel_catch_s=meta["events"]["wheel_catch_s"],
                upright_hold_s=recovered,final_pitch_deg=round(final[-1][1],6),final_shell_gap_mm=round(final[-1][2]*1000,5),
                lowest_nonwheel_shape_at_end=final[-1][10],lowest_nonwheel_gap_mm=round(final[-1][11]*1000,5),
                item_floor_contact_span_s=span(floors),post_bilateral_fraction=frac(post),final_bilateral_fraction=frac(final),
                final_item_bottom_m=round(final[-1][7],6),max_abs_hinge_nm=round(max_torque,6),
                final_confirmed_grip=frac(final)>=reg["cargo"]["min_bilateral_fraction"] and all(not recent(floors,r[0]) for r in final))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check",action="store_true")
    args=parser.parse_args()
    paths=[p.parent for p in HERE.rglob("combined.json")]
    results={p.relative_to(HERE).as_posix():study(p) for p in sorted(paths)}
    assert len(results)==8
    result={"schema":"factory-combined-carry-fall-audit/1","runs":results}
    path=HERE/"audit.json"
    if args.check: check_record(json.loads(path.read_bytes()),result)
    else: path.write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
    for key,val in results.items():
        print(key,val["confirmed_carry_at_disturbance"],val["settled_shell_s"],val["upright_hold_s"],val["final_bilateral_fraction"])


if __name__=="__main__":
    main()
