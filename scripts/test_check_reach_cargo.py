"""Check support coordinates and the difference between sensor evidence and cargo motion."""
from copy import deepcopy
import gzip
import json
import math
import unittest
from xml.etree import ElementTree

from scripts.check_reach_cargo import BASE, FILE, SUPPORT, geometry, history, local, place, shadow, trajectory
from scripts.check_reach_projection import world_point


class CorneringLoad(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = BASE/"direct-high"
        cls.track = json.loads(gzip.decompress((root/"poses.json.gz").read_bytes()))
        cls.trial = json.loads((root/"trial.json").read_bytes())
        cls.world = ElementTree.parse(root/"world.sdf").find("world")
        cls.geo = geometry(cls.world, cls.trial)
        cls.rows = trajectory(cls.track, cls.geo)
        cls.handles = [cls.track["link_order"]["rover"].index(k) for k in ("fork", "base", "wheel_rl")]

    def test_uses_rotating_reference_for_relative_shift(self):
        a = [8, 2, .9, 0, 0, math.sin(.8), math.cos(.8)]
        # Rotating the support in place must not rotate the data relative to the support.
        self.assertLess(math.dist(local(a, world_point(a, (.7, .3, .2))), (.7, .3, .2)), 1e-12)
        r = self.rows[289-75]
        self.assertAlmostEqual(r["pallet_mm"], .47376004)
        self.assertAlmostEqual(r["box_mm"], .02875262)
        self.assertAlmostEqual(r["roll_deg"], .1718399)

    def test_no_mixing_individual_peaks(self):
        self.assertEqual(len(self.rows), 1576)
        self.assertEqual([max(self.rows, key=lambda r: abs(r[k]))["seq"]
                          for k in ("gap_mm", "roll_deg", "pallet_mm", "box_mm")], [289, 291, 292, 594])
        evidence = json.loads(FILE.read_bytes())
        self.assertEqual(evidence["poses"], 14184)
        self.assertEqual(len(set(r["run"] for r in evidence["runs"])), 9)

    def test_projection_is_vertical_in_world(self):
        a = [-1, 1, 2, 0, math.sin(.01), 0, math.cos(.01)]
        local_p = shadow(a, (-.2, 1.02), .09)
        self.assertAlmostEqual(local_p[2], .09)
        self.assertLess(math.dist(world_point(a, local_p)[:2], (-.2, 1.02)), 1e-12)
        self.assertAlmostEqual(self.rows[289-75]["tip_mm"], 71.368820134)

    def test_rejects_a_tip_outside_the_pocket(self):
        f = deepcopy(self.track["frames"][288])
        pallet = f["poses"]["pallet"][0]
        pallet[:3] = world_point(pallet, (.115, 0., 0.))
        with self.assertRaisesRegex(ValueError, "pocket"):
            place(f, self.handles, self.geo)

    def test_no_future_or_stale_contact(self):
        obs = [{"t": 5.78}, {"t": 5.84}, {"t": 5.86}]
        contact = {k: [5.709, 5.781] for k in SUPPORT}
        report = dict(preceding_s=.07, observations=3, with_contact={k: 1 for k in SUPPORT})
        history(obs, contact, report)
        self.assertEqual([r["carton_ms"] for r in obs], [None, 59., None])
        contact["carton"].append(5.84)
        with self.assertRaisesRegex(ValueError, "coverage"):
            history(obs, contact, report)

    def test_gravity_readback(self):
        trial = deepcopy(self.trial)
        trial["free_body_gravity"]["pallet"]["world_force_n"][2] = 0
        with self.assertRaisesRegex(ValueError, "inertia"):
            geometry(self.world, trial)


if __name__ == "__main__":
    unittest.main()
