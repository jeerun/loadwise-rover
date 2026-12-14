"""Test signed lever arms independently of the Gazebo logs."""
import json
import unittest
from xml.etree import ElementTree

from scripts.check_reach_moment import OUT, ballast, get, moments


class LeverTests(unittest.TestCase):
    def setUp(self):
        self.hubs = dict(fr=(1., -1., .1), fl=(1., 1., .1), rr=(-1., -1., .1), rl=(-1., 1., .1))
        self.counter = 4., (-.5, 0., .3)
        self.centers = [("rover", 10., (0., 0., .5)), ("pallet", 1., (2., 0., 1.)),
                        ("selected_carton", 2., (2., 0., 1.5))]
        self.reactions = dict(fr=45., fl=50., rr=15., rl=20.)

    def test_count_cw_once(self):
        r = moments(self.centers, self.hubs, self.counter, 10., self.reactions)
        self.assertEqual((r["cw_nm"], r["other_truck_nm"], r["payload_nm"]), (60., 40., -30.))
        self.assertEqual(r["net_nm"], 70.)
        self.assertAlmostEqual(r["ht_m"], 9/13)
        self.assertAlmostEqual(r["setback_m"], 7/13)
        self.assertEqual(r["reaction_nm"], 70.)
        self.assertEqual(r["predicted_rear_n"], 35.)
        self.assertEqual(r["rear_n"], 35.)

    def test_world_heading_and_origin(self):
        def move(p):
            return (9-p[1], p[0]-13, p[2])
        self.assertEqual(moments(self.centers, self.hubs, self.counter, 10., self.reactions),
                         moments([(k, m, move(p)) for k, m, p in self.centers],
                                 {k: move(p) for k, p in self.hubs.items()},
                                 (self.counter[0], move(self.counter[1])), 10., self.reactions))
        with self.assertRaisesRegex(ValueError, "Reversed"):
            moments(self.centers, dict(self.hubs, fr=self.hubs["fl"], fl=self.hubs["fr"]),
                    self.counter, 10., self.reactions)

    def test_observed_force_never_sets_prediction(self):
        self.reactions["rl"] = 0.
        z = moments(self.centers, self.hubs, self.counter, 10., self.reactions)
        self.assertEqual((z["predicted_rear_n"], z["rear_n"], z["reaction_nm"]), (35., 15., 30.))
        del self.reactions["rl"]
        absent = moments(self.centers, self.hubs, self.counter, 10., self.reactions)
        self.assertEqual((absent["predicted_rear_n"], absent["rr_n"]), (35., 15.))
        self.assertIsNone(absent["rear_n"])
        self.assertIsNone(absent["reaction_nm"])

    def test_each_wheel_uses_its_own_moment_arm(self):
        r = moments(self.centers, dict(self.hubs, rr=(-2., -1., .1)), self.counter, 10., self.reactions)
        self.assertEqual(r["reaction_nm"], 2.*20. + 3.*15.)

    def test_mast_frame(self):
        world = ElementTree.fromstring("""<world><model name="rover"><link name="mast_assembly">
          <collision name="mast_left"><pose>0 1 2 0 0 0</pose></collision>
          <collision name="mast_right"><pose>0 -1 2 0 0 0</pose></collision>
          <collision name="counterweight"><pose>-1 0 0 0 0 0</pose></collision>
          </link></model></world>""")
        parts = dict(mast_rail_mass_kg=6, counterweight_mass_kg=48)
        composite = (60., (-.8, 0., .4))
        self.assertEqual(ballast(world, composite, parts), (48, [-1., 0., 0.]))
        with self.assertRaisesRegex(ValueError, "center"):
            ballast(world, (60., (0., 0., 0.)), parts)
        world.find(".//pose").set("relative_to", "fork")
        with self.assertRaisesRegex(ValueError, "frame"):
            ballast(world, composite, parts)

    def test_calibration_at_50_hz(self):
        data = json.loads(get(OUT))
        self.assertEqual(len({r["run"] for r in data["runs"]}), 9)
        for case in data["runs"]:
            self.assertEqual(case["complete"], 31)
            self.assertEqual([r[0] for r in case["rows"]], list(range(40, 71)))
            for values in case["rows"]:
                r = dict(zip(data["fields"], values, strict=True))
                self.assertAlmostEqual(r["cw_nm"]+r["other_truck_nm"]+r["payload_nm"], r["net_nm"])
                self.assertAlmostEqual(r["rear_n"], r["rl_n"]+r["rr_n"])
        case = next(c for c in data["runs"] if c["run"] == "loaded-turn-83de9dc5f08ab020")
        self.assertEqual(round(case["mean_rear_n"], 4), 319.2584)
        self.assertEqual(round(case["mean_predicted_rear_n"], 4), 319.2490)


if __name__ == "__main__":
    unittest.main()
