"""Record the Gazebo world transform of each articulated link from the active physics fixture."""
import gzip
import hashlib
import json
import math

from gz import sim8 as gz

LINK_ORDER = ["base", *(part + "_" + corner for corner in ("fl", "fr", "rl", "rr")
                        for part in ("knuckle", "wheel"))]


class PoseCapture:
    def __init__(self, ecm):
        world = gz.World(gz.world_entity(ecm))
        model = gz.Model(world.model_by_name(ecm, "rover"))
        self.links = [gz.Link(model.link_by_name(ecm, name)) for name in LINK_ORDER]
        self.frames = []

    def observe(self, ecm, step, tick, time_s):
        if step != len(self.frames):
            raise RuntimeError("Missing Gazebo physics step in replay")
        poses = []
        for link in self.links:
            pose = link.world_pose(ecm)
            if pose is None:
                raise RuntimeError("Gazebo link has no world pose")
            p, q = pose.pos(), pose.rot()
            values = (p.x(), p.y(), p.z(), q.x(), q.y(), q.z(), q.w())
            if not all(math.isfinite(v) for v in values) or abs(sum(v*v for v in values[3:]) - 1) > 1e-8:
                raise RuntimeError("Invalid Gazebo link pose")
            poses.append(values)
        self.frames.append(dict(step=step, tick=tick, time_s=time_s, poses=poses))

    def save(self, folder, mission):
        path = folder / "poses.json.gz"
        data = dict(schema="loadwise-gazebo-world-poses/1", run_id=mission["run_id"], profile=mission["profile"],
                    policy=mission["policy"], frame="world", units="m",
                    pose_components=["x", "y", "z", "qx", "qy", "qz", "qw"], link_order=LINK_ORDER,
                    physics_step_s=mission["step_s"], settle_s=0.5, world_sha256=mission["world_sha256"],
                    frames=self.frames)
        if "model_id" in mission:
            data.update(model_id=mission["model_id"], model_sha256=mission["model_sha256"])
        with gzip.open(path, "wt", encoding="utf-8", compresslevel=5) as out:
            json.dump(data, out, allow_nan=False, separators=(",", ":"))
        return dict(file=path.name, sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                    frames=len(self.frames), link_count=len(self.links), first_time_s=self.frames[0]["time_s"],
                    last_time_s=self.frames[-1]["time_s"], source="gz.sim8.Link.world_pose in physics pre-update")
