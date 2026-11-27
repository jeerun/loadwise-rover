"""Serve the signed pallet map and its delivery controls once on the judge site."""
import base64
import gzip
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "operator_ui/static/fleet_orders_online.html"


def compact_page(base, application, edits=None):
    signed_hash = hashlib.sha256(base).hexdigest().encode("ascii")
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
        compressed = gzip.compress(extension, compresslevel=9, mtime=0)
        if len(compressed) > 128 * 1024:
            raise ValueError("Unexpected delivery extension size")
        instruction = b"gz." + base64.b64encode(compressed)
    else:
        # The original dispatch desk is the same signed map without the pallet extension.
        # Check the complete round trip here and again after the browser has fetched the map.
        marker = b'<script id="palletFleetEdition"'
        start = prefix.find(marker)
        if (prefix.count(marker) != 1 or not prefix.endswith(b"</script>\n")
                or insertion - start > 128 * 1024 or prefix[:start] + tail != application):
            raise ValueError("Dispatch application is incompatible with its signed pallet map")
        instruction = b"-"
    values = {
        b"@BASE_SHA@": signed_hash,
        b"@MAP_EDITS@": base64.b64encode(json.dumps(list((edits or {}).items()), separators=(",", ":")).encode()),
        b"@APP_SHA@": hashlib.sha256(application).hexdigest().encode("ascii"),
        b"@EXTENSION@": instruction,
    }
    wrapper = TEMPLATE.read_text(encoding="utf-8").encode("utf-8")
    for key, value in values.items():
        if wrapper.count(key) != 1:
            raise ValueError("Invalid public delivery template")
        wrapper = wrapper.replace(key, value)
    return wrapper
