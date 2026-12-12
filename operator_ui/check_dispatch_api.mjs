/* Exercise the actual fetch adapter against a transient loopback HTTP server. */
import assert from "node:assert/strict";
import http from "node:http";
import {once} from "node:events";
import {readFileSync} from "node:fs";
import "./static/fleet_dispatch_language.js";
import "./static/fleet_dispatch_api.js";

const stations = JSON.parse(readFileSync(new URL("../sim/factory_square.json", import.meta.url))).stations;
const catalogue = {
  stations, vehicles:["forklift","forklift-2","carrier","scout"].map((id, i) =>
    ({id, kind:id.split("-")[0], code:"V" + i, name:id, station:"packing", available:true, internal_history:"private"})),
  tasks:[
    {id:"loaded-pallet", label:"Pallet", mass_kg:33, destinations:["shipping","packing","storage"]},
    {id:"parts-case", label:"Parts case", mass_kg:30, destinations:["conveyor","storage-low","storage-raised"]},
    {id:"scout-visit", label:"Scout visit", mass_kg:null, destinations:["shipping","packing"]}
  ]
};
const api = globalThis.LoadWiseDispatchAPI;
const pair = ["shipping","packing"].map(destination => ({vehicle:null,task:"loaded-pallet",destination}));
const sentence = "Send two pallets, one to Shipping F and one to Packing D";
let endpoint = "", pageHost = "127.0.0.1", received = [], response;
globalThis.document = {querySelector: selector => {
  assert.equal(selector, 'meta[name="loadwise-dispatch-api"]');
  return endpoint ? {content:endpoint} : null;
}};
globalThis.location = {get hostname() { return pageHost; }};
const server = http.createServer(async (req, res) => {
  let text = "";
  for await (const data of req) text += data;
  received.push({body:JSON.parse(text), req});
  response(res);
});
function respond(body, status = 200) {
  response = res => { res.writeHead(status, {"Content-Type":"application/json"}); res.end(JSON.stringify(body)); };
}
const parse = (text = sentence, opts) => api.parse(text,catalogue,opts);
const rejectsDraft = async (text, opts) => {
  const result = await parse(text,opts);
  assert.equal(result.ok,false);
  assert.equal(typeof result.message,"string");
  assert.deepEqual(Object.keys(result).sort(),["message","ok"]);
  return result.message;
};

server.listen(0, "127.0.0.1");
try {
  await once(server, "listening");
  const loopback = "http://127.0.0.1:" + server.address().port + "/interpret";
  for (endpoint of ["", "/interpret", "http://other.test/interpret", "https://user:secret@other.test/x", "https://other.test/?key=x"]) {
    assert.equal(api.configuration().available,false);
    await rejectsDraft();
  }
  endpoint = loopback;
  pageHost = "public.example";
  assert.equal(api.configuration().available,false);
  endpoint = "https://api.example/interpret";
  assert.equal(api.configuration().available,true);
  endpoint = loopback;
  pageHost = "127.0.0.1";
  assert.equal(api.configuration().available,true);
  assert.equal(received.length,0);
  respond({ok:true,legs:pair});
  assert.deepEqual(await parse(), {ok:true,legs:pair});
  const {body,req} = received[0];
  assert.equal(req.method,"POST");
  assert.equal(req.url,"/interpret");
  assert.equal(req.headers.authorization,undefined);
  assert.equal(req.headers.cookie,undefined);
  assert.equal(body.text,sentence);
  assert.deepEqual(Object.keys(body).sort(),["catalogue","text"]);
  assert.equal(JSON.stringify(body).includes("private"),false);

  const paraphrase = "Please haul two thirty-three kg pallets, one over to Shipping F and one over to Packing D";
  assert.equal(LoadWiseDispatchLanguage.parse(paraphrase,catalogue).ok,false);
  assert.deepEqual(await parse(paraphrase), {ok:true,legs:pair});
  assert.deepEqual(await parse("We need pallets delivered over to shipping and packing."), {ok:true,legs:pair});
  for (const text of ["Do not send two pallets to Shipping and Packing", "Send three pallets to Shipping and Packing",
    "Send a 90 kg pallet to Shipping and a pallet to Packing", "Send one pallet to Shipping and Packing", "Send one to Shipping and Packing",
    "Please haul the pallets via Service to Shipping and Packing", "Send pallet to Shipping after the second order"]) {
    await rejectsDraft(text);
  }
  for (const bad of [[...pair].reverse(), [pair[0]], [{...pair[0],vehicle:"forklift"},pair[1]],
    [{...pair[0],vehicle:"scout"},pair[1]], [{...pair[0],destination:"ghost"},pair[1]],
    [{...pair[0],vehicle:"forklift"},{...pair[1],vehicle:"forklift"}], [{...pair[0],mass_kg:90},pair[1]]]) {
    respond({ok:true,legs:bad});
    await rejectsDraft();
  }
  respond({ok:false,message:"Which shelf should receive the parts case?"},422);
  assert.match(await rejectsDraft(), /Which shelf/);
  respond({ok:true,legs:pair},422);
  await rejectsDraft();
  for (const status of [429,503]) { respond({},status); await rejectsDraft(); }
  response = res => { res.writeHead(307,{Location:"/other"}); res.end(); };
  let previous = received.length;
  await rejectsDraft();
  assert.equal(received.length,previous + 1,"redirect is never followed");
  response = res => { res.writeHead(200,{"Content-Type":"application/json"}); res.write(" ".repeat(4200)); res.end(); };
  await rejectsDraft();
  response = res => { res.writeHead(200,{"Content-Type":"text/html"}); res.end("<html>"); };
  await rejectsDraft();
  const controller = new AbortController();
  controller.abort();
  previous = received.length;
  assert.match(await rejectsDraft(sentence,{signal:controller.signal}),/cancelled/);
  assert.equal(received.length,previous);
  const realTimeout = globalThis.setTimeout;
  response = res => { res.writeHead(200,{"Content-Type":"application/json"}); res.write("{"); };
  try {
    globalThis.setTimeout = (fn,delay,...args) => realTimeout(fn,delay === 16000 ? 150 : delay,...args);
    assert.match(await rejectsDraft(),/timed out/);
    const pending = new AbortController();
    const request = rejectsDraft(sentence,{signal:pending.signal});
    realTimeout(() => pending.abort(),25);
    assert.match(await request,/cancelled/);
  } finally { globalThis.setTimeout = realTimeout; }
  console.log("PASS dispatch API: real loopback POST, strict endpoint and result, protected meaning, clarification, timeout and cancellation.");
} finally {
  server.closeAllConnections();
  await new Promise(resolve => server.close(resolve));
}
