"""A reviewer may carry forward only an encoding of the same measured Float32 samples."""
import base64
import gzip
import json
import math
import struct
import unittest
from copy import deepcopy

from operator_ui.export_sim_library import reuse_sdf_roundoff, reuse_verified_motion


def encoded(raw, level):
    return base64.b64encode(gzip.compress(raw,compresslevel=level,mtime=0)).decode("ascii")


class PublishedEncoding(unittest.TestCase):
    samples = struct.pack("<7f",1,2,3,0,0,0,1) * 30

    def case(self, motion):
        return {"directory":"trial/a","inputs":{"poses.json.gz":"source-hash"},"motion":motion}

    def release(self, case):
        return b'<script type="application/json" id="recordings">' + json.dumps([case]).encode() + b'</script>'

    def test_accepts_different_compression_of_identical_samples(self):
        generated = self.case(encoded(self.samples,0))
        shipped = self.case(encoded(self.samples,9))
        self.assertNotEqual(generated["motion"],shipped["motion"])
        reuse_verified_motion([generated],self.release(shipped))
        self.assertEqual(generated["motion"],shipped["motion"])

    def test_rejects_tampered_sample_and_noncanonical_member_boundaries(self):
        raw = gzip.compress(self.samples,mtime=0)
        for invalid in (gzip.compress(self.samples[:-1]+b"X",mtime=0), raw[:-1], raw+gzip.compress(b"",mtime=0)):
            with self.subTest(length=len(invalid)), self.assertRaises(ValueError):
                reuse_verified_motion([self.case(encoded(self.samples,0))],
                                      self.release(self.case(base64.b64encode(invalid).decode())))

    def test_changed_source_never_reuses_published_payload(self):
        fresh=self.case(encoded(self.samples,0))
        old=self.case(encoded(b"different",9))
        old["inputs"] = {"poses.json.gz":"old-source-hash"}
        reuse_verified_motion([fresh],self.release(old))
        self.assertEqual(gzip.decompress(base64.b64decode(fresh["motion"])),self.samples)


class SdfQuaternionRoundoff(unittest.TestCase):
    @staticmethod
    def shape(q):
        return {"anchor":"base", "name":"mast", "type":"box", "size":[1,2,3],
                "chain":[{"inverse":[0.,1.,2.,0.,q,0.,.7071067811865476]}]}

    def test_one_and_two_representable_steps_restore_only_rotation(self):
        published = .7071067811865464
        for source in (math.nextafter(published,0.), .7071067811865462):
            fresh, old = self.shape(source), self.shape(published)
            reuse_sdf_roundoff([fresh],[old])
            self.assertEqual(fresh,old)

    def test_larger_rotation_and_all_geometry_or_translation_changes_remain_visible(self):
        source = self.shape(.7071067811865462)
        edited_values = (("large rotation", {"chain":[{"inverse":[0.,1.,2.,0.,.70,0.,1.]}]}),
                         ("translation", {"chain":[{"inverse":[.0001,1.,2.,0.,.7071067811865464,0.,1.]}]}),
                         ("attachment", {"anchor":"payload"}), ("dimension", {"size":[1,2,4]}))
        for label, edits in edited_values:
            fresh, old = deepcopy(source), self.shape(.7071067811865464)
            old.update(edits)
            with self.subTest(label=label):
                reuse_sdf_roundoff([fresh],[old])
                self.assertEqual(fresh,source)

    def test_different_sdf_digest_cannot_reuse_any_rotation(self):
        source = {"directory":"a", "inputs":{"world.sdf":"current"},
                  "motion":encoded(b"recorded",6), "shapes":[self.shape(.7071067811865462)]}
        old = deepcopy(source)
        old["inputs"]["world.sdf"]="changed"
        old["shapes"]=[self.shape(.7071067811865464)]
        fresh=deepcopy(source)
        reuse_verified_motion([fresh],PublishedEncoding().release(old))
        self.assertEqual(fresh,source)
