// Check a demonstration terminal page (operator_ui/export_lwfc_demo_terminal.py) in Chrome against its session folder
// (results/lwfc/demo/<session>/ from runtime/lwfc/demo_terminal.py). DEMONSTRATION, NOT REGISTERED.
//
// The expected values come from the session folder itself, read here independently of the exporter. The files are
// checked against SHA256SUMS, session.jsonl is parsed line by line, and the header is derived from receipt.json. The
// page must have been made from exactly this session.jsonl and receipt.json (their digests are in the page).
//
// At a set of host times (both edges of the first, middle and last records, every step start, before the first record,
// after the last, and 16 fixed pseudo-random points), window.demoTerminal.seekNs(n) must show exactly the records
// whose host_ns <= n, in order, with stream and text equal byte for byte, and hide every other row. The newest shown row
// must be in view, the ruler must read the clamped host time, and the header must equal the one the receipt implies.
// Seeking the same time again must give the same rows. This is checked at the film size, 1920x1080 at device scale 1,
// and at the capture size, 1536x864 at device scale 1.25. Any horizontal overflow, console error, exception or network
// request (http, https, ws and wss are blocked) fails the check. It exercises browser JavaScript and layout only;
// nothing runs on QNX here.
//
//   node operator_ui/check_lwfc_demo_terminal.mjs <chrome> <page.html> <session folder>
//        run the check and write <page>.check.json beside the page (an existing receipt is refused)
//   node operator_ui/check_lwfc_demo_terminal.mjs --check <page.html> <session folder>
//        verify the saved receipt against the page and the session, without a browser
import assert from "node:assert/strict";
import {spawn} from "node:child_process";
import {createHash} from "node:crypto";
import {once} from "node:events";
import {existsSync} from "node:fs";
import {mkdtemp, readFile, rm, writeFile} from "node:fs/promises";
import {tmpdir} from "node:os";
import path from "node:path";
import {fileURLToPath, pathToFileURL} from "node:url";
import {setTimeout as sleep} from "node:timers/promises";
import {until} from "./chromium.mjs";

const SCHEMA = "loadwise-lwfc-demo-terminal-browser/1";
const PURPOSE = "demonstration session, not registered";
const STREAMS = new Set(["note", "cmd", "out", "super", "exit"]);
const VIEWS = {film: {width: 1920, height: 1080, deviceScaleFactor: 1}, capture: {width: 1536, height: 864, deviceScaleFactor: 1.25}};
const root = path.resolve(fileURLToPath(new URL("../", import.meta.url)));
const sha = bytes => createHash("sha256").update(bytes).digest("hex");
const posix = p => p.split(path.sep).join("/");
// A path for the receipt: relative to the checkout, else only the name (never a workstation path).
const where = p => { const r = path.relative(root, path.resolve(p)); return r && !r.startsWith("..") && !path.isAbsolute(r) ? posix(r) : path.basename(p); };

// ---- the session folder, read independently of the exporter -----------------------------------------------------
async function session(folder) {
  const sums = {};
  for (const line of (await readFile(path.join(folder, "SHA256SUMS"), "utf8")).split("\n").filter(Boolean)) {
    const m = /^([0-9a-f]{64}) {2}([A-Za-z0-9_.-]+)$/.exec(line);
    assert.ok(m, "SHA256SUMS: malformed line");
    sums[m[2]] = m[1];
  }
  for (const name of ["session.jsonl", "receipt.json"]) assert.ok(sums[name], "SHA256SUMS does not list " + name);
  const bytes = {};
  for (const [name, digest] of Object.entries(sums)) {
    bytes[name] = await readFile(path.join(folder, name));
    assert.equal(sha(bytes[name]), digest, name + " differs from SHA256SUMS");
  }
  const receipt = JSON.parse(bytes["receipt.json"].toString("utf8"));
  assert.equal(receipt.schema, "loadwise-lwfc-demo/1");
  assert.equal(receipt.purpose, PURPOSE);
  let last = 0;
  const records = bytes["session.jsonl"].toString("utf8").split("\n").filter(l => l.length).map((line, k) => {
    const r = JSON.parse(line);
    assert.deepEqual(Object.keys(r), ["host_ns", "stream", "text", "exit"], "session.jsonl line " + (k + 1));
    assert.ok(Number.isSafeInteger(r.host_ns) && r.host_ns >= last && STREAMS.has(r.stream) && typeof r.text === "string" &&
      (r.exit === null || Number.isInteger(r.exit)), "session.jsonl line " + (k + 1) + " is malformed or out of order");
    last = r.host_ns;
    return r;
  });
  assert.ok(records.length > 0, "session.jsonl is empty");
  return {receipt, records, sums, endNs: records[records.length - 1].host_ns};
}

