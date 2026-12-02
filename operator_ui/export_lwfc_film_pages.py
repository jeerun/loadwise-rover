"""Keep a film-source copy of the Factory-Control replay of one registered batch-2 LWFC run.

operator_ui/export_factory_control.py writes only submission/Factory-Control.html, the judge page of shift-a (it has no
output option, and its own digest is embedded in that page). The LWFC film (scripts/capture_lwfc_edit.py) also films the
registered batch-2 traffic-kill run. This wrapper calls render() of that exporter unchanged and keeps the page as a gzip
file beside the film records. It never writes under submission/ and never replaces a file:

  python -m operator_ui.export_lwfc_film_pages --run results/lwfc/<run>
      writes results/lwfc/film/source/Factory-Control-<run>.html.gz (gzip, mtime 0) and adds the page to
      results/lwfc/film/source/pages.json: run, batch, the uncompressed page's sha256 and bytes, the gzip's sha256 and
      bytes, the LF digests of the exporter and of this wrapper, the tree commit and the UTC time
  python -m operator_ui.export_lwfc_film_pages --extract <page.html.gz> --to <new file>
      verifies the gzip and the page against pages.json, then writes the uncompressed page (for a browser check in a
      scratch export of the tree, or for the film recorder)
  python -m operator_ui.export_lwfc_film_pages --record-check <page.html.gz> --receipt <folder> --script <check .mjs>
                                                --outcome PASS|FAIL [--note <text>]
      appends a browser-check record to the page's entry: the receipt folder's file digests (factory-control.json and
      its JPEGs), the outcome, and whether the check script that ran equals operator_ui/check_factory_control.mjs
  python -m operator_ui.export_lwfc_film_pages --check [--rerender]
      verifies every listed page against pages.json; --rerender also renders each run with this tree and requires the
      same historical bytes after resolving the two source-document digests in the public evidence index

Only registered runs of batch 2 are accepted: batch 1 ran an earlier run_shift.py, which render() refuses.
"""
import argparse
from datetime import datetime, timezone
import gzip
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from operator_ui import export_factory_control  # noqa: E402
from operator_ui.lwfc_registered import batch_of, batches  # noqa: E402

SOURCE = ROOT / "results/lwfc/film/source"
INDEX = SOURCE / "pages.json"
SCHEMA = "loadwise-lwfc-film-pages/1"
EXPORTER = "operator_ui/export_factory_control.py"
WRAPPER = "operator_ui/export_lwfc_film_pages.py"
REGISTERED = "registered guest run"


def need(ok, message):
    if not ok:
        raise SystemExit("export_lwfc_film_pages: " + message)


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def lf_sha256(path):
    return sha256((ROOT / path).read_bytes().replace(b"\r\n", b"\n"))


def rel(path):
    return Path(path).resolve().relative_to(ROOT).as_posix()


def load_index():
    if not INDEX.is_file():
        return {"schema": SCHEMA, "note": ("Film-source copies of Factory-Control replays, rendered by "
                                           "operator_ui/export_factory_control.py render() through operator_ui/export_lwfc_film_pages.py. "
                                           "Pages are kept as written; a later page gets a new name."), "pages": []}
    index = json.loads(INDEX.read_bytes())
    need(index.get("schema") == SCHEMA, "pages.json has another schema")
    return index


def write_index(index):
    INDEX.parent.mkdir(parents=True, exist_ok=True)
    INDEX.write_text(json.dumps(index, indent=2, allow_nan=False) + "\n", encoding="utf-8", newline="\n")


def gz(data):
    buffer = io.BytesIO()
    with gzip.GzipFile(filename="", mode="wb", fileobj=buffer, mtime=0, compresslevel=9) as stream:
        stream.write(data)
    return buffer.getvalue()


def entry_for(index, page):
    name = rel(page)
    found = [p for p in index["pages"] if p["file"] == name]
    need(len(found) == 1, f"{name} is not listed in pages.json")
    return found[0]


def verified_page(page):
    """The uncompressed page bytes, after both digests were compared with pages.json."""
    page = Path(page).resolve()
    entry = entry_for(load_index(), page)
    data = page.read_bytes()
    need(sha256(data) == entry["gzip_sha256"] and len(data) == entry["gzip_bytes"], f"{entry['file']} differs from pages.json")
    html = gzip.decompress(data)
    need(sha256(html) == entry["page_sha256"] and len(html) == entry["page_bytes"], f"the page in {entry['file']} differs from pages.json")
    return entry, html


