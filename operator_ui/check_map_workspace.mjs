// Exercise the operator map on an actual dispatched order. Point the last argument
// at a loopback staged wrapper to check the same interaction after online assembly.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir, readFile, writeFile} from "node:fs/promises";
import {join, resolve} from "node:path";
import {fileURLToPath, pathToFileURL} from "node:url";
import {gunzipSync} from "node:zlib";
import {until, withBrowser} from "./chromium.mjs";

const [python, chrome, entry = "submission/Fleet-Orders.html", photoDirectory] = process.argv.slice(2);
const sha = bytes => createHash("sha256").update(bytes).digest("hex");
const telemetryDir = "results/endurance-review/factory-square/usability/telemetry";
const routeFile = "results/endurance-v2/square-dispatch/report.json";
const corpus = JSON.parse(await readFile(routeFile, "utf8"));
const survey = JSON.parse(await readFile("sim/factory_square.json", "utf8"));
const wire = JSON.parse(gunzipSync(await readFile("results/endurance-v2/square-dispatch/wire.json.gz")));
const timingKeys = ["guest_decision_ns", "host_roundtrip_ns"];
const routeKeys = ["required_margin_m", "min_clearance_m", "distance_m"];

function verifyReply(observed, order, kind) {
  const row = corpus.cases.find(r => r.seq === order.seq);
  assert.ok(row && corpus.mode === "QNX", "Missing native route record");
  const packet = wire.find(exchange => exchange.case === row.case);
  assert.ok(packet, "Missing native wire exchange");
  assert.deepEqual([observed.vehicle, observed.order, observed.authority, observed.seq, observed.run,
    observed.decision, observed.reason], [order.vehicle, order.order, "RECORDED_QNX", row.seq,
    corpus.run_id, row.decision, row.reason]);
  assert.deepEqual([kind, order.from, order.to, order.mode, order.run_id, order.decision],
    [row.vehicle, row.origin_station, row.destination, "RECORDED_QNX", corpus.run_id, row.decision]);
  assert.deepEqual([observed.request, observed.reply], [packet.request, packet.command]);
  const keys = row.decision === "HOLD" ? ["required_margin_m", ...timingKeys] : [...routeKeys, ...timingKeys];
  for (const key of keys) assert.equal(observed.fields[key], row[key], "Wrong native " + key);
  if (row.decision === "HOLD") {
    assert.ok(!("distance_m" in observed.fields) && !("min_clearance_m" in observed.fields),
      "A denied route has no traversed geometry");
  }
}
async function verifyPhotos(directory, application) {
  const saved = JSON.parse(await readFile(join(directory, "browser.json"), "utf8"));
  assert.equal(saved.schema, "loadwise-map-telemetry/1");
  assert.equal(saved.application_sha256, sha(await readFile(application)));
  assert.equal(corpus.mode, "QNX");
  assert.deepEqual(Object.keys(saved.views).sort(), ["desktop", "phone"]);
  for (const [view, width, height] of [["desktop", 1440, 900], ["phone", 390, 844]]) {
    const v = saved.views[view], c = v.command;
    assert.equal(v.file, view + ".jpg");
    assert.equal(v.sha256, sha(await readFile(join(directory, v.file))));
    assert.deepEqual(v.viewport, [width, height]);
    assert.equal(v.touch_emulation, view === "phone");
    const row = corpus.cases.find(r => r.seq === c.sequence);
    assert.ok(row, "Unknown recorded QNX sequence");
    assert.deepEqual([c.mode,c.run_id,c.vehicle,c.from,c.to,c.decision],
      ["RECORDED_QNX",corpus.run_id,row.vehicle,row.origin_station,row.destination,row.decision]);
    assert.equal(v.selected_vehicle, c.vehicle);
    assert.deepEqual([v.order,c.from,c.to,c.decision], [1,"packing","shipping","ADMIT"]);
    assert.ok(Number.isFinite(v.sample_time_s) && v.sample_time_s >= 0 && v.simulated_time_s === v.sample_time_s);
    assert.ok(Number.isInteger(v.trace_points) && v.trace_points >= 5 && v.eta_s > 0);
    assert.ok(Math.abs(v.scheduled_arrival_s - v.sample_time_s - v.eta_s) < 1e-6);
    assert.equal(v.eta_readout, v.eta_s.toFixed(1) + " s");
    const task = v.concurrent;
    assert.equal(task.file, view + "-orders.jpg");
    assert.equal(task.sha256, sha(await readFile(join(directory, task.file))));
    assert.equal(task.scope, "fleet");
    assert.deepEqual(task.orders.map(o => [o.order,o.vehicle,o.to,o.placed_at == null]),
      [[1,"forklift","shipping",true],[2,"forklift-2","packing",true]]);
    assert.deepEqual(task.fleet_orders,[2,1]);
    task.replies.forEach((reply,i) => verifyReply(reply,task.orders[i],"forklift"));
    assert.deepEqual(task.replies.map(r=>r.order), [1,2]);
    assert.ok(task.orders[0].requested_at <= task.orders[1].requested_at &&
      task.orders.every(o => o.arrived_at == null), "The two orders did not overlap before arrival");
    if (view === "desktop") {
      verifyReply(v.refusal.reply,v.refusal.order,"forklift");
      assert.deepEqual([v.refusal.reply.decision,v.refusal.reply.reason],["HOLD","INCOMPATIBLE"]);
    }
  }
}
if (python === "--check") {
  await verifyPhotos(chrome || telemetryDir, "submission/Fleet-Orders.html");
  console.log("PASS saved desktop and phone telemetry, concurrent selected orders, exact native route measures and request/reply packets");
  process.exit(0);
}
assert.ok(python && chrome, "PYTHON CHROME [MAP_FILE_OR_LOOPBACK_URL] [OFFLINE_SCREENSHOT_DIR]");
const url = /^https?:\/\//.test(entry) ? new URL(entry) : pathToFileURL(resolve(entry));
assert.ok(url.protocol === "file:" || ["localhost", "127.0.0.1", "[::1]"].includes(url.hostname));
assert.ok(!photoDirectory || url.protocol === "file:", "Record the screenshots from the standalone application");
const proof = photoDirectory ? {schema:"loadwise-map-telemetry/1",
  scope:"Chromium on a workstation with desktop and touch-emulated viewports. The browser shift clock is paused at each photograph.",
  application_sha256:sha(await readFile(fileURLToPath(url))), views:{}} : null;
