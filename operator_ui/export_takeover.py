"""Produce a double-clickable judge replay from the same page and data as the console."""
import argparse
import base64
import gzip
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
from urllib.request import ProxyHandler, build_opener


ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "operator_ui/static"
ENDPOINTS = ("/api/takeover", "/api/takeover-poses?side=early", "/api/takeover-poses?side=middle",
             "/api/takeover-poses?side=late", "/api/takeover-pair", "/api/takeover-sensitivity")


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f"Unexpected presentation source: {old!r}")
    return text.replace(old, new)


def build(destination):
    bundled = {}
    with subprocess.Popen([sys.executable, "-u", "operator_ui/server.py", "--port", "0"],
                          cwd=ROOT, stdout=subprocess.PIPE, text=True) as server:
        try:
            line = server.stdout.readline()
            origin = re.search(r"http://127\.0\.0\.1:[0-9]+", line)
            if not origin:
                raise ValueError("The local console did not announce a loopback address")
            client = build_opener(ProxyHandler({}))
            for endpoint in ENDPOINTS:
                with client.open(origin.group() + endpoint, timeout=40) as reply:
                    data = reply.read()
                    if reply.headers.get("Content-Encoding") == "gzip":
                        data = gzip.decompress(data)
                json.loads(data)
                bundled[endpoint] = base64.b64encode(gzip.compress(data, compresslevel=9, mtime=0)).decode("ascii")
        finally:
            server.terminate()

    html = (STATIC/"takeover.html").read_text(encoding="utf-8")
    for css in ("style", "takeover"):
        style = (STATIC/f"{css}.css").read_text(encoding="utf-8")
        html = replace_once(html, f'<link rel="stylesheet" href="/{css}.css">', f"<style>{style}</style>")
    policy = """<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data: blob:; connect-src 'none'; base-uri 'none'; form-action 'none'">"""
    html = replace_once(html, '<meta charset="utf-8">', '<meta charset="utf-8">'+policy)
    renderer = (STATIC/"robot_scene.js").read_text(encoding="utf-8")
    renderer = replace_once(renderer, "export class RobotScene", "class RobotScene")
    script = (STATIC/"takeover.js").read_text(encoding="utf-8")
    script, count = re.subn(r"""import\s*\{\s*RobotScene\s*\}\s*from\s*["']/robot_scene\.js["'];?""",
                            lambda _: "const RobotScene=(()=>{"+renderer+"\nreturn RobotScene;})();",script)
    if count != 1 or "</script" in script.lower():
        raise ValueError("Unexpected replay module imports or HTML terminator")
    runtime = """
const compressed = JSON.parse(document.getElementById('recorded-simulation').textContent);
async function offlineBytes(url) {
  if (!Object.hasOwn(compressed, url)) throw Error("Unknown offline evidence record.");
  const bytes = Uint8Array.from(atob(compressed[url]), c => c.charCodeAt(0));
  const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"));
  return new Response(stream).arrayBuffer();
}
globalThis.loadwiseTakeoverData = async url => JSON.parse(new TextDecoder().decode(await offlineBytes(url)));
for(const link of document.querySelectorAll('a[download][href^="/api/"]')) {
  const data=await offlineBytes(link.getAttribute("href"));
  link.href=URL.createObjectURL(new Blob([data],{type:'application/json'}));
}
"""
    module = '<script type="application/json" id="recorded-simulation">'+json.dumps(bundled,separators=(",",":"))+'</script>'
    module += '<script type="module">'+runtime+"\n"+script+"</script>"
    html = replace_once(html, '<script type="module" src="/takeover.js"></script>', module)
    html = html.replace('href="/" class="brand"', 'href="ENTRY.md" class="brand"')
    html = html.replace('href="/" class="header-link">Mission console', 'href="LoadWise-Rover.mp4" class="header-link">Watch the film')
    html = html.replace('href="/robot" class="header-link">Rover playback', 'href="HANDOFF.md" class="header-link">Project handoff')
    data = html.encode("utf-8")
    with destination.open("xb") as output:
        output.write(data)
    print(json.dumps({"filename":destination.name,"bytes":len(data),"sha256":hashlib.sha256(data).hexdigest()}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path,help="New .html file in an existing directory")
    args = parser.parse_args()
    if args.output.suffix.lower() != ".html":
        parser.error("Choose an HTML filename.")
    build(args.output)
