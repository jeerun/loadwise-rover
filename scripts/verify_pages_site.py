"""Verify the public judge site, staged or deployed, against the staged manifest.

python -m scripts.stage_judge_site writes the public site to build/judge-online/dist with a manifest.json
that lists the SHA-256 of every file. .github/workflows/pages.yml deploys that folder to GitHub Pages under
the project path (https://<owner>.github.io/loadwise-rover/). Nothing here changes a repository setting.

  python -m scripts.verify_pages_site --dist build/judge-online/dist
      Check the staged folder: every manifest entry is present with its digest, and no staged page or
      script addresses the server root, so the site works under a project path as well as at a root.
  python -m scripts.verify_pages_site https://<owner>.github.io/loadwise-rover/
      Fetch the deployed manifest.json and every file it lists, and compare each with the staged manifest
      (run after the repository is public and the Pages workflow has deployed).
  python -m scripts.verify_pages_site --serve-local
      Serve the staged folder on 127.0.0.1 under /loadwise-rover/ and verify it the same way as a deployment.

--receipt FILE writes a JSON record of a URL verification (URL, time, counts and every mismatch).
"""
import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import functools
import gzip
import hashlib
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import sys
import threading
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "build/judge-online/dist"
PROJECT_PATH = "/loadwise-rover/"
SCHEMA = "loadwise-public-judge-stage/3"
AGENT = "loadwise-pages-verify/1"
# Root-absolute references that break under a project path. Embedded base64 layers are decoded first.
ROOT_REFERENCE = re.compile(
    rb"""(?:\b(?:href|src|poster|action)\s*=\s*["']/(?!/)[^"']*"""
    rb"""|url\(\s*["']?/(?!/)[^)"']*"""
    rb"""|\b(?:fetch|new URL|location\.(?:assign|replace))\s*\(\s*["'`]/(?!/)[^"'`]{0,80}"""
    rb"""|\blocation(?:\.href)?\s*=\s*["'`]/(?!/)[^"'`]{0,80}"""
    rb"""|["'`]/(?:submission|results|manifest\.json|showroom\.html|index\.html)\b[^"'`]{0,80})""")
# The Pallet-Fleet live panel talks to the local operator console (operator_ui/server.py) only. On a static
# site its requests fail and the panel stays on the recorded edition, as it did on the earlier hosted site.
CONSOLE_ONLY = (b'fetch("/api/square/route', b'fetch("/api/square/status')
EMBEDDED = re.compile(rb'<script[^>]*type="(?:text/plain|application/octet-stream)"[^>]*>\s*([A-Za-z0-9+/=.]{64,})\s*</script>')


