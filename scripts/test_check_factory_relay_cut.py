"""These mutations must invalidate the stored private film receipts."""
import unittest

from scripts.check_factory_relay_cut import BASE, MOVIE, audio, captions, inputs, read, verify
from scripts.check_delivery_lighting import OUT, flash, ledgers, summarize


class FactoryFilmTests(unittest.TestCase):
    def test_splice_changes_an_english_time(self):
        events = list(captions(BASE/(MOVIE+".srt")))
        start, end, words = events[24]
        events[24] = (start+25, end, words)
        with self.assertRaisesRegex(ValueError, "captions"):
            audio(inputs(), read(BASE/"script.json"), read(BASE/"voice.json")["cues"], events)

    def test_mixed_ticket_link_or_images(self):
        mix = inputs()
        verify(read(BASE/"verified.json"), mix)
        for alter in (lambda r: r["qr"][0].update(target="https://example.org"),
                      lambda r: r["sound"].update(cues=49),
                      lambda r: r["decoded"].update(identical=3870),
                      lambda r: r["spans"][1]["indices"].__setitem__(43, 500),
                      lambda r: r["spans"][3].update(sha256=r["spans"][4]["sha256"])):
            record = read(BASE/"verified.json")
            alter(record)
            with self.assertRaises(ValueError):
                verify(record, mix)

    def test_light_probes(self):
        self.assertEqual(flash(10, 11, 12), 0)
        self.assertEqual(flash(80, 130, 81), 49)
        self.assertEqual(flash(130, 80, 129), 49)
        keys = ledgers()
        for n, field, value in [(166, 4, 47.54), (1610, 3, None), (1600, 2, 190)]:
            rows = read(OUT/"light.json")["measurements"]
            rows[n][field] = value
            with self.assertRaises(ValueError):
                summarize(rows, keys)


if __name__ == "__main__":
    unittest.main()
