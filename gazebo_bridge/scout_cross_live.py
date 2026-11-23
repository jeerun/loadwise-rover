"""A two-wheel scout reacts to a moving, force-driven trolley in the dispatch world."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gazebo_bridge.balance_trial import gains, reference
from gazebo_bridge.crossing_contacts import ContactRecorder, decode
from gazebo_bridge.forklift_trial import gz
from gazebo_bridge.leveling_trial import joint_handle
from gazebo_bridge.scout_floor_live import bind_world_links, read_scout_poses, stream_fixture
from sim.scout_crossing import BODY, CART_X, SPEED, START_S, START_Y
from sim.scout_floor_scene import world_bytes
from scripts.provenance import source_sha256

PLAN = json.loads((ROOT / "results/balance-scout/dispatch-plan.json").read_bytes())


def clamp(value, low, high):
    return max(low, min(value, high))


def lane_goal(x, active, recenter):
    """Path tangent and lateral displacement in the clear space between machines and station."""
    if not active:
        return 0., 0.
    start, length, offset = 1.70, .34, .208
    u = clamp((x-start)/length, 0., 1.)
    blend = u*u*(3-2*u)
    if not recenter:
        return offset*blend, offset*6*u*(1-u)/length
    return_length = .31
    v = clamp((x-CART_X)/return_length,0.,1.)
    return offset*(1-v*v*(3-2*v)), -offset*6*v*(1-v)/return_length


class Crossing:
    def __init__(self, sdf_file, step, mode):
        self.sdf = sdf_file.read_bytes()
        self.step = step
        self.mode = mode
        self.stride = round(.01/step)
        self.gain = gains(PLAN)
        self.max_torque = PLAN["controller"]["per_wheel_torque_limit_nm"]
        self.handles = {}
        self.efforts = {}
        self.encoders = {}
        self.last_tick = -1
        self.next_tick = 0
        self.observation = None
        self.error = None
        self.conflict = False
        self.recenter = False
        self.max_yaw_rate = 0.
        self.max_pitch = 0.
        self.max_axle_x = 0.
        self.min_cart_gap = math.inf
        self.contacts = ContactRecorder()
        self.processed = 0
        self.hit_time = None
        self.floor_witness = False
        self.fixture = gz.TestFixture(str(sdf_file.resolve()))
        self.fixture.on_pre_update(self.update)
        self.fixture.finalize()
        self.server = self.fixture.server()

    def connect(self, ecm):
        self.handles = bind_world_links(self.sdf, ecm)
        for name in ("body", "left", "right", "trolley"):
            self.handles[name].enable_velocity_checks(ecm)
        world = gz.World(gz.world_entity(ecm))
        robot = gz.Model(world.model_by_name(ecm, "balance_scout"))
        cart = gz.Model(world.model_by_name(ecm, "cross_trolley"))
        self.encoders = {key: joint_handle(robot, key+"_drive", ecm) for key in ("left", "right")}
        self.encoders["cart"] = joint_handle(cart, "guide", ecm)
        self.efforts = dict.fromkeys(self.encoders, 0.)

    def sample_contacts(self):
        with self.contacts.lock:
            new = self.contacts.packets[self.processed:]
            self.processed = len(self.contacts.packets)
        for packet in new:
            for c in decode(packet):
                pair = {c[k]["name"].split("::")[-1] for k in ("collision1", "collision2")}
                if "trolley_shell" in pair and pair.intersection({"shell", "tire"}):
                    if self.hit_time is None:
                        self.hit_time = c["sim_s"]
                if "ground" in pair and "tire" in pair:
                    self.floor_witness = True

    def observe(self, t, ecm, publish):
        wheel_pos = [self.handles[name].world_pose(ecm).pos() for name in ("left", "right")]
        wheel_vel = [self.handles[name].world_linear_velocity(ecm) for name in ("left", "right")]
        x, y = (sum(getattr(obj, axis)() for obj in wheel_pos)/2 for axis in ("x", "y"))
        vx, vy = (sum(getattr(obj, axis)() for obj in wheel_vel)/2 for axis in ("x", "y"))
        z = sum(obj.z() for obj in wheel_pos)/2
        body = self.handles["body"]
        rot = body.world_pose(ecm).rot()
        pitch, yaw = rot.pitch(), rot.yaw()
        angular = body.world_angular_velocity(ecm)
        cy, sy = math.cos(yaw), math.sin(yaw)
        trolley = self.handles["trolley"]
        cart_y = trolley.world_pose(ecm).pos().y()
        cart_speed = trolley.world_linear_velocity(ecm).y()
        travel = clamp((t-START_S)*SPEED, 0., 2*START_Y)
        desired_v = -SPEED if 0 < travel < 2*START_Y else 0.
        self.efforts["cart"] = clamp(18*(START_Y-travel-cart_y)+5*(desired_v-cart_speed), -.65, .65)

        phase, ref_x, ref_v = reference(t, PLAN["trajectory"])
        if phase == "outbound" and vx > .08:
            lookahead = (CART_X-x)/vx
            if 0 < lookahead < 2.1 and abs(cart_y+cart_speed*lookahead-y) < .24:
                self.conflict = True
        if self.conflict and x >= CART_X and y-cart_y>=.16:
            self.recenter = True
        y_ref, slope = lane_goal(x, self.mode == "crossing" and self.conflict and phase=="outbound",self.recenter)
        # Reverse travel needs the opposite steering sign to reduce a positive lateral error.
        direction = -1 if phase == "return" else 1
        yaw_ref = clamp(math.atan(slope)+direction*math.atan2(y_ref-y, .15), -1.03, 1.03)
        heading_error = math.atan2(math.sin(yaw_ref-yaw), math.cos(yaw_ref-yaw))
        yaw_rate = angular.z()
        yaw_goal = clamp(7*heading_error, -3.5, 3.5)
        yaw_split = .004*(yaw_goal-yaw_rate)
        forward_speed = vx*cy+vy*sy
        along_error = (x-ref_x)*cy+(y-y_ref)*sy
        pitch_rate = angular.y()*cy-angular.x()*sy
        balanced = -.5*sum(k*v for k,v in zip(self.gain, (along_error, forward_speed-ref_v*math.hypot(1,slope), pitch, pitch_rate)))
        common = clamp(balanced, -self.max_torque, self.max_torque)
        available = self.max_torque-abs(common)
        split = clamp(yaw_split, -available, available)
        self.efforts["left"] = common-split
        self.efforts["right"] = common+split
        # Bounding box includes the two spherical tire proxies and the rotating shell.
        hx = max(abs(wheel_pos[0].x()-x)+.024, abs(cy)*.038+abs(sy)*.064)+.005
        hy = max(abs(wheel_pos[0].y()-y)+.024, abs(sy)*.038+abs(cy)*.064)+.005
        cart_gap = max(abs(x-CART_X)-hx-BODY[0]/2, abs(y-cart_y)-hy-BODY[1]/2)
        self.min_cart_gap = min(self.min_cart_gap, cart_gap)
        self.max_pitch = max(self.max_pitch, abs(math.degrees(pitch)))
        self.max_yaw_rate = max(self.max_yaw_rate, abs(math.degrees(yaw_rate)))
        self.max_axle_x = max(self.max_axle_x, x)
        self.sample_contacts()
        if publish:
            telemetry = dict(axle_x_m=x,axle_y_m=y,axle_vx_mps=vx,target_vx_mps=ref_v,axle_z_m=z,pitch_deg=math.degrees(pitch),yaw_deg=math.degrees(yaw),
                             yaw_rate_degps=math.degrees(yaw_rate),speed_mps=forward_speed,target_x_m=ref_x,
                             target_speed_mps=ref_v,target_y_m=y_ref,trolley_y_m=cart_y,trolley_vy_mps=cart_speed,
                             crossing_conflict=self.conflict,recenter=self.recenter,cart_gap_m=cart_gap,min_cart_gap_m=self.min_cart_gap,
                             cart_contact=self.hit_time is not None,first_cart_contact_s=self.hit_time,
                             max_abs_pitch_deg=self.max_pitch,max_abs_yaw_rate_degps=self.max_yaw_rate,
                             max_axle_x_m=self.max_axle_x,floor_witness=self.floor_witness)
            for name in ("left","right"):
                telemetry[name+"_omega_radps"] = self.encoders[name].velocity(ecm)[0]
                telemetry[name+"_torque_nm"] = self.efforts[name]
            self.observation = dict(time_s=t, phase=phase, links=list(self.handles),
                                    poses=list(read_scout_poses(self.handles,ecm).values()),telemetry=telemetry)

    def update(self, info, ecm):
        if self.error is not None:
            return
        try:
            tick = int(info.iterations)-1
            if not self.handles:
                self.connect(ecm)
            if not self.encoders["left"].velocity(ecm):
                if tick > 2:
                    raise RuntimeError("Missing wheel encoder")
                return
            if tick % self.stride == 0:
                self.observe(tick*self.step,ecm,tick == self.next_tick)
            for key,joint in self.encoders.items():
                joint.set_force(ecm,[self.efforts[key]])
        except Exception as exc:
            self.error = exc

    def advance(self,tick):
        self.next_tick,self.observation = tick,None
        if not self.server.run(True,tick-self.last_tick,False):
            raise RuntimeError("Gazebo interrupted the crossing")
        self.last_tick = tick
        if self.error:
            raise self.error
        if self.observation is None:
            raise RuntimeError(f"Missing crossing sample at tick {tick}")
        return self.observation


def run(out,mode,step,paused):
    workers = []
    sources = ("gazebo_bridge/scout_cross_live.py","gazebo_bridge/scout_floor_live.py","gazebo_bridge/balance_trial.py",
               "gazebo_bridge/crossing_contacts.py","sim/scout_crossing.py","sim/scout_floor_scene.py")
    source_hashes = {n:source_sha256(ROOT/n) for n in sources}
    plans = ("results/scout-live/crossing-plan.json","results/scout-live/crossing/revision.json",
             "results/balance-scout/dispatch-plan.json")
    plan_hashes = {n:hashlib.sha256((ROOT/n).read_bytes().replace(b"\r\n",b"\n")).hexdigest() for n in plans}
    def start(sdf_file):
        physics = Crossing(sdf_file,step,mode)
        workers.append(physics)
        return physics
    try:
        stream_fixture(out,mode,step,paused,PLAN["horizon_s"],world_bytes(mode,step),start)
    finally:
        if workers:
            record = workers[0].contacts.finish(out)
            pairs = {}
            for c in record["contacts"]:
                names = " / ".join(sorted(c[key]["name"] for key in ("collision1","collision2")))
                pairs[names] = pairs.get(names,0)+1
            receipt=json.loads((out/"receipt.json").read_bytes())
            (out/"crossing_contacts.json").write_text(json.dumps({"messages":record["message_count"],"pairs":pairs,
                    "session_id":receipt["session_id"],"source_sha256_lf":source_hashes,"plan_sha256_lf":plan_hashes,
                    "frames_sha256":receipt["artifact_sha256"]["frames.ndjson"],"world_sha256":receipt["artifact_sha256"]["world.sdf"],
                    "packet_sha256":record["packets_sha256"]},indent=2),encoding="utf-8")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--case",choices=("crossing","straight"),default="crossing")
    p.add_argument("--start-paused",action="store_true")
    p.add_argument("--step",type=float,choices=(.001,.002),default=.002)
    a=p.parse_args()
    run(a.out,a.case,a.step,a.start_paused)
