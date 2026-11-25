// Test the optional local desk against its actual QNX session and retain the raw native receipts.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import path from "node:path";
import {fileURLToPath} from "node:url";
import {until,withBrowser} from "./chromium.mjs";
const root=fileURLToPath(new URL("../",import.meta.url)),out=path.join(root,"results/endurance-review/factory-square/browser"),proof=path.join(out,"live.json");
const sha=b=>createHash("sha256").update(b).digest("hex");
const htmlBytes=await readFile(path.join(root,"submission/Factory-Square.html")),html=sha(htmlBytes),survey=sha(await readFile(path.join(root,"sim/factory_square.json")));
const archive=JSON.parse(await readFile(path.join(root,"results/endurance-v2/square-dispatch/native.json")));
const routes=JSON.parse(await readFile(path.join(root,"results/endurance-v2/square-dispatch/report.json"))).cases;
const fleetInputs=["carrier-dispatch-shipping-open","forklift-packing-storage-open","scout-service-packing-open",
  "carrier-packing-conveyor-open","scout-storage-shipping-open"].map(id=>routes.find(r=>r.case===id));
function join(record,expected){
  const r=record.reply,q=r.request.split(/\s+/),a=r.reply.split(/\s+/);
  assert.equal(q[0],"LWSQ1");assert.equal(a[0],"LWSQ1");assert.equal(a[1],"C");assert.equal(a[2],q[1]);assert.equal(+a[3],+q[3]);
  assert.equal(r.run_id,q[1]);assert.notEqual(r.run_id,archive.run_id);assert.equal(q[2],survey);assert.equal(r.site_sha256,survey);
  assert.equal(r.guest_elf_sha256,archive.guest_elf_sha256);assert.equal(r.guest_identity.system,"QNX");assert.equal(r.guest_identity.release,"8.0.0");
  assert.equal(a[4],expected);assert.equal(r.decision,expected);assert.equal(a[5],r.reason);assert.equal(record.authority,"LIVE_QNX");
  assert.deepEqual(a.slice(9,-1),r.waypoints);assert.equal(+a.at(-1),r.guest_decision_ns);assert.ok(r.host_roundtrip_ns>0);
}
async function saved(){
  const b=JSON.parse(await readFile(proof));assert.equal(b.schema,"loadwise-square-live-browser/1");assert.equal(b.page_sha256,html);assert.equal(b.site_sha256,survey);
  join(b.admitted,"ADMIT");join(b.held,"HOLD");assert.equal(b.held.reply.reason,"AISLE_CLOSED");assert.equal(b.connection_loss.authority,"RECORDED_QNX");
  assert.equal(b.connection_loss.submit_disabled,true);assert.equal(b.connection_loss.displayed_live_reply,false);
  if(htmlBytes.includes("window.squarePresenterRoute=requestRoute")){
    assert.equal(b.fleet.length,5);const seq=new Set();
    for(const [i,r] of b.fleet.entries()){join({authority:r.mode,reply:r},fleetInputs[i].decision);
      assert.equal(r.case,fleetInputs[i].case);assert.equal(r.run_id,b.admitted.reply.run_id);seq.add(r.seq);
      assert.deepEqual(r.xy_m,fleetInputs[i].xy_m);assert.deepEqual(r.edge_ids,fleetInputs[i].edge_ids);}
    assert.equal(seq.size,5);assert.equal(b.automatic_arrival.routeAuthority,"LIVE_QNX");assert.equal(b.automatic_arrival.mission,"docked");
    assert.equal(b.automatic_arrival.routeRun,b.admitted.reply.run_id);assert.ok(+b.automatic_arrival.routeSeq>0&&Math.abs(+b.automatic_arrival.x-46.3)<.09);
    assert.equal(b.shift.length,5);assert.equal(new Set(b.shift.map(v=>v.seq)).size,5);
    assert.ok(b.shift.every(v=>v.authority==="LIVE_QNX"&&v.run_id===b.admitted.reply.run_id&&v.decision==="ADMIT"&&v.waypoints.length>=2));
    assert.equal(b.connection_loss.fleet_request,"QNX_DISCONNECTED");
  }
  console.log("PASS browser → native QNX admission, denied aisle and visible disconnect",b.shift?"· five live fleet orders and one autonomous dock":"");
}
const [python,browser,url]=process.argv.slice(2);
if(python!=="--check"){
  if(!python||!browser||!url)throw Error("Usage: node operator_ui/check_square_live_ui.mjs <python> <chrome> http://127.0.0.1:<port>/Factory-Square.html or --check");
  const u=new URL(url);assert.equal(u.protocol,"http:");assert.ok(["127.0.0.1","localhost","[::1]"].includes(u.hostname));
  await withBrowser(python,browser,async({cdp,evaluate,click,info,exceptions})=>{
    await cdp("Network.enable");await cdp("Page.navigate",{url:u.href});
    await until(()=>evaluate("document.body?.dataset.ready==='yes'&&window.squareLiveInspection?.().ready"),"local real QNX, current square page",20000);
    assert.equal(await evaluate("document.getElementById('liveDesk').hidden"),false);
    const observed={schema:"loadwise-square-live-browser/1",browser:info.product,page_sha256:html,site_sha256:survey};
    for(const [key,caseId,decision] of [["admitted","carrier-dispatch-shipping-open","ADMIT"],["held","carrier-blocked-conveyor","HOLD"]]){
      await evaluate("location.hash="+JSON.stringify(caseId));
      await until(()=>evaluate("squareInspection().case==="+JSON.stringify(caseId)),"selected recorded input");
      assert.equal(await evaluate("squareInspection().authority"),"RECORDED_QNX");await click("liveSubmit");
      await until(()=>evaluate("squareInspection().authority==='LIVE_QNX'&&squareLiveInspection().reply!==null"),"native reply "+decision,12000);
      const r=await evaluate("({authority:squareInspection().authority,reply:squareLiveInspection().reply})");join(r,decision);observed[key]=r;
    }
    if(await evaluate("typeof window.squarePresenterRoute==='function'")){
      observed.fleet=await evaluate("Promise.all("+JSON.stringify(fleetInputs)+".map(c=>window.squarePresenterRoute(c)))");
      await click("takeControl");await until(()=>evaluate("document.querySelector('#pilot')?.open"),"local carrier view");
      await click("pilotDispatch");
      observed.automatic_arrival=await until(()=>evaluate("document.querySelector('#pilot').dataset.mission==='docked'&&({...document.querySelector('#pilot').dataset})"),"native-admitted autonomous delivery",35000);
      await click("leavePilot");
      await click("fleetMode");await click("fleetShift");
      observed.shift=await until(()=>evaluate("(()=>{const v=squareFleetInspection().vehicles;return v.length===5&&v.every(a=>a.authority==='LIVE_QNX'&&a.seq)&&v.map(({id,kind,state,seq,decision,authority,run_id,waypoints,target})=>({id,kind,state,seq,decision,authority,run_id,waypoints,target}));})()"),"five factory orders admitted by the connected guest",18000);
      await click("fleetMode");
    }
    await cdp("Network.emulateNetworkConditions",{offline:true,latency:0,downloadThroughput:0,uploadThroughput:0});
    await until(()=>evaluate("!squareLiveInspection().ready&&squareInspection().authority==='RECORDED_QNX'"),"loss of native presenter",10000);
    observed.connection_loss=await evaluate("({authority:squareInspection().authority,submit_disabled:document.getElementById('liveSubmit').disabled,displayed_live_reply:!!squareLiveInspection().reply})");
    if(observed.fleet)observed.connection_loss.fleet_request=await evaluate("window.squarePresenterRoute("+JSON.stringify(fleetInputs[0])+").then(()=> 'UNEXPECTED_GRANT',e=>e.message)");
    assert.deepEqual(exceptions,[]);await mkdir(out,{recursive:true});await writeFile(proof,JSON.stringify(observed,null,2)+"\n");
  });
}
await saved();
