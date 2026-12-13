"""Regression checks for the cross-room PT1 take, with no Kit, GPU, guest or MP4."""
from contextlib import contextmanager
from itertools import groupby
import unittest

from isaac_bridge.delivery_cameras import plans
from isaac_bridge.reach_delivery import (GATE, NEW, OVERLAP, ROOT, SHOTS, SUPPORTS,
                                         check, sha, studio)

EVIDENCE = ROOT/"results/web-sweep/reach-balance"


@contextmanager
def changed(values, key, if_wrong):
    saved = values[key]
    values[key] = if_wrong
    try:
        yield
    finally:
        values[key] = saved


class DeliveryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.job = studio.read(EVIDENCE/"delivery/delivery.json.gz")
        cls.truck = studio.read(EVIDENCE/"film/track.json.gz")
        cls.frames = cls.job["frames"]

    def reject(self, index, key, value, pattern):
        with changed(self.frames[index], key, value):
            with self.assertRaisesRegex(ValueError, pattern):
                check(self.job, self.truck)

    def test_registered_take(self):
        report = check(self.job, self.truck)
        self.assertEqual(sha(EVIDENCE/"film/track.json.gz"), self.job["master"])
        self.assertEqual(report["chains"], [["F-N2-L3-B5", 492], ["F-RT", 620], ["PT1", 956],
                                             ["West receiving", 39]])
        self.assertEqual(report["exposures"], 2107)
        self.assertEqual(len(self.job["bindings"]), sum(SUPPORTS.values()))
        self.assertEqual(report["reused"], 780)

    def test_reject_wrong_clock_and_early_motion(self):
        self.reject(GATE, "released", True, "Custody")
        self.reject(GATE, "clock", self.frames[GATE]["clock"]+.001, "Custody")

    def test_reject_backout_with_box(self):
        self.reject(-1, "owner", "PT1", "Custody")
        self.reject(-1, "feeder", dict(self.frames[-1]["feeder"], carrying_id=self.job["id"]), "Custody")

    def test_wrong_pass_and_hidden_steer(self):
        self.reject(OVERLAP.start, "phase", "travel", "exposure")
        i = 1213
        self.reject(i, "poses", {**self.frames[i]["poses"],
                                  "wheel_rl": self.frames[i+2]["poses"]["wheel_rl"]}, "exposure")

    def test_reject_floating_and_wrong_scale(self):
        for k in ("forkPT", "freightBoard", "strut1"):
            a = self.frames[2066]["anchors"][k]
            with changed(a, 14 if k != "strut1" else 10, a[14 if k != "strut1" else 10]+.0005):
                with self.assertRaisesRegex(ValueError, "drift|Unseated"):
                    check(self.job, self.truck)

    def test_reject_wrong_station(self):
        i = 1588
        feed = self.frames[i]["feeder"]
        self.reject(i, "feeder", dict(feed, station_m=feed["station_m"]+.02), "Departed route")

    def test_no_jump_cuts(self):
        cuts = plans(self.job, "film")
        frames = [s["frame"] for p in cuts for s in p["shots"]]
        self.assertEqual(frames, NEW)
        self.assertEqual(sorted(frames+list(OVERLAP)), list(range(SHOTS)))
        for n in (GATE, 2068):
            self.assertIn(n, frames)
        self.assertTrue(any(c["shots"][0]["frame"] <= 2052 and c["shots"][-1]["frame"] == SHOTS-1 for c in cuts))

    def test_public_poses(self):
        production = studio.read(EVIDENCE/"production.json")
        changes = [next(g) for _, g in groupby(self.frames, lambda f: f["phase"])]
        rows = [{k: command[k] for k in ("clock", "phase", "owner")} for command in changes]
        for case, device in (("desktop", ("chromium", 1440, 900)), ("phone", ("webkit", 390, 844))):
            log = studio.read(EVIDENCE/f"delivery/{case}.json")
            self.assertEqual((log["engine"], log["width"], log["height"]), device)
            self.assertEqual(log["source"], sha(EVIDENCE/"delivery/delivery.json.gz"))
            self.assertEqual(log["manifest"], production["served_manifest_sha256"])
            self.assertEqual(log["url"], "https://loadwiserover.com/?relay="+self.job["id"])
            self.assertEqual(log["errors"], [])
            self.assertEqual(log["commands"], rows)
            self.assertEqual(log["held_sim_s"], 10)
            self.assertEqual(log["shutters"], SHOTS)
            self.assertEqual(log["rigid_links"], SHOTS*12)
            self.assertEqual(log["affine_links"], SHOTS*7)
            self.assertLess(log["peak_world_error"], 1e-8)
            self.assertLess(log["peak_instance_error"], 1e-5)
            self.assertEqual(log["first_gate_time"], self.frames[GATE]["clock"])
            self.assertEqual(log["delivery_time"], self.frames[-1]["clock"])


if __name__ == "__main__":
    unittest.main()
