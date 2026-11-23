"""Drive the free two-wheel scout out of the carrier, through the machines and back in real time."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import secrets
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from gazebo_bridge.balance_dispatch import PLAN, offsets
from gazebo_bridge.balance_trial import gains, reference
from gazebo_bridge.forklift_trial import gz, pose_vector
from gazebo_bridge.leveling_trial import joint_handle
from gazebo_bridge.scout_live import Physics, json_bytes, replace_json
from scripts.provenance import source_sha256
from sim.scout_floor_scene import scene_from_world, world_bindings, world_bytes


def bind_world_links(sdf,ecm):
    world = gz.World(gz.world_entity(ecm))
    result = {}
    for key,(model_name,link_name) in world_bindings(sdf).items():
        model = gz.Model(world.model_by_name(ecm,model_name))
        result[key] = gz.Link(model.link_by_name(ecm,link_name))
    return result


def read_scout_poses(handles,ecm):
    """World-space [x,y,z,qx,qy,qz,qw] per visual link in the order used by the scene."""
    return {name:pose_vector(handle,ecm) for name,handle in handles.items()}


class DispatchPhysics(Physics):
    # Reuse physical stepping, continuous zero-order joint effort and exception propagation.
    def __init__(self,sdf_path,step,plan):
        self.sdf = sdf_path.read_bytes()
        self.step,self.plan = step,plan
        self.control_stride = round(plan["control_period_s"]/step)
        self.links,self.joints,self.efforts = {},{},{}
        self.error,self.observation,self.sample_tick,self.last_tick = None,None,None,-1
        self.gain = gains(plan)
        self.limit = plan["controller"]["per_wheel_torque_limit_nm"]
        visuals = scene_from_world(self.sdf)["links"]
        self.deck = next(v for l in visuals if l["name"]=="mother" for v in l["visuals"] if v["name"]=="deck")
        self.fixture = gz.TestFixture(str(sdf_path.resolve()))
        self.fixture.on_pre_update(self.update)
        self.fixture.finalize()
        self.server = self.fixture.server()

    def connect(self,ecm):
        self.links = bind_world_links(self.sdf,ecm)
        for k in ("body","left","right"):
            self.links[k].enable_velocity_checks(ecm)
        world = gz.World(gz.world_entity(ecm))
        model = gz.Model(world.model_by_name(ecm,"balance_scout"))
        for k in ("left_drive","right_drive"):
            self.joints[k] = joint_handle(model,k,ecm)
            self.efforts[k] = 0.

    def control(self,t,ecm,measure):
        x = sum(self.links[s].world_pose(ecm).pos().x() for s in ("left","right"))/2
        vx = sum(self.links[s].world_linear_velocity(ecm).x() for s in ("left","right"))/2
        body = self.links["body"]
        pitch = body.world_pose(ecm).rot().pitch()
        pitch_rate = body.world_angular_velocity(ecm).y()
        phase,xref,vref = reference(t,self.plan["trajectory"])
        effort = -sum(k*v for k,v in zip(self.gain,(x-xref,vx-vref,pitch,pitch_rate)))/2
        effort = max(-self.limit,min(self.limit,effort))
        self.efforts["left_drive"] = self.efforts["right_drive"] = effort
        if not measure:
            return
        poses = read_scout_poses(self.links,ecm)
        g = self.plan["geometry"]
        lo,hi = offsets(poses["body"],(0,0,g["com_above_axle_m"]),g["body_size_m"])
        for i in range(3):
            lo[i]=min(lo[i],*(poses[k][i]-g["wheel_radius_m"] for k in ("left","right")))
            hi[i]=max(hi[i],*(poses[k][i]+g["wheel_radius_m"] for k in ("left","right")))
        dl,dh = offsets(poses["mother"],self.deck["pose"][:3],self.deck["size"])
        under_deck = all(lo[i]<=dh[i] and hi[i]>=dl[i] for i in (0,1))
        start,end = self.plan["fixture"]["wall_interval_x_m"]
        inside = lo[0]<=end and hi[0]>=start
        edge = self.plan["fixture"]["wall_gap_m"]/2
        telemetry = dict(axle_x_m=x,axle_y_m=(poses["left"][1]+poses["right"][1])/2,axle_vx_mps=vx,
                         target_x_m=xref,target_vx_mps=vref,pitch_deg=math.degrees(pitch),pitch_rate_radps=pitch_rate,
                         deck_clearance_m=dl[2]-hi[2] if under_deck else None,
                         corridor_gap_m=min(edge-hi[1],lo[1]+edge) if inside else None)
        for s in ("left","right"):
            joint=self.joints[s+"_drive"]
            telemetry[s+"_torque_nm"]=effort
            telemetry[s+"_angle_rad"]=joint.position(ecm)[0]
            telemetry[s+"_omega_radps"]=joint.velocity(ecm)[0]
        self.observation = dict(time_s=t,phase=phase,links=list(poses),poses=list(poses.values()),telemetry=telemetry)


def stream_fixture(out,mode,step,start_paused,horizon,sdf,physics_factory):
    """Pace a fixture with .advance(tick). The first publish is a measured .01 s pose."""
    out=Path(out)
    out.mkdir(parents=True,exist_ok=False)
    pause,stop=out/"pause",out/"stop"
    if start_paused:
        pause.touch()
    sid="scout-floor-"+secrets.token_hex(8)
    os.environ["GZ_PARTITION"]=sid
    sdf_path=out/"world.sdf"
    sdf_path.write_bytes(sdf)
    replace_json(out/"geometry.json",scene_from_world(sdf))
    meta={"schema":"loadwise-scout-floor-live/1","session_id":sid,"case":mode,"step_s":step,
          "horizon_s":horizon,"control_period_s":.01}
    observation,sequence,count={},0,0
    began=first_wall=None
    total_pause,pauses=0.,0
    status="error"

    def publish(state):
        nonlocal sequence
        sequence+=1
        frame={**meta,**observation,"seq":sequence,"status":state}
        replace_json(out/"latest.json",frame)
        return frame

    try:
        physics=physics_factory(sdf_path)
        tick=round(.01/step); stride=round(.04/step); end=round(horizon/step)
        with (out/"frames.ndjson").open("xb") as journal:
            while True:
                observation=physics.advance(tick)
                if first_wall is None:
                    first_wall=time.monotonic()
                    began=first_wall-tick*step
                state="complete" if tick==end else ("paused" if pause.exists() else "running")
                journal.write(json_bytes(publish(state)))
                count+=1
                if tick==end:
                    status="complete"
                    break
                tick=min(end,(tick//stride+1)*stride)
                while not stop.exists():
                    if pause.exists():
                        if state!="paused":
                            publish("paused")
                        paused_at=time.monotonic();pauses+=1
                        while pause.exists() and not stop.exists():
                            time.sleep(.015)
                        elapsed=time.monotonic()-paused_at
                        total_pause+=elapsed;began+=elapsed
                        if stop.exists():
                            break
                        publish("running")
                        state="running"
                    remaining=began+tick*step-time.monotonic()
                    if remaining<=0:
                        break
                    time.sleep(min(.010,remaining))
                if stop.exists():
                    status="stopped"
                    break
    except Exception as exc:
        observation={**observation,"error":str(exc)}
        raise
    finally:
        publish(status)
        filenames=("frames.ndjson","latest.json","world.sdf","geometry.json")
        receipt={**meta,"status":status,"physical_samples":count,"last_time_s":observation.get("time_s"),
                 "engine":"Gazebo Sim 8 / DART","producer":"host 100 Hz","publication_hz":25,
                 "pause_count":pauses,"paused_wall_s":total_pause,
                 "active_physics_wall_s":time.monotonic()-first_wall-total_pause if first_wall else None,
                 "source_sha256_lf":{p:source_sha256(ROOT/p) for p in
                    ("gazebo_bridge/scout_floor_live.py","sim/scout_floor_scene.py","gazebo_bridge/balance_trial.py")},
                 "artifact_sha256":{name:hashlib.sha256((out/name).read_bytes()).hexdigest() for name in filenames if (out/name).exists()}}
        replace_json(out/"receipt.json",receipt)
        print(json.dumps(receipt),flush=True)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--case",choices=("dispatch","terrain"),default="dispatch")
    cli.add_argument("--step",type=float,choices=(.002,.001),default=.002)
    cli.add_argument("--out",type=Path,required=True)
    cli.add_argument("--start-paused",action="store_true")
    opts=cli.parse_args()
    plan=json.loads(PLAN.read_bytes())
    stream_fixture(opts.out,opts.case,opts.step,opts.start_paused,plan["horizon_s"],world_bytes(opts.case,opts.step),
                   lambda sdf_path:DispatchPhysics(sdf_path,opts.step,plan))
