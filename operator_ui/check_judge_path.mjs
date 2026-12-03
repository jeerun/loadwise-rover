// Walk the five-minute judge path of docs/JUDGES.md on the offline control room, the QNX proof and the replay of the
// registered LWFC shift, on a desktop and a phone, pressing the real controls. Every bold label in that section must be
// a control or heading the walk saw. This exercises browser JavaScript only: the routes it replays are recorded QNX
// decisions, and the factory shift is a recorded QNX guest run.
//
//   node operator_ui/check_judge_path.mjs <python> <chrome> [out]    walk the path and write out/judge-path.json
//   node operator_ui/check_judge_path.mjs --check [out]              verify the saved walk against the pages and the guide
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {existsSync} from "node:fs";
import {mkdir, readFile, writeFile} from "node:fs/promises";
import path from "node:path";
import {fileURLToPath, pathToFileURL} from "node:url";
import {until, withBrowser} from "./chromium.mjs";

const root = path.resolve(fileURLToPath(new URL("../", import.meta.url)));
const [first, second, third] = process.argv.slice(2);
const checking = first === "--check";
const out = path.resolve(root, (checking ? second : third) || "results/web-sweep");
const receiptPath = path.join(out, "judge-path.json");
const schema = "loadwise-judge-path/1";
const pages = {orders: "submission/Fleet-Orders.html", proof: "submission/QNX-Coverage.html", control: "submission/Factory-Control.html"};
const controlRun = JSON.parse(/<script id="runData" type="application\/json">([\s\S]*?)<\/script>/.exec(await readFile(path.join(root, pages.control), "utf8"))[1]).run;
const sha = bytes => createHash("sha256").update(bytes).digest("hex");
const routes = JSON.parse(await readFile(path.join(root, "results/endurance-v2/square-dispatch/report.json"), "utf8"));
const matrix = JSON.parse(await readFile(path.join(root, "results/endurance-v2/shipping-pallet-matrix/report.json"), "utf8")).cases["F-N2-L3-B5"];
const normal = text => String(text).replace(/\s+/g, " ").replace(/\s*[→↗↘]\s*$/u, "").trim();

