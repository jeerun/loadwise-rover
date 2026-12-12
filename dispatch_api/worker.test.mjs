import assert from "node:assert/strict";
import {test} from "node:test";
import {readFileSync} from "node:fs";
import worker from "./worker.mjs";
import service from "../operator_ui/static/fleet_dispatch_service.json" with {type:"json"};

const origin = "https://jeerun.github.io";
const url = "https://example.invalid/interpret";
const {stations} = JSON.parse(readFileSync(new URL("../sim/factory_square.json",import.meta.url)));
const catalogue = {
  stations:stations.map(({id,name,department})=>({id,name,department})),
  vehicles:["forklift","forklift-2","carrier","carrier-2","scout"].map(id=>({id,kind:id.split("-")[0],name:id})),
  tasks:[
    {id:"loaded-pallet",label:"Loaded pallet",mass_kg:33,destinations:["shipping","packing","storage","dispatch"]},
    {id:"parts-case",label:"Parts case",mass_kg:30,destinations:["storage-low","storage-raised","conveyor"]},
    {id:"scout-visit",label:"Scout visit",mass_kg:null,destinations:["service","packing","dispatch"]}
  ]
};
const sentence = "Send FL1 to Shipping F and FL2 to Packing D";
const legs = ["shipping","packing"].map((destination,i)=>({task:"loaded-pallet",destination,vehicle:catalogue.vehicles[i].id}));
const body = (text=sentence) => JSON.stringify({text,catalogue});
const personalBody = (text=sentence) => JSON.stringify({text,catalogue,credential:"personal"});
const visitorKey = "private-test-token_9.~+/-=";
function request(payload=body(), headers={}) {
  return new Request(url,{method:"POST",headers:{"Content-Type":"application/json",Origin:origin,...headers},body:payload});
}
function completion(draft) {
  return Response.json({status:"completed",output:[{type:"message",role:"assistant",status:"completed",
    content:[{type:"output_text",text:JSON.stringify(draft)}]}]});
}
function mock(t) {
  const expires = Date.parse(service.team_expires_at);
  assert.ok(Number.isFinite(expires));
  t.mock.method(Date,"now",()=>expires - 60000);
  const env={
    calls:[],ALLOWED_ORIGIN:origin,OPENAI_API_KEY:"unit-test-placeholder",OPENAI_MODEL:"gpt-6-luna",
    DISPATCH_LIMIT:{async limit({key}) { assert.equal(key,"interpret"); return {success:true}; }},
    reply:()=>completion({legs})
  };
  t.mock.method(globalThis,"fetch",async (endpoint, options) => {
    env.calls.push({endpoint,options,input:JSON.parse(options.body)});
    return env.reply();
  });
  return env;
}
async function failure(req,env,status) {
  const response = await worker.fetch(req,env);
  assert.equal(response.status,status);
  const json = await response.json();
  assert.deepEqual(Object.keys(json).sort(),["message","ok"]);
  assert.equal(json.ok,false);
  assert.ok(json.message.length > 5);
  return response;
}

test("calls the mocked OpenAI Responses endpoint once and returns two grounded preview legs",async t=>{
  const env=mock(t), response=await worker.fetch(request(),env);
  assert.deepEqual(await response.json(),{ok:true,legs});
  assert.equal(env.calls.length,1);
  const [{endpoint,input,options}] = env.calls;
  assert.equal(endpoint,"https://api.openai.com/v1/responses");
  assert.equal(options.method,"POST");
  assert.equal(options.redirect,"manual");
  assert.equal(options.headers.Authorization,"Bearer unit-test-placeholder");
  assert.ok(options.signal instanceof AbortSignal);
  assert.equal(input.model,env.OPENAI_MODEL);
  assert.equal(input.store,false);
  assert.equal(input.stream,false);
  assert.equal(input.max_output_tokens,320);
  assert.equal(input.text.format.type,"json_schema");
  assert.equal(input.text.format.strict,true);
  assert.equal(input.text.format.schema.additionalProperties,false);
  assert.equal(input.input,sentence);
  assert.ok(!options.body.includes(env.OPENAI_API_KEY));
  assert.equal(response.headers.get("Access-Control-Allow-Origin"),origin);
  assert.equal(response.headers.get("Cache-Control"),"no-store");
});

test("grounded paraphrase can use model JSON text and preserve automatic assignment",async t=>{
  const env=mock(t);
  env.reply=()=>completion({legs:legs.map(l=>({...l,vehicle:"auto"}))});
  const response=await worker.fetch(request(body("Could you arrange to ferry two pallets over to Shipping F and Packing D?")),env);
  assert.deepEqual(await response.json(),{ok:true,legs:legs.map(l=>({...l,vehicle:null}))});
});