const photos = new Map();

// Executed inside the browser. History can advance during a visit; the identity
// and destination of the assigned order must stay the same.
function workspaceState() {
  const button = document.getElementById("mapSizeToggle");
  const map = document.getElementById("map").getBoundingClientRect();
  return {width:map.width, height:map.height, top:document.getElementById("drawing").getBoundingClientRect().top,
    expanded:button.getAttribute("aria-expanded"), label:button.innerText.trim(), focus:document.activeElement.id,
    overflow:document.documentElement.scrollWidth - innerWidth,
    assignments:squareFleetInspection().history.map(h => [h.order, h.vehicle, h.to, h.manifest.cargo_id])};
}

function motionState() {
  const fleet = squareFleetInspection(), actor = fleet.vehicles.find(v => v.id === fleet.selected);
  const panel = document.getElementById("motionMonitor"), d = panel.dataset;
  const line = panel.querySelector(".motionPlot polyline");
  const number = value => value == null || value === "" ? null : Number(value);
  const feed = panel.querySelector(".fleetCommandFeed");
  const marker = panel.querySelector(".motionMarker"), area = panel.querySelector(".motionArea");
  const fill = area.getAttribute("d") ? area.getBBox() : null;
  return {open:panel.open, vehicle:d.vehicle, order:number(d.order), time:number(d.time), eta:number(d.eta),
    window:number(d.windowS), start:number(d.windowStart), scale:number(d.scaleS), selected:fleet.selected,
    now:fleet.time_s, paused:fleet.paused, end:actor.end_s, actualEta:actor.eta_remaining_s,
    label:panel.querySelector(".motionReadout").textContent.trim(),
    readingVisible:panel.querySelector(".motionReadout").checkVisibility({visibilityProperty:true}),
    phase:d.phase, phaseLabel:panel.querySelector(".motionPhase")?.textContent,
    routeLabel:panel.querySelector(".motionRoute")?.textContent, scope:feed.dataset.scope,
    connection:feed.querySelector(".commandFeedConnection").textContent,
    latest:fleet.history.at(-1),
    command:feed.querySelector("summary").innerText, run:feed.querySelector("details[open] .commandFeedRun")?.innerText,
    marker:[number(marker.getAttribute("cx")), number(marker.getAttribute("cy"))],
    area:fill && [fill.x, fill.x + fill.width],
    scaleLabel:panel.querySelector(".motionScaleTop").textContent.trim(),
    emptyVisible:panel.querySelector(".motionEmpty").checkVisibility({visibilityProperty:true}),
    points:Array.from(line.points, p => [p.x, p.y])};
}

