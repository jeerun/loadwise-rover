"""Host actuator authority for a registered stand-to-stand Scout session."""
import math
import threading
import time
from collections import deque


LEASE_MS = 60
FAULT_TIME_S = 10.0
FAULT_RATE = .25
BRAKE_NM_PER_RADPS = 3.0


class TransferAuthority:
    def __init__(self, session, run_id, mode, *, wheel_limit_nm, fault=False, clock=time.monotonic_ns):
        self.session = session
        self.run_id = run_id
        self.mode = "LIVE QNX" if mode == "qnx" else "HOST REFERENCE"
        self.wheel_limit = wheel_limit_nm
        self.fault = fault
        self.clock = clock
        self.samples = {}
        self.recent = deque()
        self.events = []
        self.rejected = {}
        self.current = None
        self.last_tick = 0
        self.latched = False
        self.worker = None
        self.kill_error = None
        self.start = None
        self.poses_clock = []
        self.max_overrun_ns = 0
        self.t = 0.
        self.hold = (0., 0.)

    def event(self, kind, **details):
        self.events.append(dict(event=kind, time_s=self.t, host_ns=self.clock(), **details))

    def advance(self, t):
        self.t = t
        if self.start is None:
            self.start = self.clock()
            self.first_sim_time = t
        if self.fault:
            target = self.start + round((t-self.first_sim_time)*1e9/FAULT_RATE)
            delay = target-self.clock()
            if delay > 0:
                time.sleep(delay/1e9)
            self.max_overrun_ns = max(self.max_overrun_ns,self.clock()-target)
        self.expire()
        if self.fault:
            reply = self.session.poll()
            if reply is not None:
                self.accept(reply)

    def observe(self, obs):
        tick = obs["tick"]
        sampled = self.clock()
        self.samples[tick] = sampled
        self.recent.append(tick)
        if len(self.recent) > 128:
            del self.samples[self.recent.popleft()]
        self.poses_clock.append(sampled)
        if self.latched:
            return
        if self.fault:
            self.session.submit(obs)
            if self.t >= FAULT_TIME_S and self.worker is None:
                self.event("terminate_requested", tick=tick, axle_speed_mps=obs["axle_speed_mps"])
                self.worker = threading.Thread(target=self.terminate, name="terminate-owned-transfer", daemon=True)
                self.worker.start()
        else:
            reply = self.session.decide(obs)
            if reply is not None:
                self.accept(reply)
            self.expire()

    def terminate(self):
        try:
            self.session.terminate_guest()
        except Exception as exc:
            self.kill_error = str(exc)

    def expire(self):
        if self.current and not self.latched and self.clock() >= self.deadline:
            self.latched = True
            self.event("lease_expired", tick=self.last_tick, sample_ns=self.sample_ns, deadline_ns=self.deadline)

    def accept(self, reply):
        tick = reply.get("tick")
        sample_ns = self.samples.get(tick)
        now = self.clock()
        # Expire the previous command before examining a late arrival.
        self.expire()
        reason = None
        if self.latched:
            reason = "rearm_required"
        elif reply.get("run_id") != self.run_id or type(tick) is not int or sample_ns is None:
            reason = "unbound_sample"
        elif tick <= self.last_tick:
            reason = "old_tick"
        elif reply.get("lease_ms") != LEASE_MS or now >= sample_ns + LEASE_MS*1_000_000:
            reason = "stale_sample"
        else:
            fields = ("lift_fraction","grip_fraction","wheel_torque_nm","axle_goal_m","axle_reference_velocity_mps")
            if not all(type(reply.get(k)) in (float,int) and math.isfinite(reply[k]) for k in fields):
                reason = "invalid_command"
            elif not (0 <= reply["lift_fraction"] <= 1 and 0 <= reply["grip_fraction"] <= 1 and
                      abs(reply["wheel_torque_nm"]) <= self.wheel_limit):
                reason = "actuator_limit"
        if reason:
            self.rejected[reason] = self.rejected.get(reason,0) + 1
            return
        self.current = reply
        self.last_tick = tick
        self.sample_ns = sample_ns
        self.deadline = sample_ns + LEASE_MS*1_000_000
        self.hold = reply["lift_fraction"], reply["grip_fraction"]
        self.event("accepted", tick=tick, source_sample_ns=sample_ns, deadline_ns=self.deadline,
                   phase=reply["phase"], reason=reply["reason"], torque_nm=reply["wheel_torque_nm"],
                   lift_fraction=self.hold[0],grip_fraction=self.hold[1])

    @property
    def arm_targets(self):
        return self.hold

    @property
    def position_reference(self):
        if self.latched or not self.current:
            return None, None
        return self.current["axle_goal_m"], self.current["axle_reference_velocity_mps"]

    def motor(self, speed_radps, limit_nm):
        if self.latched or not self.current:
            return max(-limit_nm,min(limit_nm,-BRAKE_NM_PER_RADPS*speed_radps))
        return self.current["wheel_torque_nm"]

    def mark_application(self):
        self.expire()
        self.applied_ns = self.clock()
        if self.current and not self.latched and self.applied_ns >= self.deadline:
            self.expire()

    @property
    def owner(self):
        return "host-expiry-brake" if self.latched else ("governor" if self.current else "awaiting-first-command")
    def fields(self):
        return dict(wheel_authority=self.owner, command_tick=self.last_tick if self.owner=="governor" else None,
                    host_observation_ns=self.poses_clock[-1],host_actuation_ns=self.applied_ns,
                    phase=self.current["phase"] if self.owner=="governor" else None)

    def summary(self):
        if self.worker:
            self.worker.join(timeout=10.)
            if self.worker.is_alive() or self.kill_error:
                raise RuntimeError("Could not confirm owned process termination: "+str(self.kill_error))
        elapsed=(self.poses_clock[-1]-self.poses_clock[0])*1e-9
        return dict(lease_ms=LEASE_MS, fault=self.fault, accepted=sum(e["event"]=="accepted" for e in self.events),
                    rejected=self.rejected,latched=self.latched,clock="host monotonic_ns",
                    intended_sim_per_wall=FAULT_RATE if self.fault else None,
                    measured_sim_per_wall=(len(self.poses_clock)-1)*.01/elapsed,
                    max_scheduler_lateness_ms=self.max_overrun_ns/1e6 if self.fault else None,
                    fallback="Independent per-wheel dissipative torque and last authorized finite arm targets; session reset required.")
