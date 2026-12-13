"""Fail closed when material from two trials or two instants is interchanged."""
import copy
import unittest

from scripts.check_reach_short import (
    FILM, LENGTH, OPTICS, PROOF, captions, captures, deployment, event, journal, optics, read, track,
)


class Conform(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.screens = read(FILM / "captures.json")
        cls.manifest = deployment(PROOF)

    def test_capture(self):
        self.assertEqual(captures(self.screens, self.manifest), 234)

    def test_first_native_grant_needs_matching_reply(self):
        copy_of_take = copy.deepcopy(self.screens)
        stills = copy_of_take["files"]
        stills["native-high-686"]["fields"]["packet"] = stills["native-high-75"]["fields"]["packet"]
        with self.assertRaisesRegex(ValueError, "packet for native-high #686"):
            captures(copy_of_take, self.manifest)

    def test_last_sparkline_value_also_checked(self):
        copy_of_take = copy.deepcopy(self.screens)
        copy_of_take["files"]["direct-low-312"]["gaps"][2] += .001
        with self.assertRaisesRegex(ValueError, "wheel reading for direct-low #312"):
            captures(copy_of_take, self.manifest)

    def test_target_is_not_ground_speed(self):
        copy_of_take = copy.deepcopy(self.screens)
        first = copy_of_take["files"]["native-high-686"]["fields"]
        self.assertNotEqual(first["command"], first["third"])
        first["third"] = first["command"]
        with self.assertRaisesRegex(ValueError, "third for native-high #686"):
            captures(copy_of_take, self.manifest)

    def test_continuity(self):
        frames = [event(n) for n in range(LENGTH)]
        self.assertEqual([s["rtx"] for s in frames if "rtx" in s], list(range(780)))
        self.assertEqual([s.get("host") for s in frames[559:645]], [288] + [289]*84 + [290])
        self.assertEqual([s.get("native") for s in frames[926:989]], [682] + [686]*61 + [688])
        self.assertEqual(frames[1630:], [{"still": 760}]*150)

    def test_edited_picture_at_transfer(self):
        images = "a"*64
        log = dict(schema="loadwise-lift-conform/1", frames=LENGTH, app_manifest=self.manifest,
                   images=images, visuals="b"*64, events=[dict(n=n, **event(n)) for n in range(LENGTH)])
        journal(log, self.manifest, images)
        log["events"][1504]["rtx"] -= 1
        with self.assertRaisesRegex(ValueError, "film frame 1504"):
            journal(log, self.manifest, images)

    def test_wrong_plate_time(self):
        sequence = read(OPTICS / "gallery.json")
        poses = track()
        optics(sequence, poses, "gallery")
        sequence["images"][0][1] += .001
        with self.assertRaisesRegex(ValueError, "exposure"):
            optics(sequence, poses, "gallery")

    def test_mistimed_custody(self):
        poses = track()
        poses["frames"][653]["owner"] = "PT1"
        with self.assertRaisesRegex(ValueError, "custody"):
            optics(read(OPTICS / "gallery.json"), poses, "gallery")

    def test_different_voice_or_caption(self):
        srt = (FILM / "captions.srt").read_text(encoding="utf8")
        args = [read(FILM / x) for x in ("edit.json", "voice.json", "script2.json")]
        chapters = (FILM / "chapters.txt").read_text(encoding="utf8")
        captions(*args, srt, chapters)
        with self.assertRaisesRegex(ValueError, "Caption 1 "):
            captions(*args, srt.replace("00,233", "00,234", 1), chapters)
        args[2][0][2] = "A different truck."
        with self.assertRaisesRegex(ValueError, "Changed lines"):
            captions(*args, srt, chapters)


if __name__ == "__main__":
    unittest.main()
