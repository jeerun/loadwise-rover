import gzip
import hashlib
import io
from pathlib import Path
import sys
import unittest
from zipfile import ZipFile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from package_submission import verify_recorded_producer


class ArchivedRigProducerTests(unittest.TestCase):
    def test_exact_named_source_is_read_from_the_reviewer_zip(self):
        path="sim/parameters.py"
        original=b"# photographed plant\n"
        expected=hashlib.sha256(original).hexdigest()
        member="results/endurance-v2/sources/pre-endurance/parameters-"+expected[:16]+".gz"
        for snapshot,snapshot_bytes,should_pass in (
                (member,original,True),(member,b"tampering",False),(member.replace("parameters-","stage-"),original,False)):
            with self.subTest(snapshot=snapshot,should_pass=should_pass):
                with ZipFile(io.BytesIO(),"w") as archive:
                    archive.writestr(path,b"# changed after photography\n")
                    archive.writestr(snapshot,gzip.compress(snapshot_bytes))
                    if should_pass:
                        verify_recorded_producer(archive,path,expected)
                    else:
                        with self.assertRaisesRegex(ValueError,"differs from authored geometry"):
                            verify_recorded_producer(archive,path,expected)

    def test_current_source_can_supply_unchanged_capture(self):
        with ZipFile(io.BytesIO(),"w") as archive:
            archive.writestr("isaac_bridge/finish.py",b"# finish\r\n")
            verify_recorded_producer(archive,"isaac_bridge/finish.py",hashlib.sha256(b"# finish\n").hexdigest())
            with self.assertRaisesRegex(ValueError,"differs from authored geometry"):
                verify_recorded_producer(archive,"isaac_bridge/finish.py","0"*64)


if __name__=="__main__":
    unittest.main()
