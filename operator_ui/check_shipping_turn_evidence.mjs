import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,mkdtemp,readFile,rmdir,unlink,writeFile} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join,resolve} from "node:path";
import {pathToFileURL} from "node:url";
import {withBrowser,until} from "./chromium.mjs";
import {publicSquareIdentity} from "./public_square_identity.mjs";

const [python,chrome,input,output]=process.argv.slice(2);
// The staged wrapper needs a secure context for its digest. Exercise it before deploy on loopback.
const remote=python==="--check-public"||/^(?:https:\/\/|http:\/\/127\.0\.0\.1:\d+\/)/.test(input||"");
const entry=resolve(remote?"submission/Shipping-Turn-Evidence.html":input||"submission/Shipping-Turn-Evidence.html");
const out=resolve(output||"results/endurance-review/shipping-loaded-turn/browser"+(remote?"/online":""));
const sha=b=>createHash("sha256").update(b).digest("hex");
const app=await readFile(entry),match=app.toString().match(/<script id="turnEvidence" type="application\/json">([\s\S]*?)<\/script>/);
assert.ok(match,"Missing embedded evidence");
const embedded=JSON.parse(match[1]),base=embedded.sources.base,report=JSON.parse(await readFile(join(base,"report.json")));
const high=report.runs.find(r=>r.mode==="QNX"&&r.initial_height==="high");
const raised=report.runs.find(r=>r.mode==="HOST_DIRECT"&&r.initial_height==="high"&&r.step_s===.001);
const low=report.runs.find(r=>r.mode==="HOST_DIRECT"&&r.initial_height==="low"&&r.step_s===.001);
const check=(text,num,digits)=>assert.ok(text.includes(Number(num).toFixed(digits)),text+" lacks "+Number(num).toFixed(digits));
const sizes={desktop:[1440,900],phone:[390,844],narrow:[320,690]};
const archivesDir="results/endurance-review/shipping-loaded-turn/downloads";
async function validate(record){
  assert.equal(record.page_sha256,sha(app));assert.deepEqual(record.exceptions,[]);assert.equal(record.report_sha256,sha(await readFile(join(base,"report.json"))));
  if(remote){assert.equal(record.public_application.application_html_sha256,sha(app));for(const [name,hash] of Object.entries(record.raw_sha256))assert.equal(hash,sha(await readFile(join(base,name))));
    assert.deepEqual(Object.keys(record.raw_sha256).sort(),["loaded-turn.png","native-high/wire.json.gz","recheck-20261127/report.json"]);
    for(const name of ["contacts","actuation"])assert.equal(record.archive_sha256[name],sha(await readFile(join(archivesDir,name+".tar.xz"))))}
  for(const [name,size] of Object.entries(sizes)){
    const r=record.views[name];assert.deepEqual(r.size,size);assert.equal(r.overflow,0);
    if(remote){const ready=r.initial_chart;
      assert.ok(Number.isFinite(ready.navigation_to_chart_ms)&&ready.navigation_to_chart_ms>=0);
      assert.equal(ready.resource_count,ready.resource_paths.length);
      for(const path of [...ready.resource_paths,...ready.request_paths])assert.doesNotMatch(path,/\.tar\.xz$|\/(?:trace\.csv|report\.json|trial\.json|world\.sdf|(?:wire|contact-packets|actuation|poses)\.json\.gz)$/);
    }
    check(r.force,low.motion.comparison_normal_load_n.inside_mean_n-raised.motion.comparison_normal_load_n.inside_mean_n,2);
    check(r.grant,high.authorization.first_curve_approval_s,2);check(r.grant,high.authorization.mast_at_first_curve_approval_m,4);
    assert.equal(r.hold_keyboard_before+1,r.hold_keyboard_after);assert.match(r.low,/0\.00/);assert.match(r.gapTable,/1 ms gap \(mm\)/);
    check(r.peak,raised.motion.maximum_wheel_floor_gap_m.rl*1000,2);assert.notEqual(r.scrub_before,r.scrub_after);assert.equal(r.force_rows,18);
    assert.ok(r.raw.some(s=>s.endsWith("native-high/wire.json.gz")));assert.ok(r.raw.some(s=>s.endsWith("native-high/poses.json.gz")));
    if(remote){
      for(const name of ["contacts","actuation"])assert.ok(r.raw.some(s=>s.endsWith(archivesDir+"/"+name+".tar.xz")),"Missing "+name+" archive link");
    }else{assert.ok(r.raw.some(s=>s.endsWith("native-high/contact-packets.json.gz")));assert.ok(r.raw.some(s=>s.endsWith("native-high/actuation.json.gz")))}
    assert.equal(r.repeats,embedded.replication?Object.keys(embedded.replication.runs).length:0);assert.equal(r.download_sha256,sha(Buffer.from(match[1].trim()+"\n")));
    for(const k of ["force","hold","gap"]){const img=await readFile(join(out,name+"-"+k+".jpg"));assert.equal(sha(img),r.images[k]);assert.ok(img.length>10000)}
  }
}
if(python==="--check"||python==="--check-public"){
  await validate(JSON.parse(await readFile(join(out,"browser.json"))));
  console.log("PASS chart captures, wheel-load window, native grant, braking gap, raw sources and download.");process.exit(0);
}
if(!python||!chrome)throw Error("Usage: node operator_ui/check_shipping_turn_evidence.mjs <python> <chromium> [html] [output] or --check");
await mkdir(out,{recursive:true});const record={schema:"loadwise-turn-chart-browser/1",page_sha256:sha(app),report_sha256:sha(await readFile(join(base,"report.json"))),views:{}};
await withBrowser(python,chrome,async({cdp,evaluate,exceptions,info,onEvent})=>{
  record.browser=info.product;
  let requests=[];
  if(remote){
    await cdp("Network.enable");
    onEvent("Network.requestWillBeSent",event=>{if(event.type!=="Document" && /^https?:/.test(event.request.url))requests.push(new URL(event.request.url).pathname)});
    await cdp("Page.addScriptToEvaluateOnNewDocument",{source:`
      const write=Document.prototype.write;
      Document.prototype.write=function(...pieces){
        const raw=pieces.join("");
        if(raw.includes('id="turnEvidence"')){
          const bytes=new TextEncoder().encode(raw);
          window.__turnAppHash=crypto.subtle.digest("SHA-256",bytes).then(buf=>
            Array.from(new Uint8Array(buf),b=>b.toString(16).padStart(2,"0")).join(""));
        }
        return write.apply(this,pieces);
      };
      const observer=new MutationObserver(()=>{if(document.querySelector('#plot .axisTitle')){
        window.__turnChartReady={navigation_to_chart_ms:performance.now(),resource_paths:performance.getEntriesByType('resource').map(e=>new URL(e.name).pathname)};
        observer.disconnect();
      }});observer.observe(document,{childList:true,subtree:true});
    `});
  }
  const probe=async id=>evaluate("document.getElementById("+JSON.stringify(id)+").textContent");
  async function press(selector,touch){
    const point=await evaluate(`(()=>{const b=document.querySelector(${JSON.stringify(selector)});b.scrollIntoView({block:'nearest'});const r=b.getBoundingClientRect();return{x:r.left+r.width/2,y:r.top+r.height/2}})()`);
    if(touch){await cdp("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[point]});await cdp("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]})}
    else for(const type of ["mousePressed","mouseReleased"])await cdp("Input.dispatchMouseEvent",{type,...point,button:"left",clickCount:1});
  }
  async function key(k){await cdp("Input.dispatchKeyEvent",{type:"keyDown",key:k,code:k});await cdp("Input.dispatchKeyEvent",{type:"keyUp",key:k,code:k})}
  for(const [name,[width,height]] of Object.entries(sizes)){
    const touch=name!=="desktop",r=record.views[name]={size:[width,height],images:{}};
    await cdp("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile:touch});
    await cdp("Emulation.setTouchEmulationEnabled",{enabled:touch});
    requests=[];
    await cdp("Page.navigate",{url:(remote?input:pathToFileURL(entry).href)+"?viewport="+name});
    await until(()=>evaluate("document.querySelector('#plot .axisTitle')?.textContent==='Inside pair (N)'"),"measured first graph",20000);
    if(remote){const ready=await until(()=>evaluate("window.__turnChartReady"),"first chart timestamp",20000);
      r.initial_chart={...ready,resource_count:ready.resource_paths.length,request_paths:[...requests]};
    }
    if(remote&&name==="desktop"){
      record.public_application=await evaluate("("+publicSquareIdentity.toString()+")()");
      const parsed=await evaluate("window.__turnAppHash || null");
      if(parsed){
        record.public_application.wrapper_sha256=record.public_application.application_html_sha256;
        assert.equal(parsed,sha(app),"Restored turn study differs from the archive");
        record.public_application.application_html_sha256=parsed;
      }
      record.raw_sha256=await evaluate(`(async()=>{const base='../'+JSON.parse(document.getElementById('turnEvidence').textContent).sources.base+'/';
        const files=['loaded-turn.png','native-high/wire.json.gz','recheck-20261127/report.json'];
        const pairs=await Promise.all(files.map(async name=>{const response=await fetch(base+name,{cache:'reload',credentials:'omit'});if(!response.ok)throw Error('Missing '+name);
          const bytes=await response.arrayBuffer(),digest=await crypto.subtle.digest('SHA-256',bytes);return[name,Array.from(new Uint8Array(digest),b=>b.toString(16).padStart(2,'0')).join('')]}));return Object.fromEntries(pairs)})()`);
    }
    const photo=async chapter=>{await evaluate("scrollTo(0,0)");const img=Buffer.from((await cdp("Page.captureScreenshot",{format:"jpeg",quality:90})).data,"base64");r.images[chapter]=sha(img);await writeFile(join(out,name+"-"+chapter+".jpg"),img)};
    const bodyOver=()=>evaluate("Math.max(0,document.documentElement.scrollWidth-innerWidth)");
    r.overflow=await bodyOver();r.force=await probe("metric");await photo("force");
    await press("#samples summary",touch);await until(()=>evaluate("document.getElementById('samples').open && document.querySelectorAll('#samples tbody tr').length===18"),"heading table");r.force_rows=await evaluate("document.querySelectorAll('#samples tbody tr').length");await press("#samples summary",touch);
    await press("#tab-hold",touch);r.grant=(await probe("position"))+" "+await probe("readout");await photo("hold");
    await evaluate("document.getElementById('scrubber').focus()");r.hold_keyboard_before=await evaluate("+document.getElementById('scrubber').value");await key("ArrowRight");r.hold_keyboard_after=await evaluate("+document.getElementById('scrubber').value");
    await press("#evidence summary",touch);r.raw=await evaluate("[...document.querySelectorAll('#sourceList a')].map(a=>a.getAttribute('href'))");
    if(remote&&name==="desktop"){
      record.archive_sha256=await evaluate(`(async()=>{const hashes={};for(const name of ['contacts','actuation']){
        const link=document.querySelector('a[data-solver-archive="'+name+'"]');if(!link)throw Error('Missing '+name+' archive link');
        const response=await fetch(link.href,{cache:'reload',credentials:'omit'});if(!response.ok)throw Error('Unavailable '+name+' archive');
        const digest=await crypto.subtle.digest('SHA-256',await response.arrayBuffer());hashes[name]=Array.from(new Uint8Array(digest),b=>b.toString(16).padStart(2,'0')).join('')}return hashes})()`);
    }
    const tmp=await mkdtemp(join(tmpdir(),"loadwise-turn-export-")),file=join(tmp,"loadwise-shipping-turn-evidence.json");
    try{
      await cdp("Browser.setDownloadBehavior",{behavior:"allow",downloadPath:tmp});await press("#saveEvidence",touch);
      const copy=await until(async()=>{try{return await readFile(file)}catch{return null}},"downloaded data",30000);
      r.download_sha256=sha(copy);
    }finally{await unlink(file).catch(()=>{});await rmdir(tmp).catch(()=>{})}
    await press("#evidence summary",touch);await press("[data-height=low]",touch);r.low=await probe("metric");
    await press("#tab-gap",touch);r.peak=await probe("metric");await photo("gap");r.scrub_before=await probe("position");
    const pt=await evaluate("(()=>{const r=document.getElementById('plot').getBoundingClientRect();return {x:r.x+.74*r.width,y:r.y+.53*r.height}})()");
    if(touch){await cdp("Input.dispatchTouchEvent",{type:"touchStart",touchPoints:[pt]});await cdp("Input.dispatchTouchEvent",{type:"touchEnd",touchPoints:[]})}
    else for(const type of ["mousePressed","mouseReleased"])await cdp("Input.dispatchMouseEvent",{type,...pt,button:"left",clickCount:1});
    r.scrub_after=await probe("position");await press("#samples summary",touch);await until(()=>evaluate("document.getElementById('samples').open && document.querySelector('#samples thead').textContent.includes('1 ms gap')"),"gap table",6000);r.gapTable=await evaluate("document.querySelector('#samples thead').textContent");
    r.repeats=await evaluate("document.querySelectorAll('#replicationTable tbody tr').length");r.overflow=Math.max(r.overflow,await bodyOver());
  }
  record.exceptions=exceptions;
});
await validate(record);await writeFile(join(out,"browser.json"),JSON.stringify(record,null,2)+"\n");console.log("PASS three experiments on 1440, 390 and 320 px, keyboard/touch inspection and evidence download.");
