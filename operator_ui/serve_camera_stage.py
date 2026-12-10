"""Loopback server for a measured, already-staged static site."""
import argparse
import functools
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("--port", type=int, default=0)
parser.add_argument("--stage", type=Path, required=True)
options = parser.parse_args()
root = options.stage.resolve(strict=True)
assert (root / "manifest.json").is_file()

class Handler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

with ThreadingHTTPServer(("127.0.0.1", options.port), functools.partial(Handler, directory=str(root))) as server:
    print(f"http://127.0.0.1:{server.server_port}", flush=True)
    server.serve_forever()
