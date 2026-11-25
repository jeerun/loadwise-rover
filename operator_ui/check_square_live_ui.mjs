// Test the optional local desk against its actual QNX session and retain the raw native receipts.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import path from "node:path";
import {fileURLToPath} from "node:url";
import {until,withBrowser} from "./chromium.mjs";
const root=fileURLToPath(new URL("../",import.meta.url)),out=path.join(root,"results/endurance-review/factory-square/browser"),proof=path.join(out,"live.json");
const sha=b=>createHash("sha256").update(b).digest("hex");
const html=sha(await readFile(path.join(root,"submission/Factory-Square.html"))),survey=sha(await readFile(path.join(root,"sim/factory_square.json")));
const archive=JSON.parse(await readFile(path.join(root,"results/endurance-v2/square-dispatch/native.json")));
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
  console.log("PASS browser → native QNX route admission, denied aisle and visible return to recorded mode on connection loss");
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
    await cdp("Network.emulateNetworkConditions",{offline:true,latency:0,downloadThroughput:0,uploadThroughput:0});
    await until(()=>evaluate("!squareLiveInspection().ready&&squareInspection().authority==='RECORDED_QNX'"),"loss of native presenter",10000);
    observed.connection_loss=await evaluate("({authority:squareInspection().authority,submit_disabled:document.getElementById('liveSubmit').disabled,displayed_live_reply:!!squareLiveInspection().reply})");
    assert.deepEqual(exceptions,[]);await mkdir(out,{recursive:true});await writeFile(proof,JSON.stringify(observed,null,2)+"\n");
  });
}
await saved();
