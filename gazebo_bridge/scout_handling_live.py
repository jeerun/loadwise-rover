"""Run a free two-wheel scout with two lipped hands through the factory holding a loose sample."""
import argparse
import gzip
import hashlib
import json
import math
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from gazebo_bridge.crossing_contacts import ContactRecorder
from gazebo_bridge.forklift_trial import gz,pose_vector
from gazebo_bridge.leveling_trial import joint_handle
from gazebo_bridge.scout_floor_live import bind_world_links,stream_fixture
from gazebo_bridge.scout_live import LINKS,Physics,json_bytes,replace_json
from scripts.provenance import source_sha256
from sim.scout_floor_handling import PLAN,handling_world
from sim.scout_scale import PlatformScale,set_payload_mass


class FactoryHands(Physics):
    """Use the qualified 100 Hz balance/raise/extend/grip loop for both matched policies."""
    def __init__(self,sdf_path,step,mode,plan,log):
        self.sdf=sdf_path.read_bytes()
        self.log=log
        self.high_rate_samples=0
        self.contacts=ContactRecorder()
        gravity=tuple(map(float,ET.fromstring(self.sdf).findtext("world/gravity").split()))
        self.scale=PlatformScale(math.sqrt(sum(accel*accel for accel in gravity)))
        super().__init__(sdf_path,step,"both" if mode=="handling" else "open",plan)

    def connect(self,ecm):
        self.links=bind_world_links(self.sdf,ecm)
        for key in ("body","left","right","specimen"):
            self.links[key].enable_velocity_checks(ecm)
        world=gz.World(gz.world_entity(ecm))
        scout=gz.Model(world.model_by_name(ecm,"balance_scout"))
        names=["left_drive","right_drive"]+[axis+"_"+side for side in ("l","r") for axis in ("raise","extend","close")]
        for key in names:
            self.joints[key]=joint_handle(scout,key,ecm)
            self.efforts[key]=0.

    def control(self,t,ecm,measure):
        # The live rig exposes the 100 Hz command sample before its next finite held effort.
        super().control(t,ecm,True)
        record=self.observation
        poses=dict(zip(LINKS,record["poses"],strict=True))
        for key,link in self.links.items():
            if key not in poses:
                poses[key]=pose_vector(link,ecm)
        record["links"]=list(self.links)
        record["poses"]=[poses[key] for key in self.links]
        record["telemetry"]["axle_y_m"]=(poses["left"][1]+poses["right"][1])/2
        record["telemetry"].update(self.scale.update(self.contacts,t))
        self.log.write(json_bytes(record))
        self.high_rate_samples+=1
        if not measure:
            self.observation=None


def run(out,mode,step,paused,mass_g=2):
    plan=json.loads(PLAN.read_bytes())
    sources=("gazebo_bridge/scout_handling_live.py","gazebo_bridge/scout_live.py","gazebo_bridge/scout_place_trial.py",
             "gazebo_bridge/scout_floor_live.py","gazebo_bridge/crossing_contacts.py","gazebo_bridge/balance_trial.py",
             "sim/scout_floor_handling.py","sim/scout_floor_scene.py","sim/scout_place.py","sim/scout_scale.py")
    world=handling_world(step)
    if mass_g!=2:
        world=set_payload_mass(world,mass_g)
    source_hashes={name:source_sha256(ROOT/name) for name in sources}
    physics=None
    log=None

    def build(sdf):
        nonlocal physics,log
        log=gzip.open(out/"control.ndjson.gz","xb")
        physics=FactoryHands(sdf,step,mode,plan,log)
        return physics

    try:
        stream_fixture(out,mode,step,paused,plan["horizon_s"],world,build)
    finally:
        if log is not None:
            log.close()
        if physics is not None:
            contact=physics.contacts.finish(out)
            receipt=json.loads((out/"receipt.json").read_bytes())
            replace_json(out/"scale.json",physics.scale.report())
            hashes={key:hashlib.sha256((out/key).read_bytes()).hexdigest() for key in
                    ("control.ndjson.gz","contact-packets.json.gz","world.sdf","frames.ndjson","geometry.json","receipt.json","scale.json")}
            replace_json(out/"handling.json",{"schema":"loadwise-live-factory-hands/1","session_id":receipt["session_id"],
                          "mode":mode,"step_s":step,"control_period_s":plan["control_period_s"],"status":receipt["status"],
                          "configured_specimen_mass_g":mass_g,
                          "high_rate_samples":physics.high_rate_samples,"contact_packets":contact["message_count"],
                          "contact_topic":contact["topic"],"base_plan_sha256_lf":source_sha256(PLAN),
                          "mass_study_sha256_lf":source_sha256(ROOT/"results/scout-live/payload-weights/plan.json"),
                          "source_sha256_lf":source_hashes,"artifact_sha256":hashes})


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--case",choices=("handling","handling-open"),default="handling")
    cli.add_argument("--out",type=Path,required=True)
    cli.add_argument("--step",type=float,choices=(.001,.002),default=.002)
    cli.add_argument("--mass-g",type=int,choices=(2,4,8),default=2,help="Set the physical specimen mass and inertia")
    cli.add_argument("--start-paused",action="store_true")
    opt=cli.parse_args()
    run(opt.out,opt.case,opt.step,opt.start_paused,opt.mass_g)
