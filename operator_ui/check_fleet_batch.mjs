// Run from the repository root: node operator_ui/check_fleet_batch.mjs [PYTHON]
// Use the signed map's actual dispatch/manifest implementations and recorded decisions.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {readFileSync} from "node:fs";
import {runInNewContext} from "node:vm";
import {gunzipSync} from "node:zlib";

const page = readFileSync("submission/Fleet-Orders.html", "utf8");
const packed = page.match(/<script id="records" type="text\/plain">([^<]+)<\/script>/)[1];
const data = JSON.parse(gunzipSync(Buffer.from(packed, "base64")));
const python = process.argv[2] || "python";
const edits = JSON.parse(execFileSync(python, ["-B", "-c",
  "from operator_ui.fleet_batch_attachments import batch_edits; import json; print(json.dumps(batch_edits()))"
], {encoding:"utf8"}));
let application = page;
for (const [anchor, replacement] of Object.entries(edits)) {
  assert.equal(application.split(anchor).length, 2, "exactly one fleet attachment");
  application = application.replace(anchor, () => replacement);
}
function between(start, end) {
  const left = application.indexOf(start), right = application.indexOf(end, left);
  assert.ok(left !== -1 && right > left);
  return application.slice(left, right);
}
const sandbox = {window:{dispatchEvent() {}}, Event};
runInNewContext(between("function squareFleetSchedule(", "function installSquareFleet("), sandbox);
runInNewContext(between("function squareFleetManifest(", "function installSquareFleetOrders("), sandbox);
runInNewContext(readFileSync("operator_ui/static/fleet_dispatch_batch.js","utf8"), sandbox);

const site = data.site, cargo = data.shipping.fleetCargo, route = data.dispatch;
const stations = new Map(site.stations.map(s => [s.id,s]));
const inventory = data.shipping.squareFleet.inventory.equipment;
const options = runInNewContext("(" + between("  const stationOptions = ", "\n  const isVisit =")
  .replace("  const stationOptions = ", "").replace(/;\s*$/, "") + ")", sandbox);
const model = sandbox.squareFleetSchedule(site, route.cases, inventory, route.run_id, cargo);
const desk = {stationOptions:options, isVisit:key => key === "scout-visit",
  manifestCargo:key => key === "scout-visit" ? "travel" : key,
  target:key => {
    const [station,shelf] = key.split("-");
    return {station,shelf,label:stations.get(station).name + (shelf ? " "+shelf : "")};
  }
};
let live = false, open = true, generation = 0, paths = [];
const batch = sandbox.window.createLoadWiseDispatchBatch({
  model, cargo, stations, desk, manifest:sandbox.squareFleetManifest,
  active:() => true, epoch:() => generation, gate:() => open, live:() => live,
  requesting:() => false, roadIssue:() => false, refresh() {}, showPaths:routes => { paths = routes; }
});
const pair = ["shipping","packing"].map(destination => ({task:"loaded-pallet", destination}));
const ids = legs => Array.from(legs, leg => leg.vehicle);
function reset() { generation++; model.reset(); }

const before = JSON.stringify(model.snapshot());
let plan = batch.preview(pair);
assert.ok(plan.ok,plan.message);
assert.deepEqual(ids(plan.legs), ["forklift","forklift-2"]);
for (const [i, path] of paths.entries()) {
  const receipt = model.record(path.vehicle, pair[i].destination, open);
  assert.equal(path.seq, receipt.seq);
  assert.equal(plan.legs[i].distance, receipt.distance_m);
  assert.deepEqual(path.xy, receipt.xy_m, "the preview draws every waypoint in the admitted route");
}
assert.equal(paths.length, 2);
plan.legs[0].destination = "service";
assert.equal(JSON.stringify(model.snapshot()), before);
let sent = batch.confirm(plan.token);
assert.ok(sent.ok, sent.message);
assert.equal(paths.length, 0);
assert.deepEqual(Array.from(sent.orders, o => [o.order,o.vehicle,o.destination]),
  [[1,"forklift","shipping"],[2,"forklift-2","packing"]]);
assert.deepEqual(Array.from(model.snapshot().history, h => [h.seq,h.manifest.mass_kg,h.mode]),
  [[99,33,"RECORDED_QNX"],[65,33,"RECORDED_QNX"]]);
assert.equal(batch.confirm(plan.token).ok, false);
assert.equal(batch.preview(pair).ok, false);

reset();
plan = batch.preview([{task:"loaded-pallet",destination:"shipping"},
  {task:"loaded-pallet",destination:"dispatch",vehicle:"forklift"}]);
