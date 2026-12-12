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
let endpoint = "", funding, teamExpiresAt, pageHost = "127.0.0.1", pageProtocol = "http:", received = [], response;
globalThis.document = {querySelector: selector => {
  assert.equal(selector, 'meta[name="loadwise-dispatch-api"]');
  return endpoint ? {content:endpoint,dataset:{funding,teamExpiresAt}} : null;
}};
globalThis.location = {get hostname() { return pageHost; },get protocol() { return pageProtocol; }};
const server = http.createServer(async (req, res) => {
  let text = "";
  for await (const data of req) text += data;
  received.push({body:JSON.parse(text), req});
  response(res);
});
let redirected = 0;
const otherOrigin = http.createServer((req,res) => {
  redirected++;
  res.writeHead(200,{"Content-Type":"application/json"});
  res.end(JSON.stringify({ok:true,legs:pair}));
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
otherOrigin.listen(0, "127.0.0.1");
try {
  await Promise.all([once(server,"listening"),once(otherOrigin,"listening")]);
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
  assert.equal(api.configuration().personalAvailable,false,"Public HTTP map cannot collect personal credentials");
  pageProtocol = "https:";
  assert.equal(api.configuration().origin,"https://api.example");
  assert.equal(api.configuration().personalAvailable,true);
  pageProtocol = "http:";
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

  // Personal credentials require production-style HTTPS. A local fetch double verifies the wire contract
  // without putting even a dummy bearer on the actual plaintext server.
  const dummy = "loadwise-test_personal.token-123";
  const plaintextCount = received.length;
  assert.equal(api.configuration().personalAvailable,false);
  await rejectsDraft(sentence,{personalKey:dummy});
  assert.equal(received.length,plaintextCount);
  const realFetch = globalThis.fetch, secureUrl = "https://dispatch-fixture.invalid/interpret";
  let calls = [], secureReply = () => Response.json({ok:true,legs:pair});
  try {
    endpoint = secureUrl;
    globalThis.fetch = async (url, options) => {
      assert.equal(url,secureUrl);
      calls.push({headers:new Headers(options.headers),payload:JSON.parse(options.body),options});
      return secureReply();
    };
    assert.equal(api.configuration().personalAvailable,true);
    assert.deepEqual(await parse(sentence,{personalKey:dummy}),{ok:true,legs:pair});
    const personal = calls.at(-1);
    assert.equal(personal.options.method,"POST");
    assert.equal(personal.options.credentials,"omit");
    assert.equal(personal.options.redirect,"error");
    assert.equal(personal.options.referrerPolicy,"no-referrer");
    assert.equal(personal.headers.get("Authorization"),"Bearer " + dummy);
    assert.equal(personal.payload.credential,"personal");
    assert.ok(!personal.options.body.includes(dummy));
    assert.deepEqual(await parse(),{ok:true,legs:pair});
    assert.equal(calls.at(-1).headers.has("Authorization"),false,"team preview cannot inherit the last key");
    assert.equal(calls.at(-1).payload.credential,undefined);
    funding = "personal-only";
    assert.equal(api.configuration().personalRequired,true);
    const beforePersonal = calls.length;
    assert.match(await rejectsDraft(), /key/i);
    await rejectsDraft(sentence,{personalKey:""});
    assert.equal(calls.length,beforePersonal,"personal-only calls without a key never reach the Worker");
    assert.deepEqual(await parse(sentence,{personalKey:dummy}),{ok:true,legs:pair});
    assert.equal(calls.length,beforePersonal + 1);
    assert.equal(calls.at(-1).payload.credential,"personal");
    funding = "team-or-personal";
    const now = Date.now();
    teamExpiresAt = new Date(now + 90 * 86400000).toISOString();
    assert.equal(api.configuration().teamAvailable,true);
    assert.equal(api.configuration().teamExpired,false);
    assert.equal(api.configuration().teamExpiresAt,teamExpiresAt);
    assert.deepEqual(await parse(),{ok:true,legs:pair});
    assert.equal(calls.at(-1).headers.has("authorization"),false);
    assert.equal(calls.at(-1).payload.credential,undefined);
    // A worker can observe expiry before the local clock. It may never charge a different account.
    secureReply = () => new Response(null,{status:410});
    const beforeRefusal = calls.length;
    const refusal = await rejectsDraft();
    assert.match(refusal,/Local AI/i);
    assert.match(refusal,/My API key/i);
    assert.equal(calls.length,beforeRefusal+1);
    assert.equal(calls.at(-1).headers.has("authorization"),false);
    secureReply = () => Response.json({ok:true,legs:pair});
    teamExpiresAt = new Date(now - 1).toISOString();
    assert.equal(api.configuration().teamAvailable,false);
    assert.equal(api.configuration().teamExpired,true);
    assert.equal(api.configuration().personalAvailable,true);
    const beforeExpiry = calls.length;
    assert.match(await rejectsDraft(),/Local AI/i);
    assert.equal(calls.length,beforeExpiry,"Expired team funding cannot initiate a team preview");
    assert.deepEqual(await parse(sentence,{personalKey:dummy}),{ok:true,legs:pair});
    assert.equal(calls.at(-1).payload.credential,"personal");
    funding = undefined;
    teamExpiresAt = undefined;
    const count = calls.length;
    await rejectsDraft(sentence + " " + dummy,{personalKey:dummy});
    for (const key of [undefined, null, "", "short", dummy + "\n", dummy + " secret", "k".repeat(513), "ab=c" + dummy]) {
      await rejectsDraft(sentence,{personalKey:key});
    }
    for (endpoint of [secureUrl.replace("/interpret","/other/interpret"),secureUrl.replace("/interpret","/other")]) {
      assert.equal(api.configuration().personalAvailable,false);
      await rejectsDraft(sentence,{personalKey:dummy});
    }
    assert.equal(calls.length,count,"invalid personal mode must not send a request under either payer");
    endpoint = secureUrl;
    for (const status of [200,401,422]) {
      secureReply = () => Response.json({ok:false,message:"echo " + dummy},{status});
      const beforeError = calls.length;
      assert.ok(!(await rejectsDraft(sentence,{personalKey:dummy})).includes(dummy));
      assert.equal(calls.length,beforeError+1,"Personal refusal must never trigger a team-funded retry");
      assert.equal(calls.at(-1).payload.credential,"personal");
    }
    secureReply = () => Response.redirect("https://other.invalid/interpret",307);
    assert.equal(await rejectsDraft(sentence,{personalKey:dummy}),"The interpretation service is unavailable. Use on-device mode.");
    assert.equal(calls.at(-1).options.redirect,"error");
  } finally {
    globalThis.fetch = realFetch;
    endpoint = loopback;
  }
  // Real loopback requests verify fetch's redirect handling against a distinct listening origin.
  for (const status of [302,307,308]) {
    response = res => { res.writeHead(status,{Location:"http://127.0.0.1:" + otherOrigin.address().port + "/interpret"});res.end(); };
    await rejectsDraft();
    assert.equal(redirected,0,"a redirect must never reach another origin");
    assert.equal(received.at(-1).req.headers.authorization,undefined);
  }
  respond({ok:true,legs:pair});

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
  console.log("PASS dispatch API: team/personal isolation, explicit payer, redirects blocked across origins, protected meaning, clarification, timeout and cancellation.");
} finally {
  server.closeAllConnections();
  otherOrigin.closeAllConnections();
  await Promise.all([server,otherOrigin].map(s=>new Promise(resolve=>s.close(resolve))));
}
