"""Negative checks for publishing the archived LWFC run without changing its measurements."""
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from scripts import lwfc_evidence as evidence, lwfc_public_sources as public


class PublicationTests(unittest.TestCase):
    def setUp(self):
        self.index = evidence.evidence_index()
        self.page = (evidence.ROOT / evidence.PAGE).read_bytes()

    def test_current_sources_need_no_git_or_archive(self):
        with patch("subprocess.run", side_effect=AssertionError("Unexpected subprocess")):
            public.check_edition(evidence.ROOT, self.index)
            page = public.public_replay_page(self.page)
            self.assertEqual(public.sha(page), "911fdb71f319b407253703ef9ecfab60a357991377e2be51906f4f7025bccb5b")
            self.assertEqual(public.sha(evidence.filmed_page(self.page, self.index)), evidence.PAGE_SHA256)

    def test_web_preserves_the_recorded_shift_and_binds_real_links(self):
        pattern = rb'<script id="runData" type="application/json">(.*?)</script>'
        payloads = [json.loads(re.search(pattern, page, re.S)[1]) for page in (self.page, public.public_replay_page(self.page))]
        for payload in payloads:
            for row in payload.pop("sources"):
                self.assertEqual(public.sha((evidence.ROOT / row["path"]).read_bytes()), row["sha256_lf"])
            payload["run"]["registered_build"]["claims"].pop("note")
        self.assertEqual(*payloads)
        with self.assertRaisesRegex(ValueError, "reconstructed filmed version"):
            evidence.filmed_page(self.page + b" ", self.index)

    def test_tampered_public_records_are_rejected(self):
        for path in self.index["files"]:
            raw = (evidence.ROOT / path).read_bytes()
            with self.subTest(path=path), self.assertRaisesRegex(ValueError, "Changed public"):
                evidence.require_public(self.index, path, raw + b" ")
        with self.assertRaisesRegex(ValueError, "release digest"):
            evidence.parse_index(public.encoded({**self.index, "source_revision": "not the registered revision"}))

    def test_archive_is_not_trusted_on_filename(self):
        with ZipFile(io.BytesIO(), "w") as z:
            z.writestr("source/" + evidence.PLAN, (evidence.ROOT / evidence.PLAN).read_bytes())
            with self.assertRaisesRegex(ValueError, "Wrong original bytes"):
                evidence.original_bytes(evidence.ROOT, evidence.PLAN, z)
            z.writestr(evidence.PLAN, b"duplicate")
            with self.assertRaisesRegex(ValueError, "Expected one original"):
                evidence.original_bytes(evidence.ROOT, evidence.PLAN, z)

    def test_current_source_directory_without_git_objects(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory)
            files = set(self.index["files"]) | set(public.ALIASES.values()) | {
                evidence.PAGE, evidence.RECEIPT, evidence.MANIFEST, "scripts/lwfc_evidence.py",
                "scripts/lwfc_public_sources.py", "submission/LoadWise-Factory-Control.srt",
                "submission/LoadWise-Factory-Control.mp4"}
            for path in files:
                dest = target / path
                dest.parent.mkdir(parents=True, exist_ok=True)
                try:
                    os.link(evidence.ROOT / path, dest)
                except OSError:
                    shutil.copyfile(evidence.ROOT / path, dest)
            command = [sys.executable, "-m", "scripts.lwfc_public_sources", "--check"]
            env = dict(os.environ, PYTHONPATH=directory, GIT_CEILING_DIRECTORIES=str(target.parent))
            current = subprocess.run(command, cwd=target, env=env, capture_output=True, text=True)
            self.assertEqual(current.returncode, 0, current.stderr)
            self.assertIn("Original source-byte verification requires", current.stdout)
            original = subprocess.run([*command, "--originals"], cwd=target, env=env, capture_output=True, text=True)
            self.assertNotEqual(original.returncode, 0)
            self.assertIn("needs repository object", original.stderr)

    def test_all_originals_rebuild_the_published_bytes(self):
        try:
            evidence.original_bytes(evidence.ROOT, evidence.EDITOR)
        except ValueError as error:
            if "needs repository object" not in str(error):
                raise
            self.skipTest(str(error))
        for path, row in self.index["files"].items():
            with self.subTest(path=path):
                original = evidence.original_bytes(evidence.ROOT, path)
                derived = public.project(path, original)
                self.assertEqual(public.sha(derived), row["public_sha256"])
                if path == evidence.PLAN:
                    before, after = json.loads(original), json.loads(derived)
                    self.assertEqual(after.pop("publication")["registered_original_sha256"], row["original_sha256"])
                    self.assertIn("AI integration assistant", after["status"])
                    self.assertIn("AI integration assistant", after["fault_matrix_revision"]["accepted_by"])
                    before["status"] = after["status"]
                    before["fault_matrix_revision"]["accepted_by"] = after["fault_matrix_revision"]["accepted_by"]
                    self.assertEqual(before, after)
                elif "/screen/" in path:
                    before, after = json.loads(original), json.loads(derived)
                    self.assertEqual(after.pop("publication")["captured_sha256"], row["original_sha256"])
                    self.assertEqual(public.sha(before["guard"].pop("pattern").encode()),
                                     after["guard"].pop("pattern_sha256_utf8"))
                    self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main()
