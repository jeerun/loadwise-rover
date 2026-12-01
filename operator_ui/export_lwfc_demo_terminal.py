"""Render one demonstration session folder into a self-contained HTML terminal page for filming.

DEMONSTRATION, NOT REGISTERED. The folder is results/lwfc/demo/<session>/, written by runtime/lwfc/demo_terminal.py.
The page shows session.jsonl verbatim, one row per record and in its order. Each row is a note of the recorder, a
command sent to the guest (drawn after a "$ " prompt that is not part of the text), its output, a line of lwfc_super's
stdout or an exit status. A fixed header reads 'QNX 8.0 guest · demonstration session <id> · recorded <UTC date> · not
registered'. When the receipt names a host stand-in, the header says so instead of naming QNX. A host-time ruler at the
bottom shows the host clock (time.perf_counter_ns after the session start), never the guest's clock. The LWFC1 lines
keep their guest CLOCK_MONOTONIC ms as text.

window.demoTerminal.seekNs(n) shows exactly the records whose host_ns <= n and hides every other row. It scrolls the
newest shown row into view and moves the ruler. The result depends on n alone, so frame-stepped capture is
deterministic. window.lwfcTerminal is the same object. Opening the page with #ns=<n> seeks there; otherwise it shows
the whole session. The page makes no network request.

  python -m operator_ui.export_lwfc_demo_terminal --session results/lwfc/demo/<session> --out <page.html>

It refuses an existing --out, a folder whose files differ from its SHA256SUMS, a receipt of another schema or purpose,
a malformed or unordered session.jsonl, and any record that still holds an address (runtime/lwfc/guest.py
has_address) or names a workstation path, SSH key material or an SSH file (runtime/lwfc/demo_terminal.py
private_marker). Equal inputs give equal bytes. Python 3.12 standard library only.
"""
import argparse
import hashlib
import html
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from runtime.lwfc.demo_terminal import private_marker  # noqa: E402
from runtime.lwfc.guest import has_address  # noqa: E402

SCHEMA = "loadwise-lwfc-demo/1"
PURPOSE = "demonstration session, not registered"
STREAMS = ("note", "cmd", "out", "super", "exit")
KEYS = ("host_ns", "stream", "text", "exit")


class ExportError(Exception):
    pass


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def rel(path):
    try:
        return Path(path).resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return Path(path).name


def load(folder):
    """(receipt, records, digests) of a session folder, after every check."""
    folder = Path(folder)
    sums_path = folder / "SHA256SUMS"
    if not sums_path.is_file():
        raise ExportError("%s has no SHA256SUMS" % rel(folder))
    digests = {}
    for line in sums_path.read_text(encoding="utf-8").splitlines():
        m = re.fullmatch(r"([0-9a-f]{64})  ([A-Za-z0-9_.-]+)", line)
        if not m:
            raise ExportError("SHA256SUMS: malformed line %r" % line[:80])
        digests[m.group(2)] = m.group(1)
    for name in ("session.jsonl", "receipt.json"):
        if name not in digests:
            raise ExportError("SHA256SUMS does not list " + name)
    for name, digest in digests.items():
        path = folder / name
        if not path.is_file() or sha256(path.read_bytes()) != digest:
            raise ExportError("%s differs from SHA256SUMS" % name)
    receipt = json.loads((folder / "receipt.json").read_bytes())
    if receipt.get("schema") != SCHEMA or receipt.get("purpose") != PURPOSE:
        raise ExportError("receipt.json is not a %s receipt with purpose %r" % (SCHEMA, PURPOSE))
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,42}", str(receipt.get("session", ""))):
        raise ExportError("receipt.json names no valid session id")
    records, last = [], 0
    for k, line in enumerate((folder / "session.jsonl").read_text(encoding="utf-8").split("\n")):
        if not line:
            continue
        r = json.loads(line)
        if not (isinstance(r, dict) and tuple(r) == KEYS and isinstance(r["host_ns"], int) and not isinstance(r["host_ns"], bool)
                and r["host_ns"] >= last and r["stream"] in STREAMS and isinstance(r["text"], str)
                and (r["exit"] is None or (isinstance(r["exit"], int) and not isinstance(r["exit"], bool)))):
            raise ExportError("session.jsonl line %d is malformed or out of order" % (k + 1))
        if has_address(r["text"]):
            raise ExportError("session.jsonl line %d holds an address" % (k + 1))
        marker = private_marker(r["text"])
        if marker:
            raise ExportError("session.jsonl line %d names %s" % (k + 1, marker))
        last = r["host_ns"]
        records.append(r)
    if not records:
        raise ExportError("session.jsonl is empty")
    return receipt, records, digests


