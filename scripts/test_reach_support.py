"""Verify static lever arms independently and reject cross-pose ownership errors."""
from copy import deepcopy
import unittest
import xml.etree.ElementTree as ET

from operator_ui.export_delivery_review import OUT, RECEIPT, STUDY, studio
from operator_ui.reach_support import elevation, support_report


class ReachSupportTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.track = studio.read(OUT/"delivery.json.gz")
        cls.ticket = studio.read(RECEIPT)
        cls.slot, = [s for s in studio.read(STUDY/"analysis.json")["slots"] if s["id"] == cls.ticket["unit_id"]]

    def test_known_mass_moments(self):
        report = support_report(self.track, self.ticket, self.slot)
        self.assertEqual([r["index"] for r in report["cases"]], [501, 735, 1111, 1112])
        for i, row in enumerate(report["cases"]):
            # Independently split the mast link into rails and counterweight,
            # and collapse each opposing pair of wheels and knuckles.
            load = 16 if i < 3 else 0
            self.assertEqual(row["load"], load)
            self.assertAlmostEqual(row["time"], self.track["frames"][row["index"]]["clock"])
            for key, counter in [("model", 48), ("excluded", 0)]:
                mass = 18 + 6 + 12 + counter + load
                x = (12*307 - counter*190 + 6*508.75 + load*885)/mass
                z = (17.32*194.318706697 + .68*80 + 12*1690 + counter*355 + 6*(81.25+row["stroke"])
                     + (12*(row["bottom"]+355)+4*(row["bottom"]+75.25) if load else 0))/mass
                q = row[key]
                self.assertEqual(q["kg"], mass)
                self.assertAlmostEqual(q["x"], x, places=5)
                self.assertAlmostEqual(q["z"], z, places=5)
                self.assertAlmostEqual(q["gap"], 340-x, places=5)
                art = ET.fromstring(elevation(report["geometry"], row, counter == 0))
                for name, v in (("cg", 438-z/8), ("foot", 440)):
                    marker = art.find(f".//circle[@data-{name}]")
                    self.assertAlmostEqual(float(marker.get("cx")), 255-x/8, places=4)
                    self.assertAlmostEqual(float(marker.get("cy")), v, places=4)

    def test_rejects_early_or_late_transfer(self):
        for n, key, replacement in [(1111, "owner", "PT1"), (1112, "seated", False),
                                    (1112, "board", [48.1, 3.33, .121])]:
            copy = deepcopy(self.track)
            copy["frames"][n][key] = replacement
            with self.assertRaisesRegex(ValueError, "support"):
                support_report(copy, self.ticket, self.slot)

    def test_rejects_tire_off_ground_and_bad_fork_height(self):
        for n, link in [(501, "wheel_fr"), (735, "wheel_rl"), (1111, "fork"), (1112, "package")]:
            copy = deepcopy(self.track)
            copy["frames"][n]["poses"][link][2] += .001
            with self.assertRaisesRegex(ValueError, "frame|axle"):
                support_report(copy, self.ticket, self.slot)

    def test_wrong_slot_or_projection(self):
        for key, value in [("id", "F-N2-L1-B1"), ("static_margin_mm", 210), ("cg_travel_mm", 550)]:
            with self.assertRaisesRegex(ValueError, "Different"):
                support_report(self.track, self.ticket, {**self.slot, key: value})
