// Open submission/Factory-Control.html offline in Chrome at a desktop and a phone size and check that what it shows
// equals the run's raw records: every decision row against the traffic journal and the lwfc_super lines (verbatim text,
// guest ms, process and pid, host placement), and at sampled plant times the five vehicle poses and permits, the cell
// states, the current decision, the ESTOP state and the guest terminal against plant.ndjson.gz, super.ndjson, the
// snapshots, slog2info.txt and pidin-info.txt. It also drives the transport controls (the incident buttons land on the
// first QNX-side decision after each host action, recomputed here), opens the #t= and #incident deep links, presses
// keys on a summary, a tab, the terminal and the page itself, compares each linked source with the digest the run
// recorded for it and checks the group claim the Source section makes for it (programs and headers: the build receipt;
// host scripts: run.json; plan.json: the registration check.json confirms; anything else: this tree), and fails on
// console errors, exceptions, network requests, missing local links or horizontal overflow.
//
// The expected values are derived here from the run folder's raw files, independently of the exporter: journal records
// are parsed and their checksums verified, observations are matched to journal inputs by content, in order, per vehicle
// (as runtime/lwfc/check_lwfc.py wire_vs_journal does), and placements are recomputed from frames.ndjson.gz.
// This exercises browser JavaScript and layout only; no QNX code runs here.
//
//   node operator_ui/check_factory_control.mjs <python> <chrome> [out]   run the check and write out/factory-control.json
//   node operator_ui/check_factory_control.mjs --check [out]             verify the saved receipt against the page and the run
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {existsSync} from "node:fs";
import {mkdir, readdir, readFile, writeFile} from "node:fs/promises";
import path from "node:path";
import {fileURLToPath, pathToFileURL} from "node:url";
import {setTimeout as sleep} from "node:timers/promises";
import {gunzipSync} from "node:zlib";
import {until, withBrowser} from "./chromium.mjs";

const root = path.resolve(fileURLToPath(new URL("../", import.meta.url)));
const [first, second, third] = process.argv.slice(2);
const checking = first === "--check";
const out = path.resolve(root, (checking ? second : third) || "results/lwfc/web");
const receiptPath = path.join(out, "factory-control.json");
const schema = "loadwise-factory-control-browser/1";
const pagePath = "submission/Factory-Control.html";
const profiles = {desktop: {width: 1440, height: 900, mobile: false}, phone: {width: 390, height: 844, mobile: true}};
const sha = bytes => createHash("sha256").update(bytes).digest("hex");
const posix = p => p.split(path.sep).join("/");

// ---- the run's raw files ----------------------------------------------------------------------------------------
function fnv1a(text) {
  let h = 0x811c9dc5;
  for (const byte of Buffer.from(text, "ascii")) h = Math.imul(h ^ byte, 16777619) >>> 0;
  return h.toString(16).padStart(8, "0");
}
const lines = buffer => buffer.toString("utf8").split("\n").filter(l => l.trim());
const ndjson = buffer => lines(buffer).map(l => JSON.parse(l));
const detail = text => Object.fromEntries(String(text).split(",").filter(p => p.includes("=")).map(p => [p.slice(0, p.indexOf("=")), p.slice(p.indexOf("=") + 1)]));