def header_text(receipt):
    sid, date = receipt["session"], str(receipt.get("started_utc") or "")[:10] or "unknown date"
    identity = (receipt.get("guest") or {}).get("identity") or {}
    if receipt.get("stand_in"):
        where = "HOST STAND-IN, NOT QNX"
    elif identity.get("system") == "QNX" and re.fullmatch(r"8\.0(\..*)?", str(identity.get("release", ""))):
        where = "QNX 8.0 guest"
    else:
        where = "QNX guest (identity not confirmed)"
    text = "%s · demonstration session %s · recorded %s · not registered" % (where, sid, date)
    if receipt.get("status") != "completed":
        text += " · session %s" % str(receipt.get("status")).replace("_", " ")
    return text


def ticks(end_ns):
    """Ruler ticks: (fraction, label) at a round step, at most 12 of them."""
    end_s = max(end_ns / 1e9, 1e-9)
    step = next((s for s in (0.01, 0.02, 0.05, 0.1, 0.2, 0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 900, 1800)
                 if end_s / s <= 12), 3600)
    out, k = [], 0
    while k * step <= end_s + 1e-9:
        t = round(k * step, 6)
        out.append((t / end_s, ("%g s" % t) if t < 60 or step < 60 else "%d min" % round(t / 60)))
        k += 1
    return out


# Pseudo-elements use the single-colon form: the double-colon form followed by a hex-like name ("before") matches the
# compressed IPv6 pattern of runtime/lwfc/guest.py has_address(), and the page must pass that check.
CSS = """
:root { --bg: #0b0f14; --panel: #111821; --line: #253140; --text: #d6dde6; --dim: #7d8a99; --cmd: #ffffff;
  --prompt: #7ee787; --super: #8ec8ff; --exit: #5f6d7d; --note: #9aa7b6; --accent: #f0b429; }
* { box-sizing: border-box; }
html, body { margin: 0; height: 100%; background: var(--bg); color: var(--text); overflow: hidden; }
body { display: grid; grid-template-rows: auto minmax(0, 1fr) auto; height: 100vh;
  font-family: Consolas, "Cascadia Mono", "DejaVu Sans Mono", "Liberation Mono", Menlo, monospace;
  font-size: clamp(13px, 1.05vw, 22px); line-height: 1.38; }
header { background: var(--panel); border-bottom: 2px solid var(--accent); padding: .55em 1.1em; }
#headText { display: block; font-size: 1.02em; font-weight: 700; letter-spacing: .02em; color: #f3f6f9;
  white-space: normal; overflow-wrap: anywhere; }
main#term { overflow: hidden; padding: .6em 1.1em .4em; }
#lines { display: block; }
.l { display: block; white-space: pre-wrap; overflow-wrap: anywhere; min-height: 1.38em; }
.l[hidden] { display: none; }
.l .t { white-space: pre-wrap; }
.s-cmd { color: var(--cmd); font-weight: 700; margin-top: .25em; }
.s-cmd:before { content: "$ "; color: var(--prompt); }
.s-out { color: var(--text); }
.s-super { color: var(--super); }
.s-exit { color: var(--exit); font-size: .86em; }
.s-note { color: var(--note); font-style: italic; }
footer#ruler { background: var(--panel); border-top: 1px solid var(--line); padding: .45em 1.1em .7em; }
#rulerText { color: var(--dim); font-size: .82em; white-space: normal; overflow-wrap: anywhere; margin-bottom: .45em; }
#track { position: relative; height: 2.1em; margin: 0 .4em; }
#bar { position: absolute; left: 0; right: 0; top: .35em; height: .38em; background: var(--line); border-radius: .2em; }
#fill { position: absolute; left: 0; top: .35em; height: .38em; width: 0; background: var(--accent); border-radius: .2em; }
#cursor { position: absolute; top: .05em; width: 2px; height: 1em; background: #fff; transform: translateX(-1px); }
.tick { position: absolute; top: .95em; transform: translateX(-50%); color: var(--dim); font-size: .72em; white-space: nowrap; }
.tick:before { content: ""; position: absolute; left: 50%; top: -.55em; width: 1px; height: .45em; background: var(--dim); }
.tick.first { transform: none; }
.tick.last { transform: translateX(-100%); }
.mark { position: absolute; top: -.1em; width: 0; height: 0; border-left: .32em solid transparent;
  border-right: .32em solid transparent; border-top: .4em solid var(--prompt); transform: translateX(-.32em); }
"""

