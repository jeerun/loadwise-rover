"""Adversarial replays for the registered Shift F viewer. All mutations are in memory or temporary copies."""
import base64
import copy
import hashlib
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from operator_ui import traffic_stop as fault, traffic_stop_optics as optics
from operator_ui.export_traffic_stop import render


class TrafficStop(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.trace = fault.records()
        cls.camera = json.loads((optics.ARCHIVE/"camera.json").read_bytes())

    def test_expiry_before_hold(self):
        samples = self.trace["samples"]
        host = self.trace["host"]
        self.assertEqual(list(range(24800, 26801, 100)), [s["t"] for s in samples])
        self.assertEqual([s["t"] for s in samples if s["expired"]], [25400, 25500, 25600, 25700])
        self.assertEqual([s["seq"] for s in samples[3:11]], [2002]*7 + [2058])
        self.assertEqual([s["plant"]["v"] for s in samples[5:11]], [1.15, .95, .75, .55, .35, .25])
        self.assertEqual(host["stopped_ms"], 26100)
        self.assertEqual(host["expiry_ns"], 25302526500)
        self.assertEqual(self.trace["commands"]["2058"]["rx_ns"], 25702926100)
        self.assertEqual(self.trace["guest"]["ready_ms"], 585)
        self.assertEqual(self.trace["guest"]["restored"], 2539)
        self.assertEqual(len(self.trace["trip_ms_x_y_line"]), 398)
        for s in samples:
            p = s["plant"]
            self.assertIn([s["t"],p["x"],p["y"],p["line"]], self.trace["trip_ms_x_y_line"])
            self.assertEqual(len(s["others"]), 4)
            self.assertTrue(all(a["v"] == 0 for a in s["others"].values()))

    def test_camera_mismatch(self):
        for key, value in (("seq", 2058), ("pose", [0.,0.,0.]), ("lens", 0),
                           ("file", "cv2-1-26000.png"), ("bounds_uv", [[.1,.1],[1.1,.9]])):
            with self.subTest(key=key), self.assertRaises(ValueError):
                camera = copy.deepcopy(self.camera)
                camera["observations"][6][key] = value
                optics.verify_camera(camera, self.trace)
        with self.assertRaisesRegex(ValueError, "transform"):
            camera = copy.deepcopy(self.camera)
            camera["observations"][6]["usd"][3][0] += .001
            optics.verify_camera(camera, self.trace)
        with self.assertRaisesRegex(ValueError, "physics"):
            optics.verify_camera(dict(self.camera, optical_physics_steps=1), self.trace)

    def test_guest_tamper(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/"registered-runs.sha256").write_bytes((fault.study.ROOT/"registered-runs.sha256").read_bytes())
            for name in fault.FILES:
                dest = root / fault.RUN / name
                dest.parent.mkdir(exist_ok=True, parents=True)
                dest.write_bytes((fault.study.ROOT/fault.RUN/name).read_bytes())
            with dest.open("ab") as stream:
                stream.write(b"!")
            with self.assertRaisesRegex(ValueError,"Unregistered guest file"):
                fault.records(root)

    def test_missing_vehicle(self):
        source = fault.read_lines

        def without_scout(path):
            return [row for row in source(path) if not (row.get("t") == 25400 and row.get("id") == "SC1")]

        with patch.object(fault, "read_lines", without_scout), self.assertRaisesRegex(ValueError,"Incomplete fleet"):
            fault.records()

    def test_embedded_shutters(self):
        html = render()
        self.assertNotIn(b"@@", html)
        self.assertNotIn(b"<video", html)
        raw, atlas = (json.loads(m) for m in re.findall(rb'<script type="application/json" id="[^"]+">(.*?)</script>', html))
        self.assertEqual(raw["commands"], self.trace["commands"])
        self.assertEqual(len(atlas), 19)
        for image in self.camera["web"]["files"].values():
            data = base64.b64decode(atlas[image["file"]], validate=True)
            self.assertEqual(hashlib.sha256(data).hexdigest(),image["sha256"])
        for s, shot in zip(raw["samples"], self.camera["observations"], strict=True):
            self.assertEqual(s["image"], self.camera["web"]["files"][shot["file"]]["file"])


class ShiftFDeployment(unittest.TestCase):
    def test_browser_reopened_the_registered_stop_and_preserved_the_order(self):
        releases = json.loads((optics.ROOT / "results/endurance-review/factory-square/online/release.json").read_bytes())["releases"]
        for release_id, name in (("pages-2026-12-12-shift-f", "public.json"),
                                 ("pages-2026-12-12-touch-map", "touch-map.json")):
            with self.subTest(release=release_id):
                release, = (r for r in releases if r["id"] == release_id)
                visit = json.loads((optics.ROOT / "results/web-sweep/traffic-stop" / name).read_bytes())
                self.check_visit(visit, release)

    def check_visit(self, visit, release):
        self.assertEqual(visit["schema"], "loadwise-traffic-browser/1")
        self.assertEqual(visit["source"], release["url"])
        self.assertEqual(visit["manifest_sha256"], release["manifest_sha256"])
        self.assertEqual(visit["page_sha256"], release["manifest_observed"]["files"]["submission/Traffic-Stop.html"])
        self.assertEqual(visit["run"], "shift-f-traffic-kill-20261201t130124z")
        self.assertEqual((visit["samples"], visit["photos"]), (21, 19))
        self.assertEqual(visit["checks"], [
            {"width": w, "height": h, "emulated_touch": touch, "returned": True,
             "order": [1, "forklift", "shipping", 99, "ADMIT"]}
            for w, h, touch in ((1440, 900, False), (390, 844, True))
        ])


if __name__ == "__main__":
    unittest.main()
