// Record the screen takes of the LWFC film (scripts/capture_lwfc_edit.py) from the Factory-Control replay pages, frame by
// frame. Nothing here decides or moves anything: every frame is the committed page at one plant time (host monotonic ns
// after the shift start), set with window.factoryControl.seekNs, so a take has exactly one frame per 40 ms of film at its
// stated factor whatever the host load. Takes and their layout are listed in results/lwfc/film/takes.json.
//
// - Pages: submission/Factory-Control.html (shift-a) and the film-source copies of results/lwfc/film/source (gzip,
//   verified against pages.json and decompressed to a temporary file). Each take reloads its page over file:// with http,
//   https, ws and wss blocked, in the desktop layout (1536 CSS px wide, device scale 1.25) with a viewport tall enough to
//   hold the whole page, so the window stays at scroll 0 and no clip needs a beyond-viewport capture (one was seen to move
//   the feed's own scroll position); the receipt counts console errors, exceptions and network requests, which must be 0.
// - Input: clicks are real mouse events at the centre of the element, after the element is scrolled into view (a
//   scripted window scroll, recorded) and hit-tested with elementFromPoint; a select is focused by script and set with
//   real key presses (Home, then ArrowDown). Scrolls of the guest terminal, its line wrapping (white-space: pre-wrap, so
//   long lines wrap instead of being cut) and its line highlights (the CSS Custom Highlight API in the page's own .hl
//   colours; the text is unchanged) are scripted and recorded as such.
// - Frames: for each frame, seekNs(t), two animation frames, a check that factoryControl.now equals t, then one
//   Page.captureScreenshot (PNG) per clip at the clip's output scale. The receipt logs plant_ns, sampleIndex, currentRow
//   and latestDecision of every frame, and the frame at which each expected row became current and visible.
// - Guard: the text rendered inside every clip (text nodes cut by line, clipped by their scroll containers) must not
//   match the trademark, address or workstation-path patterns below, in any frame.
// - Output: <out>/<take>-<clip>.mp4 (libx264 crf 16, tune stillimage, yuv420p, bt709, 25 fps, +faststart) or .png for a
//   one-frame clip, and <out>/<take>.json (schema loadwise-lwfc-film-screen/1, relative paths only). An existing
//   output is never replaced: a take whose outputs exist is refused before it starts.
//
//   node operator_ui/capture_lwfc_film.mjs <python> <chrome> <ffmpeg> <takes.json> <out folder> [take ...]
import assert from "node:assert/strict";
import {spawn, spawnSync} from "node:child_process";
import {createHash} from "node:crypto";
import {existsSync} from "node:fs";
import {mkdir, mkdtemp, readFile, rename, rm, writeFile} from "node:fs/promises";
import {tmpdir} from "node:os";
import path from "node:path";
import {fileURLToPath, pathToFileURL} from "node:url";
import {gunzipSync} from "node:zlib";
import {until, withBrowser} from "./chromium.mjs";

const root = path.resolve(fileURLToPath(new URL("../", import.meta.url)));
const [python, chrome, ffmpeg, takesArg, outArg, ...only] = process.argv.slice(2);
if (!outArg) throw new Error("usage: node operator_ui/capture_lwfc_film.mjs <python> <chrome> <ffmpeg> <takes.json> <out folder> [take ...]");
const SCHEMA = "loadwise-lwfc-film-screen/1";
// Preserve the exact vocabulary used for the registered takes. The receipt is a recording input,
// so verify the archived pattern before compiling it for a new acquisition.
function archivedInput(argument) {
  const result = spawnSync(python, ["-m", "scripts.lwfc_evidence", argument], {cwd: root, maxBuffer: 4 * 1024 * 1024});
  if (result.error) throw result.error;
  assert.equal(result.status, 0, result.stderr?.toString() || "Original film input unavailable");
  return result.stdout;
}
const guardPattern = archivedInput("--capture-pattern").toString("utf8").trimEnd();
assert.equal(createHash("sha256").update(guardPattern).digest("hex"),
  "f3cf494087f4708abb98c9dc87b29f14e700902a35dfe85b0fe9a3a9fad226c5");
