// Open every offline page in submission/ the way a judge does, on a desktop and a phone viewport, and fail on
// JavaScript exceptions, console errors, failed or missing local loads, network requests or horizontal overflow.
// This exercises browser JavaScript only. No QNX, Gazebo or Isaac code runs here.
//
//   node operator_ui/check_web_sweep.mjs <python> <chrome> [out]    run the sweep and write out/receipt.json
//   node operator_ui/check_web_sweep.mjs --check [out]              verify the saved receipt describes these pages
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {existsSync} from "node:fs";
import {mkdir, readFile, readdir, writeFile} from "node:fs/promises";
import path from "node:path";
import {fileURLToPath, pathToFileURL} from "node:url";
import {setTimeout as sleep} from "node:timers/promises";
import {withBrowser} from "./chromium.mjs";

const root = path.resolve(fileURLToPath(new URL("../", import.meta.url)));
const [first, second, third] = process.argv.slice(2);
const checking = first === "--check";
const out = path.resolve(root, (checking ? second : third) || "results/web-sweep");
const receiptPath = path.join(out, "receipt.json");
const schema = "loadwise-web-sweep/1";
const submission = path.join(root, "submission");
const sha = bytes => createHash("sha256").update(bytes).digest("hex");
const profiles = {desktop: {width: 1280, height: 900, mobile: false}, phone: {width: 390, height: 844, mobile: true}};
// Judge-path addresses that select a state on load, in addition to every page's plain address.
const ROUTES = ["Fleet-Orders.html?tour=1", "Fleet-Orders.html?rack=F-N2-L3-B5", "QNX-Coverage.html#dispatch",
  "Twin-Mobile-Pick.html?case=offset", "Pallet-Rack.html?carton=F-N2-L3-B5&view=carry", "LoadWise-Rover.html#qnx-results",
  "Factory-Control.html#incident", "Shift-Review.html?view=route-check", "Shift-Review.html?example=operator-stop"];

async function currentPages() {
  const names = (await readdir(submission)).filter(name => name.endsWith(".html")).sort();
  const pages = {};
  for (const name of names) {
    const bytes = await readFile(path.join(submission, name));
    pages[name] = {bytes: bytes.length, sha256: sha(bytes)};
  }
  return pages;
}

function failuresOf(view) {
  const list = [];
  if (!view.loaded) list.push("no load event");
  if (view.exceptions.length) list.push(view.exceptions.length + " JavaScript exception(s)");
  if (view.console_errors.length) list.push(view.console_errors.length + " console error(s)");
  if (view.local_failures.length) list.push(view.local_failures.length + " failed local load(s)");
  if (view.missing_local_targets.length) list.push(view.missing_local_targets.length + " missing local target(s)");
  if (view.network_requests.length) list.push(view.network_requests.length + " network request(s)");
  if (view.horizontal_overflow_px > 0) list.push("horizontal overflow of " + view.horizontal_overflow_px + " px");
  if (!view.visible_content) list.push("no visible content");
  if (view.dialogs.length) list.push(view.dialogs.length + " dialog(s)");
  return list;
}

async function verify(receipt) {
  assert.equal(receipt.schema, schema);
  assert.deepEqual(Object.keys(receipt.viewports), Object.keys(profiles));
  const pages = await currentPages();
  assert.deepEqual(Object.keys(receipt.pages), Object.keys(pages), "The sweep must cover exactly the pages in submission/");
  for (const [name, page] of Object.entries(pages)) {
    assert.equal(receipt.pages[name].sha256, page.sha256, name + " changed after the sweep: rerun operator_ui/check_web_sweep.mjs");
    assert.equal(receipt.pages[name].bytes, page.bytes, name);
  }
  assert.deepEqual(receipt.routes.map(route => route.address), ROUTES);
  let loads = 0;
  for (const entry of [...Object.values(receipt.pages), ...receipt.routes]) {
    assert.deepEqual(Object.keys(entry.views), Object.keys(profiles));
    for (const view of Object.values(entry.views)) {
      assert.deepEqual(failuresOf(view), [], entry.address || "page");
      loads++;
    }
  }
  assert.equal(receipt.totals.loads, loads);
  assert.deepEqual(receipt.failures, []);
  return loads;
}

if (checking) {
  const loads = await verify(JSON.parse(await readFile(receiptPath, "utf8")));
  console.log("PASS saved web sweep: " + loads + " offline loads of the current submission pages without errors, failed loads or overflow");
  process.exit(0);
}

