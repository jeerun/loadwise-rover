"""Host sample geometry and bounded asynchronous interface for the optional CUDA turn planner."""
import math
import threading
import time
from dataclasses import dataclass


CANDIDATES = 65
LIMIT = 1.8  # m^-1
RADIUS = 0.62
ENTRY_X = 0.28
MAX_AGE = 0.060


@dataclass(frozen=True)
class Sample:
    tick: int
    wall: float
    x: float
    y: float
    yaw: float
    speed: float


def point(s):
    if s <= ENTRY_X:
        return s, 0.
    angle = min((s-ENTRY_X)/RADIUS, math.pi/2)
    return (ENTRY_X + RADIUS*math.sin(angle),
            RADIUS*(1-math.cos(angle)) + max(0., s-ENTRY_X-RADIUS*math.pi/2))


def preview(state):
    if not all(math.isfinite(x) for x in (state.x,state.y,state.yaw,state.speed)) or not 0 <= state.speed <= 3.0:
        raise ValueError("Non-finite pose or speed outside the admitted domain")
    angle = min(math.pi/2, max(0., math.atan2(state.x-ENTRY_X, RADIUS-state.y)))
    candidates = (min(ENTRY_X,max(0.,state.x)), ENTRY_X + RADIUS*angle,
                  ENTRY_X + RADIUS*math.pi/2 + max(0.,state.y-RADIUS))
    s = min(candidates, key=lambda s: math.dist((state.x,state.y), point(s)))
    if math.dist((state.x,state.y), point(s)) > 0.60:
        raise ValueError("Pose outside the calibrated runway corridor")
    length = 0.40 + 0.18*state.speed
    tx, ty = point(s+length)
    dx, dy = tx-state.x, ty-state.y
    forward = math.cos(state.yaw)*dx + math.sin(state.yaw)*dy
    left = -math.sin(state.yaw)*dx + math.cos(state.yaw)*dy
    if forward < 0.05:
        raise ValueError("Waypoint behind the forward planner's field of travel")
    return forward, left, length, s


def curvature(index):
    return LIMIT * (2*index/(CANDIDATES-1)-1)


def reference(forward, left, length):
    """Independent midpoint quadrature over the candidate arc, used offline."""
    delta = length/32
    scored = []
    for i in range(CANDIDATES):
        k = curvature(i)
        angles = [k*(n+0.5)*delta for n in range(32)]
        x = delta * sum(map(math.cos,angles))
        y = delta * sum(map(math.sin,angles))
        scored.append((x-forward)**2+(y-left)**2)
    return min(range(CANDIDATES), key=scored.__getitem__), scored


class Planner:
    """One worker and a single replaceable pending observation; the physics thread never waits for CUDA."""
    def __init__(self, backend):
        self.backend = backend
        self.condition = threading.Condition()
        self.pending = self.latest = self.error = None
        self.finished = False
        self.completed = []
        self.worker = threading.Thread(target=self._work, daemon=True)
        self.worker.start()

    def submit(self, sample):
        try:
            target = preview(sample)
        except ValueError as exc:
            with self.condition:
                self.error = str(exc)
            return None
        with self.condition:
            if not self.finished:
                self.pending = (sample, target)
                self.condition.notify()
            last = self.latest
            if self.error or last is None or time.monotonic()-last["source_wall"] > MAX_AGE:
                return None
            return last

    def _work(self):
        while True:
            with self.condition:
                self.condition.wait_for(lambda: self.pending is not None or self.finished)
                if self.finished:
                    return
                (state, target), self.pending = self.pending, None
            try:
                forward, left, length, s = target
                t0 = time.perf_counter_ns()
                index, squared_error = self.backend.solve(forward,left,length)
                microseconds = (time.perf_counter_ns()-t0)/1000
                result = dict(tick=state.tick, source_wall=state.wall, x_m=state.x, y_m=state.y,
                              yaw_rad=state.yaw, speed_mps=state.speed, waypoint_forward_m=forward,
                              waypoint_left_m=left, preview_m=length, progress_m=s, winner=index,
                              curvature_per_m=curvature(index), squared_error_m2=squared_error,
                              dispatch_readback_us=microseconds)
                with self.condition:
                    self.latest = result
                    self.completed.append(result)
            except Exception as exc:
                with self.condition:
                    self.error = f"{type(exc).__name__}: {exc}"
                return

    def request_stop(self):
        with self.condition:
            self.finished = True
            self.condition.notify()

    def close(self):
        self.request_stop()
        self.worker.join(2)
