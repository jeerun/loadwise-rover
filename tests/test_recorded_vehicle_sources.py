import gzip
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts import recorded_source as recorded


class RecordedVehicleSourceTests(unittest.TestCase):
    def test_matches_actual_frozen_bytes_and_rejects_tampered_current_or_archive(self):
        original=b"# original plant\n"
        current=b"# commissioned plant\n"
        key=lambda data: hashlib.sha256(data).hexdigest()
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            source=base/"sim/gazebo_world.py"
            source.parent.mkdir()
            archive=base/"archive"
            archive.mkdir()
            source.write_bytes(current)
            with patch.object(recorded,"ROOT",base), patch.object(recorded,"PRE_ENDURANCE",archive):
                before=recorded.snapshot_path("sim/gazebo_world.py",key(original))
                before.write_bytes(gzip.compress(original))
                self.assertTrue(recorded.source_matches(source,key(original)))
                self.assertTrue(recorded.source_matches(source,key(current)))
                source.write_bytes(b"# incompatible vehicle\n")
                self.assertFalse(recorded.source_matches(source,key(current)))
                before.write_bytes(gzip.compress(current))
                self.assertFalse(recorded.source_matches(source,key(original)))


if __name__=="__main__":
    unittest.main()