assert.ok(plan.ok,plan.message);
assert.deepEqual(ids(plan.legs), ["forklift-2","forklift"], "reserve the named truck for the second leg");
assert.equal(batch.cancel(plan.token), true);
assert.equal(paths.length, 0);
assert.equal(batch.confirm(plan.token).ok,false);
assert.equal(batch.preview(["forklift","forklift-2"].map(vehicle =>
  ({vehicle,task:"loaded-pallet",destination:"shipping"}))).code, "receiver");
assert.equal(paths.length, 0, "a conflicting group leaves no preview geometry");
const solo = {vehicle:"forklift",task:"loaded-pallet",destination:"shipping"};
assert.ok(batch.confirm(batch.preview([solo]).token).ok);
assert.equal(batch.preview([{...solo,vehicle:"forklift-2"}]).code,"receiver");
reset();

plan = batch.preview(pair);
open = false;
assert.equal(batch.confirm(plan.token).code,"stale");
assert.equal(model.snapshot().history.length,0);
open = true;
plan = batch.preview(pair);
live = true;
assert.equal(batch.confirm(plan.token).code,"live");
assert.equal(batch.preview(pair).code,"live");
live = false;

plan = batch.preview(pair);
reset();
assert.equal(batch.confirm(plan.token).code,"stale");
plan = batch.preview(pair);
const independent = model.actors.get("forklift-2");
independent.state = "Moving";
assert.equal(batch.confirm(plan.token).code,"stale");
assert.equal(model.snapshot().history.length,0);
reset();

// Commit-time rejection on the second truck after its sibling has already
// entered pickup. No observer may see the partial order. A retry starts at 1.
plan = batch.preview(pair);
const snapshot = JSON.stringify(model.snapshot());
let checks = 0;
sandbox.loadWiseFreightRoad = {issue:() => ++checks === 2};
assert.equal(batch.confirm(plan.token).code,"route");
assert.equal(checks,2);
assert.equal(JSON.stringify(model.snapshot()),snapshot);
assert.equal(model.actors.get("forklift").handling,null);
delete sandbox.loadWiseFreightRoad;
sent = batch.confirm(batch.preview(pair).token);
assert.deepEqual(Array.from(sent.orders, o => o.order), [1,2]);

for (let tick = 0; tick < 2400 && model.stock.length < 2; tick++) {
  model.update(.05);
  for (const truck of ["forklift","forklift-2"]) {
    if (model.actors.get(truck).state === "Arrived") model.place(truck);
  }
}
assert.equal(model.stock.length, 2, "both original pallets have been placed");
const later = batch.preview([
  {vehicle:"forklift",task:"loaded-pallet",destination:"dispatch"},
  {vehicle:"forklift-2",task:"loaded-pallet",destination:"storage"}
]);
assert.ok(later.ok, later.message);
const beforePickup = JSON.stringify(model.snapshot()), previousJob = model.actors.get("forklift").job;
const stock = JSON.stringify(model.stock);
checks = 0;
sandbox.loadWiseFreightRoad = {issue:() => ++checks === 2};
assert.equal(batch.confirm(later.token).code, "route");
assert.equal(JSON.stringify(model.snapshot()), beforePickup, "original order history and vehicle state survive rollback");
assert.equal(model.actors.get("forklift").job, previousJob, "previous job object stays attached");
assert.equal(JSON.stringify(model.stock), stock, "both placed loads survive rollback");
delete sandbox.loadWiseFreightRoad;

// Move FL2 empty to Storage without taking its pallet from Packing's receiver.
// The other truck cannot reserve that occupied receiving slot.
assert.ok(model.dispatch("forklift-2", "storage", true));
for (let i = 0; i < 3200 && model.actors.get("forklift-2").state !== "Arrived"; i++) model.update(.05);
assert.equal(model.actors.get("forklift-2").station, "storage");
assert.equal(batch.preview([{vehicle:"forklift",task:"loaded-pallet",destination:"packing"}]).code, "receiver");

reset();
assert.equal(batch.preview([{task:"parts-case",destination:"shipping"}]).ok,false);
const mixed = batch.preview([{task:"scout-visit",destination:"packing"},
  {task:"parts-case",destination:"storage-low"}, {task:"loaded-pallet",destination:"shipping"}]);
assert.ok(mixed.ok,mixed.message);
sent = batch.confirm(mixed.token);
assert.ok(sent.ok,sent.message);
assert.equal(model.snapshot().history[0].manifest.cargo_id,"travel");
assert.equal(model.snapshot().history[1].manifest.shelf_level,"low");
assert.equal(model.snapshot().history[2].manifest.mass_kg,33);
console.log("PASS fleet batch: QNX #99/#65, recorded preview paths, occupied and reserved receivers, unique matching, cancel, stale conditions, live guard, atomic rollback and mixed cargo.");
