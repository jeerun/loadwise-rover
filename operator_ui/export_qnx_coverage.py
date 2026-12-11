"""Build the offline QNX responsibility index from the registered experiment records."""
import argparse
import base64
import hashlib
from html import escape
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from operator_ui.qnx_coverage import build_coverage


def item_html(root, item):
    title = escape(item["title"])
    provenance = []
    for source in item["sources"]:
        path = escape(source["path"])
        digest = source["sha256_lf"]
        if not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise ValueError(f"Missing source digest for {source['path']}")
        provenance.append(
            f'<li><b>{escape(source["label"])}</b>'
            f'<code data-source="{path}" data-sha256="{digest}">{path}</code>'
            f'<span class="digest">SHA-256 (LF) {digest}</span></li>'
        )
    if not provenance:
        raise ValueError(f"No registered record for {item['id']}")
    run = ""
    if item.get("run_id"):
        run = f'<p class="run">Recorded run <code>{escape(item["run_id"])}</code></p>'
    link = ""
    if item.get("replay"):
        replay = item["replay"]
        location = urlsplit(replay)
        local_page = re.fullmatch(r"[A-Za-z0-9_-]+\.html", location.path)
        query = location.query.split("&") if location.query else []
        if (location.scheme or location.netloc or not local_page
                or any(not re.fullmatch(r"[A-Za-z0-9_-]+=[A-Za-z0-9_-]+", field) for field in query)
                or not re.fullmatch(r"[A-Za-z0-9_./-]*", location.fragment)):
            raise ValueError(f"Expected a local study page for {item['id']}")
        if not (root / "submission" / location.path).is_file():
            raise FileNotFoundError(replay)
        link = f'<a class="replay" href="{escape(replay)}" aria-label="Open study for {title}">Open study</a>'
    return f'''<article class="coverage-item" data-item="{item["id"]}" id="item-{item["id"]}">
  <h3>{title}</h3>
  <dl class="fields">
    <div><dt>QNX action</dt><dd class="decision">{escape(item["decision"])}</dd></div>
    <div><dt>Observed result</dt><dd class="measurement">{escape(item["measurement"])}</dd></div>
  </dl>
  <div class="record-nav">
    <details class="evidence">
      <summary>Evidence and scope</summary>
      <div class="evidence-body">
        <div class="host-label">Host and experiment scope</div><p class="host">{escape(item["host"])}</p>{run}
        <ul class="sources" aria-label="Repository records">{''.join(provenance)}</ul>
      </div>
    </details>
{link}
  </div>
</article>'''


def render(root: Path = ROOT) -> bytes:
    groups = build_coverage(root)["groups"]
    groups_html = []
    nav = []
    seen = set()
    count = 0
    for group in groups:
        group_id = group["id"]
        items = group["items"]
        for slug in [group_id, *(item["id"] for item in items)]:
            if not re.fullmatch(r"[a-z][a-z0-9-]*", slug) or slug in seen:
                raise ValueError(f"Invalid or repeated coverage identifier {slug}")
            seen.add(slug)
        if not items:
            raise ValueError(f"Empty control area {group_id}")
        title = escape(group["title"])
        nav.append(f'<li><a href="#{group_id}">{title}<span class="total" aria-hidden="true">{len(items)}</span></a></li>')
        # The template stays indented for editing. Repeated block tags need no indentation on the wire.
        articles = "\n".join(re.sub(r"(?m)^ +(?=<)", "", item_html(root, item)) for item in items)
        groups_html.append(
            f'<section class="coverage-group" id="{group_id}" data-group="{group_id}" aria-labelledby="heading-{group_id}">\n'
            f'<div class="group-heading"><h2 id="heading-{group_id}">{title}</h2></div>\n'
            f'{articles}\n</section>'
        )
        count += len(items)
    if not count:
        raise ValueError("No QNX control responsibilities found")

    optical = root / "results/endurance-review/factory-square/twin-optics"
    camera = json.loads((optical / "camera.json").read_bytes())
    photo = (optical / "review.jpg").read_bytes()
    web = camera["web_view"]
    report = json.loads((root / "results/endurance-v2/twin-forklift/report.json").read_bytes())["cases"]["native"]
    if (camera["run_id"] != report["run_id"] or report["mode"] != "QNX" or report["case"] != "aligned"
            or web["file"] != "review.jpg" or (web["width"], web["height"]) != (1440, 810)
            or hashlib.sha256(photo).hexdigest() != web["sha256"]
            or web["source_sha256"] != camera["view"]["sha256"]):
        raise ValueError("Index photograph does not match the registered twin-lift camera")

    substitutions = {
        "COUNT": str(count), "GROUP_COUNT": str(len(groups)),
        "NAV": "\n".join(nav), "GROUPS": "\n".join(groups_html),
        "PHOTO": base64.b64encode(photo).decode("ascii"), "TIME": f'{camera["time_s"]:.2f}',
        "RISE": f'{report["longest_simultaneous_loaded_ascent_s"]:.2f}',
    }
    template = (root / "operator_ui/static/qnx_coverage.html").read_text(encoding="utf-8")
    slots = r"@@([A-Z_]+)@@"
    if set(re.findall(slots, template)) != substitutions.keys():
        raise ValueError("QNX index template and source fields disagree")
    return re.sub(slots, lambda match: substitutions[match[1]], template).encode("utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="verify the existing page without changing it")
    parser.add_argument("--out", type=Path, default=ROOT / "submission/QNX-Coverage.html")
    args = parser.parse_args()
    output = render()
    if args.check:
        if args.out.read_bytes() != output:
            raise SystemExit("Rebuild the QNX coverage index")
    else:
        args.out.write_bytes(output)
    print(f"{args.out.name} {len(output)} bytes {hashlib.sha256(output).hexdigest()}")