// The guide's path is the section headed "Five-minute path". Its bold phrases name controls, headings or labels;
// "A → B" names a control inside the dialog opened by A.
async function guideLabels() {
  const guide = await readFile(path.join(root, "docs/JUDGES.md"), "utf8");
  const section = guide.split(/^## /m).find(part => part.startsWith("Five-minute path"));
  assert.ok(section, "docs/JUDGES.md needs a '## Five-minute path' section");
  return [...new Set([...section.matchAll(/\*\*(.+?)\*\*/g)].flatMap(m => m[1].split(" → ")).map(normal))];
}

async function hashes() {
  const result = {};
  for (const [key, file] of Object.entries(pages)) result[key] = sha(await readFile(path.join(root, file)));
  return result;
}

async function verify(receipt) {
  assert.equal(receipt.schema, schema);
  assert.deepEqual(receipt.pages, await hashes(), "The pages changed after the walk: rerun operator_ui/check_judge_path.mjs");
  assert.deepEqual(Object.keys(receipt.views), ["desktop", "phone"]);
  const seen = new Set(Object.values(receipt.views).flatMap(view => view.labels_seen));
  const missing = (await guideLabels()).filter(label => !seen.has(label));
  assert.deepEqual(missing, [], "Labels in the guide's five-minute path that the walk did not see");
  for (const view of Object.values(receipt.views)) {
    assert.equal(view.room.title, "Factory control room · LoadWise on QNX 8.0");
    assert.equal(view.room.proof_href, "QNX-Coverage.html");
    assert.equal(view.room.shift_href, "Factory-Control.html#incident");
    assert.ok(view.room.detail.includes(routes.run_id) && view.room.detail.includes(routes.counts.ADMIT + " admitted"));
    assert.ok(!view.room.scenarios_under_panel || view.room.panel_on_top, "The open What runs where panel must cover the Fleet scenarios summary");
    assert.equal(view.room.home_href, "Fleet-Orders.html");
    assert.deepEqual([view.shift.run, view.shift.registered, view.shift.paused_at_first_incident, view.shift.estop_shown],
      [controlRun.id, Boolean(controlRun.registered), true, true], "The control room opens the registered shift at its first incident");
    assert.ok(view.shift.decision.includes(" W ESTOP ") || view.shift.decision.includes(" D PERMIT "), "The first incident shows the QNX decision");
    assert.ok(view.shift.next_incident > view.shift.first_incident, "Next incident moves to the following incident");
    assert.ok(view.shift.returned, "The replay leads back to the control room");
    const order = view.order;
    const row = routes.cases.find(c => c.seq === order.seq);
    assert.deepEqual([order.mode, order.run_id, order.decision, order.to], ["RECORDED_QNX", routes.run_id, "ADMIT", "shipping"]);
    assert.deepEqual([row.decision, row.destination, row.origin_station], [order.decision, order.to, order.from]);
    assert.deepEqual(view.map_view, {expanded: true, restored: true, assigned_order: order.order});
    assert.equal(view.rack.slot, "F-N2-L3-B5");
    assert.ok(view.rack.open);
    assert.deepEqual([view.rack.run, view.rack.world, matrix.mode], [matrix.run_id, matrix.world_sha256, "QNX"], "The rack workcell is the recorded QNX trial");
    assert.deepEqual(view.factory_orders, ["Factory floor", "Conveyor B", "Load cartons on RT1", "Recorded shuttle"]);
    assert.equal(view.evidence.href, "Twin-Mobile-Pick.html?case=offset");
    assert.ok(view.evidence.reachable);
    assert.ok(view.proof.items > 10 && view.proof.records > 10 && view.proof.evidence_open);
    assert.equal(view.proof.routes_study, "Fleet-Orders.html");
    assert.equal(view.proof.route_check, "Shift-Review.html?view=route-check");
    assert.deepEqual([view.proof.home_text, view.proof.home_href], ["Factory control room", "Fleet-Orders.html"]);
    assert.ok(view.returned, "The QNX proof leads back to the control room");
    assert.deepEqual(view.exceptions, []);
    assert.equal(view.overflow, false);
  }
}

if (checking) {
  await verify(JSON.parse(await readFile(receiptPath, "utf8")));
  console.log("PASS saved judge path: every control named in the five-minute path exists on the current pages");
  process.exit(0);
}

const [python, chrome] = [first, second];
assert.ok(python && chrome, "Usage: node operator_ui/check_judge_path.mjs <python> <chrome> [out], or --check [out]");
const receipt = {schema, scope: "Scripted offline walk of the five-minute judge path with real pointer or touch input. " +
  "Browser JavaScript only: routes are replayed from the recorded QNX route-admission run; no QNX guest is contacted.",
  pages: await hashes(), views: {}};
const LABELS = `(() => {
  const shown = el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(el).visibility !== "hidden"; };
  const out = new Set();
  for (const el of document.querySelectorAll("button,a,summary,label,h1,h2,h3,dt,[role=tab],select")) {
    if (!shown(el)) continue;
    if (el.tagName === "SELECT") { for (const o of el.options) out.add(o.text); continue; }
    if (el.tagName === "LABEL") { const own = [...el.childNodes].filter(n => n.nodeType === 3).map(n => n.textContent).join(" "); out.add(own); }
    out.add(el.innerText);
    if (el.getAttribute("aria-label")) out.add(el.getAttribute("aria-label"));
  }
  for (const el of document.querySelectorAll("#controlRoom li, #controlRoom p")) if (shown(el)) out.add(el.innerText);
  return [...out];
})()`;
await mkdir(out, {recursive: true});
await withBrowser(python, chrome, async ({cdp, evaluate, info, exceptions}) => {
  receipt.browser = info.product;
  for (const [name, width, height, mobile] of [["desktop", 1440, 900, false], ["phone", 390, 844, true]]) {
    const view = {viewport: [width, height], input: mobile ? "emulated touch" : "mouse"};
    const labels = new Set();
    const collect = async () => { for (const text of await evaluate(LABELS)) labels.add(normal(text)); };
    await cdp("Emulation.setDeviceMetricsOverride", {width, height, deviceScaleFactor: 1, mobile});
    await cdp("Emulation.setTouchEmulationEnabled", {enabled: mobile, maxTouchPoints: mobile ? 5 : 1});
    const press = async selector => {
      const box = await evaluate(`(() => { const e = document.querySelector(${JSON.stringify(selector)}); if (!e) return null;
        e.scrollIntoView({block: "center", inline: "nearest", behavior: "instant"});
        const r = e.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2;
        return r.width > 0 && e.contains(document.elementFromPoint(x, y)) ? {x, y} : null; })()`);
      assert.ok(box, name + ": reachable " + selector);
      if (mobile) {
        await cdp("Input.dispatchTouchEvent", {type: "touchStart", touchPoints: [box]});
        await cdp("Input.dispatchTouchEvent", {type: "touchEnd", touchPoints: []});
      } else for (const type of ["mousePressed", "mouseReleased"]) await cdp("Input.dispatchMouseEvent", {type, button: "left", clickCount: 1, ...box});
    };
    const ready = () => until(() => evaluate("!!window.squareFleetInspection && !!document.getElementById('controlRoom') && !document.getElementById('deliverySend').disabled").catch(() => false), name + " control room", 60000);
    await cdp("Page.navigate", {url: "about:blank"});
    await cdp("Page.navigate", {url: pathToFileURL(path.join(root, pages.orders)).href});
    await ready();
    // 1. What the product is and where each part runs.
    await collect();
    await press("#controlRoomDetail > summary");
    await until(() => evaluate("document.getElementById('controlRoomDetail').open"), name + " what runs where");
    await collect();
    // The open panel must lie above the "Fleet scenarios" summary wherever the two overlap.
    view.room = await evaluate(`(() => { const s = document.querySelector("#deliveryScenarios > summary").getBoundingClientRect(),
      p = document.querySelector("#controlRoomDetail .crPanel").getBoundingClientRect(), x = s.left + s.width / 2, y = s.top + s.height / 2;
      const under = s.width > 0 && x >= p.left && x <= p.right && y >= p.top && y <= p.bottom;
      return {title: document.title, product: document.getElementById("controlRoomProduct").innerText,
      legend: [...document.querySelectorAll("#controlRoom .crLegend li")].map(li => li.innerText.replace(/\\s+/g, " ").trim()),
      proof_href: document.getElementById("controlRoomProof").getAttribute("href"),
      shift_href: document.getElementById("controlRoomShift").getAttribute("href"),
      home_href: document.querySelector("body > header a.brand").getAttribute("href"),
      scenarios_under_panel: under, panel_on_top: under ? Boolean(document.elementFromPoint(x, y)?.closest("#controlRoomDetail")) : null,
      detail: document.querySelector("#controlRoomDetail .crPanel").innerText}; })()`);
    await press("#controlRoomDetail > summary");
    // 2. Send the prepared pallet to Shipping F.
    assert.deepEqual(await evaluate(`[deliveryLoad.selectedOptions[0].text, deliveryTo.selectedOptions[0].text]`), ["Pallet · 33 kg", "Shipping F"]);
    await press("#deliverySend");
    const order = await until(() => evaluate("squareFleetInspection().history[0]"), name + " first order", 20000);
    view.order = {order: order.order, vehicle: order.vehicle, from: order.from, to: order.to, seq: order.seq, decision: order.decision,
      mode: order.mode, run_id: order.run_id, feedback: await evaluate("deliveryFeedback.innerText")};
    await collect();
    await press("#deliveryLocate");
    await press("#mapSizeToggle");
    const expanded = await until(() => evaluate("mapSizeToggle.getAttribute('aria-expanded') === 'true'"), name + " expanded map");
    await collect();
    await press("#mapSizeToggle");
    const restored = await until(() => evaluate("mapSizeToggle.getAttribute('aria-expanded') === 'false'"), name + " restored map");
    view.map_view = {expanded, restored, assigned_order: await evaluate("squareFleetInspection().history[0].order")};
    // 3. A rack carton opens its own recorded QNX and Gazebo trial.
    await press("#deliveryCartons");
    await until(() => evaluate("deliveryCartonDialog.open"), name + " carton dialog");
    await collect();
    const option = await evaluate(`(() => { const s = document.getElementById("deliveryCartonSlot"); s.value = "F-N2-L3-B5";
      s.dispatchEvent(new Event("change", {bubbles: true})); return s.value === "F-N2-L3-B5" ? s.selectedOptions[0].text : null; })()`);
    assert.ok(option, name + ": carton F-N2-L3-B5 is offered");
    await press("#deliveryInspect");
    await until(() => evaluate("palletWorkcellDialog.open && palletWorkcellDialog.dataset.ready === 'true'"), name + " recorded rack workcell", 30000);
    view.rack = {option, ...await evaluate(`({slot: palletWorkcellDialog.dataset.slot, open: palletWorkcellDialog.open,
      title: palletWorkcellTitle.innerText, run: palletWorkcellDialog.dataset.run, world: palletWorkcellDialog.dataset.world})`)};
    await collect();
    await press("#palletClose");
    await evaluate("deliveryCartonDialog.open && deliveryCartonDialog.close()");
    // 4. Factory orders lists the equipment workcells.
    await press("#factoryControlButton");
    await until(() => evaluate("factoryWorkcellDesk.open"), name + " factory orders");
    view.factory_orders = await evaluate(`[...document.querySelectorAll("#factoryWorkcellDesk .workcellNav button")].map(b => b.innerText.trim())`);
    await collect();
    await press("#workcellClose");
    // 5. The paired-forklift experiment is one menu away.
    await press("#deliveryEvidence > summary");
    await until(() => evaluate("deliveryEvidence.open"), name + " evidence menu");
    // The link opens a new tab, so check that a press would reach it instead of pressing it.
    view.evidence = await evaluate(`(() => { const e = mapPickupReplay, r = e.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2;
      return {text: e.innerText, href: e.getAttribute("href"), reachable: r.width > 0 && y > 0 && y < innerHeight && e.contains(document.elementFromPoint(x, y))}; })()`);
    assert.ok(view.evidence.reachable, name + ": Compare two forklift pickups is covered");
    assert.ok(existsSync(path.join(root, "submission", view.evidence.href.split("?")[0])));
    await collect();
    await press("#deliveryEvidence > summary");
    // 6. The QNX proof, and back.
    await press("#controlRoomProof");
    await until(() => evaluate("!!document.querySelector('article.coverage-item')").catch(() => false), name + " QNX proof", 30000);
    await collect();
    await press("#item-factory-routes details.evidence > summary");
    view.proof = await evaluate(`({title: document.querySelector("h1").innerText, items: document.querySelectorAll("article.coverage-item").length,
      records: document.querySelectorAll("code[data-source]").length,
      evidence_open: document.querySelector("#item-factory-routes details.evidence").open,
      routes_study: document.querySelector("#item-factory-routes a.replay").getAttribute("href"),
      route_check: document.getElementById("freshness-check").getAttribute("href"),
      home_text: document.getElementById("fleet-link").innerText.trim(), home_href: document.getElementById("fleet-link").getAttribute("href")})`);
    await collect();
    view.overflow = await evaluate("document.documentElement.scrollWidth > innerWidth + 1");
    await press("#freshness-check");
    await until(() => evaluate("document.getElementById('routeCheck')?.dataset.decision === 'ADMIT'").catch(() => false), name + " matched route replies");
    await press("#agePastLimit");
    await until(() => evaluate("document.getElementById('routeCheck').dataset.decision === 'HOLD'"), name + " held stale request");
    await cdp("Runtime.evaluate", {expression:"history.back()"});
    await until(() => evaluate("!!document.getElementById('freshness-check')").catch(() => false), name + " return to QNX proof");
    await press("#fleet-link");
    await ready();
    view.returned = (await evaluate("location.pathname")).endsWith("/submission/Fleet-Orders.html");
    view.overflow = view.overflow || await evaluate("document.documentElement.scrollWidth > innerWidth + 1");
    // 7. The registered LWFC shift opens at its first incident; Next incident moves on; the header link returns.
    await press("#controlRoomShift");
    await until(() => evaluate("!!window.factoryControl && document.readyState === 'complete'").catch(() => false), name + " factory shift", 30000);
    await collect();
    view.shift = await evaluate(`({run: factoryControl.run, registered: JSON.parse(document.getElementById("runData").textContent).run.registered,
      first_incident: factoryControl.incidents[0], paused_at_first_incident: !factoryControl.playing && factoryControl.now === factoryControl.incidents[0],
      estop_shown: !document.getElementById("estopBanner").hidden, decision: document.querySelector("#now code")?.textContent || ""})`);
    await press("#nextAlert");
    view.shift.next_incident = await evaluate("factoryControl.now");
    await press('#jump a[href="#procTitle"]');
    await press("#tab-pidin");
    await collect();
    view.overflow = view.overflow || await evaluate("document.documentElement.scrollWidth > innerWidth + 1");
    await press("#fcHome");
    await ready();
    view.shift.returned = (await evaluate("location.pathname")).endsWith("/submission/Fleet-Orders.html");
    view.exceptions = [...exceptions];
    view.labels_seen = [...labels].filter(Boolean).sort();
    receipt.views[name] = view;
    console.log(name, "order", view.order.order, view.order.vehicle, "seq", view.order.seq, view.order.decision, "·", view.proof.items, "QNX items");
  }
});
await verify(receipt);
await writeFile(receiptPath, JSON.stringify(receipt, null, 1) + "\n");
console.log("PASS five-minute judge path on desktop and phone; every guide label was on screen");
