import assert from "node:assert/strict";
import {test} from "node:test";
import {readFileSync} from "node:fs";
import worker from "./worker.mjs";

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
function request(payload=body(), headers={}) {
  return new Request(url,{method:"POST",headers:{"Content-Type":"application/json",Origin:origin,...headers},body:payload});
}
function completion(draft) {
  return Response.json({status:"completed",output:[{type:"message",role:"assistant",status:"completed",
    content:[{type:"output_text",text:JSON.stringify(draft)}]}]});
}
function mock(t) {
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
  assert.equal(options.redirect,"error");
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

test("unknown origins, preflight methods and custom credential headers are rejected without inference",async t=>{
  const env=mock(t);
  const forbidden=await failure(request(body(),{Origin:origin + ".example.test"}),env,403);
  assert.equal(forbidden.headers.get("Access-Control-Allow-Origin"),null);
  for (const [method,headers,status] of [["POST","content-type",204],["DELETE","content-type",403],["POST","authorization",403]]) {
    const req=new Request(url,{method:"OPTIONS",headers:{Origin:origin,"Access-Control-Request-Method":method,"Access-Control-Request-Headers":headers}});
    assert.equal((await worker.fetch(req,env)).status,status);
  }
  await failure(new Request(url,{headers:{Origin:origin}}),env,405);
  await failure(new Request(url+"/execute",{headers:{Origin:origin}}),env,404);
  await failure(request(body(),{Origin:"null"}),env,403);
  assert.equal(env.calls.length,0);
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