test("API idioms retain ordinal forklift assignments and all map constraints",async t=>{
  const env=mock(t);
  const text="Please ferry the first forklift over to Shipping F and the second forklift over to Packing D";
  assert.deepEqual(await (await worker.fetch(request(body(text)),env)).json(),{ok:true,legs});
  assert.equal(env.calls.length,1);
  await failure(request(body("Please ferry one pallet to Shipping F and another to Mars")),env,422);
  assert.equal(env.calls.length,1);
});

test("both deployed map origins can preview while other origins fail before inference",async t=>{
  const env=mock(t);
  const {vars}=JSON.parse(readFileSync(new URL("./wrangler.jsonc",import.meta.url)));
  const domain="https://loadwiserover.com";
  await failure(request(body(),{Origin:domain}),env,403);
  Object.assign(env,vars);
  const preflight=Origin=>worker.fetch(new Request(url,{method:"OPTIONS",headers:{
    Origin, "Access-Control-Request-Method":"POST", "Access-Control-Request-Headers":"content-type, authorization"
  }}),env);
  for (const Origin of [origin,domain]) {
    const response=await preflight(Origin);
    assert.equal(response.status,204);
    assert.equal(response.headers.get("Access-Control-Allow-Origin"),Origin);
    assert.equal(response.headers.get("Vary"),"Origin");
    for (const req of [request(body(),{Origin}),request(personalBody(),{Origin,Authorization:"Bearer "+visitorKey})]) {
      const draft=await worker.fetch(req,env);
      assert.equal(draft.headers.get("Access-Control-Allow-Origin"),Origin);
      assert.deepEqual(await draft.json(),{ok:true,legs});
    }
  }
  for (const Origin of ["null","http://loadwiserover.com","https://www.loadwiserover.com",domain+":8443",
    domain+".example.test",domain+"/",domain+"@example.test"]) {
    const refused=await preflight(Origin);
    assert.equal(refused.status,403);
    assert.equal(refused.headers.has("Access-Control-Allow-Origin"),false);
    await failure(request(body(),{Origin}),env,403);
  }
  env.ALLOWED_CUSTOM_ORIGIN="";
  assert.equal((await preflight(domain)).status,403);
  assert.equal((await preflight(origin)).status,204);
  assert.equal(env.calls.length,4);
});

test("only the map origin, POST and the two supported CORS headers pass preflight",async t=>{
  const env=mock(t);
  const forbidden=await failure(request(body(),{Origin:origin + ".example.test"}),env,403);
  assert.equal(forbidden.headers.get("Access-Control-Allow-Origin"),null);
  for (const [method,headers,status] of [["POST","content-type",204],["POST","Content-Type, Authorization",204],
    ["DELETE","content-type",403],["POST","authorization, x-api-key",403]]) {
    const req=new Request(url,{method:"OPTIONS",headers:{Origin:origin,"Access-Control-Request-Method":method,"Access-Control-Request-Headers":headers}});
    const response=await worker.fetch(req,env);
    assert.equal(response.status,status);
    if (status===204) {
      assert.equal(response.headers.get("Access-Control-Allow-Headers"),"Content-Type, Authorization");
      assert.equal(response.headers.get("Access-Control-Allow-Credentials"),null);
    }
  }
  await failure(new Request(url,{headers:{Origin:origin}}),env,405);
  await failure(new Request(url+"/execute",{headers:{Origin:origin}}),env,404);
  await failure(request(body(),{Origin:"null"}),env,403);
  assert.equal(env.calls.length,0);
});

test("an opted-in visitor pays for one grounded preview with or without a team key",async t=>{
  const env=mock(t), auth={Authorization:"Bearer " + visitorKey};
  for (const teamKey of ["team-key-for-test",""]) {
    env.OPENAI_API_KEY=teamKey;
    const response=await worker.fetch(request(personalBody(),auth),env);
    assert.deepEqual(await response.json(),{ok:true,legs});
    const {endpoint,input,options}=env.calls.at(-1);
    assert.equal(endpoint,"https://api.openai.com/v1/responses");
    assert.equal(options.redirect,"manual");
    assert.equal(options.headers.Authorization,auth.Authorization);
    assert.equal(options.body.includes(visitorKey),false);
    assert.equal(input.store,false);
  }
  assert.equal(env.calls.length,2);
  await failure(request(),env,503);
  assert.equal(env.calls.length,2,"a later team request cannot reuse the previous visitor's key");
});