function checkEmptyChart(row) {
  assert.equal(row.eta, null);
  assert.equal(row.points.length, 0);
  assert.equal(row.area, null, "An unscheduled vehicle has a shaded trace");
  assert.deepEqual(row.marker, [null, null], "Latest reading marker survived without an ETA");
  assert.equal(row.scaleLabel, "");
  assert.ok(row.emptyVisible, "No scheduled ETA should be visible");
}

function checkChartInk(row) {
  assert.equal(row.emptyVisible, false);
  assert.equal(row.scaleLabel, row.scale + " s");
  const last = row.points.at(-1);
  assert.ok(last && row.marker.every((v, i) => Number.isFinite(v) && Math.abs(v - last[i]) < .02),
    "Marker must land on the last observed sample");
  if (row.points.length === 1) {
    assert.equal(row.area, null, "One reading cannot establish a shaded trend");
  } else {
    assert.ok(row.area && Math.abs(row.area[0] - row.points[0][0]) < .02 && Math.abs(row.area[1] - last[0]) < .02,
      "The shaded history must begin and end at observed samples");
  }
}

function checkTrace(row) {
  checkChartInk(row);
  assert.equal(row.vehicle, row.selected);
  assert.equal(row.order, row.latest.order);
  assert.equal(row.window, 12);
  assert.ok(row.time <= row.now && Math.abs(row.start - (row.time - row.window)) < 0.01);
  assert.ok(row.end > row.time && row.scale > 0);
  assert.ok(Math.abs(row.eta - (row.end - row.time)) < .02, "Sampled ETA differs from planned arrival and fleet clock");
  const display = Number(row.label.match(/\d+(?:\.\d+)?/)?.[0]);
  assert.ok(Math.abs(display - row.eta) < 1.01, "Readout differs from the sampled simulated ETA");
  assert.ok(row.points.length >= 2);
  let previousX = 0;
  for (const [x, y] of row.points) {
    assert.ok(x > previousX && x >= .99 && x <= 119.01 && y >= .99 && y <= 31.01, "Point out of bounds or unordered");
    const t = row.start + (x - 1) / 118 * row.window;
    const etaFromY = (31 - y) / 30 * row.scale;
    assert.ok(Math.abs(etaFromY - (row.end - t)) < .16, "Plotted ETA differs from the sampled route");
    previousX = x;
  }
  assert.ok(Math.abs(previousX - 119) < .11, "Rightmost point must represent the most recent simulated time");
}

