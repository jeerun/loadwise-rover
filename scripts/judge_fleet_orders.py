"""Serve the signed pallet map and its delivery controls once on the judge site."""
import base64
import hashlib
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "operator_ui/static/fleet_orders_online.html"


def compact_page(base, application):
    closing = b"</body>"
    if base.count(closing) != 1:
        raise ValueError("Expected one closing body in the signed pallet map")
    insertion = base.index(closing)
    prefix, tail = base[:insertion], base[insertion:]
    if not application.startswith(prefix) or not application.endswith(tail):
        raise ValueError("Delivery application is incompatible with its signed pallet map")
    extension = application[insertion:-len(tail)]
    if not extension or len(extension) > 128 * 1024:
        raise ValueError("Unexpected delivery extension size")
    values = {
        b"@BASE_SHA@": hashlib.sha256(base).hexdigest().encode("ascii"),
        b"@APP_SHA@": hashlib.sha256(application).hexdigest().encode("ascii"),
        b"@EXTENSION@": base64.b64encode(extension),
    }
    wrapper = TEMPLATE.read_text(encoding="utf-8").encode("utf-8")
    for key, value in values.items():
        if wrapper.count(key) != 1:
            raise ValueError("Invalid public delivery template")
        wrapper = wrapper.replace(key, value)
    return wrapper