def export(run):
    folder = (ROOT / run).resolve()
    need(folder.parent == (ROOT / "results/lwfc").resolve() and (folder / "run.json").is_file(), "choose a run folder results/lwfc/<run>")
    record = json.loads((folder / "run.json").read_bytes())
    need(record.get("purpose") == REGISTERED, f"{folder.name} is not a registered guest run (purpose {record.get('purpose')!r})")
    mine = batch_of(record["run_id"], batches())
    need(mine is not None and mine["number"] == 2, f"{folder.name} is not in registered batch 2")
    out = SOURCE / f"Factory-Control-{folder.name}.html.gz"
    need(not out.exists(), f"{rel(out)} exists; a new page needs a new name")
    index = load_index()
    need(all(p["file"] != rel(out) for p in index["pages"]), f"{rel(out)} is already listed in pages.json")
    html = export_factory_control.render(rel(folder))
    data = gz(html)
    need(gzip.decompress(data) == html, "the gzip does not round-trip")
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    listed = [p for p, *_ in export_factory_control.SOURCES]
    dirty = subprocess.run(["git", "status", "--porcelain", "--", *listed, "operator_ui/static", EXPORTER],
                           cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    need(not dirty, "the files render() reads differ from the commit; commit or restore them first")
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "xb") as stream:
        stream.write(data)
    index["pages"].append(dict(
        run=record["run_id"], folder=rel(folder), batch=mine["number"], file=rel(out),
        gzip_sha256=sha256(data), gzip_bytes=len(data), page_sha256=sha256(html), page_bytes=len(html),
        exporter=EXPORTER, exporter_sha256_lf=lf_sha256(EXPORTER), wrapper=WRAPPER, wrapper_sha256_lf=lf_sha256(WRAPPER),
        tree_commit=commit, written_utc=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        note="render() of the unchanged exporter for this run; the page embeds the tree digests of the files it lists",
        checks=[]))
    write_index(index)
    print(rel(out), len(html), "bytes", sha256(html))


def extract(page, to):
    entry, html = verified_page(page)
    target = Path(to).resolve()
    if target.exists() and target.read_bytes() == html:
        print(target.name, "already holds", entry["page_sha256"])
        return
    # An existing file is replaced only inside a scratch copy under build/ (its submission/Factory-Control.html).
    need(not target.exists() or (ROOT in target.parents and target.relative_to(ROOT).parts[0] == "build"),
         f"{to} exists outside build/; extract into a new file")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(html)
    print("wrote", target.name, entry["page_bytes"], "bytes", entry["page_sha256"])


def record_check(page, receipt, script, outcome, note):
    """Append one browser-check record to the page's entry; an earlier record is never changed."""
    index = load_index()
    entry = entry_for(index, Path(page).resolve())
    checks = entry["checks"]
    folder = (ROOT / receipt).resolve()
    need(all(c["folder"] != rel(folder) for c in checks), f"{rel(folder)} is already recorded")
    need(folder.is_dir() and (folder / "factory-control.json").is_file(), "the receipt folder has no factory-control.json")
    browser = json.loads((folder / "factory-control.json").read_bytes())
    need(browser["page"]["sha256"] == entry["page_sha256"] and browser["run"]["id"] == entry["run"], "the receipt checked another page")
    script = Path(script).resolve()
    files = {p.name: sha256(p.read_bytes()) for p in sorted(folder.iterdir()) if p.is_file()}
    checks.append(dict(folder=rel(folder), outcome=outcome, files_sha256=files, browser=browser.get("browser"),
                       script="operator_ui/check_factory_control.mjs", script_sha256_lf=sha256(script.read_bytes().replace(b"\r\n", b"\n")),
                       script_equals_tree=sha256(script.read_bytes().replace(b"\r\n", b"\n")) == lf_sha256("operator_ui/check_factory_control.mjs"),
                       how=("git archive HEAD -- <the paths the check and server.py read> into build/lwfc-film-check, the page "
                            "extracted over that copy's submission/Factory-Control.html with --extract, then node "
                            "build/lwfc-film-check/operator_ui/check_factory_control.mjs <python> <chrome> <out>"),
                       note=note))
    write_index(index)
    print("recorded", outcome, len(files), "files for", entry["file"])


def check(rerender):
    index = load_index()
    need(index["pages"], "pages.json lists no page")
    for entry in index["pages"]:
        _, html = verified_page(ROOT / entry["file"])
        for record in entry.get("checks", []):
            for name, digest in record["files_sha256"].items():
                need(sha256((ROOT / record["folder"] / name).read_bytes()) == digest, f"{record['folder']}/{name} differs from pages.json")
        if rerender:
            from scripts.lwfc_evidence import evidence_index, filmed_page
            current = export_factory_control.render(entry["folder"])
            need(filmed_page(current, evidence_index(ROOT), entry["page_sha256"]) == html,
                 f"this tree renders {entry['run']} differently")
        print("PASS", entry["file"], entry["page_sha256"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("--run", help="registered batch-2 run folder results/lwfc/<run>")
    cli.add_argument("--extract", help="a page listed in pages.json")
    cli.add_argument("--to", help="new file for --extract")
    cli.add_argument("--record-check", help="a page listed in pages.json")
    cli.add_argument("--receipt", help="browser-check receipt folder for --record-check")
    cli.add_argument("--script", help="the check_factory_control.mjs that wrote the receipt (--record-check)")
    cli.add_argument("--outcome", choices=("PASS", "FAIL"), help="the check's exit outcome (--record-check)")
    cli.add_argument("--note", default="", help="what the check printed or why it failed (--record-check)")
    cli.add_argument("--check", action="store_true")
    cli.add_argument("--rerender", action="store_true")
    args = cli.parse_args()
    if args.run:
        export(args.run)
    elif args.extract:
        need(args.to, "--extract needs --to")
        extract(args.extract, args.to)
    elif args.record_check:
        need(args.receipt and args.script and args.outcome, "--record-check needs --receipt, --script and --outcome")
        record_check(args.record_check, args.receipt, args.script, args.outcome, args.note)
    elif args.check:
        check(args.rerender)
    else:
        cli.error("choose --run, --extract, --record-check or --check")
