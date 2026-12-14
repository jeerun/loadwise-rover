// Run only on a local stage. Inspect the complete bytes the browser gives its
// parser, even when the loader temporarily sets aside embedded factory assets.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir, readFile, writeFile} from "node:fs/promises";
import {join, resolve} from "node:path";
import {gunzipSync} from "node:zlib";
import {withBrowser, until} from "./chromium.mjs";

const [python, chrome, stage, out] = process.argv.slice(2);
assert.ok(out,"Expected Python, Chrome, staged site, output directory");
const manifestBytes = await readFile(join(stage,"manifest.json"));
const manifest = JSON.parse(manifestBytes);
const report = {schema:"loadwise-map-launch/1", source:"local HTTP",
  manifest_sha256:createHash("sha256").update(manifestBytes).digest("hex"), visits:[], rejected:[], single_byte:[]};
await mkdir(out,{recursive:true});
const members = ["fleet-orders-edits.bin","fleet-orders-extension.bin"];
const drive = ["forklift-drive-edition.json","fleet-dispatch-hooks.json","forklift-presentation.bin"];
const map = "Pallet-Fleet.html";

// Keep each format readable so a decoder error cannot mask a missing hash check.
async function changeOneByte(file){
  const original = await readFile(join(stage,"submission",file));
  const sha = data => createHash("sha256").update(data).digest("hex");
  assert.equal(sha(original),manifest.files["submission/"+file].sha256);
  const altered = Buffer.from(original);
  let offset;
  if(file.endsWith(".bin")){
    offset = 4; // gzip modification time, outside the compressed payload
    altered[offset] ^= 1;
    assert.deepEqual(gunzipSync(altered),gunzipSync(original));
  }else{
    // The doctype is case-insensitive. Both JSON inputs start with a string or a key.
    offset = original.toString("ascii",0,64).search(/[a-z]/);
    assert.ok(offset >= 0);
    altered[offset] ^= 32;
    if(file === map) assert.match(altered.toString("ascii",0,20),/^<!doctype html>/i);
    else JSON.parse(altered.toString("utf8"));
  }
  return {bytes:altered,offset,sha256:sha(altered)};
}

