"""Regression checks for rejecting misleading edits to optional UHD review media."""
import tempfile
import unittest
import base64
from importlib.util import find_spec
from pathlib import Path

from scripts.check_master_hdr import blocks, exr_header, samples
from scripts.check_review_master import THUMB, asset, digest, member, pixel_check, required_ticks, timeline


class MasterEvidenceTest(unittest.TestCase):
    # A 4 x 17 image encoded independently using OpenCV 4.14's OpenEXR ZIP writer.
    # Every B sample is -1, G is 0.25, and R repeats (0, 1, 2, 8).
    FLOAT_IMAGE=base64.b64decode(
        'di8xAQIAAABjaGFubmVscwBjaGxpc3QANwAAAEIAAQAAAAAAAAABAAAAAQAAAEcAAQAAAAAAAAABAAAAAQAAAFIAAQAAAAAAAAAB'
        'AAAAAQAAAABjb21wcmVzc2lvbgBjb21wcmVzc2lvbgABAAAAA2RhdGFXaW5kb3cAYm94MmkAEAAAAAAAAAAAAAAAAwAAABAAAABk'
        'aXNwbGF5V2luZG93AGJveDJpABAAAAAAAAAAAAAAAAMAAAAQAAAAbGluZU9yZGVyAGxpbmVPcmRlcgABAAAAAHBpeGVsQXNwZWN0'
        'UmF0aW8AZmxvYXQABAAAAAAAgD9zY3JlZW5XaW5kb3dDZW50ZXIAdjJmAAgAAAAAAAAAAAAAAHNjcmVlbldpbmRvd1dpZHRoAGZs'
        'b2F0AAQAAAAAAIA/AEkBAAAAAAAAagEAAAAAAAAAAAAAGQAAAHicY2gY2sAGiH8Asc+elo4vQ5ANAFJ7zskQAAAAFAAAAHicY2hA'
        'ABsg/gHEPntaOgCKnAvJ')

    def test_float_file_channels_and_dimensions(self):
        self.assertEqual(exr_header(self.FLOAT_IMAGE,4,17),(329,362))
        with self.assertRaises(ValueError):
            exr_header(self.FLOAT_IMAGE,17,4)

    @unittest.skipUnless(find_spec('numpy'),'Full HDR validation uses NumPy')
    def test_floating_values_survive_independent_decode(self):
        self.assertEqual(samples(self.FLOAT_IMAGE,4,17),(-1.,8.,34))
        first_row=next(blocks(self.FLOAT_IMAGE,4,17))[1][0]
        self.assertEqual(first_row.tolist(),[[0.,.25,-1.],[1.,.25,-1.],[2.,.25,-1.],[8.,.25,-1.]])
        with self.assertRaises(ValueError):
            samples(self.FLOAT_IMAGE[:-5],4,17)

    @unittest.skipUnless(find_spec('numpy'),'Tiled inspection validation uses NumPy')
    def test_overlap_thumbnails_use_the_complete_image_edges(self):
        import numpy as np
        from scripts.check_inspection_plates import box
        strip=np.full((2208,48,3),71,np.uint8)
        strip[:,-1]=193
        thumb=box(strip)
        self.assertTrue(np.isfinite(thumb).all())
        self.assertTrue((thumb[:,0]==71).all() and (thumb[:,-1]==193).all())

    def test_preserves_raw_half_rate_timestamps(self):
        raw=[{'tick':i,'time_s':(i+1)/50} for i in range(886)]
        ticks=required_ticks(raw,'turn',8.54,25)
        self.assertEqual((ticks[0],ticks[-1],len(ticks)),(389,509,61))
        self.assertEqual(required_ticks(raw,'full',8.54,25),list(range(1,886,2)))
        entries=[{'source_tick':t,'sim_time_s':raw[t]['time_s'],'file':str(t)} for t in ticks]
        self.assertEqual(timeline(entries,raw,25),ticks)
        for edited in ([*entries[:3],*entries[4:]],
                       [{**entries[0],'source_tick':entries[1]['source_tick']},*entries[1:]],
                       [entries[0],{**entries[1],'file':entries[0]['file']},*entries[2:]]):
            with self.subTest(first=edited[:4]),self.assertRaises(ValueError):
                timeline(edited,raw,25)

    def test_frame_swap_and_truncation_fail_after_decode(self):
        span=THUMB[0]*THUMB[1]*3
        dark=bytes([0,5,25])*(span//3)
        bright=bytes([110,130,200])*(span//3)
        sequence=dark+bright
        self.assertEqual(pixel_check(sequence,sequence,2)['max_mean_rgb_error_8bit'],0)
        for corrupted in (bright+dark,sequence[:-1]):
            with self.assertRaises(ValueError):
                pixel_check(sequence,corrupted,2)

    def test_media_cannot_escape_package_or_reuse_changed_bytes(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            folder=root/'package'
            folder.mkdir()
            original=folder/'frame.png'
            original.write_bytes(b'original pixels')
            sibling=root/'another.png'
            sibling.write_bytes(original.read_bytes())
            record={'file':original.name,'bytes':original.stat().st_size,'sha256':digest(original)}
            self.assertEqual(asset(folder,record),original)
            for name in ('../another.png',str(sibling)):
                with self.assertRaises(ValueError):
                    member(folder,name)
            original.write_bytes(b'different bytes')
            with self.assertRaises(ValueError):
                asset(folder,record)


if __name__=='__main__':
    unittest.main()
