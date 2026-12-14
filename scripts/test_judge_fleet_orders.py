"""The public delivery loader carries one committed gzip encoding, never a build-time compression."""
import base64
import gzip
import hashlib
import json
from pathlib import Path
import re
import tempfile
import unittest
from unittest import mock
import zlib

from scripts import judge_fleet_orders, judge_shared_pages
from operator_ui.forklift_drive_edition import decoded_edits, dispatch_endpoint_meta


def canonical(raw, level):
    zipped = gzip.compress(raw, compresslevel=level, mtime=0)
    return zipped[:9] + b"\xff" + zipped[10:]


class RegisteredExtension(unittest.TestCase):
    extension = b'<script id="deliveryDesk">' + bytes(range(256)) * 40 + b"</script>\n"

    def test_signed_camera_outputs_survive_windows_checkout(self):
        from operator_ui.paired_optics_build import BUNDLES, ROOT, checked_bundle

        # Receipts hash the emitted bytes. A checkout must not expand newlines
        # in an output, even when the user has core.autocrlf enabled.
        attributes = (ROOT / ".gitattributes").read_text(encoding="utf-8").splitlines()
        pinned = {fields[0] for row in attributes if (fields := row.split())
                  and "text" in fields and "eol=lf" in fields}
        for name, (_, path, *_) in BUNDLES.items():
            with self.subTest(bundle=name):
                self.assertIn(path, pinned)
                self.assertNotIn(b"\r\n", checked_bundle(bundle=name))

    def test_public_dispatch_service_registration(self):
        self.assertEqual(dispatch_endpoint_meta({"endpoint": None}), "")
        url = "https://factory.example/interpret"
        self.assertEqual(dispatch_endpoint_meta({"endpoint": url}),
                         '<meta name="loadwise-dispatch-api" content="' + url + '">')
        config = {"endpoint": url, "funding": "team-or-personal", "team_expires_at": "2027-03-01T08:00:00Z"}
        self.assertIn('data-team-expires-at="2027-03-01T08:00:00Z"', dispatch_endpoint_meta(config))
        for bad_time in (None, "2027-02-31T00:00:00Z", "2027-03-01T08:00:00", "tomorrow"):
            with self.subTest(expiry=bad_time), self.assertRaises(ValueError):
                dispatch_endpoint_meta({**config, "team_expires_at": bad_time})
        with self.assertRaises(ValueError):
            dispatch_endpoint_meta({**config, "funding": "personal-only"})
        for unsafe in ("http://factory.example/interpret", url + "?key=private", url + "#secret",
                       "https://user:secret@factory.example/interpret"):
            with self.subTest(url=unsafe), self.assertRaises(ValueError):
                dispatch_endpoint_meta({"endpoint": unsafe})

    def test_separate_presentation_requires_pinned_transport_and_correct_order(self):
        control = [["hold()", "brake()"]]
        visual = [["lens", "camera"]]
        relay = [["camera", "follow"]]
        packed = canonical(json.dumps(visual).encode(), 9)
        packet = dict(edits=control, presentation_sha256=hashlib.sha256(packed).hexdigest(),
                      relay_gzip=base64.b64encode(canonical(json.dumps(relay).encode(), 9)).decode())
        self.assertEqual(decoded_edits(packet, packed), control + visual + relay)
        # Same decoded bytes, different timestamp. Verification must precede decompression.
        other = packed[:4] + b"\x01" + packed[5:]
        self.assertEqual(gzip.decompress(packed), gzip.decompress(other))
        for payload in (None, packed[:-4], other):
            with self.assertRaisesRegex(ValueError, "Drive presentation"):
                decoded_edits(packet, payload)
        with self.assertRaisesRegex(ValueError, "Drive presentation"):
            decoded_edits(dict(packet, presentation_gzip=packet["relay_gzip"]), packed)

    def test_drive_presentation_preserves_edit_order_and_literals(self):
        control = [["hold()", "brake()"]]
        visual = [["lens", "lens $& →"], ["lens $& →", "camera"]]
        packet = dict(edits=control)
        self.assertEqual(decoded_edits(packet), control)
        member = canonical(json.dumps(visual, ensure_ascii=False).encode(), 9)
        packet["presentation_gzip"] = base64.b64encode(member).decode()
        self.assertEqual(decoded_edits(packet), control + visual)
        routes = [["route", "hold()"]]
        route_member = canonical(json.dumps(routes).encode(), 9)
        packet["scheduler_gzip"] = base64.b64encode(route_member).decode()
        self.assertEqual(decoded_edits(packet), routes + control + visual)
        self.assertEqual(packet["edits"], control)
        with self.assertRaises(EOFError):
            decoded_edits({**packet, "scheduler_gzip": base64.b64encode(route_member[:-4]).decode()})
        packet["presentation_gzip"] = base64.b64encode(member[:-4]).decode()
        with self.assertRaises(EOFError):
            decoded_edits(packet)

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.stored = Path(folder.name) / "Fleet-Orders-extension.bin"
        patch = mock.patch.object(judge_fleet_orders, "REGISTERED", self.stored)
        patch.start()
        self.addCleanup(patch.stop)
        self.edits = Path(folder.name) / "Fleet-Orders-edits.bin"
        edits_patch = mock.patch.object(judge_fleet_orders, "REGISTERED_EDITS", self.edits)
        edits_patch.start()
        self.addCleanup(edits_patch.stop)

    def test_stage_reuses_the_committed_bytes_of_any_encoder(self):
        # Two different encodings of the same bytes stand in for zlib and zlib-ng.
        for level in (1, 9):
            with self.subTest(level=level):
                self.stored.write_bytes(canonical(self.extension, level))
                self.assertEqual(judge_fleet_orders.registered_extension(self.extension), self.stored.read_bytes())
        self.assertNotEqual(canonical(self.extension, 1), canonical(self.extension, 9))

    def test_missing_or_stale_registration_is_refused(self):
        with self.assertRaisesRegex(ValueError, "register-shared-pages"):
            judge_fleet_orders.registered_extension(self.extension)
        self.stored.write_bytes(canonical(self.extension[:-1] + b"X", 9))
        with self.assertRaisesRegex(ValueError, "changed"):
            judge_fleet_orders.registered_extension(self.extension)

    def test_noncanonical_members_are_refused(self):
        member = canonical(self.extension, 9)
        named = gzip.compress(self.extension, mtime=0)
        named = named[:3] + b"\x08" + named[4:10] + b"x\0" + named[10:]  # FNAME "x"
        self.assertEqual(zlib.decompress(named, 16 + zlib.MAX_WBITS), self.extension)
        for invalid in (member[:-1], member + canonical(b"", 9), member[:9] + b"\x03" + member[10:],
                        member[:4] + b"\1\0\0\0" + member[8:], named):
            with self.subTest(length=len(invalid), header=invalid[:10].hex()):
                self.stored.write_bytes(invalid)
                with self.assertRaises(ValueError):
                    judge_fleet_orders.registered_extension(self.extension)

    def test_registration_keeps_an_encoding_of_the_same_bytes(self):
        kept = canonical(self.extension, 1)
        self.stored.write_bytes(kept)
        self.assertEqual(judge_fleet_orders.register_extension(self.extension), kept)
        self.stored.write_bytes(canonical(b"an earlier desk", 9))
        with mock.patch("builtins.print"):
            fresh = judge_fleet_orders.register_extension(self.extension)
        self.assertEqual(fresh[9], 0xFF)
        self.assertEqual(gzip.decompress(fresh), self.extension)

    def test_registered_edits_round_trip_without_ending_the_data_block(self):
        base = b'<body>sample rack</body>'
        replacement = 'rack </ScRiPt><b>$&</b>\n@EXTENSION@ \u2014 \U0001f69a'
        edits = {"sample rack": replacement}
        page = b'<body>' + replacement.encode() + self.extension + b'</body>'
        self.stored.write_bytes(canonical(self.extension, 9))
        with self.assertRaisesRegex(ValueError, "Fleet-Orders-edits.bin"):
            judge_fleet_orders.compact_page(base, page, edits)
        with mock.patch("builtins.print"):
            wrapper = judge_fleet_orders.compact_page(base, page, edits, register=True)
        self.assertEqual(wrapper, judge_fleet_orders.compact_page(base, page, edits))
        block = re.search(rb'<script id="fleetMapEdits" type="application/json">([^<]*)</script>', wrapper)
        self.assertIsNotNone(block)
        packed = json.loads(block[1])
        self.assertTrue(packed.startswith("gz."))
        self.assertEqual(base64.b64decode(packed[3:], validate=True), self.edits.read_bytes())
        self.assertEqual(json.loads(gzip.decompress(self.edits.read_bytes())), [["sample rack", replacement]])
        self.assertNotIn(replacement.encode(), wrapper)
        self.edits.write_bytes(canonical(b"wrong edits", 9))
        with self.assertRaisesRegex(ValueError, "changed"):
            judge_fleet_orders.compact_page(base, page, edits)

    def test_dispatch_loader_reads_an_empty_edits_array(self):
        dispatch = b'<body>dispatch</body>'
        base = dispatch.replace(b'</body>', b'<script id="palletFleetEdition"></script>\n</body>')
        wrapper = judge_fleet_orders.compact_page(base, dispatch)
        self.assertIn(b'<script id="fleetMapEdits" type="application/json">[]</script>', wrapper)

    def test_external_members_preserve_registered_bytes_and_repin_the_launcher(self):
        base = b"<body>old</body>"
        application = b"<body>new" + self.extension + b"</body>"
        with mock.patch("builtins.print"):
            inline = judge_fleet_orders.compact_page(base, application, {"old":"new"}, register=True)
        start = inline.index(b"<script>\n(async function openFleetOrders()")
        end = inline.index(b"\n</script>", start)
        launcher = inline[start + len(b"<script>\n"):end]
        pin = base64.b64encode(hashlib.sha256(launcher).digest())
        tag = b'<script src="open-fleet.js" integrity="sha256-' + pin + b'" crossorigin="anonymous">'
        page = "submission/Fleet-Orders.html"
        files = {page: inline[:start] + tag + inline[end:], "submission/open-fleet.js":launcher}
        members = [self.stored.read_bytes(), self.edits.read_bytes()]
        self.assertEqual(judge_fleet_orders.externalize_order_members(files,page), sum(map(len,members)))
        for name, member in zip(judge_fleet_orders.ORDER_MEMBER_FILES,members):
            self.assertEqual(files[name],member)
            self.assertIn(b"ref." + hashlib.sha256(member).hexdigest().encode(),files[page])
            self.assertNotIn(base64.b64encode(member),files[page])
        new_launcher = files["submission/open-fleet.js"]
        self.assertIn(base64.b64encode(hashlib.sha256(new_launcher).digest()), files[page])
        self.assertNotIn(pin,files[page])
        self.assertIn(b'!== hashes.offlineSha256',new_launcher)
        self.assertIn(hashlib.sha256(application).hexdigest().encode(),files[page])
        self.assertIn(b"!== pin.slice(4)",new_launcher)


