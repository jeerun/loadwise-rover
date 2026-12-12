"""Serve the signed pallet map and its delivery controls once on the judge site."""
import base64
import gzip
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import zlib


ROOT = Path(__file__).resolve().parents[1]
# The loader reports decoded bytes against the signed map's length (@BASE_BYTES@).
# Its script accepts a host that canonicalizes .html URLs as well as a
# static server that serves the original path, and accepts only the one trailing edge detector recognized by
# operator_ui/public_square_identity.mjs: the resulting map still has to match the original full-document digest.
# The loader of the November 27 hosted release is kept byte for byte in fleet_orders_online-20261127.html for the
# receipts of that release (operator_ui/check_pallet_quick.mjs).
TEMPLATE = ROOT / "operator_ui/static/fleet_orders_online.html"
# Dispatch still uses the shared loader observed by both December releases.
# Keep that template byte-identical when the operator entry changes.
DISPATCH_TEMPLATE = TEMPLATE.with_name("fleet_orders_online-20261211.html")
# The text of each loader's link to Pallet-Fleet.html (@MAP_LINK@), the signed map that both loaders fetch. The
# Fleet-Orders loader adds its delivery extension to that map, so Pallet-Fleet is its earlier edition. The
# Fleet-Dispatch loader removes the pallet edition from it: Fleet-Dispatch (added in ac4181f) is the earlier edition,
# and Pallet-Fleet (added in 16afc0c, later on 2026-11-25) is the later map this loader opens.
ORDERS_MAP_LINK = "Earlier edition of the factory map"
DISPATCH_MAP_LINK = "Pallet-Fleet edition (the map this loader opens)"
# The gzip member of the delivery extension that the public loader carries. zlib, zlib-ng and the zlib
# builds of different systems encode the same bytes differently, so the stage never compresses: it
# reuses this committed encoding, as scripts/judge_shared_pages.py does for the secondary pages.
REGISTERED = ROOT / "operator_ui/static/shared_pages/Fleet-Orders-extension.bin"
REGISTERED_EDITS = ROOT / "operator_ui/static/shared_pages/Fleet-Orders-edits.bin"
REFRESH = "python -m scripts.stage_judge_site --register-shared-pages"
ORDER_MEMBER_FILES = ("submission/fleet-orders-extension.bin", "submission/fleet-orders-edits.bin")


def externalize_order_members(files, orders_page):
    """Ship the registered gzip bytes directly for the enhanced online edition.

    The loader starts the hoisted orderFiles and driveFiles functions alongside
    the map request when those optional sections are present. During string
    edits it keeps the records, textures and Three.js source outside the working
    string. Both application hashes and the final write expand that range.
    """
    page = files[orders_page]
    launcher_name = "submission/open-fleet.js"
    launcher = files[launcher_name]
    pin = b'open-fleet.js" integrity="sha256-' + base64.b64encode(hashlib.sha256(launcher).digest()) + b'"'
    if page.count(pin) != 1:
        raise ValueError("Missing pinned delivery launcher")
    additions = {}
    for name, opening, closing in (
        (ORDER_MEMBER_FILES[0], b'<script id="fleetOrderExtension" type="text/plain">', b"</script>"),
        (ORDER_MEMBER_FILES[1], b'<script id="fleetMapEdits" type="application/json">"', b'"</script>'),
    ):
        if page.count(opening) != 1 or name in files:
            raise ValueError(f"Ambiguous delivery attachment {name}")
        start = page.index(opening) + len(opening)
        end = page.index(closing, start)
        value = page[start:end]
        if not re.fullmatch(rb"gz\.[A-Za-z0-9+/]+=*", value):
            raise ValueError(f"Missing registered gzip bytes for {name}")
        raw = base64.b64decode(value[3:], validate=True)
        if base64.b64encode(raw) != value[3:]:
            raise ValueError(f"Noncanonical delivery attachment {name}")
        additions[name] = raw
        page = page[:start] + b"ref." + hashlib.sha256(raw).hexdigest().encode("ascii") + page[end:]
    start_mark = b'const packed = JSON.parse(document.getElementById("fleetMapEdits").textContent);'
    end_mark = b'if (await digest(encoder.encode(expand(application))) !== hashes.offlineSha256)'
    if launcher.count(start_mark) != 1 or launcher.count(end_mark) != 1:
        raise ValueError("Unknown delivery map loader")
    replacement = (TEMPLATE.parent / "fleet_orders_members.js").read_text(encoding="utf-8").strip().encode()
    start = launcher.index(start_mark)
    end = launcher.index(end_mark, start)
    launcher = launcher[:start] + replacement + b"\n" + launcher[end:]
    new_pin = b'open-fleet.js" integrity="sha256-' + base64.b64encode(hashlib.sha256(launcher).digest()) + b'"'
    files.update(additions)
    files[launcher_name] = launcher
    files[orders_page] = page.replace(pin, new_pin)
    return sum(map(len, additions.values()))


