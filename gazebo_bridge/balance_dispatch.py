"""Dispatch the self-balancing scout through the archived clear inspection passage."""
import argparse
import json
import math
from pathlib import Path
import sys
import tempfile
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from gazebo_bridge.balance_trial import trial
from gazebo_bridge.crossing_contacts import ContactRecorder
from gazebo_bridge.forklift_trial import digest,gz,pose_vector,write_json
from sim.balancing_scout import assemble
from sim.scout_world import contact_sensor

PLAN=ROOT/"results/balance-scout/dispatch-plan.json"


def offsets(p,center,size):
    """World coordinates and half-extents of a rotated box from a recorded unit quaternion."""
    x,y,z,qx,qy,qz,qw=p
    R=((1-2*(qy*qy+qz*qz),2*(qx*qy-qw*qz),2*(qx*qz+qw*qy)),
       (2*(qx*qy+qw*qz),1-2*(qx*qx+qz*qz),2*(qy*qz-qw*qx)),
       (2*(qx*qz-qw*qy),2*(qy*qz+qw*qx),1-2*(qx*qx+qy*qy)))
    centr=[v+sum(c*s for c,s in zip(row,center)) for v,row in zip((x,y,z),R)]
    half=[sum(abs(c)*s*.5 for c,s in zip(row,size)) for row in R]
    return [v-h for v,h in zip(centr,half)],[v+h for v,h in zip(centr,half)]


def run(out,step):
    plan=json.loads(PLAN.read_bytes())
    source=ROOT/plan["fixture"]["source_world_pattern"].format(step_ms=round(step*1000))
    sdf=ET.fromstring(source.read_bytes());scene=sdf.find("world")
    scene.remove(scene.find("model[@name='scout']"));scout=assemble(scene,plan)
    scene.set("name","balanced_dispatch")
    ET.SubElement(scene.find("plugin[@name='gz::sim::systems::Physics']"),"engine").text="gz-physics-dartsim-plugin"
    contact_sensor(scout.find("link[@name='body']"),"shell")
    left=scout.find("link[@name='left']");contact_sensor(left,"tire")
    ET.SubElement(left.find("sensor"),"update_rate").text="10"
    deck=scene.find("model[@name='rover']/link[@name='base']/collision[@name='deck']")
    deck_center=list(map(float,deck.findtext("pose").split()[:3]));deck_size=list(map(float,deck.findtext("geometry/box/size").split()))
    prev=None;g=plan["geometry"];radius=g["wheel_radius_m"]
    def observe(ecm,poses,row):
        nonlocal prev
        if prev is None:
            world=gz.World(gz.world_entity(ecm))
            model=gz.Model(world.model_by_name(ecm,"rover"));prev=gz.Link(model.link_by_name(ecm,"base"))
        mom=pose_vector(prev,ecm);dlo,dhi=offsets(mom,deck_center,deck_size)
        lo,hi=offsets(poses[0],[0,0,g["com_above_axle_m"]],g["body_size_m"])
        lo=[min(lo[i],poses[1][i]-radius,poses[2][i]-radius) for i in range(3)]
        hi=[max(hi[i],poses[1][i]+radius,poses[2][i]+radius) for i in range(3)]
        for k,v in zip(("x","y","z","qx","qy","qz","qw"),mom):row["mother_"+k]=v
        row["scout_min_x_m"],row["scout_max_x_m"]=lo[0],hi[0]
        row["scout_min_y_m"],row["scout_max_y_m"]=lo[1],hi[1];row["scout_top_m"]=hi[2]
        row["deck_underside_m"]=dlo[2]
        row["deck_clearance_m"]=dlo[2]-hi[2] if lo[0]<=dhi[0] and hi[0]>=dlo[0] and lo[1]<=dhi[1] and hi[1]>=dlo[1] else ""
        a,b=plan["fixture"]["wall_interval_x_m"];edge=plan["fixture"]["wall_gap_m"]/2
        row["corridor_gap_m"]=min(edge-hi[1],lo[1]+edge) if lo[0]<=b and hi[0]>=a else ""
    rec=ContactRecorder()
    trial(out,"active",step,study_plan=PLAN,world=ET.tostring(sdf,encoding="utf-8"),
          additional_sources=("gazebo_bridge/balance_dispatch.py","gazebo_bridge/crossing_contacts.py","sim/scout_world.py"),observer=observe)
    with tempfile.TemporaryDirectory(prefix="loadwise-balance-contact-") as temp:
        capture=rec.finish(Path(temp));counts={}
        for e in capture["contacts"]:
            k=tuple(sorted((e["collision1"]["name"],e["collision2"]["name"])))
            count,first,last=counts.get(k,(0,math.inf,-math.inf))
            counts[k]=(count+1,min(first,e["sim_s"]),max(last,e["sim_s"]))
        (out/"contact-packets.json.gz").write_bytes((Path(temp)/"contact-packets.json.gz").read_bytes())
    write_json(out/"contact-summary.json",{"topic":capture["topic"],"messages":capture["message_count"],"packets_sha256":capture["packets_sha256"],
        "pairs":[{"names":list(k),"count":v[0],"first_s":v[1],"last_s":v[2]} for k,v in sorted(counts.items())]})
    path=out/"mission.json";mission=json.loads(path.read_bytes());mission["passage_source"]=source.relative_to(ROOT).as_posix()
    mission["passage_sha256"]=digest(source);mission["artifact_sha256"].update({k:digest(out/k) for k in ("contact-packets.json.gz","contact-summary.json")})
    write_json(path,mission)
    print("Contact pairs",counts,flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--step",type=float,choices=(.001,.002),required=True)
    p.add_argument("--out",type=Path,required=True);a=p.parse_args();run(a.out,a.step)