class SharedLauncher(unittest.TestCase):
    def test_one_pinned_loader_restores_distinct_views(self):
        token = b"A" * 3000
        base = b"<body>" + token + b"</body>"
        files = {judge_shared_pages.BASE: base}
        views = {"Factory-Square": b"<title>A</title>" + token, "Shipping-F": b"<title>B</title>"}
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(judge_shared_pages, "REGISTERED", Path(tmp)):
            for name, original in views.items():
                files[f"submission/{name}.html"] = original
                (Path(tmp) / f"{name}.bin").write_bytes(canonical(original.replace(token, b""), 6))
            hashes = judge_shared_pages.compact_shared_pages(files)
        script = files["submission/restore-view.js"]
        pin = base64.b64encode(hashlib.sha256(script).digest())
        for name, original in views.items():
            path = f"submission/{name}.html"
            wrapper = files[path]
            self.assertIn(b'src="restore-view.js" integrity="sha256-' + pin + b'"', wrapper)
            self.assertEqual(hashes[path], hashlib.sha256(original).hexdigest())
            self.assertIn(hashes[path].encode(), wrapper)
            src = re.search(rb'data-src="([^"]+)"', wrapper)[1].decode()
            spans = json.loads(re.search(rb'data-spans="([^"]+)"', wrapper)[1])
            literal = gzip.decompress(files["submission/" + src])
            self.assertEqual(judge_shared_pages.restore(base, literal, spans), original)
            self.assertIn(f'data-size="{len(original)}"'.encode(), wrapper)

    def test_standalone_freight_needs_no_map_even_if_they_share_a_library(self):
        token = b"A" * 3000
        base = b"<body>" + token + b"</body>"
        original = b"<title>Loading</title>" + token + b"<p>PT1</p>"
        path = "submission/Freight-Loading.html"
        files = {judge_shared_pages.BASE: base, path: original}
        names = judge_shared_pages.STANDALONE
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(judge_shared_pages, "REGISTERED", Path(tmp)):
            judge_shared_pages.register_files(files, names=names)
            with self.assertRaisesRegex(ValueError, "Refresh Freight-Loading"):
                judge_shared_pages.compact_shared_pages({**files, path: original + b"!"}, names=names)
            hashes = judge_shared_pages.compact_shared_pages(files, names=names)
        self.assertEqual(hashes, {path: hashlib.sha256(original).hexdigest()})
        self.assertIn(b'data-spans="[]"', files[path])
        src = re.search(rb'data-src="([^"]+)"', files[path])[1].decode()
        self.assertEqual(gzip.decompress(files["submission/" + src]), original)

    def test_no_secondary_views_need_no_script(self):
        files = {judge_shared_pages.BASE: b"map"}
        self.assertEqual(judge_shared_pages.compact_shared_pages(files), {})
        self.assertNotIn("submission/restore-view.js", files)


if __name__ == "__main__":
    unittest.main()