test("the deployed OPENAI_API secret funds only explicitly selected team requests",async t=>{
  const env=mock(t);
  delete env.OPENAI_API_KEY;
  env.OPENAI_API="team-secret-placeholder";
  const response=await worker.fetch(request(),env);
  assert.equal(response.status,200);
  assert.equal(env.calls[0].options.headers.Authorization,"Bearer " + env.OPENAI_API);
  assert.ok(!(await response.text()).includes(env.OPENAI_API));
  await failure(request(personalBody()),env,401);
  assert.equal(env.calls.length,1);
});

test("only the team credential expires after the fixed 90-day UTC window",async t=>{
  const env=mock(t);
  const end = Date.parse(service.team_expires_at);
  const start = end - 90 * 86400000;
  for (const now of [start - 1, end, end + 1]) {
    Date.now.mock.mockImplementation(()=>now);
    await failure(request(),env,410);
  }
  assert.equal(env.calls.length,0);
  const auth={Authorization:"Bearer " + visitorKey};
  assert.equal((await worker.fetch(request(personalBody(),auth),env)).status,200);
  assert.equal(env.calls[0].options.headers.Authorization,auth.Authorization);
  for (const now of [start,end - 1]) {
    Date.now.mock.mockImplementation(()=>now);
    assert.equal((await worker.fetch(request(),env)).status,200);
    assert.equal(env.calls.at(-1).options.headers.Authorization,"Bearer " + env.OPENAI_API_KEY);
  }
  env.DISPATCH_LIMIT.limit=async()=>{
    Date.now.mock.mockImplementation(()=>end);
    return {success:true};
  };
  await failure(request(),env,410);
  assert.equal(env.calls.length,3,"a request crossing the cutoff must stop before inference");
});

test("bad credentials, missing personal intent, insecure endpoints and wrong origins never reach OpenAI",async t=>{
  const env=mock(t);
  for (const authorization of ["", "Bearer", "Basic " + visitorKey, "Bearer short",
    "Bearer " + "a".repeat(513), "Bearer key with spaces", "Bearer a visitor, Bearer " + visitorKey,
    "Bearer aaa=bbb012345678901234567"]) {
    await failure(request(personalBody(),{Authorization:authorization}),env,401);
  }
  await failure(request(personalBody()),env,401);
  const auth={Authorization:"Bearer " + visitorKey};
  await failure(request(body(),auth),env,400);
  await failure(request(JSON.stringify({text:sentence,catalogue,credential:"team"}),auth),env,400);
  const insecure=new Request(url.replace("https:","http:"),request(personalBody(),auth));
  await failure(insecure,env,403);
  const localOrigin="http://localhost:8181";
  await failure(request(personalBody(),{...auth,Origin:localOrigin}),{...env,ALLOWED_ORIGIN:localOrigin},403);
  await failure(request(personalBody(),{...auth,Origin:"https://other.invalid"}),env,403);
  await failure(new Request(url + "?key=example",request(personalBody(),auth)),env,404);
  assert.equal(env.calls.length,0);
});

test("personal previews share quota and semantics, suppress reflected keys, never retry against the team account",async t=>{
  const env=mock(t), auth={Authorization:"Bearer " + visitorKey};
  const loggers=["log","debug","info","warn","error"].map(name=>t.mock.method(console,name,()=>{}));
  await failure(request(personalBody("Don't send a pallet to shipping"),auth),env,422);
  await failure(request(personalBody(),auth),{...env,DISPATCH_LIMIT:{limit:async()=>({success:false})}},429);
  assert.equal(env.calls.length,0);
  for (const [upstream,expected] of [[401,401],[403,401],[429,429],[500,503],[302,503]]) {
    env.reply=()=>new Response(visitorKey,{status:upstream,headers:{Location:"https://other.invalid/" + visitorKey}});
    const response=await worker.fetch(request(personalBody(),auth),env);
    assert.equal(response.status,expected);
    assert.equal((await response.text()).includes(visitorKey),false);
    assert.equal(JSON.stringify([...response.headers]).includes(visitorKey),false);
  }
  env.reply=()=>completion({legs:[{...legs[0],destination:visitorKey}]});
  const malformed=await worker.fetch(request(personalBody(),auth),env);
  assert.equal(malformed.status,422);
  assert.equal((await malformed.text()).includes(visitorKey),false);
  assert.equal(env.calls.length,6);
  assert.ok(env.calls.every(call=>call.endpoint==="https://api.openai.com/v1/responses" &&
    call.options.redirect==="manual" && call.options.headers.Authorization===auth.Authorization));
  assert.ok(loggers.every(fn=>fn.mock.callCount()===0));
});

