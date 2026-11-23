"""LW2 simulator client. The shared LW1 lease checks run before applying route commands."""
import math
from runtime.wire import Actuator, GovernorLink


class RouteActuator(Actuator):
    reasons = {"CLEAR", "TURN", "DOCK", "INFEASIBLE", "NOMINAL", "INVALID", "REARM",
               "STALE_SENSOR", "STALE_PLANNER"}
    moving_reasons = {"CLEAR", "TURN", "DOCK", "NOMINAL"}

    def __init__(self, policy):
        super().__init__()
        self.policy = policy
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
                not (0 <= drive <= 2.5 and 0 < brake <= 200/48 + 1e-12 and -brake <= accel <= drive)):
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
        return super().exchange(state_tail=tail, **state)