const [python, chrome] = [first, second];
assert.ok(python && chrome, "Usage: node operator_ui/check_web_sweep.mjs <python> <chrome> [out], or --check [out]");
const pages = await currentPages();
// WEB_SWEEP_ONLY limits a development run to matching pages. Such a partial receipt fails --check by design.
const only = process.env.WEB_SWEEP_ONLY ? new RegExp(process.env.WEB_SWEEP_ONLY) : null;
const receipt = {schema, scope: "Offline browser sweep of every submission page over file:// with http, https, ws and wss blocked. " +
  "It exercises browser JavaScript and layout only: no QNX, Gazebo or Isaac code runs, and nothing here measures a vehicle.",
  started_utc: new Date().toISOString(), viewports: profiles, settle: "load event, then at least 2.5 s (desktop) or 2 s (phone) and 1.5 s without " +
  "network activity, at most 8 s", pages: {}, routes: [], totals: {}, failures: []};

const OBSERVE = `(() => {
  const before = scrollX;
  scrollTo(100000, scrollY);
  const shifted = scrollX;
  scrollTo(before, scrollY);
  const de = document.documentElement;
  const targets = [];
  const walk = doc => {
    for (const el of doc.querySelectorAll("[src],[href],[poster]")) for (const name of ["src", "href", "poster"]) {
      const value = el.getAttribute(name);
      if (!value) continue;
      try { targets.push({tag: el.tagName.toLowerCase(), attr: name, url: new URL(value, doc.baseURI).href}); } catch {}
    }
    for (const frame of doc.querySelectorAll("iframe")) { try { if (frame.contentDocument) walk(frame.contentDocument); } catch {} }
  };
  walk(document);
  const shown = el => { const r = el.getBoundingClientRect(), s = getComputedStyle(el); return r.width > 2 && r.height > 2 && s.visibility !== "hidden" && s.display !== "none"; };
  const text = (document.body?.innerText || "").trim().length;
  const media = [...document.querySelectorAll("canvas,img,video,iframe,svg")].some(shown);
  return {title: document.title, horizontal_overflow_px: Math.max(0, Math.round(shifted), de.scrollWidth - innerWidth > 1 ? de.scrollWidth - innerWidth : 0),
    scroll_width: de.scrollWidth, inner_width: innerWidth, visible_content: text > 0 || media, targets};
})()`;

