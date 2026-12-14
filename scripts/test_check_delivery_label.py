"""Guard against accepting an averaged or mismatched label detail check."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from isaac_bridge.capture_reach_print import finish
from scripts.check_delivery_label import SIGNED, quality


class AddressTests(unittest.TestCase):
    def setUp(self):
        self.rows = [[n, f"{n:064x}", .35, 8, .91, 32] for n in SIGNED]

    def test_complete_panel_window(self):
        self.assertEqual(quality(self.rows), dict(inspected=412, original_below=412,
                                                  selected_min_correlation=.91, selected_min_sd=32))

    def test_do_not_hide_one_soft_frame_in_the_average(self):
        for change in ((.4, 28.), (.94, 7.), (float("nan"), 21.)):
            self.rows[12][4:] = change
            with self.assertRaisesRegex(ValueError, "frame 1520"):
                quality(self.rows)

    def test_repeated_sample(self):
        with self.assertRaisesRegex(ValueError, "repeated"):
            quality(self.rows[:-1]+self.rows[-2:-1])

    def test_never_borrow_a_different_capture_or_edit_it_in_place(self):
        from types import SimpleNamespace

        with TemporaryDirectory() as folder:
            root = Path(folder)
            old, new = root/"old", root/"new"
            for p in [old, new]:
                p.mkdir()
                (p/"manifest.json").write_bytes(p.name.encode())
            opts = SimpleNamespace(original=old, out=new)
            with self.assertRaisesRegex(ValueError, "same scene"):
                finish(opts, None, [], False, False)
            with self.assertRaisesRegex(RuntimeError, "texture"):
                finish(opts, None, [], False, True)
            self.assertEqual((old/"manifest.json").read_bytes(), b"old")
            self.assertEqual([p.name for p in new.iterdir()], ["manifest.json"])


if __name__ == "__main__":
    unittest.main()