await withBrowser(python,chrome,async ({cdp,evaluate,origin,info,exceptions,onEvent})=>{
  report.browser = info.product;
  await cdp("Network.enable");
  await cdp("Network.setCacheDisabled",{cacheDisabled:true});
  const requested = new Set();
  onEvent("Network.requestWillBeSent",({request})=>{
    requested.add(new URL(request.url).pathname.split("/").at(-1));
  });
  const wait = (expr,label)=>until(()=>evaluate(expr).catch(()=>false),label,45000);
  const navigate = async query=>{
    await cdp("Page.navigate",{url:"about:blank"});
    requested.clear();
    await cdp("Page.navigate",{url:origin+"/submission/Fleet-Orders.html"+query});
  };
  // Hold the real map stream between chunks. This leaves all bytes intact and
  // lets us inspect the loading screen independently of disk or network speed.
  const pause = await cdp("Page.addScriptToEvaluateOnNewDocument",{source:String.raw`(()=>{
    if (self!==top||!location.pathname.endsWith("/Fleet-Orders.html")) return;
    const next=ReadableStreamDefaultReader.prototype.read;
    let bytes=0, paused=false;
    ReadableStreamDefaultReader.prototype.read=async function(...args){
      const total=+document.documentElement.dataset.baseBytes;
      if(!paused && total && bytes>=total/2) {
        paused=true;
        await new Promise(done=>window.releaseMap=done);
      }
      const chunk=await next.apply(this,args);
      if(!chunk.done) bytes+=chunk.value.byteLength;
      return chunk;
    };
    const {open,write}=Document.prototype;
    Document.prototype.open=function(...args){
      window.meterAtOpen=this.getElementById("meter")?.value;
      return open.apply(this,args);
    };
    Document.prototype.write=function(...args){
      const data=new TextEncoder().encode(args.join(""));
      window.written=crypto.subtle.digest("SHA-256",data).then(hash=>
        Array.from(new Uint8Array(hash),n=>n.toString(16).padStart(2,"0")).join(""));
      return write.apply(this,args);
    };
  })()`});
  for(const [width,height,driving] of [[1440,900,true],[390,844,true],[320,640,false],[844,390,false]]){
    const touch=width!==1440;
    await cdp("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile:touch});
    await cdp("Emulation.setTouchEmulationEnabled",{enabled:touch});
    await cdp("Emulation.setEmulatedMedia",{features:[{name:"prefers-reduced-motion",value:touch?"reduce":"no-preference"}]});
    await navigate(driving?"?drive=curves":"");
    await wait("!!window.releaseMap","map download paused");
    const needed=driving?members.concat(drive):members;
    await until(()=>needed.every(f=>requested.has(f)),"parallel order and driving attachments",5000);
    if(!driving) assert.ok(!drive.some(f=>requested.has(f)),"plain map fetched a driving patch");
    await wait("!document.getAnimations().some(a=>a.playState==='running')","intro settles");
    const view=await evaluate("({fraction:meter.value,label:loading.textContent,width:document.documentElement.scrollWidth,height:document.documentElement.scrollHeight,animations:document.getAnimations().length})");
    assert.ok(view.width<=width&&view.height<=height,JSON.stringify(view));
    assert.ok(view.fraction>=.45&&view.fraction<=1);
    assert.equal(view.label,(view.fraction*manifest.files["submission/"+map].bytes/1e6).toFixed(1)+" / "+(manifest.files["submission/"+map].bytes/1e6).toFixed(1)+" MB");
    if(touch)assert.equal(view.animations,0,"reduced motion");
    const {data}=await cdp("Page.captureScreenshot",{format:"png"});
    const file="loading-"+width+".png";
    await writeFile(join(out,file),Buffer.from(data,"base64"));
    await evaluate("window.releaseMap()");
    await wait("!!window.written && !!window.squareFleetInspection && !!document.querySelector('#deliverySend')","verified factory desk");
    const sha=await evaluate("window.written");
    assert.equal(sha,driving?manifest.forklift_driving_application_sha256:manifest.fleet_orders_application_sha256);
    assert.equal(await evaluate("meterAtOpen"),1);
    assert.equal(await evaluate("squareFleetInspection().history.length"),0);
    report.visits.push({width,height,touch,driving,application_sha256:sha,parallel:needed,...view,
      screenshot_sha256:createHash("sha256").update(Buffer.from(data,"base64")).digest("hex")});
    console.log("PASS",width,driving?"driving":"standard",sha.slice(0,12));
  }
  await cdp("Page.removeScriptToEvaluateOnNewDocument",{identifier:pause.identifier});
  async function expectRejection(file,bytes){
    let served = 0;
    const off=onEvent("Fetch.requestPaused",({requestId})=>{
      served++;
      cdp("Fetch.fulfillRequest",{requestId,responseCode:200,body:bytes.toString("base64")});
    });
    await cdp("Fetch.enable",{patterns:[{urlPattern:"*/"+file}]});
    try{
      await navigate("?drive=curves");
      await wait("document.querySelector('main.failed #loading')?.innerText.includes('unavailable')","reject "+file);
      assert.equal(await evaluate("!!window.squareFleetInspection||!!document.querySelector('#deliverySend')"),false);
      assert.equal(await evaluate("document.querySelector('main.failed a').getAttribute('href')"),map);
      assert.equal(served,1,"intercepted "+file);
    }finally{
      await cdp("Fetch.disable");
      off();
    }
  }
  for(const file of [map,...members,...drive]){
    await expectRejection(file,Buffer.from("damaged"));
    report.rejected.push(file);
    const {bytes,offset,sha256}=await changeOneByte(file);
    await expectRejection(file,bytes);
    report.single_byte.push({file,offset,sha256});
  }
  assert.deepEqual(exceptions,[]);
},["--stage",resolve(stage)],resolve("operator_ui/serve_camera_stage.py"));
await writeFile(join(out,"receipt.json"),JSON.stringify(report,null,2)+"\n");
console.log(`PASS rejected invalid replacements and one-byte changes in the map and all ${members.length+drive.length} attachments`);