async function pageRun() {
  const bytes = await readFile(path.join(root, pagePath)), html = bytes.toString("utf8");
  const m = /<script id="runData" type="application\/json">([\s\S]*?)<\/script>/.exec(html);
  assert.ok(m, "the page has no runData block");
  const folder = JSON.parse(m[1]).run.folder;
  assert.match(folder, /^results\/lwfc\//, "the page must replay a run folder under results/lwfc/");
  return {html, bytes, folder};
}

async function expectations(folder) {
  const dir = path.join(root, folder);
  const run = JSON.parse(await readFile(path.join(dir, "run.json"), "utf8"));
  assert.equal(run.mode, "qnx-guest");
  assert.equal(run.controller.identity.system, "QNX");
  const files = {};
  for (const [name, digest] of Object.entries(run.files_sha256)) {
    const bytes = await readFile(path.join(dir, name));
    assert.equal(sha(bytes), digest, name + " differs from run.json");
    files[name] = bytes;
  }
  const runId = run.run_id;
  // Plant samples, every 100 ms per vehicle and cell.
  const plant = ndjson(gunzipSync(files["plant.ndjson.gz"]));
  const veh = {}, cell = {}, events = [];
  for (const r of plant) {
    if (r.kind === "veh") (veh[r.id] ||= [])[r.t / 100] = r;
    else if (r.kind === "cell") (cell[r.id] ||= [])[r.t / 100] = r;
    else if (r.kind === "event") events.push(r);
  }
  const n = veh.CV1.length;
  for (const list of [...Object.values(veh), ...Object.values(cell)]) {
    assert.equal(list.length, n);
    list.forEach((r, i) => assert.equal(r.t, i * 100));
  }
  // Journal records with their checksums.
  const journalName = Object.keys(files).find(f => /^controller\/guest\/.+\.journal\.gz$/.test(f));
  const journal = lines(gunzipSync(files[journalName])).map((line, i) => {
    const star = line.lastIndexOf(" *");
    assert.equal(line.slice(star + 2), fnv1a(line.slice(0, star)), "journal line " + (i + 1) + " checksum");
    const t = line.slice(0, star).split(" ");
    assert.equal(t[0], "LWJ1");
    return {line, i, ms: Number(t[2]), cls: t[3], type: t[4], f: t.slice(5)};
  });
  let inc = 0;
  for (const r of journal) { if (r.cls === "W" && r.type === "BOOT") inc = Number(r.f[0]); r.inc = inc; }
  // lwfc_super lines.
  const superRaw = ndjson(files["controller/super.ndjson"]);
  const supers = superRaw.map((r, n) => ({n, ns: r.ns, line: r.line, t: r.line.split(" ")}))
    .filter(r => r.t.length === 7 && r.t[0] === "LWFC1" && /^\d+$/.test(r.t[2]) && /^\d+$/.test(r.t[5]));
  const trafficPid = {};
  for (const r of supers) if (r.t[4] === "lwfc_traffic" && r.t[3] === "READY") trafficPid[detail(r.t[6]).incarnation] = Number(r.t[5]);
  // Observations: the first transmission of each VOBS sequence, and the first VCMD reply to it.
  const sent = new Map(), reply = new Map();
  for (const r of ndjson(gunzipSync(files["frames.ndjson.gz"]))) {
    const t = r.f.split(" ");
    if (r.ch !== "main" || t[0] !== "LWFC1" || t[2] !== runId) continue;
    if (r.dir === "tx" && t[1] === "VOBS" && t.length === 14 && !sent.has(Number(t[3]))) sent.set(Number(t[3]), {ns: r.ns, t});
    if (r.dir === "rx" && t[1] === "VCMD" && t.length === 12 && !reply.has(Number(t[3]))) reply.set(Number(t[3]), r.ns);
  }
  const forged = new Set(events.filter(e => e.what === "forged" && e.why !== "replayed_seq" && e.seq !== null && e.seq !== undefined).map(e => e.seq));
  const vehicles = Object.keys(veh);
  const wire = Object.fromEntries(vehicles.map(v => [v, []])), inputs = Object.fromEntries(vehicles.map(v => [v, []]));
  for (const seq of [...sent.keys()].sort((a, b) => a - b)) {
    const {ns, t} = sent.get(seq);
    if (wire[t[4]] && reply.has(seq) && !forged.has(seq)) wire[t[4]].push({seq, ns, rx: reply.get(seq), t});
  }
  for (const r of journal) if (r.cls === "I" && r.type === "VOBS" && r.f.length === 9) inputs[r.f[0]].push(r);
  const same = (w, j) => w.t[5] === j.f[1] && w.t[6] === j.f[2] && Number(w.t[7]) === Number(j.f[3]) && Number(w.t[8]) === Number(j.f[4]) &&
    Number(w.t[9]) === Number(j.f[5]) && Number(w.t[11]) === Number(j.f[6]) && w.t[12] === j.f[7] && w.t[13] === j.f[8];
  const matched = new Map();
  for (const v of vehicles) {
    let j = 0;
    for (const w of wire[v]) {
      let k = -1;
      for (let m = j; m < Math.min(j + 4, inputs[v].length); m++) if (same(w, inputs[v][m])) { k = m; break; }
      if (k < 0) continue;
      matched.set(inputs[v][k].i, w);
      j = k + 1;
    }
  }
  const answered = Object.values(wire).reduce((a, w) => a + w.length, 0);
  assert.equal(matched.size, answered, "every answered observation must match a journal input");
  const lo = [], hi = [];
  let best = null;
  for (const r of journal) { lo[r.i] = best; const w = matched.get(r.i); if (w && (!best || w.ns > best.ns)) best = {seq: w.seq, ns: w.ns}; }
  best = null;
  for (let i = journal.length - 1; i >= 0; i--) {
    if (i + 1 < journal.length && journal[i + 1].inc !== journal[i].inc) best = null;
    hi[i] = best;
    const w = matched.get(i);
    if (w && (!best || w.rx < best.ns)) best = {seq: w.seq, ns: w.rx};
  }
  // The rows the page must list, in its documented order.
  const rows = [];
  const JOURNAL_ALERTS = ["ESTOP", "RESUME", "BREACH", "INTRUDED", "CYCLE_STUCK"];
  const SUPER_ALERTS = ["DEATH", "OUT_OF_SERVICE", "RESET", "SPAWN_FAILED", "CELL_LOST", "TRAFFIC_LOST", "OWNER_LOST", "ORPHANED", "ERROR"];
  for (const r of journal) {
    if (r.cls !== "W" && r.cls !== "D") continue;
    assert.ok(trafficPid[r.inc], "no lwfc_traffic READY line for incarnation " + r.inc);
    rows.push({k: "J", pos: hi[r.i] ? hi[r.i].ns : lo[r.i] ? lo[r.i].ns : 0, text: r.line, g: r.ms, pid: trafficPid[r.inc], name: "lwfc_traffic", order: r.i + 1,
      type: r.type, cls: r.cls, lo: lo[r.i], hi: hi[r.i], alert: JOURNAL_ALERTS.includes(r.type) || (r.cls === "D" && r.type === "PERMIT" && r.f[1] === "STOP")});
  }
  for (const s of supers) {
    if (s.t[3] === "STATS") continue;
    rows.push({k: "S", pos: s.ns, text: s.line, g: Number(s.t[2]), pid: Number(s.t[5]), name: s.t[4], order: s.n + 1,
      alert: SUPER_ALERTS.includes(s.t[3]) || (s.t[3] === "STATE" && ["FAULT", "JAM_HOLD"].includes(detail(s.t[6]).to))});
  }
  const actions = ndjson(files["actions.ndjson"]);
  for (const a of actions) {
    if (a.kind === "control" && a.sent_ns !== null) rows.push({k: "H", pos: a.sent_ns, text: "echo '" + a.line + "' > /dev/lwfc/control", order: a.n, alert: ["ESTOP", "RESUME"].includes(a.line)});
    // The guest command runtime/lwfc/run_shift.py sends for a fault action record.
    if (a.kind === "fault" && a.sent_ns !== null) rows.push({k: "H", pos: a.sent_ns, order: a.n, alert: true, text: a.fault === "kill"
      ? "kill -" + (a.signal === "KILL" ? "9" : a.signal) + " " + a.pid
      : "kill -STOP " + a.pid + " && echo LWFC_STOPPED; sleep " + String(a.stop_ms / 1000) + "; kill -CONT " + a.pid + " && echo LWFC_CONTINUED"});
  }
  for (const e of events) if (["inject_start", "inject_end", "forged"].includes(e.what)) rows.push({k: "P", pos: e.t * 1e6, text: null, order: 0, alert: true});
  const rank = {H: 0, P: 1, S: 2, J: 3};
  rows.sort((a, b) => a.pos - b.pos || rank[a.k] - rank[b.k] || a.order - b.order);
  const snapshots = actions.filter(a => a.kind === "snapshot" && a.exit === 0).map(a => ({file: a.file, done_ns: a.done_ns, text: files[a.file].toString("ascii")}));
  const endNs = Math.max((n - 1) * 100e6, ...rows.map(r => r.pos));
  const alerts = [...new Set(rows.filter(r => r.alert).map(r => r.pos))].sort((a, b) => a - b);
  const stateLines = supers.filter(s => s.t[3] === "STATE" && s.t[4].startsWith("lwfc_cell."));
  // Incidents: after each host-side alert row (runner or plant), the first QNX-side row (journal or process line) that
  // is an alert, else the first QNX-side row, before the next host-side alert row.
  const incidents = [];
  rows.forEach((r, i) => {
    if (!r.alert || (r.k !== "H" && r.k !== "P")) return;
    let first = null, hit = null;
    for (let j = i + 1; j < rows.length && !hit; j++) {
      const q = rows[j];
      if ((q.k === "H" || q.k === "P") && q.alert) break;
      if (q.k !== "J" && q.k !== "S") continue;
      first = first || q;
      if (q.alert) hit = q;
    }
    const to = hit || first;
    if (to && !incidents.includes(to.pos)) incidents.push(to.pos);
  });
  incidents.sort((a, b) => a - b);
  // The digests the run recorded for its sources: the build receipt (programs, headers) and run.json (host scripts).
  const build = files["controller/qnx-build.json"] ? JSON.parse(files["controller/qnx-build.json"]) : {};
  const recorded = {...(run.sources_sha256_lf || {}), ...(build.source_sha256_lf || {})};
  const extra = ["run.json", "check.json", "fault.json"].filter(name => existsSync(path.join(dir, name)));
  // The group the Source section must put each linked source in, and what its claims rest on: plan.json holds the
  // registration this run's check.json confirmed; registered runs that started earlier, after registration, without
  // the runner's host-clock record (run.json host_clock) ran another run_shift.py.
  const groupOf = file => build.source_sha256_lf?.[file] !== undefined ? "build" : run.sources_sha256_lf?.[file] !== undefined ? "run"
    : file === "results/lwfc/plan.json" ? "plan" : "tree";
  const plan = JSON.parse(await readFile(path.join(root, "results/lwfc/plan.json"), "utf8"));
  const registration = existsSync(path.join(dir, "check.json")) ? JSON.parse(await readFile(path.join(dir, "check.json"), "utf8")).checks?.registration || {} : {};
  const bound = plan.registered_sha256 || {};
  const planRegistered = Boolean(plan.registered_utc && registration.ok && registration.plan_registered_utc === plan.registered_utc &&
    registration.bound_by_plan_digest && registration.shift === run.shift.path && bound[run.shift.path] === registration.shift_sha256 &&
    registration.shift_sha256 === run.shift.sha256 && registration.registered_build?.ok &&
    (!run.fault || (bound["results/lwfc/faults.json"] === registration.faults_sha256 && registration.faults_sha256 === run.fault.faults_sha256)));
  const runner = "runtime/lwfc/run_shift.py", earlierRunners = [];
  for (const entry of await readdir(path.join(root, "results/lwfc"), {withFileTypes: true})) {
    const file = path.join(root, "results/lwfc", entry.name, "run.json");
    if (!entry.isDirectory() || !existsSync(file)) continue;
    const other = JSON.parse(await readFile(file, "utf8")), copy = other.sources_sha256_lf?.[runner];
    if (other.purpose === "registered guest run" && plan.registered_utc && other.started_utc >= plan.registered_utc && other.started_utc < run.started_utc &&
        !other.host_clock && copy && copy !== run.sources_sha256_lf?.[runner]) earlierRunners.push(entry.name);
  }
  return {run, files, folder, veh, cell, n, rows, snapshots, endNs, alerts, incidents, stateLines, journalName, answered, recorded, groupOf, planRegistered, earlierRunners,
    rawFiles: [...Object.keys(run.files_sha256), ...extra].map(name => posix(path.join(folder, name))).sort(),
    slog2: files["controller/slog2info.txt"].toString("ascii"), journalLines: journal.length,
    pidinInfo: files["controller/pidin-info.txt"] ? files["controller/pidin-info.txt"].toString("ascii") : null};
}

// The Source section's claim for each group of linked sources, checked against what the run's files support.
const CLAIMS = {build: "Programs and headers: identical to the registered build", run: "Host scripts: as run",
  plan: "plan.json: as registered", tree: "Page tools and notes: this tree"};
function claimProblems(x, sources, note, lines) {
  const problems = [];
  for (const s of sources) if (s.group !== x.groupOf(s.path)) problems.push(s.path + " is listed as " + s.group + ", not " + x.groupOf(s.path));
  if (x.run.purpose !== "registered guest run") return problems;
  const text = note + " " + lines.join(" ");
  if (/tree at the registered build/i.test(text)) problems.push("a claim still calls every source the tree at the registered build");
  for (const group of new Set(sources.map(s => s.group))) if (!note.includes(CLAIMS[group])) problems.push("the Source note lacks the " + group + " claim");
  if (!lines.some(t => t.startsWith("Sources: programs and headers identical to the registered build"))) problems.push("the QNX card's Sources line");
  if (note.includes(CLAIMS.plan) && !x.planRegistered) problems.push("plan.json is called as registered, but check.json does not confirm that registration");
  if (/includes 20e7fbd/.test(text) && !(x.run.host_clock && x.earlierRunners.length)) problems.push("run_shift.py is said to postdate registration, but no earlier registered run ran another copy");
  return problems;
}
const unescapeHtml = text => text.replace(/&(amp|lt|gt|quot|#x27);/g, (_, e) => ({amp: "&", lt: "<", gt: ">", quot: '"', "#x27": "'"})[e]);

// The state the page must show at host time ns.
function expectedAt(x, ns) {
  const i = Math.max(0, Math.min(x.n - 1, Math.floor(ns / 100e6)));
  let row = -1, rowJ = -1, estop = false;
  x.rows.forEach((r, k) => {
    if (r.pos > ns) return;
    row = k;
    if (r.k === "J") { rowJ = k; if (r.type === "ESTOP") estop = true; if (r.type === "RESUME") estop = false; }
  });
  const qnx = {};
  for (const s of x.stateLines) if (s.ns <= ns) qnx[s.t[4].slice("lwfc_cell.".length)] = detail(s.t[6]).to;
  const snap = x.snapshots.filter(s => s.done_ns === null || s.done_ns <= ns).at(-1);
  return {i, row, rowJ, estop, qnx, snap};
}

const hostText = ns => (ns < 0 ? "−" : "") + (Math.abs(ns) / 1e9).toFixed(3) + " s";

function sampleTimes(x) {
  const t = new Set([0, 50e6, 100e6, x.endNs, (x.n - 1) * 100e6]);
  for (let s = 0; s <= 600; s += 20) t.add(s * 1e9 + 7.3e6);
  for (const sn of x.snapshots) if (sn.done_ns !== null) { t.add(sn.done_ns); t.add(sn.done_ns - 1); }
  for (const r of x.rows) if (r.k === "H" || r.alert) { t.add(r.pos); t.add(r.pos - 1); t.add(r.pos + 1e9); }
  let seed = 504;
  for (let k = 0; k < 24; k++) { seed = (seed * 1103515245 + 12345) % 2147483648; t.add(Math.floor(seed / 2147483648 * x.endNs)); }
  return [...t].filter(v => v >= 0 && v <= x.endNs).sort((a, b) => a - b);
}

const READ = `(() => {
  const fc = window.factoryControl, $ = id => document.getElementById(id);
  const current = document.querySelector("#feed .row.current");
  return {now: fc.now, playing: fc.playing, clock: $("clock").textContent,
    veh: [...document.querySelectorAll("#fleet .veh")].map(c => ({id: c.dataset.veh, x: c.dataset.x, y: c.dataset.y, yaw: c.dataset.yaw, v: c.dataset.v,
      sample: c.dataset.sample, motion: c.dataset.motion, reason: c.dataset.reason, end: c.dataset.end,
      text: Object.fromEntries([...c.querySelectorAll("[data-f]")].map(e => [e.dataset.f, e.textContent]))})),
    glyph: [...document.querySelectorAll("#map g[data-veh]")].map(g => ({id: g.dataset.veh, x: g.dataset.x, y: g.dataset.y, transform: g.getAttribute("transform")})),
    cells: [...document.querySelectorAll("#cells .cell")].map(c => ({id: c.dataset.cell, sensor: c.dataset.sensor, pos: c.dataset.pos, cmd: c.dataset.cmd, qnx: c.dataset.qnx, sample: c.dataset.sample})),
    current: current ? Number(current.dataset.i) : -1, currentCount: document.querySelectorAll("#feed .row.current").length,
    nowCode: document.querySelector("#now code")?.textContent ?? null, estop: !$("estopBanner").hidden,
    term: {file: $("term").dataset.file, tab: $("term").dataset.tab, text: $("termOut").textContent},
    overflow: Math.max(0, document.documentElement.scrollWidth - innerWidth)};
})()`;

async function verify(receipt) {
  assert.equal(receipt.schema, schema);
  const {bytes, folder, html} = await pageRun();
  const staticNote = /<p class="srcNote" id="sourceNote">([^<]*)<\/p>/.exec(html);
  assert.ok(staticNote, "the page has no Source note");
  assert.equal(receipt.page.sha256, sha(bytes), "the page changed after the check: rerun operator_ui/check_factory_control.mjs");
  assert.equal(receipt.run.folder, folder);
  const x = await expectations(folder);
  assert.deepEqual(receipt.run.files_sha256, x.run.files_sha256);
  assert.equal(receipt.expected.rows, x.rows.length);
  assert.equal(receipt.expected.journal_rows, x.rows.filter(r => r.k === "J").length);
  assert.equal(receipt.expected.answered_observations, x.answered);
  assert.deepEqual(receipt.expected.alerts_ns, x.alerts);
  assert.deepEqual(receipt.expected.incidents_ns, x.incidents);
  assert.deepEqual(receipt.samples_ns, sampleTimes(x));
  assert.deepEqual(Object.keys(receipt.views), Object.keys(profiles));
  for (const [name, view] of Object.entries(receipt.views)) {
    assert.equal(view.rows_compared, x.rows.length, name);
    assert.equal(view.samples_compared, receipt.samples_ns.length, name);
    assert.deepEqual(view.raw_links, x.rawFiles, name + " raw-file links");
    // Each linked source says whether it equals the digest the run recorded for it; a registered run's page links only equal ones.
    assert.ok(view.sources.length > 0 && view.sources.every(s => s.status === (s.recorded === null ? "unrecorded" : s.recorded === s.sha256_lf ? "equals" : "differs")),
      name + " a linked source misstates its digest");
    if (x.run.purpose === "registered guest run") assert.ok(view.sources.every(s => s.status !== "differs"), name + " a registered page links a source that differs from its run");
    // Each source's group, and the claims of the Source note (as the page holds it) and of the Sources lines.
    assert.equal(view.source_note, unescapeHtml(staticNote[1]), name + " Source note");
    assert.deepEqual(claimProblems(x, view.sources, view.source_note, view.source_lines), [], name + " source claims");
    assert.deepEqual(view.keyboard, {summary_space_toggled: true, summary_space_played: false, tab_arrow_selected: "tab-pidin", tab_arrow_seeked: false,
      terminal_arrow_seeked: false, page_arrow_seeked: true, page_space_played: true}, name + " keyboard");
    assert.equal(view.transport.incident_link_ns, x.incidents.length ? x.incidents[0] : (x.alerts[0] ?? 0), name + " #incident");
    for (const key of ["console_errors", "exceptions", "network_requests", "missing_links"]) assert.deepEqual(view[key], [], name + " " + key);
    assert.equal(view.max_overflow_px, 0, name);
    const shot = await readFile(path.join(out, view.screenshot.file));
    assert.equal(sha(shot), view.screenshot.sha256, view.screenshot.file);
  }
  assert.deepEqual(receipt.failures, []);
  return receipt;
}

if (checking) {
  const r = await verify(JSON.parse(await readFile(receiptPath, "utf8")));
  console.log("PASS saved factory-control check: " + r.expected.rows + " rows and " + r.samples_ns.length + " sampled plant times on desktop and phone match run " + r.run.id);
  process.exit(0);
}

const [python, chrome] = [first, second];
assert.ok(python && chrome, "Usage: node operator_ui/check_factory_control.mjs <python> <chrome> [out], or --check [out]");
const {bytes, folder} = await pageRun();
const x = await expectations(folder);
const samples = sampleTimes(x);
const site = JSON.parse(await readFile(path.join(root, "results/endurance-v2/square-dispatch/site.json"), "utf8"));
const [X0, , , Y1] = site.bounds_xy_m;
const px = v => +((v - X0 + 0.8) * 20).toFixed(2), py = v => +((Y1 - v + 0.8) * 20).toFixed(2);
const receipt = {schema, scope: "Offline browser check of submission/Factory-Control.html over file:// with http, https, ws and wss blocked. " +
  "Expected values are derived from the run folder's raw files by this script, independently of the exporter. It exercises browser " +
  "JavaScript and layout only; no QNX code runs here.", started_utc: new Date().toISOString(),
  page: {path: pagePath, bytes: bytes.length, sha256: sha(bytes)},
  run: {folder, id: x.run.run_id, purpose: x.run.purpose ?? null, files_sha256: x.run.files_sha256},
  method: {placement: "journal row at the host receipt of the reply to the next observation its incarnation processed, else the host send time of the last observation processed before it",
    poses: "the plant sample at floor(t / 100 ms), compared as recorded numbers and as the displayed text (toFixed)",
    map: "glyph transform translate((x - xmin + 0.8 m) * 20, (ymax - y + 0.8 m) * 20) in viewBox units"},
  expected: {rows: x.rows.length, journal_rows: x.rows.filter(r => r.k === "J").length, answered_observations: x.answered, journal_lines: x.journalLines,
    alerts_ns: x.alerts, incidents_ns: x.incidents, end_ns: x.endNs}, samples_ns: samples, views: {}, failures: []};
const lfSha = async file => sha(Buffer.from((await readFile(path.join(root, file))).toString("binary").replaceAll("\r\n", "\n"), "binary"));
const fail = (view, what) => { receipt.failures.push(view + ": " + what); console.error("FAIL", view, what); };

await mkdir(out, {recursive: true});
await withBrowser(python, chrome, async ({cdp, evaluate, info, onEvent}) => {
  receipt.browser = info.product;
  let current = null;
  onEvent("Runtime.exceptionThrown", ({exceptionDetails: d}) => current?.exceptions.push(String(d.exception?.description || d.text).split("\n")[0].slice(0, 240)));
  onEvent("Runtime.consoleAPICalled", ({type, args}) => { if (current && (type === "error" || type === "assert")) current.console_errors.push(args.map(a => a.value ?? a.description).join(" ").slice(0, 240)); });
  onEvent("Log.entryAdded", ({entry}) => { if (current && entry.level === "error") current.console_errors.push((entry.source + ": " + entry.text).slice(0, 240)); });
  onEvent("Network.requestWillBeSent", ({request}) => { if (current && /^(https?|wss?):/.test(request.url)) current.network_requests.push(request.url.slice(0, 200)); });
  await cdp("Log.enable");
  await cdp("Network.enable");
  await cdp("Network.setBlockedURLs", {urls: ["http://*", "https://*", "ws://*", "wss://*"]});
  const url = pathToFileURL(path.join(root, pagePath)).href;
  for (const [name, {width, height, mobile}] of Object.entries(profiles)) {
    const view = current = {viewport: {width, height, mobile}, console_errors: [], exceptions: [], network_requests: [], missing_links: [], max_overflow_px: 0,
      rows_compared: 0, samples_compared: 0, values_compared: 0};
    receipt.views[name] = view;
    await cdp("Emulation.setDeviceMetricsOverride", {width, height, deviceScaleFactor: 1, mobile});
    await cdp("Emulation.setTouchEmulationEnabled", {enabled: mobile, maxTouchPoints: mobile ? 5 : 1});
    await cdp("Page.navigate", {url: "about:blank"});
    await sleep(200);
    // A deep link opens paused at its plant time (131.2 s, or the middle of a shorter run).
    const deep = Math.min(131200, Math.floor(x.endNs / 2 / 100e6) * 100);
    await cdp("Page.navigate", {url: url + "#t=" + deep});
    await until(() => evaluate("Boolean(window.factoryControl) && document.readyState === 'complete'"), "the page", 30000);
    await sleep(400);
    const opened = await evaluate(READ);
    if (opened.now !== deep * 1e6 || opened.playing) fail(name, "the #t=" + deep + " deep link did not open paused there");
    // The run-independent #incident link opens paused at the first incident.
    await cdp("Page.navigate", {url: "about:blank"});
    await sleep(200);
    await cdp("Page.navigate", {url: url + "#incident"});
    await until(() => evaluate("Boolean(window.factoryControl) && document.readyState === 'complete'"), "the #incident link", 30000);
    await sleep(400);
    const incidentOpen = await evaluate("({now: window.factoryControl.now, playing: window.factoryControl.playing, incidents: window.factoryControl.incidents})");
    const wantIncident = x.incidents.length ? x.incidents[0] : (x.alerts[0] ?? 0);
    if (incidentOpen.now !== wantIncident || incidentOpen.playing) fail(name, "the #incident link did not open paused at the first incident");
    if (JSON.stringify(incidentOpen.incidents) !== JSON.stringify(x.incidents)) fail(name, "the incident list differs from the raw records");
    // Labels and links.
    const page = await evaluate(`({text: document.body.innerText, title: document.title,
      rawLinks: [...document.querySelectorAll("#rawFiles a")].map(a => a.getAttribute("href")),
      sources: [...document.querySelectorAll("#sourceFiles li[data-source]")].map(li => ({path: li.dataset.source, status: li.dataset.status, group: li.dataset.group,
        href: li.querySelector("a").getAttribute("href")})),
      sourceNote: document.getElementById("sourceNote").textContent, srcLines: [...document.querySelectorAll("#where li.srcLine")].map(li => li.textContent),
      links: [...document.querySelectorAll("a[href]")].map(a => a.href).filter(h => h.startsWith("file:")),
      rows: [...document.querySelectorAll("#feed .row")].map(r => ({k: r.dataset.k, i: Number(r.dataset.i), pos: Number(r.dataset.pos), g: r.dataset.g === undefined ? null : Number(r.dataset.g),
        pid: r.dataset.pid === undefined ? null : Number(r.dataset.pid), name: r.dataset.name ?? null, raw: r.querySelector("code.raw").textContent,
        meta: r.querySelector(".meta").textContent, title: r.title, alert: r.classList.contains("alert")})),
      whereCards: document.querySelectorAll("#where .whereCard").length, release: ${JSON.stringify(x.run.controller.identity.release)}})`);
    const qnxLabel = "Decided on QNX " + x.run.controller.identity.release + " (recorded)";
    const registered = x.run.purpose === "registered guest run";
    for (const label of [qnxLabel, "host kinematic plant", "What runs where", "Plant time", "guest CLOCK_MONOTONIC", "VirtualBox", "Factory control room", "QNX proof",
      ...(registered ? ["registered run", "One registered factory shift"] : [])]) if (!page.text.toLowerCase().includes(label.toLowerCase())) fail(name, "missing label: " + label);
    if (page.whereCards !== 3) fail(name, "the What runs where strip needs three cards");
    view.missing_links = [...new Set(page.links.map(h => fileURLToPath(h.split(/[?#]/)[0])))].filter(f => !existsSync(f)).map(f => posix(path.relative(root, f)));
    view.links_checked = page.links.length;
    // The raw-file and source lists are static links; each source states whether it equals the run's recorded digest.
    view.raw_links = page.rawLinks.map(h => h.replace(/^\.\.\//, "")).sort();
    view.sources = [];
    for (const s of page.sources) {
      if (s.href !== "../" + s.path) fail(name, "source link " + s.href + " does not open " + s.path);
      view.sources.push({path: s.path, status: s.status, group: s.group, sha256_lf: await lfSha(s.path), recorded: x.recorded[s.path] ?? null});
    }
    view.source_note = page.sourceNote;
    view.source_lines = page.srcLines;
    for (const problem of claimProblems(x, view.sources, page.sourceNote, page.srcLines)) fail(name, "source claim: " + problem);
    // Every row against the raw records.
    if (page.rows.length !== x.rows.length) fail(name, "rows: page " + page.rows.length + ", raw " + x.rows.length);
    x.rows.forEach((want, k) => {
      const got = page.rows[k];
      if (!got) return;
      const problems = [];
      if (got.i !== k) problems.push("index");
      if (got.k !== want.k) problems.push("kind");
      if (got.pos !== want.pos) problems.push("placement " + got.pos + " != " + want.pos);
      if (got.alert !== want.alert) problems.push("alert");
      if (want.text !== null && got.raw !== want.text) problems.push("text");
      if (want.k === "J" || want.k === "S") {
        if (got.g !== want.g || got.pid !== want.pid || got.name !== want.name) problems.push("guest ms / pid / process");
        if (!got.meta.includes(want.name + " " + want.pid) || !got.meta.includes("guest CLOCK_MONOTONIC " + want.g + " ms")) problems.push("meta text");
      }
      if (want.k === "J") {
        if (!got.title.startsWith(qnxLabel)) problems.push("label");
        if (want.lo && !got.title.includes("seq " + want.lo.seq + " was sent at " + hostText(want.lo.ns))) problems.push("lower bound");
        if (want.hi && !got.title.includes("known to the host by " + hostText(want.hi.ns) + " (reply to seq " + want.hi.seq + ")")) problems.push("upper bound");
      }
      if (problems.length) fail(name, "row " + k + " (" + (want.text || want.k) + "): " + problems.join(", "));
      view.rows_compared++;
    });
    const alertsPage = await evaluate("window.factoryControl.alerts");
    if (JSON.stringify(alertsPage) !== JSON.stringify(x.alerts)) fail(name, "fault/ESTOP mark list differs");
    // Sampled plant times.
    for (const ns of samples) {
      await evaluate("window.factoryControl.seekNs(" + ns + ")");
      const got = await evaluate(READ), want = expectedAt(x, ns);
      const problems = [];
      if (got.now !== ns) problems.push("time");
      if (got.clock !== hostText(ns)) problems.push("clock text");
      for (const c of got.veh) {
        const r = x.veh[c.id][want.i], g = got.glyph.find(q => q.id === c.id);
        if ([c.x, c.y, c.yaw, c.v].join() !== [r.x, r.y, r.yaw, r.v].map(String).join()) problems.push(c.id + " pose");
        if (Number(c.sample) !== r.t || c.motion !== r.motion || c.reason !== r.reason || c.end !== (r.end ?? "")) problems.push(c.id + " permit");
        if (c.text.x !== r.x.toFixed(2) || c.text.y !== r.y.toFixed(2) || c.text.yaw !== r.yaw.toFixed(3) || c.text.v !== r.v.toFixed(2) ||
            c.text.zone !== r.zone || c.text.load !== r.load || c.text.state !== r.state) problems.push(c.id + " text");
        const m = /^translate\(([-0-9.]+) ([-0-9.]+)\)$/.exec(g?.transform || "");
        if (!g || g.x !== String(r.x) || g.y !== String(r.y) || !m || Math.abs(Number(m[1]) - px(r.x)) > .011 || Math.abs(Number(m[2]) - py(r.y)) > .011) problems.push(c.id + " map");
        view.values_compared += 12;
      }
      if (got.veh.length !== Object.keys(x.veh).length || got.glyph.length !== got.veh.length) problems.push("vehicle count");
      for (const c of got.cells) {
        const r = x.cell[c.id][want.i];
        if (c.sensor !== r.sensor || c.pos !== String(r.pos) || c.cmd !== r.cmd || Number(c.sample) !== r.t) problems.push(c.id + " plant");
        if (c.qnx !== (want.qnx[c.id] ?? "UNKNOWN")) problems.push(c.id + " QNX state");
        view.values_compared += 5;
      }
      if (got.current !== want.row || got.currentCount !== (want.row >= 0 ? 1 : 0)) problems.push("current row " + got.current + " != " + want.row);
      if (got.nowCode !== (want.rowJ >= 0 ? x.rows[want.rowJ].text : null)) problems.push("latest decision");
      if (got.estop !== want.estop) problems.push("ESTOP banner");
      if (got.term.tab !== "dev" || got.term.file !== want.snap.file || got.term.text !== want.snap.text.slice(0, want.snap.text.indexOf("# --- pidin\n"))) problems.push("terminal");
      view.max_overflow_px = Math.max(view.max_overflow_px, got.overflow);
      if (problems.length) fail(name, "t=" + ns + " ns: " + problems.join(", "));
      view.samples_compared++;
    }
    // Terminal tabs, verbatim (at the first alert, or mid-run when the run has none).
    const mid = Math.floor(x.endNs / 2), tabAt = x.alerts.length ? x.alerts[0] : mid;
    await evaluate("window.factoryControl.seekNs(" + tabAt + ")");
    const snap = expectedAt(x, tabAt).snap, split = snap.text.indexOf("# --- pidin\n"), pidin = snap.text.slice(split + "# --- pidin\n".length);
    await evaluate(`document.getElementById("tab-pidin").click()`);
    const excerpt = await evaluate(`document.getElementById("termOut").textContent`);
    const pidinLines = new Set(pidin.split("\n"));
    if (!excerpt.split("\n").filter(Boolean).every(l => pidinLines.has(l)) || !excerpt.includes("lwfc_traffic")) fail(name, "pidin excerpt is not verbatim");
    await evaluate(`document.getElementById("pidinAll").click()`);
    if (await evaluate(`document.getElementById("termOut").textContent`) !== pidin) fail(name, "pidin listing is not verbatim");
    await evaluate(`document.getElementById("tab-slog2").click()`);
    if (await evaluate(`document.getElementById("termOut").textContent`) !== x.slog2) fail(name, "slog2info is not verbatim");
    if (x.pidinInfo !== null) {
      await evaluate(`document.getElementById("tab-info").click()`);
      if (await evaluate(`document.getElementById("termOut").textContent`) !== x.pidinInfo) fail(name, "pidin info is not verbatim");
    }
    await evaluate(`document.getElementById("pidinAll").click(); document.getElementById("tab-dev").click()`);
    view.terminal = {snapshot: snap.file, pidin_lines: pidin.split("\n").length - 1, slog2_bytes: x.slog2.length, pidin_info_bytes: x.pidinInfo === null ? null : x.pidinInfo.length};
    // Keys: a summary, a tab and the terminal keep Space and the arrows; the page itself seeks and plays.
    const press = async (key, code, vk) => {
      await cdp("Input.dispatchKeyEvent", {type: "keyDown", key, code, windowsVirtualKeyCode: vk, ...(key === " " ? {text: " "} : {})});
      await cdp("Input.dispatchKeyEvent", {type: "keyUp", key, code, windowsVirtualKeyCode: vk});
      await sleep(120);
    };
    const keyAt = ns => evaluate("window.factoryControl.seekNs(" + ns + "); document.activeElement && document.activeElement.blur(); window.factoryControl.now");
    const keyboard = {};
    const before = await keyAt(mid);
    const wasOpen = await evaluate(`(() => { document.getElementById("whereTitle").focus(); return document.getElementById("whereBox").open; })()`);
    await press(" ", "Space", 32);
    keyboard.summary_space_toggled = (await evaluate(`document.getElementById("whereBox").open`)) !== wasOpen;
    keyboard.summary_space_played = await evaluate("window.factoryControl.playing");
    await evaluate(`window.factoryControl.pause(); document.getElementById("whereBox").open = ${JSON.stringify(wasOpen)}`);
    await keyAt(mid);
    await evaluate(`document.getElementById("tab-dev").focus()`);
    await press("ArrowRight", "ArrowRight", 39);
    keyboard.tab_arrow_selected = await evaluate(`document.activeElement.getAttribute("aria-selected") === "true" ? document.activeElement.id : null`);
    keyboard.tab_arrow_seeked = (await evaluate("window.factoryControl.now")) !== before;
    await evaluate(`document.getElementById("tab-dev").click(); document.getElementById("termOut").focus()`);
    await press("ArrowRight", "ArrowRight", 39);
    keyboard.terminal_arrow_seeked = (await evaluate("window.factoryControl.now")) !== before;
    await keyAt(mid);
    await press("ArrowRight", "ArrowRight", 39);
    keyboard.page_arrow_seeked = (await evaluate("window.factoryControl.now")) === before + 1e9;
    await press(" ", "Space", 32);
    keyboard.page_space_played = await evaluate("window.factoryControl.playing");
    await evaluate("window.factoryControl.pause()");
    view.keyboard = keyboard;
    for (const [k, v] of Object.entries({summary_space_toggled: true, summary_space_played: false, tab_arrow_selected: "tab-pidin", tab_arrow_seeked: false,
      terminal_arrow_seeked: false, page_arrow_seeked: true, page_space_played: true})) if (keyboard[k] !== v) fail(name, "keyboard " + k + " = " + keyboard[k]);
    await evaluate(`document.getElementById("tab-dev").click()`);
    // Transport: next/previous incident, the slider, play and pause.
    await evaluate("window.factoryControl.seekNs(0)");
    await evaluate(`document.getElementById("nextAlert").click()`);
    const jumped = await evaluate("window.factoryControl.now");
    if (jumped !== (x.incidents.length ? x.incidents[0] : 0)) fail(name, "next incident went to " + jumped + ", not " + (x.incidents[0] ?? "nowhere"));
    await evaluate(`document.getElementById("nextAlert").click()`);
    const jumped2 = await evaluate("window.factoryControl.now");
    if (x.incidents.length > 1 && jumped2 !== x.incidents[1]) fail(name, "second next incident went to " + jumped2);
    await evaluate(`document.getElementById("prevAlert").click()`);
    if (x.incidents.length > 1 && await evaluate("window.factoryControl.now") !== x.incidents[0]) fail(name, "previous incident");
    const slid = Math.floor(x.endNs * .4 / 100e6) * 100;  // ms, on the slider's 100 ms steps
    await evaluate(`(() => { const s = document.getElementById("seek"); s.value = "${slid}"; s.dispatchEvent(new Event("input", {bubbles: true})); })()`);
    if (await evaluate("window.factoryControl.now") !== slid * 1e6) fail(name, "slider seek");
    await evaluate(`document.getElementById("rate").value = "10"; document.getElementById("rate").dispatchEvent(new Event("change")); document.getElementById("play").click()`);
    await sleep(1500);
    const playing = await evaluate(READ);
    await evaluate(`document.getElementById("play").click()`);
    const paused = await evaluate(READ);
    if (!playing.playing || paused.playing || !(paused.now > slid * 1e6)) fail(name, "play/pause did not advance and stop the replay");
    const want = expectedAt(x, paused.now);
    for (const c of paused.veh) if ([c.x, c.y].join() !== [x.veh[c.id][want.i].x, x.veh[c.id][want.i].y].map(String).join()) fail(name, c.id + " pose after playback");
    view.transport = {deep_link_ms: deep, incident_link_ns: incidentOpen.now, first_incident_ns: x.incidents.length ? jumped : null,
      played_from_ns: slid * 1e6, paused_at_ns: paused.now, rate: 10};
    // A picture of the first QNX alert (the ESTOP decision in a shift) for reviewers.
    const pictured = (x.rows.find(r => r.k === "J" && r.alert) || {pos: x.alerts.length ? x.alerts[0] : mid}).pos;
    await evaluate("window.factoryControl.seekNs(" + pictured + "); scrollTo(0, document.querySelector('.desk').offsetTop - (" + mobile + " ? 0 : document.getElementById('transport').offsetHeight) - 8)");
    await sleep(300);
    const shot = Buffer.from((await cdp("Page.captureScreenshot", {format: "jpeg", quality: 88})).data, "base64");
    const file = "factory-control-" + name + ".jpg";
    await writeFile(path.join(out, file), shot);
    view.screenshot = {file, sha256: sha(shot), bytes: shot.length, at_ns: pictured};
    view.max_overflow_px = Math.max(view.max_overflow_px, (await evaluate(READ)).overflow);
    current = null;
    console.log(name.padEnd(8), view.rows_compared + " rows, " + view.samples_compared + " plant times, " + view.values_compared + " values;",
      view.console_errors.length + " console errors, " + view.exceptions.length + " exceptions, " + view.network_requests.length + " requests, overflow " + view.max_overflow_px + " px");
  }
});
for (const [name, view] of Object.entries(receipt.views)) {
  for (const key of ["console_errors", "exceptions", "network_requests", "missing_links"]) if (view[key].length) fail(name, key + ": " + JSON.stringify(view[key]));
  if (view.max_overflow_px > 0) fail(name, "horizontal overflow " + view.max_overflow_px + " px");
}
receipt.finished_utc = new Date().toISOString();
await writeFile(receiptPath, JSON.stringify(receipt, null, 1) + "\n");
if (receipt.failures.length) {
  console.error(receipt.failures.length + " failure(s); receipt written to " + posix(path.relative(root, receiptPath)));
  process.exit(1);
}
await verify(receipt);
console.log("PASS " + x.rows.length + " rows and " + samples.length + " plant times on desktop and phone match run " + x.run.run_id);
