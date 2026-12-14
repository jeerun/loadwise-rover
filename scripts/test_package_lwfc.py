"""Exercise the portable LWFC evidence checks on the actual film, sources and receiver page."""
import io
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import package_submission as kit
from scripts import lwfc_evidence


class CheckoutMembers:
    def __init__(self, overrides=None):
        self.overrides = overrides or {}

    def read(self, name):
        if name in self.overrides:
            return self.overrides[name]
        return (kit.ROOT / name).read_bytes()


class MemberFacts(dict):
    """Hash real bytes on demand, just as the outer ZIP manifest verifier does."""
    def __init__(self, archive):
        super().__init__()
        self.archive = archive

    def __contains__(self, name):
        return name in self.archive.overrides or (kit.ROOT / name).is_file()

    def __missing__(self, name):
        if name not in self:
            raise KeyError(name)
        raw = self.archive.read(name)
        self[name] = dict(bytes=len(raw), sha256=kit.sha(raw))
        return self[name]

    def get(self, name, default=None):
        return self[name] if name in self else default


class FilmSelectionTests(unittest.TestCase):
    film = "submission/LoadWise-Rack-Dispatch.mp4"
    original = tuple(kit.ONE_MAP+n for n in ("master.json", "qr-artwork.json", "LoadWise-Rover.png",
                                              "LoadWise-One-Map.srt"))

    def select(self, names, changes=None, prefix="", upload_dir=None):
        checkout = CheckoutMembers(changes)
        data = io.BytesIO()
        files = {}
        with zipfile.ZipFile(data, "w") as zid:
            for key in names:
                raw = checkout.read(key)
                zid.writestr(prefix+key, raw)
                files[key] = dict(bytes=len(raw), sha256=kit.sha(raw))
        with zipfile.ZipFile(data) as archive:
            return kit.film_selection(archive, files, self.film, 136, prefix, upload_dir=upload_dir)

    def test_five_robot_upload_and_offline_study_are_distinct(self):
        result = self.select(self.original)
        self.assertEqual(result["recommended_film"]["use"], "offline study only")
        upload = result["upload_master"]
        self.assertEqual(upload["file"], "LoadWise-One-Map.mp4")
        self.assertEqual(upload["url"], "https://loadwiserover.com/")
        self.assertEqual(upload["seconds"], 170.2)
        self.assertEqual(upload["sha256"], "34cac83be3f02d61b1f218b7257fe3ba1ae31d004ec2521636ac0da461fe7187")

    def test_rejects_substituted_qr_target_or_artwork(self):
        path = kit.ONE_MAP + "master.json"
        old = CheckoutMembers().read(path).replace(b"loadwiserover.com", b"previous.invalid")
        for change in ({path:old}, {kit.ONE_MAP+"LoadWise-Rover.png":b"other"}):
            with self.assertRaisesRegex(ValueError, "Wrong One Map"):
                self.select(self.original, change)

    def test_incomplete_relay_does_not_fall_back_to_previous_cut(self):
        with self.assertRaisesRegex(ValueError, "Incomplete Factory Relay"):
            self.select(self.original+(kit.RELAY+"mix.json",))
        with self.assertRaisesRegex(ValueError, "predates Factory Relay"):
            self.select(self.original, upload_dir=kit.ROOT)

    def test_factory_relay_in_both_archives(self):
        expected = json.loads(CheckoutMembers().read(kit.RELAY+"verified.json"))
        for prefix in ("", "loadwise-rover/"):
            result = self.select(self.original+kit.RELAY_ASSETS, prefix=prefix)
            upload = result["upload_master"]
            self.assertEqual(result["recommended_film"], dict(path=self.film, seconds=136, use="offline study only"))
            self.assertEqual(upload["file"], "LoadWise-Factory-Relay.mp4")
            self.assertEqual(upload["seconds"], 178.04)
            self.assertEqual(upload["captions"], kit.RELAY+"LoadWise-Factory-Relay.srt")
            self.assertEqual(upload["url"], "https://loadwiserover.com/")
            self.assertEqual(upload["sha256"], expected["sha256"])

    def test_rejects_swapped_delivery_source_qr_or_captions_from_zip(self):
        film = kit.RELAY+"verified.json"
        source = kit.BALANCE+"delivery/4k.json"
        for path, edit in [(film, lambda v: v["qr"][1].update(target="https://example.org/")),
                           (source, lambda v: v.update(sha256="0"*64))]:
            receipt = json.loads(CheckoutMembers().read(path))
            edit(receipt)
            with self.assertRaises(ValueError):
                self.select(self.original+kit.RELAY_ASSETS, {path: json.dumps(receipt).encode()})
        with self.assertRaisesRegex(ValueError, "digest"):
            self.select(self.original+kit.RELAY_ASSETS, {
                kit.RELAY+"LoadWise-Factory-Relay.srt": CheckoutMembers().read(kit.ONE_MAP+"LoadWise-One-Map.srt")})

    def test_earlier_kit(self):
        self.assertEqual(kit.film_selection(None, {}, self.film, 136),
                         dict(recommended_film=dict(path=self.film, seconds=136)))


