"""A missing plate, wrong recorded instant or a filled-in force changes the inspection."""
from copy import deepcopy
import unittest

from scripts.check_four_wheels import ROOT, clock, read, review_motion, verify


class Portrait(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tape = review_motion()
        cls.roll = read(ROOT/"exposures.json")
        cls.edit = read(ROOT/"edit.json")
        cls.proof = read(ROOT/"decoded.json")
        clock(cls.edit, cls.tape, cls.roll)

    def test_shutter_mutations(self):
        target = self.edit["list"][22]
        self.assertEqual(target["seq"], 289)
        self.assertIsNone(target["sensors"][0][2])
        for key, replacement in (("time", 5.80), ("run", target["run"][::-1]),
                                 ("gaps", target["gaps"][::-1]), ("length", 71),
                                 ("title", self.edit["list"][20]["title"]),
                                 ("sensors", [[0]*4]*2), ("photos", self.edit["list"][21]["photos"]),
                                 ("rgba", self.edit["list"][21]["rgba"])):
            with self.subTest(field=key):
                altered = deepcopy(self.edit)
                altered["list"][22][key] = replacement
                with self.assertRaises(ValueError):
                    clock(altered, self.tape, self.roll)

    def test_every_decoded_frame_is_required(self):
        with self.assertRaisesRegex(ValueError, "video receipt"):
            verify(self.edit, dict(self.proof, frames=479))


if __name__ == "__main__":
    unittest.main()
