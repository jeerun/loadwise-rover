// Read actual browser shift logs through the release viewer, over file: and loopback HTTP.
// node operator_ui/check_shift_review.mjs PYTHON CHROME [STAGED_DIST]
// node operator_ui/check_shift_review.mjs --check
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir, mkdtemp, readFile, rm, rmdir, writeFile} from "node:fs/promises";
import {createServer} from "node:http";
import {tmpdir} from "node:os";
import path from "node:path";
import {fileURLToPath, pathToFileURL} from "node:url";
import {until, withBrowser} from "./chromium.mjs";

const root = fileURLToPath(new URL("../", import.meta.url));
const base = "results/endurance-review/factory-square";
const out = path.join(root, base, "usability/shift-review");
const page = "submission/Shift-Review.html";
const sha = bytes => createHash("sha256").update(bytes).digest("hex");
const pageBytes = await readFile(path.join(root, page));
const sources = {
  two: base + "/usability/shift-log.json",
  film: base + "/first-delivery/shift-log.json",
  older: base + "/usability/online/shift-log.json",
  waiting: base + "/rack-slot-orders/offline/phone-shift.json",
};
const logs = {}, hashes = {};
for (const [name, file] of Object.entries(sources)) {
  const bytes = await readFile(path.join(root, file));
  logs[name] = JSON.parse(bytes);
  hashes[file] = sha(bytes);
}
const receiptPath = path.join(out, "browser.json");
const profiles = {desktop:[1440,900],phone:[390,844]};
const literal = "Spare <b>bolts</b> & spacers";
const places = {packing:"Packing D",shipping:"Shipping F",storage:"Storage A"};
const vehicles = {forklift:"Forklift 01","forklift-2":"Forklift 02"};

function checkOrder(view, order, cargoLabel = order.manifest.cargo_label) {
  assert.equal(view.selected, String(order.order));
  assert.equal(view.vehicle, vehicles[order.vehicle]);
  assert.equal(view.route, places[order.from] + " → " + places[order.to]);
  assert.equal(view.phase, order.phase === "arrived" ? "Awaiting placement" : "Placed");
  assert.ok(view.cargo.includes(cargoLabel));
  assert.ok(view.cargo.includes(String(order.manifest.mass_kg)));
  assert.equal(view.mode, "Recorded QNX");
  assert.equal(view.sequence.match(/\d+/)?.[0], String(order.qnx.sequence));
  assert.ok(view.decision.includes(order.qnx.decision));
  assert.ok(view.run.includes(order.qnx.run_id));
  assert.equal(view.overflow, 0);
  for (const key of ["requested_s","arrived_s","placed_s"]) {
    const value = order.timeline[key];
    assert.equal(view.timeline[key].seconds, value);
    if (value === null) assert.doesNotMatch(view.timeline[key].text, /\d/);
    else {
      const shown = view.timeline[key].text.match(/\d+(?:\.\d+)?/)?.[0];
      assert.ok(shown && Math.abs(Number(shown)-value) <= .000501, key + ": " + view.timeline[key].text);
    }
  }
  if (order.timeline.placement_started_s !== null) {
    const shown = view.wait.match(/\d+(?:\.\d+)?/)?.[0];
    const elapsed = order.timeline.placement_started_s - order.timeline.arrived_s;
    assert.ok(shown && Math.abs(Number(shown)-elapsed) <= .000501, "wait: " + view.wait);
  }
  if (order.phase === "placed") assert.ok(view.inventory.includes(places[order.to]));
  for (const field of ["guest_decision_ns","host_roundtrip_ns","min_clearance_m"]) {
    if (order.qnx.evidence) assert.ok(view.evidence.includes(String(order.qnx.evidence[field])));
  }
}