function headerFor(receipt) {
  const date = String(receipt.started_utc || "").slice(0, 10) || "unknown date";
  const id = receipt.guest?.identity || {};
  const place = receipt.stand_in ? "HOST STAND-IN, NOT QNX"
    : id.system === "QNX" && /^8\.0(\..*)?$/.test(String(id.release || "")) ? "QNX 8.0 guest" : "QNX guest (identity not confirmed)";
  let text = place + " · demonstration session " + receipt.session + " · recorded " + date + " · not registered";
  if (receipt.status !== "completed") text += " · session " + String(receipt.status).replaceAll("_", " ");
  return text;
}

function seekPoints(s) {
  const t = new Set([-1, 0, s.endNs, s.endNs + 1e9]);
  const times = [...new Set(s.records.map(r => r.host_ns))];
  for (const k of [0, 1, 2, Math.floor(times.length / 4), Math.floor(times.length / 2), Math.floor(3 * times.length / 4), times.length - 2, times.length - 1])
    if (k >= 0 && k < times.length) { t.add(times[k]); t.add(times[k] - 1); }
  for (const step of s.receipt.steps || []) if (Number.isSafeInteger(step.started_ns)) t.add(step.started_ns);
  let seed = 2026;
  for (let k = 0; k < 16; k++) { seed = (seed * 1103515245 + 12345) % 2147483648; t.add(Math.floor(seed / 2147483648 * s.endNs)); }
  return [...t].sort((a, b) => a - b);
}

const expectedAt = (s, n) => s.records.filter(r => r.host_ns <= n).map(r => [r.host_ns, r.stream, r.text]);
const digestRows = rows => sha(Buffer.from(JSON.stringify(rows), "utf8"));
const clampText = (s, n) => "host " + (Math.min(Math.max(n, 0), s.endNs) / 1e9).toFixed(3) + " s of " + (s.endNs / 1e9).toFixed(3) + " s · ";

function pageData(html) {
  const m = /<script id="sessionData" type="application\/json">([\s\S]*?)<\/script>/.exec(html);
  assert.ok(m, "the page has no sessionData block");
  return JSON.parse(m[1]);
}

// ---- verify a saved receipt (no browser) ------------------------------------------------------------------------
function verify(saved, pageBytes, s) {
  assert.equal(saved.schema, SCHEMA);
  assert.equal(saved.page.sha256, sha(pageBytes), "the page changed after the check");
  assert.equal(saved.session.session_jsonl_sha256, s.sums["session.jsonl"], "session.jsonl changed after the check");
  assert.equal(saved.session.receipt_sha256, s.sums["receipt.json"], "receipt.json changed after the check");
  assert.equal(saved.session.records, s.records.length);
  assert.deepEqual(saved.seek_points_ns, seekPoints(s));
  assert.deepEqual(Object.keys(saved.views), Object.keys(VIEWS));
  for (const [name, view] of Object.entries(saved.views)) {
    assert.equal(view.seeks.length, saved.seek_points_ns.length, name);
    view.seeks.forEach((x, k) => {
      const want = expectedAt(s, saved.seek_points_ns[k]);
      assert.equal(x.ns, saved.seek_points_ns[k], name);
      assert.equal(x.shown, want.length, name + " rows shown at " + x.ns);
      assert.equal(x.rows_sha256, digestRows(want), name + " rows at " + x.ns);
    });
    for (const key of ["console_errors", "exceptions", "network_requests"]) assert.deepEqual(view[key], [], name + " " + key);
    assert.equal(view.max_overflow_px, 0, name + " overflow");
  }
  assert.deepEqual(saved.failures, []);
  assert.equal(saved.verdict, "PASS");
}