await mkdir(out, {recursive: true});
await withBrowser(python, chrome, async ({cdp, evaluate, info, onEvent}) => {
  receipt.browser = info.product;
  let current = null, lastNetwork = Date.now();
  const requests = new Map();
  onEvent("Runtime.exceptionThrown", ({exceptionDetails: d}) => current?.exceptions.push(((d.exception?.description || d.text) + "").split("\n")[0].slice(0, 240)));
  onEvent("Runtime.consoleAPICalled", ({type, args}) => {
    if (!current) return;
    const text = (args || []).map(a => a.value !== undefined ? String(a.value) : a.description || "").join(" ").slice(0, 240);
    if (type === "error" || type === "assert") current.console_errors.push(text);
    else if (type === "warning") current.warnings.add(text);
  });
  onEvent("Log.entryAdded", ({entry}) => {
    if (!current) return;
    const text = (entry.source + ": " + entry.text).slice(0, 240);
    if (entry.level === "error") current.console_errors.push(text);
    else if (entry.level === "warning") current.warnings.add(text);
  });
  onEvent("Network.requestWillBeSent", ({requestId, request}) => {
    lastNetwork = Date.now();
    requests.set(requestId, request.url);
    if (current && /^(https?|wss?):/.test(request.url)) current.network_requests.push(request.url.slice(0, 200));
  });
  onEvent("Network.loadingFinished", () => { lastNetwork = Date.now(); });
  onEvent("Network.loadingFailed", ({requestId, errorText, canceled}) => {
    lastNetwork = Date.now();
    const url = requests.get(requestId) || "";
    if (!current || /^(https?|wss?):/.test(url)) return;
    // Chrome cancels a media request when an element changes its source. A cancelled read of a file that exists is not a failure.
    const file = url.startsWith("file:") ? fileURLToPath(url.split(/[?#]/)[0]) : null;
    if (canceled && file && existsSync(file)) { current.cancelled_local_reads++; return; }
    current.local_failures.push({url: url.startsWith("data:") ? url.slice(0, 32) + "…" : path.relative(root, file || url), error: errorText});
  });
  onEvent("Page.loadEventFired", () => { if (current && !current.loaded_at) current.loaded_at = Date.now(); });
  onEvent("Page.javascriptDialogOpening", ({type, message}) => {
    current?.dialogs.push(type + ": " + String(message).slice(0, 120));
    cdp("Page.handleJavaScriptDialog", {accept: false}).catch(() => {});
  });
  await cdp("Log.enable");
  await cdp("Network.enable");
  await cdp("Network.setBlockedURLs", {urls: ["http://*", "https://*", "ws://*", "wss://*"]});
  receipt.webgl_renderer = await evaluate(`(() => { const g = document.createElement("canvas").getContext("webgl2");
    const e = g && g.getExtension("WEBGL_debug_renderer_info"); return g ? (e ? g.getParameter(e.UNMASKED_RENDERER_WEBGL) : g.getParameter(g.RENDERER)) : null; })()`);

  async function visit(address, name) {
    const {width, height, mobile} = profiles[name];
    await cdp("Emulation.setDeviceMetricsOverride", {width, height, deviceScaleFactor: 1, mobile});
    await cdp("Emulation.setTouchEmulationEnabled", {enabled: mobile, maxTouchPoints: mobile ? 5 : 1});
    current = null;
    await cdp("Page.navigate", {url: "about:blank"});
    await sleep(300);
    const file = address.split(/[?#]/)[0];
    const view = current = {exceptions: [], console_errors: [], warnings: new Set(), local_failures: [], cancelled_local_reads: 0,
      network_requests: [], dialogs: [], loaded_at: 0};
    const start = Date.now();
    await cdp("Page.navigate", {url: pathToFileURL(path.join(submission, file)).href + address.slice(file.length)});
    while (!view.loaded_at && Date.now() - start < 30000) await sleep(100);
    const settle = Date.now(), least = mobile ? 2000 : 2500;
    while (Date.now() - settle < 8000 && (Date.now() - settle < least || Date.now() - lastNetwork < 1500)) await sleep(100);
    const seen = await evaluate(OBSERVE);
    current = null;
    const missing = [...new Set(seen.targets.filter(t => t.url.startsWith("file:")).map(t => fileURLToPath(t.url.split(/[?#]/)[0])))]
      .filter(file => !existsSync(file)).map(file => path.relative(root, file).replaceAll("\\", "/"));
    const result = {loaded: Boolean(view.loaded_at), load_ms: view.loaded_at ? view.loaded_at - start : null, title: seen.title,
      exceptions: view.exceptions, console_errors: view.console_errors, local_failures: view.local_failures,
      cancelled_local_reads: view.cancelled_local_reads, missing_local_targets: missing, network_requests: view.network_requests,
      horizontal_overflow_px: seen.horizontal_overflow_px, scroll_width: seen.scroll_width, inner_width: seen.inner_width,
      visible_content: seen.visible_content, dialogs: view.dialogs, local_targets_checked: seen.targets.filter(t => t.url.startsWith("file:")).length,
      warnings: [...view.warnings].sort()};
    const failed = failuresOf(result);
    if (failed.length) receipt.failures.push({address, viewport: name, failures: failed});
    console.log(address.padEnd(44), name.padEnd(8), String(result.load_ms).padStart(6) + " ms", failed.length ? "FAIL " + failed.join("; ") : "ok");
    return result;
  }
  for (const [name, page] of Object.entries(pages)) {
    if (only && !only.test(name)) continue;
    receipt.pages[name] = {...page, views: {}};
    for (const profile of Object.keys(profiles)) receipt.pages[name].views[profile] = await visit(name, profile);
  }
  for (const address of ROUTES) {
    if (only && !only.test(address)) continue;
    const route = {address, views: {}};
    for (const profile of Object.keys(profiles)) route.views[profile] = await visit(address, profile);
    receipt.routes.push(route);
  }
});
const views = [...Object.values(receipt.pages), ...receipt.routes].flatMap(entry => Object.values(entry.views));
receipt.totals = {pages: Object.keys(receipt.pages).length, routes: receipt.routes.length, loads: views.length,
  html_bytes: Object.values(receipt.pages).reduce((sum, page) => sum + page.bytes, 0),
  largest_page: Object.entries(receipt.pages).map(([file, page]) => ({file, bytes: page.bytes})).sort((a, b) => b.bytes - a.bytes)[0],
  exceptions: views.reduce((n, v) => n + v.exceptions.length, 0), console_errors: views.reduce((n, v) => n + v.console_errors.length, 0),
  local_failures: views.reduce((n, v) => n + v.local_failures.length + v.missing_local_targets.length, 0),
  network_requests: views.reduce((n, v) => n + v.network_requests.length, 0),
  overflowing_views: views.filter(v => v.horizontal_overflow_px > 0).length, local_targets_checked: views.reduce((n, v) => n + v.local_targets_checked, 0)};
receipt.finished_utc = new Date().toISOString();
await writeFile(receiptPath, JSON.stringify(receipt, null, 1) + "\n");
console.log(JSON.stringify(receipt.totals));
if (receipt.failures.length) {
  console.error(JSON.stringify(receipt.failures, null, 1));
  process.exit(1);
}
if (only) {
  console.log("PARTIAL sweep of " + views.length + " loads without failures. Run without WEB_SWEEP_ONLY for a receipt.");
  process.exit(0);
}
await verify(receipt);
console.log("PASS " + views.length + " offline loads of " + receipt.totals.pages + " pages and " + receipt.routes.length + " judge addresses");
