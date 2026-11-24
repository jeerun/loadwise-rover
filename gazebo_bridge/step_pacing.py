"""Host-monotonic measurements for the paced Gazebo physics callback."""
import math


class StepPacing:
    def __init__(self, step_s):
        self.period_ns = round(step_s * 1e9)
        self.first_iteration = self.last_iteration = None
        self.first_start = self.previous_start = None
        self.discontinuities = 0
        self.late_before_sleep = 0
        self.gaps = []

    def observe(self, iteration, entry_s, paced_start_s):
        """Record the existing entry and post-sleep stamps without changing the scheduler."""
        entry, start = round(entry_s * 1e9), round(paced_start_s * 1e9)
        if self.previous_start is None:
            self.first_iteration, self.first_start = iteration, start
        else:
            self.discontinuities += iteration != self.last_iteration + 1
            self.late_before_sleep += entry > self.previous_start + self.period_ns
            self.gaps.append(start - self.previous_start)
        self.last_iteration, self.previous_start = iteration, start

    def summary(self):
        ordered = sorted(self.gaps)
        n = len(ordered)
        percentiles = {name: ordered[math.ceil(q * n) - 1] / 1e6 if n else None
                       for name, q in (("p50", 0.50), ("p95", 0.95), ("p99", 0.99), ("max", 1.0))}
        host_span = (self.previous_start - self.first_start) / 1e9 if n else 0.0
        sim_span = n * self.period_ns / 1e9 if not self.discontinuities else None
        return dict(
            clock="host monotonic at physics callback entry and after pacing sleep",
            scope="first through last measured callback, including settle",
            intended_max_sim_to_wall=1.0, nominal_step_ms=self.period_ns / 1e6,
            first_iteration=self.first_iteration, last_iteration=self.last_iteration,
            intervals=n, nonconsecutive_iteration_transitions=self.discontinuities,
            simulation_span_s=sim_span, wall_span_s=host_span,
            achieved_sim_to_wall=sim_span / host_span if sim_span is not None and host_span > 0 else None,
            entry_after_previous_start_plus_period=self.late_before_sleep,
            starts_more_than_one_period_apart=sum(gap > self.period_ns for gap in ordered),
            starts_more_than_two_periods_apart=sum(gap > 2 * self.period_ns for gap in ordered),
            host_interval_ms=percentiles, quantiles="nearest rank",
        )