def fail(message):
    raise SystemExit("FAIL " + message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def load_manifest(dist):
    raw = (dist / "manifest.json").read_bytes()
    manifest = json.loads(raw)
    if manifest.get("schema") != SCHEMA or not manifest.get("files"):
        fail(f"{dist / 'manifest.json'} is not a staged judge-site manifest ({SCHEMA})")
    return raw, manifest


def layers(raw):
    """Yield the page and every decodable embedded text layer (gzip or plain base64 script payloads)."""
    yield raw
    for match in EMBEDDED.finditer(raw):
        text = match.group(1)
        if text.startswith(b"gz."):
            text = text[3:]
        try:
            data = base64.b64decode(text, validate=True)
        except ValueError:
            continue
        if data.startswith(b"\x1f\x8b"):
            try:
                data = gzip.decompress(data)
            except (OSError, EOFError):
                continue
        if data[:1] in (b"<", b"{", b"[", b"(", b"/", b"!") or b"function" in data[:4096]:
            yield data


def root_references(path, raw):
    found = []
    for layer in layers(raw):
        for match in ROOT_REFERENCE.finditer(layer):
            text = match.group()
            if not text.startswith(CONSOLE_ONLY):
                found.append(f"{path}: {text[:100].decode('utf-8', 'replace')}")
    return found


def check_dist(dist):
    raw, manifest = load_manifest(dist)
    problems = []
    for path, entry in manifest["files"].items():
        local = dist / path
        if not local.is_file():
            problems.append(f"missing staged file {path}")
            continue
        data = local.read_bytes()
        if len(data) != entry["bytes"] or sha(data) != entry["sha256"]:
            problems.append(f"staged file differs from the manifest: {path}")
        elif Path(path).suffix.lower() in (".html", ".js", ".css"):
            problems.extend(root_references(path, data))
    extra = sorted(f.relative_to(dist).as_posix() for f in dist.rglob("*") if f.is_file())
    extra = [f for f in extra if f != "manifest.json" and f not in manifest["files"]]
    problems.extend(f"unregistered staged file {f}" for f in extra)
    for problem in problems:
        print(problem)
    if problems:
        fail(f"{len(problems)} problems in the staged site")
    total = sum(e["bytes"] for e in manifest["files"].values())
    print(f"PASS staged site: {len(manifest['files'])} files, {total:,} bytes match manifest {sha(raw)[:12]}; "
          "no page or script addresses the server root")


def fetch(url, timeout):
    request = Request(url, headers={"User-Agent": AGENT, "Accept-Encoding": "identity", "Cache-Control": "no-cache"})
    with urlopen(request, timeout=timeout) as response:
        body = response.read()
        encoding = response.headers.get("Content-Encoding", "")
        kind = response.headers.get("Content-Type", "")
        final = response.geturl()
    if encoding == "gzip":
        body = gzip.decompress(body)
    return body, kind, encoding, final


def check_url(base, dist, workers, timeout):
    if not re.match(r"^https?://", base):
        fail("give the deployed site's base URL, for example https://<owner>.github.io/loadwise-rover/")
    base = base if base.endswith("/") else base + "/"
    raw, manifest = load_manifest(dist)
    record = dict(schema="loadwise-pages-verification/1", url=base, checked_utc=datetime.now(timezone.utc).isoformat(),
                  staged_manifest_sha256=sha(raw), files=len(manifest["files"]), mismatches=[])
    try:
        served, _, _, _ = fetch(base + "manifest.json", timeout)
    except (HTTPError, URLError, OSError) as error:
        if isinstance(error, HTTPError):
            error.close()
        fail(f"{base}manifest.json is not reachable: {error}")
    record["served_manifest_sha256"] = sha(served)
    if served != raw:
        record["mismatches"].append(dict(path="manifest.json", problem="served manifest differs from the staged manifest"))

    def one(item):
        path, entry = item
        url = base + quote(path)
        try:
            body, kind, encoding, final = fetch(url, timeout)
        except HTTPError as error:
            error.close()
            return dict(path=path, problem=f"HTTP {error.code}")
        except (URLError, OSError) as error:
            return dict(path=path, problem=f"not reachable: {error}")
        if urlsplit(final).path != urlsplit(url).path:
            return dict(path=path, problem=f"redirected to {urlsplit(final).path}")
        if encoding and path.endswith(".gz"):
            # A browser would decode a Content-Encoding gzip response, and the page expects the gzip bytes.
            return dict(path=path, problem=f"served with Content-Encoding {encoding}")
        if len(body) != entry["bytes"] or sha(body) != entry["sha256"]:
            return dict(path=path, problem=f"digest differs ({len(body):,} bytes served, {entry['bytes']:,} staged)",
                        content_type=kind)
        return None

    with ThreadPoolExecutor(max_workers=workers) as pool:
        for problem in pool.map(one, sorted(manifest["files"].items())):
            if problem:
                record["mismatches"].append(problem)
    try:
        landing, _, _, _ = fetch(base, timeout)
        if landing != (dist / "index.html").read_bytes():
            record["mismatches"].append(dict(path="", problem="the base URL does not serve the staged index.html"))
    except (HTTPError, URLError, OSError) as error:
        record["mismatches"].append(dict(path="", problem=f"base URL not reachable: {error}"))
    record["status"] = "PASS" if not record["mismatches"] else "FAIL"
    return record


@functools.cache
def _handler(dist, prefix):
    class Handler(SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(dist), **kwargs)

        def log_message(self, *args):
            pass

        def translate_path(self, path):
            route = urlsplit(path).path
            if not route.startswith(prefix):
                return str(dist / "__outside_the_project_path__")
            return super().translate_path("/" + path[len(prefix):])

    return Handler


def serve(dist, prefix=PROJECT_PATH):
    """Serve dist on loopback under the project path; return (server, base URL)."""
    server = ThreadingHTTPServer(("127.0.0.1", 0), _handler(dist, prefix))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_port}{prefix}"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("url", nargs="?", help="deployed base URL, e.g. https://<owner>.github.io/loadwise-rover/")
    parser.add_argument("--dist", type=Path, default=DIST, help="staged site folder (default build/judge-online/dist)")
    parser.add_argument("--serve-local", action="store_true", help="verify the staged folder served under /loadwise-rover/")
    parser.add_argument("--receipt", type=Path, help="write the URL verification record to this JSON file")
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--timeout", type=float, default=60)
    args = parser.parse_args(argv)
    dist = args.dist.resolve()
    if not (dist / "manifest.json").is_file():
        fail(f"no staged site at {args.dist}; run python -m scripts.stage_judge_site first")
    if not args.url and not args.serve_local:
        check_dist(dist)
        return 0
    server = None
    if args.serve_local:
        server, url = serve(dist)
    else:
        url = args.url
    try:
        record = check_url(url, dist, args.workers, args.timeout)
    finally:
        if server:
            server.shutdown()
            server.server_close()
    if args.serve_local:
        record["url"] = "loopback" + PROJECT_PATH
    if args.receipt:
        args.receipt.parent.mkdir(parents=True, exist_ok=True)
        # LF on every platform, so the same record has the same bytes wherever it is written.
        args.receipt.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8", newline="\n")
    for problem in record["mismatches"]:
        print(f"{problem['path'] or '<base URL>'}: {problem['problem']}")
    staged_files = load_manifest(dist)[1]["files"]
    differing = sum(1 for problem in record["mismatches"] if problem["path"] in staged_files)
    print(f"{record['status']} {record['url']}: {record['files'] - differing} of {record['files']} files, "
          f"manifest.json and the landing page checked against staged manifest {record['staged_manifest_sha256'][:12]}")
    return 0 if record["status"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
