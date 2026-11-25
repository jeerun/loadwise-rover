import json
from pathlib import Path
import tempfile
import unittest

from operator_ui.factory_plan import packing_layout


SOURCE = Path(__file__).resolve().parents[1] / "operator_ui" / "factory_annex.json"


class PackingLayoutTest(unittest.TestCase):
    def test_extension_uses_the_original_hall_frame(self):
        layout = packing_layout()
        self.assertEqual(layout["floor_area_m2"], {"existing": 286.08, "annex": 178.8, "combined": 464.88})
        self.assertEqual(layout["status"], "layout_preview")
        self.assertEqual(layout["bounds_xy_m"][0], layout["original_bounds_xy_m"][1])
        self.assertEqual(set(row["kind"] for row in layout["fixtures"]), {"bench", "outfeed", "pallet", "supply-rack"})

    def test_blocked_aisle_overlapping_furniture_and_disconnected_slab(self):
        for modification, error in [
            (lambda layout: layout["fixtures"][0].update(center_xy_m=[18, 1.5]), "transfer aisle"),
            (lambda layout: layout["fixtures"][1].update(center_xy_m=[16.8, 3.4]), "another fixture"),
            (lambda layout: layout["fixtures"][0].update(center_xy_m=[24.5, 3.4]), "outside the annex"),
            (lambda layout: layout["bounds_xy_m"].__setitem__(0, 13.5), "east edge"),
            (lambda layout: layout.update(status="recorded"), "measurement status"),
        ]:
            with self.subTest(error=error), tempfile.TemporaryDirectory() as directory:
                layout = json.loads(SOURCE.read_bytes())
                modification(layout)
                path = Path(directory) / "layout.json"
                path.write_text(json.dumps(layout), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, error):
                    packing_layout(path)


if __name__ == "__main__":
    unittest.main()
