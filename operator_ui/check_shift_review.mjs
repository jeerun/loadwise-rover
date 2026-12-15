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
import {runInNewContext} from "node:vm";
import {gunzipSync} from "node:zlib";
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
  occupied: base + "/usability/pending-handoffs/shift-log.json",
  motion: "results/web-sweep/route-focus/shift.json",
};
const logs = {}, hashes = {};
for (const [name, file] of Object.entries(sources)) {
  const bytes = await readFile(path.join(root, file));
  logs[name] = JSON.parse(bytes);
  hashes[file] = sha(bytes);
}
const controlSource = base + "/usability/pending-handoffs/receipt.json";
const controlBytes = await readFile(path.join(root,controlSource));
const controls = JSON.parse(controlBytes);
hashes[controlSource] = sha(controlBytes);
const dispatch = "results/endurance-v2/square-dispatch";
async function registeredSource(name) {
  const file = dispatch + "/" + name;
  const bytes = await readFile(path.join(root, file));
  hashes[file] = sha(bytes);
  return JSON.parse(name.endsWith(".gz") ? gunzipSync(bytes) : bytes);
}
const [report, site, wire, native] = await Promise.all([
  "report.json", "site.json", "wire.json.gz", "native.json"
].map(registeredSource));
assert.equal(report.site_sha256, hashes[dispatch+"/site.json"]);
assert.equal(native.files["wire.json.gz"], hashes[dispatch+"/wire.json.gz"]);
const nodes = new Map(site.nodes.map(row => [row.id, row.xy_m]));
const routeCases = {};
for (const key of ["carrier-age-limit", "carrier-expired-survey"]) {
  const row = report.cases.find(item => item.case === key);
  const packet = wire.find(item => item.case === key);
  assert.ok(row && packet, "Missing matched native route case "+key);
  const request = packet.request.split(" ");
  const reply = packet.command.split(" ");
  assert.deepEqual(request.slice(0, 8), ["LWSQ1", native.run_id, report.site_sha256, String(row.seq),
    row.vehicle, row.origin, row.destination, "1"]);
  assert.equal(Number(request[8]), row.input_age_ms);
  assert.deepEqual(reply.slice(0, 6), ["LWSQ1", "C", native.run_id, String(row.seq), row.decision, row.reason]);
  assert.equal(Number(reply[8]), row.xy_m.length);
  assert.deepEqual(reply.slice(9,-1).map(id => nodes.get(id)), row.xy_m);
  assert.equal(Number(reply.at(-1)), row.guest_decision_ns);
  assert.equal(packet.host_recv_ns - packet.host_send_ns, row.host_roundtrip_ns);
  routeCases[row.input_age_ms] = {row,packet};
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

function checkRouteCase(view, age) {
  const {row,packet} = routeCases[age];
  assert.equal(view.overflow, 0);
  assert.equal(view.active_age, age);
  assert.equal(view.route_visible, true);
  assert.equal(view.orders_visible, false);
  assert.equal(view.evidence_visible, true);
  assert.match(view.decision, new RegExp("\\b"+row.decision+"\\b", "i"));
  assert.equal(view.reason_code, row.reason);
  assert.match(view.reason, /limit/i);
  assert.equal(view.sequence.match(/\d+/)?.[0], String(row.seq));
  assert.equal(view.run, native.run_id);
  assert.equal(view.request, packet.request);
  assert.equal(view.reply, packet.command);
  assert.equal(parseFloat(view.guest_ns), Number(packet.command.split(" ").at(-1)));
  assert.equal(parseFloat(view.host_ns), packet.host_recv_ns - packet.host_send_ns);
  assert.equal(parseFloat(view.age_limit), native.policy_max_age_ms);
  assert.equal(view.plan_role, "img");
  assert.ok(view.plan_label.includes(row.decision) && view.plan_label.includes(age+" ms"),
    "The survey alternative should describe the active reply and age");
  assert.ok(view.plan_width >= 160 && view.plan_height >= 60);
  assert.deepEqual(view.origin, nodes.get(row.origin));
  const station = site.stations.find(s => s.id === row.destination);
  assert.deepEqual(view.destination, nodes.get(station.node));
  assert.deepEqual(view.points, row.xy_m);
  if (row.decision === "ADMIT") {
    assert.equal(view.path_visible, true);
    assert.ok(Math.abs(parseFloat(view.distance)-row.distance_m) < .0051);
    assert.ok(Math.abs(parseFloat(view.clearance)-row.min_clearance_m) < .0051);
    assert.deepEqual(view.nodes.match(/\b(?:outbound|e_turn|ship)\b/g), row.waypoints);
  } else {
    assert.equal(view.path_visible, false);
    assert.match(view.nodes, /no waypoints returned/i);
  }
  assert.equal(view.survey_hash, report.site_sha256);
  assert.equal(view.wire_hash, native.files["wire.json.gz"]);
  assert.equal(view.binary_hash, native.guest_elf_sha256);
  assert.ok(view.target.includes(native.guest_identity.release) && view.target.includes(native.guest_identity.processor));
}

// Only the checked-in parser is executable. User logs are data, never JavaScript.
async function checkRequestParser() {
  const parser = await readFile(path.join(root,"operator_ui/static/shift_review_data.js"),"utf8");
  const validate = runInNewContext(parser+"\nvalidateShiftLog");
  const data = JSON.parse(pageBytes.toString("utf8").match(/<script id="shiftExamples" type="application\/json">(.+?)<\/script>/)[1]);
  for (const [id,key] of Object.entries({"two-truck":"two","first-delivery":"film","awaiting-placement":"occupied","operator-stop":"motion"})) {
    assert.equal(data[id].sha256,hashes[sources[key]]);
    assert.deepEqual(validate(data[id].log),validate(logs[key]),"Standalone and imported review disagree for "+id);
  }
  const [stop,resume] = logs.motion.orders[0].browser_motion_events;
  const traffic = {time_s:25,action:"yield",source:"browser traffic",xy_m:[4,7]};
  const again = {...stop,time_s:26};
  const run = (events, decision="ADMIT") => {
    const row = structuredClone(logs.motion.orders[0]);
    row.timeline = {requested_s:3,loaded_s:4};
    row.browser_motion_events = events;
    row.phase = decision==="HOLD" ? "held" : "in_progress";
    row.qnx.decision = decision;
    const fixture = {...logs.motion,orders:[row],station_inventory:[],captured_sim_s:32};
    return structuredClone(validate(fixture).orders[0].browser_motion_events);
  };
  assert.equal(validate(logs.older).orders[0].browser_motion_events.length,0);
  for (const events of [[stop],[traffic],[stop,resume,traffic,again,{...resume,time_s:28}]]) {
    assert.deepEqual(run(events),events);
  }
  for (const events of [null,[resume],[stop,stop],[stop,traffic],[traffic,stop],
      [{...stop,time_s:2}],[{...stop,time_s:33}],[{...stop,time_s:NaN}],
      [{...stop,source:"QNX"}],[{...traffic,source:"browser operator"}],
      [{...stop,action:"go"}],[{...stop,xy_m:[3]}],[{...stop,xy_m:[0,Infinity]}]]) {
    assert.throws(()=>run(events),/motion|resume/i);
  }
  assert.throws(()=>run([stop],"HOLD"),/motion/i);
  const late = structuredClone(logs.motion);
  late.orders[0].browser_motion_events[1].time_s = late.orders[0].timeline.arrived_s + .01;
  assert.throws(()=>validate(late),/within the trip/i);
}

function checkMotion(reading, imported) {
  const [first] = logs.motion.orders, events = first.browser_motion_events;
  checkOrder(reading.order,first);
  assert.equal(reading.order.file_sha256,hashes[sources.motion]);
  assert.match(reading.order.source_note, imported ? /from your file/i : /recorded example/i);
  assert.deepEqual(reading.actions,["stop","resume"]);
  assert.deepEqual(Object.keys(reading.order.timeline),
    ["requested_s","loaded_s","motion-0","motion-1","arrived_s","placement_started_s","placed_s"]);
  assert.equal(reading.tag,"Stop requested · "+events[0].time_s.toFixed(3)+" s");
  assert.equal(reading.markers.length,events.length);
  assert.ok(reading.width>40 && reading.note);
  const {requested_s,placed_s} = first.timeline;
  for (const [i,{time_s,xy_m}] of events.entries()) {
    const expected = (time_s-requested_s)/(placed_s-requested_s)*reading.width;
    assert.ok(Math.abs(reading.markers[i]-expected)<1,"Motion marker on the selected order's time bar");
    assert.deepEqual(reading.order.timeline["motion-"+i], {seconds:time_s,text:time_s.toFixed(3)+" s"});
    assert.ok(reading.labels[i].includes(i ? "Resume requested" : "Stop requested"));
    assert.ok(reading.labels[i].includes("Operator · X "+xy_m[0].toFixed(2)+" m · Y "+xy_m[1].toFixed(2)+" m"));
  }
  assert.ok(reading.labels[1].includes((events[1].time_s-events[0].time_s).toFixed(3)+" s after stop request"));
}

async function verify(record) {
  await checkRequestParser();
  assert.equal(record.schema, "loadwise-shift-review-browser/4");
  assert.equal(record.page_sha256, sha(pageBytes));
  assert.deepEqual(record.source_sha256, hashes);
  assert.match(record.browser, /^Chrome\//);
  assert.equal(controls.shift_log_sha256, hashes[sources.occupied]);
  const enabled = controls.handoffs_at_capture.filter(row => row.phase === "ready" && !row.disabled);
  const blocked = controls.handoffs_at_capture.filter(row => row.phase === "occupied" && row.disabled);
  assert.deepEqual(enabled.map(row => row.order), [6]);
  assert.deepEqual(blocked.map(row => row.order), [5]);
  assert.deepEqual(controls.inventory_at_capture, logs.occupied.station_inventory);
  const blocker = logs.occupied.station_inventory.find(row => places[row.station] === blocked[0].receiving);
  assert.equal(blocker.order, 1);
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
    checkMotion(view.motion.example,false);
    checkMotion(view.motion.imported,true);
    checkOrder(view.motion.second,logs.motion.orders[1]);
    assert.deepEqual(view.motion.residual, {markers:[],actions:[],note:false,tag:null});
    const motionImage = await readFile(path.join(out,name+"-motion.jpg"));
    assert.equal(sha(motionImage),view.motion.screenshot_sha256);
    assert.ok(motionImage.length>1000 && motionImage.readUInt16BE()===0xffd8);
    const queue = view.queue;
    assert.deepEqual(queue.actions, ["queueFilter","allOrdersFilter","allOrdersFilter","queueFilter","allOrdersFilter"]);
    assert.equal(queue.completed.count, 0);
    assert.equal(queue.completed.filter, "true");
    assert.deepEqual(queue.completed.ids, []);
    assert.equal(queue.completed.detail_visible, false);
    assert.match(queue.completed.empty, /no .*await|no .*pending/i);
    assert.deepEqual(queue.completed_cleared.ids, ["1","2"]);
    assert.equal(queue.completed_cleared.filter, "false");
    assert.equal(queue.initial.filter, "true");
    assert.deepEqual(queue.initial.ids, queue.occupied.ids);
    assert.equal(queue.occupied.count, queue.occupied.ids.length);
    assert.equal(queue.occupied.filter, "true");
    assert.deepEqual([...queue.occupied.ids].sort(), ["5","6"]);
    const clearOrder = logs.occupied.orders.find(row=>row.order === 6);
    checkOrder(queue.clear_order, clearOrder);
    assert.equal(queue.clear_order.file_sha256, hashes[sources.occupied]);
    assert.ok(Math.abs(parseFloat(queue.clear_order.wait) - (logs.occupied.captured_sim_s - clearOrder.timeline.arrived_s)) < .000501);
    assert.equal(queue.initial.title, "Ready to place at export");
    assert.deepEqual(queue.initial.ids, [...enabled,...blocked].map(row => String(row.order)));
    assert.match(queue.initial.row_notes["6"], /ready to place/i);
    assert.match(queue.initial.row_notes["5"], /occupied.*#1/i);
    assert.equal(queue.occupied.detail_visible, true);
    assert.equal(queue.occupied.advice_visible, true);
    assert.match(queue.occupied.title, /receiver occupied/i);
    assert.match(queue.occupied.message, /order\s*#?\s*1\b/i);
    assert.match(queue.occupied.message, /Forklift 02/i);
    assert.ok(queue.occupied.summary.includes("1") && /occupied/i.test(queue.occupied.summary));
    assert.deepEqual(queue.occupied_cleared.ids, logs.occupied.orders.map(row=>String(row.order)));
    assert.equal(queue.occupied_cleared.all, "true");
    const waitingOrder = logs.occupied.orders.find(row=>row.order === 5);
    checkOrder(queue.order, waitingOrder);
    assert.equal(queue.order.file_sha256, hashes[sources.occupied]);
    assert.match(queue.order.source_note, /recorded example/i);
    assert.ok(Math.abs(parseFloat(queue.order.wait) - (logs.occupied.captured_sim_s - waitingOrder.timeline.arrived_s)) < .000501);
    const route = view.route_check;
    checkRouteCase(route.admitted, 250);
    checkRouteCase(route.held, 251);
    assert.deepEqual(route.reopened_path, route.admitted.points);
    assert.deepEqual(route.trusted_actions, ["openRouteCheck","authorityEvidence","agePastLimit","ageAtLimit","backToOrders"]);
    assert.equal(route.returned_order, queue.order.selected);
    assert.equal(route.direct_visible, true);
    assert.equal(route.direct_default, 250);
    assert.equal(route.screenshot_age_ms, name === "phone" ? 251 : 250);
    const routeImage = await readFile(path.join(out,name+"-route.jpg"));
    assert.equal(sha(routeImage), route.screenshot_sha256);
    assert.ok(routeImage.length > 1000 && routeImage.readUInt16BE() === 0xffd8);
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
  assert.equal(uploads.waiting_queue.count, 1);
  assert.match(uploads.waiting_queue.title, /pending/i);
  assert.doesNotMatch(uploads.waiting_queue.title, /occupied/i);
  assert.equal(uploads.pending_copy.count, 2);
  assert.equal(uploads.pending_copy.title, "Set-down pending at export");
  assert.doesNotMatch(uploads.pending_copy.row_notes["6"], /ready to place/i);
  assert.match(uploads.pending_copy.row_notes["5"], /occupied.*#1/i);
  assert.equal(uploads.returned_file_sha256,hashes[sources.occupied]);
  assert.equal(uploads.returned_file_order,"6");
  assert.equal(uploads.returned_file_source,"imported");
  assert.ok(uploads.error.trim());
  assert.deepEqual(uploads.after_error, uploads.waiting);
  checkOrder(uploads.literal, logs.film.orders[0], literal);
  assert.equal(uploads.literal_markup, false);
  assert.equal(uploads.cleared_error, true);
  assert.match(uploads.older.source_note, /from your file/i);
  assert.match(record.views.desktop.film.source_note, /recorded example/i);
  assert.equal(record.filter_fixture.scope, "Synthetic UI eligibility test only");
  assert.deepEqual(record.filter_fixture.before.ids, ["1","2","3","4","5","6","7","8"]);
  assert.equal(record.filter_fixture.before.count, 1);
  assert.match(record.filter_fixture.before.title, /reassigned/i);
  assert.deepEqual(record.filter_fixture.after.ids, ["8"]);
  assert.equal(record.filter_fixture.after.filter, "true");
  assert.deepEqual(record.filter_fixture.searched.ids, []);
  assert.match(record.filter_fixture.searched.empty, /search/i);
  assert.deepEqual(record.filter_fixture.search_cleared.ids, ["8"]);
}

function filterFixture() {
  // Test-only orders cover dispatch states that do not all occur in one saved shift.
  const form = (id, vehicle, kind, cargo, target, phase, start) => ({
    order:id, vehicle, from:"packing", to:"shipping", phase,
    qnx:{mode:"RECORDED_QNX",sequence:id,decision:phase==="held"?"HOLD":"ADMIT",run_id:"ui-test-only"},
    manifest:{vehicle_kind:kind,cargo_id:cargo,cargo_label:"Test load",target_kind:target},
    timeline:{requested_s:start,arrived_s:["arrived","placing","placed"].includes(phase)?start+1:null,
      placement_started_s:["placing","placed"].includes(phase)?start+2:null,
      placed_s:phase==="placed"?start+3:null,cancelled_s:phase==="cancelled"?start+1:null}
  });
  return {schema:"loadwise-shift-log/1",clock:"browser_simulation_seconds",captured_sim_s:32,
    source_map_sha256:"0".repeat(64),station_inventory:[],orders:[
      form(1,"forklift","forklift","loaded-pallet","approach","arrived",0),
      form(2,"scout","scout","travel","approach","arrived",1),
      form(3,"carrier","carrier","parts-case","approach","arrived",2),
      form(4,"carrier-2","carrier","parts-case","shelf","held",3),
      form(5,"forklift-2","forklift","loaded-pallet","approach","cancelled",4),
      form(6,"forklift-2","forklift","loaded-pallet","approach","placing",5),
      form(7,"scout","scout","service-part","approach","arrived",6),
      form(8,"forklift","forklift","loaded-pallet","approach","arrived",7),
    ]};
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
    const synthetic = path.join(temp, "test-only-filter-states.json");
    await writeFile(synthetic, JSON.stringify(filterFixture()));
    const edited = structuredClone(logs.film);
    edited.orders[0].manifest.cargo_label = literal;
    edited.station_inventory[0].cargo_label = literal;
    await writeFile(custom, JSON.stringify(edited));
    await writeFile(bad, "{");
    await mkdir(out, {recursive:true});
    const record = {schema:"loadwise-shift-review-browser/4",page_sha256:sha(pageBytes),source_sha256:hashes,
      scope:"Chrome on the workstation. The phone profile emulates a 390 px touch viewport. Import tests read local files.",views:{}};
    await withBrowser(python,chrome,async ({cdp,evaluate,onEvent,exceptions,info}) => {
      record.browser = info.product;
      await cdp("Network.enable");
      const requests = [];
      onEvent("Network.requestWillBeSent", ({request,type}) => {
        if (!/^https?:/.test(request.url)) return;
        const pageRequest = type==="Document" && [httpUrl,httpUrl+"?example=first-delivery",httpUrl+"?example=awaiting-placement",
          httpUrl+"?view=route-check",httpUrl+"?example=operator-stop"].includes(request.url);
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
      const motionState = () => evaluate(`(() => {
        const bar = document.getElementById("timeBar").getBoundingClientRect();
        const rows = Array.from(document.querySelectorAll("#timeline li[data-motion]"));
        return {actions:rows.map(row=>row.dataset.motion),labels:rows.map(row=>row.innerText),
          tag:document.querySelector("#shiftOrders [aria-pressed=true] .motion-tag")?.innerText ?? null,
          note:!!document.getElementById("requestNote").getClientRects().length,width:bar.width,
          markers:Array.from(document.querySelectorAll("#requestMarks i"),mark=>{
            const rect = mark.getBoundingClientRect();
            return rect.x+rect.width/2-bar.x;
          })};
      })()`);
      const queueState = () => evaluate(`(() => {
        const el=id=>document.getElementById(id);
        const shown=id=>!!el(id).getClientRects().length;
        return {count:Number(el('pendingCount').textContent),filter:el('queueFilter').getAttribute('aria-pressed'),
          all:el('allOrdersFilter').getAttribute('aria-pressed'),ids:[...el('shiftOrders').querySelectorAll('button')].map(b=>b.dataset.order),
          row_notes:Object.fromEntries([...el('shiftOrders').querySelectorAll('button .row-handoff')].map(label=>[label.closest('button').dataset.order,label.innerText])),
          summary:el('queueSummary').innerText,empty:shown('emptyOrders')?el('emptyOrders').innerText:'',detail_visible:shown('shiftDetail'),
          advice_visible:shown('handoffAdvice'),title:shown('handoffAdvice')?el('handoffTitle').innerText:'',
          message:shown('handoffAdvice')?el('handoffMessage').innerText:''};
      })()`);
      const routeState = () => evaluate(`(() => {
        const el = id => document.getElementById(id);
        const shown = id => Boolean(el(id)?.getClientRects().length);
        const text = id => el(id).innerText.trim();
        const point = id => ["cx","cy"].map(attr=>Number(el(id).getAttribute(attr)));
        const plan = el("authorityPlan"), rect = plan.getBoundingClientRect();
        const line = el("admittedPath");
        const label = plan.getAttribute("aria-label") ||
          (plan.getAttribute("aria-labelledby") || "").split(/\\s+/).map(id=>el(id)?.textContent || "").join(" ").trim() ||
          plan.querySelector("title")?.textContent || "";
        return {decision:text("authorityResult"),reason:text("authorityReason"),reason_code:text("authorityReasonCode"),sequence:text("authoritySequence"),
          active_age:el("ageAtLimit").getAttribute("aria-pressed")==="true" ? 250 :
            el("agePastLimit").getAttribute("aria-pressed")==="true" ? 251 : null,
          route_visible:shown("routeCheck"),orders_visible:shown("orderReview"),evidence_visible:shown("wireReply"),
          run:text("authorityRun"),age_limit:text("authorityAgeLimit"),request:text("wireRequest"),reply:text("wireReply"),
          guest_ns:text("guestDecisionTime"),host_ns:text("hostRoundTrip"),target:text("authorityGuest"),
          survey_hash:text("authoritySurveyHash"),wire_hash:text("authorityWireHash"),binary_hash:text("authorityElfHash"),
          nodes:text("authorityNodes"),distance:text("authorityDistance"),clearance:text("authorityClearance"),
          points:line ? Array.from(line.points,p=>[p.x,p.y]).map(p=>p.map(n=>Math.round(n*1e4)/1e4)) : [],
          path_visible:Boolean(line && line.getClientRects().length && getComputedStyle(line).visibility!=="hidden" && line.points.length),
          plan_role:plan.getAttribute("role"),plan_label:label,plan_width:rect.width,plan_height:rect.height,
          origin:point("planOrigin"),destination:point("planDestination"),
          overflow:Math.max(0,document.documentElement.scrollWidth-innerWidth)};
      })()`);
      async function activate(selector, touch) {
        const pt = await evaluate(`(() => {const b=document.querySelector(${JSON.stringify(selector)});
          b.focus({preventScroll:true}); b.scrollIntoView({block:'center',behavior:'instant'});
          const r=b.getBoundingClientRect(), x=r.x+r.width/2, y=r.y+r.height/2;
          return b.contains(document.elementFromPoint(x,y)) ? {x,y} : null;})()`);
        assert.ok(pt, "Control covered: "+selector);
        if (touch) {
          await cdp("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[pt]});
          await cdp("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]});
        } else {
          const key = {key:"Enter",code:"Enter",windowsVirtualKeyCode:13};
          await cdp("Input.dispatchKeyEvent",{type:"keyDown",text:"\r",...key});
          await cdp("Input.dispatchKeyEvent",{type:"keyUp",...key});
        }
      }
      async function chooseOrder(number, touch) {
        await activate('#shiftOrders [data-order="'+number+'"]', touch);
        await until(() => evaluate(`document.querySelector('#shiftOrders [aria-pressed=true]')?.dataset.order === '${number}'`),
          "selection of order "+number,5000);
        return snapshot();
      }
      async function open(url, ready = "!!document.querySelector('#shiftOrders button')") {
        await cdp("Page.navigate",{url});
        await until(() => evaluate(`location.href===${JSON.stringify(url)} && document.readyState==='complete' && (${ready})`),
          "ready review at "+url,6000);
      }
      async function upload(file, expected) {
        const {root:doc} = await cdp("DOM.getDocument");
        const {nodeId} = await cdp("DOM.querySelector",{nodeId:doc.nodeId,selector:"#shiftFile"});
        await cdp("DOM.setFileInputFiles",{nodeId,files:[file]});
        await until(() => evaluate(expected), "file selection: "+path.basename(file),5000);
      }
      async function trackFilters() {
        await evaluate(`window.filterActions=[]; document.addEventListener('click',e=>{
          const b=e.target.closest('#queueFilter,#allOrdersFilter'); if(b && e.isTrusted) window.filterActions.push(b.id);
        },true)`);
      }
      async function chooseFilter(id,touch) {
        await activate("#"+id,touch);
        await until(() => evaluate(`document.getElementById('${id}').getAttribute('aria-pressed')==='true'`),
          "activate "+id,5000);
        return queueState();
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
        const queue = view.queue = {};
        await trackFilters();
        queue.completed = await chooseFilter("queueFilter",touch);
        queue.completed_cleared = await chooseFilter("allOrdersFilter",touch);
        queue.actions = await evaluate("window.filterActions");
        await open(url+"?example=awaiting-placement");
        assert.equal(await evaluate("document.getElementById('shiftSource').value"), "awaiting-placement");
        await trackFilters();
        queue.initial = await queueState();
        queue.clear_order = await snapshot();
        await chooseFilter("allOrdersFilter",touch);
        await chooseFilter("queueFilter",touch);
        queue.order = await chooseOrder(5,touch);
        queue.occupied = await queueState();
        await evaluate(touch ? "document.getElementById('routeTitle').scrollIntoView({block:'start',behavior:'instant'})" : "scrollTo(0,0)");
        await evaluate("new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)))");
        const image = Buffer.from((await cdp("Page.captureScreenshot",{format:"jpeg",quality:91,fromSurface:true})).data,"base64");
        await writeFile(path.join(out,name+".jpg"),image);
        view.screenshot_sha256 = sha(image);
        queue.occupied_cleared = await chooseFilter("allOrdersFilter",touch);
        queue.actions.push(...await evaluate("window.filterActions"));
        const routeView = view.route_check = {};
        await evaluate(`window.routeActions=[]; document.addEventListener('click', event => {
          const clicked = event.target.closest('#openRouteCheck,#ageAtLimit,#agePastLimit,#backToOrders,#authorityEvidence > summary');
          if (clicked && event.isTrusted) window.routeActions.push(clicked.id || clicked.parentElement.id);
        }, true)`);
        await activate("#openRouteCheck",touch);
        await until(()=>evaluate("!!document.getElementById('routeCheck').getClientRects().length"), "route check opened");
        async function captureRoute() {
          await evaluate(touch ? "document.querySelector('.authority-console').scrollIntoView({block:'start',behavior:'instant'})" : "scrollTo(0,0)");
          // Let Chrome finish painting the transient touch feedback before saving the selected reply.
          if (touch) await evaluate("new Promise(done=>setTimeout(done,350))");
          await evaluate("new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)))");
          const image = Buffer.from((await cdp("Page.captureScreenshot",{format:"jpeg",quality:91,fromSurface:true})).data,"base64");
          await writeFile(path.join(out,name+"-route.jpg"),image);
          routeView.screenshot_age_ms = (await routeState()).active_age;
          routeView.screenshot_sha256 = sha(image);
        }
        await activate("#authorityEvidence > summary",touch);
        await until(()=>evaluate("document.getElementById('authorityEvidence').open"),"open archived wire evidence",5000);
        routeView.admitted = await routeState();
        await activate("#agePastLimit",touch);
        await until(()=>evaluate("document.getElementById('agePastLimit').getAttribute('aria-pressed')==='true'"),"select 251 ms",5000);
        routeView.held = await routeState();
        if (touch) await captureRoute();
        await activate("#ageAtLimit",touch);
        await until(()=>evaluate("document.getElementById('ageAtLimit').getAttribute('aria-pressed')==='true'"),"return to 250 ms",5000);
        routeView.reopened_path = (await routeState()).points;
        if (!touch) await captureRoute();
        await activate("#backToOrders",touch);
        await until(()=>evaluate("!!document.getElementById('orderReview').getClientRects().length"),"return to shift",5000);
        routeView.returned_order = (await snapshot()).selected;
        routeView.trusted_actions = await evaluate("window.routeActions");
        await open(url+"?view=route-check","!!document.getElementById('routeCheck')?.getClientRects().length");
        const direct = await routeState();
        routeView.direct_visible = direct.route_visible && !direct.orders_visible;
        routeView.direct_default = direct.active_age;
        await open(url+"?example=operator-stop");
        assert.equal(await evaluate("document.getElementById('shiftSource').value"),"operator-stop");
        const motion = view.motion = {example:{order:await snapshot(),...await motionState()}};
        motion.second = await chooseOrder(2,touch);
        const {actions,markers,note,tag} = await motionState();
        motion.residual = {actions,markers,note,tag};
        await upload(path.join(root,sources.motion),"document.getElementById('shiftSource').value==='imported'");
        motion.imported = {order:await snapshot(),...await motionState()};
        await evaluate("document.getElementById('timeline').scrollIntoView({block:'center',behavior:'instant'})");
        await evaluate("new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)))");
        const imported = Buffer.from((await cdp("Page.captureScreenshot",{format:"jpeg",quality:91,fromSurface:true})).data,"base64");
        await writeFile(path.join(out,name+"-motion.jpg"),imported);
        motion.screenshot_sha256 = sha(imported);
        await open(url+"?example=first-delivery");
        view.film = await snapshot();
        view.film_order_ids = await evaluate("[...document.querySelectorAll('#shiftOrders button')].map(x=>x.dataset.order)");
        view.film_has_comparison = await evaluate("!!document.querySelector('#compareKey:not([hidden]),#shiftOrders .clock-strip')");
        assert.equal(await evaluate("document.getElementById('shiftSource').value"),"first-delivery");
        if (touch) {
          const imports = record.imports = {};
          await upload(path.join(root,sources.older),"document.getElementById('shiftSource').value==='imported' && document.querySelectorAll('#shiftOrders button').length===2");
          imports.older = await chooseOrder(2,true);
          await upload(path.join(root,sources.occupied),"document.querySelectorAll('#shiftOrders button').length===6 && document.getElementById('shiftSource').value==='imported'");
          await chooseOrder(6,true);
          imports.pending_copy = await queueState();
          await activate("#openRouteCheck",true);
          await until(()=>evaluate("!!document.getElementById('routeCheck').getClientRects().length"),"route check from imported log",5000);
          await activate("#backToOrders",true);
          await until(()=>evaluate("!!document.getElementById('orderReview').getClientRects().length"),"restore imported shift",5000);
          const restored = await snapshot();
          imports.returned_file_sha256 = restored.file_sha256;
          imports.returned_file_order = restored.selected;
          imports.returned_file_source = await evaluate("document.getElementById('shiftSource').value");
          await upload(path.join(root,sources.waiting),`document.getElementById('sourceHash').textContent===${JSON.stringify(hashes[sources.waiting])} && document.getElementById('orderPhase').textContent.trim()==='Awaiting placement'`);
          imports.waiting = await snapshot();
          imports.waiting_queue = await queueState();
          await upload(bad,"!!document.getElementById('shiftError').innerText.trim()");
          imports.error = await evaluate("document.getElementById('shiftError').innerText.trim()");
          imports.after_error = await snapshot();
          await upload(custom,`document.getElementById('orderCargo').textContent.includes(${JSON.stringify(literal)})`);
          imports.literal = await snapshot();
          imports.literal_markup = await evaluate("!!document.querySelector('#orderCargo b')");
          imports.cleared_error = await evaluate("!document.getElementById('shiftError').innerText.trim() || !document.getElementById('shiftError').getClientRects().length");
          await upload(synthetic, "document.querySelectorAll('#shiftOrders button').length===8");
          record.filter_fixture = {scope:"Synthetic UI eligibility test only",before:await queueState(),
            after:await chooseFilter("queueFilter",touch)};
          await evaluate("document.getElementById('orderSearch').focus()");
          await cdp("Input.insertText",{text:"Service Scout"});
          await until(() => evaluate("document.querySelectorAll('#shiftOrders button').length===0"),"search within awaiting rows");
          record.filter_fixture.searched = await queueState();
          await evaluate("document.getElementById('orderSearch').select()");
          await cdp("Input.dispatchKeyEvent",{type:"keyDown",key:"Backspace",code:"Backspace",windowsVirtualKeyCode:8});
          await cdp("Input.dispatchKeyEvent",{type:"keyUp",key:"Backspace",code:"Backspace",windowsVirtualKeyCode:8});
          await until(() => evaluate("document.getElementById('orderSearch').value===''"),"clear order search");
          record.filter_fixture.search_cleared = await queueState();
        }
        view.exceptions = exceptions.slice(firstError);
        view.additional_http_requests = requests.slice(firstRequest);
      }
    });
    await verify(record);
    await writeFile(receiptPath, JSON.stringify(record,null,2)+"\n");
  } finally {
    await new Promise(resolve=>server.close(resolve));
    for (const fixture of ["invalid.json", "literal.json", "test-only-filter-states.json"]) await rm(path.join(temp,fixture),{force:true});
    await rmdir(temp);
  }
}
console.log("PASS shift review: native 250/251 ms route check, stop/resume markers, traffic parsing, pending handoffs, occupied receiver, imports and recovery");