async function verify(record) {
  assert.equal(record.schema, "loadwise-shift-review-browser/1");
  assert.equal(record.page_sha256, sha(pageBytes));
  assert.deepEqual(record.source_sha256, hashes);
  assert.match(record.browser, /^Chrome\//);
  for (const [name, viewport] of Object.entries(profiles)) {
    const view = record.views[name];
    assert.deepEqual(view.viewport, viewport);
    assert.equal(view.protocol, name === "desktop" ? "file:" : "http:");
    assert.deepEqual(view.trusted_order_choices, ["1","2"]);
    checkOrder(view.first, logs.two.orders[0]);
    checkOrder(view.second, logs.two.orders[1]);
    assert.equal(view.first.file_sha256, hashes[sources.two]);
    assert.equal(view.second.file_sha256, hashes[sources.two]);
    assert.ok(view.second.timeline.arrived_s.seconds < view.first.timeline.arrived_s.seconds);
    assert.ok(view.second.timeline.placed_s.seconds > view.first.timeline.placed_s.seconds);
    assert.equal(view.comparison.visible, true);
    assert.ok(view.comparison.scale.includes(logs.two.captured_sim_s.toFixed(3)));
    for (const order of logs.two.orders) {
      const bar = view.comparison.rows.find(row => row.order === order.order);
      assert.ok(bar.width > 40);
      const expected = [order.timeline.arrived_s, order.timeline.placed_s];
      for (const [i, time] of expected.entries()) {
        assert.ok(Math.abs(bar.centres[i] - time / logs.two.captured_sim_s * bar.width) < 1, "Drawn marker on shared shift clock");
        assert.equal(bar.labels[i], (i ? "Placement " : "Arrival ") + time.toFixed(3) + " s");
      }
    }
    checkOrder(view.film, logs.film.orders[0]);
    assert.equal(view.film.file_sha256, hashes[sources.film]);
    assert.equal(view.film_has_comparison, false);
    assert.deepEqual(view.film_order_ids, ["1"]);
    assert.deepEqual(view.exceptions, []);
    assert.deepEqual(view.additional_http_requests, []);
    const image = await readFile(path.join(out, name+".jpg"));
    assert.equal(sha(image), view.screenshot_sha256);
    assert.ok(image.length > 1000 && image.readUInt16BE() === 0xffd8);
  }
  const uploads = record.imports;
  assert.equal(logs.older.orders[1].qnx.evidence, undefined);
  checkOrder(uploads.older, logs.older.orders[1]);
  assert.equal(uploads.older.file_sha256, hashes[sources.older]);
  assert.match(uploads.older.evidence, /not recorded|not included|not available|unavailable|no .*evidence/i);
  checkOrder(uploads.waiting, logs.waiting.orders[0]);
  assert.equal(uploads.waiting.file_sha256, hashes[sources.waiting]);
  assert.match(uploads.waiting.inventory, /no |not |await|pending|aboard/i);
  assert.ok(uploads.error.trim());
  assert.deepEqual(uploads.after_error, uploads.waiting);
  checkOrder(uploads.literal, logs.film.orders[0], literal);
  assert.equal(uploads.literal_markup, false);
  assert.equal(uploads.cleared_error, true);
  assert.match(uploads.older.source_note, /from your file/i);
  assert.match(record.views.desktop.film.source_note, /recorded example/i);
}

const [python, chrome, stage] = process.argv.slice(2);
if (python === "--check") {
  await verify(JSON.parse(await readFile(receiptPath)));
} else {
  assert.ok(python && chrome, "Pass PYTHON CHROME [STAGED_DIST] or --check");
  const served = stage ? await readFile(path.resolve(stage, page)) : pageBytes;
  assert.equal(sha(served), sha(pageBytes), "Staged review differs from the generated standalone page");
  const server = createServer((req, res) => {
    if (new URL(req.url,"http://127.0.0.1").pathname === "/loadwise-rover/"+page) {
      res.writeHead(200, {"Content-Type":"text/html; charset=utf-8"});
      res.end(served);
    } else {
      res.writeHead(404);
      res.end();
    }
  });
  await new Promise(resolve => server.listen(0, "127.0.0.1", resolve));
  const httpUrl = "http://127.0.0.1:"+server.address().port+"/loadwise-rover/"+page;
  const temp = await mkdtemp(path.join(tmpdir(), "loadwise-log-review-"));
  try {
    const bad = path.join(temp, "invalid.json"), custom = path.join(temp, "literal.json");
    const edited = structuredClone(logs.film);
    edited.orders[0].manifest.cargo_label = literal;
    edited.station_inventory[0].cargo_label = literal;
    await writeFile(custom, JSON.stringify(edited));
    await writeFile(bad, "{");
    await mkdir(out, {recursive:true});
    const record = {schema:"loadwise-shift-review-browser/1",page_sha256:sha(pageBytes),source_sha256:hashes,
      scope:"Chrome on the workstation. The phone profile emulates a 390 px touch viewport. Import tests read local files.",views:{}};
    await withBrowser(python,chrome,async ({cdp,evaluate,onEvent,exceptions,info}) => {
      record.browser = info.product;
      await cdp("Network.enable");
      const requests = [];
      onEvent("Network.requestWillBeSent", ({request,type}) => {
        if (!/^https?:/.test(request.url)) return;
        const pageRequest = type==="Document" && [httpUrl,httpUrl+"?example=first-delivery"].includes(request.url);
        const favicon = request.url === new URL("/favicon.ico",httpUrl).href;
        if (request.method !== "GET" || (!pageRequest && !favicon)) requests.push(request.url);
      });
      const snapshot = () => evaluate(`(() => {
        const text = id => document.getElementById(id).textContent.trim();
        const timeline = {};
        for(const row of document.querySelectorAll('#timeline [data-event]')) {
          const time = row.querySelector('time'), value = row.querySelector('.timeValue');
          timeline[row.dataset.event] = {seconds:time ? Number(row.dataset.seconds ?? time.dataset.seconds) : null,
            text:(value || time)?.textContent.trim() || ''};
        }
        return {selected:document.querySelector('#shiftOrders [aria-pressed=true]')?.dataset.order, file_sha256:text('sourceHash'),
          source_note:text('sourceNote'),
          vehicle:text('vehicleName'),route:text('routeTitle'),phase:text('orderPhase'),cargo:text('orderCargo'),
          decision:text('qnxDecision'),mode:text('qnxMode'),sequence:text('qnxSequence'),run:text('qnxRun'),evidence:text('qnxEvidence'),
          inventory:text('inventory'),wait:text('waitTime'),timeline,overflow:Math.max(0,document.documentElement.scrollWidth-innerWidth)};
      })()`);
      async function chooseOrder(number, touch) {
        const selector = '#shiftOrders [data-order="'+number+'"]';
        const pt = await evaluate(`(() => {const b=document.querySelector(${JSON.stringify(selector)});
          b.focus({preventScroll:true}); b.scrollIntoView({block:'center',behavior:'instant'});
          const r=b.getBoundingClientRect(), x=r.x+r.width/2, y=r.y+r.height/2;
          return b.contains(document.elementFromPoint(x,y)) ? {x,y} : null;})()`);
        assert.ok(pt, "Order button covered: "+number);
        if (touch) {
          await cdp("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[pt]});
          await cdp("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});
        } else {
          const key = {key:"Enter",code:"Enter",windowsVirtualKeyCode:13};
          await cdp("Input.dispatchKeyEvent",{type:"keyDown",text:"\r",...key});
          await cdp("Input.dispatchKeyEvent",{type:"keyUp",...key});
        }
        await until(() => evaluate(`document.querySelector('#shiftOrders [aria-pressed=true]')?.dataset.order === '${number}'`),
          "selection of order "+number,5000);
        return snapshot();
      }
      async function open(url) {
        await cdp("Page.navigate",{url});
        await until(() => evaluate(`location.href===${JSON.stringify(url)} && document.readyState==='complete'
          && !!document.querySelector('#shiftOrders button')`), "ready review at "+url,6000);
      }
      async function upload(file, expected) {
        const {root:doc} = await cdp("DOM.getDocument");
        const {nodeId} = await cdp("DOM.querySelector",{nodeId:doc.nodeId,selector:"#shiftFile"});
        await cdp("DOM.setFileInputFiles",{nodeId,files:[file]});
        await until(() => evaluate(expected), "file selection: "+path.basename(file),5000);
      }
      for (const [name,[width,height]] of Object.entries(profiles)) {
        const touch = name === "phone", url = touch ? httpUrl : pathToFileURL(path.join(root,page)).href;
        await cdp("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile:touch});
        await cdp("Emulation.setTouchEmulationEnabled",{enabled:touch});
        const firstError = exceptions.length, firstRequest = requests.length;
        await open(url);
        await evaluate(`window.reviewClicks=[]; document.addEventListener('click',e=>{
          const b=e.target.closest('#shiftOrders button'); if(b && e.isTrusted) window.reviewClicks.push(b.dataset.order);
        },true)`);
        const view = record.views[name] = {viewport:[width,height],protocol:new URL(url).protocol};
        view.first = await chooseOrder(1,touch);
        view.second = await chooseOrder(2,touch);
        view.trusted_order_choices = await evaluate("window.reviewClicks");
        view.comparison = await evaluate(`({
          visible:!!document.getElementById('compareKey').getClientRects().length,
          scale:document.getElementById('sharedScale').innerText,
          rows:[...document.querySelectorAll('#shiftOrders button')].map(button => {
            const track = button.querySelector('.clock-strip').getBoundingClientRect();
            const centres = ['.arrival-mark','.placed-mark'].map(name=>{
              const rect=button.querySelector(name).getBoundingClientRect();return rect.x+rect.width/2-track.x;
            });
            return {order:Number(button.dataset.order),width:track.width,centres,
              labels:[...button.querySelectorAll('.clock-values [aria-label]')].map(t=>t.getAttribute('aria-label'))};
          })})`);
        await evaluate(touch ? "document.getElementById('shiftDetail').scrollIntoView({block:'start',behavior:'instant'})" : "scrollTo(0,0)");
        await evaluate("new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)))");
        const image = Buffer.from((await cdp("Page.captureScreenshot",{format:"jpeg",quality:91,fromSurface:true})).data,"base64");
        await writeFile(path.join(out,name+".jpg"),image);
        view.screenshot_sha256 = sha(image);
        await open(url+"?example=first-delivery");
        view.film = await snapshot();
        view.film_order_ids = await evaluate("[...document.querySelectorAll('#shiftOrders button')].map(x=>x.dataset.order)");
        view.film_has_comparison = await evaluate("!!document.querySelector('#compareKey:not([hidden]),#shiftOrders .clock-strip')");
        assert.equal(await evaluate("document.getElementById('shiftSource').value"),"first-delivery");
        if (touch) {
          const imports = record.imports = {};
          await upload(path.join(root,sources.older),"document.getElementById('shiftSource').value==='imported' && document.querySelectorAll('#shiftOrders button').length===2");
          imports.older = await chooseOrder(2,true);
          await upload(path.join(root,sources.waiting),"document.getElementById('orderPhase').textContent.trim()==='Awaiting placement'");
          imports.waiting = await snapshot();
          await upload(bad,"!!document.getElementById('shiftError').innerText.trim()");
          imports.error = await evaluate("document.getElementById('shiftError').innerText.trim()");
          imports.after_error = await snapshot();
          await upload(custom,`document.getElementById('orderCargo').textContent.includes(${JSON.stringify(literal)})`);
          imports.literal = await snapshot();
          imports.literal_markup = await evaluate("!!document.querySelector('#orderCargo b')");
          imports.cleared_error = await evaluate("!document.getElementById('shiftError').innerText.trim() || !document.getElementById('shiftError').getClientRects().length");
        }
        view.exceptions = exceptions.slice(firstError);
        view.additional_http_requests = requests.slice(firstRequest);
      }
    });
    await verify(record);
    await writeFile(receiptPath, JSON.stringify(record,null,2)+"\n");
  } finally {
    await new Promise(resolve=>server.close(resolve));
    for (const fixture of ["invalid.json", "literal.json"]) await rm(path.join(temp,fixture),{force:true});
    await rmdir(temp);
  }
}
console.log("PASS shift review: two orders, source-specific times and route replies, film example, local imports and recovery");