class LwfcKitTests(unittest.TestCase):
    def test_standalone_verifies_actual_film_and_public_sources_without_history(self):
        archive = CheckoutMembers()
        files = MemberFacts(archive)
        with patch.object(lwfc_evidence, "original_bytes", side_effect=AssertionError("Unexpected history access")):
            sources = kit.LwfcKitProvenance(archive, files)
            kit.factory_control_evidence(archive, files, sources)
            kit.lwfc_film_evidence(archive, files, sources)
        self.assertEqual(sources.report()["public_files_verified"], 17)
        self.assertEqual(sources.report()["original_files_verified"], 0)

    def test_edited_public_member_rejected_even_with_its_own_matching_kit_hash(self):
        name = lwfc_evidence.PLAN
        archive = CheckoutMembers({name: (kit.ROOT / name).read_bytes() + b" "})
        with self.assertRaisesRegex(ValueError, "Changed public LWFC file"):
            kit.LwfcKitProvenance(archive, MemberFacts(archive))

    def test_external_source_zip_with_incorrect_original_is_rejected(self):
        archive = CheckoutMembers()
        index = lwfc_evidence.evidence_index(kit.ROOT)
        with io.BytesIO() as data:
            with zipfile.ZipFile(data, "w") as original:
                for name in index["files"]:
                    original.writestr("loadwise-rover/" + name, archive.read(name))
            with zipfile.ZipFile(data) as original, self.assertRaisesRegex(ValueError, "Wrong original bytes"):
                kit.LwfcKitProvenance(archive, MemberFacts(archive), original_zip=original)

    @unittest.skipUnless(os.environ.get("LWFC_TEST_ORIGINAL_BYTES") == "1", "requires the pinned Git revision")
    def test_original_source_zip_verifies_and_rejects_one_appended_byte(self):
        archive = CheckoutMembers()
        files = MemberFacts(archive)
        from_git = kit.LwfcKitProvenance(archive, files, require_originals=True)
        self.assertEqual(from_git.report()["original_files_verified"], 17)
        for tamper in (False, True):
            with self.subTest(tamper=tamper), io.BytesIO() as data:
                with zipfile.ZipFile(data, "w") as original:
                    for name, raw in from_git.originals.items():
                        if tamper and name == lwfc_evidence.PLAN:
                            raw += b" "
                        original.writestr("loadwise-rover/" + name, raw)
                with zipfile.ZipFile(data) as original:
                    if tamper:
                        with self.assertRaisesRegex(ValueError, "Wrong original bytes"):
                            kit.LwfcKitProvenance(archive, files, original_zip=original)
                    else:
                        sources = kit.LwfcKitProvenance(archive, files, original_zip=original)
                        self.assertEqual(sources.report()["original_files_verified"], 17)
                        kit.lwfc_film_evidence(archive, files, sources)

    def test_ordinary_member_rejected_even_with_its_own_matching_kit_hash(self):
        name = "submission/" + kit.LWFC_FILM + ".srt"
        archive = CheckoutMembers({name: (kit.ROOT / name).read_bytes() + b" "})
        files = MemberFacts(archive)
        sources = kit.LwfcKitProvenance(archive, files)
        with self.assertRaisesRegex(ValueError, "film differs from its receipt"):
            kit.lwfc_film_evidence(archive, files, sources)

    def test_unrelated_page_change_breaks_binding_to_recorded_browser(self):
        name = kit.FACTORY_CONTROL
        archive = CheckoutMembers({name: (kit.ROOT / name).read_bytes() + b" "})
        files = MemberFacts(archive)
        sources = kit.LwfcKitProvenance(archive, files)
        with self.assertRaisesRegex(ValueError, "differs from its browser check"):
            kit.factory_control_evidence(archive, files, sources)
        with self.assertRaisesRegex(ValueError, "filmed version|source SHA"):
            kit.lwfc_film_evidence(archive, files, sources)


if __name__ == "__main__":
    unittest.main()