// ---- Chrome over the DevTools protocol --------------------------------------------------------------------------
async function withChrome(chrome, visit) {
  const profile = await mkdtemp(path.join(tmpdir(), "lwfc-demo-terminal-"));
  let browser, socket;
  try {
    browser = spawn(chrome, ["--headless=new", "--remote-debugging-port=0", "--no-first-run", "--no-default-browser-check",
      "--disable-extensions", "--disable-background-networking", "--disable-sync", "--hide-scrollbars",
      "--user-data-dir=" + profile, "about:blank"], {windowsHide: true, stdio: "ignore"});
    const port = await until(async () => {
      try { return (await readFile(path.join(profile, "DevToolsActivePort"), "utf8")).split(/\r?\n/)[0]; } catch { return null; }
    }, "the Chrome debugging port", 30000);
    const loopback = [127, 0, 0, 1].join(".");  // the interface Chrome's debugging endpoint listens on
    const targets = await (await fetch("http://" + loopback + ":" + port + "/json/list")).json();
    socket = new WebSocket(targets.find(t => t.type === "page").webSocketDebuggerUrl);
    await once(socket, "open");
    let id = 0;
    const callbacks = new Map(), listeners = new Map();
    socket.addEventListener("message", event => {
      const msg = JSON.parse(event.data);
      const cb = callbacks.get(msg.id);
      if (cb) { callbacks.delete(msg.id); msg.error ? cb.reject(Error(msg.error.message)) : cb.resolve(msg.result); }
      for (const fn of listeners.get(msg.method) || []) fn(msg.params);
    });
    const on = (method, fn) => { if (!listeners.has(method)) listeners.set(method, []); listeners.get(method).push(fn); };
    const cdp = (method, params = {}) => new Promise((resolve, reject) => {
      const messageId = ++id;
      callbacks.set(messageId, {resolve, reject});
      socket.send(JSON.stringify({id: messageId, method, params}));
    });
    const evaluate = async expression => {
      const {result, exceptionDetails} = await cdp("Runtime.evaluate", {expression, returnByValue: true, awaitPromise: true});
      if (exceptionDetails) throw Error(result?.description || exceptionDetails.text);
      return result.value;
    };
    const info = await cdp("Browser.getVersion");
    await visit({cdp, evaluate, on, info});
    await Promise.race([cdp("Browser.close"), once(socket, "close"), sleep(5000)]);
  } finally {
    socket?.close();
    browser?.kill();
    if (path.dirname(profile) === path.resolve(tmpdir()) && path.basename(profile).startsWith("lwfc-demo-terminal-"))
      await rm(profile, {recursive: true, force: true, maxRetries: 10, retryDelay: 100}).catch(() => {});
  }
}

const READ = `(() => {
  const dt = window.demoTerminal, term = document.getElementById("term");
  const rows = [...document.querySelectorAll("#lines > .l")];
  const shown = rows.filter(r => !r.hidden);
  const last = shown[shown.length - 1];
  const tr = term.getBoundingClientRect(), lr = last ? last.getBoundingClientRect() : null;
  return {now: dt.now, apiShown: dt.shown, alias: window.lwfcTerminal === dt, count: rows.length,
    rows: shown.map(r => [Number(r.dataset.ns), r.dataset.stream, r.querySelector(".t").textContent]),
    hiddenDisplayed: rows.filter(r => r.hidden && getComputedStyle(r).display !== "none").length,
    shownNotDisplayed: shown.filter(r => getComputedStyle(r).display === "none").length,
    lastInView: !last || (lr.bottom <= tr.bottom + 1 && lr.top >= tr.top - 1),
    head: document.getElementById("headText").textContent, ruler: document.getElementById("rulerText").textContent,
    overflow: Math.max(0, document.documentElement.scrollWidth - innerWidth, term.scrollWidth - term.clientWidth,
      ...[...document.querySelectorAll("header, footer, #headText, #rulerText")].map(e => e.scrollWidth - e.clientWidth))};
})()`;

