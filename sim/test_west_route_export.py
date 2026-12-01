"""The cross-platform comparison of sim/check_west_route_export.py: what it accepts and what it refuses."""
import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from sim import check_west_route_export as check
from sim import shipping_west_route as west


class Compare(unittest.TestCase):
    def test_floats_within_tolerance_pass_and_the_largest_difference_is_returned(self):
        stored = {"pose": [1.0, 52.236, -3.141592653589793], "n": 4}
        fresh = {"pose": [1.0, 52.23600000000001, -3.1415926535897927], "n": 4}
        self.assertGreater(check.compare(stored, fresh), 0.)
        self.assertLessEqual(check.compare(stored, fresh), check.TOLERANCE)
        self.assertEqual(check.compare(stored, stored), 0.)

    def test_float_beyond_tolerance_is_refused(self):
        with self.assertRaisesRegex(ValueError, r"\$\.pose\[1\]"):
            check.compare({"pose": [0., 1.0]}, {"pose": [0., 1.0 + 2e-9]})

    def test_non_finite_float_is_refused(self):
        with self.assertRaises(ValueError):
            check.compare([float("nan")], [float("nan")])

    def test_value_types_must_match(self):
        for stored, fresh in ((1, 1.0), (True, 1), ("1", 1), (None, 0.), ([], {})):
            with self.subTest(stored=stored, fresh=fresh), self.assertRaisesRegex(ValueError, "type"):
                check.compare(stored, fresh)

    def test_keys_order_lengths_and_strings_stay_exact(self):
        for stored, fresh in (({"a": 1, "b": 2}, {"b": 2, "a": 1}), ({"a": 1}, {"a": 1, "b": 2}), ([1.0], [1.0, 2.0]),
                              ({"id": "west"}, {"id": "west "}), ({"n": 3}, {"n": 4})):
            with self.subTest(stored=stored, fresh=fresh), self.assertRaises(ValueError):
                check.compare(stored, fresh)


class SurveyRouteDigest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.route = Path(self.tmp.name) / "route.json"
        self.route.write_bytes(b'{\n  "id": "west"\n}\n')
        self.digest = hashlib.sha256(self.route.read_bytes()).hexdigest()
        patcher = mock.patch.object(west, "ROUTE", self.route)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.tmp.cleanup)

    def survey(self, digest, length):
        return {"route_id": "west", check.ROUTE_DIGEST: digest, "length_m": length}

    def test_stored_survey_names_the_stored_route_and_the_fresh_digest_may_differ(self):
        self.assertEqual(check.compare_document(west.AUDIT, self.survey(self.digest, 52.236),
                                                self.survey("0" * 64, 52.236)), 0.)

    def test_stored_survey_with_another_route_digest_is_refused(self):
        with self.assertRaisesRegex(ValueError, "digest of the stored route"):
            check.compare_document(west.AUDIT, self.survey("0" * 64, 52.236), self.survey(self.digest, 52.236))

    def test_the_rest_of_the_survey_is_still_compared(self):
        with self.assertRaises(ValueError):
            check.compare_document(west.AUDIT, self.survey(self.digest, 52.236), self.survey(self.digest, 52.237))

    def test_the_route_digest_is_exempt_only_in_the_survey(self):
        with self.assertRaises(ValueError):
            check.compare_document(west.ROUTE, self.survey(self.digest, 1.0), self.survey("0" * 64, 1.0))


class StandIn(unittest.TestCase):
    def test_equality_records_the_comparison_and_refuses_a_difference(self):
        results = {}
        self.assertTrue(check.WithinTolerance(west.ROUTE, {"x": 1.0}, results) == {"x": 1.0 + 1e-15})
        self.assertIn(west.ROUTE, results)
        with self.assertRaises(ValueError):
            check.WithinTolerance(west.ROUTE, {"x": 1.0}, results) == {"x": 1.1}


if __name__ == "__main__":
    unittest.main()
