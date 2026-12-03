"""Guard the matched age comparison against a changed input, report or packet."""
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import unittest

from operator_ui.export_shift_review import ROUTES, route_age_comparison, verified_route_records


class RouteAgeReviewTests(unittest.TestCase):
    def test_waypoints_and_wire_replies_belong_to_the_selected_cases(self):
        report, packets = verified_route_records(ROUTES)
        view = route_age_comparison(ROUTES, report, packets)
        admitted, held = view["cases"]
        self.assertEqual([r["seq"] for r in view["cases"]], [184, 183])
        self.assertEqual([r["input_age_ms"] for r in view["cases"]], [250, 251])
        self.assertEqual(view["policy_max_age_ms"], 250)
        site = json.loads((ROUTES / "site.json").read_bytes())
        coords = {p["id"]: p["xy_m"] for p in site["nodes"]}
        for case in (admitted, held):
            self.assertEqual(case["command"], packets[case["case"]]["command"])
            self.assertEqual(case["request"], packets[case["case"]]["request"])
            self.assertEqual(case["waypoints"], case["command"].split()[9:-1])
            self.assertEqual(case["xy_m"], [coords[node] for node in case["waypoints"]])
        self.assertEqual(held["xy_m"], [])
        self.assertEqual([admitted["xy_m"][0], admitted["xy_m"][-1]],
                         [s["xy_m"] for s in view["survey"]["stations"]])
        self.assertEqual([b["bounds_xy_m"] for b in view["survey"]["banks"]],
                         [b["bounds_xy_m"] for b in site["banks"]])

    def test_same_vehicle_and_operating_inputs_are_required(self):
        report, packets = verified_route_records(ROUTES)
        held = next(case for case in report["cases"] if case["case"] == "carrier-expired-survey")
        for field, change in (("vehicle", "forklift"), ("origin_station", "packing"),
                              ("destination", "storage"), ("door_open", False), ("closed_edges", ["ef_gate"]),
                              ("input_age_ms", 255), ("reason", "AISLE_CLOSED")):
            with self.subTest(field=field):
                previous, held[field] = held[field], change
                with self.assertRaises(ValueError):
                    route_age_comparison(ROUTES, report, packets)
                held[field] = previous

    def test_plausible_report_cannot_override_the_wire_geometry(self):
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / "archive"
            shutil.copytree(ROUTES, archive)
            path = archive / "report.json"
            report = json.loads(path.read_bytes())
            route = next(case for case in report["cases"] if case["seq"] == 184)
            route["xy_m"][0][0] += 1
            path.write_text(json.dumps(report), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Published QNX route report"):
                verified_route_records(archive)

    def test_rehashed_held_reply_with_waypoints_fails_independent_audit(self):
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / "archive"
            shutil.copytree(ROUTES, archive)
            wire = archive / "wire.json.gz"
            packets = json.loads(gzip.decompress(wire.read_bytes()))
            held = next(p for p in packets if p["case"] == "carrier-expired-survey")
            reply = held["command"].split()
            reply[8:-1] = ["2", "outbound", "ship"]
            held["command"] = " ".join(reply)
            wire.write_bytes(gzip.compress(json.dumps(packets).encode()))
            native = archive / "native.json"
            receipt = json.loads(native.read_bytes())
            receipt["files"]["wire.json.gz"] = hashlib.sha256(wire.read_bytes()).hexdigest()
            native.write_text(json.dumps(receipt), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Hold contains a route"):
                verified_route_records(archive)


if __name__ == "__main__":
    unittest.main()
