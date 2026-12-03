"""Attach the operating scenery after the public map's verified document write."""
from base64 import b64encode
from hashlib import sha256

from operator_ui.paired_optics_build import ENV_PUBLIC, PUBLIC, checked_bundle


def integrity(data):
    return b"sha256-" + b64encode(sha256(data).digest())


def register(files, page):
    bundle = checked_bundle(bundle="environment")
    loader = "submission/open-fleet.js"
    original = files[loader]
    closed = b"document.close();"
    if original.count(closed) != 1:
        raise ValueError("Expected the registered fleet writer")
    # Only the interactive driving edition requests the extra scene geometry.
    extension = (b'\nif(new URLSearchParams(location.search).get("drive")==="curves"){'
                 b'const module=document.createElement("script");module.src="factory-environment.min.js";'
                 b'module.integrity="' + integrity(bundle) + b'";module.crossOrigin="anonymous";'
                 b'module.dataset.fittings="' + integrity(files[PUBLIC]) + b'";'
                 b'document.head.appendChild(module);}')
    writer = original.replace(closed, closed + extension)
    if files[page].count(integrity(original)) != 1:
        raise ValueError("Expected the pinned fleet bootstrap")
    files[page] = files[page].replace(integrity(original), integrity(writer))
    files[loader] = writer
    files[ENV_PUBLIC] = bundle
    return len(bundle), sha256(bundle).hexdigest()
