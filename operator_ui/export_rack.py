"""Assemble or check the offline rack decision from the verified native campaign."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from operator_ui.export_takeover import replace_once
from operator_ui.rack_records import rack_data


def build():
    static = ROOT / "operator_ui/static"
    html = (static / "rack.html").read_text(encoding="utf-8")
    policy = ("<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; "
              "script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; "
              "connect-src 'none'; base-uri 'none'; form-action 'none'\">")
    html = replace_once(html, '<meta charset="utf-8">', '<meta charset="utf-8">' + policy)
    css = (static / "rack.css").read_text(encoding="utf-8")
    html = replace_once(html, '<link rel="stylesheet" href="/rack.css">', f"<style>{css}</style>")
    record = json.dumps(rack_data(ROOT / "results"), ensure_ascii=True, allow_nan=False,
                        separators=(",", ":"), sort_keys=True).replace("<", r"\u003c")
    for name in ("rack_budget", "rack"):
        script = (static / (name + ".js")).read_text(encoding="utf-8")
        if "</script" in script.lower():
            raise ValueError(f"Unexpected HTML terminator in {name}")
        if name == "rack":
            script = "globalThis.RACK_DATA=" + record + ";\n" + script
        html = replace_once(html, f'<script defer src="/{name}.js"></script>',
                            f'<script type="module">\n{script}\n</script>')
    return html.encode("utf-8")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, default=ROOT / "submission/Rack-Decision.html")
    p.add_argument("--check", action="store_true", help="Verify that the shipped bytes match the source records and UI.")
    args = p.parse_args()
    data = build()
    if args.check:
        if args.output.read_bytes() != data:
            sys.exit("The rack decision differs from the source records or UI. Rebuild before packaging.")
    else:
        args.output.write_bytes(data)
    print(f"{args.output.name}  {len(data)} bytes  sha256 {hashlib.sha256(data).hexdigest()}")
