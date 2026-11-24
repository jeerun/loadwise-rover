"""Ensure one Scout UI generation cannot inherit another generation's film evidence."""
import gzip
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from operator_ui import check_combined_browser_evidence as combined
from operator_ui import check_scout_live_evidence as live


def replace_read(path, data):
    original_read = Path.read_bytes
    return patch.object(Path, "read_bytes", lambda self: data if self == path else original_read(self))


class ScoutCaptureSourceTests(unittest.TestCase):
    def test_changed_filmed_renderer(self):
        archive = live.DEFAULT / "filmed"
        path = archive / "ui-source.json.gz"
        sources = json.loads(gzip.decompress(path.read_bytes()))
        sources["scout_live_scene.js"] += " "
        with replace_read(path, gzip.compress(json.dumps(sources).encode())):
            with self.assertRaisesRegex(AssertionError, "Filmed UI source differs"):
                live.check_filmed_ui(archive, live.read(live.DEFAULT / "browser.json"), live.read(archive / "manifest.json"))

    def test_changed_historical_markup_and_reordered_journals(self):
        template = combined.VIEW / "offline-page-template.html.gz"
        raw = gzip.decompress(template.read_bytes())
        expected = json.loads((combined.VIEW / "offline.json").read_bytes())["standalone_sha256"]
        switched = raw.replace(b"@LOADWISE_JOURNAL[terrain]@", b"@TEMP@")
        switched = switched.replace(b"@LOADWISE_JOURNAL[dispatch]@", b"@LOADWISE_JOURNAL[terrain]@")
        switched = switched.replace(b"@TEMP@", b"@LOADWISE_JOURNAL[dispatch]@")
        for name, changed in (("markup", raw + b" "), ("swapped recordings", switched)):
            with self.subTest(name=name), replace_read(template, gzip.compress(changed)):
                with self.assertRaisesRegex(AssertionError, "Historical factory page differs"):
                    combined.check_filmed_page(expected)

    def test_current_page_requires_its_own_capture(self):
        page = combined.ROOT / "submission/Scout-Factory.html"
        with replace_read(page, page.read_bytes() + b" "):
            with self.assertRaisesRegex(AssertionError, "Current factory page differs"):
                combined.check_current_factory()


if __name__ == "__main__":
    unittest.main()
