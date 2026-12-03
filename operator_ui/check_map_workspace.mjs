// Exercise the operator map on an actual dispatched order. Point the last argument
// at a loopback staged wrapper to check the same interaction after online assembly.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir, readFile, writeFile} from "node:fs/promises";
import {join, resolve} from "node:path";
import {fileURLToPath, pathToFileURL} from "node:url";
import {until, withBrowser} from "./chromium.mjs";

const [python, chrome, entry = "submission/Fleet-Orders.html", photoDirectory] = process.argv.slice(2);
const sha = bytes => createHash("sha256").update(bytes).digest("hex");
const telemetryDir = "results/endurance-review/factory-square/usability/telemetry";
const routeFile = "results/endurance-v2/square-dispatch/report.json";
async function verifyPhotos(directory, application) {
  const saved = JSON.parse(await readFile(join(directory, "browser.json"), "utf8"));
  const corpus = JSON.parse(await readFile(routeFile, "utf8"));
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
  }
}
if (python === "--check") {
  await verifyPhotos(chrome || telemetryDir, "submission/Fleet-Orders.html");
  console.log("PASS saved desktop and phone map telemetry, browser ETA arithmetic and native QNX command identities");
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
    label:panel.querySelector(".motionReadout").textContent.trim(), latest:fleet.history.at(-1),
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
    return {x, y, usable:!el.disabled && r.width > 0 && r.height > 0 && x >= 0 && y >= 0 &&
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
      assert.ok(p.usable, width + "px: obstructed " + id);
      if (!touch) return key("Enter", 13);
      await cdp("Input.dispatchTouchEvent", {type:"touchStart", touchPoints:[{x:p.x, y:p.y}]});
      await cdp("Input.dispatchTouchEvent", {type:"touchEnd", touchPoints:[]});
    }
    const idle = await motion();
    assert.ok(idle.open && idle.vehicle === idle.selected && idle.actualEta === null);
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
    }
    await pressAt("#fleetRoster [data-fleet-vehicle='scout']");
    const other = await until(async () => {const r = await motion(); return r.vehicle === "scout" && r;}, "selected stationary Scout");
    checkEmptyChart(other);
    assert.equal(other.order, null);
    assert.equal(other.points.length, 0, "New selection retained a moving forklift trace");
    assert.match(other.label, /—/);
    assert.ok(other.command.includes(String(travelling.latest.seq)), "Fleet-wide QNX feed lost the most recent order");
    await pressAt("#fleetReset");
    const cleared = await until(async () => {const r = await motion(); return !r.latest && !r.paused && r.vehicle === r.selected && r;}, "cleared shift");
    assert.equal(cleared.order, null);
    checkEmptyChart(cleared);
    assert.equal(cleared.points.length, 0);
    assert.match(cleared.command, /no decisions yet/i, "Old shift commands survived a reset");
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