// ---- main -------------------------------------------------------------------------------------------------------
const args = process.argv.slice(2);
const checking = args[0] === "--check";
const [chrome, pageArg, folderArg] = checking ? [null, args[1], args[2]] : args;
assert.ok(pageArg && folderArg && (checking || chrome),
  "usage: node operator_ui/check_lwfc_demo_terminal.mjs <chrome> <page.html> <session folder> | --check <page.html> <session folder>");
const pagePath = path.resolve(pageArg), folder = path.resolve(folderArg);
const receiptPath = pagePath.replace(/\.html?$/i, "") + ".check.json";
const pageBytes = await readFile(pagePath);
const s = await session(folder);
const embedded = pageData(pageBytes.toString("utf8"));

if (checking) {
  verify(JSON.parse(await readFile(receiptPath, "utf8")), pageBytes, s);
  console.log("PASS saved check of " + where(pagePath) + ": session " + s.receipt.session + ", " + s.records.length + " records");
  process.exit(0);
}
assert.ok(!existsSync(receiptPath), where(receiptPath) + " exists; a new check takes a new page name");

const points = seekPoints(s);
const receipt = {schema: SCHEMA, purpose: PURPOSE,
  scope: "Offline browser check of a demonstration terminal page over file:// with http, https, ws and wss blocked. Expected rows " +
    "come from the session folder, read independently of the exporter. It exercises browser JavaScript and layout only; nothing runs on QNX here.",
  started_utc: new Date().toISOString(), finished_utc: null, verdict: null,
  page: {path: where(pagePath), bytes: pageBytes.length, sha256: sha(pageBytes)},
  session: {id: s.receipt.session, folder: where(folder), stand_in: Boolean(s.receipt.stand_in), status: s.receipt.status,
    session_jsonl_sha256: s.sums["session.jsonl"], receipt_sha256: s.sums["receipt.json"], records: s.records.length, end_ns: s.endNs},
  header_expected: headerFor(s.receipt), seek_points_ns: points, views: {}, failures: []};
const fail = (view, what) => { receipt.failures.push(view + ": " + what); console.error("FAIL", view, what); };
if (embedded.session_jsonl_sha256 !== s.sums["session.jsonl"] || embedded.receipt_sha256 !== s.sums["receipt.json"])
  fail("page", "the page was not made from this session folder");
if (embedded.session !== s.receipt.session) fail("page", "the page names session " + embedded.session);

