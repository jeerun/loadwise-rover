"""Transport the canonical secondary applications using already-shipped factory assets."""
import argparse
import base64
import gzip
import hashlib
from html import escape
import json
from pathlib import Path
import re


BASE = "submission/Pallet-Fleet.html"
PAGES = ("Factory-Square", "Mixed-Floor-3D", "Shipping-F", "Ground-Freight", "Shipping-Forklift",
         "Shipping-Turn-Evidence")
STANDALONE = ("Freight-Loading",)
REGISTERED = Path(__file__).resolve().parents[1] / "operator_ui/static/shared_pages"
SCRIPTS = re.compile(rb"<script\b[^>]*>(.*?)</script\s*>", re.I | re.S)
LARGE_TOKEN = re.compile(rb"[A-Za-z0-9+/]{2048,}={0,2}")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def base_ranges(base):
    # Whole shared Three.js scripts, JSON and embedded map textures are all byte slices.
    candidates = {m[0] for m in LARGE_TOKEN.finditer(base)}
    candidates.update(m[1].strip() for m in SCRIPTS.finditer(base) if len(m[1].strip()) >= 2048)
    return [(token, base.index(token)) for token in sorted(candidates, key=lambda token: (-len(token), token))]


def split(page, ranges):
    hits = []
    for token, base_start in ranges:
        start = page.find(token)
        while start != -1:
            hits.append((start, -len(token), base_start))
            start = page.find(token, start+len(token))
    literal, spans = bytearray(), []
    cursor = 0
    for start, negative_length, base_start in sorted(hits):
        if start < cursor:  # The complete Three.js script may contain its own shorter reusable token.
            continue
        literal.extend(page[cursor:start])
        spans.append([len(literal), base_start, -negative_length])
        cursor = start - negative_length
    literal.extend(page[cursor:])
    return bytes(literal), spans


def restore(base, literal, spans):
    pieces = []
    position = 0
    for offset, start, length in spans:
        if not position <= offset <= len(literal) or start < 0 or length <= 0 or start+length > len(base):
            raise ValueError("Invalid shared page byte range")
        pieces.extend((literal[position:offset], base[start:start+length]))
        position = offset
    return b"".join([*pieces, literal[position:]])


# Each page keeps its own payload, copy ranges and application hash. Share the
# reconstruction code across the secondary views, pinned to the same bytes.
WRAPPER = """<!doctype html>
<html lang="en" data-offline-sha256="@SHA@"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>@TITLE@</title><main><p id="loading" role="status">Opening @LABEL@…</p>
<noscript>Enable JavaScript to open this view.</noscript>
<a href="Pallet-Fleet.html">Open the fleet map</a></main>
<script src="restore-view.js" integrity="@SRI@" data-src="@PAYLOAD@" data-size="@SIZE@" data-spans="@SPANS@"></script>
"""

# The issuer verifies all input pages before invoking this transport. In the
# browser only the complete, verified application can be passed to the parser.
RESTORE = """
(async () => {
  try {
    const {src, size, spans:copy} = document.currentScript.dataset;
    const spans = JSON.parse(copy);
    const read = async name => {
      const response = await fetch(name, {mode:"same-origin"});
      if (!response.ok) throw Error("File unavailable");
      return response;
    };
    const [literal, base] = await Promise.all([
      read(src).then(r => new Response(r.body.pipeThrough(new DecompressionStream("gzip"))).arrayBuffer()),
      spans.length ? read("Pallet-Fleet.html").then(r => r.arrayBuffer()) : new ArrayBuffer(0)
    ]);
    const rest = new Uint8Array(literal), source = new Uint8Array(base), page = new Uint8Array(+size);
    let output = 0, used = 0;
    for (const [offset, start, length] of spans) {
      if (offset < used || offset > rest.length || start + length > source.length) throw Error("Invalid page data");
      page.set(rest.subarray(used, offset), output);
      output += offset - used;
      page.set(source.subarray(start, start + length), output);
      output += length;
      used = offset;
    }
    if (output + rest.length - used !== page.length) throw Error("Page length mismatch");
    page.set(rest.subarray(used), output);
    const digest = new Uint8Array(await crypto.subtle.digest("SHA-256", page));
    if (Array.from(digest, b => b.toString(16).padStart(2,"0")).join("") !== document.documentElement.dataset.offlineSha256)
      throw Error("Page checksum mismatch");
    const html = new TextDecoder("utf-8", {fatal:true}).decode(page);
    document.open();
    document.write(html);
    document.close();
  } catch {
    document.getElementById("loading").textContent = "This factory view could not open. Reload to try again.";
  }
})();
"""


def compact_shared_pages(files, *, names=PAGES):
    """Replace secondary stage entries, add gzip streams and return logical application digests."""
    base = files[BASE]
    ranges = base_ranges(base)
    logical = {}
    loader = "\n".join(line.strip() for line in RESTORE.strip().splitlines()).encode()
    pin = "sha256-" + base64.b64encode(hashlib.sha256(loader).digest()).decode()
    for name in names:
        path = "submission/" + name + ".html"
        if path not in files:
            continue
        app = files[path]
        # Loading is a small separate replay. Keep its Three.js inside the
        # gzip member so opening it directly never fetches the full map.
        literal, spans = split(app, () if name in STANDALONE else ranges)
        zipped = (REGISTERED / (name + ".bin")).read_bytes()
        if gzip.decompress(zipped) != literal or restore(base, literal, spans) != app:
            raise ValueError(f"Refresh {name} with python -m scripts.judge_shared_pages --register CANONICAL_STAGE")
        logical[path] = sha(app)
        payload = "page-data/" + sha(zipped) + ".bin"
        files["submission/"+payload] = zipped
        title = re.search(rb"<title>(.*?)</title>", app, re.I | re.S)
        label = name.replace("-", " ")
        template = (WRAPPER.replace("@SRI@", pin).replace("@SHA@", logical[path]).replace("@SIZE@", str(len(app)))
                    .replace("@PAYLOAD@", payload).replace("@SPANS@", json.dumps(spans, separators=(",",":")))
                    .replace("@TITLE@", title[1].decode("utf8") if title else escape(label))
                    .replace("@LABEL@", escape(label)))
        files[path] = template.encode("utf8")
    if logical:
        files["submission/restore-view.js"] = loader
    return logical


def register_files(files, *, names=PAGES):
    """Refresh transport streams from the stage's checked, unwrapped apps after an app changes."""
    ranges = base_ranges(files[BASE])
    streams = {}
    for name in names:
        page = files["submission/" + name + ".html"]
        if b"data-offline-sha256=" in page[:512]:
            raise ValueError(f"Registration requires the complete unwrapped {name} page")
        literal, _ = split(page, () if name in STANDALONE else ranges)
        stored = REGISTERED / (name + ".bin")
        if stored.is_file() and gzip.decompress(stored.read_bytes()) == literal:
            continue
        # Compression libraries differ between platforms. Commit the chosen encoding once.
        zipped = gzip.compress(literal, compresslevel=6, mtime=0)
        streams[stored] = zipped[:9] + b"\xff" + zipped[10:]
    REGISTERED.mkdir(parents=True, exist_ok=True)
    for stored, zipped in streams.items():
        stored.write_bytes(zipped)
        print(f"{stored.name} {len(zipped)} B {sha(zipped)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--register", type=Path, required=True, metavar="CANONICAL_STAGE")
    stage = parser.parse_args().register
    paths = [BASE, *("submission/" + name + ".html" for name in PAGES + STANDALONE)]
    register_files({path: (stage / path).read_bytes() for path in paths}, names=PAGES + STANDALONE)
