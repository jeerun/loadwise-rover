// Exercise the staged map and its real HTTP client against a controlled loopback interpreter.
import assert from "node:assert/strict";
import {once} from "node:events";
import {mkdir, writeFile} from "node:fs/promises";
import {createServer} from "node:http";
import {join, resolve} from "node:path";
import {until, withBrowser} from "./chromium.mjs";

const [python, chrome, stage, output] = process.argv.slice(2);
if (!output) throw Error("Usage: node operator_ui/check_dispatch_api_map.mjs PYTHON CHROME STAGE OUTPUT");
const sentence = "Send a 33 kg pallet to Shipping F and another to Packing D";
const legs = ["shipping", "packing"].map(destination => ({vehicle:null, task:"loaded-pallet", destination}));
const receipt = {scope:"Staged browser map and real cross-origin POST to a loopback fixture. No hosted inference or live QNX trial."};
await mkdir(output,{recursive:true});

await withBrowser(python, chrome, async ({cdp, click, evaluate, origin, info, exceptions}) => {
  assert.equal(new URL(origin).hostname, "127.0.0.1");
  const posts = [];
  let preflights = 0;
  const fixture = createServer(async (req, res) => {
    if (req.url !== "/interpret" || req.headers.origin !== origin) { res.writeHead(403).end(); return; }
    res.setHeader("Access-Control-Allow-Origin",origin);
    if (req.method === "OPTIONS") {
      preflights++;
      res.writeHead(204,{"Access-Control-Allow-Methods":"POST", "Access-Control-Allow-Headers":"Content-Type"}).end();
      return;
    }
    if (req.method !== "POST") { res.writeHead(405).end(); return; }
    const chunks=[];
    for await (const chunk of req) chunks.push(chunk);
    posts.push({body:JSON.parse(Buffer.concat(chunks).toString()), res});
  });
  fixture.listen(0,"127.0.0.1");
  await once(fixture,"listening");
  try {
    receipt.browser = info.product;
    const url = `http://127.0.0.1:${fixture.address().port}/interpret`;
    const rows = () => evaluate("Array.from(document.querySelectorAll('#dispatchLegs li'),e=>[e.dataset.draftVehicle,e.dataset.draftDestination])");
    const history = () => evaluate("squareFleetInspection().history.map(({order,vehicle,to,seq,decision})=>({order,vehicle,to,seq,decision}))");
    const positions = () => evaluate("squareFleetInspection().vehicles.filter(v=>v.kind==='forklift').map(v=>({id:v.id,xy:v.xy}))");
    const enter = async text => {
      await evaluate("dispatchRequest.focus();dispatchRequest.select()");
      await cdp("Input.insertText",{text});
    };
    const send = (post, responseLegs) => post.res.end(JSON.stringify({ok:true,legs:responseLegs}));
    const nextPost = async count => {
      await click("dispatchPreview");
      const post = await until(()=>posts[count-1],"Interpreter POST " + count,5000);
      assert.equal(post.body.text,sentence);
      assert.ok(post.body.catalogue.stations.some(s=>s.id==="shipping"));
      assert.ok(post.body.catalogue.vehicles.some(v=>v.id==="forklift-2"));
      post.res.setHeader("Content-Type","application/json");
      return post;
    };

    await cdp("Page.navigate",{url:origin+"/"});
    await until(()=>evaluate("!!document.getElementById('dispatchOpen') && !!window.squareFleetInspection").catch(()=>false),"Staged map",60000);
    // Set the optional deployment metadata only in this temporary browser document.
    await evaluate("document.querySelector('meta[name=loadwise-dispatch-api]')?.remove()");
    await click("dispatchOpen");
    await until(()=>evaluate("document.activeElement.id==='dispatchRequest'"),"Composer");
    assert.ok(await evaluate("dispatchModeLocal.checked"));
    await click("dispatchModeApi");
    assert.ok(await evaluate("dispatchPreview.disabled"));
    assert.equal(await evaluate("dispatchModeNote.textContent"),"OpenAI API is not connected for this site. Use Local AI.");
    assert.deepEqual(await history(),[]);
    await evaluate(`(()=>{const m=document.createElement('meta');m.name='loadwise-dispatch-api';m.content=${JSON.stringify(url)};document.head.append(m)})()`);
    await click("dispatchModeLocal");await click("dispatchModeApi");await enter(sentence);
    assert.equal(posts.length,0);
    const delayed = await nextPost(1);
    await enter("Send FL1 to Shipping F");
    await click("dispatchModeLocal");
    send(delayed,legs);
    await click("dispatchPreview");
    assert.deepEqual(await rows(),[["forklift","shipping"]],"Obsolete API response cannot replace the edited local draft");
    assert.deepEqual(await history(),[]);

    await click("dispatchModeApi");await enter(sentence);
    const wrong = await nextPost(2);
    send(wrong,[...legs].reverse());
    await until(()=>evaluate("dispatchStatus.dataset.state==='error'"),"Mismatch rejected");
    assert.deepEqual(await rows(),[]);
    assert.deepEqual(await history(),[]);

    const before = await positions();
    const valid = await nextPost(3);
    send(valid,legs);
    await until(async()=>(await rows()).length===2,"Grounded API preview");
    assert.deepEqual(await rows(),[["forklift","shipping"],["forklift-2","packing"]]);
    receipt.pins=await evaluate("Array.from(document.querySelectorAll('#fleetLayer [data-dispatch-draft]'),e=>({pin:e.dataset.fleetActor||e.dataset.fleetStation,leg:e.dataset.dispatchDraft,visible:!!e.getClientRects().length}))");
    for (const [pin,leg] of [["forklift","1"],["shipping","1"],["forklift-2","2"],["packing","2"]]) {
      assert.ok(receipt.pins.some(p=>p.pin===pin && p.leg===leg && p.visible),"Visible projected pin " + pin);
    }
    assert.deepEqual(await positions(),before,"Interpreting or previewing cannot move either truck");
    assert.deepEqual(await history(),[]);
    await click("dispatchConfirm");
    receipt.orders=await history();
    assert.deepEqual(receipt.orders.map(r=>[r.vehicle,r.to,r.decision]),[["forklift","shipping","ADMIT"],["forklift-2","packing","ADMIT"]]);
    assert.ok(preflights>=1,"Browser enforced cross-origin JSON preflight");
    assert.equal(posts.length,3);
    assert.deepEqual(exceptions,[]);
    receipt.preflights=preflights;receipt.posts=posts.length;
  } finally {
    fixture.closeAllConnections();
    fixture.close();
  }
},["--stage",resolve(stage)],"operator_ui/serve_camera_stage.py");
await writeFile(join(output,"api-map.json"),JSON.stringify(receipt,null,2)+"\n");
console.log("Dispatch modes passed on the staged map with three loopback requests and two confirmed orders.");
