"""Mutate copies of the receipts. The original files and media stay unchanged."""
import unittest
from unittest.mock import patch

from scripts.check_reach_pair_release import (
    DEPLOY, PAGES, PAIR, PROOF, channel_values, check_channels, check_pair, check_running, observations, read,
)


class PairedStop(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.samples = observations()

    def setUp(self):
        self.note = read(PAIR/"1440x900.json")
        self.frame = self.note["pairs"][2]

    def rejected(self):
        with self.assertRaises(ValueError):
            check_pair(self.note, *self.samples)

    def test_compact_insets_only_on_request(self):
        for size in ("1440x900", "1366x768", "390x844", "320x568", "844x390"):
            check_pair(read(PAIR/(size+".json")), *self.samples)

    def test_crossed_trials(self):
        self.frame["states"].reverse()
        self.rejected()

    def test_wrong_host_on_normal_clock(self):
        original = read(DEPLOY/"running.json")
        with patch("scripts.check_reach_balance_release.read", side_effect=[original, read(DEPLOY/"desktop/receipt.json")]):
            with self.assertRaisesRegex(ValueError, "Running order"):
                check_running(DEPLOY, original["manifest"], host=PAGES)

    def test_unmatched_time(self):
        self.frame["time"] += .02
        self.rejected()

    def test_peak_from_different_instant(self):
        self.note["pairs"][0]["states"][1]["gap_mm"] = self.note["pairs"][3]["states"][1]["gap_mm"]
        self.rejected()

    def test_missing_profile(self):
        self.frame["insets"] = 1
        self.rejected()

    def test_missing_source(self):
        self.note["archives"].pop()
        self.rejected()

    def test_missing_chart_entry(self):
        self.frame["points"] -= 1
        self.rejected()

    def test_height_and_motion(self):
        for metric in ("speed_mps", "stroke_m", "gap_mm"):
            with self.subTest(metric=metric):
                self.frame["states"][1][metric] += .05
                self.rejected()
                self.frame["states"][1][metric] -= .05


class LoadMotion(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.expected = channel_values()

    def setUp(self):
        self.note = read(PROOF/"channels/390x844.json")
        check_channels(self.note, self.expected)

    def test_stop_interval_is_shorter_than_the_trial(self):
        # The full-run maximum on the pallet is later than the displayed window.
        self.note["channels"]["box"].update(peak=594, maximum="0.120 mm")
        with self.assertRaisesRegex(ValueError, "window"):
            check_channels(self.note, self.expected)

    def test_do_not_swap_vehicles(self):
        self.note["channels"]["pallet"]["at_peak"].reverse()
        with self.assertRaisesRegex(ValueError, "channel"):
            check_channels(self.note, self.expected)

    def test_change_of_channel_keeps_time(self):
        self.note["channels"]["roll"]["at_change"] = self.note["channels"]["roll"]["at_peak"]
        with self.assertRaisesRegex(ValueError, "channel"):
            check_channels(self.note, self.expected)

    def test_do_not_advance_held_order(self):
        self.note["held_channels"]["stamp"] += .02
        with self.assertRaisesRegex(ValueError, "paused"):
            check_channels(self.note, self.expected)
