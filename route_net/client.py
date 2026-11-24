"""LW2 simulator client. The shared LW1 lease checks run before applying route commands."""
import math
from runtime.wire import Actuator, GovernorLink


class RouteActuator(Actuator):
    reasons = {"CLEAR", "TURN", "DOCK", "INFEASIBLE", "NOMINAL", "INVALID", "REARM",
               "STALE_SENSOR", "STALE_PLANNER"}
    moving_reasons = {"CLEAR", "TURN", "DOCK", "NOMINAL"}

    def __init__(self, policy, drive_max=2.5, brake_max=200/48):
        super().__init__()
        self.policy = policy
        self.drive_max = drive_max
        self.brake_max = brake_max
        self.requests = {}
        self._stop("NO_COMMAND")

    def _stop(self, reason):
        self.target = self.curvature = self.drive = 0.
        self.brake, self.accel = 2., -2.
        self.steer_reason = "STOP"
        self.reason = reason

    def expire(self, now):
        super().expire(now)
        if now >= self.deadline:
            self._stop("HOST_EXPIRED")

    def ingest(self, fields, now):
        if len(fields) != 17 or fields[16] != self.policy:
            return "FORMAT"
        try:
            seq = int(fields[4])
            curvature, drive, brake, accel = map(float, fields[11:15])
        except ValueError:
            return "FORMAT"
        if seq not in self.requests:
            return "OLD_OR_UNKNOWN"
        steer = fields[15]
        requested = self.requests[seq]
        if (not all(math.isfinite(v) for v in (curvature, drive, brake, accel)) or
                curvature * requested < 0 or abs(curvature) > abs(requested) + 1e-12 or
                not (0 <= drive <= self.drive_max + 1e-12 and 0 < brake <= self.brake_max + 1e-12
                     and -brake - 1e-12 <= accel <= drive + 1e-12)):
            return "FORMAT"
        if fields[9] in {"INVALID", "STALE_SENSOR", "STALE_PLANNER", "REARM"}:
            if (curvature, drive, brake, accel, steer) != (0., 0., 2., -2., "STOP"):
                return "FORMAT"
        elif steer not in {"NOMINAL", "CLEAR", "STEER_LIMIT", "STEER_REQUEST_INFEASIBLE"}:
            return "FORMAT"
        verdict = super().ingest(fields[:11], now)
        if verdict != "APPLIED":
            return verdict
        if self.accepted_generation <= self.floor:
            self._stop("HOST_REARM")
        else:
            self.curvature, self.drive, self.brake, self.accel = curvature, drive, brake, accel
            self.steer_reason = steer
        return verdict


class RouteLink(GovernorLink):
    version = "LW2"
    state_identity = ""

    def __init__(self, peer, run_id, profile, policy):
        super().__init__(peer, run_id, profile)
        self.hello_suffix = " " + policy
        self.actuator = RouteActuator(policy)

    def exchange(self, *, forward, to_turn, route_curvature, requested_curvature, previous_ax, **state):
        new_seq = self.seq + 1
        self.actuator.requests[new_seq] = requested_curvature
        self.actuator.requests.pop(new_seq - 64, None)
        fields = (forward, to_turn, route_curvature, requested_curvature, previous_ax)
        tail = " " + " ".join(format(v, ".17g") for v in fields)
        return super().exchange(state_tail=tail + self.state_identity, **state)


class EnduranceActuator(RouteActuator):
    def __init__(self, policy, params):
        mass = params["mass_kg"]
        super().__init__(policy, params["drive_force_n"] / mass, params["brake_force_n"] / mass)
        self.identity = [params["model_id"], params["model_sha256"]]

    def ingest(self, fields, now):
        if len(fields) != 19 or fields[17:] != self.identity:
            return "MODEL_MISMATCH"
        return super().ingest(fields[:17], now)


class EnduranceLink(RouteLink):
    version = "LW3"

    def __init__(self, peer, run_id, profile, policy, params):
        super().__init__(peer, run_id, profile, policy)
        self.actuator = EnduranceActuator(policy, params)
        self.state_identity = " " + " ".join(self.actuator.identity)
        self.hello_suffix += self.state_identity
