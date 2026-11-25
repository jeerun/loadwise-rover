import errno
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import package_source


class PublishVerifiedTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.source = Path(self.temp.name, "candidate.zip")
        self.out = Path(self.temp.name, "released.zip")
        self.source.write_bytes(b"verified source archive")

    def test_same_volume_publishes_existing_bytes_without_a_copy(self):
        probe = self.source.with_name("link-probe")
        try:
            os.link(self.source, probe)
        except (OSError, NotImplementedError) as error:
            self.skipTest(f"Test volume cannot create a hard link: {error}")
        probe.unlink()
        with patch.object(package_source.shutil, "copyfileobj", side_effect=AssertionError("unexpected copy")):
            package_source.publish_verified(self.source, self.out)
        self.assertTrue(self.source.samefile(self.out))
        self.source.unlink()
        self.assertEqual(self.out.read_bytes(), b"verified source archive")

    def test_existing_destination_is_preserved_with_both_methods(self):
        self.out.write_bytes(b"owned by an earlier invocation")
        with self.assertRaises(FileExistsError):
            package_source.publish_verified(self.source, self.out)
        with patch.object(package_source.os, "link", side_effect=OSError(errno.EPERM, "links forbidden")):
            with self.assertRaises(FileExistsError):
                package_source.publish_verified(self.source, self.out)
        self.assertEqual(self.out.read_bytes(), b"owned by an earlier invocation")

    def test_unavailable_links_use_an_exclusive_copy(self):
        with patch.object(package_source.os, "link", side_effect=OSError(errno.EXDEV, "cross volume")):
            package_source.publish_verified(self.source, self.out)
        self.assertFalse(self.source.samefile(self.out))
        self.assertEqual(self.source.read_bytes(), self.out.read_bytes())

    def test_out_of_space_cleans_up_only_this_partial_output(self):
        def partial(source, destination, **kwargs):
            destination.write(source.read(3))
            raise OSError(errno.ENOSPC, "out of space")
        with patch.object(package_source.os, "link", side_effect=OSError(errno.ENOTSUP, "unsupported")), \
             patch.object(package_source.shutil, "copyfileobj", side_effect=partial):
            with self.assertRaises(OSError) as caught:
                package_source.publish_verified(self.source, self.out)
        self.assertEqual(caught.exception.errno, errno.ENOSPC)
        self.assertFalse(self.out.exists())
        self.assertEqual(self.source.read_bytes(), b"verified source archive")
