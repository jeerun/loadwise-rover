"""Tests for scripts/verify_pages_site.py on a small synthetic staged site (no network, loopback only)."""
import contextlib
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from scripts import verify_pages_site as pages


def stage(folder, files):
    for name, data in files.items():
        path = Path(folder, name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    manifest = dict(schema=pages.SCHEMA, files={name: dict(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
                                                for name, data in sorted(files.items())})
    Path(folder, "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


SITE = {
    "index.html": b'<!doctype html><a href="submission/Map.html">Map</a><script>location.replace(new URL("submission/Map.html",location.href))</script>',
    "submission/Map.html": b'<!doctype html><img src="../results/a.jpg"><a href="../index.html">Home</a>',
    "results/a.jpg": b"\xff\xd8\xff jpeg bytes",
    "results/b.json.gz": b"\x1f\x8b gzip bytes",
}


class VerifyPagesSiteTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dist = Path(self.tmp.name, "dist")
        stage(self.dist, SITE)

    def tearDown(self):
        self.tmp.cleanup()

    def quiet(self, call, *args):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            try:
                result = call(*args)
            except SystemExit as stop:
                return stop.code, out.getvalue()
        return result, out.getvalue()

    def test_staged_site_passes(self):
        code, out = self.quiet(pages.main, ["--dist", str(self.dist)])
        self.assertEqual(code, 0, out)
        self.assertIn("PASS staged site: 4 files", out)

    def test_root_reference_and_changed_file_fail(self):
        Path(self.dist, "submission/Map.html").write_bytes(SITE["submission/Map.html"].replace(b"../results", b"/results"))
        code, out = self.quiet(pages.main, ["--dist", str(self.dist)])
        self.assertTrue(str(code).startswith("FAIL"))
        self.assertIn("staged file differs from the manifest: submission/Map.html", out)
        stage(self.dist, dict(SITE, **{"submission/Map.html": b'<a href="/submission/Other.html">x</a>'}))
        code, out = self.quiet(pages.main, ["--dist", str(self.dist)])
        self.assertIn("submission/Map.html: href=\"/submission/Other.html", out)

    def test_console_only_requests_are_allowed(self):
        stage(self.dist, dict(SITE, **{"submission/Live.js": b'fetch("/api/square/status",{cache:"no-store"})'}))
        code, out = self.quiet(pages.main, ["--dist", str(self.dist)])
        self.assertEqual(code, 0, out)

    def test_served_under_project_path(self):
        receipt = Path(self.tmp.name, "receipt.json")
        code, out = self.quiet(pages.main, ["--dist", str(self.dist), "--serve-local", "--receipt", str(receipt)])
        self.assertEqual(code, 0, out)
        record = json.loads(receipt.read_text(encoding="utf-8"))
        self.assertEqual((record["status"], record["files"], record["mismatches"]), ("PASS", 4, []))
        # This guards a Windows run: there a text file gets CRLF unless the writer names the newline. On Linux and
        # macOS it cannot fail, so the CI jobs, which run on Ubuntu, do not exercise it.
        self.assertNotIn(b"\r", receipt.read_bytes(), "The record has LF line endings on every platform")

    def test_deployed_difference_is_reported(self):
        server, base = pages.serve(self.dist)
        try:
            Path(self.dist, "results/a.jpg").write_bytes(b"\xff\xd8\xff other bytes")
            record = pages.check_url(base, self.dist, 2, 10)
        finally:
            server.shutdown()
            server.server_close()
        self.assertEqual(record["status"], "FAIL")
        self.assertEqual([m["path"] for m in record["mismatches"]], ["results/a.jpg"])

    def test_outside_the_project_path_is_not_served(self):
        server, base = pages.serve(self.dist)
        try:
            with self.assertRaises(SystemExit):
                pages.check_url(base.replace(pages.PROJECT_PATH, "/"), self.dist, 2, 10)
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
