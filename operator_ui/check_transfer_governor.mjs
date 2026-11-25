// Exercise the three actual authority histories from an offline reviewer page.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import path from "node:path";
import {pathToFileURL} from "node:url";
import {until,withBrowser} from "./chromium.mjs";

const [python,browser,html="build/native-transfer-inspector.html",out="build/native-transfer-browser"]=process.argv.slice(2);
if(!browser) throw Error("Pass Python and Chromium executable paths.");
await mkdir(out,{recursive:true});
const sha=bytes=>createHash("sha256").update(bytes).digest("hex");
const proof={html_sha256:sha(await readFile(html)),cases:{}};
const cases=[
  ["nominal","transfer-973d5f3c91f7114b","QNX governor","Delivered"],
  ["loss","transfer-cc70dd9e160a0360","Host expiry brake","Delivery incomplete"],
  ["clamp-open","clamp-fault-aad6308a0064909c","QNX governor","Delivery incomplete"]
];
await withBrowser(python,browser,async ({cdp,evaluate,click,info,exceptions})=>{
  proof.browser=info.product;
  await cdp("Network.enable");
  await cdp("Network.emulateNetworkConditions",{offline:true,latency:0,downloadThroughput:0,uploadThroughput:0});
  await cdp("Page.navigate",{url:pathToFileURL(path.resolve(html)).href+"#native-transfer"});
  await until(()=>evaluate("Boolean(document.querySelector('#native-transfer[data-run-id]'))"),"recorded inspector");
  const get=id=>evaluate('document.querySelector("#nt-'+id+'").textContent');
  const change=(id,value,type="change")=>evaluate("(()=>{const n=document.getElementById("+JSON.stringify("nt-"+id)+");n.value="+JSON.stringify(value)+";n.dispatchEvent(new Event("+JSON.stringify(type)+"))})()");
  for(const [width,height] of [[1440,900],[390,844]]){
    await cdp("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile:false});
    for(const [name,run,authority,mission] of cases){
      await evaluate('document.querySelector(\'[data-nt-case="'+name+'"]\').click()');
      assert.equal(await evaluate("document.querySelector('#native-transfer').dataset.runId"),run);
      assert.equal(await get("owner"),authority);
      assert.equal(await get("mission"),mission);
      const note=await get("outcome");
      const wire=await get("packet");
      if(name==="loss"){
        assert.match(note,/10\.105 s/);
        assert.match(note,/90\.0°/);
        assert.match(note,/release failed/);
        assert.equal(await get("approved"),"—");
      }else{
        assert.ok(wire.startsWith("LWXFER1 C "+run));
      }
      if(name==="clamp-open"){
        assert.equal(await get("grip"),"100% / 0%");
        assert.equal(await get("phase"),"interlock");
        assert.match(wire,/INTERLOCK LOW_CLEARANCE/);
        assert.match(note,/1,951 commands/);
      }
      const frame=await evaluate("(()=>{const s=document.querySelector('#native-transfer'),r=s.getBoundingClientRect();return [r.left,r.right,s.clientWidth,s.scrollWidth]})()");
      assert.ok(frame[0]>=-1&&frame[1]<=width+1&&frame[3]<=frame[2]+1,"Inspector overflows its available width");
      const present=await get("clock");
      await click("nt-play");
      await until(async()=>await get("clock")!==present,"playback advancement");
      await click("nt-play");
      await change("sample","2699","input");
      assert.equal(await get("clock"),"27.00 s");
      if(name==="clamp-open")assert.match(await get("contacts"),/Stand A/);
      await change("signal","position");
      assert.equal(await evaluate("document.querySelectorAll('#nt-graph path').length"),3);
      assert.ok(await evaluate("Array.from(document.querySelectorAll('#nt-graph path')).every(p=>p.getAttribute('d').startsWith('M')&&!p.getAttribute('d').includes('NaN'))"));
      await change("signal","torque");
      await change("event","0");
      const first=await get("clock");
      assert.ok(await evaluate("document.querySelector('#nt-event').selectedOptions[0].textContent.startsWith("+JSON.stringify(first)+")"),
                "Asynchronous playback did not seek to its first accepted command");
      if(width===1440){
        // Capture the actual export Blob, preventing this CI browser from writing to the user's Downloads.
        const sample=await evaluate(`(async()=>{let capture; const old=URL.createObjectURL,real=HTMLAnchorElement.prototype.click;
          try{URL.createObjectURL=b=>{capture=b;return old.call(URL,b)};HTMLAnchorElement.prototype.click=()=>{};
            document.querySelector("#nt-export").click();return JSON.parse(await capture.text())}
          finally{URL.createObjectURL=old;HTMLAnchorElement.prototype.click=real}})()`);
        assert.equal(sample.run_id,run);
        assert.equal(sample.qnx_reply?.split(" ")[2],run);
        const source=await readFile(path.join(sample.source,"controller/exchange.jsonl.gz"));
        assert.equal(sample.source_sha256["controller/exchange.jsonl.gz"],sha(source));
        proof.cases[name]={run,authority,mission,note,export_tick:sample.tick};
      }
    }
    await evaluate("document.querySelector('[data-nt-case=clamp-open]').click();document.querySelector('#native-transfer').scrollIntoView()");
    const shot=await cdp("Page.captureScreenshot",{format:"jpeg",quality:87});
    await writeFile(path.join(out,"inspector-"+width+".jpg"),Buffer.from(shot.data,"base64"));
  }
  assert.deepEqual(exceptions,[]);
});
await writeFile(path.join(out,"receipt.json"),JSON.stringify(proof,null,2)+"\n");
console.log(proof.browser+" verified all three recorded cases, both viewport sizes and sample exports.");
