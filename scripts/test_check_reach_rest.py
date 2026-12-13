"""Guard the recorded wheel timeline against interpolation and false endings."""

from copy import deepcopy
import json
import unittest

from scripts.check_reach_rest import (AFTER, NS, ORDER, at_tick, coverage, get,
                                      mask, rest, series)


class RestEvidence(unittest.TestCase):
    def setUp(self):
        pose = [[0, 0, 0, 0, 0, 0, 1]] + [[0, 0, .08, 0, 0, 0, 1] for _ in ORDER]
        self.track = dict(link_order={"rover": ["base"]+["wheel_"+w for w in ORDER]},
                          frames=[dict(seq=n, time_s=n/50, poses={"rover": deepcopy(pose)})
                                  for n in (1, 2, 3, 4)])
        self.all = dict.fromkeys(ORDER, 200.)
        self.seen = [(1/50, self.all), (.039, self.all), (.04, {"fr": 0.}), (.08, self.all)]

    def trace(self):
        return series(self.track, 1, at_tick(self.seen), 0., dict.fromkeys(ORDER, .08))

    def test_no_interpolation_or_fill(self):
        out = self.trace()
        self.assertEqual([mask(r) for r in out], [15, 2, 0, 15])
        self.assertEqual(out[1]["force"], [None, 0., None, None])
        self.assertEqual(coverage(out), dict(readings=4, partial=2, last_partial=3, all_through_end=4))
        self.assertIsNone(coverage(out[:-1])["all_through_end"])
        self.assertEqual(coverage([out[0]])["all_through_end"], 1)

    def test_duplicate_or_bad_load(self):
        for sample in (self.seen[0], (.07, {"xx": 3.}), (.05, {"rl": float("nan")}), (.01, {"fl": -1})):
            with self.assertRaisesRegex(ValueError, "Ambiguous"):
                at_tick(self.seen+[sample])

    def test_each_gap_uses_the_matching_link(self):
        self.track["frames"][1]["poses"]["rover"][3][2] += .002
        self.assertAlmostEqual(self.trace()[1]["gaps"][2], 2.)
        self.track["frames"][1]["time_s"] -= 1e-9
        with self.assertRaisesRegex(ValueError, "clock"):
            self.trace()

    def test_rest_window_needs_all_fifty_intervals(self):
        gate = dict(rest_window_s=1, rest_max_horizontal_speed_mps=.025)
        rows = [dict(seq=i, force=[100.]*4, xy=(i*.001, 0.)) for i in range(1600, 1651)]
        self.assertAlmostEqual(rest(rows, gate, 400.)["peak_speed_mps"], .05)
        with self.assertRaisesRegex(ValueError, "window"):
            rest(rows[1:], gate, 400.)
        rows[14]["force"][0] = None
        with self.assertRaisesRegex(ValueError, "Partial"):
            rest(rows, gate, 400.)

    def test_nine_registered_stops(self):
        data = json.loads(get(AFTER))
        self.assertEqual(data["step_s"]*1e9, NS)
        self.assertEqual(sum(r["coverage"]["readings"] for r in data["runs"]), 11773)
        by_key = {r["run"]: r for r in data["runs"]}
        self.assertEqual(len(by_key), 9)
        raised = by_key["loaded-turn-83de9dc5f08ab020"]
        self.assertEqual(raised["coverage"]["all_through_end"], 458)
        self.assertEqual(raised["strip"][289-raised["brake"]], [2.306002, 2])
        self.assertEqual(by_key["loaded-turn-a2db6f00b5d64ac9"]["brake"], 886)
        for item in by_key.values():
            self.assertEqual(item["rest"]["complete"], 51)
            self.assertGreater(item["rest"]["min_n"], 0)
            self.assertAlmostEqual(sum(item["rest"]["final_n"]), item["rest"]["weight_n"], places=4)


if __name__ == "__main__":
    unittest.main()