const GUARD = new RegExp(guardPattern);
const PRIVATE = [/(?<![0-9.])(?:[0-9]{1,3}\.){3}[0-9]{1,3}(?![0-9])/, /[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}/,
  /[A-Za-z]:[\\/]+users[\\/]/i, /\/home\/[A-Za-z0-9_.-]+\//, /\/Users\/[A-Za-z0-9_.-]+\//];
const sha = bytes => createHash("sha256").update(bytes).digest("hex");
const posix = p => p.split(path.sep).join("/");
const rel = p => posix(path.relative(root, p));
const takesPath = path.resolve(root, takesArg), out = path.resolve(root, outArg);
const plan = JSON.parse(await readFile(takesPath, "utf8"));
assert.equal(plan.schema, "loadwise-lwfc-film-takes/1");
const lfDigest = async file => sha(Buffer.from((await readFile(file)).toString("binary").replaceAll("\r\n", "\n"), "binary"));
const selected = plan.takes.filter(t => !only.length || only.includes(t.id));
assert.equal(selected.length, only.length || plan.takes.length, "unknown take in " + only.join(", "));

// ---- outputs that must not exist ----------------------------------------------------------------------------------
function outputsOf(take) {
  const files = [take.id + ".json"];
  for (const clip of take.clips) files.push(take.id + "-" + clip.name + (framesOf(take, clip) === 1 ? ".png" : ".mp4"));
  return files;
}
function framesOf(take, clip) {
  return take.segments.filter(s => s.clips.includes(clip.name)).reduce((n, s) => n + s.frames, 0);
}
for (const take of selected) for (const f of outputsOf(take)) assert.ok(!existsSync(path.join(out, f)), path.join(outArg, f) + " exists; a new take needs a new name");
await mkdir(out, {recursive: true});

// ---- pages --------------------------------------------------------------------------------------------------------
const scratch = await mkdtemp(path.join(tmpdir(), "loadwise-lwfc-film-"));
const pages = {};
for (const [name, p] of Object.entries(plan.pages)) {
  if (p.path) {
    let file = path.join(root, p.path);
    let bytes = await readFile(file);
    if (p.path === "submission/Factory-Control.html" && sha(bytes) !== p.sha256) {
      bytes = archivedInput("--filmed-page");
      file = path.join(scratch, path.basename(p.path));
      await writeFile(file, bytes);
    }
    assert.equal(sha(bytes), p.sha256, p.path + " differs from takes.json");
    pages[name] = {file, source: p.path, sha256: p.sha256, bytes: bytes.length};
  } else {
    const index = JSON.parse(await readFile(path.join(root, "results/lwfc/film/source/pages.json"), "utf8"));
    const entry = index.pages.find(e => e.file === p.gz);
    assert.ok(entry, p.gz + " is not listed in pages.json");
    const gz = await readFile(path.join(root, p.gz));
    assert.equal(sha(gz), entry.gzip_sha256, p.gz + " differs from pages.json");
    const html = gunzipSync(gz);
    assert.ok(sha(html) === entry.page_sha256 && entry.page_sha256 === p.sha256, "the page in " + p.gz + " differs from pages.json or takes.json");
    const file = path.join(scratch, path.basename(p.gz, ".gz"));
    await writeFile(file, html);
    pages[name] = {file, source: p.gz, sha256: p.sha256, bytes: html.length};
  }
}

// ---- page-side helpers (evaluated in the page) ---------------------------------------------------------------------
const HELPERS = String.raw`
window.__film = (() => {
  const D = JSON.parse(document.getElementById("runData").textContent);
  const rect = el => { const r = el.getBoundingClientRect(); return {l: r.left + scrollX, t: r.top + scrollY, r: r.right + scrollX, b: r.bottom + scrollY}; };
  const meet = (a, b) => ({l: Math.max(a.l, b.l), t: Math.max(a.t, b.t), r: Math.min(a.r, b.r), b: Math.min(a.b, b.b)});
  const empty = a => a.r <= a.l || a.b <= a.t;
  function element(spec) {
    if (spec.js) return (0, eval)(spec.js);
    return document.querySelector(spec.sel || spec);
  }
  // Offsets of each line in a pre's single text node.
  function lineRanges(pre) {
    const node = pre.firstChild, text = node ? node.nodeValue : "", out = [];
    let at = 0;
    for (const line of text.split("\n")) { out.push([at, at + line.length, line]); at += line.length + 1; }
    return {node, out};
  }
  function lineBox(pre, index) {   // index: 0-based line of the pre's text
    const {node, out} = lineRanges(pre);
    const [a, b] = out[index];
    const range = document.createRange();
    range.setStart(node, a); range.setEnd(node, Math.max(a, b));
    const rs = [...range.getClientRects()];
    if (!rs.length) { range.setEnd(node, Math.min(node.nodeValue.length, a + 1)); rs.push(...range.getClientRects()); }
    const l = Math.min(...rs.map(r => r.left)), t = Math.min(...rs.map(r => r.top)), r = Math.max(...rs.map(r => r.right)), b2 = Math.max(...rs.map(r => r.bottom));
    return {l: l + scrollX, t: t + scrollY, r: r + scrollX, b: b2 + scrollY, top_in_content: t - pre.getBoundingClientRect().top + pre.scrollTop};
  }
  function edge(spec) {    // [selector or {js}, "left"|"top"|"right"|"bottom", offset] or {line, edge}
    if (spec.line !== undefined) { const box = lineBox(document.getElementById("termOut"), spec.line); return box[spec.edge[0]] + (spec.offset || 0); }
    const el = element(spec[0]);
    if (!el) throw new Error("no element " + JSON.stringify(spec[0]));
    const r = rect(el);
    return r[spec[1][0]] + (spec[2] || 0);
  }
  function clipRect(c) {
    if (c.union) {
      const rs = c.union.map(s => element(s)).filter(Boolean).filter(e => e.getClientRects().length).map(rect);
      const u = {l: Math.min(...rs.map(r => r.l)), t: Math.min(...rs.map(r => r.t)), r: Math.max(...rs.map(r => r.r)), b: Math.max(...rs.map(r => r.b))};
      for (const k of ["l", "t", "r", "b"]) if (c[k] !== undefined) u[k] = edge(c[k]);
      return u;
    }
    return {l: edge(c.l), t: edge(c.t), r: edge(c.r), b: edge(c.b)};
  }
  // Text rendered inside a document rectangle: text nodes cut by line, clipped by every scrolling ancestor. A subtree
  // whose box lies outside the rectangle is skipped (this page has no positioned text outside its parent's box).
  const SKIP = new Set(["SCRIPT", "STYLE", "TEMPLATE", "TITLE", "OPTION", "HEAD"]);
  function textIn(box) {
    const found = [], range = document.createRange();
    const walk = (parent, view) => {
      for (const n of parent.childNodes) {
        if (n.nodeType === 3) {
          const text = n.nodeValue;
          if (!text.trim()) continue;
          let at = 0;
          for (const piece of text.split("\n")) {
            if (piece.trim()) {
              range.setStart(n, at); range.setEnd(n, at + piece.length);
              let rs = [...range.getClientRects()];
              if (!rs.length && parent instanceof SVGElement) rs = [parent.getBoundingClientRect()];
              if (rs.some(r => !empty(meet(view, {l: r.left + scrollX, t: r.top + scrollY, r: r.right + scrollX, b: r.bottom + scrollY})))) found.push(piece);
            }
            at += piece.length + 1;
          }
        } else if (n.nodeType === 1) {
          if (SKIP.has(n.tagName) || n.hidden) continue;
          const cs = getComputedStyle(n);
          if (cs.display === "none" || cs.visibility === "hidden" || cs.opacity === "0") continue;
          let v = view;
          if (cs.display !== "contents") {
            const r = rect(n);
            if (empty(meet(r, view)) && !(n instanceof SVGElement && n.tagName !== "svg")) continue;
            if (cs.overflowX !== "visible" || cs.overflowY !== "visible") v = meet(v, r);
          }
          if (!empty(v)) walk(n, v);
        }
      }
    };
    walk(document.body, box);
    return found;
  }
  function rowIndex(e) {
    return D.feed.findIndex(r => r.k === e.k && (e.line === undefined || r.line === e.line) && (e.act === undefined || r.act === e.act));
  }
  function rowVisible(i) {
    const li = document.querySelector('#feed li[data-i="' + i + '"]');
    if (!li || li.classList.contains("hide")) return false;
    return !empty(meet(rect(li), rect(document.getElementById("feed"))));
  }
  return {D, rect, clipRect, textIn, lineRanges, lineBox, rowIndex, rowVisible, element};
})();`;

async function frameSettled(evaluate) {
  await evaluate("new Promise(r => requestAnimationFrame(() => requestAnimationFrame(() => r(true))))");
}

function encoder(file, frames) {
  // PNG frames on stdin -> H.264 (crf 16, tune stillimage, yuv420p, bt709), 25 fps constant.
  const args = ["-v", "error", "-f", "image2pipe", "-c:v", "png", "-framerate", "25", "-i", "-",
    "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p", "-c:v", "libx264", "-preset", "slow", "-tune", "stillimage",
    "-crf", "16", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv",
    "-r", "25", "-frames:v", String(frames), "-movflags", "+faststart", "-an", "-y", file];
  const child = spawn(ffmpeg, args, {stdio: ["pipe", "ignore", "inherit"], windowsHide: true});
  const done = new Promise((resolve, reject) => child.on("close", code => code === 0 ? resolve() : reject(new Error("ffmpeg exited " + code + " for " + file))));
  const write = buffer => new Promise((resolve, reject) => child.stdin.write(buffer, e => e ? reject(e) : resolve()));
  return {args: args.map(a => a === file ? "<out>/" + path.basename(file).replace(/\.part\.mp4$/, ".mp4") : a), write,
    close: async () => { child.stdin.end(); await done; }};
}

function probeFrames(file) {
  const probe = ffmpeg.replace(/ffmpeg(\.exe)?$/i, m => "ffprobe" + (m.endsWith(".exe") ? ".exe" : ""));
  const r = spawnSync(probe, ["-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries", "stream=nb_read_frames,width,height,r_frame_rate",
    "-of", "json", file], {encoding: "utf8"});
  assert.equal(r.status, 0, r.stderr);
  return JSON.parse(r.stdout).streams[0];
}

const recorder = await lfDigest(fileURLToPath(import.meta.url));
const takesDigest = sha(await readFile(takesPath));
try {
  await withBrowser(python, chrome, async ({cdp, evaluate, info, exceptions, logs, onEvent}) => {
    const requests = [], consoleErrors = [];
    onEvent("Network.requestWillBeSent", p => { if (!/^(file|data|about|blob):/.test(p.request.url)) requests.push(p.request.url.slice(0, 80)); });
    onEvent("Runtime.consoleAPICalled", p => { if (p.type === "error" || p.type === "assert") consoleErrors.push(p.type); });
    await cdp("Network.enable");
    await cdp("Network.setBlockedURLs", {urls: ["http://*", "https://*", "ws://*", "wss://*"]});
    await cdp("Log.enable");
    const vp = plan.viewport;
    await cdp("Emulation.setDeviceMetricsOverride", {width: vp.width, height: vp.height, deviceScaleFactor: vp.device_scale_factor, mobile: false});

    for (const take of selected) {
      const t0 = Date.now();
      const page = pages[take.page];
      const startExceptions = exceptions.length, startLogs = logs.filter(l => l.level === "error").length, startRequests = requests.length, startConsole = consoleErrors.length;
      await cdp("Page.navigate", {url: "about:blank"});
      await until(() => evaluate("location.href === 'about:blank'"), "blank page");
      const url = pathToFileURL(page.file).href + "#t=" + take.open_ms;
      await cdp("Page.navigate", {url});
      await until(() => evaluate("!!window.factoryControl && document.readyState === 'complete'"), take.id + " page");
      await evaluate(HELPERS);
      // The whole page lies inside the viewport, so a clip never needs a beyond-viewport capture (which was seen to move
      // the feed's scroll position) and the window stays at scroll 0.
      const docHeight = await evaluate("document.documentElement.scrollHeight");
      assert.ok(docHeight <= vp.height, take.id + ": the page is " + docHeight + " CSS px tall, the viewport " + vp.height);
      const runFolder = await evaluate("__film.D.run.folder");
      assert.equal(runFolder, take.run_folder, take.id + " opened another run");
      const receipt = {schema: SCHEMA, take: take.id, cut: take.cut, purpose: take.purpose,
        page: {path: page.source, sha256: page.sha256, bytes: page.bytes, opened: "file:// with #t=" + take.open_ms, run: runFolder},
        viewport: vp, browser: info.product, recorder: "operator_ui/capture_lwfc_film.mjs", recorder_sha256_lf: recorder,
        takes: rel(takesPath), takes_sha256: takesDigest, inputs: [], scripted: [], segments: [], outputs: {}, expected_rows: [], guard: {}};
      const now = () => evaluate("factoryControl.now");

      // ---- real input and recorded scripted steps -----------------------------------------------------------------
      for (const step of take.inputs || []) {
        if (step.click) {
          const before = await evaluate("[scrollX, scrollY]");
          const xy = await evaluate(`(() => { const el = document.querySelector(${JSON.stringify(step.click)}); if (!el || el.disabled) return null;
            el.scrollIntoView({block: "center", behavior: "instant"}); const r = el.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2;
            return el.contains(document.elementFromPoint(x, y)) ? {x, y} : null; })()`);
          assert.ok(xy, take.id + ": " + step.click + " is not hit at its centre");
          const after = await evaluate("[scrollX, scrollY]");
          assert.deepEqual(after, [0, 0], take.id + ": the window scrolled for " + step.click);
          for (const type of ["mouseMoved", "mousePressed", "mouseReleased"])
            await cdp("Input.dispatchMouseEvent", {type, button: type === "mouseMoved" ? "none" : "left", clickCount: 1, ...xy});
          await frameSettled(evaluate);
          const state = step.assert ? await evaluate(step.assert) : null;
          if (step.assert) assert.ok(state, take.id + ": after clicking " + step.click + ", " + step.assert + " is false");
          receipt.inputs.push({kind: "click", selector: step.click, hit: "elementFromPoint at the centre is the element or inside it",
            window_scroll_before: before, window_scroll_after: after, scroll: "scripted scrollIntoView before the click; the page fits the viewport, so the window did not move",
            plant_ns: await now(), check: step.assert || null});
        } else if (step.select) {
          const {id, value} = step.select;
          const pos = await evaluate(`(() => { const el = document.getElementById(${JSON.stringify(id)}); el.focus(); return [...el.options].findIndex(o => o.value === ${JSON.stringify(value)}); })()`);
          assert.ok(pos >= 0, take.id + ": no option " + value);
          const key = async (key, code) => { for (const type of ["keyDown", "keyUp"]) await cdp("Input.dispatchKeyEvent", {type, key, code: key, windowsVirtualKeyCode: code}); };
          await key("Home", 36);
          for (let i = 0; i < pos; i++) await key("ArrowDown", 40);
          assert.equal(await evaluate(`document.getElementById(${JSON.stringify(id)}).value`), value);
          await evaluate(`document.getElementById(${JSON.stringify(id)}).blur()`);
          receipt.inputs.push({kind: "keyboard", field: "#" + id, value, keys: ["Home", ...Array(pos).fill("ArrowDown")], focus: "scripted focus() before the keys, blur() after", plant_ns: await now()});
        }
      }
      if (take.wrap_terminal) {
        await evaluate(`(() => { const s = document.createElement("style"); s.id = "lwfcFilmWrap"; s.textContent = "#termOut { white-space: pre-wrap !important; overflow-wrap: anywhere !important; }"; document.head.append(s); })()`);
        receipt.scripted.push({kind: "style", css: "#termOut { white-space: pre-wrap; overflow-wrap: anywhere; }", why: "long guest lines wrap instead of being cut at the terminal's edge; the text is unchanged"});
      }
      await evaluate(`(() => { const s = document.createElement("style"); s.id = "lwfcFilmHl"; s.textContent = "::highlight(lwfc-film) { background-color: #3a2f1a; color: #ffe2b8; }"; document.head.append(s); })()`);
      const windowScroll = await evaluate("[scrollX, scrollY]");

      // ---- terminal line map: the shown text must equal the raw file's lines ------------------------------------------
      let termMap = null;
      async function mapTerminal(spec) {
        const raw = (await readFile(path.join(root, runFolder, spec.file))).toString("utf8").split("\n");
        const shown = await evaluate("__film.lineRanges(document.getElementById('termOut')).out.map(x => x[2])");
        const first = spec.first_file_line;     // file line of the terminal's first line
        for (let i = 0; i < shown.length; i++) {
          if (i === shown.length - 1 && shown[i] === "") continue;
          assert.equal(shown[i], raw[first - 1 + i], take.id + ": terminal line " + (i + 1) + " differs from " + spec.file + " line " + (first + i));
        }
        termMap = {file: spec.file, first, lines: shown.length};
        return termMap;
      }
      const termIndex = fileLine => fileLine - termMap.first;   // 0-based index in the terminal

      // ---- segments ------------------------------------------------------------------------------------------------
      const encoders = {}, stills = {}, guardHits = [], frameLog = [];
      const expected = (take.expect || []).map(e => ({...e}));
      const rowIdx = [];
      for (const e of expected) { const i = await evaluate(`__film.rowIndex(${JSON.stringify(e)})`); assert.ok(i >= 0, take.id + ": no feed row " + JSON.stringify(e)); rowIdx.push(i); }
      const seen = expected.map(() => null);
      let k = 0, firstRow = null;
      for (const seg of take.segments) {
        const segLog = {name: seg.name, frames: seg.frames, first_frame: k, clips: seg.clips};
        const times = Array.from({length: seg.frames}, (_, j) => seg.hold_ns !== undefined ? seg.hold_ns : seg.start_ns + j * seg.step_ns);
        // The segment's first plant time comes first: the terminal shows the snapshot of that time.
        await factorySeek(times[0]);
        await frameSettled(evaluate);
        if (seg.terminal) segLog.terminal_map = await mapTerminal(seg.terminal);
        if (seg.hold_ns !== undefined) segLog.hold_ns = seg.hold_ns; else Object.assign(segLog, {start_ns: seg.start_ns, step_ns: seg.step_ns, end_ns: times.at(-1)});
        segLog.factor = seg.factor;
        // Scroll plan of the terminal (scripted): from one file line at the top to another, eased.
        let scrollFrom = null, scrollTo = null;
        if (seg.scroll) {
          await factorySeek(times[0]);
          const top = async line => line === 0 ? 0 : await evaluate(`Math.max(0, __film.lineBox(document.getElementById("termOut"), ${termIndex(line)}).top_in_content - ${seg.scroll.margin_px || 0})`);
          scrollFrom = await top(seg.scroll.from_line); scrollTo = await top(seg.scroll.to_line);
          segLog.scroll = {kind: "scripted #termOut scrollTop", from_file_line: seg.scroll.from_line, to_file_line: seg.scroll.to_line, from_px: scrollFrom, to_px: scrollTo, easing: "cosine"};
        }
        if (seg.highlight) {
          const idx = seg.highlight.map(termIndex);
          await evaluate(`(() => { const pre = document.getElementById("termOut"), {node, out} = __film.lineRanges(pre), ranges = [];
            for (const i of ${JSON.stringify(idx)}) { const r = document.createRange(); r.setStart(node, out[i][0]); r.setEnd(node, out[i][1]); ranges.push(r); }
            CSS.highlights.set("lwfc-film", new Highlight(...ranges)); })()`);
          segLog.highlight = {kind: "scripted CSS highlight (the page's .hl colours)", file_lines: seg.highlight};
        } else await evaluate("CSS.highlights.delete('lwfc-film')");
        // Clip rectangles in document CSS px; the output is the rectangle at the clip's scale.
        const rects = {};
        for (const name of seg.clips) {
          const clip = take.clips.find(c => c.name === name);
          if (!encoders[name] && !stills[name]) {
            const samples = seg.rect_at_ns || [times[0]];
            let u = null;
            for (const t of samples) { await factorySeek(t); const r = await evaluate(`__film.clipRect(${JSON.stringify(clip.rect)})`); u = u ? {l: Math.min(u.l, r.l), t: Math.min(u.t, r.t), r: Math.max(u.r, r.r), b: Math.max(u.b, r.b)} : r; }
            // Whole output pixels, even sizes for yuv420p.
            const w = Math.round((u.r - u.l) * clip.scale / 2) * 2, h = Math.round((u.b - u.t) * clip.scale / 2) * 2;
            clip.css = {x: +u.l.toFixed(2), y: +u.t.toFixed(2), width: +(w / clip.scale).toFixed(4), height: +(h / clip.scale).toFixed(4)};
            clip.size = [w, h];
            const n = framesOf(take, clip);
            if (n === 1) stills[name] = true;
            else {
              const file = path.join(out, take.id + "-" + name + ".part.mp4");
              encoders[name] = {file, enc: encoder(file, n), n, written: 0};
            }
          }
          rects[name] = clip;
        }
        let lastPng = null, lastKey = null;
        for (let j = 0; j < seg.frames; j++, k++) {
          const t = times[j];
          await factorySeek(t);
          let scrollPx = null;
          if (seg.scroll) {
            const u = seg.frames === 1 ? 1 : j / (seg.frames - 1), e = (1 - Math.cos(Math.PI * u)) / 2;
            scrollPx = Math.round(scrollFrom + (scrollTo - scrollFrom) * e);
            await evaluate(`document.getElementById("termOut").scrollTop = ${scrollPx}`);
          }
          await frameSettled(evaluate);
          const state = await evaluate("({now: factoryControl.now, sample: factoryControl.sampleIndex(), row: factoryControl.currentRow(), decision: factoryControl.latestDecision(), termTop: document.getElementById('termOut').scrollTop})");
          assert.equal(state.now, Math.round(t), take.id + " frame " + k + ": the page is at " + state.now + " ns, not " + t);
          frameLog.push([k, state.now, state.sample, state.row, state.decision].concat(seg.scroll ? [state.termTop] : []));
          if (firstRow === null) firstRow = state.row;
          // An expected row counts once it is current or past and shown in the feed (unless visible is false).
          for (let i = 0; i < expected.length; i++) {
            if (seen[i] !== null || state.row < rowIdx[i]) continue;
            if (expected[i].visible === false || await evaluate(`__film.rowVisible(${rowIdx[i]})`)) seen[i] = k;
          }
          for (const name of seg.clips) {
            const clip = rects[name];
            const box = {l: clip.css.x, t: clip.css.y, r: clip.css.x + clip.css.width, b: clip.css.y + clip.css.height};
            const text = await evaluate(`__film.textIn(${JSON.stringify(box)})`);
            for (const line of text) {
              if (GUARD.test(line) || PRIVATE.some(p => p.test(line))) guardHits.push({frame: k, clip: name, text: line.slice(0, 120)});
            }
            const key = name + ":" + state.now + ":" + state.termTop + ":" + state.row;
            let png;
            if (seg.static && lastKey === key && lastPng) png = lastPng;
            else {
              assert.ok(clip.css.y + clip.css.height <= vp.height && await evaluate("scrollX === 0 && scrollY === 0"), take.id + ": clip outside the viewport");
              const shot = await cdp("Page.captureScreenshot", {format: "png", captureBeyondViewport: false, fromSurface: true,
                clip: {x: clip.css.x, y: clip.css.y, width: clip.css.width, height: clip.css.height, scale: clip.scale / vp.device_scale_factor}});
              png = Buffer.from(shot.data, "base64");
              if (seg.clips.length === 1) { lastPng = png; lastKey = key; }
            }
            if (stills[name]) {
              const file = path.join(out, take.id + "-" + name + ".png");
              assert.ok(!existsSync(file));
              await writeFile(file, png, {flag: "wx"});
              receipt.outputs[name] = {file: rel(file), sha256: sha(png), bytes: png.length, frames: 1, size: clip.size, css: clip.css, scale: clip.scale, at: clip.at};
            } else {
              await encoders[name].enc.write(png);
              encoders[name].written++;
            }
          }
        }
        receipt.segments.push(segLog);
      }
      for (const [name, e] of Object.entries(encoders)) {
        assert.equal(e.written, e.n, take.id + "-" + name + " frame count");
        await e.enc.close();
        const probe = probeFrames(e.file);
        const clip = take.clips.find(c => c.name === name);
        assert.ok(+probe.nb_read_frames === e.n && probe.width === clip.size[0] && probe.height === clip.size[1] && probe.r_frame_rate === "25/1",
          take.id + "-" + name + ": encoded " + JSON.stringify(probe));
        const final = e.file.replace(/\.part\.mp4$/, ".mp4");
        assert.ok(!existsSync(final));
        await rename(e.file, final);
        const bytes = await readFile(final);
        receipt.outputs[name] = {file: rel(final), sha256: sha(bytes), bytes: bytes.length, frames: e.n, size: clip.size, css: clip.css, scale: clip.scale, at: clip.at,
          encode: ["ffmpeg", ...e.enc.args].join(" ")};
      }
      receipt.frames = {count: k, columns: ["frame", "plant_ns", "sampleIndex", "currentRow", "latestDecision", "termOut_scrollTop (scripted segments)"], log: frameLog};
      // mode "current" (default): the row becomes current inside the window; "shown": it is already past and on screen.
      receipt.expected_rows = expected.map((e, i) => ({...e, mode: e.mode || "current", row_index: rowIdx[i], current_or_past_and_shown_from_frame: seen[i],
        current_at_first_frame: firstRow >= rowIdx[i]}));
      const missing = receipt.expected_rows.filter(e => e.current_or_past_and_shown_from_frame === null || (e.mode === "current" && e.current_at_first_frame));
      receipt.guard = {pattern_sha256_utf8: sha(GUARD.source), private_patterns: PRIVATE.map(p => p.source), checked: "every frame, every clip", hits: guardHits};
      receipt.window_scroll = windowScroll;
      receipt.console_errors = (logs.filter(l => l.level === "error").length - startLogs) + (consoleErrors.length - startConsole);
      receipt.exceptions = exceptions.length - startExceptions;
      receipt.network_requests = requests.length - startRequests;
      receipt.marks = {};
      for (const m of take.marks || []) {
        await factorySeek(m.at_ns);
        await frameSettled(evaluate);
        const clip = take.clips.find(c => c.name === m.clip);
        const r = await evaluate(`(() => { const el = __film.element(${JSON.stringify(m.el)}); if (!el) return null; return __film.rect(el); })()`);
        assert.ok(r, take.id + ": no element for mark " + m.name);
        receipt.marks[m.name] = {at_ns: m.at_ns, clip: m.clip, box_px: [r.l, r.t, r.r, r.b].map((v, i) => Math.round((v - (i % 2 ? clip.css.y : clip.css.x)) * clip.scale))};
      }
      receipt.seconds_to_record = (Date.now() - t0) / 1000;
      const problems = [];
      if (missing.length) problems.push("expected rows outside the window: " + JSON.stringify(missing.map(m => m.line ?? m.act)));
      if (guardHits.length) problems.push(guardHits.length + " guard hits, first: " + JSON.stringify(guardHits[0]));
      if (receipt.console_errors || receipt.exceptions || receipt.network_requests) problems.push("console errors, exceptions or requests: " + [receipt.console_errors, receipt.exceptions, receipt.network_requests]);
      receipt.result = problems.length ? "FAIL" : "PASS";
      receipt.problems = problems;
      const json = JSON.stringify(receipt, null, 1) + "\n";
      assert.ok(Buffer.byteLength(json) < 2 * 1024 * 1024, take.id + " receipt is over 2 MiB");
      assert.ok(!/[A-Za-z]:[\\/]+users[\\/]/i.test(json) && !json.includes("file:///"), take.id + " receipt names a workstation path");
      await writeFile(path.join(out, take.id + ".json"), json, {flag: "wx"});
      console.log(receipt.result, take.id, k, "frames", Object.values(receipt.outputs).map(o => path.basename(o.file) + " " + o.size.join("x")).join(", "), receipt.seconds_to_record.toFixed(1) + " s",
        problems.join("; "));
      if (problems.length) process.exitCode = 1;

      async function factorySeek(t) {
        await evaluate(`factoryControl.seekNs(${t})`);
      }
    }
  });
} finally {
  await rm(scratch, {recursive: true, force: true});
}
