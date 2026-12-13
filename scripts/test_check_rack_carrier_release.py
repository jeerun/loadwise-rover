"""Exercise receipt failures using fresh in-memory reads. Never change archived bytes."""
from unittest import TestCase
from unittest.mock import patch

from scripts import check_rack_carrier_release as relay


class RelayChecks(TestCase):
    def test_saved_handoff(self):
        relay.verify()

    def test_changed_record_rejected(self):
        original = relay.read
        cases = (
            ("production", lambda d: d.update(files=399), "Wrong deployment"),
            ("tour-320", lambda d: d.update(unconfirmedOrders=1), "automatic order"),
            ("phone/check", lambda d: d["images"].update(release="0" * 64), "Screenshot"),
            ("desktop/check", lambda d: d["events"][1].update(mast=2.825), "snapshots"),
            ("desktop/receipt", lambda d: d.update(unit_id="F-N2-L3-B4"), "carton"),
            ("phone/receipt", lambda d: d.update(transport_kg=12), "load"),
            ("running", lambda d: d["motion"].update(max_pre_release_station_m=.01), "Running"),
            ("reorders/result", lambda d: d["jobs"][1].update(preparation_s=0), "empty return"),
            ("optics/handoff/manifest", lambda d: d["pose"].update(clear=True), "handoff pose"),
            ("optics/run/manifest", lambda d: d.update(optical_physics_steps=1), "input scene"),
            ("walkthrough/browser-frames", lambda d: d["frames"].pop(), "Walkthrough"),
        )
        for name, change, reason in cases:
            def altered(path):
                data = original(path)
                if path == relay.PROOF / (name + ".json"):
                    change(data)
                return data

            with self.subTest(name=name), patch.object(relay, "read", altered), self.assertRaisesRegex(ValueError, reason):
                relay.verify()

    def test_wrong_clip_rejected(self):
        with self.assertRaisesRegex(ValueError, "Wrong walkthrough"):
            relay.check_clip(relay.PROOF, relay.PROOF / "walkthrough/Handoff.vtt")
