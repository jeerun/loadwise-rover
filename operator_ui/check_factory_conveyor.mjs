// Exercise queue and receiver ownership against the two archived B workcell runs.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {mkdir, readFile, writeFile} from "node:fs/promises";
import {createHash} from "node:crypto";
import {fileURLToPath, pathToFileURL} from "node:url";
import path from "node:path";
import vm from "node:vm";
import {until, withBrowser} from "./chromium.mjs";

const root=fileURLToPath(new URL("../",import.meta.url));
const [python, chrome, address, output] = process.argv.slice(2);
const sha = bytes => createHash("sha256").update(bytes).digest("hex");
if (python === "--check" || python === "--check-public") {
  const publicCheck = python === "--check-public";
  const folder = chrome || path.join(root, "results/endurance-review/factory-square/production-b-controls", publicCheck ? "online" : "offline");
  const saved = JSON.parse(await readFile(path.join(folder, "browser.json"), "utf8"));
  const native = JSON.parse(await readFile(path.join(root, "results/endurance-v2/shelf/native-audit.json"), "utf8"));
  assert.equal(saved.standalone_sha256, sha(await readFile(path.join(root, "submission/Fleet-Orders.html"))));
  assert.equal(saved.screenshot_sha256, sha(await readFile(path.join(folder, "fleet-outfeed.jpg"))));
  assert.equal(saved.source.startsWith("https://"), publicCheck);
  assert.deepEqual(saved.viewport, [390,844]);
  const {order, empty_relocation:move, blocked_receiver:blocked, delivered} = saved;
  assert.equal(saved.first_blocker, move.vehicle);
  assert.deepEqual([move.from,move.to,move.decision,move.manifest.cargo_id], ["conveyor","shipping","ADMIT","travel"]);
  assert.deepEqual([order.to,order.decision,order.manifest.cargo_id,order.manifest.mass_kg], ["conveyor","ADMIT","parts-case",30]);
  assert.ok(order.arrived_at <= order.placement_started_at && order.placement_started_at < order.placed_at);
  assert.deepEqual(saved.fleet_receipts, [order.order]);
  const job = "Fleet order " + order.order;
  assert.deepEqual(blocked.queued,[job]);
  assert.ok(blocked.blocked && !blocked.sample.belt && !blocked.sample.pusher);
  assert.equal(blocked.sample.run_id,native.trials.occupied.run_id);
  assert.equal(blocked.sample.reason,"SHELF_OCCUPIED");
  assert.equal(delivered.receiver, job);
  assert.equal(delivered.sample.run_id, native.trials.conveyor.run_id);
  assert.equal(delivered.sample.t, Number(native.trials.conveyor.first_complete_s.toFixed(2)));
  assert.equal(delivered.sample.reason,"OUTBOUND_RECEIVED");
  console.log("PASS saved conveyor, real fleet relocation and handoff, native identities and captured view.");
  process.exit(0);
}
const makeRecord="import json; from operator_ui.factory_conveyor_control import conveyor_record; print(json.dumps(conveyor_record()))";
const record=JSON.parse(execFileSync(process.argv[2] || "python",["-c",makeRecord],{cwd:root,encoding:"utf8"}));
const window={};
vm.runInNewContext(await readFile(new URL("static/factory_conveyor_control.js",import.meta.url),"utf8"),{window});
const line=window.LoadWiseConveyor.create(record);
const case1={id:"E-14",mass_kg:30}, case2={id:"E-15",mass_kg:30};
assert.equal(line.snapshot().phase,"Ready");
assert.equal(line.release(),false);
assert.equal(line.enqueue({...case1,mass_kg:85}),false);
assert.equal(line.enqueue(case1),true);
assert.equal(line.enqueue(case1),false);
assert.equal(line.enqueue(case2),true);
assert.equal(line.snapshot().sample.reason,"DOCK_SETTLING");
for(const [seconds,reason] of [[.1,"DRIVE_RECEIVER"],[6.22,"VERIFY_RETENTION"],[2.53,"OUTFEED_DRIVE"]]){
  line.advance(seconds);
  assert.equal(line.snapshot().sample.reason,reason);
}
const s=line.snapshot();
assert.ok(s.sample.belt && s.sample.retained && s.sample.contact);
assert.equal(s.sample.pusher,false);
line.hold();
line.advance(23);
assert.equal(line.snapshot().elapsed_s,s.elapsed_s);
assert.equal(line.snapshot().phase,"Held");
line.resume();
line.advance(30);
let waiting=line.snapshot();
assert.equal(waiting.receiver,case1.id);
assert.equal(waiting.active,null);
assert.equal(waiting.completed,1);
assert.ok(waiting.blocked);
assert.equal(waiting.queued[0],case2.id);
assert.equal(waiting.sample.run_id,record.trial.occupied.run_id);
assert.equal(waiting.sample.reason,"SHELF_OCCUPIED");
assert.ok(!waiting.sample.belt && !waiting.sample.pusher);
line.advance(400);
assert.equal(line.snapshot().completed,1);
line.hold();assert.equal(line.release(),false);line.resume();
assert.ok(line.release());
assert.equal(line.snapshot().active,case2.id);
line.advance(record.trial.clear.complete_s);
assert.equal(line.snapshot().receiver,case2.id);
assert.equal(line.snapshot().sample.reason,"OUTBOUND_RECEIVED");
assert.equal(line.snapshot().completed,2);
assert.ok(line.release());
assert.equal(line.enqueue(case2),false);
line.hold();
for(let i=0;i<line.snapshot().capacity;i++)assert.ok(line.enqueue());
assert.equal(line.enqueue(),false);
assert.equal(line.snapshot().active,null);
line.resume();
assert.ok(line.snapshot().active);
console.log("PASS Production B queue, both native evidence joins, hold/resume, retained receiver and finite capacity.");