await withChrome(chrome, async ({cdp, evaluate, on, info}) => {
  receipt.browser = info.product;
  let current = null;
  on("Runtime.exceptionThrown", ({exceptionDetails: d}) => current?.exceptions.push(String(d.exception?.description || d.text).split("\n")[0].slice(0, 240)));
  on("Runtime.consoleAPICalled", ({type, args: a}) => { if (current && (type === "error" || type === "assert")) current.console_errors.push(a.map(x => x.value ?? x.description).join(" ").slice(0, 240)); });
  on("Log.entryAdded", ({entry}) => { if (current && entry.level === "error") current.console_errors.push((entry.source + ": " + entry.text).slice(0, 240)); });
  on("Network.requestWillBeSent", ({request}) => { if (current && /^(https?|wss?):/.test(request.url)) current.network_requests.push(request.url.slice(0, 200)); });
  await cdp("Runtime.enable");
  await cdp("Page.enable");
  await cdp("Log.enable");
  await cdp("Network.enable");
  await cdp("Network.setBlockedURLs", {urls: ["http://*", "https://*", "ws://*", "wss://*"]});
  const url = pathToFileURL(pagePath).href;
  for (const [name, vp] of Object.entries(VIEWS)) {
    const view = current = {viewport: vp, console_errors: [], exceptions: [], network_requests: [], max_overflow_px: 0, seeks: [], rows_compared: 0};
    receipt.views[name] = view;
    await cdp("Emulation.setDeviceMetricsOverride", {...vp, mobile: false});
    const open = async hash => {
      await cdp("Page.navigate", {url: "about:blank"});
      await sleep(100);
      await cdp("Page.navigate", {url: url + hash});
      await until(() => evaluate("Boolean(window.demoTerminal) && document.readyState === 'complete'"), "the page", 30000);
      await sleep(200);
    };
    // Opened without a time, the page shows the whole session; with #ns=<n> it shows the records up to n.
    await open("");
    let got = await evaluate(READ);
    if (got.count !== s.records.length || digestRows(got.rows) !== digestRows(expectedAt(s, s.endNs))) fail(name, "the page does not open on the whole session");
    if (!got.alias) fail(name, "window.lwfcTerminal is not window.demoTerminal");
    if (got.head !== receipt.header_expected) fail(name, "header reads " + JSON.stringify(got.head));
    const deep = points[Math.floor(points.length / 2)];
    await open("#ns=" + deep);
    got = await evaluate(READ);
    if (got.now !== deep || digestRows(got.rows) !== digestRows(expectedAt(s, deep))) fail(name, "the #ns=" + deep + " link");
    const first = [];
    for (const n of points) {
      await evaluate("window.demoTerminal.seekNs(" + n + ")");
      got = await evaluate(READ);
      const want = expectedAt(s, n), problems = [];
      if (got.now !== n || got.apiShown !== want.length) problems.push("now/shown");
      if (got.rows.length !== want.length) problems.push("shown " + got.rows.length + " rows, expected " + want.length);
      else if (digestRows(got.rows) !== digestRows(want)) {
        const k = want.findIndex((w, i) => JSON.stringify(w) !== JSON.stringify(got.rows[i]));
        problems.push("row " + k + " differs: " + JSON.stringify(got.rows[k]).slice(0, 160));
      }
      if (got.hiddenDisplayed || got.shownNotDisplayed) problems.push("rows displayed against their state");
      if (!got.lastInView) problems.push("the newest row is not in view");
      if (!got.ruler.startsWith(clampText(s, n))) problems.push("ruler reads " + JSON.stringify(got.ruler.slice(0, 60)));
      if (got.head !== receipt.header_expected) problems.push("header");
      view.max_overflow_px = Math.max(view.max_overflow_px, got.overflow);
      if (problems.length) fail(name, "seekNs(" + n + "): " + problems.join(", "));
      view.rows_compared += got.rows.length;
      view.seeks.push({ns: n, shown: got.rows.length, rows_sha256: digestRows(got.rows)});
      if (first.length < 3) first.push([n, digestRows(got.rows)]);
    }
    // Determinism: the same time again, after others, gives the same rows.
    for (const [n, digest] of first) {
      await evaluate("window.demoTerminal.seekNs(" + s.endNs + ")");
      await evaluate("window.demoTerminal.seekNs(" + n + ")");
      if (digestRows((await evaluate(READ)).rows) !== digest) fail(name, "seekNs(" + n + ") is not repeatable");
    }
    current = null;
    console.log(name.padEnd(8), view.seeks.length + " seek points, " + view.rows_compared + " rows compared; " + view.console_errors.length +
      " console errors, " + view.exceptions.length + " exceptions, " + view.network_requests.length + " requests, overflow " + view.max_overflow_px + " px");
  }
});
for (const [name, view] of Object.entries(receipt.views)) {
  for (const key of ["console_errors", "exceptions", "network_requests"]) if (view[key].length) fail(name, key + ": " + JSON.stringify(view[key]));
  if (view.max_overflow_px > 0) fail(name, "horizontal overflow " + view.max_overflow_px + " px");
}
receipt.verdict = receipt.failures.length ? "FAIL" : "PASS";
receipt.finished_utc = new Date().toISOString();
await writeFile(receiptPath, JSON.stringify(receipt, null, 1) + "\n", {flag: "wx"});
if (receipt.failures.length) {
  console.error(receipt.failures.length + " failure(s); receipt written to " + where(receiptPath));
  process.exit(1);
}
verify(receipt, pageBytes, s);
console.log("PASS " + where(pagePath) + ": " + points.length + " seek points at film and capture size match session " + s.receipt.session +
  " (" + s.records.length + " records); receipt " + where(receiptPath));
