"""Run an unloaded tare or held-out 5 g reference on the factory pickup support."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import secrets
import sys
import tempfile
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
PLAN = ROOT/"results/scout-live/scale-calibration/plan.json"


def calibration_world(step, empty):
    from sim.scout_floor_handling import handling_world
    from sim.scout_scale import set_payload_mass
    from sim.scout_world import contact_sensor
    sdf=handling_world(step)
    root=ET.fromstring(sdf if empty else set_payload_mass(sdf,5))
    scene=root.find("world")
    if empty:
        scene.remove(scene.find("model[@name='specimen']"))
    contact_sensor(scene.find("model[@name='source_table']/link[@name='source']"),"support")
    contact_sensor(scene.find("model[@name='balance_scout']/link[@name='left']"),"tire")
    return ET.tostring(root,encoding="utf-8")


def run(out, empty, step):
    from gazebo_bridge.crossing_contacts import ContactRecorder
    from gazebo_bridge.forklift_trial import gz,pose_vector
    from gazebo_bridge.leveling_trial import joint_handle
    from gazebo_bridge.scout_live import Physics
    from scripts.provenance import source_sha256
    from sim.scout_floor_handling import PLAN as HANDLING
    from sim.scout_scale import PlatformScale

    config=json.loads(PLAN.read_bytes())
    os.environ["GZ_PARTITION"]="scout-scale-"+secrets.token_hex(8)
    out.mkdir(parents=True,exist_ok=False)
    sdf=out/"world.sdf"
    sdf.write_bytes(calibration_world(step,empty))
    recorder=ContactRecorder()
    gravity=-float(ET.parse(sdf).findtext("world/gravity").split()[2])
    scale=PlatformScale(gravity)
    observations=[]

    class Bench(Physics):
        def connect(self,ecm):
            world=gz.World(gz.world_entity(ecm))
            scout=gz.Model(world.model_by_name(ecm,"balance_scout"))
            for n in ("body","left","right"):
                self.links[n]=gz.Link(scout.link_by_name(ecm,n))
                self.links[n].enable_velocity_checks(ecm)
            source=gz.Model(world.model_by_name(ecm,"source_table"))
            self.links["source"]=gz.Link(source.link_by_name(ecm,"source"))
            if not empty:
                specimen=gz.Model(world.model_by_name(ecm,"specimen"))
                self.links["specimen"]=gz.Link(specimen.link_by_name(ecm,"specimen"))
            for name in ["left_drive","right_drive"]+[a+"_"+s for s in ("l","r") for a in ("raise","close","extend")]:
                self.joints[name]=joint_handle(scout,name,ecm)
                self.efforts[name]=0.

        def control(self,t,ecm,measure):
            super().control(t,ecm,False)
            observations.append({"time_s":t,"source":pose_vector(self.links["source"],ecm),
                                 "item":None if empty else pose_vector(self.links["specimen"],ecm)})
            scale.update(recorder,t)

    bench=Bench(sdf,step,"open",json.loads(HANDLING.read_bytes()))
    require=bench.server.run(True,round(config["horizon_s"]/step)+1,False)
    if not require or bench.error:
        raise RuntimeError("Gazebo scale trial did not finish") from bench.error
    with tempfile.TemporaryDirectory(prefix="loadwise-scale-") as tmp:
        journal=recorder.finish(Path(tmp))
        (out/"contact-packets.json.gz").write_bytes((Path(tmp)/"contact-packets.json.gz").read_bytes())
    scale.update(recorder,observations[-1]["time_s"])
    (out/"scale.json").write_bytes((json.dumps(scale.report(),indent=2)+"\n").encode())
    (out/"poses.json.gz").write_bytes(gzip.compress(json.dumps(observations,separators=(",",":")).encode(),mtime=0))
    files=("world.sdf","poses.json.gz","contact-packets.json.gz","scale.json")
    sources=("gazebo_bridge/scout_scale_calibration.py","gazebo_bridge/scout_live.py","gazebo_bridge/crossing_contacts.py",
             "sim/scout_floor_handling.py","sim/scout_scale.py")
    record={"schema":"loadwise-calibration-run/1","session":os.environ["GZ_PARTITION"],"case":"tare" if empty else "reference",
            "step_s":step,"horizon_s":observations[-1]["time_s"],"control_samples":len(observations),
            "contact_packets":journal["message_count"],"plan_sha256":source_sha256(PLAN),
            "source_sha256_lf":{n:source_sha256(ROOT/n) for n in sources},
            "artifact_sha256":{n:hashlib.sha256((out/n).read_bytes()).hexdigest() for n in files}}
    (out/"receipt.json").write_bytes((json.dumps(record,indent=2)+"\n").encode())
    print(record["case"],step,scale.result,flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case",choices=("tare","reference"),required=True)
    parser.add_argument("--step",choices=(.001,.002),type=float,required=True)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    run(args.out,args.case=="tare",args.step)