await withBrowser(python, chrome, async ({cdp, evaluate, exceptions, info}) => {
  if (proof) proof.browser = info.product;
  const state = () => evaluate("(" + workspaceState + ")()");
  async function key(name, code) {
    const data = {key:name, code:name, windowsVirtualKeyCode:code};
    await cdp("Input.dispatchKeyEvent", name === "Enter" ? {...data, type:"keyDown", text:"\r"} : {...data, type:"rawKeyDown"});
    await cdp("Input.dispatchKeyEvent", {...data, type:"keyUp"});
  }
  async function focusWithTab(id) {
    for (let i = 0; i < 150; i++) {
      if (await evaluate("document.activeElement.id") === id) return;
      await key("Tab", 9);
    }
    assert.fail("Could not reach " + id + " with Tab");
  }
  function buttonPoint(id, scroll) {
    const el = id.startsWith("#") ? document.querySelector(id) : document.getElementById(id);
    if (scroll) el.scrollIntoView({block:"center", behavior:"instant"});
    const r = el.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2;
    return {x, y, hit:document.elementFromPoint(x,y)?.outerHTML.slice(0,90), usable:!el.disabled && r.width > 0 && r.height > 0 && x >= 0 && y >= 0 &&
      x < innerWidth && y < innerHeight && el.contains(document.elementFromPoint(x, y))};
  }
  for (const [width, height] of [[1440, 900], [390, 844], [320, 700]]) {
    const touch = width < 600;
    await cdp("Emulation.setDeviceMetricsOverride", {width, height, deviceScaleFactor:1, mobile:touch});
    await cdp("Emulation.setTouchEmulationEnabled", {enabled:touch});
    await cdp("Page.navigate", {url:url.href});
    await until(() => evaluate("!!window.squareFleetInspection && !!document.getElementById('mapSizeToggle') && !deliverySend.disabled && !document.querySelector('[data-loadwise-intro]')").catch(() => false),
      "interactive dispatch map", 35000);
    const point = (id, scroll) => evaluate("(" + buttonPoint + ")(" + JSON.stringify(id) + "," + scroll + ")");
    const motion = () => evaluate("(" + motionState + ")()");
    async function pressAt(selector) {
      const p = await point(selector, true);
      assert.ok(p.usable, width + "px: obstructed " + selector);
      if (touch) {
        await cdp("Input.dispatchTouchEvent", {type:"touchStart", touchPoints:[{x:p.x, y:p.y}]});
        await cdp("Input.dispatchTouchEvent", {type:"touchEnd", touchPoints:[]});
      } else {
        await cdp("Input.dispatchMouseEvent", {type:"mousePressed", x:p.x, y:p.y, button:"left", clickCount:1});
        await cdp("Input.dispatchMouseEvent", {type:"mouseReleased", x:p.x, y:p.y, button:"left", clickCount:1});
      }
    }
    async function activate(id, scroll = true) {
      if (!touch) await focusWithTab(id);
      const p = await point(id, touch && scroll);
      assert.ok(p.usable, width + "px: obstructed " + id + " " + JSON.stringify(p));
      if (!touch) return key("Enter", 13);
      await cdp("Input.dispatchTouchEvent", {type:"touchStart", touchPoints:[{x:p.x, y:p.y}]});
      await cdp("Input.dispatchTouchEvent", {type:"touchEnd", touchPoints:[]});
    }
    async function choose(id, value) {
      const values = await evaluate(`Array.from(document.getElementById(${JSON.stringify(id)}).options)
        .filter(o=>!o.disabled).map(o=>o.value)`);
      assert.ok(values.includes(value), "Missing select option " + value);
      if (await evaluate(`document.getElementById(${JSON.stringify(id)}).value`) === value) return;
      await evaluate(`document.getElementById(${JSON.stringify(id)}).focus()`);
      await key("Home",36);
      for (let i=0;i<values.indexOf(value);i++) await key("ArrowDown",40);
      assert.equal(await evaluate(`document.getElementById(${JSON.stringify(id)}).value`), value);
    }
    async function openReplies() {
      if (!await evaluate("document.querySelector('.commandFeedHistory').open")) {
        await pressAt("#motionMonitor .commandFeedToggle");
      }
    }
    async function scope(value) {
      await openReplies();
      const selector = `#motionMonitor [data-command-scope="${value}"]`;
      await pressAt(selector);
      await until(async () => (await motion()).scope === value, "QNX " + value + " view");
      assert.equal(await evaluate(`document.querySelector(${JSON.stringify(selector)}).getAttribute('aria-pressed')`), "true");
    }
    async function selectedReply(order) {
      await openReplies();
      const row = `#motionMonitor li.commandFeedEntry[data-order="${order.order}"]`;
      await until(() => evaluate(`document.querySelector('.commandFeedList').children.length===1 &&
        !!document.querySelector(${JSON.stringify(row)})`), "one reply for selected order");
      const native = row + " .nativeExchange";
      if (!await evaluate(`document.querySelector(${JSON.stringify(native)}).open`)) await pressAt(native + " > summary");
      const observed = await until(() => evaluate(`(() => {
        const li=document.querySelector(${JSON.stringify(row)}), data=li.dataset;
        const request=li.querySelector('pre[data-wire=request]')?.textContent;
        const reply=li.querySelector('pre[data-wire=reply]')?.textContent;
        if (!request || !reply) return null;
        return {vehicle:data.vehicle,order:Number(data.order),authority:data.authority,seq:Number(data.seq),
          run:li.querySelector('.commandFeedRun').textContent,decision:data.decision,
          reason:li.querySelector('.commandFeedCode').textContent,
          fields:Object.fromEntries(Array.from(li.querySelectorAll('dd[data-route-field]'),
            f=>[f.dataset.routeField,Number(f.dataset.value)])),request,reply};
      })()`), "raw native request and reply");
      verifyReply(observed,order,"forklift");
      assert.equal((await motion()).scope, "selected");
      return observed;
    }
    const orderRows = () => evaluate(`squareFleetInspection().history.map(
      ({order,vehicle,from,to,mode,run_id,seq,decision,requested_at,arrived_at,placed_at})=>
        ({order,vehicle,from,to,mode,run_id,seq,decision,requested_at,arrived_at,placed_at}))`);
    const fleetOrderIds = () => evaluate("Array.from(document.querySelectorAll('.commandFeedList > li'), li=>Number(li.dataset.order))");
    async function checkShiftCounters(expected) {
      const rows = await until(async () => {
        const cells = await evaluate(`Array.from(document.querySelectorAll("#deliveryTotals > div"), cell => {
          const label = cell.querySelector("dt"), count = cell.querySelector("dd");
          const bounds = count.getBoundingClientRect(), text = document.createRange();
          text.selectNodeContents(label);
          return {label:label.textContent, count:count.textContent, top:bounds.top, bottom:bounds.bottom,
            height:bounds.height, labelTop:label.getBoundingClientRect().top, lines:text.getClientRects().length};
        })`);
        return cells.length === expected.length && cells.every((cell, i) => cell.count === String(expected[i])) && cells;
      }, "visible fleet activity counts " + expected.join("/"), 3000);
      assert.deepEqual(rows.map(cell => cell.label), ["En route", "Awaiting unload", "Placed"]);
      for (const cell of rows) {
        assert.ok(cell.height > 0 && cell.lines > 0 && cell.labelTop >= cell.bottom, "Counter must appear above its label");
        assert.ok(Math.abs(cell.top - rows[0].top) <= .5 && Math.abs(cell.bottom - rows[0].bottom) <= .5,
          "Fleet counts do not share a row at " + width + "px: " + JSON.stringify(rows));
        assert.ok(Math.abs(cell.labelTop - rows[0].labelTop) <= .5, "Fleet labels do not start on a common line");
      }
      return rows;
    }
    async function previewRoute(load, destination, origin, receiver, visit) {
      const formState = () => evaluate(`(() => {
        const s = squareFleetInspection();
        return [deliveryLoad.value, deliveryTo.value, s.selected, s.destination, s.history.length];
      })()`);
      const before = await formState();
      assert.deepEqual([before[0],before[1],before[4]], [load,destination,0]);
      const endpoints = [[origin,visit ? "From" : "Pickup","tripPickup"], [receiver,visit ? "Visit" : "Receiver","tripReceiver"]];
      const marked = await evaluate(`Object.fromEntries(Array.from(document.querySelectorAll("#fleetLayer [data-trip-stop]"),
        pin => [pin.dataset.fleetStation, pin.dataset.tripStop]))`);
      assert.deepEqual(marked,Object.fromEntries(endpoints.map(([id,role])=>[id,role])));
      for (const [station, role, button] of endpoints) {
        const department = survey.stations.find(s=>s.id===station).department;
        const anchor = survey.departments.find(d=>d.id===department).anchor_xy_m;
        const control = await evaluate(`(() => {
          const btn=document.getElementById(${JSON.stringify(button)});
          return [btn.dataset.station,btn.querySelector("small").textContent,btn.getAttribute("aria-controls"),btn.getAttribute("aria-label")];
        })()`);
        assert.deepEqual(control.slice(0,3),[station,role,"map"]);
        assert.match(control[3], /^Show .+ on the map$/);
        await activate(button);
        const seen = await evaluate(`(() => {
          const s=squareFleetInspection(), pin=document.activeElement;
          return [s.section,s.section_anchor_xy_m,pin.dataset.fleetStation,pin.dataset.tripStop,pin.getAttribute("aria-description")];
        })()`);
        assert.deepEqual(seen,[department,anchor,station,role,role + " for the delivery shown above"]);
        assert.deepEqual(await formState(),before,"Map inspection changed the order, cargo, receiver or active vehicle");
      }
    }
    await previewRoute("loaded-pallet","shipping","packing","shipping",false);
    await choose("deliveryLoad","scout-visit");
    await choose("deliveryTo","dispatch");
    await previewRoute("scout-visit","dispatch","service","dispatch",true);
    await choose("deliveryLoad","loaded-pallet");
    await choose("deliveryTo","shipping");
    await pressAt("#whole");
    assert.equal(await evaluate("squareFleetInspection().section"),null);
    const idleCounters = await checkShiftCounters([0,0,0]);
    if (!touch) assert.ok(idleCounters[1].lines > idleCounters[0].lines, "Desktop must exercise the wrapped Awaiting unload label");
    // The chart samples the selected actor separately from the route preview controls.
    const idle = await until(async () => {
      const row = await motion();
      return row.vehicle === row.selected && row;
    }, "first telemetry sample for the restored pallet preview", 3000);
    assert.ok(idle.open && idle.vehicle === idle.selected && idle.actualEta === null);
    assert.equal(idle.scope, "selected");
    checkEmptyChart(idle);
    assert.match(idle.label, /—/);
    await activate("deliverySend");
    await until(() => evaluate("squareFleetInspection().history.length === 1"), "one delivery assigned");
    if (touch) await point("mapSizeToggle", true);
    else await focusWithTab("mapSizeToggle");
    const before = await state();
    assert.equal(before.expanded, "false");
    assert.equal(before.label, "Expand map");
    assert.equal(before.assignments[0][2], "shipping");
    // A newly received QNX reply may wrap on a narrow screen and shift the map
    // between locating the control and activating it. Observe its position at activation.
    await evaluate(`document.getElementById("mapSizeToggle").addEventListener("click", event => {
      event.currentTarget.dataset.testTopAtExpand = document.getElementById("drawing").getBoundingClientRect().top;
    }, {capture:true, once:true})`);
    await activate("mapSizeToggle", false);
    const large = await state();
    const topAtExpand = await evaluate("Number(document.getElementById('mapSizeToggle').dataset.testTopAtExpand)");
    assert.ok(Number.isFinite(topAtExpand), "Missing map position at activation");
    assert.equal(large.expanded, "true");
    assert.equal(large.label, "Restore map");
    assert.equal(large.focus, "mapSizeToggle");
    assert.ok(large.width * large.height > before.width * before.height * 1.1, "Map did not gain usable space");
    if (touch) await activate("mapSizeToggle", false);
    else await key("Escape", 27);
    const restored = await state();
    assert.equal(restored.expanded, "false");
    assert.equal(restored.label, before.label);
    assert.equal(restored.focus, "mapSizeToggle");
    assert.equal(restored.width, before.width);
    assert.equal(restored.height, before.height);
    assert.ok(Math.abs(restored.top - topAtExpand) <= 2, "Restore lost the original scroll position");
    assert.deepEqual(large.assignments, before.assignments);
    assert.deepEqual(restored.assignments, before.assignments);
    assert.ok([before, large, restored].every(s => s.overflow <= 1), "Map causes horizontal scrolling");
    await activate("tourStart");
    const target = await evaluate("document.getElementById('deliveryTour').dataset.control");
    assert.ok(target);
    await activate("tourFocus");
    assert.equal(await evaluate("document.activeElement.id"), target);
    assert.ok((await point(target, false)).usable, "Tour target is outside the viewport or obstructed");
    assert.equal(await evaluate("document.activeElement.dataset.tourTarget"), "true");
    await activate("tourEnd");
    assert.ok(await evaluate("document.getElementById('deliveryTour').hidden && document.activeElement.id === 'tourStart'"));
    assert.deepEqual((await state()).assignments, before.assignments);
    const travelling = await until(async () => {
      const r = await motion();
      return r.eta > 0 && r.points.length >= 2 && r;
    }, "selected forklift ETA samples", 30000);
    checkTrace(travelling);
    await checkShiftCounters([1,0,0]);
    assert.match(travelling.command, /Recorded/i);
    assert.ok(travelling.command.includes(String(travelling.latest.seq)) && travelling.command.includes(travelling.latest.decision));
    await pressAt("#motionMonitor .fleetCommandFeed summary");
    assert.equal((await motion()).run, travelling.latest.run_id, "Command evidence must name the actual run");
    await pressAt("#motionMonitor .fleetCommandFeed summary");
    if (!touch) {
      // Advance the model clock with the actual clock selector. Observe enough
      // simulated time to evict old samples and to catch a clock tied to wall time.
      await focusWithTab("fleetRate");
      await key("ArrowDown", 40);
      assert.equal(await evaluate("squareFleetInspection().rate"), 4);
      await pressAt("#motionMonitor > summary");
      assert.equal((await motion()).open, false);
      const closedAt = (await motion()).time;
      await until(async () => (await motion()).now - closedAt > 4, "four sim seconds with telemetry collapsed");
      assert.equal((await motion()).time, closedAt, "Collapsed monitor continued sampling");
      await pressAt("#motionMonitor > summary");
      const reopened = await until(async () => {
        const r = await motion(); return r.open && r.time > closedAt + 3 && r;
      }, "current sample after reopening telemetry");
      assert.ok(reopened.points.length < 3, "Line bridges an unobserved interval");
      checkChartInk(reopened);
      const rolling = await until(async () => {
        const r = await motion(); return r.time > reopened.time + 13 && r;
      }, "sliding ETA window");
      checkTrace(rolling);
      assert.ok(rolling.start > reopened.time && rolling.points[0][0] < 15 && rolling.points.length > 4);
    }
    if (proof && width === 390) {
      await until(async () => (await motion()).time > travelling.time + 6, "visible six-second phone trace");
    }
    await pressAt("#fleetPause");
    await until(async () => (await motion()).paused, "paused fleet");
    await new Promise(done => setTimeout(done, 500));
    const stopped = await motion();
    await new Promise(done => setTimeout(done, 600));
    const held = await motion();
    assert.ok(held.paused && held.now === stopped.now && held.time === stopped.time);
    assert.deepEqual(held.points, stopped.points);
    checkChartInk(held);
    if (proof && width !== 320) {
      await evaluate("document.getElementById('drawing').scrollIntoView({block:'start',behavior:'instant'})");
      const visible = await evaluate(`[".motionPlot", ".motionReadout", ".commandFeedLatest"].map(selector => {
        const el=document.querySelector("#motionMonitor " + selector), r=el.getBoundingClientRect();
        // The readouts deliberately pass input through to the map. Enable hit
        // testing momentarily to detect visual occlusion, then restore before capture.
        const prior=el.style.pointerEvents;
        el.style.pointerEvents="auto";
        const hit=document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
        el.style.pointerEvents=prior;
        return {selector, in_view:el.checkVisibility() && r.width > 0 && r.height > 0 && r.top >= 0 && r.bottom <= innerHeight &&
          r.left >= 0 && r.right <= innerWidth, top:r.top, bottom:r.bottom, hit:hit?.tagName,
          unobstructed:el.contains(hit) || hit?.contains(el)};
      })`);
      assert.ok(visible.every(el => el.in_view && el.unobstructed) && held.points.length >= 5,
        "Expected visible telemetry in photograph: " + JSON.stringify({width, visible, points:held.points.length}));
      const frame = Buffer.from((await cdp("Page.captureScreenshot", {format:"jpeg", quality:92})).data, "base64");
      const view = touch ? "phone" : "desktop";
      const file = view + ".jpg";
      photos.set(file, frame);
      proof.views[view] = {file, sha256:sha(frame), viewport:[width, height], touch_emulation:touch,
        selected_vehicle:held.vehicle, order:held.order, simulated_time_s:held.now, sample_time_s:held.time,
        scheduled_arrival_s:held.end, eta_s:held.eta, eta_readout:held.label, trace_points:held.points.length,
        command:{mode:held.latest.mode, sequence:held.latest.seq, run_id:held.latest.run_id, decision:held.latest.decision,
          vehicle:held.latest.vehicle, from:held.latest.from, to:held.latest.to}};
    }
    if (!touch) {
      await pressAt("#fleetPause");
      const arrived = await until(async () => {
        const r = await motion();
        return Number.isFinite(r.latest?.arrived_at) && r.eta === 0 && r;
      }, "final ETA sample at the receiver", 30000);
      checkChartInk(arrived);
      assert.equal(arrived.time, arrived.latest.arrived_at, "Zero ETA must be stamped at the actual browser arrival");
      assert.equal(arrived.label, "0.0 s");
      assert.ok(arrived.latest.placed_at == null, "Vehicle arrival must precede operator unloading");
      assert.equal(arrived.phase, "awaiting-unload");
      await checkShiftCounters([0,1,0]);
      assert.match(arrived.phaseLabel, /waiting to unload|awaiting unload/i);
      assert.equal(arrived.readingVisible,false,"Finished ETA must give way to delivery progress");
      await pressAt("#deliveryPlace");
      const placing = await until(async () => {const r=await motion(); return r.phase==="placing" && r;}, "started placement");
      assert.ok(placing.latest.placement_started_at>=placing.latest.arrived_at && placing.latest.placed_at==null);
      const placed = await until(async () => {const r=await motion(); return r.phase==="placed" && r;}, "completed placement");
      assert.ok(placed.latest.placed_at>placed.latest.placement_started_at);
      assert.match(placed.phaseLabel,/placed/i);
      await checkShiftCounters([0,0,1]);
    }
    await pressAt("#fleetRoster [data-fleet-vehicle='scout']");
    const other = await until(async () => {const r = await motion(); return r.vehicle === "scout" && r;}, "selected stationary Scout");
    checkEmptyChart(other);
    assert.equal(other.order, null);
    assert.equal(other.points.length, 0, "New selection retained a moving forklift trace");
    assert.match(other.label, /—/);
    assert.equal(other.scope, "selected");
    assert.ok(!other.command.includes("#"+travelling.latest.seq), "Unassigned Scout inherited a forklift decision");
    await scope("fleet");
    assert.ok((await motion()).command.includes("#"+travelling.latest.seq), "Whole factory lost its latest order");
    await pressAt("#fleetReset");
    const cleared = await until(async () => {const r = await motion(); return !r.latest && !r.paused && r.vehicle === r.selected && r;}, "cleared shift");
    assert.equal(cleared.order, null);
    checkEmptyChart(cleared);
    assert.equal(cleared.points.length, 0);
    assert.equal(cleared.scope, "selected");
    assert.ok(!cleared.command.includes("#") && !(await fleetOrderIds()).length, "Old shift commands survived a reset");

    await activate("deliverySend");
    await until(() => evaluate("squareFleetInspection().history.length===1"),"first concurrent order");
    await choose("deliveryTo","packing");
    await activate("deliverySend");
    await until(() => evaluate("squareFleetInspection().history.length===2"),"second concurrent order");
    await pressAt("#fleetPause");
    const orders = await orderRows();
    assert.deepEqual(orders.map(o=>[o.vehicle,o.from,o.to,o.arrived_at==null]),
      [["forklift","packing","shipping",true],["forklift-2","storage","packing",true]]);
    const replies = [];
    for (const order of orders) {
      await pressAt(`#fleetRoster [data-fleet-vehicle="${order.vehicle}"]`);
      const active = await until(async () => {const r=await motion();return r.order===order.order && r.vehicle===order.vehicle && r;},
        "selected " + order.vehicle);
      assert.ok(active.routeLabel.includes("Order "+order.order));
      assert.match(active.routeLabel,new RegExp(order.from + ".*" + order.to, "i"));
      replies.push(await selectedReply(order));
    }
    await scope("fleet");
    assert.deepEqual(await fleetOrderIds(),[2,1],"Full fleet view must retain both replies in descending order");
    if (proof && width!==320) {
      const view = touch ? "phone" : "desktop", file = view + "-orders.jpg";
      await evaluate(`(() => {const panel=document.getElementById("motionMonitor");
        panel.querySelector(".commandFeedList").scrollTop=0;panel.scrollIntoView({block:"center",behavior:"instant"});})()`);
      const frame = Buffer.from((await cdp("Page.captureScreenshot",{format:"jpeg",quality:92})).data,"base64");
      photos.set(file,frame);
      proof.views[view].concurrent = {file,sha256:sha(frame),scope:(await motion()).scope,
        orders,replies,fleet_orders:await fleetOrderIds()};
    }
    await scope("selected");
    await pressAt("#fleetReset");
    if (!touch) {
      await pressAt("#deliveryAdvanced > summary");
      await choose("fleetVehicle","forklift");
      await choose("fleetCargo","travel");
      await choose("fleetDestination","service");
      await pressAt("#fleetAssign");
      const denied = await until(async () => {const r=await motion(); return r.phase==="held" && r.latest?.decision==="HOLD" && r;},
        "actual recorded forklift refusal");
      checkEmptyChart(denied);
      const refusal = await selectedReply(denied.latest);
      assert.deepEqual([refusal.seq,refusal.reason],[95,"INCOMPATIBLE"]);
      // Simulate a disconnected presenter: there is no native reply to record or display.
      await evaluate("window.squarePresenterRoute = () => new Promise(resolve => {window.testDisconnect = () => resolve(null);})");
      await choose("fleetDestination","shipping");
      await pressAt("#fleetAssign");
      const pending = await until(async () => {const r = await motion(); return r.phase==="requesting" && r;}, "request pending");
      assert.ok(pending.order==null && !(await fleetOrderIds()).length);
      await evaluate("testDisconnect()");
      const missing = await until(async () => {const r = await motion(); return r.phase==="unavailable" && r;}, "unavailable presenter");
      assert.ok(missing.order==null && !(await fleetOrderIds()).length);
      assert.equal((await orderRows()).length,1,"A disconnected presenter cannot create a QNX decision");
      await evaluate("delete window.testDisconnect; delete window.squarePresenterRoute");
      if(proof) proof.views.desktop.refusal={order:denied.latest,reply:refusal};
    }
    console.log("PASS", width + "x" + height, touch ? "touch emulation" : "keyboard", JSON.stringify({
      assignment:before.assignments[0], map:[before.width, before.height], expanded:[large.width, large.height],
      restore_scroll_delta:restored.top - topAtExpand, tour_target:target, trace_points:travelling.points.length,
      selected_eta_s:travelling.eta, command:travelling.latest.seq}));
  }
  assert.deepEqual(exceptions, []);
});
if (proof) {
  assert.equal(sha(await readFile(fileURLToPath(url))), proof.application_sha256, "Map changed during recording");
  await mkdir(photoDirectory, {recursive:true});
  for (const [name, frame] of photos) await writeFile(join(photoDirectory, name), frame);
  await writeFile(join(photoDirectory, "browser.json"), JSON.stringify(proof, null, 2) + "\n");
  await verifyPhotos(photoDirectory, fileURLToPath(url));
}