def registered_extension(extension, *, path=None):
    """Return the committed gzip member only if it inflates to the expected bytes."""
    path = REGISTERED if path is None else path
    if not path.is_file():
        raise ValueError(f"Register {path.name} with {REFRESH}")
    stored = path.read_bytes()
    # One canonical member: no name, comment or extra field, zero time and an unknown-system byte.
    decoder = zlib.decompressobj(16 + zlib.MAX_WBITS)
    observed = decoder.decompress(stored, len(extension) + 1)
    if (stored[:4] != b"\x1f\x8b\x08\x00" or stored[4:8] != bytes(4) or stored[9:10] != b"\xff"
            or not decoder.eof or decoder.unconsumed_tail or decoder.unused_data or observed != extension):
        raise ValueError(f"The content of {path.name} changed; refresh its registered encoding with {REFRESH}")
    return stored


def register_extension(extension, *, path=None):
    """Preserve an existing encoding when its decoded content is unchanged."""
    path = REGISTERED if path is None else path
    try:
        return registered_extension(extension, path=path)
    except ValueError:
        pass
    # The map mixes source text and encoded media. Smaller deflate blocks can
    # encode that mixture more compactly. Only compare encodings at registration.
    small_blocks = zlib.compressobj(level=9, wbits=16 + zlib.MAX_WBITS, memLevel=6)
    zipped = min(gzip.compress(extension, compresslevel=9, mtime=0),
                 small_blocks.compress(extension) + small_blocks.flush(), key=len)
    # Registration may use libdeflate for mixed source and JPEG data. Builds
    # and offline checks only read the verified, committed gzip member.
    encoder = shutil.which("libdeflate-gzip")
    if encoder:
        candidate = subprocess.run([encoder, "-12", "-c"], input=extension,
                                   stdout=subprocess.PIPE, check=True).stdout
        if len(candidate) < len(zipped):
            if (candidate[:8] != b"\x1f\x8b\x08\x00" + bytes(4)
                    or gzip.decompress(candidate) != extension):
                raise ValueError("Unexpected gzip output from libdeflate")
            zipped = candidate
    zipped = zipped[:9] + b"\xff" + zipped[10:]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(zipped)
    print(f"{path.name} {len(zipped)} B {hashlib.sha256(zipped).hexdigest()}")
    return registered_extension(extension, path=path)


def compact_page(base, application, edits=None, *, register=False):
    signed_hash = hashlib.sha256(base).hexdigest().encode("ascii")
    # The loader shows its download progress against the signed map's length, the bytes the browser fetches.
    signed_bytes = str(len(base)).encode("ascii")
    for original, replacement in (edits or {}).items():
        before = original.encode()
        if base.count(before) != 1:
            raise ValueError("The shared map does not contain the registered workcell attachment")
        base = base.replace(before, replacement.encode())
    closing = b"</body>"
    if base.count(closing) != 1 or application.count(closing) != 1:
        raise ValueError("Expected one closing body in the signed pallet map")
    insertion = base.index(closing)
    prefix, tail = base[:insertion], base[insertion:]
    if application.startswith(prefix) and application.endswith(tail):
        extension = application[insertion:-len(tail)]
        if not extension:
            raise ValueError("Missing delivery extension")
        compressed = (register_extension if register else registered_extension)(extension)
        if len(compressed) > 128 * 1024:
            raise ValueError("Unexpected delivery extension size")
        instruction = b"gz." + base64.b64encode(compressed)
        map_link = ORDERS_MAP_LINK
    else:
        # The original dispatch desk is the same signed map without the pallet extension.
        # Check the complete round trip here and again after the browser has fetched the map.
        marker = b'<script id="palletFleetEdition"'
        start = prefix.find(marker)
        if (prefix.count(marker) != 1 or not prefix.endswith(b"</script>\n")
                or insertion - start > 128 * 1024 or prefix[:start] + tail != application):
            raise ValueError("Dispatch application is incompatible with its signed pallet map")
        instruction = b"-"
        map_link = DISPATCH_MAP_LINK
    # A JSON string containing registered gzip/base64 is safe inside the HTML
    # data block even when replacement code itself contains a closing script tag.
    packed_edits = b"[]"
    if edits:
        edits_json = json.dumps(list(edits.items()), separators=(",", ":")).encode()
        edits_member = (register_extension if register else registered_extension)(edits_json, path=REGISTERED_EDITS)
        packed_edits = b'"gz.' + base64.b64encode(edits_member) + b'"'
    values = {
        b"@BASE_SHA@": signed_hash,
        b"@BASE_BYTES@": signed_bytes,
        b"@MAP_LINK@": map_link.encode("utf-8"),
        b"@APP_SHA@": hashlib.sha256(application).hexdigest().encode("ascii"),
        b"@EXTENSION@": instruction,
        b"@MAP_EDITS@": packed_edits,
    }
    template = DISPATCH_TEMPLATE if instruction == b"-" else TEMPLATE
    wrapper = template.read_text(encoding="utf-8").encode("utf-8")
    if instruction != b"-":
        # The loader has no whitespace-sensitive blocks or multiline string
        # literals. Keep its editable template indented and ship just the lines.
        # The shared dispatch loader retains its registered representation.
        wrapper = b"\n".join(line.lstrip(b" ") for line in wrapper.split(b"\n"))
    for key, value in values.items():
        if wrapper.count(key) != 1:
            raise ValueError("Invalid public delivery template")
        wrapper = wrapper.replace(key, value)
    return wrapper