SCRIPT = r"""
(() => {
  "use strict";
  const data = JSON.parse(document.getElementById("sessionData").textContent);
  const rec = data.records, end = data.end_ns;
  const lines = document.getElementById("lines"), term = document.getElementById("term");
  const rows = rec.map(([ns, stream, text], i) => {
    const row = document.createElement("div");
    row.className = "l s-" + stream;
    row.dataset.i = String(i);
    row.dataset.ns = String(ns);
    row.dataset.stream = stream;
    const t = document.createElement("span");
    t.className = "t";
    t.textContent = text;
    row.append(t);
    return row;
  });
  lines.append(...rows);
  const fmt = ns => (ns / 1e9).toFixed(3);
  const rulerText = document.getElementById("rulerText"), fill = document.getElementById("fill"), cursor = document.getElementById("cursor");
  function upTo(n) {  // number of records with host_ns <= n (records are in non-decreasing host_ns order)
    let lo = 0, hi = rec.length;
    while (lo < hi) { const mid = (lo + hi) >> 1; if (rec[mid][0] <= n) lo = mid + 1; else hi = mid; }
    return lo;
  }
  let now = null, shown = 0;
  function seekNs(n) {
    n = Number(n);
    if (!Number.isFinite(n)) throw new TypeError("seekNs needs a number of host ns");
    const k = upTo(n);
    for (let i = 0; i < rows.length; i++) { const hide = i >= k; if (rows[i].hidden !== hide) rows[i].hidden = hide; }
    now = n; shown = k;
    const at = Math.min(Math.max(n, 0), end), frac = end > 0 ? at / end : 1;
    fill.style.width = (frac * 100).toFixed(4) + "%";
    cursor.style.left = (frac * 100).toFixed(4) + "%";
    rulerText.textContent = "host " + fmt(at) + " s of " + fmt(end) + " s · " + data.ruler_note;
    term.scrollTop = term.scrollHeight;
    return k;
  }
  let timer = null, base = null;
  function play() {
    if (timer) return;
    const from = now === null || now >= end ? 0 : now, t0 = performance.now();
    base = from;
    const tick = () => { const n = base + Math.round((performance.now() - t0) * 1e6); seekNs(Math.min(n, end)); timer = n < end ? requestAnimationFrame(tick) : null; };
    timer = requestAnimationFrame(tick);
  }
  function pause() { if (timer) cancelAnimationFrame(timer); timer = null; }
  addEventListener("keydown", e => {
    if (e.key === " ") { e.preventDefault(); timer ? pause() : play(); }
    else if (e.key === "Home") { pause(); seekNs(-1); }
    else if (e.key === "End") { pause(); seekNs(end); }
    else if (e.key === "ArrowRight") { pause(); const k = upTo(now ?? -1); if (k < rec.length) seekNs(rec[k][0]); }
    else if (e.key === "ArrowLeft") { pause(); const k = upTo(now ?? end) - 1; seekNs(k > 0 ? rec[k - 1][0] : -1); }
  });
  const api = {seekNs, pause, get now() { return now; }, get shown() { return shown; }, get playing() { return timer !== null; },
    endNs: end, count: rec.length, session: data.session};
  window.demoTerminal = window.lwfcTerminal = api;
  const m = /^#ns=(-?[0-9]+)$/.exec(location.hash);
  seekNs(m ? Number(m[1]) : end);
})();
"""


