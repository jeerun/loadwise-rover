import unittest

from scripts.driver_photographs import sampled_drive_traversal


class OnboardTraversalTests(unittest.TestCase):
    def test_positions_must_cover_the_aisle_in_the_recorded_direction(self):
        for start, end in ((39.6, 46.3), (46.3, 39.6)):
            direction = 1 if end > start else -1
            for distances, expected in (
                ([.1, 1.4, 3.0, 4.1, 6.4], True),
                ([.1, .1, .1, .1, .1], False),
                ([.1, 1.4, 3.0, 2.4, 6.4], False),
                ([.1, 1.4, 3.0, 4.1, 7.1], False),
            ):
                with self.subTest(start=start, distances=distances):
                    leg = {"start_x_m": start, "end_x_m": end,
                           "observed_states": [{"x": start + direction * d} for d in distances]}
                    self.assertEqual(sampled_drive_traversal(leg), expected)
