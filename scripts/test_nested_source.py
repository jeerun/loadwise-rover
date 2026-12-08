
"""Exercise random reads of a nested Git ZIP under both released storage formats.

Also the kit verifier's reading of the release record: one receipt of an online check from every release.
"""
import io
from pathlib import Path
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from package_submission import SOURCE, embed_source, nested_source, registered_receipts


class NestedArchiveTest(unittest.TestCase):
    def test_expansion_reads_the_only_remaining_source_copy(self):
        with tempfile.TemporaryDirectory() as work:
            source = Path(work) / "source.zip"
            kit = Path(work) / "kit.zip"
            with zipfile.ZipFile(source, "w") as inner:
                inner.writestr("first", b"abc" * 1000)
                inner.writestr("last", b"end")
            verified_bytes = source.read_bytes()
            embed_source(kit, source, (2026, 1, 1, 0, 0, 0))
            self.assertFalse(source.exists())
            with zipfile.ZipFile(kit) as seed, nested_source(seed) as inner, zipfile.ZipFile(kit, "a") as out:
                for name in reversed(inner.namelist()):
                    out.writestr(name, inner.read(name))
            with zipfile.ZipFile(kit) as out, nested_source(out) as inner:
                self.assertIsNone(out.testzip())
                self.assertEqual(out.read(SOURCE), verified_bytes)
                for name in inner.namelist():
                    self.assertEqual(out.read(name), inner.read(name))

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


class RegisteredReceiptsTest(unittest.TestCase):
    def test_the_kit_verifier_reads_one_receipt_of_a_check_from_every_release(self):
        first_orders = "node operator_ui/check_pallet_quick.mjs --check-public"
        coverage = "node operator_ui/check_qnx_coverage.mjs --check-public"
        old = {"id": "old-site", "observed_by": {"results/old/usability/browser.json": first_orders,
                                                 "results/old/qnx-coverage/browser.json": coverage}}
        pages = {"id": "pages-1", "observed_by": {"results/pages/qnx-coverage/browser.json": coverage,
                                                  "results/pages/usability/browser.json": first_orders}}
        found = registered_receipts([old, pages], "check_pallet_quick.mjs")
        self.assertEqual([(receipt, release["id"]) for receipt, release in found],
                         [("results/old/usability/browser.json", "old-site"), ("results/pages/usability/browser.json", "pages-1")])
        none = {"results/old/qnx-coverage/browser.json": coverage}
        two = {**old["observed_by"], "results/old/extra/browser.json": first_orders}
        # A release without the receipt is not skipped, and a second receipt is not passed over.
        for name, observed_by, count in (("none", none, 0), ("two", two, 2)):
            with self.subTest(name), self.assertRaisesRegex(
                    ValueError, f"Release old-site registers {count} receipts of operator_ui/check_pallet_quick.mjs"):
                registered_receipts([{**old, "observed_by": observed_by}, pages], "check_pallet_quick.mjs")