def render(receipt, records, digests):
    end_ns = records[-1]["host_ns"]
    data = dict(
        schema="loadwise-lwfc-demo-terminal-page/1", session=receipt["session"], purpose=PURPOSE,
        status=receipt.get("status"), stand_in=bool(receipt.get("stand_in")),
        session_jsonl_sha256=digests["session.jsonl"], receipt_sha256=digests["receipt.json"],
        exporter="operator_ui/export_lwfc_demo_terminal.py",
        exporter_sha256_lf=sha256(Path(__file__).read_bytes().replace(b"\r\n", b"\n")),
        ruler_note="host clock (perf_counter) from the session start; LWFC1 lines carry the guest's CLOCK_MONOTONIC ms",
        end_ns=end_ns,
        steps=[dict(id=s.get("id"), title=s.get("title"), ns=s.get("started_ns")) for s in receipt.get("steps") or []
               if isinstance(s.get("started_ns"), int)],
        records=[[r["host_ns"], r["stream"], r["text"], r["exit"]] for r in records])
    blob = json.dumps(data, ensure_ascii=True, separators=(",", ":"))
    blob = blob.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    tick_html = "".join('<span class="tick%s" style="left:%.4f%%">%s</span>' % (
        " first" if k == 0 else " last" if k == len(t) - 1 and f > .97 else "", f * 100, html.escape(label))
        for t in [ticks(end_ns)] for k, (f, label) in enumerate(t))
    marks = "".join('<span class="mark" title="step %s" style="left:%.4f%%"></span>' % (
        html.escape(str(s["id"])), 100 * min(max(s["ns"], 0), end_ns) / end_ns if end_ns else 0) for s in data["steps"])
    title = "LWFC demo terminal %s" % receipt["session"]
    return "\n".join([
        "<!doctype html>",
        '<html lang="en">',
        "<head>",
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        '<meta name="description" content="%s">' % html.escape("Demonstration session %s, not registered: a replay of "
                                                               "session.jsonl on the host clock" % receipt["session"]),
        "<title>%s</title>" % html.escape(title),
        "<style>%s</style>" % CSS,
        "</head>",
        "<body>",
        '<header><span id="headText">%s</span></header>' % html.escape(header_text(receipt)),
        '<main id="term" tabindex="-1"><div id="lines"></div></main>',
        '<footer id="ruler"><div id="rulerText"></div><div id="track"><div id="bar"></div><div id="fill"></div>%s%s'
        '<div id="cursor"></div></div></footer>' % (marks, tick_html),
        '<script id="sessionData" type="application/json">%s</script>' % blob,
        "<script>%s</script>" % SCRIPT,
        "</body>",
        "</html>",
        ""])


def export(folder, out):
    receipt, records, digests = load(folder)
    page = render(receipt, records, digests)
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "x", encoding="utf-8", newline="\n") as f:  # never overwrite: a new version takes a new name
        f.write(page)
    return dict(page=rel(out), bytes=len(page.encode("utf-8")), sha256=sha256(page.encode("utf-8")),
                session=receipt["session"], records=len(records), end_ns=records[-1]["host_ns"])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--session", type=Path, required=True, help="a session folder written by runtime/lwfc/demo_terminal.py")
    parser.add_argument("--out", type=Path, required=True, help="the page to write (an existing file is refused)")
    args = parser.parse_args(argv)
    try:
        result = export(args.session, args.out)
    except FileExistsError:
        print("export_lwfc_demo_terminal: %s exists; a new version takes a new name" % rel(args.out), file=sys.stderr)
        return 2
    except (ExportError, OSError, ValueError) as exc:
        print("export_lwfc_demo_terminal: %s" % exc, file=sys.stderr)
        return 1
    print("wrote %s: session %s, %d records over %.3f s of host time, %d bytes, sha256 %s" % (
        result["page"], result["session"], result["records"], result["end_ns"] / 1e9, result["bytes"], result["sha256"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
