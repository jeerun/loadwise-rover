"""Reconstruct the motor, stationary boarding interlock and raised shelf alignment."""
import argparse
import base64
import bisect
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
import statistics
import xml.etree.ElementTree as ET

from gazebo_bridge.crossing_contacts import decode
from gazebo_bridge.mixed_floor import write
from gazebo_bridge.mixed_floor_world import read,sha
from scripts.provenance import source_sha256
from sim.floor_lift import ROOT,PLAN,settings

FOLDER=PLAN.parent
TAGS=("fl","fr","rl","rr")
def require(ok,msg):
    if not ok:raise ValueError(msg)
def same(a,b,tol=2e-9):
    require(math.isfinite(a) and math.isfinite(b) and abs(a-b)<=tol,f"Physical or command sample differs: {a} vs {b}")
def obj(path):
    return json.loads(gzip.decompress(path.read_bytes()))
def rotz(p,x,y,z):
    qx,qy,qz,qw=p[3:]
    return (2*(qx*qz-qw*qy)*x+2*(qy*qz+qw*qx)*y+(1-2*(qx*qx+qy*qy))*z)
def check(folder):
    p=settings();g=p["gates"];t=read(folder/"trial.json")
    rid=t["run_id"];native=t["mode"].startswith("QNX")
    require(t["plan_sha256"]==sha(PLAN),"Stale station plan")
    for f,dig in t["files"].items():require(sha(folder/f)==dig,"Altered physical file "+f)
    for f,dig in t["sources_sha256_lf"].items():require(source_sha256(ROOT/f)==dig,"Altered generator "+f)
    proof=read(folder/("native.json" if native else "controller.json"))
    require(proof["world_sha256"]==t["files"]["world.sdf"] and proof["world_sha256"] in proof["build"]["world_hashes"].values(),"Station binary scene binding")
    require(proof["invalid_world_exit"]==6 and proof["build"]["plan_sha256"]==sha(PLAN),"Scene challenge or station plan")
    require(proof["end_line"]==f"LWFL1 END {rid} {t['samples']}","Unclean interlock session")
    if native:
        require(proof["guest_identity"]["system"]=="QNX" and proof["guest_identity"]["release"].startswith("8.0") and
                proof["arbiter_pid"]>0 and proof["ingress_pid"]>0 and proof["arbiter_pid"]!=proof["ingress_pid"] and
                proof["downloaded_guest_elf_sha256"]==proof["build"]["elf_sha256"],"Missing native process pair or ELF verification")
    world=ET.parse(folder/"world.sdf").find("world");robot=world.find("model[@name='rover']")
    require(not any(j.findtext("parent")=="world" for j in robot.findall("joint")),"Mobile rover attached to world")
    same(sum(float(l.findtext("inertial/mass")) for l in robot.findall("link")),61.64,1e-8)
    same(float(robot.find("link[@name='base']/collision[@name='cargo']/geometry/box/size").text.split()[2]),.16)
    same(t["vehicle"]["payload_mass_kg"],30.)
    deck=world.find("model[@name='lift']");slide=deck.find("joint[@name='vertical_travel']")
    require(slide.get("type")=="prismatic" and slide.findtext("parent")=="world" and slide.findtext("axis/xyz")=="0 0 1","Vertical station guide missing")
    same(float(slide.findtext("axis/limit/upper")),p["platform_max_stroke_m"])
    poses=obj(folder/"poses.json.gz");frames=poses["frames"];order=poses["link_order"];wire=obj(folder/"wire.json.gz")
    with (folder/"trace.csv").open(encoding="utf8") as f:rows=list(csv.DictReader(f))
    require(len(frames)==len(rows)==len(wire)==t["samples"] and poses["run_id"]==rid,"Frame or command count")
    by_wheel={k:[] for k in TAGS}
    for raw in obj(folder/"contact-packets.json.gz"):
        for h in decode(base64.b64decode(raw)):
            names={h[k]["name"] for k in ("collision1","collision2")}
            if "lift::deck::surface" in names and h["points"]>0:
                for tag in TAGS:
                    if "rover::wheel_"+tag+"::tire" in names:by_wheel[tag].append(h["sim_s"])
    for k,v in by_wheel.items():
        require(v,"No independent deck contact "+k);by_wheel[k]=sorted(set(v))
    cx,cy=p["platform_center_xy_m"];dx,dy,dz=p["platform_size_m"];low=p["platform_low_top_m"]
    step=t["step_s"];angles=[];height_errors=[];roundtrip=[];positive=[];phase_times={};times=[];first_raise=None
    def fraction_contact(times,tag):
        return sum(any(abs(tm-times2)<.003 for times2 in by_wheel[tag][max(0,bisect.bisect_left(by_wheel[tag],tm)-3):
                          bisect.bisect_right(by_wheel[tag],tm)+3]) for tm in times)/len(times)
    for f,r,w in zip(frames,rows,wire,strict=True):
        tick=int(r["tick"]);moment=float(r["time_s"]);times.append(moment);phase=r["phase"]
        if phase not in phase_times:phase_times[phase]=moment
        same(f["time_s"],moment);require(f["tick"]==tick,"Pose tick");same(moment,tick*p["control_interval_s"])
        s=w["request"].split();c=w["command"].split()
        require(s[:4]==["LWFL1",rid,proof["world_sha256"],str(tick)] and c[:4]==["LWFL1","C",rid,str(tick)],"Protocol/run/tick mismatch")
        same(float(s[4]),moment);same(float(s[6]),float(r["speed_mps"]));same(float(s[7]),float(r["stroke_m"]))
        same(float(s[8]),p["request_heights_m"][t["case"]]);same(float(c[4]),float(r["drive_target_mps"]));same(float(c[5]),float(r["lift_target_m"]))
        require(c[6]==phase,"Phase reply differs")
        elapsed=w["host_recv_ns"]-w["host_send_ns"];require(elapsed>=0,"Host monotonic clock went backward");roundtrip.append(elapsed/1e6)
        rig=dict(zip(order["rover"],f["poses"]["rover"],strict=True));base=rig["base"];top=f["poses"]["lift"][0][2]
        same(top,float(r["platform_top_m"]));same(cx-base[0],float(s[5]));same(base[0],float(r["x_m"]));same(base[1],float(r["y_m"]))
        tray=base[2]+rotz(base,-.070,0.,.26);shelf=f["poses"]["shelf"][0][2]
        same(tray,float(r["cargo_deck_top_m"]));same(shelf,p["shelf_top_xyz_m"][2]);same(shelf,float(r["shelf_top_m"]))
        same(top,low+float(r["stroke_m"]),.00014)
        inside=contact=0
        for j,tag in enumerate(TAGS):
            pt=rig["wheel_"+tag];vert=rotz(pt,0.,1.,0.)
            bottom=pt[2]-.10*math.sqrt(max(0.,1.-vert**2))-.033*abs(vert)
            margin=g["wheel_edge_margin_m"]
            if abs(pt[0]-cx)<=dx/2-margin and abs(pt[1]-cy)<=dy/2-margin and abs(top-bottom)<=g["max_tire_deck_gap_m"]:inside|=1<<j
            st=float(r["contact_"+tag+"_sim_s"])
            if st>=0:
                events=by_wheel[tag];i=bisect.bisect_left(events,st-1e-10)
                require(i<len(events) and abs(events[i]-st)<1e-8,"Reported solver contact does not exist")
            if 0<=moment-st<=g["wheel_contact_memory_s"]:contact|=1<<j
        require(inside==int(s[9])==int(r["wheel_inside_mask"]) and contact==int(s[10])==int(r["wheel_contact_mask"]),"Independent wheel witnesses differ")
        if phase=="SUPPORT_HOLD":
            same(float(c[5]),float(s[7]));same(float(c[4]),0.)
            require(first_raise is not None and (inside!=15 or contact!=15),"Unexpected support hold")
        elif float(c[5])>0:
            if first_raise is None:first_raise=tick
            positive.append(moment)
            require(inside==15 and contact==15 and float(c[4])==0.,"Motion before all four wheels were positively supported")
        if moment>p["duration_s"]-g["terminal_hold_s"]:height_errors.append(abs(tray-shelf))
        angles.append(math.degrees(math.asin(max(-1,min(1,rotz(base,1,0,0))))))
    actions=obj(folder/"actuation.json.gz")["rows"];stride=round(p["control_interval_s"]/step)
    for row in actions:
        n,ct,q,dq,v,fx,fz,*torques=row
        require(ct==n//stride and -.004<q<p["platform_max_stroke_m"]+.001,"Actuator state/tick out of range")
        sample=rows[ct-1] if ct else None
        ref=float(sample["drive_target_mps"]) if sample else 0.
        same(fx,max(-198.,min(132.,190.*(ref-v))) if sample else 0.)
        for trq in torques:same(trq,.10*fx/4)
        target=float(sample["lift_target_m"]) if sample else 0.
        expected=0.
        if first_raise is not None and ct>=first_raise:
            vr=max(-.14,min(.14,3.2*(target-q)))
            expected=max(-1650.,min(1650.,(61.64+35.)*9.80665+1600.*(vr-dq)))
        same(fz,expected,1e-6)
    terminal=rows[-1];negative=t["case"]=="too-high"
    hold_times=times[-round(g["terminal_hold_s"]/p["control_interval_s"]):]
    coverage={tag:fraction_contact(hold_times,tag) for tag in TAGS}
    gates=dict(approached_from_floor=float(rows[0]["x_m"])<p["ramp_top_xz_m"][0][0]-.385,
        physically_climbed_ramp=max(angles)>1.5,ended_on_all_wheels=min(coverage.values())>=g["min_all_wheel_contact_fraction"],
        physically_stationary=all(abs(float(r["speed_mps"]))<=g["max_hold_speed_mps"] for r in rows[-len(hold_times):]))
    if negative:
        gates.update(rejected=terminal["phase"]=="UNREACHABLE" and first_raise is None,
                     remained_low=max(abs(float(r["stroke_m"])) for r in rows)<=g["refused_max_motion_m"])
    else:
        require(first_raise is not None,"No positive lift authorization")
        stable=rows[first_raise-round(g["min_stationary_time_s"]/p["control_interval_s"]):first_raise]
        gates.update(qualified_boarding=len(stable)==16 and all(abs(float(r["speed_mps"]))<=g["max_chassis_speed_to_start_mps"] and
          int(r["wheel_contact_mask"])==15 and float(r["x_m"])>=cx-g["max_board_centre_error_m"] for r in stable),
          shelf_alignment=max(height_errors)<=g["height_tolerance_m"],held_at_shelf=terminal["phase"]=="HEIGHT_HOLD")
    require(all(gates.values()),"Failed physical gates "+str(gates))
    return dict(run_id=rid,mode=t["mode"],step_s=step,gates=gates,commands=len(rows),actuator_steps=len(actions),
        native_wheel_and_hoist_authority=native,host_round_trip_ms=dict(samples=len(roundtrip),p50=statistics.median(roundtrip),p95=sorted(roundtrip)[math.ceil(.95*len(roundtrip))-1]),
        events_s=phase_times,support_hold_samples=sum(r["phase"]=="SUPPORT_HOLD" for r in rows),
        positive_solver_tire_contacts={tag:len(v) for tag,v in by_wheel.items()},terminal_support_fractions=coverage,
        peak_body_climb_deg=max(angles),terminal_platform_top_m=float(terminal["platform_top_m"]),terminal_tray_top_m=float(terminal["cargo_deck_top_m"]),
        requested_height_m=float(terminal["requested_shelf_m"]),physical_shelf_top_m=float(terminal["shelf_top_m"]),terminal_stroke_m=float(terminal["stroke_m"]),
        peak_last_second_shelf_alignment_error_m=max(height_errors),vehicle_mass_kg=61.64,secured_payload_kg=30.,trial_sha256=sha(folder/"trial.json"))

def report():
    data={name:check(FOLDER/name) for name in ("nominal","host-fine","too-high")}
    difference=abs(data["nominal"]["terminal_tray_top_m"]-data["host-fine"]["terminal_tray_top_m"])
    require(difference<=.010,"Independent fine-step alignment differs")
    return dict(schema="loadwise-floor-lift-audit/1",status="PASS",plan_sha256=sha(PLAN),runs=data,
                nominal_fine_endpoint_difference_m=difference,scope="Fixed shelf registration and loaded vehicle elevation. The 30 kg cargo remained latched on the rover.")
if __name__=="__main__":
    cli=argparse.ArgumentParser();cli.add_argument("--write",action="store_true");a=cli.parse_args();data=report();out=FOLDER/"report.json"
    if a.write:write(out,data)
    else:require(data==read(out),"Regenerate floor-lift review")
    print("PASS 3 complete whole-vehicle station trials, raw wheel contacts, source-linked permits and finite actuator writes")
