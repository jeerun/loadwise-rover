"""Independently join crash sensors, case corners and world poses to the four registered trials."""
import argparse
import base64
import gzip
import itertools
import json
import math
import xml.etree.ElementTree as ET
from gazebo_bridge.crossing_contacts import decode
from gazebo_bridge import industrial_floor_course as io
from gazebo_bridge.industrial_retention import assess
from sim import industrial_retention as d
from sim import scout_industrial_pickup as base


def require(condition,reason):
    if not condition:raise ValueError(reason)


def rotate(q,p):
    x,y,z,w=q;a,b,c=p
    tx,ty,tz=2*(y*c-z*b),2*(z*a-x*c),2*(x*b-y*a)
    return a+w*tx+y*tz-z*ty,b+w*ty+z*tx-x*tz,c+w*tz+x*ty-y*tx


def corners(body,case):
    edge=math.inf;floor=math.inf
    for sign in itertools.product((-1.,1.),repeat=3):
        world=[p+b for p,b in zip(case,rotate(case[3:],[v*s/2 for v,s in zip(sign,base.CASE_SIZE)]))]
        floor=min(floor,world[2])
        loc=rotate([-v for v in body[3:6]]+[body[6]],[p-b for p,b in zip(world,body)])
        edge=min(edge,*(w/2-abs(p-c) for p,c,w in zip(loc,d.CENTER,d.INSIDE)))
    return edge,floor


def inspect(folder):
    r=json.loads((folder/"receipt.json").read_bytes());w=(folder/"world.sdf").read_bytes()
    require(r["plan_sha256"]==io.sha(d.DEST/"plan.json") and w==d.make_world(r["step_s"],r["keeper"]),"Source differs")
    require(all(io.sha(folder/name)==h for name,h in r["recorded_sha256"].items()),"Changed sensor record")
    scene=ET.fromstring(w).find("world")
    case=scene.find("model[@name='specimen']")
    require(not case.findall("joint") and not any("specimen" in j.findtext(key,"") for j in scene.iter("joint") for key in ("parent","child"))
            and float(case.findtext("link/inertial/mass"))==1.,"Specimen is attached or mass changed")
    carriage=scene.find("model[@name='impact_cart']")
    require(carriage.findtext("joint/axis/xyz")=="1 0 0" and float(carriage.findtext("link/inertial/mass"))==32.,"Unexpected cart")
    events=io.pairs(e for pkt in json.loads(gzip.decompress((folder/"contact-packets.json.gz").read_bytes()))
                    for e in decode(base64.b64decode(pkt,validate=True)))
    require(events==json.loads(gzip.decompress((folder/"contact-times.json.gz").read_bytes())),"Contact archive differs from solver")
    samples=io.load_rows(folder/"control.ndjson.gz");frames=io.load_rows(folder/"frames.ndjson.gz")
    gates,summary=assess(samples,events)
    require(summary==r["summary"] and gates==r["gates"],"Archived gates differ")
    data=[]
    for i,f in enumerate(frames,1):
        sample=samples[i*4-1]
        require(f["seq"]==i and f["session_id"]==r["run_id"] and f["telemetry"]==sample,"Pose/tick mismatch")
        poses=dict(zip(f["links"],f["poses"],strict=True));body,case=poses["body"],poses["specimen"]
        edge,floor=corners(body,case)
        if edge<sample["minimum_keeper_margin_m"]-1e-9 or floor<sample["minimum_case_ground_m"]-1e-9:raise ValueError("Case corners differ")
        up=rotate(body[3:],(0,0,1))
        require(abs(math.degrees(math.atan2(up[0],up[2]))-sample["pitch_deg"])<=1e-8,"Body angle differs")
        data.append(dict(t=f["time_s"],pitch_deg=sample["pitch_deg"],phase=sample["phase"],cart_x_m=poses["bumper_cart"][0],
                         case_m=case[:3],case_floor_clearance_m=floor,keeper_margin_m=edge,
                         left_strut_rad=sample["strut_angles_rad"][0],right_strut_rad=sample["strut_angles_rad"][1]))
    mass=sum(float(l.findtext("inertial/mass")) for l in scene.findall("model[@name='balance_scout']/link"))
    return dict(run_id=r["run_id"],step_s=r["step_s"],mass_kg=mass,case_kg=1.,gate=gates,summary=summary,
                model=r["model"],poses=r["pose_count"],solve_steps=round(d.DURATION/r["step_s"]),receipt_sha256=io.sha(folder/"receipt.json")),data


def build():
    names=["active-1ms","active-0p5ms","off-1ms","open-1ms"]
    if (d.DEST/"contact-ablation/receipt.json").is_file():names.append("contact-ablation")
    trials={};timeline=None
    for name in names:
        check,frames=inspect(d.DEST/name);trials[name]=check
        if name==names[0]:timeline=frames
    main=trials[names[0]];fine=trials[names[1]]
    peak=abs(main["summary"]["max_abs_tilt_deg"]-fine["summary"]["max_abs_tilt_deg"])
    stop=abs(main["summary"]["continuous_qualified_upright_from_s"]-fine["summary"]["continuous_qualified_upright_from_s"])
    require(all(main["gate"].values()) and main["gate"]==fine["gate"] and
            peak<=d.GATE["repeat_peak_angle_delta_deg"] and stop<=d.GATE["repeat_max_recovery_time_delta_s"],"Reproduction gate failed")
    require(trials["off-1ms"]["gate"]["fallen"] and not trials["off-1ms"]["gate"]["recovered"],"Wheel-only control differs")
    if "contact-ablation" in trials:
        neg=trials["contact-ablation"]
        one=ET.parse(d.DEST/"active-1ms/world.sdf")
        two=ET.parse(d.DEST/"contact-ablation/world.sdf")
        for node in (one,two):
            body=node.find("world/model[@name='balance_scout']/link[@name='body']")
            for part in list(body):
                if part.get("name")=="keeper_aft":body.remove(part)
        require(ET.tostring(one.getroot())==ET.tostring(two.getroot()),"Diagnostic differs in more than aft wall collision/visual")
        require(neg["gate"]==dict(impact=True,fallen=True,contained=False,recovered=True) and neg["summary"]["case_floor_contact_steps"]>0
                and neg["summary"]["impact_s"]==main["summary"]["impact_s"],"Aft-contact ablation failed to isolate a loss")
    return dict(schema="loadwise-industrial-impact-review/1",mode="HOST REFERENCE",model=d.MODEL,parent=base.MODEL,
                run_id=main["run_id"],trials=trials,frames=timeline,repeat_peak_angle_delta_deg=peak,repeat_upright_delta_s=stop,
                disturbance="A freely sliding 32 kg guided cart hits this parked machine in the longitudinal direction.",
                scope="The 1 kg specimen is loose inside a passive transport cradle. The two gripping arms are open.")


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__);cli.add_argument("--write",action="store_true");args=cli.parse_args()
    report=build();path=d.DEST/"review.json"
    if args.write:io.write(path,report)
    else:require(json.loads(path.read_bytes())==report,"Review changed")
    print(json.dumps({k:v["gate"] for k,v in report["trials"].items()}))