test("malformed, oversized and unsupported requests use zero model calls",async t=>{
  const env=mock(t);
  await failure(request(body(),{"Content-Type":"text/plain"}),env,415);
  await failure(request("["),env,400);
  await failure(request(" ".repeat(8200)),env,413);
  await failure(request(body(),{"Content-Length":"10000000"}),env,413);
  await failure(request(JSON.stringify({text:sentence,model:"other-model",catalogue})),env,400);
  await failure(request(JSON.stringify({text:sentence,catalogue:{...catalogue,stations:[{id:"unknown",name:"?",department:"Z"}]}})),env,400);
  for (const text of ["", "a".repeat(351),String.fromCodePoint(0xe01)+" FL1 to F", "Don't send a pallet to shipping","Send FL1 to shipping from packing"]) {
    await failure(request(body(text)),env,422);
  }
  assert.equal(env.calls.length,0);
});

test("rejects fabricated receivers, swapped legs, unconstrained commands and duplicate vehicles",async t=>{
  const env=mock(t);
  for (const draft of [
    {legs:[]}, {legs:[{...legs[0],destination:"floor-z"}]}, {legs:[{...legs[0],task:"scout-visit"}]},
    {legs:[legs[0],{...legs[1],vehicle:legs[0].vehicle}]}, {legs:[...legs].reverse()}, {legs,execute:true},
    {legs:[{...legs[0],speed:3},legs[1]]}
  ]) {
    env.reply=()=>completion(draft);
    await failure(request(),env,422);
  }
  env.reply=()=>completion({legs:legs.map(l=>({...l,vehicle:"auto"}))});
  for (const text of ["Pallets requested at shipping, packing and outbound, please",
    "Please arrange three pallets for shipping and packing", "We need 300 kg pallets delivered to shipping and packing"]) {
    await failure(request(body(text)),env,422);
  }
});

test("rate limits, missing OpenAI key and provider errors offer a readable fallback",async t=>{
  const env=mock(t);
  env.DISPATCH_LIMIT={limit:async()=>({success:false})};
  assert.equal((await failure(request(),env,429)).headers.get("Retry-After"),"60");
  assert.equal(env.calls.length,0);
  await failure(request(),{...env,OPENAI_API_KEY:""},503);
  await failure(request(),{...env,OPENAI_MODEL:""},503);
  await failure(request(),{...env,DISPATCH_LIMIT:null},503);
  assert.equal(env.calls.length,0);
  env.DISPATCH_LIMIT={limit:async()=>({success:true})};
  env.reply=()=>new Response("private upstream details",{status:401});
  const response=await worker.fetch(request(),env);
  assert.equal(response.status,503);
  assert.doesNotMatch(await response.text(),/private upstream details/);
});

test("all redirects stop at the original provider with no credential forwarding",async t=>{
  const env=mock(t);
  for (const status of [301,302,303,307,308]) {
    env.reply=()=>new Response(null,{status,headers:{Location:"https://elsewhere.invalid/" + env.OPENAI_API_KEY}});
    const before=env.calls.length;
    await failure(request(),env,503);
    assert.equal(env.calls.length,before + 1);
    assert.equal(env.calls.at(-1).endpoint,"https://api.openai.com/v1/responses");
    assert.equal(env.calls.at(-1).options.redirect,"manual");
  }
});

test("distinguishes team quota, model and authentication errors without reflecting provider content",async t=>{
  const env=mock(t);
  for (const [status,code,expected,message] of [
    [401,"invalid_api_key",503,/authentication/],[404,"model_not_found",503,/cannot access/],
    [429,"insufficient_quota",503,/credits/],[429,"credit_balance_exhausted",503,/credits/],
    [429,"rate_limit_exceeded",429,/busy/],[400,"invalid_request_error",503,/request format/]
  ]) {
    env.reply=()=>Response.json({error:{code,message:env.OPENAI_API_KEY}},{status});
    const response=await worker.fetch(request(),env);
    const text=await response.text();
    assert.equal(response.status,expected);
    assert.match(text,message);
    assert.ok(!text.includes(env.OPENAI_API_KEY));
  }
});

test("refused, incomplete, ambiguous and oversized OpenAI responses never produce previews",async t=>{
  const env=mock(t);
  const refused={type:"message",role:"assistant",status:"completed",content:[{type:"refusal",refusal:"private refusal"}]};
  for (const [output,status] of [
    [{status:"completed",output:[refused]},422],
    [{status:"incomplete",output:[]},503],
    [{status:"completed",output:[],output_text:JSON.stringify({legs})},422],
    [{status:"completed",output:[refused,refused]},422]
  ]) {
    env.reply=()=>Response.json(output);
    await failure(request(),env,status);
  }
  env.reply=()=>new Response(" ".repeat(20000));
  await failure(request(),env,503);
  env.OPENAI_MODEL="team-selected-gpt-model";
  env.reply=()=>completion({legs});
  assert.equal((await worker.fetch(request(),env)).status,200);
  assert.equal(env.calls.at(-1).input.model,"team-selected-gpt-model");
});
