"""Finite wheel efforts and physical cylinder contact witnesses for Endurance v2."""
import math

from gz import math7 as gm
from gazebo_bridge.mission import Rover, clamp
from sim.endurance import SPEC


class EnduranceRover(Rover):
    def apply(self, ecm, curvature, force, hx=None, hy=None):
        hx = SPEC["contact_half_length_m"] if hx is None else hx
        hy = SPEC["contact_half_width_m"] if hy is None else hy
        force = clamp(force, -SPEC["brake_force_n"], SPEC["drive_force_n"])
        moment = force * SPEC["wheel_radius_m"] / 4
        self.last_actuation = {}
        for tag, steer, spin, _ in self.wheels:
            x = hx if tag[0] == "f" else -hx
            y = hy if tag[1] == "l" else -hy
            pos, vel = steer.position(ecm), steer.velocity(ecm)
            target = clamp(math.atan2(curvature*x, 1-curvature*y),
                           -SPEC["steer_limit_rad"], SPEC["steer_limit_rad"])
            applied_steer = 0.
            if pos and vel:
                effort = SPEC["steer_kp_nm_rad"]*(target-pos[0]) - SPEC["steer_kd_nm_s_rad"]*vel[0]
                applied_steer = clamp(effort, -SPEC["steer_effort_nm"], SPEC["steer_effort_nm"])
                steer.set_force(ecm, [applied_steer])
            spin.set_force(ecm, [moment])
            self.last_actuation[tag] = dict(steer_target_rad=target,steer_effort_nm=applied_steer,drive_torque_nm=moment)

    def wheel_observations(self, ecm):
        radius, half_width = SPEC["wheel_radius_m"], SPEC["wheel_width_m"]/2
        readings = []
        for name, steer, _, wheel in self.wheels:
            pose = wheel.world_pose(ecm)
            axis = pose.rot().rotate_vector(gm.Vector3d(0.,1.,0.))
            vertical = axis.z()
            factor = math.sqrt(max(0., 1.-vertical*vertical))
            # The lowest cylinder point is at the appropriate rim when tilted. An
            # exactly level tire has a contact line, represented here by its midpoint.
            arm = gm.Vector3d(0.,0.,0.)
            if factor > 1e-9:
                arm = (axis*vertical-gm.Vector3d(0.,0.,1.))*(radius/factor)
            if abs(vertical) > 1e-8:
                arm -= axis * math.copysign(half_width,vertical)
            velocity = wheel.world_linear_velocity(ecm)
            omega = wheel.world_angular_velocity(ecm)
            slip = None
            if velocity is not None and omega is not None:
                foot_velocity = velocity + omega.cross(arm)
                slip = math.hypot(foot_velocity.x(),foot_velocity.y())
            readings.append(dict(wheel=name, gap_m=pose.pos().z()+arm.z(), contact_speed_mps=slip,
                                 steer_rad=steer.position(ecm)[0] if steer.position(ecm) else 0.))
        return readings

    def contact_kinematics(self, ecm):
        readings = self.wheel_observations(ecm)
        return (max(r["gap_m"] for r in readings),
                max((r["contact_speed_mps"] for r in readings
                     if r["gap_m"] < .002 and r["contact_speed_mps"] is not None), default=0.))
