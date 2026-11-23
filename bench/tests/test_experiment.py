"""Host-plant and native-governor integration tests, not QNX verification."""

import contextlib
import copy
import io
import json
import math
from pathlib import Path
import tempfile
import unittest

from bench.run_campaign import (
    DEFAULT_CONTROLLER, GovernorClient, campaign_scenarios, integrate_motion,
    load_scenarios, main, reduce_case, scenario, simulate, validate_scenario,
)


class PlantTests(unittest.TestCase):
    def test_braking_takes_distance_and_time(self):
        x, v = integrate_motion(0.0, 2.0, 0.0, 1.0, 1.0, 3.0)
        self.assertAlmostEqual(x, 2.0)
        self.assertEqual(v, 0.0)

    def test_acceleration_includes_constant_speed_remainder(self):
        x, v = integrate_motion(0.0, 0.0, 2.0, 1.0, 1.0, 3.0)
        self.assertAlmostEqual(x, 4.0)
        self.assertEqual(v, 2.0)

    def test_seed_is_reproducible_and_changes_campaign(self):
        self.assertEqual(campaign_scenarios(7, 4), campaign_scenarios(7, 4))
        self.assertNotEqual(campaign_scenarios(7, 4), campaign_scenarios(8, 4))

    def test_rejects_nonfinite_or_inconsistent_scenarios(self):
        for invalid in (scenario("bad", payload_mass_kg=float("nan")), scenario("bad", payload_mass_kg=50.0), scenario("bad", brake_force_n=0.0)):
            with self.subTest(invalid=invalid):
                with self.assertRaises(ValueError):
                    validate_scenario(invalid)

    def test_rejects_unknown_fault_parameters(self):
        invalid = scenario("bad", faults=[{"kind": "command_delay", "start_s": 1.0, "duration_s": 1.0}])
        with self.assertRaises(ValueError):
            validate_scenario(invalid)


class NativeIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.executable = DEFAULT_CONTROLLER
        if not cls.executable.is_file():
            raise RuntimeError("Build the real C++ governor with make before integration tests.")
        cls.clients = {mode: GovernorClient(cls.executable, mode) for mode in ("adaptive", "conservative")}

    @classmethod
    def tearDownClass(cls):
        for client in cls.clients.values():
            client.close()

    def run_mode(self, s, mode="adaptive"):
        return simulate(s, mode, self.clients.get(mode), 0.02)

    def test_adaptive_and_conservative_complete_normal_mission(self):
        s = scenario("normal_light")
        adaptive, _ = self.run_mode(s)
        conservative, _ = self.run_mode(s, "conservative")
        for metric in (adaptive, conservative):
            self.assertTrue(metric["completed"])
            self.assertFalse(metric["collision"])
            self.assertGreater(metric["last_stopping_clearance_m"], 0.0)
        self.assertLess(adaptive["completion_time_s"], conservative["completion_time_s"])
        self.assertGreater(self.clients["adaptive"].calls, 0)

    def test_maximum_payload_has_identical_governed_trajectory(self):
        s = scenario("maximum", payload_mass_kg=40.0, duration_s=30.0)
        adaptive, trace_a = self.run_mode(s)
        conservative, trace_c = self.run_mode(s, "conservative")
        self.assertEqual(trace_a, trace_c)
        self.assertEqual(adaptive["completion_time_s"], conservative["completion_time_s"])

    def test_impossible_initial_stop_is_reported_as_collision(self):
        s = next(s for s in campaign_scenarios(7, 0) if s["id"] == "initially_infeasible")
        for mode in ("adaptive", "conservative"):
            metric, _ = self.run_mode(s, mode)
            self.assertTrue(metric["initial_physically_infeasible"])
            self.assertTrue(metric["collision"])
            self.assertFalse(metric["completed"])
            self.assertEqual(metric["collision_context"], "initially_physically_infeasible")

    def test_stale_data_reaches_native_controller(self):
        for name, expected in (("sensor_blackout", "STALE_SENSOR"), ("planner_blackout", "STALE_PLANNER")):
            s = next(s for s in campaign_scenarios(7, 0) if s["id"] == name)
            metric, trace = self.run_mode(s)
            self.assertIn(expected, metric["reason_counts"])
            self.assertTrue(any(row["requested_speed_mps"] == 0 and row["reason"] == expected for row in trace))
            self.assertTrue(metric["completed"])

    def test_stopping_forever_before_goal_is_not_success(self):
        s = scenario("blocked", obstacle_m=3.0, goal_m=10.0, duration_s=10.0)
        metric, _ = self.run_mode(s)
        self.assertFalse(metric["completed"])
        self.assertFalse(metric["collision"])
        self.assertLess(metric["goal_progress"], 1.0)

    def test_temporary_obstruction_allows_resume_and_finish(self):
        s = next(s for s in campaign_scenarios(7, 0) if s["id"] == "temporary_obstruction")
        metric, _ = self.run_mode(s)
        self.assertTrue(metric["completed"])
        self.assertGreater(metric["completion_time_s"], s["obstacle_active_until_s"])

    def test_delay_outside_assumptions_is_not_hidden(self):
        s = next(s for s in campaign_scenarios(7, 0) if s["id"] == "unmodeled_delay")
        metric, _ = self.run_mode(s)
        self.assertTrue(metric["collision"])
        self.assertFalse(metric["initial_physically_infeasible"])
        self.assertTrue(metric["reaction_budget_exceeded_including_step"])
        self.assertEqual(metric["collision_context"], "reaction_budget_exceeded")

    def test_envelope_violation_is_distinct_from_collision(self):
        s = next(s for s in campaign_scenarios(7, 0) if s["id"] == "unmodeled_delay")
        metric, _ = self.run_mode(s, "conservative")
        self.assertTrue(metric["envelope_violated"])
        self.assertFalse(metric["collision"])

    def test_repeated_simulation_and_inputs_are_deterministic(self):
        s = scenario("repro")
        before = copy.deepcopy(s)
        first = self.run_mode(s)
        second = self.run_mode(s)
        self.assertEqual(first, second)
        self.assertEqual(s, before)

    def test_reducer_preserves_collision_and_retains_candidates(self):
        s = next(s for s in campaign_scenarios(7, 0) if s["id"] == "unmodeled_delay")
        result = reduce_case(s, "adaptive", self.clients["adaptive"], 0.02)
        self.assertTrue(result["reduced_metrics"]["collision"])
        self.assertFalse(result["globally_minimal"])
        self.assertGreater(len(result["attempts"]), 0)
        self.assertTrue(all("scenario" in trial and "metrics" in trial for trial in result["attempts"]))
        self.assertLess(result["reduced_scenario"]["faults"][0]["extra_delay_s"], s["faults"][0]["extra_delay_s"])

    def test_export_and_replay_preserve_actual_metrics(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "source.json"
            source.write_text(json.dumps(scenario("normal_replay")), encoding="utf-8")
            output = Path(folder) / "out"
            with contextlib.redirect_stdout(io.StringIO()):
                status = main(["--controller", str(self.executable), "--replay", str(source), "--output", str(output), "--no-reduce"])
            self.assertEqual(status, 0)
            campaign = json.loads((output / "campaign.json").read_text())
            self.assertEqual(len(campaign["runs"]), 3)
            self.assertGreater(campaign["native_controller_calls"]["adaptive"], 0)
            exported = load_scenarios(output / "scenarios.json")[0]
            metric, _ = self.run_mode(exported)
            saved = next(run for run in campaign["runs"] if run["mode"] == "adaptive")
            self.assertEqual(saved["completion_time_s"], metric["completion_time_s"])
            self.assertTrue((output / saved["trace_csv"]).is_file())
            self.assertIn("not QNX", (output / "report.md").read_text())


if __name__ == "__main__":
    unittest.main()
