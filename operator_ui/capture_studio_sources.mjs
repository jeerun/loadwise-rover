// Extract a fully evaluated world-space presentation frame from each real studio recording.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import path from "node:path";
import {pathToFileURL} from "node:url";
import {gunzipSync} from "node:zlib";
import {until,withBrowser} from "./chromium.mjs";

const [python,chrome,out="build/studio-frames",page="submission/Simulation-Library.html"]=process.argv.slice(2);
if(!chrome)throw Error("Pass host Python, Chromium executable and destination.");
const order=Array.from({length:30},(_,i)=>i);
const file=path.resolve(page), html=await readFile(file);
const records=JSON.parse(html.toString().match(/id="recordings">([\s\S]*?)<\/script>/)[1]);
assert.equal(records.length,order.length);
const sha=bytes=>createHash("sha256").update(bytes).digest("hex");
await mkdir(out,{recursive:true});
const witnesses=[];
await withBrowser(python,chrome,async({cdp,evaluate,exceptions,info})=>{
  await cdp("Network.enable");await cdp("Network.setBlockedURLs",{urls:["http://*","https://*","ws://*","wss://*"]});
  await cdp("Emulation.setDeviceMetricsOverride",{width:1920,height:1080,deviceScaleFactor:1,mobile:false});
  await cdp("Page.navigate",{url:pathToFileURL(file).href});
  await until(()=>evaluate("typeof window.studio?.capture==='function'"),"studio frame export");
  for(const i of order){
    const r=records[i];
    const source=gunzipSync(Buffer.from(r.motion,"base64")),stride=4+28*r.links.length;
    // The terrain audit measured peak wheel gap at 12.04 s on the seam and 12.28 s on the ramp.
    const targetTime=({0:1.36,1:3.8,2:r.last,8:9.,15:12.04,16:12.28,23:17.44,24:17.44,25:6.,26:6.,27:6.,28:17.44})[i]??.47*(r.last-r.first)+r.first;
    let selected=0;
    for(let j=1;j<r.count;j++)if(Math.abs(source.readFloatLE(j*stride)-targetTime)<Math.abs(source.readFloatLE(selected*stride)-targetTime))selected=j;
    const preset=(i===17||i===18)?"detail":"follow";
    await evaluate(`studio.select(${i})`);
    await evaluate(`studio.seek(${selected});studio.camera("${preset}")`);
    const current=await evaluate("studio.state()");
    assert.equal(current.index,i);assert.equal(current.frame,selected);assert.equal(current.camera,preset);
    const frame=await evaluate("studio.capture()");
    assert.equal(frame.schema,"loadwise-studio-frame/1");assert.equal(frame.caseIndex,i);
    assert.equal(frame.run,r.run);assert.equal(frame.directory,r.directory);assert.equal(frame.frame,selected);
    assert.ok(Math.abs(frame.time-source.readFloatLE(selected*stride))<2e-5);
    assert.deepEqual(frame.inputs,r.inputs);assert.ok(frame.instances.length>0&&frame.geometry&&frame.materials);
    for(const [name,digest] of Object.entries(frame.inputs)){
      assert.ok(["world.sdf","poses.json.gz","frames.ndjson.gz","geometry.json"].includes(name));
      assert.equal(sha(await readFile(path.resolve("results",r.directory,name))),digest);
    }
    Object.assign(frame,{family:r.family,title:r.title,preset,anchor:r.anchor,anchor_position_m:current.position,
      case_count:records.length,source_page_sha256:sha(html)});
    const filename=String(i).padStart(2,"0")+".json",bytes=JSON.stringify(frame);
    await writeFile(path.join(out,filename),bytes);
    witnesses.push({index:i,file:filename,sha256:sha(bytes),trial:r.directory,time:frame.time,instances:frame.instances.length});
    console.log(filename,r.directory,frame.time.toFixed(3),"s,",frame.instances.length,"meshes");
  }
  assert.deepEqual(exceptions,[]);
  await writeFile(path.join(out,"index.json"),JSON.stringify({schema:"loadwise-atlas-sources/1",
    source_page_sha256:sha(html),browser:info.product,frames:witnesses},null,2)+"\n");
});
