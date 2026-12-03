// Verify the public inspector against each recorded native exchange, including held requests.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFile} from "node:fs/promises";
import vm from "node:vm";
import {gunzipSync} from "node:zlib";

const within = name => new URL("../results/endurance-v2/square-dispatch/" + name, import.meta.url);
const [report, site, bytes, source] = await Promise.all([
  readFile(within("report.json"), "utf8").then(JSON.parse),
  readFile(within("site.json"), "utf8").then(JSON.parse),
  readFile(within("wire.json.gz")),
  readFile(new URL("./static/fleet_route_exchange.js", import.meta.url), "utf8")
]);
assert.equal(createHash("sha256").update(bytes).digest("hex"), report.wire_sha256);
const journal = JSON.parse(gunzipSync(bytes));
assert.equal(journal.length, report.cases.length);
const matches = vm.runInNewContext(source + "\nmatchesFleetExchange");
const stations = new Map(site.stations.map(s => [s.id, s.node]));
for (const route of report.cases) {
  const wire = journal[route.seq - 1];
  const order = {order:1, run_id:report.run_id, seq:route.seq, decision:route.decision, from:route.origin_station,
    to:route.destination, route_evidence:route};
  const match = (row, request, reply) => matches(row, request, reply, route.vehicle, stations, report.site_sha256);
  assert.equal(match(order, wire.request, wire.command), true, route.case);
  assert.equal(match(order, wire.request, journal[route.seq % journal.length].command), false, "Mismatched reply");
  assert.equal(match({...order, run_id:"other-run"}, wire.request, wire.command), false, "Wrong run");
  assert.equal(match({...order, to:"unknown-station"}, wire.request, wire.command), false, "Wrong receiver");
  assert.equal(match(order, wire.request.replace(report.site_sha256, "0".repeat(64)), wire.command), false, "Wrong site");
  assert.equal(match(order, undefined, wire.command), false, "No request");
  assert.equal(match(order, wire.request, undefined), false, "No reply");
  assert.equal(match({...order, route_evidence:{...route, guest_decision_ns:route.guest_decision_ns + 1}},
    wire.request, wire.command), false, "Guest timing differs");
}
const presenter = JSON.parse(await readFile(within("../square-dispatch-live/receipt.json"), "utf8"));
assert.deepEqual(presenter.cases.map(({result}) => [result.seq, result.decision, result.reason]), [
  [1, "ADMIT", "ADMITTED"], [2, "ADMIT", "ADMITTED"],
  [3, "HOLD", "DOOR_CLOSED"], [4, "HOLD", "STALE_INPUT"]
], "The archived presenter comparison must include all four native replies");
for (const trial of presenter.cases) {
  const reply = trial.result;
  assert.equal(trial.http, 200);
  assert.equal(reply.mode, "LIVE_QNX");
  const order = {run_id:reply.run_id, seq:reply.seq, decision:reply.decision, from:reply.origin_station,
    to:reply.destination, route_evidence:reply};
  assert.equal(matches(order, reply.request, reply.reply, reply.vehicle, stations, report.site_sha256), true);
  assert.equal(matches(order, reply.request, journal[reply.seq - 1].command, reply.vehicle, stations, report.site_sha256), false);
}
console.log("PASS " + journal.length + " recorded QNX exchanges, " + presenter.cases.length +
  " archived presenter replies and cross-order, wrong-run, missing-packet and timing rejection");
