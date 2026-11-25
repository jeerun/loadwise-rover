
"""Exercise random reads of a nested Git ZIP under both released storage formats."""
import io
from pathlib import Path
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from package_submission import SOURCE, nested_source


class NestedArchiveTest(unittest.TestCase):
    def test_nested_members_remain_seekable(self):
        payload = io.BytesIO()
        with zipfile.ZipFile(payload, "w") as inner:
            inner.writestr("README.md", b"first")
            inner.writestr("last.txt", b"last")
        with tempfile.TemporaryDirectory() as work:
            for method in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                with self.subTest(method=method):
                    path = Path(work) / f"kit-{method}.zip"
                    with zipfile.ZipFile(path, "w") as target:
                        target.writestr("before", b"x" * 4096)
                        entry = zipfile.ZipInfo(SOURCE)
                        entry.compress_type = method
                        with target.open(entry, "w", force_zip64=True) as member:
                            member.write(payload.getvalue())
                        target.writestr("after", b"x" * 8192)
                    with zipfile.ZipFile(path) as outer, nested_source(outer) as inner:
                        self.assertEqual(inner.read("last.txt"), b"last")
                        self.assertEqual(inner.read("README.md"), b"first")
                        self.assertIsNone(inner.testzip())