// Optional end-to-end check. Use real operator input and let the map's clock advance the line.
if (chrome) await withBrowser(python, chrome, async ({cdp, evaluate, exceptions, info, onEvent}) => {
  const url = address || pathToFileURL(path.join(root, "submission/Fleet-Orders.html")).href;
  const expected = sha(await readFile(path.join(root, "submission/Fleet-Orders.html")));
  let responseId;
  await cdp("Network.enable", {maxResourceBufferSize:32000000,maxTotalBufferSize:64000000});
  onEvent("Network.responseReceived",e=>{
    if(e.type==="Document" && /\/Fleet-Orders(?:\.html)?$/i.test(new URL(e.response.url).pathname)) responseId=e.requestId;
  });
  await cdp("Emulation.setDeviceMetricsOverride", {width:390, height:844, deviceScaleFactor:1, mobile:true});
  await cdp("Emulation.setEmulatedMedia", {features:[{name:"prefers-reduced-motion",value:"reduce"}]});
  await cdp("Page.navigate", {url});
  await until(() => evaluate("!!window.factoryWorkcells"), "factory placement controls", 45000);
  assert.ok(responseId, "Observed the fleet document response");
  const response = await cdp("Network.getResponseBody",{requestId:responseId});
  const bytes = Buffer.from(response.body, response.base64Encoded ? "base64" : "utf8");
  const actual = new URL(url).protocol==="file:" ? sha(bytes) : bytes.toString("utf8").match(/data-offline-sha256="([0-9a-f]{64})"/)?.[1];
  assert.equal(actual, expected, "Opened fleet application must match the current offline artifact");
  const state = () => evaluate("window.factoryWorkcells.inspection().conveyor");
  const text = selector => evaluate("document.querySelector(" + JSON.stringify(selector) + ").textContent");
  async function press(selector) {
    const point = await evaluate("(" + (function(selector) {
      const button = document.querySelector(selector);
      if (!button || button.disabled) return null;
      button.scrollIntoView({block:"center", behavior:"instant"});
      const rect = button.getBoundingClientRect(), x = rect.x + rect.width / 2, y = rect.y + rect.height / 2;
      return button.contains(document.elementFromPoint(x, y)) ? {x,y} : null;
    }).toString() + ")(" + JSON.stringify(selector) + ")");
    assert.ok(point, "Visible and unobstructed operator control " + selector);
    await cdp("Input.dispatchMouseEvent", {type:"mousePressed",button:"left",clickCount:1,...point});
    await cdp("Input.dispatchMouseEvent", {type:"mouseReleased",button:"left",clickCount:1,...point});
  }
  const action = key => press('.factoryConveyor [data-action="' + key + '"]');
  await press("#factoryControlButton");
  await press('.workcellNav [data-workcell="conveyor"]');
  await until(() => evaluate("!!document.querySelector('.factoryConveyor [data-action=queue]')"), "line mounted");
  await action("queue");
  await action("queue");
  await action("hold");
  const frozen = await state();
  assert.equal(frozen.held, true);
  await new Promise(r => setTimeout(r, 350));
  assert.equal((await state()).elapsed_s, frozen.elapsed_s);
  await action("hold");
  await until(async () => (await state()).blocked, "measured clear cycle then occupied receiver", 45000);
  await press('.factoryConveyor [data-section="belt"]');
  assert.match(await text(".factoryConveyor [data-detail]"), /withheld the belt permit/i);
  assert.equal((await state()).sample.reason, "SHELF_OCCUPIED");
  const done = await state();
  assert.equal(done.completed, 1);
  console.log("Operator hold and occupied-line refusal confirmed.");
  await action("release");
  assert.equal((await state()).active, done.queued[0]);
  assert.equal(await evaluate("document.getElementById('factoryWorkcellDesk').scrollWidth <= document.getElementById('factoryWorkcellDesk').clientWidth + 1"), true);
  // Now bring in an actual fleet order. It reaches the occupied line behind the two local cases.
  await press("#workcellCaseDelivery");
  assert.deepEqual(await evaluate("[document.getElementById('deliveryLoad').value,document.getElementById('deliveryTo').value]"), ["parts-case","conveyor"]);
  await press("#deliverySend");
  const order = await until(() => evaluate("squareFleetInspection().history.find(o=>o.to==='conveyor' && o.decision==='ADMIT')"), "B order accepted");
  console.log("Accepted order " + order.order + " for " + order.vehicle + " to " + order.to + ".");
  await press("#deliveryAdvanced > summary");
  await evaluate("document.getElementById('fleetRate').focus()");
  for(const type of ["rawKeyDown","keyUp"]) await cdp("Input.dispatchKeyEvent", {type,key:"End",code:"End",windowsVirtualKeyCode:35});
  assert.equal(await evaluate("document.getElementById('fleetRate').value"), "12");
  await press("#deliveryAdvanced > summary");
  const incoming = await until(() => evaluate("squareFleetInspection().vehicles.find(v=>v.id===" +
    JSON.stringify(order.vehicle) + " && v.wait_for==='carrier-2')"),"incoming carrier waits for parked CV2");
  assert.equal(incoming.state,"Waiting");
  await press("#factoryControlButton");
  await press('.workcellNav [data-workcell="conveyor"]');
  await press("#workcellClearBerth");
  const releaseOrder = await until(() => evaluate("squareFleetInspection().history.find(o=>o.vehicle==='carrier-2' && o.from==='conveyor' && o.manifest?.cargo_id==='travel')"),"empty carrier relocation");
  assert.equal(releaseOrder.decision,"ADMIT");
  assert.equal(releaseOrder.to,"shipping");
  console.log("Relocating empty CV2 through admitted route " + releaseOrder.seq + ".");
  await press("#workcellClose");
  const handoff = '#deliveryHandoffs button[data-handoff-order="' + order.order + '"]';
  let lastReport = 0;
  await until(async () => {
    if (Date.now() - lastReport > 10000) {
      lastReport = Date.now();
      const progress = await evaluate("(()=>{const s=squareFleetInspection(),v=s.vehicles.find(a=>a.id===" + JSON.stringify(order.vehicle) + ");return [s.time_s,v.state,v.eta_remaining_s,v.wait_for,v.place_option]})()");
      console.log("Carrier progress",progress);
    }
    return evaluate("document.querySelector(" + JSON.stringify(handoff) + ")?.disabled===false");
  }, "carrier arrived for handoff", 70000);
  await press(handoff);
  const receipt = await until(async () => {
    const shift = await evaluate("factoryWorkcells.inspection()");
    return shift.received_orders.includes(order.order) && shift.conveyor.blocked ? shift : false;
  }, "the completed fleet placement entering the occupied line");
  const job = "Fleet order " + order.order;
  assert.deepEqual(receipt.received_orders, [order.order]);
  assert.deepEqual(receipt.conveyor.queued, [job]);
  assert.equal(receipt.conveyor.receiver, done.queued[0]);
  const placed = await evaluate("squareFleetInspection().history.find(o=>o.order===" + Number(order.order) + ")");
  assert.ok(placed.arrived_at <= placed.placement_started_at && placed.placement_started_at < placed.placed_at);
  assert.equal(placed.manifest.cargo_id, "parts-case");
  await press("#factoryControlButton");
  await press('.workcellNav [data-workcell="conveyor"]');
  await action("release");
  assert.equal((await state()).active, job);
  const delivered = await until(async () => {
    const s = await state();
    return s.receiver === job ? s : false;
  }, "fleet case at the end of the conveyor", 45000);
  assert.equal(delivered.completed, 3);
  assert.equal(delivered.sample.run_id, record.trial.clear.run_id);
  assert.equal(delivered.sample.reason, "OUTBOUND_RECEIVED");
  await press('.factoryConveyor [data-section="outfeed"]');
  if (output) {
    await mkdir(output, {recursive:true});
    await evaluate("document.getElementById('factoryWorkcellDesk').scrollTo({top:0,behavior:'instant'})");
    const screenshot=Buffer.from((await cdp("Page.captureScreenshot",{format:"jpeg",quality:88})).data, "base64");
    await writeFile(path.join(output,"fleet-outfeed.jpg"),screenshot);
    const report={browser:info.product,viewport:[390,844],scope:"Scripted browser practice linked to archived QNX and Gazebo transfer decisions.",
      source:new URL(url).protocol === "file:" ? "standalone export" : new URL(url).href,
      standalone_sha256:actual,
      order:placed,first_blocker:incoming.wait_for,empty_relocation:releaseOrder,fleet_receipts:receipt.received_orders,blocked_receiver:receipt.conveyor,delivered,
      screenshot_sha256:createHash("sha256").update(screenshot).digest("hex")};
    await writeFile(path.join(output,"browser.json"),JSON.stringify(report,null,2)+"\n");
  }
  await action("release");
  await new Promise(r=>setTimeout(r, 420));
  assert.deepEqual(await evaluate("factoryWorkcells.inspection().received_orders"), [order.order]);
  assert.equal((await state()).phase, "Ready");
  assert.equal((await state()).completed, 3);
  assert.equal(exceptions.length, 0, exceptions.join("\n"));
  console.log("PASS integrated operator input, map clock, occupied outfeed, actual fleet placement, single receipt and downstream collection at 390 px.");
});
