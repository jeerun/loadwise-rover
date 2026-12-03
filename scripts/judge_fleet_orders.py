"""Serve the signed pallet map and its delivery controls once on the judge site."""
import base64
import gzip
import hashlib
import json
from pathlib import Path
import zlib


ROOT = Path(__file__).resolve().parents[1]
# The loader screen. It says what the product is, labels the three sources and reports the download in bytes against
# the signed map's length (@BASE_BYTES@). Its script accepts a host that canonicalizes .html URLs (Sites) as well as a
# static server that serves the original path, and accepts only the one trailing edge detector recognized by
# operator_ui/public_square_identity.mjs: the resulting map still has to match the original full-document digest.
# The loader of the November 27 hosted release is kept byte for byte in fleet_orders_online-20261127.html for the
# receipts of that release (operator_ui/check_pallet_quick.mjs).
TEMPLATE = ROOT / "operator_ui/static/fleet_orders_online.html"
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
REFRESH = "python -m scripts.stage_judge_site --register-shared-pages"


def registered_extension(extension):
    """Return the committed gzip member, only if it inflates to exactly these extension bytes."""
    if not REGISTERED.is_file():
        raise ValueError("Register the delivery extension encoding with " + REFRESH)
    stored = REGISTERED.read_bytes()
    # One canonical member: no name, comment or extra field, zero time and an unknown-system byte.
    decoder = zlib.decompressobj(16 + zlib.MAX_WBITS)
    observed = decoder.decompress(stored, len(extension) + 1)
    if (stored[:4] != b"\x1f\x8b\x08\x00" or stored[4:8] != bytes(4) or stored[9:10] != b"\xff"
            or not decoder.eof or decoder.unconsumed_tail or decoder.unused_data or observed != extension):
        raise ValueError("The delivery extension changed; refresh its registered encoding with " + REFRESH)
    return stored


def register_extension(extension):
    """Commit an encoding once after the extension changes; an encoding of the same bytes is kept."""
    try:
        return registered_extension(extension)
    except ValueError:
        pass
    zipped = gzip.compress(extension, compresslevel=9, mtime=0)
    zipped = zipped[:9] + b"\xff" + zipped[10:]
    REGISTERED.parent.mkdir(parents=True, exist_ok=True)
    REGISTERED.write_bytes(zipped)
    print(f"{REGISTERED.name} {len(zipped)} B {hashlib.sha256(zipped).hexdigest()}")
    return registered_extension(extension)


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
    values = {
        b"@BASE_SHA@": signed_hash,
        b"@BASE_BYTES@": signed_bytes,
        b"@MAP_LINK@": map_link.encode("utf-8"),
        b"@APP_SHA@": hashlib.sha256(application).hexdigest().encode("ascii"),
        b"@EXTENSION@": instruction,
        # Substitute this last so replacement code can contain template markers. A script
        # data block is raw text in HTML: escape every '<', including in closing tags.
        b"@MAP_EDITS@": json.dumps(list((edits or {}).items()), separators=(",", ":")).replace("<", "\\u003c").encode(),
    }
    wrapper = TEMPLATE.read_text(encoding="utf-8").encode("utf-8")
    for key, value in values.items():
        if wrapper.count(key) != 1:
            raise ValueError("Invalid public delivery template")
        wrapper = wrapper.replace(key, value)
    return wrapper
